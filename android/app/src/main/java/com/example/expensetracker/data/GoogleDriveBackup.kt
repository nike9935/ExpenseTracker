package com.example.expensetracker.data

import com.google.gson.Gson
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.net.URLEncoder

data class DriveBackupFile(val id: String, val name: String, val modifiedTime: String?)

/** Accesses only this app's hidden Drive appDataFolder. OAuth is granted by Google Identity. */
class GoogleDriveBackup {
    private val http = OkHttpClient()
    private val gson = Gson()

    fun list(accessToken: String): List<DriveBackupFile> {
        val request = Request.Builder()
            .url("https://www.googleapis.com/drive/v3/files?spaces=appDataFolder&pageSize=100&orderBy=modifiedTime%20desc&fields=files(id,name,modifiedTime,mimeType)")
            .header("Authorization", "Bearer $accessToken").get().build()
        http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("Drive could not list backups (${response.code})")
            val files = JSONObject(response.body?.string().orEmpty()).optJSONArray("files")
            return (0 until (files?.length() ?: 0)).mapNotNull { index ->
                val item = files?.optJSONObject(index) ?: return@mapNotNull null
                if (item.optString("mimeType") != "application/json") return@mapNotNull null
                DriveBackupFile(item.optString("id"), item.optString("name"), item.optString("modifiedTime").ifBlank { null })
            }
        }
    }

    fun upload(accessToken: String, json: String): String {
        val metadata = """{"name":"pocket-ledger-${System.currentTimeMillis()}.json","mimeType":"application/json","parents":["appDataFolder"]}"""
        val multipart = MultipartBody.Builder("drive-upload-boundary")
            .setType("multipart/related".toMediaType())
            .addPart(metadata.toRequestBody("application/json; charset=utf-8".toMediaType()))
            .addPart(json.toRequestBody("application/json; charset=utf-8".toMediaType()))
            .build()
        val request = Request.Builder().url("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&fields=id,name")
            .header("Authorization", "Bearer $accessToken").post(multipart).build()
        http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("Drive backup upload failed (${response.code})")
            return JSONObject(response.body?.string().orEmpty()).optString("name", "Backup uploaded")
        }
    }

    fun download(accessToken: String, fileId: String): String {
        require(fileId.matches(Regex("[A-Za-z0-9_-]+"))) { "Invalid Drive file id" }
        val encoded = URLEncoder.encode(fileId, Charsets.UTF_8.name())
        val request = Request.Builder().url("https://www.googleapis.com/drive/v3/files/$encoded?alt=media")
            .header("Authorization", "Bearer $accessToken").get().build()
        http.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("Drive backup download failed (${response.code})")
            val body = response.body?.string().orEmpty()
            require(body.toByteArray().size <= 20 * 1024 * 1024) { "Drive backup exceeds 20 MB" }
            return body.also { require(runCatching { org.json.JSONObject(it).optInt("schema_version") == 1 }.getOrDefault(false)) { "Invalid or unsupported backup file" } }
        }
    }
}
