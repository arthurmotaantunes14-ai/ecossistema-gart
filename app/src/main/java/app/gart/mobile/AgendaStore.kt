package app.gart.mobile

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject

object AgendaStore {
    private const val PREFS = "gart_agenda"
    private const val EVENTS = "events"

    fun all(context: Context): JSONArray = try {
        JSONArray(context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(EVENTS, "[]"))
    } catch (_: Exception) { JSONArray() }

    fun add(context: Context, event: JSONObject) {
        val items = all(context)
        items.put(event)
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(EVENTS, items.toString()).apply()
        ReminderScheduler.schedule(context, event)
        CloudSync.syncEvent(event, false)
    }

    fun remove(context: Context, id: String) {
        val current = all(context)
        val next = JSONArray()
        for (i in 0 until current.length()) {
            val item = current.optJSONObject(i) ?: continue
            if (item.optString("id") != id) next.put(item)
        }
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(EVENTS, next.toString()).apply()
        ReminderScheduler.cancel(context, id)
        CloudSync.syncEvent(currentEvent(current, id), true)
    }

    fun replaceFromCloud(context: Context, events: JSONArray) {
        val old = all(context)
        val nextIds = (0 until events.length()).mapNotNull { events.optJSONObject(it)?.optString("id") }.toSet()
        for (i in 0 until old.length()) {
            val item = old.optJSONObject(i) ?: continue
            if (item.optString("id") !in nextIds) ReminderScheduler.cancel(context, item.optString("id"))
        }
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(EVENTS, events.toString()).apply()
        for (i in 0 until events.length()) events.optJSONObject(i)?.let { ReminderScheduler.schedule(context, it) }
    }

    private fun currentEvent(events: JSONArray, id: String): JSONObject =
        (0 until events.length()).mapNotNull { events.optJSONObject(it) }.firstOrNull { it.optString("id") == id }
            ?: JSONObject().put("id", id).put("title", "Lembrete apagado").put("time", 1L)
}

object ReminderScheduler {
    fun schedule(context: Context, event: JSONObject) {
        val time = event.optLong("time", 0L)
        if (time <= System.currentTimeMillis()) return
        val id = event.optString("id")
        val intent = Intent(context, ReminderReceiver::class.java).apply {
            putExtra("event_id", id)
            putExtra("event_title", event.optString("title", "GART lembrete"))
        }
        val pending = PendingIntent.getBroadcast(
            context, id.hashCode(), intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val alarm = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val exactAllowed = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || alarm.canScheduleExactAlarms()
        if (exactAllowed) alarm.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, time, pending)
        else alarm.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, time, pending)
    }

    fun cancel(context: Context, id: String) {
        val intent = Intent(context, ReminderReceiver::class.java)
        val pending = PendingIntent.getBroadcast(
            context, id.hashCode(), intent,
            PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE
        )
        if (pending != null) (context.getSystemService(Context.ALARM_SERVICE) as AlarmManager).cancel(pending)
    }

    fun restore(context: Context) {
        val events = AgendaStore.all(context)
        for (i in 0 until events.length()) {
            val event = events.optJSONObject(i) ?: continue
            schedule(context, event)
        }
    }
}

