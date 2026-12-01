package com.example.expensetracker.data

import android.content.Context
import com.google.gson.annotations.SerializedName
import retrofit2.http.*

data class Credentials(val email:String,val password:String)
data class RefreshRequest(val refresh_token:String)
data class AuthResponse(@SerializedName("access_token") val accessToken:String,@SerializedName("refresh_token") val refreshToken:String)
data class TransactionPayload(val kind:String,val amount:String,val currency:String,val occurred_at:String,@SerializedName("category_id") val categoryId:String?,@SerializedName("account_id") val accountId:String?,@SerializedName("to_account_id") val toAccountId:String?,val client_id:String,val notes:String)
data class SyncItem(val transaction_id:String?,val client_id:String,val base_version:Int?,val operation:String,val transaction:TransactionPayload?)
data class SyncResult(@SerializedName("client_id") val clientId:String,val status:String,@SerializedName("transaction_id") val transactionId:String?=null,val version:Int?=null,val server:ServerTransaction?=null)
data class PushResponse(val results:List<SyncResult>)
data class ServerTransaction(val id:String,val kind:String,val amount:String,val currency:String,val occurred_at:String,@SerializedName("category_id") val categoryId:String?,@SerializedName("account_id") val accountId:String?,@SerializedName("to_account_id") val toAccountId:String?,@SerializedName("client_id") val clientId:String?,val notes:String,val version:Int,val deleted_at:String?,val updated_at:String)
data class PullResponse(val transactions:List<ServerTransaction>,@SerializedName("next_since") val nextSince:String?,@SerializedName("next_offset") val nextOffset:Int=0,@SerializedName("has_more") val hasMore:Boolean=false)
data class CategoryDto(val id:String,val name:String,val kind:String,val color:String)
data class AccountDto(val id:String,val name:String,val kind:String,val currency:String,@SerializedName("opening_balance") val openingBalance:String="0.00")
data class CategoryBody(val name:String,val kind:String,val color:String)
data class AccountBody(val name:String,val kind:String,val currency:String,@SerializedName("opening_balance") val openingBalance:String)
data class ApiTokenBody(val name:String,val scopes:List<String>)
data class ApiTokenDto(val id:String,val name:String,val scopes:String,@SerializedName("created_at") val createdAt:String?,@SerializedName("expires_at") val expiresAt:String?,@SerializedName("last_used_at") val lastUsedAt:String?,val revoked:Boolean)
data class ApiTokenCreated(val id:String,val name:String,val scopes:String,val token:String)
data class PasswordResetRequestBody(val email:String)
data class PasswordChangeBody(@SerializedName("current_password") val currentPassword:String,@SerializedName("new_password") val newPassword:String)
data class AccountDeleteBody(val password:String)
data class UserSettingsDto(val currency:String="INR",@SerializedName("financial_year_start_month") val financialYearStartMonth:Int=4,@SerializedName("date_format") val dateFormat:String="dd/MM/yyyy",val theme:String="system",val notifications:Boolean=true)
 suspend fun synchronizeUserSettings(context:Context){val prefs=context.getSharedPreferences("user_settings",Context.MODE_PRIVATE);if(!prefs.getBoolean("pending_sync",false))return;val value=UserSettingsDto(prefs.getString("currency","INR")?:"INR",prefs.getInt("fy_month",4),prefs.getString("date_format","dd/MM/yyyy")?:"dd/MM/yyyy",prefs.getString("theme","system")?:"system",prefs.getBoolean("notifications",true));val saved=AppGraph.api(context).saveSettings(value);prefs.edit().putString("currency",saved.currency).putInt("fy_month",saved.financialYearStartMonth).putString("date_format",saved.dateFormat).putString("theme",saved.theme).putBoolean("notifications",saved.notifications).putBoolean("pending_sync",false).apply()}
interface ExpenseApi {
    @POST("auth/register") suspend fun register(@Body body:Credentials):AuthResponse
    @POST("auth/login") suspend fun login(@Body body:Credentials):AuthResponse
    @POST("auth/refresh") suspend fun refresh(@Body body:RefreshRequest):AuthResponse
    @GET("settings") suspend fun settings():UserSettingsDto
    @PUT("settings") suspend fun saveSettings(@Body body:UserSettingsDto):UserSettingsDto
    @GET("categories") suspend fun categories():List<CategoryDto>
    @POST("categories") suspend fun createCategory(@Body body:CategoryBody):CategoryDto
    @PUT("categories/{id}") suspend fun updateCategory(@Path("id") id:String,@Body body:CategoryBody):CategoryDto
    @DELETE("categories/{id}") suspend fun archiveCategory(@Path("id") id:String)
    @GET("accounts") suspend fun accounts():List<AccountDto>
    @POST("tokens") suspend fun createToken(@Body body:ApiTokenBody):ApiTokenCreated
    @GET("tokens") suspend fun tokens():List<ApiTokenDto>
    @DELETE("tokens/{id}") suspend fun revokeToken(@Path("id") id:String)
    @POST("auth/password-reset/request") suspend fun requestPasswordReset(@Body body:PasswordResetRequestBody):Map<String,String>
    @POST("auth/change-password") suspend fun changePassword(@Body body:PasswordChangeBody):Map<String,Boolean>
    @retrofit2.http.HTTP(method="DELETE",path="auth/account",hasBody=true) suspend fun deleteAccount(@Body body:AccountDeleteBody):Map<String,Boolean>
    @POST("accounts") suspend fun createAccount(@Body body:AccountBody):AccountDto
    @PUT("accounts/{id}") suspend fun updateAccount(@Path("id") id:String,@Body body:AccountBody):AccountDto
    @DELETE("accounts/{id}") suspend fun archiveAccount(@Path("id") id:String)
    @POST("sync/push") suspend fun push(@Body items:List<SyncItem>):PushResponse
    @GET("sync/pull") suspend fun pull(@Query("since") since:String?=null,@Query("offset") offset:Int=0):PullResponse
}
