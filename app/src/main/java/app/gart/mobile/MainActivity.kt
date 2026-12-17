package app.gart.mobile

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.app.AlarmManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.util.Base64
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.google.firebase.auth.FirebaseAuth
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.text.ParsePosition
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID

class MainActivity : Activity() {
    private val bg = Color.rgb(247, 248, 250)
    private val panel = Color.WHITE
    private val cyan = Color.rgb(79, 70, 229)
    private lateinit var root: LinearLayout
    private lateinit var chatPage: LinearLayout
    private lateinit var agendaPage: LinearLayout
    private lateinit var googlePage: LinearLayout
    private lateinit var chatLines: LinearLayout
    private lateinit var chatScroll: ScrollView
    private lateinit var keyStatus: TextView
    private lateinit var messageField: EditText
    private lateinit var imageStatus: TextView
    private lateinit var voiceOutputButton: Button
    private lateinit var chatNav: Button
    private lateinit var agendaNav: Button
    private lateinit var googleNav: Button
    private var apiKey = ""
    private var selectedImageUri: Uri? = null
    private var voiceOutputEnabled = false
    private var textToSpeech: TextToSpeech? = null
    private lateinit var messages: JSONArray
    private val systemPrompt = "Você é o Gart, um assistente prestativo. Responda em português, com clareza e sem enrolar. Você pode criar lembretes na agenda local quando o usuário pedir explicitamente. Só crie se souber o título, a data e o horário; se faltar algum, pergunte antes. Nunca diga que criou se a ferramenta não confirmar. Quando receber resultados de busca, cite links e compare exatamente a mesma versão do produto, incluindo frete e data da consulta; não invente preços nem disponibilidade. Se o usuário usar @celular, trate como comando para recursos desta versão Android; nesta versão você só pode criar lembretes pela agenda. Não alegue que abriu apps, acessou arquivos, alterou configurações ou controlou outras funções do telefone."
    private var sending = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg
        window.navigationBarColor = bg
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        createNotificationChannel()
        ReminderScheduler.restore(this)
        apiKey = SecureStore.read(this, "groq_api_key").orEmpty()
        textToSpeech = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) textToSpeech?.language = Locale("pt", "BR")
        }
        messages = loadMessages()
        ensureChatMetadata()
        buildShell()
        startSyncIfAllowed()
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 301)
        }
    }

    private fun buildShell() {
        root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(18), dp(10), dp(18), dp(12)); setBackgroundColor(bg) }
        val toolbar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val brand = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        brand.addView(label("Gart", 23f, Color.rgb(30, 35, 45), true))
        brand.addView(label("Seu espaço de conversa", 12f, Color.rgb(111, 119, 132), false))
        toolbar.addView(brand, LinearLayout.LayoutParams(0, -2, 1f))
        toolbar.addView(button("Preferências") { showPreferencesDialog() }, LinearLayout.LayoutParams(dp(112), dp(42)))
        root.addView(toolbar, LinearLayout.LayoutParams(-1, dp(54)))
        val tabs = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(8), 0, dp(8)) }
        tabs.addView(label("Groq · GPT-OSS 20B", 13f, Color.rgb(111, 119, 132), false), LinearLayout.LayoutParams(0, -2, 1f))
        root.addView(tabs)
        chatPage = buildChatPage()
        agendaPage = buildAgendaPage()
        googlePage = buildGooglePage()
        root.addView(chatPage, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(agendaPage, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(googlePage, LinearLayout.LayoutParams(-1, 0, 1f))
        val bottomNav = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; setPadding(0, dp(8), 0, 0) }
        chatNav = navButton("Chat") { showPage(chatPage) }
        agendaNav = navButton("Agenda") { showPage(agendaPage); refreshAgenda() }
        googleNav = navButton("Google") { showPage(googlePage) }
        bottomNav.addView(chatNav, LinearLayout.LayoutParams(0, dp(48), 1f))
        bottomNav.addView(agendaNav, LinearLayout.LayoutParams(0, dp(48), 1f))
        bottomNav.addView(googleNav, LinearLayout.LayoutParams(0, dp(48), 1f))
        root.addView(bottomNav, LinearLayout.LayoutParams(-1, dp(56)))
        showPage(chatPage)
        setContentView(root)
        updateKeyStatus()
        restoreChatLines()
    }

    private fun buildChatPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val apiBar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(10), dp(6), dp(10), dp(6)); background = rounded(panel, 16) }
        keyStatus = label("", 12f, Color.rgb(91, 99, 113), false)
        apiBar.addView(keyStatus, LinearLayout.LayoutParams(0, dp(38), 1f))
        apiBar.addView(button("Chave") { showApiKeyDialog() }, LinearLayout.LayoutParams(dp(78), dp(38)))
        val testParams = LinearLayout.LayoutParams(dp(86), dp(38)); testParams.leftMargin = dp(6)
        apiBar.addView(accentButton("Testar") { testApiConnection() }, testParams)
        page.addView(apiBar, LinearLayout.LayoutParams(-1, dp(52)))
        chatScroll = ScrollView(this).apply { clipToPadding = false; isFillViewport = true }
        chatLines = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(2), dp(14), dp(2), dp(14)) }
        chatScroll.addView(chatLines)
        page.addView(chatScroll, LinearLayout.LayoutParams(-1, 0, 1f))
        val inputRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(8), dp(5), dp(5), dp(5)); background = rounded(panel, 24) }
        messageField = EditText(this).apply {
            hint = "Pergunte ao Gart"; minLines = 1; maxLines = 4; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            setTextColor(Color.rgb(35, 41, 52)); setHintTextColor(Color.rgb(143, 150, 161)); background = null; setPadding(dp(8), dp(8), dp(8), dp(8))
        }
        inputRow.addView(button("＋") { chooseImage() }, LinearLayout.LayoutParams(dp(38), dp(42)))
        inputRow.addView(messageField, LinearLayout.LayoutParams(0, -2, 1f))
        inputRow.addView(button("🎙️") { startVoiceInput() }, LinearLayout.LayoutParams(dp(38), dp(42)))
        voiceOutputButton = button("🔈") { toggleVoiceOutput() }
        inputRow.addView(voiceOutputButton, LinearLayout.LayoutParams(dp(38), dp(42)))
        inputRow.addView(accentButton("➤") { sendMessage() }, LinearLayout.LayoutParams(dp(42), dp(42)))
        imageStatus = label("Imagem anexada · toque para remover", 12f, cyan, true).apply {
            visibility = View.GONE
            setOnClickListener { selectedImageUri = null; visibility = View.GONE }
        }
        val composeParams = LinearLayout.LayoutParams(-1, -2); composeParams.topMargin = dp(8)
        page.addView(imageStatus, composeParams)
        val inputParams = LinearLayout.LayoutParams(-1, -2); inputParams.topMargin = dp(5)
        page.addView(inputRow, inputParams)
        return page
    }

    private fun buildAgendaPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val heading = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(4), dp(8), dp(4), dp(12)) }
        heading.addView(label("Sua agenda", 22f, Color.rgb(36, 43, 56), true))
        heading.addView(label("Salvos neste aparelho; com sincronização ativa, também na sua conta Gart.", 13f, Color.rgb(115, 123, 137), false).apply { setPadding(0, dp(3), 0, 0) })
        page.addView(heading)
        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        actions.addView(accentButton("＋ Novo lembrete") { chooseDate() }, LinearLayout.LayoutParams(0, dp(46), 1f))
        val alarmParams = LinearLayout.LayoutParams(dp(104), dp(46)); alarmParams.leftMargin = dp(8)
        actions.addView(button("Alertas") { explainExactAlarms() }, alarmParams)
        page.addView(actions)
        val scroll = ScrollView(this).apply { clipToPadding = false }
        agendaRows = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(8), 0, 0) }
        scroll.addView(agendaRows)
        page.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        return page
    }

    private fun buildGooglePage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        page.addView(label("Google", 23f, Color.rgb(36, 43, 56), true).apply { setPadding(dp(4), dp(12), 0, dp(4)) })
        page.addView(label("Prepare um e-mail e escolha a conta no Gmail. O Gart não lê sua caixa de entrada.", 14f, Color.rgb(105, 113, 128), false).apply { setPadding(dp(4), 0, dp(4), dp(14)) })
        val recipient = EditText(this).apply { hint = "Para (e-mail)"; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS; setSingleLine(true) }
        val subject = EditText(this).apply { hint = "Assunto"; setSingleLine(true) }
        val request = EditText(this).apply { hint = "O que você quer dizer no e-mail?"; minLines = 2; maxLines = 3; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        val body = EditText(this).apply { hint = "Escreva sua mensagem"; minLines = 7; gravity = Gravity.TOP; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        listOf(recipient, subject, request, body).forEach { field ->
            field.setTextColor(Color.rgb(35, 41, 52)); field.setHintTextColor(Color.rgb(143, 150, 161)); field.background = rounded(panel, 16); field.setPadding(dp(14), dp(12), dp(14), dp(12))
            val params = LinearLayout.LayoutParams(-1, if (field === body) 0 else -2, if (field === body) 1f else 0f); params.bottomMargin = dp(8); page.addView(field, params)
        }
        page.addView(button("Rascunhar com Gart") {
            val idea = request.text.toString().trim()
            if (idea.isBlank()) { request.error = "Descreva o que você quer comunicar"; return@button }
            val subjectHint = subject.text.toString().trim()
            val progress = AlertDialog.Builder(this).setMessage("Gart está escrevendo o rascunho…").setCancelable(false).create()
            progress.show()
            Thread {
                val draft = try { generateEmailDraft(idea, subjectHint) } catch (e: Exception) { "ERRO: ${e.message ?: "Não consegui criar o rascunho."}" }
                runOnUiThread {
                    progress.dismiss()
                    if (draft.startsWith("ERRO: ")) AlertDialog.Builder(this).setMessage(draft.removePrefix("ERRO: ")).setPositiveButton("OK", null).show()
                    else body.setText(draft)
                }
            }.start()
        }, LinearLayout.LayoutParams(-1, dp(44)))
        val draftSpace = View(this); page.addView(draftSpace, LinearLayout.LayoutParams(1, dp(8)))
        page.addView(accentButton("Abrir no Gmail") {
            val address = recipient.text.toString().trim()
            val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:"))
                .putExtra(Intent.EXTRA_EMAIL, if (address.isBlank()) emptyArray<String>() else arrayOf(address))
                .putExtra(Intent.EXTRA_SUBJECT, subject.text.toString())
                .putExtra(Intent.EXTRA_TEXT, body.text.toString())
            try { startActivity(Intent.createChooser(intent, "Escolha o app e a conta de e-mail")) }
            catch (_: Exception) { AlertDialog.Builder(this).setMessage("Não encontrei um app de e-mail. Instale ou configure o Gmail e tente novamente.").setPositiveButton("OK", null).show() }
        }, LinearLayout.LayoutParams(-1, dp(48)))
        return page
    }

    private fun generateEmailDraft(idea: String, subjectHint: String): String {
        if (apiKey.isBlank()) throw IllegalStateException("Configure sua chave Groq no Chat antes de pedir um rascunho.")
        val messages = JSONArray()
            .put(JSONObject().put("role", "system").put("content", "Escreva apenas o corpo de um e-mail em português, natural e adequado ao contexto. Não invente fatos, nomes ou compromissos. Não inclua assunto, destinatário, comentários nem aspas. O usuário revisará o texto antes de enviar."))
            .put(JSONObject().put("role", "user").put("content", "Assunto informado (se houver): $subjectHint\nPedido: $idea"))
        val body = JSONObject().put("model", "openai/gpt-oss-20b").put("messages", messages).put("temperature", 0.4)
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
        return JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content").trim().ifBlank { throw IllegalStateException("A Groq retornou um rascunho vazio.") }
    }

    private lateinit var agendaRows: LinearLayout

    override fun onDestroy() {
        textToSpeech?.stop()
        textToSpeech?.shutdown()
        super.onDestroy()
    }

    private fun showPage(page: LinearLayout) {
        chatPage.visibility = if (page === chatPage) View.VISIBLE else View.GONE
        agendaPage.visibility = if (page === agendaPage) View.VISIBLE else View.GONE
        googlePage.visibility = if (page === googlePage) View.VISIBLE else View.GONE
        chatNav.isSelected = page === chatPage
        agendaNav.isSelected = page === agendaPage
        googleNav.isSelected = page === googlePage
        listOf(chatNav, agendaNav, googleNav).forEach { it.setTextColor(if (it.isSelected) Color.WHITE else Color.rgb(61, 69, 83)); it.background = rounded(if (it.isSelected) cyan else Color.rgb(238, 240, 245), 14) }
    }

    private fun chooseImage() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "image/*"
        }
        try { startActivityForResult(intent, 302) }
        catch (_: Exception) { addChatLine("Gart", "Não consegui abrir a galeria neste aparelho.") }
    }

    private fun startVoiceInput() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Fale com o Gart")
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try { startActivityForResult(intent, 303) }
        catch (_: Exception) { addChatLine("Gart", "Este aparelho não tem um serviço de reconhecimento de voz disponível.") }
    }

    private fun toggleVoiceOutput() {
        voiceOutputEnabled = !voiceOutputEnabled
        voiceOutputButton.text = if (voiceOutputEnabled) "🔊" else "🔈"
        if (!voiceOutputEnabled) textToSpeech?.stop()
        else addChatLine("Gart", "Leitura em voz alta ativada.")
    }

    private fun speakResponse(text: String) {
        if (voiceOutputEnabled && text.isNotBlank()) {
            textToSpeech?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "gart-response")
        }
    }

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
                } else addChatLine("Gart", "Não consegui entender o áudio. Tente falar de novo.")
            }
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
            val resized = Bitmap.createScaledBitmap(bitmap, (bitmap.width * scale).toInt().coerceAtLeast(1), (bitmap.height * scale).toInt().coerceAtLeast(1), true)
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

    private fun sendMessage() {
        if (sending) { addChatLine("Gart", "Aguarde a resposta anterior terminar."); return }
        val prompt = messageField.text.toString().trim()
        val imageToSend = selectedImageUri
        if (apiKey.isBlank()) { addChatLine("Aviso", "Informe e salve sua chave Groq acima."); return }
        if (!apiKey.startsWith("gsk_")) { addChatLine("Chave da Groq", "A chave salva não parece ser da Groq. Toque em ‘Trocar chave’ e use uma chave gsk_ criada em console.groq.com."); return }
        if (prompt.isBlank() && imageToSend == null) return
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
            var result: String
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
                result = ""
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
                            val toolResult = when (function.optString("name")) {
                                "create_reminder" -> {
                                    val args = try { JSONObject(function.optString("arguments", "{}")) } catch (_: Exception) { JSONObject() }
                                    val created = createReminderFromTool(args)
                                    if (created.first) actionConfirmation = created.second
                                    JSONObject().put("ok", created.first).put("message", created.second).toString()
                                }
                                else -> JSONObject().put("ok", false).put("message", "Ação não disponível.").toString()
                            }
                            workingMessages.put(JSONObject().put("role", "tool").put("tool_call_id", callId).put("content", toolResult))
                        }
                    }
                }
                if (!completed && actionConfirmation.isBlank()) result = "Não consegui concluir essa ação. Tente dizer o título, a data e o horário do lembrete."
                else if (!completed) result = actionConfirmation
                appendChatMessage("assistant", result)
            } catch (e: Exception) {
                result = e.message ?: "Falha de conexão. Confira a internet e tente novamente."
            }
            saveMessages()
            runOnUiThread { sending = false; addChatLine("Gart", result); speakResponse(result) }
        }.start()
    }

    private fun groqChat(requestMessages: JSONArray, searchWeb: Boolean, hasImage: Boolean): JSONObject {
        val reminderTool = JSONObject()
            .put("type", "function")
            .put("function", JSONObject()
                .put("name", "create_reminder")
                .put("description", "Cria um lembrete na agenda local do GART. Use somente quando o usuário pedir para criar/agendar um evento e informar título, data e horário.")
                .put("parameters", JSONObject()
                    .put("type", "object")
                    .put("properties", JSONObject()
                        .put("title", JSONObject().put("type", "string").put("description", "Nome curto do lembrete"))
                        .put("date", JSONObject().put("type", "string").put("description", "Data local no formato AAAA-MM-DD"))
                        .put("time", JSONObject().put("type", "string").put("description", "Horário local no formato HH:mm")))
                    .put("required", JSONArray().put("title").put("date").put("time"))))
        val tools = JSONArray().put(reminderTool)
        if (searchWeb) tools.put(JSONObject().put("type", "browser_search"))
        val body = JSONObject()
            .put("model", if (hasImage) "qwen/qwen3.8-27b" else "openai/gpt-oss-20b")
            .put("messages", requestMessages)
            .put("tools", tools)
            .put("tool_choice", "auto")
            .put("temperature", 0.4)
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
        return JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message")
    }

    private fun shouldSearchWeb(text: String): Boolean {
        val q = text.lowercase(Locale.ROOT)
        return listOf("pesquise", "pesquisa", "pesquisar", "pesquise na internet", "pesquise na web", "preço", "precos", "preços", "comparar preço", "comparar preços", "compare preços", "mais barato", "cotação", "notícia", "noticias", "notícias", "hoje", "agora", "atualizado", "tempo real").any { q.contains(it) }
    }

    private fun showPreferencesDialog() {
        val field = EditText(this).apply { hint = "Como prefere ser chamado? (opcional)"; setSingleLine(true); setText(SecureStore.read(this@MainActivity, "local_profile_name").orEmpty()) }
        AlertDialog.Builder(this).setTitle("Preferências do Gart")
            .setMessage("Esse nome fica salvo somente neste aparelho e ajuda a personalizar as respostas.\n\nA sincronização opcional usa sua conta Gart e envia histórico e agenda ao Firestore.")
            .setView(field).setNegativeButton("Cancelar", null)
            .setPositiveButton("Salvar") { _, _ -> SecureStore.write(this, "local_profile_name", field.text.toString().trim().take(40)) }
            .setNeutralButton("Conta e sincronização") { _, _ -> showCloudAccountDialog() }
            .show()
    }

    private fun showCloudAccountDialog() {
        if (!CloudSync.isConfigured(this)) {
            AlertDialog.Builder(this).setTitle("Configuração Firebase pendente")
                .setMessage("Este APK ainda não inclui a configuração deste projeto Firebase. O histórico e a agenda continuam salvos somente neste aparelho.")
                .setPositiveButton("OK", null).show()
            return
        }
        val auth = FirebaseAuth.getInstance()
        val user = auth.currentUser
        if (user != null) {
            val optedIn = getSharedPreferences("gart_cloud", MODE_PRIVATE).getBoolean("sync_${user.uid}", false)
            AlertDialog.Builder(this).setTitle("Conta Gart")
                .setMessage("Conectado como ${user.email.orEmpty()}\nSincronização: ${if (optedIn) "ativada" else "desativada"}")
                .setNeutralButton(if (optedIn) "Desativar sync" else "Ativar sync") { _, _ ->
                    if (optedIn) {
                        getSharedPreferences("gart_cloud", MODE_PRIVATE).edit().putBoolean("sync_${user.uid}", false).apply()
                        CloudSync.stop()
                        AlertDialog.Builder(this).setMessage("A sincronização foi desativada. Os dados que já foram enviados permanecem na sua conta Firebase.").setPositiveButton("OK", null).show()
                    } else confirmCloudSync(user.uid)
                }
                .setNegativeButton("Sair da conta") { _, _ ->
                    CloudSync.stop()
                    auth.signOut()
                    AlertDialog.Builder(this).setMessage("Você saiu. Os dados locais continuam neste aparelho.").setPositiveButton("OK", null).show()
                }
                .setPositiveButton("Fechar", null).show()
            return
        }
        val email = EditText(this).apply { hint = "E-mail"; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS; setSingleLine(true) }
        val password = EditText(this).apply { hint = "Senha (mínimo de 6 caracteres)"; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD; setSingleLine(true) }
        val fields = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(8), dp(20), 0); addView(email); addView(password) }
        AlertDialog.Builder(this).setTitle("Entrar ou criar conta Gart")
            .setMessage("Esta conta é separada do Google e serve para sincronizar histórico e agenda entre aparelhos. A chave Groq não é enviada.")
            .setView(fields)
            .setNegativeButton("Cancelar", null)
            .setNeutralButton("Criar conta", null)
            .setPositiveButton("Entrar", null)
            .create().also { dialog ->
                dialog.setOnShowListener {
                    dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { authenticateCloud(auth, email.text.toString(), password.text.toString(), false) }
                    dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener { authenticateCloud(auth, email.text.toString(), password.text.toString(), true) }
                }
                dialog.show()
            }
    }

    private fun authenticateCloud(auth: FirebaseAuth, email: String, password: String, create: Boolean) {
        val address = email.trim()
        if (address.isBlank() || password.length < 6) {
            AlertDialog.Builder(this).setMessage("Informe um e-mail válido e uma senha com pelo menos 6 caracteres.").setPositiveButton("OK", null).show()
            return
        }
        val task = if (create) auth.createUserWithEmailAndPassword(address, password) else auth.signInWithEmailAndPassword(address, password)
        task.addOnSuccessListener { result ->
            val uid = result.user?.uid ?: return@addOnSuccessListener
            confirmCloudSync(uid)
        }.addOnFailureListener { error ->
            AlertDialog.Builder(this).setMessage("Não consegui ${if (create) "criar a conta" else "entrar"}: ${error.localizedMessage ?: "verifique os dados e tente novamente."}")
                .setPositiveButton("OK", null).show()
        }
    }

    private fun confirmCloudSync(uid: String) {
        AlertDialog.Builder(this).setTitle("Ativar sincronização?")
            .setMessage("O Gart vai enviar seu histórico de chat e eventos da agenda para o Firestore deste projeto, para sincronizar seus aparelhos. A chave Groq fica somente local. Você pode desativar a sincronização depois.")
            .setNegativeButton("Agora não", null)
            .setPositiveButton("Ativar e sincronizar") { _, _ ->
                getSharedPreferences("gart_cloud", MODE_PRIVATE).edit().putBoolean("sync_$uid", true).apply()
                startCloudSync()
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

    override fun onDestroy() {
        super.onDestroy()
        CloudSync.stop()
    }

    private fun createReminderFromTool(args: JSONObject): Pair<Boolean, String> {
        val title = args.optString("title").trim().take(100)
        val date = args.optString("date").trim()
        val time = args.optString("time").trim()
        if (title.isBlank() || date.isBlank() || time.isBlank()) return false to "Faltou título, data ou horário. Pergunte ao usuário antes de tentar novamente."
        val parser = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).apply { isLenient = false; timeZone = TimeZone.getDefault() }
        val dateText = "$date $time"
        val position = ParsePosition(0)
        val parsed = parser.parse(dateText, position)
        if (parsed == null || position.index != dateText.length) return false to "Data ou horário inválido. Peça ao usuário para confirmar."
        if (parsed.time <= System.currentTimeMillis()) return false to "Esse horário já passou. Peça uma data e horário futuros."
        val event = JSONObject().put("id", UUID.randomUUID().toString()).put("title", title).put("time", parsed.time)
        AgendaStore.add(this, event)
        runOnUiThread { if (agendaPage.visibility == View.VISIBLE) refreshAgenda() }
        val formatted = SimpleDateFormat("dd/MM/yyyy 'às' HH:mm", Locale("pt", "BR")).format(parsed)
        return true to "Lembrete ‘$title’ criado para $formatted na agenda deste aparelho."
    }

    private fun showApiKeyDialog() {
        val field = EditText(this).apply {
            hint = if (apiKey.isBlank()) "Cole sua chave pessoal da Groq" else "Cole uma nova chave para trocar"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setSingleLine(true); setTextColor(Color.WHITE); setHintTextColor(Color.LTGRAY); background = rounded(panel, 12)
            setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        AlertDialog.Builder(this).setTitle("Conexão com Groq")
            .setMessage(if (apiKey.isBlank()) "Sua chave fica cifrada neste aparelho." else "A chave atual fica cifrada neste aparelho. Cole outra só se quiser substituí-la.")
            .setView(field)
            .setNegativeButton("Fechar", null)
            .setNeutralButton("Testar chave salva") { _, _ -> testApiConnection() }
            .setPositiveButton("Salvar chave") { _, _ -> saveApiKey(field.text.toString()) }
            .show()
    }

    private fun saveApiKey(value: String) {
        val candidate = value.trim()
        if (candidate.isBlank()) {
            addChatLine("Aviso", "Cole sua chave Groq antes de salvar.")
            return
        }
        if (!candidate.startsWith("gsk_")) {
            AlertDialog.Builder(this).setTitle("Confira a chave")
                .setMessage("Este app usa uma chave da Groq, que normalmente começa com gsk_. Chaves do Grok/xAI não funcionam aqui. Crie uma chave em console.groq.com e cole-a aqui.")
                .setPositiveButton("Entendi", null).show()
            return
        }
        try {
            SecureStore.write(this, "groq_api_key", candidate)
            apiKey = candidate
            updateKeyStatus()
            addChatLine("Gart", "Chave salva com proteção do Android.")
        } catch (_: Exception) {
            addChatLine("Erro", "Não consegui guardar a chave com segurança neste aparelho.")
        }
    }

    private fun updateKeyStatus() {
        keyStatus.text = if (apiKey.isBlank()) "Groq não configurada" else "Groq • chave protegida neste aparelho"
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
            val who = if (message.optString("role") == "user") "Você" else "Gart"
            addChatLine(who, message.optString("content"))
        }
    }

    private fun addChatLine(who: String, text: String) {
        val mine = who == "Você"
        val bubble = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(15), dp(12), dp(15), dp(12)); background = rounded(if (mine) Color.rgb(232, 235, 255) else Color.TRANSPARENT, 18) }
        bubble.addView(label(if (mine) "Você" else "Gart", 11f, if (mine) Color.rgb(75, 81, 115) else Color.rgb(110, 117, 129), true))
        bubble.addView(label(text, 15f, Color.rgb(37, 43, 54), false).apply { setPadding(0, dp(4), 0, 0) })
        val params = LinearLayout.LayoutParams(if (mine) (resources.displayMetrics.widthPixels * 0.82f).toInt() else -1, -2)
        params.gravity = if (mine) Gravity.END else Gravity.START; params.bottomMargin = dp(12)
        chatLines.addView(bubble, params)
        chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
    }

    private fun addWelcomeSuggestions() {
        val welcome = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(dp(10), dp(36), dp(10), dp(18)) }
        welcome.addView(label("Olá! Eu sou o Gart", 25f, Color.rgb(40, 45, 58), true).apply { gravity = Gravity.CENTER })
        welcome.addView(label("No que posso ajudar?", 16f, Color.rgb(119, 126, 139), false).apply { gravity = Gravity.CENTER; setPadding(0, dp(5), 0, dp(20)) })
        chatLines.addView(welcome, LinearLayout.LayoutParams(-1, -2))
        val suggestions = listOf("Me ajude a estudar", "O que tenho na agenda?", "Me dê ideias para um projeto")
        suggestions.forEach { suggestion ->
            val card = label(suggestion, 14f, Color.rgb(54, 62, 77), false).apply {
                setPadding(dp(16), dp(13), dp(16), dp(13)); background = rounded(panel, 16)
                setOnClickListener { messageField.setText(suggestion); messageField.requestFocus() }
            }
            val params = LinearLayout.LayoutParams(-1, -2); params.bottomMargin = dp(9); params.leftMargin = dp(10); params.rightMargin = dp(10)
            chatLines.addView(card, params)
        }
    }

    private fun promptWithAgenda(userPrompt: String): String {
        val question = userPrompt.lowercase(Locale.ROOT)
        val asksAboutAgenda = listOf("agenda", "lembrete", "compromisso", "evento", "meu dia", "tenho hoje", "tenho amanhã", "tenho amanha")
            .any { question.contains(it) }
        val now = System.currentTimeMillis()
        val localDate = SimpleDateFormat("EEEE, yyyy-MM-dd HH:mm", Locale("pt", "BR")).format(Date(now))
        val profile = SecureStore.read(this, "local_profile_name").orEmpty().trim()
        val personalization = if (profile.isBlank()) "" else "\nO usuário prefere ser chamado de $profile. Use isso com naturalidade, sem repetir em toda resposta."
        val webInstruction = if (shouldSearchWeb(userPrompt)) "\nUse a ferramenta Browser Search nesta resposta para conferir dados atuais. Em comparação de preços, informe loja, versão exata do produto, preço, frete quando disponível, horário da consulta e links das fontes. Se não encontrar preço verificável, diga isso claramente." else ""
        val basePrompt = "$systemPrompt$personalization$webInstruction\nData e hora atuais do aparelho: $localDate (${TimeZone.getDefault().id}). Para datas relativas como amanhã, use a data local do aparelho."
        if (!asksAboutAgenda) return basePrompt
        val formatter = SimpleDateFormat("EEE, dd/MM 'às' HH:mm", Locale("pt", "BR"))
        val events = AgendaStore.all(this)
        val upcoming = (0 until events.length()).mapNotNull { events.optJSONObject(it) }
            .filter { it.optLong("time") >= now }.sortedBy { it.optLong("time") }.take(20)
        val agenda = if (upcoming.isEmpty()) "A agenda local está vazia." else upcoming.joinToString("\n") { "• ${formatter.format(Date(it.optLong("time")))} — ${it.optString("title")}" }
        return "$basePrompt\n\nAgenda local do usuário:\n$agenda"
    }

    private fun explainApiError(code: Int, raw: String): String {
        val detail = try { JSONObject(raw).optJSONObject("error")?.optString("message").orEmpty() } catch (_: Exception) { "" }
        return when (code) {
            401 -> "A Groq recusou a chave (401). Confira se ela foi copiada inteira, sem espaços, e se está ativa no projeto correto. ${detail.take(220)} Se continuar, gere outra em console.groq.com e toque em ‘Trocar chave’."
            403 -> "A Groq bloqueou esta solicitação (403). Confira o acesso da chave/modelo na sua conta Groq. ${detail.take(180)}"
            429 -> "O limite gratuito da Groq foi atingido por enquanto (429). Aguarde e tente novamente. ${detail.take(140)}"
            else -> "A Groq respondeu com erro $code. ${detail.take(220)}"
        }
    }

    private fun testApiConnection() {
        if (apiKey.isBlank()) {
            AlertDialog.Builder(this).setMessage("Salve sua chave Groq antes de testar.").setPositiveButton("OK", null).show()
            return
        }
        keyStatus.text = "Verificando chave da Groq…"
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
                    if (modelAvailable) "Conexão confirmada: a chave foi aceita e o modelo openai/gpt-oss-20b aparece disponível." 
                    else "A chave foi aceita, mas o modelo openai/gpt-oss-20b não apareceu na lista da sua conta. Confira os modelos disponíveis no Groq Console."
                } else explainApiError(code, raw)
            } catch (e: Exception) {
                "Não consegui alcançar api.groq.com. Confira a conexão e tente de novo. ${e.message.orEmpty()}"
            }
            runOnUiThread {
                updateKeyStatus()
                AlertDialog.Builder(this).setTitle("Teste da Groq").setMessage(message).setPositiveButton("OK", null).show()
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
        val titleInput = EditText(this).apply { hint = "Ex.: estudar, reunião, tarefa"; setSingleLine(true) }
        AlertDialog.Builder(this).setTitle("Novo lembrete").setView(titleInput)
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Salvar") { _, _ ->
                val title = titleInput.text.toString().trim().ifBlank { "Lembrete do Gart" }
                val whenEvent = Calendar.getInstance().apply { set(year, month, day, hour, minute, 0); set(Calendar.MILLISECOND, 0) }.timeInMillis
                if (whenEvent <= System.currentTimeMillis()) {
                    AlertDialog.Builder(this).setMessage("Escolha um horário futuro para o lembrete.").setPositiveButton("OK", null).show()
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
        if (sorted.isEmpty()) {
            val empty = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(dp(20), dp(26), dp(20), dp(26)); background = rounded(panel, 18) }
            empty.addView(label("Sua agenda está vazia", 17f, Color.rgb(45, 52, 66), true).apply { gravity = Gravity.CENTER })
            empty.addView(label("Crie um lembrete aqui ou peça ao Gart pelo chat.", 13f, Color.rgb(115, 123, 137), false).apply { gravity = Gravity.CENTER; setPadding(0, dp(5), 0, 0) })
            agendaRows.addView(empty)
            return
        }
        val format = SimpleDateFormat("dd/MM/yyyy  HH:mm", Locale.getDefault())
        sorted.forEach { event ->
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(14), dp(12), dp(10), dp(12)); background = rounded(panel, 18) }
            val details = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            details.addView(label(event.optString("title"), 16f, Color.rgb(38, 45, 58), true))
            details.addView(label(format.format(Date(event.optLong("time"))), 13f, Color.rgb(112, 120, 134), false).apply { setPadding(0, dp(4), 0, 0) })
            row.addView(details, LinearLayout.LayoutParams(0, -2, 1f))
            row.addView(button("Apagar") { AgendaStore.remove(this, event.optString("id")); refreshAgenda() }, LinearLayout.LayoutParams(dp(78), dp(40)))
            val params = LinearLayout.LayoutParams(-1, -2); params.bottomMargin = dp(9)
            agendaRows.addView(row, params)
        }
    }

    private fun explainExactAlarms() {
        val alarm = getSystemService(ALARM_SERVICE) as AlarmManager
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarm.canScheduleExactAlarms()) {
            AlertDialog.Builder(this).setMessage("Os alarmes exatos já estão permitidos neste aparelho.").setPositiveButton("OK", null).show()
            return
        }
        AlertDialog.Builder(this)
            .setTitle("Precisão dos lembretes")
            .setMessage("O Android pode atrasar lembretes para economizar bateria. Você pode permitir alarmes exatos nas configurações do sistema. A decisão fica com você.")
            .setNegativeButton("Agora não", null)
            .setPositiveButton("Abrir configurações") { _, _ ->
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) startActivity(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:$packageName")))
            }.show()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NOTIFICATION_SERVICE) as android.app.NotificationManager
            manager.createNotificationChannel(android.app.NotificationChannel("gart_reminders", "Lembretes do GART", android.app.NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Alertas da agenda do GART"
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 300, 150, 300)
            })
        }
    }

    private fun button(text: String, action: () -> Unit): Button = Button(this).apply {
        this.text = text
        setTextColor(Color.rgb(61, 69, 83))
        background = rounded(Color.rgb(238, 240, 245), 14)
        isAllCaps = false
        setOnClickListener { action() }
    }

    private fun navButton(text: String, action: () -> Unit): Button = button(text, action).apply {
        isAllCaps = false; setTextSize(13f); setOnClickListener { action() }
    }

    private fun accentButton(text: String, action: () -> Unit): Button = button(text, action).apply {
        setTextColor(Color.WHITE); background = rounded(cyan, 16); isAllCaps = false
    }

    private fun rounded(color: Int, radius: Int): GradientDrawable = GradientDrawable().apply {
        setColor(color); cornerRadius = dp(radius).toFloat()
    }

    private fun label(text: String, size: Float, color: Int, bold: Boolean): TextView = TextView(this).apply {
        this.text = text; textSize = size; setTextColor(color)
        if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()
}

