package com.example.expensetracker

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.example.expensetracker.data.*
import com.example.expensetracker.security.SecureTokenStore
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import java.math.BigDecimal
import android.net.Uri
import com.example.expensetracker.data.LocalBackupManager
import com.example.expensetracker.data.LocalExportManager
import com.example.expensetracker.data.scheduleLocalBackup
import java.io.File
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities

data class BackupFileInfo(val name:String,val modifiedAt:Long,val bytes:Long)

class ExpenseViewModel(app:Application):AndroidViewModel(app) {
    private val db=ExpenseDatabase.get(app)
    private val tokens=SecureTokenStore(app)
    private val repo=ExpenseRepository(db,AppGraph.api(app))
    val state=repo.dashboard().stateIn(viewModelScope,SharingStarted.WhileSubscribed(5_000),DashboardState(emptyList(),0,0))
    private val _message=MutableStateFlow("");val message=_message.asStateFlow()
    private val _signedIn=MutableStateFlow(false);val signedIn=_signedIn.asStateFlow()
    private val _connected=MutableStateFlow(false);val connected=_connected.asStateFlow()
    private val _driveFiles=MutableStateFlow<List<DriveBackupFile>>(emptyList());val driveFiles=_driveFiles.asStateFlow()
    private val _driveConnected=MutableStateFlow(app.getSharedPreferences("backup_history",Context.MODE_PRIVATE).getBoolean("drive_connected",false));val driveConnected=_driveConnected.asStateFlow()
    private val _apiTokens=MutableStateFlow<List<ApiTokenDto>>(emptyList());val apiTokens=_apiTokens.asStateFlow()
    private val _newApiToken=MutableStateFlow<String?>(null);val newApiToken=_newApiToken.asStateFlow()
    private val _backupHistory=MutableStateFlow<List<BackupFileInfo>>(emptyList());val backupHistory=_backupHistory.asStateFlow()
    private val settingsPrefs=app.getSharedPreferences("user_settings",Context.MODE_PRIVATE)
    private val _settings=MutableStateFlow(UserSettingsDto(settingsPrefs.getString("currency","INR")?:"INR",settingsPrefs.getInt("fy_month",4),settingsPrefs.getString("date_format","dd/MM/yyyy")?:"dd/MM/yyyy",settingsPrefs.getString("theme","system")?:"system",settingsPrefs.getBoolean("notifications",true)));val settings=_settings.asStateFlow()
    private val connectivity=app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private val callback=object:ConnectivityManager.NetworkCallback(){
        override fun onAvailable(network:Network){checkNetwork()}
        override fun onCapabilitiesChanged(network:Network,caps:NetworkCapabilities){_connected.value=caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)}
        override fun onLost(network:Network){checkNetwork()}
    }
    private fun checkNetwork(){val active=connectivity.activeNetwork;val caps=connectivity.getNetworkCapabilities(active);_connected.value=caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)==true&&caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)}
    init { runCatching { connectivity.registerDefaultNetworkCallback(callback) };checkNetwork();viewModelScope.launch { _signedIn.value=tokens.access()!=null
        if(db.categories().get("default-food")==null)db.categories().put(CategoryEntity("default-food","Food & dining","expense","#D78A55",false,true))
        if(db.categories().get("default-salary")==null)db.categories().put(CategoryEntity("default-salary","Salary","income","#5B9279",false,true))
        if(db.accounts().get("default-cash")==null)db.accounts().put(AccountEntity("default-cash","Cash","cash",needsSync=true))
        if(app.getSharedPreferences("backup_history",Context.MODE_PRIVATE).getBoolean("scheduled",false)){val b=app.getSharedPreferences("backup_history",Context.MODE_PRIVATE);scheduleLocalBackup(app,true,b.getInt("period_hours",24),b.getLong("start_at",System.currentTimeMillis()),b.getInt("preferred_hour",9),b.getInt("preferred_minute",0))}
    } }
    fun save(id:String?,kind:String,amount:String,notes:String,accountId:String?=null,categoryId:String?=null,toAccountId:String?=null,occurredAtMillis:Long?=null)=viewModelScope.launch { val valid=runCatching { BigDecimal(amount).signum()>0 }.getOrDefault(false);if(!valid){_message.value="Enter an amount greater than zero";return@launch};if(!repo.save(id,kind,amount,notes,accountId,categoryId,toAccountId,occurredAtMillis)){_message.value="Use a valid amount with up to two decimal places";return@launch};_message.value="Saved on this device";if(_signedIn.value)AppGraph.scheduleSync(getApplication()) }
    fun delete(id:String)=viewModelScope.launch { repo.delete(id);if(_signedIn.value)AppGraph.scheduleSync(getApplication()) }
    fun resolveConflict(id:String,keepLocal:Boolean)=viewModelScope.launch { runCatching{repo.resolveConflict(id,keepLocal)}.onSuccess{_message.value=if(keepLocal)"Your edit will sync" else "Server version restored"}.onFailure{_message.value="Could not resolve this conflict"};if(keepLocal&&_signedIn.value)AppGraph.scheduleSync(getApplication()) }
    fun saveCategory(id:String?,name:String,kind:String,color:String="#607d9b")=viewModelScope.launch { repo.addCategory(id,name,kind,color);_message.value="Category saved offline";if(_signedIn.value)AppGraph.scheduleSync(getApplication()) }
    fun saveAccount(id:String?,name:String,kind:String,currency:String,balance:String)=viewModelScope.launch { if(repo.saveAccount(id,name,kind,currency,balance)){_message.value="Account saved offline";if(_signedIn.value)AppGraph.scheduleSync(getApplication())}else _message.value="Enter a valid opening balance with up to two decimal places" }
    fun archiveCategory(id:String)=viewModelScope.launch { repo.archiveCategory(id);if(_signedIn.value)AppGraph.scheduleSync(getApplication()) }
    fun archiveAccount(id:String)=viewModelScope.launch { repo.archiveAccount(id);if(_signedIn.value)AppGraph.scheduleSync(getApplication()) }
    fun loadSettings()=viewModelScope.launch { runCatching{if(settingsPrefs.getBoolean("pending_sync",false)){val value=_settings.value;val saved=AppGraph.api(getApplication()).saveSettings(value);saveSettingsLocally(saved,false);saved}else AppGraph.api(getApplication()).settings().also{saveSettingsLocally(it,false)}}.onSuccess{_settings.value=it}.onFailure{_message.value="Using settings saved on this device"} }
    private fun saveSettingsLocally(value:UserSettingsDto,pending:Boolean=false){settingsPrefs.edit().putString("currency",value.currency).putInt("fy_month",value.financialYearStartMonth).putString("date_format",value.dateFormat).putString("theme",value.theme).putBoolean("notifications",value.notifications).putBoolean("pending_sync",pending).apply()}
    fun updateSettings(value:UserSettingsDto)=viewModelScope.launch { saveSettingsLocally(value,_signedIn.value);_settings.value=value;if(_signedIn.value)runCatching{AppGraph.api(getApplication()).saveSettings(value)}.onSuccess{saveSettingsLocally(it,false);_settings.value=it;_message.value="Preferences synced"}.onFailure{_message.value="Saved on this device. Server update will retry when online.";AppGraph.scheduleSync(getApplication())} else _message.value="Preferences saved on this device" }
    fun signIn(email:String,password:String,register:Boolean)=viewModelScope.launch {
        _message.value="Signing in…"
        try { val auth=if(register)AppGraph.api(getApplication()).register(Credentials(email,password)) else AppGraph.api(getApplication()).login(Credentials(email,password));tokens.save(auth.accessToken,auth.refreshToken);_signedIn.value=true;_message.value="Signed in. Syncing your saved activity…";AppGraph.scheduleSync(getApplication()) }
        catch(e:Exception){_message.value=e.message?.take(140)?:"Could not connect. You can keep using the app offline."}
    }
    fun sync()=viewModelScope.launch { try { synchronizeUserSettings(getApplication());repo.synchronize();_message.value="Everything is up to date" }catch(e:Exception){_message.value="Sync will retry when a connection is available"} }
    fun export(uri:Uri,format:String)=viewModelScope.launch {
        try {
            val bytes=when(format){"json"->LocalBackupManager(getApplication(),db).exportJson().toByteArray();"csv"->LocalExportManager.csv(db).toByteArray();else->LocalExportManager.pdf(db)}
            withContext(Dispatchers.IO){getApplication<Application>().contentResolver.openOutputStream(uri)?.use{it.write(bytes)}?:error("Unable to open the selected file")}
            _message.value=if(format=="json")"Backup saved" else "Export saved"
        }catch(e:Exception){_message.value=e.message?.take(120)?:"Could not save the export"}
    }
    fun restore(uri:Uri)=viewModelScope.launch {
        try {val raw=withContext(Dispatchers.IO){getApplication<Application>().contentResolver.openInputStream(uri)?.bufferedReader()?.use{it.readText()}?:error("Unable to read the selected backup")};val count=LocalBackupManager(getApplication(),db).restoreJson(raw);_message.value="Restored $count records";if(_signedIn.value)AppGraph.scheduleSync(getApplication())}
        catch(e:Exception){_message.value=e.message?.take(140)?:"Backup could not be restored"}
    }
    fun scheduledBackup(enabled:Boolean,intervalHours:Int=24,startAt:Long=System.currentTimeMillis(),hour:Int=9,minute:Int=0){getApplication<Application>().getSharedPreferences("backup_history",Context.MODE_PRIVATE).edit().putBoolean("scheduled",enabled).putInt("period_hours",intervalHours).putLong("start_at",startAt).putInt("preferred_hour",hour).putInt("preferred_minute",minute).apply();scheduleLocalBackup(getApplication(),enabled,intervalHours,startAt,hour,minute);_message.value=if(enabled)"Local backup schedule updated" else "Scheduled backup turned off"}
    fun refreshBackupHistory(){val directory=File(getApplication<Application>().filesDir,"scheduled-backups");_backupHistory.value=directory.listFiles()?.filter{it.isFile&&it.name.startsWith("expense-")&&it.extension=="json"}?.sortedByDescending{it.lastModified()}?.map{BackupFileInfo(it.name,it.lastModified(),it.length())}?:emptyList()}
    private fun scheduledBackupFile(name:String):File {require(name.matches(Regex("expense-[0-9]+\\.json"))) { "Invalid backup file" };val root=File(getApplication<Application>().filesDir,"scheduled-backups").canonicalFile;val file=File(root,name).canonicalFile;require(file.parentFile==root) { "Invalid backup location" };return file}
    fun restoreScheduledBackup(name:String)=viewModelScope.launch { runCatching{LocalBackupManager(getApplication(),db).restoreJson(withContext(Dispatchers.IO){scheduledBackupFile(name).readText()})}.onSuccess{_message.value="Restored $it records from the scheduled backup";if(_signedIn.value)AppGraph.scheduleSync(getApplication())}.onFailure{_message.value=it.message?:"Could not restore this backup"} }
    fun deleteScheduledBackup(name:String){runCatching{scheduledBackupFile(name).delete()}.onSuccess{refreshBackupHistory();_message.value=if(it)"Scheduled backup deleted" else "Backup could not be deleted"}.onFailure{_message.value="Backup could not be deleted"}}
    fun driveList(accessToken:String)=viewModelScope.launch { runCatching { withContext(Dispatchers.IO) { GoogleDriveBackup().list(accessToken) } }.onSuccess { _driveConnected.value=true;getApplication<Application>().getSharedPreferences("backup_history",Context.MODE_PRIVATE).edit().putBoolean("drive_connected",true).apply();_driveFiles.value=it;_message.value=if(it.isEmpty())"Drive connected. No backups found" else "Found ${it.size} Drive backups" }.onFailure { _message.value=it.message?:"Could not list Drive backups" } }
    fun driveDisconnected(){_driveConnected.value=false;_driveFiles.value=emptyList();getApplication<Application>().getSharedPreferences("backup_history",Context.MODE_PRIVATE).edit().putBoolean("drive_connected",false).apply();_message.value="Google Drive disconnected"}
    fun driveUpload(accessToken:String)=viewModelScope.launch { runCatching { val json=LocalBackupManager(getApplication(),db).exportJson();withContext(Dispatchers.IO){GoogleDriveBackup().upload(accessToken,json)} }.onSuccess { _message.value="Drive backup uploaded: $it" }.onFailure { _message.value=it.message?:"Could not upload Drive backup" } }
    fun driveRestore(accessToken:String,fileId:String)=viewModelScope.launch { runCatching { val json=withContext(Dispatchers.IO){GoogleDriveBackup().download(accessToken,fileId)};LocalBackupManager(getApplication(),db).restoreJson(json) }.onSuccess { _message.value="Restored $it records from Drive";if(_signedIn.value)AppGraph.scheduleSync(getApplication()) }.onFailure { _message.value=it.message?:"Could not restore Drive backup" } }
    fun loadApiTokens()=viewModelScope.launch { runCatching{AppGraph.api(getApplication()).tokens()}.onSuccess{_apiTokens.value=it}.onFailure{_message.value="Could not load API tokens"} }
    fun createApiToken(name:String,write:Boolean)=viewModelScope.launch { runCatching{AppGraph.api(getApplication()).createToken(ApiTokenBody(name.trim(),if(write)listOf("read","write") else listOf("read")))}.onSuccess{_newApiToken.value=it.token;_message.value="Token created. Copy it now; the full value is shown only once.";loadApiTokens()}.onFailure{_message.value=it.message?:"Could not create API token"} }
    fun revokeApiToken(id:String)=viewModelScope.launch { runCatching{AppGraph.api(getApplication()).revokeToken(id)}.onSuccess{_message.value="API token revoked";loadApiTokens()}.onFailure{_message.value=it.message?:"Could not revoke API token"} }
    fun clearNewApiToken(){_newApiToken.value=null}
    fun requestPasswordReset(email:String)=viewModelScope.launch { runCatching{AppGraph.api(getApplication()).requestPasswordReset(PasswordResetRequestBody(email.trim()))}.onSuccess{_message.value=it["message"]?:"If the address is registered, a reset link will be sent."}.onFailure{_message.value=it.message?:"Could not request a reset link"} }
    fun changePassword(current:String,next:String)=viewModelScope.launch { if(next.length<10){_message.value="Use at least 10 characters for the new password";return@launch};runCatching{AppGraph.api(getApplication()).changePassword(PasswordChangeBody(current,next))}.onSuccess{tokens.clear();_signedIn.value=false;_message.value="Password changed. Sign in again with the new password."}.onFailure{_message.value=it.message?:"Could not change password"} }
    fun deleteAccount(password:String)=viewModelScope.launch { runCatching{AppGraph.api(getApplication()).deleteAccount(AccountDeleteBody(password))}.onSuccess{db.clearAllTables();tokens.clear();scheduleLocalBackup(getApplication(),false);File(getApplication<Application>().filesDir,"scheduled-backups").deleteRecursively();_signedIn.value=false;_message.value="Account and local app data deleted"}.onFailure{_message.value=it.message?:"Could not delete account"} }
    fun clearMessage(){_message.value=""}
    fun report(message:String){_message.value=message}
    override fun onCleared(){runCatching{connectivity.unregisterNetworkCallback(callback)};super.onCleared()}
}
