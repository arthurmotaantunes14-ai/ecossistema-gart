package app.gart.team

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Groups
import androidx.compose.material.icons.filled.Key
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

private val BgDark = Color(0xFF0D1117)
private val CardDark = Color(0xFF161B22)
private val BorderDark = Color(0xFF30363D)
private val AccentCyan = Color(0xFF38BDF8)
private val AccentPurple = Color(0xFFA78BFA)
private val AccentGreen = Color(0xFF34D399)
private val AccentYellow = Color(0xFFFBBF24)
private val AccentRed = Color(0xFFF87171)

private val TeamDarkScheme = darkColorScheme(
    primary = AccentCyan,
    secondary = AccentPurple,
    background = BgDark,
    surface = CardDark,
    onBackground = Color(0xFFE6EDF3),
    onSurface = Color(0xFFE6EDF3)
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val storage = TeamStorage(applicationContext)
        setContent {
            MaterialTheme(colorScheme = TeamDarkScheme) {
                TeamDashboardScreen(storage)
            }
        }
    }
}

private fun nowTime(): String = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date())

@Composable
fun TeamDashboardScreen(storage: TeamStorage) {
    val scope = rememberCoroutineScope()
    var selectedTab by remember { mutableIntStateOf(0) }
    var promptInput by remember { mutableStateOf("") }
    var apiKeyInput by remember { mutableStateOf(storage.getApiKey()) }
    var isKeyActive by remember { mutableStateOf(storage.isKeyActivated()) }
    var keyStatusMsg by remember {
        mutableStateOf(
            if (storage.isKeyActivated()) "Chave ativa e pronta para uso ✓"
            else "Cole sua chave Gemini na aba Chave para ativar."
        )
    }
    var isTestingKey by remember { mutableStateOf(false) }
    var directPermission by remember { mutableStateOf(storage.isDirectPermission()) }

    var currentChat by remember { mutableStateOf(storage.getCurrentChat()) }
    var chatList by remember { mutableStateOf(storage.listChats()) }
    var feedItems by remember { mutableStateOf(storage.loadFeed(currentChat)) }
    var filterAgentName by remember { mutableStateOf<String?>(null) }
    var showNewChatDialog by remember { mutableStateOf(false) }
    var newChatName by remember { mutableStateOf("") }

    val runtimes = remember {
        mutableStateMapOf<String, AgentRuntime>().apply {
            TEAM_ROSTER.forEach { put(it.id, AgentRuntime(it)) }
        }
    }

    fun appendFeed(author: String, emoji: String, title: String, body: String, kind: String) {
        val updated = feedItems + FeedItem(
            id = System.currentTimeMillis() + feedItems.size,
            timestamp = nowTime(),
            author = author,
            emoji = emoji,
            title = title,
            body = body,
            kind = kind
        )
        feedItems = updated
        storage.saveFeed(currentChat, updated)
    }

    fun updateAgent(id: String, state: AgentState, activity: String, output: String? = null, addTokens: Int = 0) {
        val cur = runtimes[id] ?: return
        runtimes[id] = cur.copy(
            state = state,
            activity = activity,
            lastOutput = output ?: cur.lastOutput,
            tokens = cur.tokens + addTokens
        )
    }

    fun switchChat(name: String) {
        val clean = name.trim().ifBlank { "principal" }
        storage.ensureChatExists(clean)
        storage.setCurrentChat(clean)
        currentChat = clean
        chatList = storage.listChats()
        feedItems = storage.loadFeed(clean)
        filterAgentName = null
    }

    fun submitShortPrompt(rawText: String) {
        val text = rawText.trim()
        if (text.isBlank()) return
        val key = storage.getApiKey()
        if (key.isBlank() || !isKeyActive) {
            selectedTab = 2
            appendFeed("Sistema", "🔑", "Chave necessária", "Ative sua chave de API na aba Chave antes de enviar.", "error")
            return
        }

        promptInput = ""
        appendFeed("Você", "👤", "Pedido curto", text, "user")

        val historyCtx = feedItems.takeLast(8).joinToString("\n") { "- [${it.author}]: ${it.body.take(180)}" }

        scope.launch {
            updateAgent("prompter", AgentState.ENHANCING, "Melhorando seu pedido...")
            try {
                val (plan, pTokens) = GeminiTeamClient.runPrompter(key, text, historyCtx)
                updateAgent(
                    "prompter",
                    AgentState.DONE,
                    "Enviado para ${plan.dispatches.size} agentes",
                    output = plan.enhancedPrompt,
                    addTokens = pTokens
                )
                val targetNames = plan.dispatches.mapNotNull { ROSTER_BY_ID[it.agentId]?.let { p -> "${p.emoji} ${p.name}" } }
                appendFeed(
                    "Prompter",
                    "✨",
                    "Prompt Melhorado → ${targetNames.joinToString(", ")}",
                    "${plan.summaryPt}\n\n${plan.enhancedPrompt}",
                    "prompter"
                )

                for (dispatch in plan.dispatches) {
                    val profile = ROSTER_BY_ID[dispatch.agentId] ?: continue
                    launch {
                        updateAgent(profile.id, AgentState.THINKING, dispatch.reason)
                        try {
                            updateAgent(profile.id, AgentState.WORKING, "Executando tarefa...")
                            val res = GeminiTeamClient.runSpecialist(key, profile, dispatch.taskPrompt, historyCtx)
                            updateAgent(
                                profile.id,
                                AgentState.DONE,
                                "Resposta entregue",
                                output = res.text,
                                addTokens = res.tokens
                            )
                            appendFeed(
                                profile.name,
                                profile.emoji,
                                "${profile.name} • ${profile.role}",
                                res.text,
                                "agent"
                            )
                        } catch (e: Exception) {
                            updateAgent(profile.id, AgentState.ERROR, "Erro: ${e.message?.take(36)}")
                            appendFeed(profile.name, "❌", "Erro em ${profile.name}", e.message ?: "Falha", "error")
                        }
                    }
                }
            } catch (e: Exception) {
                updateAgent("prompter", AgentState.ERROR, "Falha no Prompter")
                appendFeed("Prompter", "❌", "Erro no Prompter", e.message ?: "Falha na API", "error")
            }
        }
    }

    val activeCount = runtimes.values.count {
        it.state == AgentState.ENHANCING || it.state == AgentState.THINKING || it.state == AgentState.WORKING
    }
    val totalTokens = runtimes.values.sumOf { it.tokens }

    Scaffold(
        containerColor = BgDark,
        topBar = {
            Surface(color = CardDark, tonalElevation = 4.dp) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = 16.dp, end = 12.dp, top = 40.dp, bottom = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.AutoAwesome, contentDescription = null, tint = AccentCyan, modifier = Modifier.size(22.dp))
                        Spacer(Modifier.width(8.dp))
                        Column {
                            Text("Team", fontWeight = FontWeight.Bold, fontSize = 18.sp, color = Color.White)
                            Text("Chat: $currentChat • $totalTokens tokens", fontSize = 11.sp, color = Color(0xFF8B949E))
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Surface(
                            shape = RoundedCornerShape(50),
                            color = if (activeCount > 0) AccentCyan.copy(alpha = 0.16f) else Color(0xFF21262D)
                        ) {
                            Text(
                                "$activeCount/10",
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = if (activeCount > 0) AccentCyan else Color(0xFF8B949E)
                            )
                        }
                        Box(
                            modifier = Modifier
                                .size(10.dp)
                                .clip(CircleShape)
                                .background(if (isKeyActive) AccentGreen else AccentRed)
                                .clickable { selectedTab = 2 }
                        )
                    }
                }
            }
        },
        bottomBar = {
            Column(modifier = Modifier.imePadding()) {
                if (selectedTab != 2) {
                    Surface(color = CardDark, border = BorderStroke(1.dp, BorderDark)) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 10.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            OutlinedTextField(
                                value = promptInput,
                                onValueChange = { promptInput = it },
                                modifier = Modifier.weight(1f),
                                placeholder = {
                                    Text("Peça algo curto pro Prompter...", fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                },
                                singleLine = true,
                                keyboardOptions = KeyboardOptions(
                                    capitalization = KeyboardCapitalization.Sentences,
                                    autoCorrectEnabled = true
                                ),
                                colors = OutlinedTextFieldDefaults.colors(
                                    focusedBorderColor = AccentCyan,
                                    unfocusedBorderColor = BorderDark
                                ),
                                shape = RoundedCornerShape(14.dp)
                            )
                            Spacer(Modifier.width(6.dp))
                            IconButton(
                                onClick = { submitShortPrompt(promptInput) },
                                modifier = Modifier
                                    .size(48.dp)
                                    .clip(CircleShape)
                                    .background(AccentCyan)
                            ) {
                                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Enviar", tint = BgDark)
                            }
                        }
                    }
                }
                NavigationBar(containerColor = CardDark) {
                    NavigationBarItem(
                        selected = selectedTab == 0,
                        onClick = { selectedTab = 0 },
                        icon = { Icon(Icons.Default.Groups, contentDescription = null) },
                        label = { Text("Time (10)") }
                    )
                    NavigationBarItem(
                        selected = selectedTab == 1,
                        onClick = { selectedTab = 1 },
                        icon = { Icon(Icons.Default.Forum, contentDescription = null) },
                        label = { Text("Feed") }
                    )
                    NavigationBarItem(
                        selected = selectedTab == 2,
                        onClick = { selectedTab = 2 },
                        icon = { Icon(Icons.Default.Key, contentDescription = null) },
                        label = { Text("Chave") }
                    )
                }
            }
        }
    ) { innerPadding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            when (selectedTab) {
                0 -> AgentsGridTab(
                    runtimes = TEAM_ROSTER.map { runtimes[it.id] ?: AgentRuntime(it) },
                    onAgentClick = { agent ->
                        filterAgentName = agent.profile.name
                        selectedTab = 1
                    }
                )
                1 -> FeedTab(
                    feedItems = if (filterAgentName == null) feedItems else feedItems.filter { it.author == filterAgentName || it.kind == "prompter" },
                    chats = chatList,
                    currentChat = currentChat,
                    filterAgentName = filterAgentName,
                    onClearFilter = { filterAgentName = null },
                    onSelectChat = { switchChat(it) },
                    onNewChat = { showNewChatDialog = true }
                )
                2 -> KeyAndSettingsTab(
                    apiKeyInput = apiKeyInput,
                    onApiKeyChange = { apiKeyInput = it },
                    isKeyActive = isKeyActive,
                    isTestingKey = isTestingKey,
                    keyStatusMsg = keyStatusMsg,
                    directPermission = directPermission,
                    onToggleDirectPermission = {
                        directPermission = it
                        storage.setDirectPermission(it)
                    },
                    onActivateClick = {
                        isTestingKey = true
                        keyStatusMsg = "Testando e ativando chave..."
                        scope.launch {
                            val (ok, msg) = GeminiTeamClient.testAndActivateKey(apiKeyInput)
                            isTestingKey = false
                            isKeyActive = ok
                            keyStatusMsg = msg
                            storage.saveApiKey(apiKeyInput, ok)
                        }
                    }
                )
            }
        }
    }

    if (showNewChatDialog) {
        AlertDialog(
            onDismissRequest = { showNewChatDialog = false },
            containerColor = CardDark,
            title = { Text("Novo Chat", color = Color.White) },
            text = {
                OutlinedTextField(
                    value = newChatName,
                    onValueChange = { newChatName = it },
                    label = { Text("Nome do chat (ex: video, app)") },
                    singleLine = true
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    if (newChatName.isNotBlank()) {
                        switchChat(newChatName)
                        newChatName = ""
                    }
                    showNewChatDialog = false
                }) { Text("Criar", color = AccentCyan) }
            },
            dismissButton = {
                TextButton(onClick = { showNewChatDialog = false }) { Text("Cancelar") }
            }
        )
    }
}

