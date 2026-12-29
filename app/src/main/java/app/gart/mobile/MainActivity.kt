package app.gart.mobile

import android.Manifest
import android.app.Activity
import android.app.AlarmManager
import android.app.AlertDialog
import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.text.InputType
import android.util.Base64
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseUser
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.text.ParsePosition
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID

class MainActivity : Activity() {
    private lateinit var root: LinearLayout
    private lateinit var chatPage: LinearLayout
    private lateinit var studioPage: LinearLayout
    private lateinit var agendaPage: LinearLayout
    private lateinit var accountPage: LinearLayout

    private lateinit var chatLines: LinearLayout
    private lateinit var chatScroll: ScrollView
    private lateinit var keyStatus: TextView
    private lateinit var modeToggleBtn: Button
    private lateinit var primaryBarBtn: Button
    private lateinit var secondaryBarBtn: Button
    private lateinit var accountPill: TextView
    private lateinit var messageField: EditText
    private lateinit var imageStatus: TextView
    private lateinit var voiceOutputButton: Button

    private lateinit var agendaSummary: TextView
    private lateinit var agendaRows: LinearLayout
    private lateinit var docsListContainer: LinearLayout
    private lateinit var studioStatus: TextView
    private lateinit var accountCardBody: LinearLayout

    private lateinit var chatNav: Button
    private lateinit var studioNav: Button
    private lateinit var agendaNav: Button
    private lateinit var accountNav: Button

    private var apiKey = ""
    private var useLocalAi = true
    private lateinit var localLlm: LocalLlmManager
    private var selectedImageUri: Uri? = null
    private var voiceOutputEnabled = false
    private var textToSpeech: TextToSpeech? = null
    private var selectedFormat = "pptx"
    private var selectedLength = "Padrão"
    private val formatButtons = LinkedHashMap<String, Button>()
    private val lengthButtons = LinkedHashMap<String, Button>()

