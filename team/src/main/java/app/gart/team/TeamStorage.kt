package app.gart.team

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

class TeamStorage(context: Context) {
    private val prefs = context.getSharedPreferences("team_dashboard_prefs", Context.MODE_PRIVATE)

    fun getApiKey(): String = prefs.getString("api_key", "") ?: ""

    fun saveApiKey(key: String, activated: Boolean) {
        prefs.edit()
            .putString("api_key", key.trim())
            .putBoolean("key_activated", activated)
            .apply()
    }

    fun isKeyActivated(): Boolean = prefs.getBoolean("key_activated", false) && getApiKey().isNotBlank()

    fun isDirectPermission(): Boolean = prefs.getBoolean("direct_permission", true)

    fun setDirectPermission(enabled: Boolean) {
        prefs.edit().putBoolean("direct_permission", enabled).apply()
    }

    fun getCurrentChat(): String = prefs.getString("current_chat", "principal") ?: "principal"

    fun setCurrentChat(name: String) {
        prefs.edit().putString("current_chat", name).apply()
    }

    fun listChats(): List<String> {
        val raw = prefs.getString("chat_list", "[\"principal\"]") ?: "[\"principal\"]"
        return try {
            val arr = JSONArray(raw)
            val list = mutableListOf<String>()
            for (i in 0 until arr.length()) {
                list.add(arr.getString(i))
            }
            if (list.isEmpty()) listOf("principal") else list
        } catch (_: Exception) {
            listOf("principal")
        }
    }

    fun ensureChatExists(name: String) {
        val current = listChats().toMutableList()
        if (!current.contains(name)) {
            current.add(name)
            prefs.edit().putString("chat_list", JSONArray(current).toString()).apply()
        }
    }

    fun loadFeed(chatName: String): List<FeedItem> {
        val raw = prefs.getString("feed_$chatName", "[]") ?: "[]"
        return try {
            val arr = JSONArray(raw)
            val list = mutableListOf<FeedItem>()
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                list.add(
                    FeedItem(
                        id = o.optLong("id", i.toLong()),
                        timestamp = o.optString("timestamp", ""),
                        author = o.optString("author", ""),
                        emoji = o.optString("emoji", ""),
                        title = o.optString("title", ""),
                        body = o.optString("body", ""),
                        kind = o.optString("kind", "system")
                    )
                )
            }
            list
        } catch (_: Exception) {
            emptyList()
        }
    }

    fun saveFeed(chatName: String, items: List<FeedItem>) {
        ensureChatExists(chatName)
        val trimmed = if (items.size > 60) items.takeLast(60) else items
        val arr = JSONArray()
        for (item in trimmed) {
            arr.put(
                JSONObject().apply {
                    put("id", item.id)
                    put("timestamp", item.timestamp)
                    put("author", item.author)
                    put("emoji", item.emoji)
                    put("title", item.title)
                    put("body", item.body)
                    put("kind", item.kind)
                }
            )
        }
        prefs.edit().putString("feed_$chatName", arr.toString()).apply()
    }
}
