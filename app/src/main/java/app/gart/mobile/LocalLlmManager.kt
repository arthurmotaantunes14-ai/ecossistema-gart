package app.gart.mobile

import android.content.Context
import android.net.Uri
import android.os.Handler
import android.os.Looper
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.Conversation
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.SamplerConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

data class LocalModelSpec(
    val id: String,
    val name: String,
    val fileName: String,
    val sizeLabel: String,
    val description: String,
    val url: String
)

class LocalLlmManager(context: Context) {
    private val appContext = context.applicationContext
    private val mainHandler = Handler(Looper.getMainLooper())
    private val executor = Executors.newSingleThreadExecutor()
    private val scope = CoroutineScope(SupervisorJob() + executor.asCoroutineDispatcher())
    private val mutex = Mutex()

    private var engine: Engine? = null
    private var conversation: Conversation? = null
    private var loadedModelPath: String? = null
    private var loadedBackendName: String = "CPU"

    @Volatile
    var isReady: Boolean = false
        private set

    @Volatile
    var isBusy: Boolean = false
        private set

    @Volatile
    var isLoading: Boolean = false
        private set

    @Volatile
    var isDownloading: Boolean = false
        private set

    private val downloadCancelled = AtomicBoolean(false)

    companion object {
        private const val PREFS = "arth_local_ai"
        private const val KEY_ACTIVE_MODEL = "active_model_path"
        private const val KEY_BACKEND = "preferred_backend"

        val CATALOG = listOf(
            LocalModelSpec(
                id = "qwen3-0.6b",
                name = "Arth Mini (Qwen3 0.6B)",
                fileName = "Qwen3-0.6B.litertlm",
                sizeLabel = "~585 MB",
                description = "Rápido e leve. Ideal para a maioria dos celulares (4 GB+ RAM).",
                url = "https://huggingface.co/litert-community/Qwen3-0.6B/resolve/main/Qwen3-0.6B.litertlm"
            ),
            LocalModelSpec(
                id = "gemma4-e2b",
                name = "Arth Plus (Gemma 4 E2B)",
                fileName = "gemma-4-E2B-it.litertlm",
                sizeLabel = "~2,3 GB",
                description = "Mais inteligente e detalhado. Recomendado para celulares com 6 GB+ RAM.",
                url = "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/main/gemma-4-E2B-it.litertlm"
            )
        )
    }

    fun modelsDir(): File = File(appContext.filesDir, "arth_models").apply { mkdirs() }

