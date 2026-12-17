package app.gart.mobile

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.app.AlarmManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.UUID

class MainActivity : Activity() {
    private val bg = Color.rgb(18, 18, 20)
    private val panel = Color.rgb(39, 39, 42)
    private val cyan = Color.rgb(0, 217, 245)
    private lateinit var root: LinearLayout
    private lateinit var chatPage: LinearLayout
    private lateinit var agendaPage: LinearLayout
    private lateinit var chatLines: LinearLayout
    private lateinit var chatScroll: ScrollView
    private lateinit var keyField: EditText
    private lateinit var messageField: EditText
    private val messages = JSONArray().put(JSONObject().put("role", "system").put("content", "Você é o GART, um engenheiro de software prestativo especialista em Python, HTML, CSS e JavaScript. Responda de forma clara e direta."))
    private var sending = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg
        window.navigationBarColor = bg
        createNotificationChannel()
        ReminderScheduler.restore(this)
        buildShell()
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 301)
        }
    }

    private fun buildShell() {
        root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(12), dp(14), dp(12)); setBackgroundColor(bg) }
        val title = label("⚡ G.A.R.T.", 24f, cyan, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(4), 0, dp(10)) }
        root.addView(title, LinearLayout.LayoutParams(-1, dp(48)))
        val tabs = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, 0, 0, dp(8)) }
        tabs.addView(button("Chat") { showPage(chatPage) }, LinearLayout.LayoutParams(0, dp(44), 1f))
        tabs.addView(button("Agenda") { showPage(agendaPage); refreshAgenda() }, LinearLayout.LayoutParams(0, dp(44), 1f))
        root.addView(tabs)
        chatPage = buildChatPage()
        agendaPage = buildAgendaPage()
        root.addView(chatPage, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(agendaPage, LinearLayout.LayoutParams(-1, 0, 1f))
        showPage(chatPage)
        setContentView(root)
    }

    private fun buildChatPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        keyField = EditText(this).apply {
            hint = "Chave da Groq (só nesta sessão)"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setSingleLine(true); setTextColor(Color.WHITE); setHintTextColor(Color.LTGRAY); setBackgroundColor(panel)
        }
        page.addView(keyField, LinearLayout.LayoutParams(-1, dp(52)))
        chatScroll = ScrollView(this)
        chatLines = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(2), dp(10), dp(2), dp(10)) }
        chatScroll.addView(chatLines)
        page.addView(chatScroll, LinearLayout.LayoutParams(-1, 0, 1f))
        addChatLine("GART", "Pronto. Digite sua chave da Groq para conversar.")
        val inputRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        messageField = EditText(this).apply {
            hint = "Escreva uma mensagem"; setSingleLine(true); setTextColor(Color.WHITE); setHintTextColor(Color.LTGRAY); setBackgroundColor(panel)
        }
        inputRow.addView(messageField, LinearLayout.LayoutParams(0, dp(52), 1f))
        inputRow.addView(button("Enviar") { sendMessage() }, LinearLayout.LayoutParams(dp(86), dp(48)))
        page.addView(inputRow)
        return page
    }

    private fun buildAgendaPage(): LinearLayout {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        page.addView(button("＋ Novo lembrete") { chooseDate() }, LinearLayout.LayoutParams(-1, dp(48)))
        page.addView(button("Ajustar precisão dos alarmes") { explainExactAlarms() }, LinearLayout.LayoutParams(-1, dp(44)))
        val scroll = ScrollView(this)
        agendaRows = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(8), 0, 0) }
        scroll.addView(agendaRows)
        page.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        return page
    }

    private lateinit var agendaRows: LinearLayout

    private fun showPage(page: LinearLayout) {
        chatPage.visibility = if (page === chatPage) View.VISIBLE else View.GONE
        agendaPage.visibility = if (page === agendaPage) View.VISIBLE else View.GONE
    }

    private fun sendMessage() {
        if (sending) { addChatLine("GART", "Aguarde a resposta anterior terminar."); return }
        val apiKey = keyField.text.toString().trim()
        val prompt = messageField.text.toString().trim()
        if (apiKey.isBlank()) { addChatLine("Aviso", "Informe sua chave da Groq."); return }
        if (prompt.isBlank()) return
        addChatLine("Você", prompt)
        messageField.text.clear()
        messages.put(JSONObject().put("role", "user").put("content", prompt))
        val body = JSONObject().put("model", "openai/gpt-oss-20b").put("messages", JSONArray(messages.toString())).put("temperature", 0.7).toString()
        sending = true
        Thread {
            var result: String
            try {
                val connection = (URL("https://api.groq.com/openai/v1/chat/completions").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"; connectTimeout = 20000; readTimeout = 60000; doOutput = true
                    setRequestProperty("Authorization", "Bearer $apiKey")
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
                connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
                val stream = if (connection.responseCode in 200..299) connection.inputStream else connection.errorStream
                val raw = stream.bufferedReader().use { it.readText() }
                if (connection.responseCode !in 200..299) throw IllegalStateException("HTTP ${connection.responseCode}")
                result = JSONObject(raw).getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content", "")
                messages.put(JSONObject().put("role", "assistant").put("content", result))
            } catch (e: Exception) {
                result = "Não consegui conectar à Groq. Confira a internet e a chave. ${e.message ?: ""}"
            }
            runOnUiThread { sending = false; addChatLine("GART", result) }
        }.start()
    }

    private fun addChatLine(who: String, text: String) {
        val view = label("$who\n$text", 16f, Color.WHITE, false)
        view.setPadding(dp(10), dp(8), dp(10), dp(8))
        chatLines.addView(view, LinearLayout.LayoutParams(-1, -2))
        chatScroll.post { chatScroll.fullScroll(View.FOCUS_DOWN) }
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
                val title = titleInput.text.toString().trim().ifBlank { "Lembrete do GART" }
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
            agendaRows.addView(label("Nenhum lembrete por enquanto.", 16f, Color.LTGRAY, false))
            return
        }
        val format = SimpleDateFormat("dd/MM/yyyy  HH:mm", Locale.getDefault())
        sorted.forEach { event ->
            val row = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10), dp(8), dp(10), dp(8)); setBackgroundColor(panel) }
            row.addView(label(event.optString("title"), 17f, Color.WHITE, true))
            row.addView(label(format.format(Date(event.optLong("time"))), 14f, Color.LTGRAY, false))
            row.addView(button("Apagar lembrete") { AgendaStore.remove(this, event.optString("id")); refreshAgenda() })
            val params = LinearLayout.LayoutParams(-1, -2); params.bottomMargin = dp(8)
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
        setTextColor(Color.BLACK)
        setBackgroundColor(cyan)
        setOnClickListener { action() }
    }

    private fun label(text: String, size: Float, color: Int, bold: Boolean): TextView = TextView(this).apply {
        this.text = text; textSize = size; setTextColor(color)
        if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()
}