@Composable
private fun AgentsGridTab(
    runtimes: List<AgentRuntime>,
    onAgentClick: (AgentRuntime) -> Unit
) {
    LazyVerticalGrid(
        columns = GridCells.Fixed(2),
        contentPadding = PaddingValues(10.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
        modifier = Modifier.fillMaxSize()
    ) {
        items(runtimes, key = { it.profile.id }) { rt ->
            val stateColor = when (rt.state) {
                AgentState.IDLE -> Color(0xFF8B949E)
                AgentState.ENHANCING -> AccentPurple
                AgentState.THINKING -> AccentCyan
                AgentState.WORKING -> AccentYellow
                AgentState.DONE -> AccentGreen
                AgentState.ERROR -> AccentRed
            }
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onAgentClick(rt) },
                colors = CardDefaults.cardColors(containerColor = CardDark),
                border = BorderStroke(1.dp, if (rt.state == AgentState.IDLE) BorderDark else stateColor.copy(alpha = 0.6f)),
                shape = RoundedCornerShape(14.dp)
            ) {
                Column(modifier = Modifier.padding(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            "${rt.profile.emoji} ${rt.profile.name}",
                            fontWeight = FontWeight.Bold,
                            fontSize = 13.sp,
                            color = Color.White,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            "${rt.tokens}t",
                            fontSize = 10.sp,
                            color = Color(0xFF8B949E)
                        )
                    }
                    Spacer(Modifier.height(4.dp))
                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = stateColor.copy(alpha = 0.16f)
                    ) {
                        Text(
                            rt.state.label,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            color = stateColor
                        )
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(
                        rt.activity,
                        fontSize = 11.sp,
                        color = Color(0xFFC9D1D9),
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        lineHeight = 14.sp
                    )
                }
            }
        }
    }
}

