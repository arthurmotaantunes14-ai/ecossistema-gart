package app.gart.team

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

data class GeminiResult(
    val text: String,
    val tokens: Int
)

object GeminiTeamClient {
    private val MODEL_CANDIDATES = listOf("gemini-2.5-flash", "gemini-2.0-flash")

    suspend fun testAndActivateKey(apiKey: String): Pair<Boolean, String> = withContext(Dispatchers.IO) {
        val cleaned = apiKey.trim()
        if (cleaned.isBlank()) {
            return@withContext false to "Cole uma chave de API antes de ativar."
        }
        var lastError = "Erro desconhecido"
        for (model in MODEL_CANDIDATES) {
            try {
                val res = callGemini(
                    apiKey = cleaned,
                    model = model,
                    systemInstruction = "Responda apenas OK.",
                    userPrompt = "OK",
                    jsonMode = false
                )
                if (res.text.isNotBlank()) {
                    return@withContext true to "Chave ativada com sucesso ($model)!"
                }
            } catch (e: Exception) {
                lastError = e.message ?: e.javaClass.simpleName
            }
        }
        false to "Falha ao ativar chave: $lastError"
    }

    suspend fun runPrompter(
        apiKey: String,
        shortInput: String,
        historyContext: String
    ): Pair<PrompterPlan, Int> = withContext(Dispatchers.IO) {
        val rosterList = TEAM_ROSTER
            .filter { it.id != "prompter" }
            .joinToString("\n") { "- ${it.id} (${it.name} - ${it.role})" }

        val system = """
            ${ROSTER_BY_ID["prompter"]?.identity}
            Retorne EXATAMENTE um JSON válido com este formato:
            {
              "summary_pt": "Resumo de 1 linha em português",
              "enhanced_prompt": "Versão melhorada, completa e estruturada do pedido",
              "dispatches": [
                {
                  "agent_id": "orchestrator|researcher|coder|reviewer|tester|debugger|ui_designer|docs_writer|devops",
                  "task_prompt": "Tarefa específica e clara para este agente",
                  "reason": "Por que este agente foi escolhido"
                }
              ]
            }
        """.trimIndent()

        val prompt = buildString {
            append("Especialistas disponíveis:\n$rosterList\n\n")
            if (historyContext.isNotBlank()) {
                append("Histórico recente do chat:\n$historyContext\n\n")
            }
            append("Pedido curto do usuário:\n\"$shortInput\"\n\n")
            append("Escolha de 1 a 4 especialistas e melhore o prompt no estilo AntiGravity.")
        }

        val result = callWithFallback(apiKey, system, prompt, jsonMode = true)
        val jsonText = extractJsonObject(result.text)
        val obj = JSONObject(jsonText)
        val dispatchesArr = obj.optJSONArray("dispatches") ?: JSONArray()
        val dispatches = mutableListOf<AgentDispatch>()
        for (i in 0 until dispatchesArr.length()) {
            val d = dispatchesArr.getJSONObject(i)
            val aid = d.optString("agent_id", "orchestrator")
            if (ROSTER_BY_ID.containsKey(aid) && aid != "prompter") {
                dispatches.add(
                    AgentDispatch(
                        agentId = aid,
                        taskPrompt = d.optString("task_prompt", shortInput),
                        reason = d.optString("reason", "Especialista designado")
                    )
                )
            }
        }
        if (dispatches.isEmpty()) {
            dispatches.add(
                AgentDispatch(
                    agentId = "orchestrator",
                    taskPrompt = obj.optString("enhanced_prompt", shortInput),
                    reason = "Coordenação geral"
                )
            )
        }
        PrompterPlan(
            summaryPt = obj.optString("summary_pt", "Pedido estruturado para o time."),
            enhancedPrompt = obj.optString("enhanced_prompt", shortInput),
            dispatches = dispatches
        ) to result.tokens
    }

    suspend fun runSpecialist(
        apiKey: String,
        profile: AgentProfile,
        taskPrompt: String,
        historyContext: String
    ): GeminiResult = withContext(Dispatchers.IO) {
        val prompt = if (historyContext.isNotBlank()) {
            "Histórico recente:\n$historyContext\n\nTarefa atual:\n$taskPrompt"
        } else {
            taskPrompt
        }
        callWithFallback(apiKey, profile.identity, prompt, jsonMode = false)
    }

    private fun callWithFallback(
        apiKey: String,
        systemInstruction: String,
        userPrompt: String,
        jsonMode: Boolean
    ): GeminiResult {
        var lastErr: Exception? = null
        for (model in MODEL_CANDIDATES) {
            try {
                return callGemini(apiKey, model, systemInstruction, userPrompt, jsonMode)
            } catch (e: Exception) {
                lastErr = e
            }
        }
        throw lastErr ?: IllegalStateException("Falha ao chamar Gemini")
    }

    private fun callGemini(
        apiKey: String,
        model: String,
        systemInstruction: String,
        userPrompt: String,
        jsonMode: Boolean
    ): GeminiResult {
        val url = URL("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent?key=${apiKey.trim()}")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 20_000
            readTimeout = 45_000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=UTF-8")
        }

        val payload = JSONObject().apply {
            put(
                "systemInstruction",
                JSONObject().put("parts", JSONArray().put(JSONObject().put("text", systemInstruction)))
            )
            put(
                "contents",
                JSONArray().put(
                    JSONObject()
                        .put("role", "user")
                        .put("parts", JSONArray().put(JSONObject().put("text", userPrompt)))
                )
            )
            if (jsonMode) {
                put(
                    "generationConfig",
                    JSONObject().put("responseMimeType", "application/json")
                )
            }
        }

        OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
            writer.write(payload.toString())
        }

        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else conn.errorStream
        val raw = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
        conn.disconnect()

        if (code !in 200..299) {
            val errMsg = try {
                JSONObject(raw).optJSONObject("error")?.optString("message") ?: raw
            } catch (_: Exception) {
                raw
            }
            throw IllegalStateException("HTTP $code: $errMsg")
        }

        val root = JSONObject(raw)
        val candidates = root.optJSONArray("candidates") ?: JSONArray()
        val text = if (candidates.length() > 0) {
            val parts = candidates.getJSONObject(0)
                .optJSONObject("content")
                ?.optJSONArray("parts")
            parts?.optJSONObject(0)?.optString("text", "") ?: ""
        } else {
            ""
        }
        val tokens = root.optJSONObject("usageMetadata")?.optInt("totalTokenCount", 0) ?: 0
        return GeminiResult(text = text.trim(), tokens = tokens)
    }

    private fun extractJsonObject(raw: String): String {
        val start = raw.indexOf('{')
        val end = raw.lastIndexOf('}')
        return if (start >= 0 && end > start) raw.substring(start, end + 1) else raw
    }
}
