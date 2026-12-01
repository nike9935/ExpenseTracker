package com.example.expensetracker.sync

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.example.expensetracker.data.AppGraph
import com.example.expensetracker.data.ExpenseDatabase
import com.example.expensetracker.data.ExpenseRepository
import com.example.expensetracker.data.synchronizeUserSettings
import com.example.expensetracker.security.SecureTokenStore

class SyncWorker(context:Context,params:WorkerParameters):CoroutineWorker(context,params) {
    override suspend fun doWork():Result {
        if(SecureTokenStore(applicationContext).access()==null)return Result.success()
        return try {
            synchronizeUserSettings(applicationContext)
            ExpenseRepository(ExpenseDatabase.get(applicationContext),AppGraph.api(applicationContext)).synchronize()
            Result.success()
        } catch(_:Exception) { if(runAttemptCount<5)Result.retry() else Result.failure() }
    }
}
