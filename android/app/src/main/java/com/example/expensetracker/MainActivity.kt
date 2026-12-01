package com.example.expensetracker

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) { super.onCreate(savedInstanceState); setContent { ExpenseHome() } }
}

@Composable
private fun ExpenseHome() {
    var tab by remember { mutableStateOf("Overview") }
    MaterialTheme {
        Scaffold(topBar = { TopAppBar(title = { Text("Pocket Ledger") }, actions = { Text("Offline", modifier=Modifier.padding(16.dp), color=MaterialTheme.colorScheme.primary) }) },
            bottomBar = { NavigationBar { listOf("Overview", "Activity", "Accounts", "Settings").forEach { item -> NavigationBarItem(selected=tab==item,onClick={tab=item},icon={Text(item.first().toString())},label={Text(item)}) } } }) { insets ->
            Column(Modifier.fillMaxSize().padding(insets).padding(20.dp)) {
                Text("Good day", style=MaterialTheme.typography.titleMedium)
                Text("Your finances, at a glance", style=MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(20.dp))
                Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(20.dp)) { Text("TOTAL BALANCE", style=MaterialTheme.typography.labelMedium); Spacer(Modifier.height(8.dp)); Text("₹ 0.00", style=MaterialTheme.typography.headlineLarge); Text("INR · This month", style=MaterialTheme.typography.bodySmall) } }
                Spacer(Modifier.height(12.dp))
                Row(horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                    Card(Modifier.weight(1f)) { Column(Modifier.padding(16.dp)) { Text("Income"); Text("₹ 0.00", style=MaterialTheme.typography.titleLarge) } }
                    Card(Modifier.weight(1f)) { Column(Modifier.padding(16.dp)) { Text("Expenses"); Text("₹ 0.00", style=MaterialTheme.typography.titleLarge) } }
                }
                Spacer(Modifier.height(24.dp)); Text("Recent activity", style=MaterialTheme.typography.titleMedium); Spacer(Modifier.height(8.dp))
                Text("Transactions saved on this device will appear here.", style=MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.weight(1f))
                Button(onClick={tab="Activity"},modifier=Modifier.fillMaxWidth()) { Text("＋  Add transaction") }
            }
        }
    }
}
