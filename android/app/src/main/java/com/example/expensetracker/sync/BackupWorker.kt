package com.example.expensetracker.sync

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.example.expensetracker.data.ExpenseDatabase
import com.example.expensetracker.data.LocalBackupManager

class BackupWorker(context:Context,params:WorkerParameters):CoroutineWorker(context,params) {
    override suspend fun doWork():Result = try { LocalBackupManager(applicationContext,ExpenseDatabase.get(applicationContext)).saveScheduledCopy();Result.success() } catch(_:Exception) {
        applicationContext.getSharedPreferences("backup_history",Context.MODE_PRIVATE).edit().putString("last_status","failed").apply()
        if(runAttemptCount<5)Result.retry() else Result.failure()
    }
}
