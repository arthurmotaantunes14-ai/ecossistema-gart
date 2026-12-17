package app.gart.mobile

import android.content.Context
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject
import com.google.firebase.FirebaseApp
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.ListenerRegistration

/** Account scoped sync. Local data remains available when the user is signed out. */
object CloudSync {
    private var uid: String? = null
    private var chatListener: ListenerRegistration? = null
    private var agendaListener: ListenerRegistration? = null
    private var onChatChanged: ((JSONArray) -> Unit)? = null
    private var onAgendaChanged: (() -> Unit)? = null
    private var appContext: Context? = null

    fun isConfigured(context: Context): Boolean = FirebaseApp.getApps(context).isNotEmpty()
    fun currentUser() = FirebaseAuth.getInstance().currentUser

    fun start(context: Context, onChat: (JSONArray) -> Unit, onAgenda: () -> Unit) {
        val userId = FirebaseAuth.getInstance().currentUser?.uid ?: return
        if (uid == userId && chatListener != null && agendaListener != null) return
        stop()
        uid = userId
        appContext = context.applicationContext
        onChatChanged = onChat
        onAgendaChanged = onAgenda
        val db = FirebaseFirestore.getInstance()
        val user = db.collection("users").document(userId)
        chatListener = user.collection("chat").addSnapshotListener { snapshot, error ->
            if (error != null || snapshot == null || uid != userId) {
                if (error != null && uid == userId) Toast.makeText(context, "Falha ao sincronizar o chat: ${error.localizedMessage}", Toast.LENGTH_LONG).show()
                return@addSnapshotListener
            }
            val local = readLocalChat(context)
            val remoteIds = snapshot.documents.map { it.id }.toSet()
            val merged = LinkedHashMap<String, JSONObject>()
            for (document in snapshot.documents) {
                val item = JSONObject()
                    .put("id", document.id)
                    .put("role", document.getString("role").orEmpty())
                    .put("content", document.getString("content").orEmpty())
                    .put("createdAt", document.getLong("createdAt") ?: 0L)
                merged[document.id] = item
            }
            for (item in local) {
                val id = item.optString("id")
                if (id.isBlank()) continue
                if (id !in remoteIds) writeChatItem(user.collection("chat").document(id), item)
                merged.putIfAbsent(id, item)
            }
            val ordered = merged.values.sortedBy { it.optLong("createdAt") }
            val result = JSONArray()
            ordered.forEach { result.put(it) }
            onChatChanged?.invoke(result)
        }
        agendaListener = user.collection("agenda").addSnapshotListener { snapshot, error ->
            if (error != null || snapshot == null || uid != userId) {
                if (error != null && uid == userId) Toast.makeText(context, "Falha ao sincronizar a agenda: ${error.localizedMessage}", Toast.LENGTH_LONG).show()
                return@addSnapshotListener
            }
            val local = AgendaStore.all(context)
            val localById = (0 until local.length()).mapNotNull { local.optJSONObject(it) }
                .associateBy { it.optString("id") }
            val remoteById = snapshot.documents.associateBy { it.id }
            for ((id, event) in localById) {
                if (id !in remoteById) writeEvent(user.collection("agenda").document(id), event, false)
            }
            val merged = LinkedHashMap<String, JSONObject>()
            for (document in snapshot.documents) {
                if (document.getBoolean("deleted") == true) continue
                merged[document.id] = JSONObject()
                    .put("id", document.id)
                    .put("title", document.getString("title").orEmpty())
                    .put("time", document.getLong("time") ?: 0L)
            }
            for ((id, event) in localById) {
                if (id !in remoteById) merged[id] = event
            }
            AgendaStore.replaceFromCloud(context, JSONArray().also { array -> merged.values.forEach { array.put(it) } })
            onAgendaChanged?.invoke()
        }
    }

    fun stop() {
        chatListener?.remove()
        agendaListener?.remove()
        chatListener = null
        agendaListener = null
        uid = null
        onChatChanged = null
        onAgendaChanged = null
        appContext = null
    }

    fun syncMessage(item: JSONObject) {
        val userId = uid ?: return
        val id = item.optString("id")
        if (id.isBlank()) return
        writeChatItem(FirebaseFirestore.getInstance().collection("users").document(userId).collection("chat").document(id), item)
    }

    fun syncEvent(event: JSONObject, deleted: Boolean) {
        val userId = uid ?: return
        val id = event.optString("id")
        if (id.isBlank()) return
        writeEvent(FirebaseFirestore.getInstance().collection("users").document(userId).collection("agenda").document(id), event, deleted)
    }

    private fun writeChatItem(reference: com.google.firebase.firestore.DocumentReference, item: JSONObject) {
        reference.set(mapOf(
            "role" to item.optString("role"),
            "content" to item.optString("content"),
            "createdAt" to item.optLong("createdAt")
        )).addOnFailureListener { error -> appContext?.let { Toast.makeText(it, "Falha ao salvar uma mensagem na nuvem: ${error.localizedMessage}", Toast.LENGTH_LONG).show() } }
    }

    private fun writeEvent(reference: com.google.firebase.firestore.DocumentReference, event: JSONObject, deleted: Boolean) {
        reference.set(mapOf(
            "id" to event.optString("id"),
            "title" to event.optString("title"),
            "time" to event.optLong("time"),
            "deleted" to deleted
        )).addOnFailureListener { error -> appContext?.let { Toast.makeText(it, "Falha ao salvar a agenda na nuvem: ${error.localizedMessage}", Toast.LENGTH_LONG).show() } }
    }

    private fun readLocalChat(context: Context): List<JSONObject> {
        val raw = SecureStore.read(context, "chat_history")
        val saved = try { if (raw.isNullOrBlank()) JSONArray() else JSONArray(raw) } catch (_: Exception) { JSONArray() }
        return (0 until saved.length()).mapNotNull { saved.optJSONObject(it) }
    }
}

