package com.example.expensetracker.data

import android.content.Context
import androidx.work.*
import com.example.expensetracker.security.SecureTokenStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.map
import com.google.gson.Gson
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Authenticator
import okhttp3.Response
import okhttp3.Route
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.MediaType.Companion.toMediaType
import org.json.JSONObject
import androidx.work.PeriodicWorkRequestBuilder
import java.math.BigDecimal
import java.time.Instant
import java.util.UUID
import java.util.concurrent.TimeUnit

object AppGraph {
    @Volatile private var api:ExpenseApi?=null
    fun api(context:Context):ExpenseApi = api ?: synchronized(this) {
        api ?: run {
            val tokens=SecureTokenStore(context)
            val bare=OkHttpClient.Builder().build()
            val client=OkHttpClient.Builder().addInterceptor { chain ->
                val token=kotlinx.coroutines.runBlocking { tokens.access() }
                val request:Request=chain.request().newBuilder().apply { if(token!=null) addHeader("Authorization","Bearer $token") }.build()
                chain.proceed(request)
            }.authenticator(object:Authenticator {
                override fun authenticate(route:Route?,response:Response):Request? {
                    if(responseCount(response)>1)return null
                    return kotlinx.coroutines.runBlocking {
                        val refresh=tokens.refresh()?:return@runBlocking null
                        val url=com.example.expensetracker.BuildConfig.API_BASE_URL+"auth/refresh"
                        val body=JSONObject().put("refresh_token",refresh).toString().toRequestBody("application/json; charset=utf-8".toMediaType())
                        val req=Request.Builder().url(url).post(body).build()
                        val refreshed=runCatching { bare.newCall(req).execute().use { res -> if(!res.isSuccessful)null else JSONObject(res.body?.string().orEmpty()) } }.getOrNull() ?: return@runBlocking null
                        val access=refreshed.optString("access_token");val next=refreshed.optString("refresh_token")
                        if(access.isBlank()||next.isBlank()){tokens.clear();return@runBlocking null}
                        tokens.save(access,next);response.request.newBuilder().header("Authorization","Bearer $access").build()
                    }
                }
                private fun responseCount(response:Response):Int { var count=1;var prior=response.priorResponse;while(prior!=null){count++;prior=prior.priorResponse};return count }
            }).build()
            Retrofit.Builder().baseUrl(com.example.expensetracker.BuildConfig.API_BASE_URL).client(client).addConverterFactory(GsonConverterFactory.create()).build().create(ExpenseApi::class.java).also { api=it }
        }
    }
    fun scheduleSync(context:Context) {
        val wm=WorkManager.getInstance(context)
        val constraints=Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
        val request=OneTimeWorkRequestBuilder<com.example.expensetracker.sync.SyncWorker>().setConstraints(constraints).setBackoffCriteria(BackoffPolicy.EXPONENTIAL,30,TimeUnit.SECONDS).build()
        wm.enqueueUniqueWork("expense-sync",ExistingWorkPolicy.KEEP,request)
        val periodic=PeriodicWorkRequestBuilder<com.example.expensetracker.sync.SyncWorker>(6,TimeUnit.HOURS).setConstraints(constraints).setBackoffCriteria(BackoffPolicy.EXPONENTIAL,30,TimeUnit.SECONDS).build()
        wm.enqueueUniquePeriodicWork("expense-sync-periodic",ExistingPeriodicWorkPolicy.KEEP,periodic)
    }
}
data class DashboardState(val transactions:List<TransactionEntity>,val incomeMinor:Long,val expenseMinor:Long,val categories:List<CategoryEntity> = emptyList(),val accounts:List<AccountEntity> = emptyList(),val isOfflineFirst:Boolean=true)
class ExpenseRepository(private val database:ExpenseDatabase,private val api:ExpenseApi) {
    private val dao=database.transactions()
    fun observe():Flow<List<TransactionEntity>> = dao.observeAll()
    fun dashboard():Flow<DashboardState> = combine(dao.observeAll(),dao.incomeMinor(),dao.expenseMinor(),database.categories().observeAll(),database.accounts().observeAll()){items,income,expense,categories,accounts->DashboardState(items,income?:0L,expense?:0L,categories,accounts)}
    suspend fun save(id:String?,kind:String,amount:String,notes:String,accountId:String?=null,categoryId:String?=null,toAccountId:String?=null,occurredAtMillis:Long?=null):Boolean {
        val cents=try { BigDecimal(amount).movePointRight(2).longValueExact() } catch(_:Exception){ return false }
        if(cents<=0)return false
        val existing=id?.let{dao.get(it)}
        val category=categoryId?:existing?.categoryId?:dao.categoryFor(kind);val account=accountId?:existing?.accountId?:dao.firstAccount()
        val currency=account?.let{database.accounts().get(it)?.currency}?:existing?.currency?:"INR"
        dao.put(TransactionEntity(id=id?:UUID.randomUUID().toString(),serverId=existing?.serverId,kind=kind,amountMinor=cents,currency=currency,occurredAt=occurredAtMillis?:existing?.occurredAt?:System.currentTimeMillis(),categoryId=if(kind=="transfer")null else category,accountId=account,toAccountId=toAccountId?:existing?.toAccountId,notes=notes,serverVersion=existing?.serverVersion,deleted=false,syncState="pending",updatedAt=System.currentTimeMillis()))
        return true
    }
    suspend fun delete(id:String)=dao.markDeleted(id,System.currentTimeMillis())
    suspend fun addCategory(id:String?,name:String,kind:String,color:String="#607d9b") { val old=id?.let{database.categories().get(it)};database.categories().put(CategoryEntity(id?:UUID.randomUUID().toString(),name,kind,color,needsSync=true,serverId=old?.serverId)) }
    suspend fun saveAccount(id:String?,name:String,kind:String,currency:String,openingBalance:String):Boolean {
        val minor=try{BigDecimal(openingBalance.ifBlank{"0"}).movePointRight(2).longValueExact()}catch(_:Exception){return false}
        val old=id?.let{database.accounts().get(it)};database.accounts().put(AccountEntity(id?:UUID.randomUUID().toString(),name,kind,currency.uppercase(),minor,needsSync=true,serverId=old?.serverId));return true
    }
    suspend fun archiveCategory(id:String)=database.categories().archive(id)
    suspend fun archiveAccount(id:String)=database.accounts().archive(id)
    suspend fun resolveConflict(id:String,keepLocal:Boolean) {
        val local=dao.get(id)?:return
        val raw=local.conflictServerJson?:return
        val remote=Gson().fromJson(raw,ServerTransaction::class.java)
        if(keepLocal){dao.resolveKeepLocal(id,remote.id,remote.version,System.currentTimeMillis());return}
        val category=remote.categoryId?.let{server->database.categories().allForSync().firstOrNull{it.serverId==server}?.id}
        val account=remote.accountId?.let{server->database.accounts().allForSync().firstOrNull{it.serverId==server}?.id}
        val destination=remote.toAccountId?.let{server->database.accounts().allForSync().firstOrNull{it.serverId==server}?.id}
        val cents=BigDecimal(remote.amount).movePointRight(2).longValueExact()
        dao.resolveUseServer(id,remote.id,remote.kind,cents,remote.currency,parseInstant(remote.occurred_at),category,account,destination,remote.notes,remote.version,remote.deleted_at!=null,System.currentTimeMillis())
    }
    private fun parseInstant(raw:String):Long = runCatching { Instant.parse(raw).toEpochMilli() }.getOrElse {
        runCatching { java.time.OffsetDateTime.parse(raw).toInstant().toEpochMilli() }.getOrElse { java.time.LocalDateTime.parse(raw).toInstant(java.time.ZoneOffset.UTC).toEpochMilli() }
    }
    private suspend fun syncDictionaries() {
        val remoteCategories=api.categories()
        database.categories().allForSync().forEach { local ->
            if(local.archived){if(local.needsSync&&local.serverId!=null)api.archiveCategory(local.serverId);if(local.serverId!=null)database.categories().markSynced(local.id,local.serverId)else database.categories().clearPending(local.id);return@forEach}
            val remote=local.serverId?.let { id->remoteCategories.firstOrNull{it.id==id} } ?: remoteCategories.firstOrNull { it.name.equals(local.name,true)&&it.kind==local.kind }
            if(local.serverId!=null&&remote==null){database.categories().remoteArchived(local.id);return@forEach}
            val body=CategoryBody(local.name,local.kind,local.color)
            val saved=when { remote!=null&&local.needsSync&&local.serverId!=null->api.updateCategory(remote.id,body);remote!=null->remote;else->api.createCategory(body) }
            database.categories().markSynced(local.id,saved.id)
        }
        remoteCategories.forEach { remote -> if(database.categories().allForSync().none{it.serverId==remote.id})database.categories().put(CategoryEntity("server:${remote.id}",remote.name,remote.kind,remote.color,needsSync=false,serverId=remote.id)) }
        val remoteAccounts=api.accounts()
        database.accounts().allForSync().forEach { local ->
            if(local.archived){if(local.needsSync&&local.serverId!=null)api.archiveAccount(local.serverId);if(local.serverId!=null)database.accounts().markSynced(local.id,local.serverId)else database.accounts().clearPending(local.id);return@forEach}
            val remote=local.serverId?.let { id->remoteAccounts.firstOrNull{it.id==id} } ?: remoteAccounts.firstOrNull { it.name.equals(local.name,true)&&it.kind==local.kind }
            if(local.serverId!=null&&remote==null){database.accounts().remoteArchived(local.id);return@forEach}
            val body=AccountBody(local.name,local.kind,local.currency,BigDecimal.valueOf(local.openingBalanceMinor,2).toPlainString())
            val saved=when { remote!=null&&local.needsSync&&local.serverId!=null->api.updateAccount(remote.id,body);remote!=null->remote;else->api.createAccount(body) }
            database.accounts().markSynced(local.id,saved.id)
        }
        remoteAccounts.forEach { remote -> if(database.accounts().allForSync().none{it.serverId==remote.id})database.accounts().put(AccountEntity("server:${remote.id}",remote.name,remote.kind,remote.currency,needsSync=false,serverId=remote.id)) }
    }
    suspend fun synchronize() {
        syncDictionaries()
        val pending=dao.pending()
        if(pending.isNotEmpty()) {
            val catMap=database.categories().allForSync().associate { it.id to it.serverId }
            val accountMap=database.accounts().allForSync().associate { it.id to it.serverId }
            val batch=pending.map { item ->
                val payload=if(item.deleted)null else TransactionPayload(item.kind,BigDecimal.valueOf(item.amountMinor,2).toPlainString(),item.currency,java.time.OffsetDateTime.ofInstant(Instant.ofEpochMilli(item.occurredAt),java.time.ZoneOffset.UTC).toString(),item.categoryId?.let{catMap[it]},item.accountId?.let{accountMap[it]},item.toAccountId?.let{accountMap[it]},item.id,item.notes)
                SyncItem(item.serverId,item.id,item.serverVersion,if(item.deleted)"delete" else "upsert",payload)
            }
            val response=api.push(batch)
            response.results.forEach { result ->
                val local=dao.get(result.clientId) ?: return@forEach
                when(result.status){"applied"->if(result.transactionId!=null)dao.markSynced(local.id,result.transactionId,result.version?:local.serverVersion?:1) else if(local.deleted)dao.remove(local.id);"conflict"->result.server?.let{dao.markConflict(local.id,it.id,it.version,Gson().toJson(it))};else->Unit}
            }
        }
        var offset=0;var pages=0;var more=true
        while(more&&pages<100) {
            val changes=api.pull(offset=offset)
            changes.transactions.forEach { remote ->
                val localId=remote.clientId ?: remote.id
                val existing=dao.get(localId)
                if(existing?.syncState=="pending"||existing?.syncState=="conflict")return@forEach
                val minor=try{BigDecimal(remote.amount).movePointRight(2).longValueExact()}catch(_:Exception){return@forEach}
                val localCategory=remote.categoryId?.let { id->database.categories().allForSync().firstOrNull{it.serverId==id}?.id }
                val localAccount=remote.accountId?.let { id->database.accounts().allForSync().firstOrNull{it.serverId==id}?.id }
                val localToAccount=remote.toAccountId?.let { id->database.accounts().allForSync().firstOrNull{it.serverId==id}?.id }
                dao.put(TransactionEntity(id=localId,serverId=remote.id,kind=remote.kind,amountMinor=minor,currency=remote.currency,occurredAt=parseInstant(remote.occurred_at),categoryId=localCategory,accountId=localAccount,toAccountId=localToAccount,notes=remote.notes,serverVersion=remote.version,deleted=remote.deleted_at!=null,syncState="synced",updatedAt=parseInstant(remote.updated_at)))
            }
            offset=changes.nextOffset;more=changes.hasMore;pages++
        }
    }
}