    fun getPreferredBackend(): String =
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_BACKEND, "CPU") ?: "CPU"

    fun setPreferredBackend(backend: String) {
        appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_BACKEND, if (backend == "GPU") "GPU" else "CPU").apply()
    }

    fun getActiveModelPath(): String? {
        val saved = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY_ACTIVE_MODEL, null)
        if (!saved.isNullOrBlank() && File(saved).exists()) return saved
        val firstDownloaded = listDownloadedModels().firstOrNull()
        if (firstDownloaded != null) {
            setActiveModelPath(firstDownloaded.absolutePath)
            return firstDownloaded.absolutePath
        }
        return null
    }

    fun setActiveModelPath(path: String?) {
        val prefs = appContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
        if (path == null) prefs.remove(KEY_ACTIVE_MODEL) else prefs.putString(KEY_ACTIVE_MODEL, path)
        prefs.apply()
    }

    fun listDownloadedModels(): List<File> =
        modelsDir().listFiles { f -> f.isFile && f.name.endsWith(".litertlm", ignoreCase = true) }
            ?.sortedBy { it.name }
            ?: emptyList()

    fun isCatalogModelDownloaded(spec: LocalModelSpec): Boolean =
        File(modelsDir(), spec.fileName).let { it.exists() && it.length() > 1024 * 1024 }

    fun activeModelLabel(): String {
        val path = loadedModelPath ?: getActiveModelPath() ?: return "Nenhum modelo"
        val name = File(path).name
        val catalogMatch = CATALOG.firstOrNull { it.fileName == name }
        val base = catalogMatch?.name ?: name.removeSuffix(".litertlm")
        return if (isReady) "$base ($loadedBackendName)" else base
    }

    fun loadModel(
        modelPath: String,
        systemPrompt: String,
        preferGpu: Boolean = getPreferredBackend() == "GPU",
        onResult: (Boolean, String) -> Unit
    ) {
        scope.launch {
            mutex.withLock {
                if (engine != null && loadedModelPath == modelPath && isReady) {
                    mainHandler.post { onResult(true, "Modelo local pronto (${activeModelLabel()}).") }
                    return@launch
                }
                val file = File(modelPath)
                if (!file.exists() || file.length() < 1024) {
                    mainHandler.post { onResult(false, "Arquivo do modelo não encontrado.") }
                    return@launch
                }
                isLoading = true
                releaseInternal()
                try {
                    val backendToUse = if (preferGpu) Backend.GPU() else Backend.CPU()
                    val backendLabel = if (preferGpu) "GPU" else "CPU"
                    var initializedEngine: Engine? = null
                    var usedLabel = backendLabel
                    try {
                        val cfg = EngineConfig(
                            modelPath = modelPath,
                            backend = backendToUse,
                            cacheDir = appContext.cacheDir.absolutePath
                        )
                        initializedEngine = Engine(cfg).also { it.initialize() }
                    } catch (gpuErr: Exception) {
                        if (preferGpu) {
                            val cpuCfg = EngineConfig(
                                modelPath = modelPath,
                                backend = Backend.CPU(),
                                cacheDir = appContext.cacheDir.absolutePath
                            )
                            initializedEngine = Engine(cpuCfg).also { it.initialize() }
                            usedLabel = "CPU"
                        } else {
                            throw gpuErr
                        }
                    }

                    engine = initializedEngine
                    loadedModelPath = modelPath
                    loadedBackendName = usedLabel
                    setActiveModelPath(modelPath)

                    conversation = checkNotNull(engine).createConversation(
                        ConversationConfig(
                            systemInstruction = Contents.of(systemPrompt),
                            samplerConfig = SamplerConfig(topK = 20, topP = 0.9, temperature = 0.7)
                        )
                    )
                    isReady = true
                    isLoading = false
                    mainHandler.post { onResult(true, "Modelo local carregado (${activeModelLabel()}).") }
                } catch (e: Exception) {
                    releaseInternal()
                    isLoading = false
                    mainHandler.post {
                        onResult(false, "Não foi possível iniciar o modelo local: ${e.message ?: "erro desconhecido"}")
                    }
                }
            }
        }
    }

    fun resetConversation(systemPrompt: String, onDone: (() -> Unit)? = null) {
        scope.launch {
            mutex.withLock {
                if (!isReady || engine == null) {
                    onDone?.let { mainHandler.post(it) }
                    return@launch
                }
                while (isBusy) {
                    conversation?.cancelProcess()
                    delay(80)
                }
                try {
                    conversation?.close()
                } catch (_: Exception) {
                }
                conversation = null
                try {
                    conversation = engine?.createConversation(
                        ConversationConfig(
                            systemInstruction = Contents.of(systemPrompt),
                            samplerConfig = SamplerConfig(topK = 20, topP = 0.9, temperature = 0.7)
                        )
                    )
                } catch (_: Exception) {
                    isReady = false
                }
                onDone?.let { mainHandler.post(it) }
            }
        }
    }

    fun sendStreaming(
        prompt: String,
        onChunk: (String) -> Unit,
        onComplete: (String) -> Unit,
        onError: (String) -> Unit
    ) {
        scope.launch {
            if (!isReady || conversation == null) {
                mainHandler.post { onError("Modelo local não está carregado.") }
                return@launch
            }
            if (isBusy) {
                mainHandler.post { onError("Aguarde a resposta anterior terminar.") }
                return@launch
            }
            isBusy = true
            val fullReply = StringBuilder()
            try {
                val conv = checkNotNull(conversation)
                conv.sendMessageAsync(prompt).collect { message ->
                    val chunk = message.toString()
                    if (chunk.isNotEmpty()) {
                        fullReply.append(chunk)
                        val snapshot = fullReply.toString()
                        mainHandler.post { onChunk(snapshot) }
                    }
                }
                val finalText = fullReply.toString().trim().ifBlank { "Pronto." }
                mainHandler.post { onComplete(finalText) }
            } catch (e: Exception) {
                val partial = fullReply.toString().trim()
                if (partial.isNotEmpty()) {
                    mainHandler.post { onComplete(partial) }
                } else {
                    mainHandler.post { onError(e.message ?: "Erro ao gerar resposta local.") }
                }
            } finally {
                isBusy = false
            }
        }
    }

    fun generateOnceSync(systemPrompt: String, userPrompt: String): String {
        val currentEngine = engine ?: throw IllegalStateException("Modelo local não carregado.")
        val tempConv = currentEngine.createConversation(
            ConversationConfig(
                systemInstruction = Contents.of(systemPrompt),
                samplerConfig = SamplerConfig(topK = 20, topP = 0.85, temperature = 0.4)
            )
        )
        return try {
            tempConv.sendMessage(userPrompt).toString().trim()
        } finally {
            try {
                tempConv.close()
            } catch (_: Exception) {
            }
        }
    }

    fun cancelGeneration() {
        try {
            conversation?.cancelProcess()
        } catch (_: Exception) {
        }
    }

    fun downloadModel(
        spec: LocalModelSpec,
        onProgress: (downloadedBytes: Long, totalBytes: Long) -> Unit,
        onFinished: (Boolean, String) -> Unit
    ) {
        if (isDownloading) {
            onFinished(false, "Já existe um download em andamento.")
            return
        }
        isDownloading = true
        downloadCancelled.set(false)
        Thread {
            val destFile = File(modelsDir(), spec.fileName)
            val tempFile = File(modelsDir(), "${spec.fileName}.tmp")
            var conn: HttpURLConnection? = null
            try {
                var currentUrl = spec.url
                var redirects = 0
                while (redirects < 6) {
                    conn = (URL(currentUrl).openConnection() as HttpURLConnection).apply {
                        instanceFollowRedirects = false
                        connectTimeout = 20000
                        readTimeout = 30000
                        setRequestProperty("User-Agent", "Arth-Android/0.9")
                    }
                    val code = conn.responseCode
                    if (code in 300..399) {
                        val loc = conn.getHeaderField("Location") ?: break
                        conn.disconnect()
                        currentUrl = URL(URL(currentUrl), loc).toString()
                        redirects++
                    } else {
                        break
                    }
                }
                val activeConn = checkNotNull(conn)
                if (activeConn.responseCode !in 200..299) {
                    throw IllegalStateException("Servidor retornou HTTP ${activeConn.responseCode}")
                }
                val total = activeConn.contentLengthLong
                var downloaded = 0L
                val buffer = ByteArray(64 * 1024)
                var lastReport = 0L
                activeConn.inputStream.use { input ->
                    FileOutputStream(tempFile).use { output ->
                        while (true) {
                            if (downloadCancelled.get()) {
                                throw InterruptedException("Download cancelado")
                            }
                            val read = input.read(buffer)
                            if (read <= 0) break
                            output.write(buffer, 0, read)
                            downloaded += read
                            val now = System.currentTimeMillis()
                            if (now - lastReport > 200) {
                                lastReport = now
                                val snap = downloaded
                                mainHandler.post { onProgress(snap, total) }
                            }
                        }
                    }
                }
                if (destFile.exists()) destFile.delete()
                if (!tempFile.renameTo(destFile)) {
                    throw IllegalStateException("Não foi possível salvar o arquivo do modelo.")
                }
                setActiveModelPath(destFile.absolutePath)
                isDownloading = false
                mainHandler.post { onFinished(true, destFile.absolutePath) }
            } catch (e: Exception) {
                tempFile.delete()
                isDownloading = false
                val msg = if (downloadCancelled.get()) "Download cancelado." else (e.message ?: "Falha no download.")
                mainHandler.post { onFinished(false, msg) }
            } finally {
                conn?.disconnect()
            }
        }.start()
    }

    fun cancelDownload() {
        downloadCancelled.set(true)
    }

    fun importModelFromUri(uri: Uri, displayName: String?, onFinished: (Boolean, String) -> Unit) {
        Thread {
            val safeName = (displayName ?: "modelo_local.litertlm")
                .replace(Regex("[^a-zA-Z0-9._-]"), "_")
                .let { if (it.endsWith(".litertlm", ignoreCase = true)) it else "$it.litertlm" }
            val dest = File(modelsDir(), safeName)
            val temp = File(modelsDir(), "$safeName.tmp")
            try {
                appContext.contentResolver.openInputStream(uri)?.use { input ->
                    FileOutputStream(temp).use { output ->
                        input.copyTo(output, 64 * 1024)
                    }
                } ?: throw IllegalStateException("Não foi possível ler o arquivo selecionado.")
                if (dest.exists()) dest.delete()
                if (!temp.renameTo(dest)) throw IllegalStateException("Falha ao salvar modelo importado.")
                setActiveModelPath(dest.absolutePath)
                mainHandler.post { onFinished(true, dest.absolutePath) }
            } catch (e: Exception) {
                temp.delete()
                mainHandler.post { onFinished(false, e.message ?: "Falha ao importar modelo.") }
            }
        }.start()
    }

    fun deleteModel(file: File, onDone: () -> Unit) {
        scope.launch {
            mutex.withLock {
                if (loadedModelPath == file.absolutePath) {
                    releaseInternal()
                }
                if (getActiveModelPath() == file.absolutePath) {
                    setActiveModelPath(null)
                }
                file.delete()
                mainHandler.post(onDone)
            }
        }
    }

    private suspend fun releaseInternal() {
        isReady = false
        while (isBusy) {
            try {
                conversation?.cancelProcess()
            } catch (_: Exception) {
            }
            delay(80)
        }
        try {
            conversation?.close()
        } catch (_: Exception) {
        }
        conversation = null
        try {
            engine?.close()
        } catch (_: Exception) {
        }
        engine = null
        loadedModelPath = null
    }

    fun shutdown() {
        scope.launch {
            mutex.withLock {
                releaseInternal()
            }
            executor.shutdown()
        }.invokeOnCompletion { scope.cancel() }
    }
}