@Composable
private fun FeedTab(
    feedItems: List<FeedItem>,
    chats: List<String>,
    currentChat: String,
    filterAgentName: String?,
    onClearFilter: () -> Unit,
    onSelectChat: (String) -> Unit,
    onNewChat: () -> Unit
) {
    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState())
                .padding(horizontal = 10.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            FilterChip(
                selected = false,
                onClick = onNewChat,
                label = { Text("+ Novo") },
                leadingIcon = { Icon(Icons.Default.Add, contentDescription = null, modifier = Modifier.size(16.dp)) }
            )
            chats.forEach { chat ->
                FilterChip(
                    selected = chat == currentChat,
                    onClick = { onSelectChat(chat) },
                    label = { Text(chat) }
                )
            }
            if (filterAgentName != null) {
                FilterChip(
                    selected = true,
                    onClick = onClearFilter,
                    label = { Text("Filtro: $filterAgentName ✕") }
                )
            }
        }

        if (feedItems.isEmpty()) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text(
                    "Mande um pedido curto lá embaixo!\nO Prompter vai melhorar e distribuir pro time.",
                    color = Color(0xFF8B949E),
                    fontSize = 14.sp
                )
            }
        } else {
            LazyColumn(
                contentPadding = PaddingValues(10.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxSize()
            ) {
                items(feedItems, key = { it.id }) { item ->
                    val border = when (item.kind) {
                        "prompter" -> AccentPurple.copy(alpha = 0.7f)
                        "agent" -> AccentGreen.copy(alpha = 0.5f)
                        "error" -> AccentRed.copy(alpha = 0.7f)
                        else -> BorderDark
                    }
                    Card(
                        colors = CardDefaults.cardColors(containerColor = CardDark),
                        border = BorderStroke(1.dp, border),
                        shape = RoundedCornerShape(14.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(12.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text(
                                    "${item.emoji} ${item.title}",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 13.sp,
                                    color = Color.White,
                                    modifier = Modifier.weight(1f)
                                )
                                Text(item.timestamp, fontSize = 10.sp, color = Color(0xFF8B949E))
                            }
                            Spacer(Modifier.height(6.dp))
                            Text(item.body, fontSize = 13.sp, color = Color(0xFFE6EDF3), lineHeight = 18.sp)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun KeyAndSettingsTab(
    apiKeyInput: String,
    onApiKeyChange: (String) -> Unit,
    isKeyActive: Boolean,
    isTestingKey: Boolean,
    keyStatusMsg: String,
    directPermission: Boolean,
    onToggleDirectPermission: (Boolean) -> Unit,
    onActivateClick: () -> Unit
) {
    var showKey by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Card(
            colors = CardDefaults.cardColors(containerColor = CardDark),
            border = BorderStroke(1.dp, if (isKeyActive) AccentGreen.copy(alpha = 0.6f) else BorderDark),
            shape = RoundedCornerShape(16.dp)
        ) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        if (isKeyActive) Icons.Default.CheckCircle else Icons.Default.Key,
                        contentDescription = null,
                        tint = if (isKeyActive) AccentGreen else AccentCyan
                    )
                    Spacer(Modifier.width(8.dp))
                    Text("Chave da API Gemini", fontWeight = FontWeight.Bold, fontSize = 16.sp, color = Color.White)
                }

                Text(
                    "Cole qualquer chave Gemini (AQ... ou AIza...) criada no Google AI Studio e toque em Ativar.",
                    fontSize = 12.sp,
                    color = Color(0xFF8B949E)
                )

                OutlinedTextField(
                    value = apiKeyInput,
                    onValueChange = onApiKeyChange,
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("API Key") },
                    singleLine = true,
                    visualTransformation = if (showKey) VisualTransformation.None else PasswordVisualTransformation(),
                    trailingIcon = {
                        TextButton(onClick = { showKey = !showKey }) {
                            Text(if (showKey) "Ocultar" else "Ver", fontSize = 12.sp)
                        }
                    }
                )

                Button(
                    onClick = onActivateClick,
                    enabled = !isTestingKey,
                    modifier = Modifier.fillMaxWidth(),
                    colors = ButtonDefaults.buttonColors(containerColor = AccentCyan, contentColor = BgDark),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    if (isTestingKey) {
                        CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = BgDark)
                        Spacer(Modifier.width(8.dp))
                        Text("Ativando...")
                    } else {
                        Text("Salvar & Ativar Chave", fontWeight = FontWeight.Bold)
                    }
                }

                Text(
                    keyStatusMsg,
                    fontSize = 12.sp,
                    color = if (isKeyActive) AccentGreen else AccentYellow
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = CardDark),
            border = BorderStroke(1.dp, BorderDark),
            shape = RoundedCornerShape(16.dp)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Permissão Direta", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = Color.White)
                    Text(
                        "Deixa os agentes executarem sem ficar pedindo confirmação toda hora.",
                        fontSize = 12.sp,
                        color = Color(0xFF8B949E)
                    )
                }
                Switch(checked = directPermission, onCheckedChange = onToggleDirectPermission)
            }
        }
    }
}