    private lateinit var messages: JSONArray
    private val systemPrompt =
        "Você é o Arth, um assistente prestativo. Responda em português, com clareza e sem enrolar. " +
            "Você pode criar lembretes na agenda local (create_reminder) quando o usuário pedir explicitamente com título, data e horário. " +
            "Você também pode gerar arquivos reais no aparelho (create_document): slides PowerPoint (pptx), PDF (pdf), documento Word (docx), planilha (csv), apresentação web interativa (html), markdown (md) ou texto (txt). " +
            "Quando o usuário pedir para criar/gerar slides, PDF, documento, planilha, apresentação, resumo em arquivo ou notas, chame create_document automaticamente e depois explique brevemente o que foi criado. " +
            "Nunca diga que criou um lembrete ou arquivo se a ferramenta não confirmar. " +
            "Quando receber resultados de busca, cite links e compare exatamente a mesma versão do produto, incluindo frete e data da consulta; não invente preços nem disponibilidade. " +
            "Se o usuário usar @celular, trate como comando para recursos desta versão Android (agenda e geração de documentos)."
    private var sending = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        UiTheme.apply(this)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            window.statusBarColor = UiTheme.bg
            window.navigationBarColor = UiTheme.surface
        }
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = if (UiTheme.isDark) {
            0
        } else {
            (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR else 0) or
                (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR else 0)
        }

        createNotificationChannel()
        ReminderScheduler.restore(this)
        apiKey = SecureStore.read(this, "groq_api_key").orEmpty()
        useLocalAi = getSharedPreferences("arth_local_ai", MODE_PRIVATE).getBoolean("use_local_ai", true)
        localLlm = LocalLlmManager(this)
        textToSpeech = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) textToSpeech?.language = Locale("pt", "BR")
        }
        messages = loadMessages()
        ensureChatMetadata()
        buildShell()
        startSyncIfAllowed()
        refreshAccountUi()
        if (useLocalAi) {
            localLlm.getActiveModelPath()?.let { path ->
                localLlm.loadModel(path, localSystemPrompt()) { _, _ ->
                    updateKeyStatus()
                }
            }
        }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 301)
        }
    }

    // =========================================================================
    // Shell & Navigation
    // =========================================================================
    private fun buildShell() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(UiTheme.bg)
        }

        // Branded top header
        val header = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(10), dp(16), dp(8))
        }
        val icon = ImageView(this).apply {
            setImageResource(R.drawable.ic_arth)
        }
        header.addView(icon, LinearLayout.LayoutParams(dp(36), dp(36)))

        val brand = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10), 0, 0, 0)
        }
        brand.addView(UiTheme.label(this, "Arth", 20f, UiTheme.textPrimary, true))
        brand.addView(UiTheme.label(this, "IA Local · Slides · PDF · Agenda", 11f, UiTheme.textMuted, false))
        header.addView(brand, LinearLayout.LayoutParams(0, -2, 1f))

        accountPill = UiTheme.label(this, "Entrar", 12f, UiTheme.primary, true).apply {
            background = UiTheme.rounded(this@MainActivity, UiTheme.surfaceMuted, 20, UiTheme.borderAccent, 1)
            setPadding(dp(12), dp(6), dp(12), dp(6))
            gravity = Gravity.CENTER
            setOnClickListener {
                showPage(accountPage)
                refreshAccountUi()
            }
        }
        header.addView(accountPill, LinearLayout.LayoutParams(-2, -2))

        val prefBtn = UiTheme.button(this, "⚙", UiTheme.surface, UiTheme.textSecondary, 12, UiTheme.border) {
            showPreferencesDialog()
        }
        val prefParams = LinearLayout.LayoutParams(dp(36), dp(34)).apply { leftMargin = dp(8) }
        header.addView(prefBtn, prefParams)

        root.addView(header, LinearLayout.LayoutParams(-1, -2))

        // Pages container
        val contentHost = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(2), dp(14), dp(8))
        }
        chatPage = buildChatPage()
        studioPage = buildStudioPage()
        agendaPage = buildAgendaPage()
        accountPage = buildAccountPage()
        contentHost.addView(chatPage, LinearLayout.LayoutParams(-1, 0, 1f))
        contentHost.addView(studioPage, LinearLayout.LayoutParams(-1, 0, 1f))
        contentHost.addView(agendaPage, LinearLayout.LayoutParams(-1, 0, 1f))
        contentHost.addView(accountPage, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(contentHost, LinearLayout.LayoutParams(-1, 0, 1f))

        // Bottom navigation bar
        val navDivider = View(this).apply { setBackgroundColor(UiTheme.border) }
        root.addView(navDivider, LinearLayout.LayoutParams(-1, dp(1)))

        val bottomNav = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setBackgroundColor(UiTheme.surface)
            setPadding(dp(10), dp(8), dp(10), dp(10))
        }
        chatNav = navButton("Chat") { showPage(chatPage) }
        studioNav = navButton("Criar") { showPage(studioPage); refreshDocsList() }
        agendaNav = navButton("Agenda") { showPage(agendaPage); refreshAgenda() }
        accountNav = navButton("Conta") { showPage(accountPage); refreshAccountUi() }
        listOf(chatNav, studioNav, agendaNav, accountNav).forEach { btn ->
            val p = LinearLayout.LayoutParams(0, dp(42), 1f).apply {
                leftMargin = dp(3); rightMargin = dp(3)
            }
            bottomNav.addView(btn, p)
        }
        root.addView(bottomNav, LinearLayout.LayoutParams(-1, -2))

        showPage(chatPage)
        setContentView(root)
        updateKeyStatus()
        restoreChatLines()
    }

    private fun showPage(page: LinearLayout) {
        chatPage.visibility = if (page === chatPage) View.VISIBLE else View.GONE
        studioPage.visibility = if (page === studioPage) View.VISIBLE else View.GONE
        agendaPage.visibility = if (page === agendaPage) View.VISIBLE else View.GONE
        accountPage.visibility = if (page === accountPage) View.VISIBLE else View.GONE

        val pairs = listOf(
            chatNav to (page === chatPage),
            studioNav to (page === studioPage),
            agendaNav to (page === agendaPage),
            accountNav to (page === accountPage)
        )
        pairs.forEach { (btn, active) ->
            btn.setTextColor(if (active) Color.WHITE else UiTheme.textSecondary)
            btn.background = UiTheme.rounded(
                this,
                if (active) UiTheme.primary else Color.TRANSPARENT,
                14
            )
        }
    }

    // =========================================================================
    // Page 1: Chat
    // =========================================================================
    private fun buildChatPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }

        val apiBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(7), dp(8), dp(7))
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 16, UiTheme.border, 1)
        }
        keyStatus = UiTheme.label(this, "", 11.5f, UiTheme.textSecondary, true)
        apiBar.addView(keyStatus, LinearLayout.LayoutParams(0, -2, 1f))
        modeToggleBtn = UiTheme.button(this, "Local", UiTheme.surfaceMuted, UiTheme.primary, 10, UiTheme.borderAccent) {
            toggleAiMode()
        }
        apiBar.addView(modeToggleBtn, LinearLayout.LayoutParams(-2, dp(32)))
        primaryBarBtn = UiTheme.button(this, "Modelos", UiTheme.surfaceNeutral, UiTheme.textPrimary, 10, UiTheme.border) {
            if (useLocalAi) showLocalModelsDialog() else showApiKeyDialog()
        }
        apiBar.addView(primaryBarBtn, LinearLayout.LayoutParams(-2, dp(32)).apply { leftMargin = dp(5) })
        secondaryBarBtn = UiTheme.primaryButton(this, "Novo", 10) {
            onSecondaryBarClick()
        }
        apiBar.addView(secondaryBarBtn, LinearLayout.LayoutParams(-2, dp(32)).apply { leftMargin = dp(5) })
        page.addView(apiBar, LinearLayout.LayoutParams(-1, -2))

        chatScroll = ScrollView(this).apply {
            clipToPadding = false
            isFillViewport = true
        }
        chatLines = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(2), dp(12), dp(2), dp(14))
        }
        chatScroll.addView(chatLines)
        page.addView(chatScroll, LinearLayout.LayoutParams(-1, 0, 1f))

        imageStatus = UiTheme.label(this, "Imagem anexada · toque para remover", 12f, UiTheme.primary, true).apply {
            visibility = View.GONE
            background = UiTheme.rounded(this@MainActivity, UiTheme.surfaceMuted, 12, UiTheme.borderAccent, 1)
            setPadding(dp(12), dp(6), dp(12), dp(6))
            setOnClickListener { selectedImageUri = null; visibility = View.GONE }
        }
        val imgParams = LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(6) }
        page.addView(imageStatus, imgParams)

        val inputRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(6), dp(6), dp(6), dp(6))
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 26, UiTheme.border, 1)
        }
        inputRow.addView(UiTheme.button(this, "＋", UiTheme.surfaceNeutral, UiTheme.textPrimary, 18, Color.TRANSPARENT) {
            chooseImage()
        }, LinearLayout.LayoutParams(dp(38), dp(38)))

        messageField = EditText(this).apply {
            hint = "Peça slides, PDF, lembrete ou pergunte…"
            minLines = 1
            maxLines = 4
            textSize = 14.5f
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(UiTheme.textPrimary)
            setHintTextColor(UiTheme.textHint)
            background = null
            setPadding(dp(8), dp(8), dp(6), dp(8))
        }
        inputRow.addView(messageField, LinearLayout.LayoutParams(0, -2, 1f))

        inputRow.addView(UiTheme.button(this, "🎙", UiTheme.surfaceNeutral, UiTheme.textPrimary, 18, Color.TRANSPARENT) {
            startVoiceInput()
        }, LinearLayout.LayoutParams(dp(36), dp(38)))

        voiceOutputButton = UiTheme.button(this, "🔈", UiTheme.surfaceNeutral, UiTheme.textPrimary, 18, Color.TRANSPARENT) {
            toggleVoiceOutput()
        }
        val spkParams = LinearLayout.LayoutParams(dp(36), dp(38)).apply { leftMargin = dp(3) }
        inputRow.addView(voiceOutputButton, spkParams)

        val sendParams = LinearLayout.LayoutParams(dp(42), dp(40)).apply { leftMargin = dp(4) }
        inputRow.addView(UiTheme.primaryButton(this, "➤", 20) { sendMessage() }, sendParams)

        page.addView(inputRow, LinearLayout.LayoutParams(-1, -2))
        return page
    }

    // =========================================================================
    // Page 2: Estúdio de Documentos (Slides, PDF, Word, Planilha, HTML, MD, TXT)
    // =========================================================================
    private fun buildStudioPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val scroll = ScrollView(this).apply { clipToPadding = false }
        val inner = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(4), 0, dp(16)) }

        // Hero card
        val hero = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = UiTheme.gradient(this@MainActivity, UiTheme.primary, UiTheme.accent, 20)
            setPadding(dp(18), dp(16), dp(18), dp(16))
        }
        hero.addView(UiTheme.label(this, "Estúdio de Documentos", 20f, Color.WHITE, true))
        hero.addView(UiTheme.label(
            this,
            "Gere apresentações, PDFs, documentos Word, planilhas e slides web direto no celular.",
            12.5f, Color.rgb(224, 231, 255), false
        ).apply { setPadding(0, dp(4), 0, 0) })
        inner.addView(hero, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(14) })

        // Format picker
        inner.addView(UiTheme.label(this, "1. Escolha o formato", 13f, UiTheme.textPrimary, true).apply {
            setPadding(dp(2), 0, 0, dp(8))
        })

        val formats = listOf(
            Triple("pptx", "Slides PPTX", "PowerPoint 16:9"),
            Triple("pdf", "Documento PDF", "A4 estilizado"),
            Triple("docx", "Word DOCX", "Editável"),
            Triple("csv", "Planilha CSV", "Excel / Sheets"),
            Triple("html", "Slides Web", "Interativo"),
            Triple("md", "Markdown", "Notas .md"),
            Triple("txt", "Texto TXT", "Simples")
        )
        val hScroll = HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false }
        val chipsRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        formatButtons.clear()
        formats.forEach { (key, title, _) ->
            val btn = UiTheme.button(this, title, UiTheme.surface, UiTheme.textPrimary, 14, UiTheme.border) {
                selectedFormat = key
                updateStudioSelection()
            }
            formatButtons[key] = btn
            chipsRow.addView(btn, LinearLayout.LayoutParams(-2, dp(42)).apply { rightMargin = dp(8) })
        }
        hScroll.addView(chipsRow)
        inner.addView(hScroll, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(14) })

        // Form card
        val formCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 18, UiTheme.border, 1)
            setPadding(dp(14), dp(14), dp(14), dp(14))
        }
        formCard.addView(UiTheme.label(this, "2. Tema ou título", 13f, UiTheme.textPrimary, true).apply {
            setPadding(0, 0, 0, dp(6))
        })
        val topicInput = UiTheme.inputField(this, "Ex.: Inteligência Artificial na Educação", true)
        formCard.addView(topicInput, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) })

        formCard.addView(UiTheme.label(this, "3. Detalhes e instruções (opcional)", 13f, UiTheme.textPrimary, true).apply {
            setPadding(0, 0, 0, dp(6))
        })
        val detailsInput = UiTheme.inputField(this, "Ex.: foco para ensino médio, tom objetivo, incluir exemplos…", false).apply {
            minLines = 3
            maxLines = 5
            gravity = Gravity.TOP
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        formCard.addView(detailsInput, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) })

        formCard.addView(UiTheme.label(this, "Extensão", 13f, UiTheme.textPrimary, true).apply {
            setPadding(0, 0, 0, dp(6))
        })
        val lenRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        lengthButtons.clear()
        listOf("Curto", "Padrão", "Completo").forEach { len ->
            val btn = UiTheme.button(this, len, UiTheme.surfaceNeutral, UiTheme.textSecondary, 12, UiTheme.border) {
                selectedLength = len
                updateStudioSelection()
            }
            lengthButtons[len] = btn
            lenRow.addView(btn, LinearLayout.LayoutParams(0, dp(38), 1f).apply { rightMargin = if (len == "Completo") 0 else dp(6) })
        }
        formCard.addView(lenRow, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(14) })

        studioStatus = UiTheme.label(this, "", 12f, UiTheme.primary, true).apply {
            visibility = View.GONE
            setPadding(0, 0, 0, dp(8))
        }
        formCard.addView(studioStatus)

        formCard.addView(UiTheme.primaryButton(this, "Gerar arquivo com Arth", 14) {
            val topic = topicInput.text.toString().trim()
            if (topic.isBlank()) {
                topicInput.error = "Informe um tema ou título"
                return@primaryButton
            }
            generateStudioDocument(selectedFormat, topic, detailsInput.text.toString().trim(), selectedLength)
        }, LinearLayout.LayoutParams(-1, dp(48)))

        inner.addView(formCard, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(18) })

        // Generated docs list
        inner.addView(UiTheme.label(this, "Arquivos gerados (Downloads/Arth)", 14f, UiTheme.textPrimary, true).apply {
            setPadding(dp(2), 0, 0, dp(8))
        })
        docsListContainer = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        inner.addView(docsListContainer, LinearLayout.LayoutParams(-1, -2))

        scroll.addView(inner)
        page.addView(scroll, LinearLayout.LayoutParams(-1, -1))
        updateStudioSelection()
        return page
    }

    private fun updateStudioSelection() {
        formatButtons.forEach { (key, btn) ->
            val active = key == selectedFormat
            btn.setTextColor(if (active) Color.WHITE else UiTheme.textPrimary)
            btn.background = UiTheme.rounded(
                this,
                if (active) UiTheme.primary else UiTheme.surface,
                14,
                if (active) UiTheme.primary else UiTheme.border,
                1
            )
        }
        lengthButtons.forEach { (key, btn) ->
            val active = key == selectedLength
            btn.setTextColor(if (active) UiTheme.primary else UiTheme.textSecondary)
            btn.background = UiTheme.rounded(
                this,
                if (active) UiTheme.surfaceMuted else UiTheme.surfaceNeutral,
                12,
                if (active) UiTheme.borderAccent else UiTheme.border,
                1
            )
        }
    }

    private fun generateStudioDocument(format: String, topic: String, details: String, length: String) {
        if (useLocalAi) {
            if (!localLlm.isReady) {
                UiTheme.dialogBuilder(this)
                    .setTitle("Modelo local necessário")
                    .setMessage("Baixe ou carregue um modelo local na aba Chat → Modelos (ou troque para Groq) antes de gerar arquivos.")
                    .setNegativeButton("Fechar", null)
                    .setPositiveButton("Abrir Modelos") { _, _ -> showLocalModelsDialog() }
                    .show()
                return
            }
        } else if (apiKey.isBlank()) {
            UiTheme.dialogBuilder(this)
                .setTitle("Chave Groq necessária")
                .setMessage("Configure sua chave Groq na aba Chat antes de gerar arquivos com IA.")
                .setPositiveButton("OK", null).show()
            return
        }
        studioStatus.visibility = View.VISIBLE
        studioStatus.setTextColor(UiTheme.primary)
        studioStatus.text = "Arth está criando seu arquivo ${format.uppercase(Locale.ROOT)}…"
        Thread {
            try {
                val content = requestDocumentContentFromGroq(format, topic, details, length)
                val doc = DocumentGenerator.generateFromStructuredText(
                    this, format, topic, "Gerado pelo Arth · $length", content
                )
                runOnUiThread {
                    studioStatus.setTextColor(UiTheme.success)
                    studioStatus.text = "Pronto! Salvo em ${doc.publicLocation}"
                    refreshDocsList()
                    showGeneratedDocDialog(doc)
                }
            } catch (e: Exception) {
                runOnUiThread {
                    studioStatus.setTextColor(UiTheme.danger)
                    studioStatus.text = "Erro: ${e.message ?: "Não consegui gerar o arquivo."}"
                }
            }
        }.start()
    }

    private fun requestDocumentContentFromGroq(format: String, topic: String, details: String, length: String): String {
        val countHint = when (length) {
            "Curto" -> "4 a 5"
            "Completo" -> "9 a 12"
            else -> "6 a 8"
        }
        val sys = when (format.lowercase(Locale.ROOT)) {
            "pptx", "html", "slide", "slides" ->
                "Responda APENAS com JSON válido (sem markdown, sem comentários): " +
                    "{\"slides\":[{\"title\":\"Título curto\",\"bullets\":[\"Ponto 1\",\"Ponto 2\",\"Ponto 3\"]}]}. " +
                    "Crie $countHint slides bem estruturados em português, claros e objetivos."
            "csv", "xlsx", "planilha" ->
                "Responda APENAS com JSON válido (sem markdown): " +
                    "{\"headers\":[\"Coluna 1\",\"Coluna 2\",\"Coluna 3\"],\"rows\":[[\"val\",\"val\",\"val\"]]}. " +
                    "Crie uma tabela completa, útil e bem organizada em português."
            "pdf", "docx", "md" ->
                "Responda APENAS com JSON válido (sem markdown): " +
                    "{\"sections\":[{\"heading\":\"Título da seção\",\"body\":\"Parágrafo claro e bem escrito.\",\"bullets\":[\"Item opcional\"]}]}. " +
                    "Crie $countHint seções bem escritas em português."
            else ->
                "Escreva um texto completo, bem organizado e sem markdown excessivo em português sobre o tema solicitado."
        }
        val userText = buildString {
            append("Tema: ").append(topic)
            if (details.isNotBlank()) append("\nInstruções extras: ").append(details)
            append("\nExtensão desejada: ").append(length)
        }
        if (useLocalAi && localLlm.isReady) {
            return localLlm.generateOnceSync(sys, userText)
        }
        val msgs = JSONArray()
            .put(JSONObject().put("role", "system").put("content", sys))
            .put(JSONObject().put("role", "user").put("content", userText))
        val body = JSONObject()
            .put("model", "openai/gpt-oss-20b")
            .put("messages", msgs)
            .put("temperature", 0.4)
        val raw = callGroqRaw(body)
        return JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content").trim()
    }

    private fun refreshDocsList() {
        if (!::docsListContainer.isInitialized) return
        docsListContainer.removeAllViews()
        val docs = DocumentGenerator.listDocs(this)
        if (docs.isEmpty()) {
            val empty = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 18, UiTheme.border, 1)
                setPadding(dp(20), dp(24), dp(20), dp(24))
            }
            empty.addView(UiTheme.label(this, "Nenhum arquivo gerado ainda", 15f, UiTheme.textPrimary, true).apply {
                gravity = Gravity.CENTER
            })
            empty.addView(UiTheme.label(this, "Escolha um formato acima ou peça no chat!", 12.5f, UiTheme.textMuted, false).apply {
                gravity = Gravity.CENTER; setPadding(0, dp(4), 0, 0)
            })
            docsListContainer.addView(empty)
            return
        }
        val df = SimpleDateFormat("dd/MM HH:mm", Locale("pt", "BR"))
        docs.forEach { doc ->
            docsListContainer.addView(
                buildDocCard(doc, df.format(Date(doc.createdAt)), true),
                LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) }
            )
        }
    }

    private fun buildDocCard(doc: GeneratedDoc, subtitleRight: String, allowDelete: Boolean): LinearLayout {
        val (badgeBg, badgeFg) = DocumentGenerator.formatBadgeColors(doc.format)
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 16, UiTheme.border, 1)
            setPadding(dp(14), dp(12), dp(14), dp(12))
        }
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        top.addView(UiTheme.badge(this, doc.format.uppercase(Locale.ROOT), badgeBg, badgeFg))
        val meta = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10), 0, 0, 0) }
        meta.addView(UiTheme.label(this, doc.title, 14f, UiTheme.textPrimary, true))
        meta.addView(UiTheme.label(this, "${DocumentGenerator.formatSize(doc.sizeBytes)} · $subtitleRight", 11.5f, UiTheme.textMuted, false))
        top.addView(meta, LinearLayout.LayoutParams(0, -2, 1f))
        card.addView(top)

        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, dp(10), 0, 0) }
        actions.addView(UiTheme.primaryButton(this, "Abrir", 10) {
            if (!DocumentGenerator.openDoc(this, doc)) {
                Toast.makeText(this, "Nenhum app encontrado para abrir .${doc.format}. Tente compartilhar.", Toast.LENGTH_LONG).show()
            }
        }, LinearLayout.LayoutParams(0, dp(36), 1f).apply { rightMargin = dp(6) })
        actions.addView(UiTheme.button(this, "Compartilhar", UiTheme.surfaceMuted, UiTheme.primary, 10, UiTheme.borderAccent) {
            DocumentGenerator.shareDoc(this, doc)
        }, LinearLayout.LayoutParams(0, dp(36), 1f).apply { rightMargin = if (allowDelete) dp(6) else 0 })
        if (allowDelete) {
            actions.addView(UiTheme.button(this, "Apagar", UiTheme.dangerBg, UiTheme.danger, 10, Color.TRANSPARENT) {
                DocumentGenerator.deleteDoc(this, doc.id)
                refreshDocsList()
            }, LinearLayout.LayoutParams(-2, dp(36)))
        }
        card.addView(actions)
        return card
    }

    private fun showGeneratedDocDialog(doc: GeneratedDoc) {
        UiTheme.dialogBuilder(this)
            .setTitle("Arquivo criado!")
            .setMessage("${doc.fileName}\nTamanho: ${DocumentGenerator.formatSize(doc.sizeBytes)}\nLocal: ${doc.publicLocation}")
            .setPositiveButton("Abrir") { _, _ -> DocumentGenerator.openDoc(this, doc) }
            .setNeutralButton("Compartilhar") { _, _ -> DocumentGenerator.shareDoc(this, doc) }
            .setNegativeButton("Fechar", null)
            .show()
    }

    // =========================================================================
    // Page 3: Agenda
    // =========================================================================
    private fun buildAgendaPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }

        val hero = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 20, UiTheme.border, 1)
            setPadding(dp(16), dp(14), dp(16), dp(14))
        }
        hero.addView(UiTheme.label(this, "Sua agenda", 21f, UiTheme.textPrimary, true))
        agendaSummary = UiTheme.label(this, "Carregando lembretes…", 13f, UiTheme.textMuted, false).apply {
            setPadding(0, dp(4), 0, dp(12))
        }
        hero.addView(agendaSummary)
        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        actions.addView(UiTheme.primaryButton(this, "＋ Novo lembrete", 12) { chooseDate() }, LinearLayout.LayoutParams(0, dp(42), 1f))
        val alarmParams = LinearLayout.LayoutParams(-2, dp(42)).apply { leftMargin = dp(8) }
        actions.addView(UiTheme.button(this, "Alertas exatos", UiTheme.surfaceMuted, UiTheme.primary, 12, UiTheme.borderAccent) {
            explainExactAlarms()
        }, alarmParams)
        hero.addView(actions)
        page.addView(hero, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) })

        val scroll = ScrollView(this).apply { clipToPadding = false }
        agendaRows = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        scroll.addView(agendaRows)
        page.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        return page
    }

    // =========================================================================
    // Page 4: Conta (Google OAuth + Firebase Sync + Gmail Draft)
    // =========================================================================
    private fun buildAccountPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val scroll = ScrollView(this).apply { clipToPadding = false }
        val inner = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(4), 0, dp(16)) }

        // Card 1: Google OAuth & Firebase Account
        val accountCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 20, UiTheme.border, 1)
            setPadding(dp(16), dp(16), dp(16), dp(16))
        }
        accountCard.addView(UiTheme.label(this, "Conta Google & Firebase", 18f, UiTheme.textPrimary, true))
        accountCard.addView(UiTheme.label(
            this,
            "Escolha sua conta Google via OAuth e vincule ao Firebase (gart-afa3e) para sincronizar chat e agenda.",
            12.5f, UiTheme.textMuted, false
        ).apply { setPadding(0, dp(4), 0, dp(12)) })

        accountCardBody = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        accountCard.addView(accountCardBody)
        inner.addView(accountCard, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(14) })

        // Card 2: Gmail Composer
        val mailCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 20, UiTheme.border, 1)
            setPadding(dp(16), dp(16), dp(16), dp(16))
        }
        mailCard.addView(UiTheme.label(this, "Rascunhar e-mail (Gmail)", 17f, UiTheme.textPrimary, true))
        mailCard.addView(UiTheme.label(
            this,
            "O Arth prepara o texto e abre o Gmail para você escolher a conta e confirmar o envio.",
            12.5f, UiTheme.textMuted, false
        ).apply { setPadding(0, dp(3), 0, dp(12)) })

        val recipient = UiTheme.inputField(this, "Para (e-mail)", true).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
        }
        val subject = UiTheme.inputField(this, "Assunto", true)
        val request = UiTheme.inputField(this, "O que você quer dizer no e-mail?", false).apply {
            minLines = 2; maxLines = 3; gravity = Gravity.TOP
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        val body = UiTheme.inputField(this, "Corpo do e-mail", false).apply {
            minLines = 5; gravity = Gravity.TOP
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        listOf(recipient, subject, request, body).forEach { field ->
            mailCard.addView(field, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        }
        val mailBtns = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        mailBtns.addView(UiTheme.button(this, "Rascunhar com Arth", UiTheme.surfaceMuted, UiTheme.primary, 12, UiTheme.borderAccent) {
            val idea = request.text.toString().trim()
            if (idea.isBlank()) { request.error = "Descreva o que quer comunicar"; return@button }
            val progress = UiTheme.dialogBuilder(this).setMessage("Arth está escrevendo o rascunho…").setCancelable(false).create()
            progress.show()
            Thread {
                val draft = try { generateEmailDraft(idea, subject.text.toString().trim()) }
                catch (e: Exception) { "ERRO: ${e.message ?: "Não consegui criar o rascunho."}" }
                runOnUiThread {
                    progress.dismiss()
                    if (draft.startsWith("ERRO: ")) {
                        UiTheme.dialogBuilder(this).setMessage(draft.removePrefix("ERRO: ")).setPositiveButton("OK", null).show()
                    } else body.setText(draft)
                }
            }.start()
        }, LinearLayout.LayoutParams(0, dp(42), 1f).apply { rightMargin = dp(6) })
        mailBtns.addView(UiTheme.primaryButton(this, "Abrir no Gmail", 12) {
            val address = recipient.text.toString().trim()
            val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:"))
                .putExtra(Intent.EXTRA_EMAIL, if (address.isBlank()) emptyArray<String>() else arrayOf(address))
                .putExtra(Intent.EXTRA_SUBJECT, subject.text.toString())
                .putExtra(Intent.EXTRA_TEXT, body.text.toString())
            try { startActivity(Intent.createChooser(intent, "Escolha o app e a conta de e-mail")) }
            catch (_: Exception) {
                UiTheme.dialogBuilder(this).setMessage("Não encontrei um app de e-mail instalado.").setPositiveButton("OK", null).show()
            }
        }, LinearLayout.LayoutParams(0, dp(42), 1f))
        mailCard.addView(mailBtns)
        inner.addView(mailCard)

        scroll.addView(inner)
        page.addView(scroll, LinearLayout.LayoutParams(-1, -1))
        return page
    }

    private fun refreshAccountUi() {
        val configured = CloudSync.isConfigured(this)
        val user: FirebaseUser? = if (configured) FirebaseAuth.getInstance().currentUser else null

        if (::accountPill.isInitialized) {
            if (user != null) {
                val labelText = user.displayName?.split(" ")?.firstOrNull()?.takeIf { it.isNotBlank() }
                    ?: user.email?.substringBefore("@")?.take(10)
                    ?: "Conta"
                accountPill.text = "● $labelText"
                accountPill.setTextColor(UiTheme.success)
                accountPill.background = UiTheme.rounded(this, UiTheme.successBg, 20, Color.rgb(167, 243, 208), 1)
            } else {
                accountPill.text = "Google / Conta"
                accountPill.setTextColor(UiTheme.primary)
                accountPill.background = UiTheme.rounded(this, UiTheme.surfaceMuted, 20, UiTheme.borderAccent, 1)
            }
        }

        if (!::accountCardBody.isInitialized) return
        accountCardBody.removeAllViews()

        if (!configured) {
            val warn = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                background = UiTheme.rounded(this@MainActivity, UiTheme.warningBg, 14, Color.rgb(253, 230, 138), 1)
                setPadding(dp(12), dp(12), dp(12), dp(12))
            }
            warn.addView(UiTheme.label(this, "Configuração Firebase pendente", 13.5f, UiTheme.warning, true))
            warn.addView(UiTheme.label(
                this,
                "Para ativar o login Google e a sincronização na nuvem, adicione app/google-services.json do projeto gart-afa3e e habilite o provedor Google no Firebase Console.",
                12f, UiTheme.textSecondary, false
            ).apply { setPadding(0, dp(4), 0, 0) })
            accountCardBody.addView(warn, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) })
            accountCardBody.addView(UiTheme.button(this, "Configurar Web Client ID (OAuth)", UiTheme.surfaceNeutral, UiTheme.textPrimary, 12, UiTheme.border) {
                showOAuthConfigDialog()
            }, LinearLayout.LayoutParams(-1, dp(42)))
            return
        }

        if (user == null) {
            accountCardBody.addView(UiTheme.primaryButton(this, "G  Entrar com Google (escolher conta)", 14) {
                startGoogleAuth(linkToCurrent = false, switchAccount = false)
            }, LinearLayout.LayoutParams(-1, dp(48)).apply { bottomMargin = dp(8) })

            accountCardBody.addView(UiTheme.button(this, "Entrar ou criar conta com e-mail", UiTheme.surfaceMuted, UiTheme.primary, 14, UiTheme.borderAccent) {
                showEmailAuthDialog()
            }, LinearLayout.LayoutParams(-1, dp(44)).apply { bottomMargin = dp(8) })

            accountCardBody.addView(UiTheme.button(this, "Configurar Web Client ID (OAuth)", UiTheme.surfaceNeutral, UiTheme.textSecondary, 12, UiTheme.border) {
                showOAuthConfigDialog()
            }, LinearLayout.LayoutParams(-1, dp(38)))
            return
        }

        // Signed-in state
        val hasGoogle = GoogleFirebaseAuth.hasGoogleLinked(user)
        val providers = GoogleFirebaseAuth.providerNames(user)
        val optedIn = getSharedPreferences("gart_cloud", MODE_PRIVATE).getBoolean("sync_${user.uid}", false)

        val profileRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            background = UiTheme.rounded(this@MainActivity, UiTheme.surfaceNeutral, 14, UiTheme.border, 1)
            setPadding(dp(12), dp(12), dp(12), dp(12))
        }
        val initial = (user.displayName?.firstOrNull() ?: user.email?.firstOrNull() ?: 'G').uppercaseChar().toString()
        val avatar = TextView(this).apply {
            text = initial
            textSize = 18f
            setTextColor(Color.WHITE)
            setTypeface(typeface, Typeface.BOLD)
            gravity = Gravity.CENTER
            background = UiTheme.gradient(this@MainActivity, UiTheme.primary, UiTheme.accent, 22)
        }
        profileRow.addView(avatar, LinearLayout.LayoutParams(dp(44), dp(44)))

        val info = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, 0, 0) }
        info.addView(UiTheme.label(this, user.displayName?.takeIf { it.isNotBlank() } ?: "Conta Arth", 15f, UiTheme.textPrimary, true))
        info.addView(UiTheme.label(this, user.email.orEmpty(), 12.5f, UiTheme.textSecondary, false))
        info.addView(UiTheme.label(this, "UID: ${user.uid.take(10)}…", 10.5f, UiTheme.textMuted, false))
        profileRow.addView(info, LinearLayout.LayoutParams(0, -2, 1f))
        accountCardBody.addView(profileRow, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) })

        // Badges row
        val badges = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        providers.forEach { p ->
            badges.addView(
                UiTheme.badge(this, p, UiTheme.surfaceMuted, UiTheme.primary),
                LinearLayout.LayoutParams(-2, -2).apply { rightMargin = dp(6) }
            )
        }
        badges.addView(
            UiTheme.badge(
                this,
                if (optedIn) "Sync ativa" else "Sync pausada",
                if (optedIn) UiTheme.successBg else UiTheme.warningBg,
                if (optedIn) UiTheme.success else UiTheme.warning
            )
        )
        accountCardBody.addView(badges, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(12) })

        if (!hasGoogle) {
            accountCardBody.addView(UiTheme.primaryButton(this, "G  Vincular conta Google ao Firebase", 12) {
                startGoogleAuth(linkToCurrent = true, switchAccount = false)
            }, LinearLayout.LayoutParams(-1, dp(44)).apply { bottomMargin = dp(8) })
        } else {
            val gRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            gRow.addView(UiTheme.button(this, "Trocar conta Google", UiTheme.surfaceMuted, UiTheme.primary, 12, UiTheme.borderAccent) {
                startGoogleAuth(linkToCurrent = false, switchAccount = true)
            }, LinearLayout.LayoutParams(0, dp(42), 1f).apply { rightMargin = dp(6) })
            gRow.addView(UiTheme.button(this, "Desvincular", UiTheme.dangerBg, UiTheme.danger, 12, Color.TRANSPARENT) {
                GoogleFirebaseAuth.unlinkGoogle(
                    onSuccess = {
                        Toast.makeText(this, "Conta Google desvinculada.", Toast.LENGTH_SHORT).show()
                        refreshAccountUi()
                    },
                    onError = { msg ->
                        UiTheme.dialogBuilder(this).setMessage(msg).setPositiveButton("OK", null).show()
                    }
                )
            }, LinearLayout.LayoutParams(-2, dp(42)))
            accountCardBody.addView(gRow, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        }

        val actionRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        actionRow.addView(UiTheme.button(
            this,
            if (optedIn) "Pausar sync" else "Ativar sync",
            if (optedIn) UiTheme.surfaceNeutral else UiTheme.successBg,
            if (optedIn) UiTheme.textPrimary else UiTheme.success,
            12,
            UiTheme.border
        ) {
            if (optedIn) {
                getSharedPreferences("gart_cloud", MODE_PRIVATE).edit().putBoolean("sync_${user.uid}", false).apply()
                CloudSync.stop()
                Toast.makeText(this, "Sincronização pausada.", Toast.LENGTH_SHORT).show()
                refreshAccountUi()
            } else {
                confirmCloudSync(user.uid)
            }
        }, LinearLayout.LayoutParams(0, dp(40), 1f).apply { rightMargin = dp(6) })
        actionRow.addView(UiTheme.button(this, "Sair da conta", UiTheme.dangerBg, UiTheme.danger, 12, Color.TRANSPARENT) {
            CloudSync.stop()
            FirebaseAuth.getInstance().signOut()
            Toast.makeText(this, "Você saiu. Os dados locais continuam salvos.", Toast.LENGTH_SHORT).show()
            refreshAccountUi()
        }, LinearLayout.LayoutParams(0, dp(40), 1f))
        accountCardBody.addView(actionRow, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(6) })
    }

    private fun startGoogleAuth(linkToCurrent: Boolean, switchAccount: Boolean) {
        val onOk: (FirebaseUser, Boolean) -> Unit = { user, linked ->
            val msg = if (linked) "Conta Google vinculada com sucesso a ${user.email.orEmpty()}!"
            else "Conectado como ${user.displayName ?: user.email.orEmpty()}"
            Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
            refreshAccountUi()
            if (!getSharedPreferences("gart_cloud", MODE_PRIVATE).getBoolean("sync_${user.uid}", false)) {
                confirmCloudSync(user.uid)
            } else {
                startCloudSync()
            }
        }
        val onErr: (String) -> Unit = { message ->
            UiTheme.dialogBuilder(this).setTitle("Conta Google").setMessage(message).setPositiveButton("OK", null).show()
            refreshAccountUi()
        }
        if (switchAccount) GoogleFirebaseAuth.switchGoogleAccount(this, onOk, onErr)
        else GoogleFirebaseAuth.launchGoogleAccountPicker(this, linkToCurrent, onOk, onErr)
    }

    private fun showOAuthConfigDialog() {
        val current = GoogleFirebaseAuth.resolveWebClientId(this)
        val field = UiTheme.inputField(this, "Ex.: 123456789-abc.apps.googleusercontent.com", true).apply {
            setText(current)
        }
        val wrap = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(10), dp(20), 0)
            addView(field)
        }
        UiTheme.dialogBuilder(this)
            .setTitle("Web Client ID (Google OAuth)")
            .setMessage("Opcional quando já está no google-services.json. Encontre em Firebase Console → Authentication → Sign-in method → Google → Configuração SDK da Web.")
            .setView(wrap)
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Salvar") { _, _ ->
                GoogleFirebaseAuth.saveCustomWebClientId(this, field.text.toString())
                Toast.makeText(this, "Configuração OAuth salva localmente.", Toast.LENGTH_SHORT).show()
            }
            .show()
    }

    private fun showEmailAuthDialog() {
        val auth = FirebaseAuth.getInstance()
        val email = UiTheme.inputField(this, "E-mail", true).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
        }
        val password = UiTheme.inputField(this, "Senha (mínimo 6 caracteres)", true).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        val fields = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(10), dp(20), 0)
            addView(email, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
            addView(password)
        }
        UiTheme.dialogBuilder(this)
            .setTitle("Entrar ou criar conta Arth")
            .setMessage("Depois de entrar, você pode vincular sua conta Google a este mesmo UID Firebase.")
            .setView(fields)
            .setNegativeButton("Cancelar", null)
            .setNeutralButton("Criar conta", null)
            .setPositiveButton("Entrar", null)
            .create().also { dialog ->
                dialog.setOnShowListener {
                    dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                        authenticateCloud(auth, email.text.toString(), password.text.toString(), false, dialog)
                    }
                    dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener {
                        authenticateCloud(auth, email.text.toString(), password.text.toString(), true, dialog)
                    }
                }
                dialog.show()
            }
    }

    private fun authenticateCloud(auth: FirebaseAuth, email: String, password: String, create: Boolean, dialog: AlertDialog) {
        val address = email.trim()
        if (address.isBlank() || password.length < 6) {
            UiTheme.dialogBuilder(this).setMessage("Informe um e-mail válido e senha com pelo menos 6 caracteres.").setPositiveButton("OK", null).show()
            return
        }
        val task = if (create) auth.createUserWithEmailAndPassword(address, password) else auth.signInWithEmailAndPassword(address, password)
        task.addOnSuccessListener { result ->
            dialog.dismiss()
            refreshAccountUi()
            val uid = result.user?.uid ?: return@addOnSuccessListener
            confirmCloudSync(uid)
        }.addOnFailureListener { error ->
            UiTheme.dialogBuilder(this).setMessage("Não consegui ${if (create) "criar a conta" else "entrar"}: ${error.localizedMessage ?: "verifique os dados."}")
                .setPositiveButton("OK", null).show()
        }
    }

    private fun confirmCloudSync(uid: String) {
        UiTheme.dialogBuilder(this)
            .setTitle("Ativar sincronização?")
            .setMessage("O Arth vai enviar seu histórico de chat e eventos da agenda para o Firestore do projeto gart-afa3e. A chave Groq permanece somente local.")
            .setNegativeButton("Agora não", null)
            .setPositiveButton("Ativar e sincronizar") { _, _ ->
                getSharedPreferences("gart_cloud", MODE_PRIVATE).edit().putBoolean("sync_$uid", true).apply()
                startCloudSync()
                refreshAccountUi()
            }.show()
    }

    private fun startSyncIfAllowed() {
        val user = if (CloudSync.isConfigured(this)) FirebaseAuth.getInstance().currentUser else null
        if (user != null && getSharedPreferences("gart_cloud", MODE_PRIVATE).getBoolean("sync_${user.uid}", false)) startCloudSync()
    }

    private fun startCloudSync() {
        CloudSync.start(this, { history ->
            messages = JSONArray().put(JSONObject().put("role", "system").put("content", systemPrompt))
            for (i in 0 until history.length()) messages.put(history.optJSONObject(i))
            val stored = JSONArray()
            for (i in 1 until messages.length()) stored.put(messages.optJSONObject(i))
            SecureStore.write(this, "chat_history", stored.toString())
            if (::chatLines.isInitialized) {
                chatLines.removeAllViews()
                restoreChatLines()
            }
        }, {
            if (::agendaRows.isInitialized) refreshAgenda()
        })
    }

    // =========================================================================
    // Groq API & Chat Tool Calling (Reminders + Document Generation)
    // =========================================================================
    private fun callGroqRaw(body: JSONObject): String {
        val connection = (URL("https://api.groq.com/openai/v1/chat/completions").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"; connectTimeout = 20000; readTimeout = 60000; doOutput = true
            setRequestProperty("Authorization", "Bearer $apiKey")
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
        }
        connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val raw = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
        if (code !in 200..299) throw IllegalStateException(explainApiError(code, raw))
        return raw
    }

    private fun generateEmailDraft(idea: String, subjectHint: String): String {
        val sys = "Escreva apenas o corpo de um e-mail em português, natural e adequado ao contexto. Não invente fatos, nomes ou compromissos. Não inclua assunto, destinatário, comentários nem aspas."
        val user = "Assunto informado (se houver): $subjectHint\nPedido: $idea"
        if (useLocalAi && localLlm.isReady) {
            return localLlm.generateOnceSync(sys, user)
                .ifBlank { throw IllegalStateException("O modelo local retornou um rascunho vazio.") }
        }
        if (apiKey.isBlank()) throw IllegalStateException("Carregue um modelo local (ou configure sua chave Groq) no Chat antes de pedir um rascunho.")
        val messages = JSONArray()
            .put(JSONObject().put("role", "system").put("content", sys))
            .put(JSONObject().put("role", "user").put("content", user))
        val body = JSONObject().put("model", "openai/gpt-oss-20b").put("messages", messages).put("temperature", 0.4)
        val raw = callGroqRaw(body)
        return JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content").trim()
            .ifBlank { throw IllegalStateException("A Groq retornou um rascunho vazio.") }
    }

    private fun localSystemPrompt(): String {
        val name = SecureStore.read(this, "local_profile_name").orEmpty().trim()
        val nameLine = if (name.isNotBlank()) "O nome do usuário é $name. " else ""
        return "Você é o Arth, um assistente de IA local rodando direto no celular. " +
            nameLine +
            "Responda sempre em português do Brasil, de forma clara, simpática e direta."
    }

    private fun sendMessage() {
        if (sending) { addChatLine("Arth", "Aguarde a resposta anterior terminar."); return }
        val prompt = messageField.text.toString().trim()
        val imageToSend = selectedImageUri
        if (prompt.isBlank() && imageToSend == null) return

        if (useLocalAi) {
            if (imageToSend != null) {
                addChatLine("Arth", "Análise de imagem usa a nuvem (Groq). Troque para Groq no topo ou envie apenas texto no modo Local.")
                return
            }
            sendLocalMessage(prompt)
            return
        }

        if (apiKey.isBlank()) { addChatLine("Aviso", "Informe e salve sua chave Groq acima."); return }
        if (!apiKey.startsWith("gsk_")) {
            addChatLine("Arth", "A chave salva não parece ser da Groq. Toque em ‘Chave’ e use uma chave gsk_ criada em console.groq.com.")
            return
        }
        val userText = prompt.ifBlank { "Descreva esta imagem." }
        addChatLine("Você", if (imageToSend == null) userText else "$userText\n[Imagem anexada]")
        messageField.text.clear()
        selectedImageUri = null
        imageStatus.visibility = View.GONE
        appendChatMessage("user", if (imageToSend == null) userText else "$userText\n[Imagem anexada]")
        val requestMessages = JSONArray().put(JSONObject().put("role", "system").put("content", promptWithAgenda(prompt)))
        for (i in 1 until messages.length()) messages.optJSONObject(i)?.let { requestMessages.put(apiMessage(it)) }
        sending = true
        Thread {
            var result = ""
            val generatedDocs = mutableListOf<GeneratedDoc>()
            try {
                val workingMessages = JSONArray(requestMessages.toString())
                val imageDataUrl = imageToSend?.let { encodeImageAsDataUrl(it) }
                if (imageDataUrl != null) {
                    val userMessage = workingMessages.optJSONObject(workingMessages.length() - 1)
                    userMessage.put("content", JSONArray()
                        .put(JSONObject().put("type", "text").put("text", userText))
                        .put(JSONObject().put("type", "image_url").put("image_url", JSONObject().put("url", imageDataUrl))))
                }
                var completed = false
                var actionConfirmation = ""
                repeat(3) {
                    if (completed) return@repeat
                    val assistantMessage = groqChat(workingMessages, shouldSearchWeb(prompt) && imageDataUrl == null, imageDataUrl != null)
                    val calls = assistantMessage.optJSONArray("tool_calls")
                    if (calls == null || calls.length() == 0) {
                        result = assistantMessage.optString("content", "").ifBlank { actionConfirmation.ifBlank { "Pronto." } }
                        completed = true
                    } else {
                        workingMessages.put(apiMessage(assistantMessage))
                        for (i in 0 until calls.length()) {
                            val call = calls.optJSONObject(i) ?: continue
                            val callId = call.optString("id")
                            val function = call.optJSONObject("function") ?: JSONObject()
                            val args = try { JSONObject(function.optString("arguments", "{}")) } catch (_: Exception) { JSONObject() }
                            val toolResult = when (function.optString("name")) {
                                "create_reminder" -> {
                                    val created = createReminderFromTool(args)
                                    if (created.first) actionConfirmation = created.second
                                    JSONObject().put("ok", created.first).put("message", created.second).toString()
                                }
                                "create_document" -> {
                                    val created = createDocumentFromTool(args)
                                    if (created.second != null) {
                                        generatedDocs.add(created.second!!)
                                        actionConfirmation = created.first
                                    }
                                    JSONObject().put("ok", created.second != null).put("message", created.first).toString()
                                }
                                else -> JSONObject().put("ok", false).put("message", "Ação não disponível.").toString()
                            }
                            workingMessages.put(JSONObject().put("role", "tool").put("tool_call_id", callId).put("content", toolResult))
                        }
                    }
                }
                if (!completed && actionConfirmation.isBlank()) {
                    result = "Não consegui concluir essa ação. Tente dizer os detalhes."
                } else if (!completed) {
                    result = actionConfirmation
                }
                appendChatMessage("assistant", result)
            } catch (e: Exception) {
                result = e.message ?: "Falha de conexão. Confira a internet e tente novamente."
            }
            saveMessages()
            runOnUiThread {
                sending = false
                addChatLine("Arth", result)
                generatedDocs.forEach { doc ->
                    chatLines.addView(
                        buildDocCard(doc, "Criado agora", false),
                        LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) }
                    )
                    chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
                }
                speakResponse(result)
            }
        }.start()
    }

    private fun sendLocalMessage(prompt: String) {
        val activePath = localLlm.getActiveModelPath()
        if (activePath == null) {
            addChatLine("Arth", "Nenhum modelo local instalado ainda. Toque em 'Modelos' acima para baixar o Arth Mini (~585 MB) e rodar IA offline no celular.")
            showLocalModelsDialog()
            return
        }

        addChatLine("Você", prompt)
        messageField.text.clear()
        appendChatMessage("user", prompt)

        val replyView = addChatLine("Arth", "Pensando localmente…")
        sending = true
        updateKeyStatus()

        val runInference = {
            val lower = prompt.lowercase(Locale.ROOT)
            val asksAgenda = listOf("agenda", "lembrete", "compromisso", "evento", "hoje", "amanhã", "amanha").any { lower.contains(it) }
            val promptWithContext = if (asksAgenda) {
                val items = AgendaStore.all(this)
                if (items.length() > 0) {
                    val df = SimpleDateFormat("dd/MM/yyyy HH:mm", Locale("pt", "BR"))
                    val listText = buildString {
                        for (i in 0 until minOf(items.length(), 10)) {
                            val ev = items.optJSONObject(i) ?: continue
                            append("- ").append(ev.optString("title")).append(" (")
                                .append(df.format(Date(ev.optLong("time")))).append(")\n")
                        }
                    }.trim()
                    "Agenda local do usuário:\n$listText\n\nPergunta do usuário: $prompt"
                } else {
                    prompt
                }
            } else {
                prompt
            }
            localLlm.sendStreaming(
                prompt = promptWithContext,
                onChunk = { partial ->
                    replyView.text = partial
                    chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
                },
                onComplete = { finalReply ->
                    sending = false
                    replyView.text = finalReply
                    appendChatMessage("assistant", finalReply)
                    saveMessages()
                    updateKeyStatus()
                    chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
                    speakResponse(finalReply)
                },
                onError = { err ->
                    sending = false
                    replyView.text = "Erro local: $err"
                    updateKeyStatus()
                }
            )
        }

        if (localLlm.isReady) {
            runInference()
        } else {
            replyView.text = "Carregando modelo local na memória…"
            localLlm.loadModel(activePath, localSystemPrompt()) { ok, msg ->
                updateKeyStatus()
                if (ok) {
                    replyView.text = "Pensando localmente…"
                    runInference()
                } else {
                    sending = false
                    replyView.text = msg
                }
            }
        }
    }

    private fun groqChat(requestMessages: JSONArray, searchWeb: Boolean, hasImage: Boolean): JSONObject {
        val reminderTool = JSONObject()
            .put("type", "function")
            .put("function", JSONObject()
                .put("name", "create_reminder")
                .put("description", "Cria um lembrete na agenda local do Arth. Exige título, data e horário.")
                .put("parameters", JSONObject()
                    .put("type", "object")
                    .put("properties", JSONObject()
                        .put("title", JSONObject().put("type", "string").put("description", "Nome curto do lembrete"))
                        .put("date", JSONObject().put("type", "string").put("description", "Data local AAAA-MM-DD"))
                        .put("time", JSONObject().put("type", "string").put("description", "Horário local HH:mm")))
                    .put("required", JSONArray().put("title").put("date").put("time"))))

        val documentTool = JSONObject()
            .put("type", "function")
            .put("function", JSONObject()
                .put("name", "create_document")
                .put("description", "Gera um arquivo real salvo no aparelho (pptx slides, pdf, docx Word, csv planilha, html apresentação interativa, md markdown ou txt texto).")
                .put("parameters", JSONObject()
                    .put("type", "object")
                    .put("properties", JSONObject()
                        .put("format", JSONObject().put("type", "string").put("enum", JSONArray(listOf("pptx", "pdf", "docx", "csv", "html", "md", "txt"))))
                        .put("title", JSONObject().put("type", "string").put("description", "Título do documento/apresentação"))
                        .put("content", JSONObject().put("type", "string").put("description", "Conteúdo estruturado. Para pptx/html use JSON {\"slides\":[{\"title\":\"...\",\"bullets\":[\"...\"]}]}. Para pdf/docx/md use JSON {\"sections\":[{\"heading\":\"...\",\"body\":\"...\",\"bullets\":[\"...\"]}]}. Para csv use JSON {\"headers\":[...],\"rows\":[[...]]}.")))
                    .put("required", JSONArray().put("format").put("title").put("content"))))

        val tools = JSONArray().put(reminderTool).put(documentTool)
        if (searchWeb) tools.put(JSONObject().put("type", "browser_search"))
        val body = JSONObject()
            .put("model", if (hasImage) "qwen/qwen3.8-27b" else "openai/gpt-oss-20b")
            .put("messages", requestMessages)
            .put("tools", tools)
            .put("tool_choice", "auto")
            .put("temperature", 0.4)
        val raw = callGroqRaw(body)
        return JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message")
    }

    private fun createDocumentFromTool(args: JSONObject): Pair<String, GeneratedDoc?> {
        val format = args.optString("format").trim().ifBlank { "pdf" }
        val title = args.optString("title").trim().ifBlank { "Documento Arth" }
        val content = args.optString("content").trim()
        if (content.isBlank()) return "Conteúdo vazio para gerar o arquivo." to null
        return try {
            val doc = DocumentGenerator.generateFromStructuredText(
                this, format, title, "Gerado pelo Arth", content
            )
            runOnUiThread { if (::docsListContainer.isInitialized && studioPage.visibility == View.VISIBLE) refreshDocsList() }
            "Arquivo '${doc.fileName}' criado em ${doc.publicLocation}." to doc
        } catch (e: Exception) {
            "Erro ao gerar o arquivo: ${e.localizedMessage ?: "tente novamente."}" to null
        }
    }

    private fun chooseImage() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "image/*"
        }
        try { startActivityForResult(intent, 302) }
        catch (_: Exception) { addChatLine("Arth", "Não consegui abrir a galeria neste aparelho.") }
    }

    private fun startVoiceInput() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Fale com o Arth")
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try { startActivityForResult(intent, 303) }
        catch (_: Exception) { addChatLine("Arth", "Este aparelho não tem um serviço de reconhecimento de voz disponível.") }
    }

    private fun toggleVoiceOutput() {
        voiceOutputEnabled = !voiceOutputEnabled
        voiceOutputButton.text = if (voiceOutputEnabled) "🔊" else "🔈"
        if (!voiceOutputEnabled) textToSpeech?.stop()
        else Toast.makeText(this, "Leitura em voz alta ativada", Toast.LENGTH_SHORT).show()
    }

    private fun speakResponse(text: String) {
        if (voiceOutputEnabled && text.isNotBlank()) {
            textToSpeech?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "arth-response")
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK) return
        when (requestCode) {
            302 -> {
                selectedImageUri = data?.data
                imageStatus.visibility = if (selectedImageUri == null) View.GONE else View.VISIBLE
            }
            303 -> {
                val phrase = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull().orEmpty()
                if (phrase.isNotBlank()) {
                    messageField.setText(phrase)
                    sendMessage()
                } else addChatLine("Arth", "Não consegui entender o áudio. Tente falar de novo.")
            }
            304 -> {
                val uri = data?.data ?: return
                val name = queryFileName(uri)
                Toast.makeText(this, "Importando modelo local…", Toast.LENGTH_SHORT).show()
                localLlm.importModelFromUri(uri, name) { ok, msg ->
                    if (ok) {
                        Toast.makeText(this, "Modelo importado! Carregando…", Toast.LENGTH_SHORT).show()
                        localLlm.loadModel(msg, localSystemPrompt()) { _, loadMsg ->
                            updateKeyStatus()
                            Toast.makeText(this, loadMsg, Toast.LENGTH_SHORT).show()
                        }
                    } else {
                        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
                    }
                }
            }
        }
    }

    private fun queryFileName(uri: Uri): String? {
        return try {
            contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0) else null
            }
        } catch (_: Exception) {
            null
        }
    }

    private fun encodeImageAsDataUrl(uri: Uri): String {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
            ?: throw IllegalStateException("Não consegui abrir essa imagem.")
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) throw IllegalStateException("O arquivo escolhido não parece ser uma imagem.")
        var sample = 1
        while (bounds.outWidth / sample > 2048 || bounds.outHeight / sample > 2048) sample *= 2
        val options = BitmapFactory.Options().apply { inSampleSize = sample }
        var bitmap = contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, options) }
            ?: throw IllegalStateException("Não consegui ler essa imagem.")
        val longest = maxOf(bitmap.width, bitmap.height)
        if (longest > 1600) {
            val scale = 1600f / longest
            val resized = Bitmap.createScaledBitmap(
                bitmap,
                (bitmap.width * scale).toInt().coerceAtLeast(1),
                (bitmap.height * scale).toInt().coerceAtLeast(1),
                true
            )
            if (resized !== bitmap) bitmap.recycle()
            bitmap = resized
        }
        val bytes = ByteArrayOutputStream().use { out ->
            bitmap.compress(Bitmap.CompressFormat.JPEG, 82, out)
            out.toByteArray()
        }
        bitmap.recycle()
        return "data:image/jpeg;base64," + Base64.encodeToString(bytes, Base64.NO_WRAP)
    }

    private fun apiMessage(stored: JSONObject): JSONObject {
        val role = stored.optString("role")
        val clean = JSONObject().put("role", role)
        if (role == "tool") {
            clean.put("tool_call_id", stored.optString("tool_call_id"))
            clean.put("content", stored.opt("content") ?: JSONObject.NULL)
        } else {
            clean.put("content", stored.opt("content") ?: JSONObject.NULL)
            if (role == "assistant" && stored.has("tool_calls")) clean.put("tool_calls", stored.optJSONArray("tool_calls"))
        }
        return clean
    }

    private fun shouldSearchWeb(text: String): Boolean {
        val q = text.lowercase(Locale.ROOT)
        return listOf(
            "pesquise", "pesquisa", "pesquisar", "preço", "precos", "preços",
            "comparar preço", "mais barato", "cotação", "notícia", "noticias", "notícias",
            "hoje", "agora", "atualizado", "tempo real"
        ).any { q.contains(it) }
    }

    private fun showPreferencesDialog() {
        val currentMode = UiTheme.savedMode(this)
        val field = UiTheme.inputField(this, "Como prefere ser chamado? (opcional)", true).apply {
            setText(SecureStore.read(this@MainActivity, "local_profile_name").orEmpty())
        }
        val themeRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(0, dp(10), 0, 0)
        }
        val modes = listOf("auto" to "Auto", "light" to "Claro", "dark" to "Escuro")
        var chosenMode = currentMode
        val modeBtns = LinkedHashMap<String, Button>()
        fun styleModeButtons() {
            modeBtns.forEach { (k, b) ->
                val active = k == chosenMode
                b.setTextColor(if (active) Color.WHITE else UiTheme.textPrimary)
                b.background = UiTheme.rounded(this, if (active) UiTheme.primary else UiTheme.surfaceNeutral, 10, UiTheme.border, 1)
            }
        }
        modes.forEach { (key, labelText) ->
            val btn = UiTheme.button(this, labelText, UiTheme.surfaceNeutral, UiTheme.textPrimary, 10, UiTheme.border) {
                chosenMode = key
                styleModeButtons()
            }
            modeBtns[key] = btn
            themeRow.addView(btn, LinearLayout.LayoutParams(0, dp(36), 1f).apply { rightMargin = if (key == "dark") 0 else dp(6) })
        }
        styleModeButtons()

        val sysHint = if (UiTheme.isSystemDark(this)) "escuro" else "claro"
        val wrap = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(10), dp(20), 0)
            addView(field)
            addView(UiTheme.label(this@MainActivity, "Aparência (sistema atual: $sysHint)", 12f, UiTheme.textMuted, true).apply {
                setPadding(0, dp(12), 0, 0)
            })
            addView(themeRow)
        }
        UiTheme.dialogBuilder(this)
            .setTitle("Preferências do Arth")
            .setMessage("Esse nome fica salvo somente neste aparelho para personalizar as respostas.")
            .setView(wrap)
            .setNegativeButton("Cancelar", null)
            .setNeutralButton("Conta Google") { _, _ -> showPage(accountPage); refreshAccountUi() }
            .setPositiveButton("Salvar") { _, _ ->
                SecureStore.write(this, "local_profile_name", field.text.toString().trim().take(40))
                if (chosenMode != currentMode) {
                    UiTheme.setMode(this, chosenMode)
                    recreate()
                }
            }.show()
    }

    override fun onDestroy() {
        textToSpeech?.stop()
        textToSpeech?.shutdown()
        localLlm.shutdown()
        super.onDestroy()
        CloudSync.stop()
    }

    private fun createReminderFromTool(args: JSONObject): Pair<Boolean, String> {
        val title = args.optString("title").trim().take(100)
        val date = args.optString("date").trim()
        val time = args.optString("time").trim()
        if (title.isBlank() || date.isBlank() || time.isBlank()) {
            return false to "Faltou título, data ou horário. Pergunte ao usuário antes de tentar novamente."
        }
        val parser = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).apply { isLenient = false; timeZone = TimeZone.getDefault() }
        val dateText = "$date $time"
        val position = ParsePosition(0)
        val parsed = parser.parse(dateText, position)
        if (parsed == null || position.index != dateText.length) {
            return false to "Data ou horário inválido. Peça ao usuário para confirmar."
        }
        if (parsed.time <= System.currentTimeMillis()) {
            return false to "Esse horário já passou. Peça uma data e horário futuros."
        }
        val event = JSONObject().put("id", UUID.randomUUID().toString()).put("title", title).put("time", parsed.time)
        AgendaStore.add(this, event)
        runOnUiThread { if (agendaPage.visibility == View.VISIBLE) refreshAgenda() }
        val formatted = SimpleDateFormat("dd/MM/yyyy 'às' HH:mm", Locale("pt", "BR")).format(parsed)
        return true to "Lembrete ‘$title’ criado para $formatted na agenda deste aparelho."
    }

    private fun showApiKeyDialog() {
        val field = UiTheme.inputField(
            this,
            if (apiKey.isBlank()) "Cole sua chave gsk_ da Groq" else "Cole uma nova chave para trocar",
            true
        ).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        val wrap = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(10), dp(20), 0)
            addView(field)
        }
        UiTheme.dialogBuilder(this)
            .setTitle("Conexão com Groq")
            .setMessage(if (apiKey.isBlank()) "Sua chave fica cifrada com Android Keystore neste aparelho." else "A chave atual está cifrada neste aparelho. Cole outra só se quiser substituí-la.")
            .setView(wrap)
            .setNegativeButton("Fechar", null)
            .setNeutralButton("Testar salva") { _, _ -> testApiConnection() }
            .setPositiveButton("Salvar") { _, _ -> saveApiKey(field.text.toString()) }
            .show()
    }

    private fun saveApiKey(value: String) {
        val candidate = value.trim()
        if (candidate.isBlank()) {
            Toast.makeText(this, "Cole sua chave Groq antes de salvar.", Toast.LENGTH_SHORT).show()
            return
        }
        if (!candidate.startsWith("gsk_")) {
            UiTheme.dialogBuilder(this).setTitle("Confira a chave")
                .setMessage("Este app usa uma chave da Groq (começa com gsk_). Crie uma em console.groq.com e cole aqui.")
                .setPositiveButton("Entendi", null).show()
            return
        }
        try {
            SecureStore.write(this, "groq_api_key", candidate)
            apiKey = candidate
            updateKeyStatus()
            Toast.makeText(this, "Chave salva com segurança.", Toast.LENGTH_SHORT).show()
        } catch (_: Exception) {
            Toast.makeText(this, "Não consegui salvar a chave com segurança.", Toast.LENGTH_SHORT).show()
        }
    }

    private fun updateKeyStatus() {
        if (!::keyStatus.isInitialized) return
        if (useLocalAi) {
            modeToggleBtn.text = "Local"
            primaryBarBtn.text = "Modelos"
            secondaryBarBtn.text = if (sending && localLlm.isBusy) "Parar" else "Novo"
            when {
                localLlm.isLoading -> {
                    keyStatus.text = "● Carregando IA local…"
                    keyStatus.setTextColor(UiTheme.primary)
                }
                localLlm.isReady -> {
                    keyStatus.text = "● Offline · ${localLlm.activeModelLabel()}"
                    keyStatus.setTextColor(UiTheme.success)
                }
                localLlm.getActiveModelPath() != null -> {
                    keyStatus.text = "● IA Local · toque em Modelos"
                    keyStatus.setTextColor(UiTheme.warning)
                }
                else -> {
                    keyStatus.text = "● IA Local · baixe um modelo"
                    keyStatus.setTextColor(UiTheme.warning)
                }
            }
        } else {
            modeToggleBtn.text = "Groq"
            primaryBarBtn.text = "Chave"
            secondaryBarBtn.text = "Testar"
            if (apiKey.isBlank()) {
                keyStatus.text = "● Groq não configurada"
                keyStatus.setTextColor(UiTheme.warning)
            } else {
                keyStatus.text = "● Groq protegida · GPT-OSS 20B"
                keyStatus.setTextColor(UiTheme.success)
            }
        }
    }

    private fun toggleAiMode() {
        if (sending) {
            Toast.makeText(this, "Aguarde a resposta atual terminar.", Toast.LENGTH_SHORT).show()
            return
        }
        useLocalAi = !useLocalAi
        getSharedPreferences("arth_local_ai", MODE_PRIVATE).edit().putBoolean("use_local_ai", useLocalAi).apply()
        updateKeyStatus()
        if (useLocalAi) {
            Toast.makeText(this, "Modo IA Local (offline) ativado", Toast.LENGTH_SHORT).show()
            if (!localLlm.isReady && !localLlm.isLoading) {
                val path = localLlm.getActiveModelPath()
                if (path != null) {
                    localLlm.loadModel(path, localSystemPrompt()) { _, _ -> updateKeyStatus() }
                } else {
                    showLocalModelsDialog()
                }
            }
        } else {
            Toast.makeText(this, "Modo Nuvem (Groq) ativado", Toast.LENGTH_SHORT).show()
        }
    }

    private fun onSecondaryBarClick() {
        if (!useLocalAi) {
            testApiConnection()
            return
        }
        if (sending && localLlm.isBusy) {
            localLlm.cancelGeneration()
            Toast.makeText(this, "Interrompendo resposta…", Toast.LENGTH_SHORT).show()
            return
        }
        localLlm.resetConversation(localSystemPrompt()) {
            Toast.makeText(this, "Contexto local reiniciado", Toast.LENGTH_SHORT).show()
        }
    }

    private fun showLocalModelsDialog() {
        val scroll = ScrollView(this)
        val body = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(10), dp(18), dp(10))
        }

        val backendRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, 0, 0, dp(10))
        }
        backendRow.addView(UiTheme.label(this, "Processador:", 13f, UiTheme.textPrimary, true), LinearLayout.LayoutParams(0, -2, 1f))
        val currentBackend = localLlm.getPreferredBackend()
        val cpuBtn = UiTheme.button(
            this, "CPU",
            if (currentBackend == "CPU") UiTheme.surfaceMuted else UiTheme.surfaceNeutral,
            if (currentBackend == "CPU") UiTheme.primary else UiTheme.textSecondary,
            10, if (currentBackend == "CPU") UiTheme.borderAccent else UiTheme.border
        ) {
            localLlm.setPreferredBackend("CPU")
            Toast.makeText(this, "CPU selecionada (recargando se ativo)", Toast.LENGTH_SHORT).show()
            localLlm.getActiveModelPath()?.let { path ->
                localLlm.loadModel(path, localSystemPrompt(), preferGpu = false) { _, msg ->
                    updateKeyStatus()
                    Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
                }
            }
        }
        val gpuBtn = UiTheme.button(
            this, "GPU",
            if (currentBackend == "GPU") UiTheme.surfaceMuted else UiTheme.surfaceNeutral,
            if (currentBackend == "GPU") UiTheme.primary else UiTheme.textSecondary,
            10, if (currentBackend == "GPU") UiTheme.borderAccent else UiTheme.border
        ) {
            localLlm.setPreferredBackend("GPU")
            Toast.makeText(this, "GPU selecionada (com fallback automático para CPU)", Toast.LENGTH_SHORT).show()
            localLlm.getActiveModelPath()?.let { path ->
                localLlm.loadModel(path, localSystemPrompt(), preferGpu = true) { _, msg ->
                    updateKeyStatus()
                    Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
                }
            }
        }
        backendRow.addView(cpuBtn, LinearLayout.LayoutParams(-2, dp(32)))
        backendRow.addView(gpuBtn, LinearLayout.LayoutParams(-2, dp(32)).apply { leftMargin = dp(6) })
        body.addView(backendRow)

        val progressLabel = UiTheme.label(this, "", 12f, UiTheme.primary, true).apply {
            visibility = View.GONE
            setPadding(0, 0, 0, dp(8))
        }
        body.addView(progressLabel)

        var dialogRef: AlertDialog? = null

        LocalLlmManager.CATALOG.forEach { spec ->
            val downloaded = localLlm.isCatalogModelDownloaded(spec)
            val file = java.io.File(localLlm.modelsDir(), spec.fileName)
            val isActive = localLlm.getActiveModelPath() == file.absolutePath
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                background = UiTheme.rounded(
                    this@MainActivity,
                    if (isActive) UiTheme.surfaceMuted else UiTheme.surfaceNeutral,
                    14,
                    if (isActive) UiTheme.borderAccent else UiTheme.border,
                    1
                )
                setPadding(dp(12), dp(10), dp(12), dp(10))
            }
            card.addView(UiTheme.label(this, "${spec.name} · ${spec.sizeLabel}", 13.5f, UiTheme.textPrimary, true))
            card.addView(UiTheme.label(this, spec.description, 12f, UiTheme.textSecondary, false).apply {
                setPadding(0, dp(3), 0, dp(8))
            })

            val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            if (downloaded) {
                val useBtn = UiTheme.primaryButton(this, if (isActive && localLlm.isReady) "Ativo" else "Carregar", 10) {
                    progressLabel.visibility = View.VISIBLE
                    progressLabel.text = "Carregando ${spec.name}…"
                    localLlm.loadModel(file.absolutePath, localSystemPrompt()) { ok, msg ->
                        updateKeyStatus()
                        progressLabel.text = msg
                        if (ok) {
                            Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
                            dialogRef?.dismiss()
                        }
                    }
                }
                actions.addView(useBtn, LinearLayout.LayoutParams(0, dp(34), 1f))
                val delBtn = UiTheme.button(this, "Apagar", UiTheme.surface, UiTheme.danger, 10, UiTheme.border) {
                    localLlm.deleteModel(file) {
                        updateKeyStatus()
                        dialogRef?.dismiss()
                        showLocalModelsDialog()
                    }
                }
                actions.addView(delBtn, LinearLayout.LayoutParams(-2, dp(34)).apply { leftMargin = dp(6) })
            } else {
                val dlBtn = UiTheme.primaryButton(this, "Baixar (${spec.sizeLabel})", 10) {
                    if (localLlm.isDownloading) {
                        localLlm.cancelDownload()
                        return@primaryButton
                    }
                    progressLabel.visibility = View.VISIBLE
                    progressLabel.text = "Iniciando download de ${spec.name}…"
                    localLlm.downloadModel(
                        spec = spec,
                        onProgress = { got, total ->
                            val gotMb = got / (1024f * 1024f)
                            val pct = if (total > 0) ((got * 100) / total).toInt() else -1
                            progressLabel.text = if (pct >= 0) {
                                String.format(Locale.US, "Baixando %s: %d%% (%.1f MB)", spec.name, pct, gotMb)
                            } else {
                                String.format(Locale.US, "Baixando %s: %.1f MB", spec.name, gotMb)
                            }
                        },
                        onFinished = { ok, msg ->
                            if (ok) {
                                progressLabel.text = "Download concluído! Carregando modelo…"
                                localLlm.loadModel(msg, localSystemPrompt()) { loadOk, loadMsg ->
                                    updateKeyStatus()
                                    progressLabel.text = loadMsg
                                    if (loadOk) {
                                        Toast.makeText(this, "Arth pronto offline!", Toast.LENGTH_SHORT).show()
                                        dialogRef?.dismiss()
                                    }
                                }
                            } else {
                                progressLabel.text = msg
                            }
                        }
                    )
                }
                actions.addView(dlBtn, LinearLayout.LayoutParams(-1, dp(34)))
            }
            card.addView(actions)
            body.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(10) })
        }

        // Custom imported models
        val customFiles = localLlm.listDownloadedModels().filter { f -> LocalLlmManager.CATALOG.none { it.fileName == f.name } }
        customFiles.forEach { file ->
            val isActive = localLlm.getActiveModelPath() == file.absolutePath
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                background = UiTheme.rounded(this@MainActivity, if (isActive) UiTheme.surfaceMuted else UiTheme.surfaceNeutral, 12, UiTheme.border, 1)
                setPadding(dp(10), dp(8), dp(10), dp(8))
            }
            card.addView(UiTheme.label(this, file.name, 12.5f, UiTheme.textPrimary, true), LinearLayout.LayoutParams(0, -2, 1f))
            card.addView(UiTheme.primaryButton(this, "Usar", 10) {
                localLlm.loadModel(file.absolutePath, localSystemPrompt()) { ok, msg ->
                    updateKeyStatus()
                    Toast.makeText(this, msg, Toast.LENGTH_SHORT).show()
                    if (ok) dialogRef?.dismiss()
                }
            }, LinearLayout.LayoutParams(-2, dp(32)))
            body.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        }

        scroll.addView(body)
        dialogRef = UiTheme.dialogBuilder(this)
            .setTitle("Modelos de IA Local (Arth)")
            .setMessage("Os modelos rodam 100% no seu celular, sem internet e sem precisar de chave API.")
            .setView(scroll)
            .setNeutralButton("Importar .litertlm") { _, _ ->
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                }
                try {
                    startActivityForResult(intent, 304)
                } catch (_: Exception) {
                    Toast.makeText(this, "Não foi possível abrir o seletor de arquivos.", Toast.LENGTH_SHORT).show()
                }
            }
            .setNegativeButton("Fechar", null)
            .show()
    }

    private fun loadMessages(): JSONArray {
        val saved = SecureStore.read(this, "chat_history")
        val restored = try { if (saved.isNullOrBlank()) JSONArray() else JSONArray(saved) } catch (_: Exception) { JSONArray() }
        val result = JSONArray().put(JSONObject().put("role", "system").put("content", systemPrompt))
        for (i in 0 until restored.length()) {
            val message = restored.optJSONObject(i) ?: continue
            if (message.optString("role") == "user" || message.optString("role") == "assistant") result.put(message)
        }
        return result
    }

    private fun saveMessages() {
        try {
            val history = JSONArray()
            for (i in 1 until messages.length()) history.put(messages.optJSONObject(i))
            SecureStore.write(this, "chat_history", history.toString())
        } catch (_: Exception) { }
    }

    private fun ensureChatMetadata() {
        for (i in 1 until messages.length()) {
            val old = messages.optJSONObject(i) ?: continue
            if (old.optString("id").isBlank() || !old.has("createdAt")) {
                messages.put(i, JSONObject(old.toString())
                    .put("id", old.optString("id").ifBlank { UUID.randomUUID().toString() })
                    .put("createdAt", old.optLong("createdAt").takeIf { it > 0L } ?: System.currentTimeMillis()))
            }
        }
        saveMessages()
    }

    private fun appendChatMessage(role: String, content: String) {
        val item = JSONObject().put("id", UUID.randomUUID().toString()).put("role", role)
            .put("content", content).put("createdAt", System.currentTimeMillis())
        messages.put(item)
        saveMessages()
        CloudSync.syncMessage(item)
    }

    private fun restoreChatLines() {
        if (messages.length() <= 1) {
            addWelcomeSuggestions()
            return
        }
        for (i in 1 until messages.length()) {
            val message = messages.optJSONObject(i) ?: continue
            val who = if (message.optString("role") == "user") "Você" else "Arth"
            addChatLine(who, message.optString("content"))
        }
    }

    private fun addChatLine(who: String, text: String): TextView {
        val mine = who == "Você"
        val bubble = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(10), dp(14), dp(10))
            background = UiTheme.bubbleShape(
                this@MainActivity,
                if (mine) UiTheme.primary else UiTheme.surface,
                mine,
                if (mine) Color.TRANSPARENT else UiTheme.border
            )
        }
        val bodyView = UiTheme.label(this, text, 14.5f, if (mine) Color.WHITE else UiTheme.textPrimary, false).apply {
            setPadding(0, dp(4), 0, 0)
            setTextIsSelectable(true)
        }
        val topRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        topRow.addView(
            UiTheme.label(this, if (mine) "Você" else "Arth", 11f, if (mine) Color.rgb(199, 210, 254) else UiTheme.primary, true),
            LinearLayout.LayoutParams(0, -2, 1f)
        )
        if (!mine) {
            val copy = UiTheme.label(this, "Copiar", 10.5f, UiTheme.textMuted, true).apply {
                setPadding(dp(8), dp(2), dp(4), dp(2))
                setOnClickListener {
                    val clip = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
                    clip.setPrimaryClip(ClipData.newPlainText("Arth", bodyView.text))
                    Toast.makeText(this@MainActivity, "Resposta copiada", Toast.LENGTH_SHORT).show()
                }
            }
            topRow.addView(copy)
        }
        bubble.addView(topRow)
        bubble.addView(bodyView)

        val params = LinearLayout.LayoutParams(
            if (mine) (resources.displayMetrics.widthPixels * 0.80f).toInt() else (resources.displayMetrics.widthPixels * 0.90f).toInt(),
            -2
        ).apply {
            gravity = if (mine) Gravity.END else Gravity.START
            bottomMargin = dp(10)
        }
        chatLines.addView(bubble, params)
        chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
        return bodyView
    }

    private fun addWelcomeSuggestions() {
        val welcome = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            background = UiTheme.gradient(this@MainActivity, UiTheme.primary, UiTheme.accent, 22)
            setPadding(dp(20), dp(24), dp(20), dp(24))
        }
        welcome.addView(UiTheme.label(this, "Olá! Eu sou o Arth", 22f, Color.WHITE, true).apply { gravity = Gravity.CENTER })
        welcome.addView(UiTheme.label(
            this,
            "Peça slides, PDFs, documentos Word, planilhas, lembretes ou tire dúvidas.",
            13f, Color.rgb(224, 231, 255), false
        ).apply { gravity = Gravity.CENTER; setPadding(0, dp(6), 0, 0) })
        chatLines.addView(welcome, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(14); topMargin = dp(8) })

        val suggestions = listOf(
            "Crie slides sobre Energia Renovável" to "PPTX",
            "Gere um PDF com um resumo de Inteligência Artificial" to "PDF",
            "Faça uma planilha CSV de controle de gastos mensais" to "CSV",
            "O que tenho na agenda?" to "AGENDA"
        )
        suggestions.forEach { (prompt, tag) ->
            val card = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 16, UiTheme.border, 1)
                setPadding(dp(14), dp(12), dp(14), dp(12))
                setOnClickListener { messageField.setText(prompt); messageField.requestFocus() }
            }
            card.addView(UiTheme.label(this, prompt, 13.5f, UiTheme.textPrimary, false), LinearLayout.LayoutParams(0, -2, 1f))
            card.addView(UiTheme.badge(this, tag, UiTheme.surfaceMuted, UiTheme.primary))
            chatLines.addView(card, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(8) })
        }
    }

    private fun promptWithAgenda(userPrompt: String): String {
        val question = userPrompt.lowercase(Locale.ROOT)
        val asksAboutAgenda = listOf("agenda", "lembrete", "compromisso", "evento", "meu dia", "tenho hoje", "tenho amanhã", "tenho amanha")
            .any { question.contains(it) }
        val now = System.currentTimeMillis()
        val localDate = SimpleDateFormat("EEEE, yyyy-MM-dd HH:mm", Locale("pt", "BR")).format(Date(now))
        val profile = SecureStore.read(this, "local_profile_name").orEmpty().trim()
        val personalization = if (profile.isBlank()) "" else "\nO usuário prefere ser chamado de $profile."
        val webInstruction = if (shouldSearchWeb(userPrompt)) "\nUse Browser Search para conferir dados atuais com fontes e data da consulta." else ""
        val basePrompt = "$systemPrompt$personalization$webInstruction\nData e hora atuais: $localDate (${TimeZone.getDefault().id})."
        if (!asksAboutAgenda) return basePrompt
        val formatter = SimpleDateFormat("EEE, dd/MM 'às' HH:mm", Locale("pt", "BR"))
        val events = AgendaStore.all(this)
        val upcoming = (0 until events.length()).mapNotNull { events.optJSONObject(it) }
            .filter { it.optLong("time") >= now }.sortedBy { it.optLong("time") }.take(20)
        val agenda = if (upcoming.isEmpty()) "A agenda local está vazia." else upcoming.joinToString("\n") {
            "• ${formatter.format(Date(it.optLong("time")))} — ${it.optString("title")}"
        }
        return "$basePrompt\n\nAgenda local do usuário:\n$agenda"
    }

    private fun explainApiError(code: Int, raw: String): String {
        val detail = try { JSONObject(raw).optJSONObject("error")?.optString("message").orEmpty() } catch (_: Exception) { "" }
        return when (code) {
            401 -> "A Groq recusou a chave (401). Confira se ela está correta em console.groq.com. ${detail.take(180)}"
            403 -> "A Groq bloqueou esta solicitação (403). ${detail.take(180)}"
            429 -> "O limite gratuito da Groq foi atingido por enquanto (429). Aguarde e tente novamente."
            else -> "Erro Groq ($code). ${detail.take(200)}"
        }
    }

    private fun testApiConnection() {
        if (apiKey.isBlank()) {
            UiTheme.dialogBuilder(this).setMessage("Salve sua chave Groq antes de testar.").setPositiveButton("OK", null).show()
            return
        }
        keyStatus.text = "Verificando chave da Groq…"
        keyStatus.setTextColor(UiTheme.sky)
        Thread {
            val message = try {
                val connection = (URL("https://api.groq.com/openai/v1/models").openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"; connectTimeout = 15000; readTimeout = 20000
                    setRequestProperty("Authorization", "Bearer $apiKey")
                }
                val code = connection.responseCode
                val stream = if (code in 200..299) connection.inputStream else connection.errorStream
                val raw = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
                if (code == 200) {
                    val data = JSONObject(raw).optJSONArray("data") ?: JSONArray()
                    val modelAvailable = (0 until data.length()).any { data.optJSONObject(it)?.optString("id") == "openai/gpt-oss-20b" }
                    if (modelAvailable) "Conexão confirmada! Chave aceita e modelo openai/gpt-oss-20b disponível."
                    else "Chave aceita, mas o modelo openai/gpt-oss-20b não apareceu na conta."
                } else explainApiError(code, raw)
            } catch (e: Exception) {
                "Não consegui alcançar api.groq.com. Confira a internet. ${e.message.orEmpty()}"
            }
            runOnUiThread {
                updateKeyStatus()
                UiTheme.dialogBuilder(this).setTitle("Teste da Groq").setMessage(message).setPositiveButton("OK", null).show()
            }
        }.start()
    }

    private fun chooseDate() {
        val now = Calendar.getInstance()
        DatePickerDialog(this, { _, year, month, day ->
            TimePickerDialog(this, { _, hour, minute -> askTitle(year, month, day, hour, minute) }, now.get(Calendar.HOUR_OF_DAY), now.get(Calendar.MINUTE), true).show()
        }, now.get(Calendar.YEAR), now.get(Calendar.MONTH), now.get(Calendar.DAY_OF_MONTH)).show()
    }

    private fun askTitle(year: Int, month: Int, day: Int, hour: Int, minute: Int) {
        val titleInput = UiTheme.inputField(this, "Ex.: estudar, reunião, tarefa", true)
        val wrap = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(10), dp(20), 0)
            addView(titleInput)
        }
        UiTheme.dialogBuilder(this).setTitle("Novo lembrete").setView(wrap)
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Salvar") { _, _ ->
                val title = titleInput.text.toString().trim().ifBlank { "Lembrete do Arth" }
                val whenEvent = Calendar.getInstance().apply { set(year, month, day, hour, minute, 0); set(Calendar.MILLISECOND, 0) }.timeInMillis
                if (whenEvent <= System.currentTimeMillis()) {
                    UiTheme.dialogBuilder(this).setMessage("Escolha um horário futuro.").setPositiveButton("OK", null).show()
                    return@setPositiveButton
                }
                val item = JSONObject().put("id", UUID.randomUUID().toString()).put("title", title).put("time", whenEvent)
                AgendaStore.add(this, item)
                refreshAgenda()
            }.show()
    }

    private fun refreshAgenda() {
        agendaRows.removeAllViews()
        val items = AgendaStore.all(this)
        val sorted = (0 until items.length()).mapNotNull { items.optJSONObject(it) }.sortedBy { it.optLong("time") }
        val now = System.currentTimeMillis()
        val upcomingCount = sorted.count { it.optLong("time") >= now }
        agendaSummary.text = if (sorted.isEmpty()) "Nenhum lembrete agendado"
        else "$upcomingCount futuro(s) · ${sorted.size} no total"

        if (sorted.isEmpty()) {
            val empty = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER
                setPadding(dp(20), dp(26), dp(20), dp(26))
                background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 18, UiTheme.border, 1)
            }
            empty.addView(UiTheme.label(this, "Sua agenda está vazia", 16f, UiTheme.textPrimary, true).apply { gravity = Gravity.CENTER })
            empty.addView(UiTheme.label(this, "Crie um lembrete acima ou peça pelo chat.", 13f, UiTheme.textMuted, false).apply {
                gravity = Gravity.CENTER; setPadding(0, dp(4), 0, 0)
            })
            agendaRows.addView(empty)
            return
        }
        val dayFmt = SimpleDateFormat("dd", Locale("pt", "BR"))
        val monFmt = SimpleDateFormat("MMM", Locale("pt", "BR"))
        val timeFmt = SimpleDateFormat("HH:mm · yyyy", Locale("pt", "BR"))
        sorted.forEach { event ->
            val ts = event.optLong("time")
            val isPast = ts < now
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(12), dp(12), dp(12), dp(12))
                background = UiTheme.rounded(this@MainActivity, UiTheme.surface, 16, UiTheme.border, 1)
            }
            val badge = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER
                background = UiTheme.rounded(this@MainActivity, if (isPast) UiTheme.surfaceNeutral else UiTheme.surfaceMuted, 12)
                setPadding(dp(10), dp(6), dp(10), dp(6))
            }
            badge.addView(UiTheme.label(this, dayFmt.format(Date(ts)), 16f, if (isPast) UiTheme.textMuted else UiTheme.primary, true).apply { gravity = Gravity.CENTER })
            badge.addView(UiTheme.label(this, monFmt.format(Date(ts)).uppercase(Locale.ROOT), 10f, if (isPast) UiTheme.textMuted else UiTheme.primary, true).apply { gravity = Gravity.CENTER })
            row.addView(badge, LinearLayout.LayoutParams(dp(50), -2))

            val details = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(8), 0) }
            details.addView(UiTheme.label(this, event.optString("title"), 15f, if (isPast) UiTheme.textMuted else UiTheme.textPrimary, true))
            details.addView(UiTheme.label(this, timeFmt.format(Date(ts)) + if (isPast) " (passado)" else "", 12f, UiTheme.textMuted, false).apply { setPadding(0, dp(2), 0, 0) })
            row.addView(details, LinearLayout.LayoutParams(0, -2, 1f))
            row.addView(UiTheme.button(this, "Apagar", UiTheme.dangerBg, UiTheme.danger, 10, Color.TRANSPARENT) {
                AgendaStore.remove(this, event.optString("id")); refreshAgenda()
            }, LinearLayout.LayoutParams(-2, dp(36)))
            agendaRows.addView(row, LinearLayout.LayoutParams(-1, -2).apply { bottomMargin = dp(9) })
        }
    }

    private fun explainExactAlarms() {
        val alarm = getSystemService(ALARM_SERVICE) as AlarmManager
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarm.canScheduleExactAlarms()) {
            UiTheme.dialogBuilder(this).setMessage("Os alarmes exatos já estão permitidos neste aparelho.").setPositiveButton("OK", null).show()
            return
        }
        UiTheme.dialogBuilder(this)
            .setTitle("Precisão dos lembretes")
            .setMessage("O Android pode atrasar lembretes para economizar bateria. Você pode permitir alarmes exatos nas configurações do sistema.")
            .setNegativeButton("Agora não", null)
            .setPositiveButton("Abrir configurações") { _, _ ->
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    startActivity(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:$packageName")))
                }
            }.show()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NOTIFICATION_SERVICE) as android.app.NotificationManager
            manager.createNotificationChannel(
                android.app.NotificationChannel("gart_reminders", "Lembretes do Arth", android.app.NotificationManager.IMPORTANCE_HIGH).apply {
                    description = "Alertas da agenda do Arth"
                    enableVibration(true)
                    vibrationPattern = longArrayOf(0, 300, 150, 300)
                }
            )
        }
    }

    private fun navButton(text: String, action: () -> Unit): Button = Button(this).apply {
        this.text = text
        textSize = 12.5f
        isAllCaps = false
        setTypeface(typeface, Typeface.BOLD)
        minHeight = 0; minimumHeight = 0; minWidth = 0; minimumWidth = 0
        stateListAnimator = null
        setOnClickListener { action() }
    }

    private fun dp(value: Int): Int = UiTheme.dp(this, value)
}
