"""
Sincronização em tempo real do chat e da agenda do GART Desktop com o Firebase Firestore
(projeto gart-afa3e), usando exatamente o mesmo schema do app Android (CloudSync.kt):
  - /users/{uid}/chat/{messageId}: { role, content, createdAt }
  - /users/{uid}/agenda/{eventId}: { id, title, time, deleted }
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime


class GartFirestoreSync:
    """Sincroniza conversas e lembretes entre celular e PC via Firestore REST API."""

    def __init__(self, auth, on_chat_updated, on_agenda_updated, on_status=None, poll_interval=3.0):
        self.auth = auth
        self.on_chat_updated = on_chat_updated
        self.on_agenda_updated = on_agenda_updated
        self.on_status = on_status
        self.poll_interval = poll_interval

        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._running = False
        self._last_chat_sig = ""
        self._last_agenda_sig = ""

    def _base_url(self, uid):
        project = self.auth.project_id()
        return f"https://firestore.googleapis.com/v1/projects/{urllib.parse.quote(project)}/databases/(default)/documents/users/{urllib.parse.quote(uid)}"

    def _request(self, method, url, token, body=None):
        headers = {"Authorization": f"Bearer {token}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=18) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Firestore ({e.code}): {raw[:220]}") from e

    def _list_collection(self, uid, collection, token):
        docs = []
        page_token = ""
        base = f"{self._base_url(uid)}/{collection}?pageSize=200"
        while True:
            url = f"{base}&pageToken={urllib.parse.quote(page_token)}" if page_token else base
            res = self._request("GET", url, token)
            docs.extend(res.get("documents", []))
            page_token = res.get("nextPageToken", "")
            if not page_token:
                break
        return docs

    def _emit_status(self, text, ok=True):
        if self.on_status:
            self.on_status(text, ok)

    def start(self, get_local_chat, get_local_agenda):
        """Inicia sincronização em segundo plano (atualização quase instantânea)."""
        user = self.auth.current_user()
        if not user or not self.auth.sync_enabled():
            self.stop()
            return
        if self._running:
            return
        self._stop_event.clear()
        self._running = True
        self._get_local_chat = get_local_chat
        self._get_local_agenda = get_local_agenda
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._emit_status("Sync ativa", True)

    def stop(self):
        self._running = False
        self._stop_event.set()
        self._thread = None

    def is_running(self):
        return self._running

    def _loop(self):
        while not self._stop_event.is_set():
            try:
                self.sync_once()
            except Exception as e:
                self._emit_status(f"Sync: {str(e)[:40]}", False)
            self._stop_event.wait(self.poll_interval)

    def sync_once(self):
        user = self.auth.current_user()
        if not user or not self.auth.sync_enabled():
            return
        uid = user.get("localId")
        token = self.auth.ensure_valid_token()
        if not uid or not token:
            return
        with self._lock:
            self._sync_chat(uid, token)
            self._sync_agenda(uid, token)
        self._emit_status("Sync ativa · atualizado", True)

    def push_message(self, item):
        """Envia imediatamente uma mensagem local para o Firestore."""
        user = self.auth.current_user()
        if not user or not self.auth.sync_enabled():
            return
        role = item.get("role", "")
        content = str(item.get("content", ""))
        if role not in ("user", "assistant") or not content:
            return
        msg_id = item.get("id") or str(uuid.uuid4())
        item["id"] = msg_id
        created_at = int(item.get("createdAt") or int(time.time() * 1000))
        item["createdAt"] = created_at

        def _worker():
            try:
                uid = user.get("localId")
                token = self.auth.ensure_valid_token()
                if not uid or not token:
                    return
                self._write_chat_doc(uid, msg_id, role, content[:12000], created_at, token)
            except Exception as e:
                self._emit_status(f"Falha ao enviar msg: {str(e)[:32]}", False)

        threading.Thread(target=_worker, daemon=True).start()

    def push_event(self, event, deleted=False):
        """Envia imediatamente um lembrete (ou tombstone deleted=True) para o Firestore."""
        user = self.auth.current_user()
        if not user or not self.auth.sync_enabled():
            return
        ev_id = event.get("id")
        if not ev_id:
            return
        title = (event.get("title") or "Lembrete").strip()[:120] or "Lembrete"
        when_ms = self._event_epoch_ms(event)
        if when_ms <= 0:
            when_ms = 1

        def _worker():
            try:
                uid = user.get("localId")
                token = self.auth.ensure_valid_token()
                if not uid or not token:
                    return
                self._write_agenda_doc(uid, ev_id, title, when_ms, deleted, token)
            except Exception as e:
                self._emit_status(f"Falha na agenda: {str(e)[:32]}", False)

        threading.Thread(target=_worker, daemon=True).start()

    def _write_chat_doc(self, uid, msg_id, role, content, created_at, token):
        url = f"{self._base_url(uid)}/chat/{urllib.parse.quote(msg_id)}"
        body = {
            "fields": {
                "role": {"stringValue": role},
                "content": {"stringValue": content[:12000]},
                "createdAt": {"integerValue": str(max(0, int(created_at)))},
            }
        }
        self._request("PATCH", url, token, body)

    def _write_agenda_doc(self, uid, ev_id, title, when_ms, deleted, token):
        url = f"{self._base_url(uid)}/agenda/{urllib.parse.quote(ev_id)}"
        body = {
            "fields": {
                "id": {"stringValue": ev_id},
                "title": {"stringValue": title[:120]},
                "time": {"integerValue": str(max(1, int(when_ms)))},
                "deleted": {"booleanValue": bool(deleted)},
            }
        }
        self._request("PATCH", url, token, body)

    def _event_epoch_ms(self, event):
        if "time" in event:
            try:
                return int(event["time"])
            except Exception:
                pass
        when_str = event.get("when", "")
        if when_str:
            try:
                dt = datetime.fromisoformat(when_str)
                return int(dt.timestamp() * 1000)
            except Exception:
                pass
        return 0

    def _sync_chat(self, uid, token):
        remote_docs = self._list_collection(uid, "chat", token)
        merged = {}
        remote_ids = set()

        for doc in remote_docs:
            doc_id = doc.get("name", "").rsplit("/", 1)[-1]
            fields = doc.get("fields", {})
            role = fields.get("role", {}).get("stringValue", "")
            content = fields.get("content", {}).get("stringValue", "")
            created_raw = fields.get("createdAt", {}).get("integerValue", "0")
            try:
                created_at = int(created_raw)
            except ValueError:
                created_at = 0
            if doc_id and role in ("user", "assistant"):
                remote_ids.add(doc_id)
                merged[doc_id] = {
                    "id": doc_id,
                    "role": role,
                    "content": content,
                    "createdAt": created_at,
                }

        local_items = self._get_local_chat()
        for item in local_items:
            role = item.get("role", "")
            if role not in ("user", "assistant"):
                continue
            item_id = item.get("id")
            if not item_id:
                item_id = str(uuid.uuid4())
                item["id"] = item_id
            created_at = int(item.get("createdAt") or int(time.time() * 1000))
            item["createdAt"] = created_at
            content = str(item.get("content", ""))
            if item_id not in remote_ids and content:
                self._write_chat_doc(uid, item_id, role, content[:12000], created_at, token)
            merged.setdefault(item_id, {
                "id": item_id,
                "role": role,
                "content": content,
                "createdAt": created_at,
            })

        ordered = sorted(merged.values(), key=lambda m: (m.get("createdAt", 0), m.get("id", "")))
        sig = json.dumps(ordered, ensure_ascii=False, sort_keys=True)
        if sig != self._last_chat_sig:
            self._last_chat_sig = sig
            self.on_chat_updated(ordered)

    def _sync_agenda(self, uid, token):
        remote_docs = self._list_collection(uid, "agenda", token)
        remote_by_id = {}
        active_events = {}

        for doc in remote_docs:
            ev_id = doc.get("name", "").rsplit("/", 1)[-1]
            fields = doc.get("fields", {})
            deleted = bool(fields.get("deleted", {}).get("booleanValue", False))
            title = fields.get("title", {}).get("stringValue", "")
            time_raw = fields.get("time", {}).get("integerValue", "0")
            try:
                time_ms = int(time_raw)
            except ValueError:
                time_ms = 0
            remote_by_id[ev_id] = {"id": ev_id, "title": title, "time": time_ms, "deleted": deleted}
            if not deleted and title and time_ms > 0:
                active_events[ev_id] = {
                    "id": ev_id,
                    "title": title,
                    "when": datetime.fromtimestamp(time_ms / 1000.0).isoformat(timespec="minutes"),
                    "time": time_ms,
                    "notified": False,
                }

        local_events = self._get_local_agenda()
        for ev in local_events:
            ev_id = ev.get("id")
            if not ev_id:
                continue
            if ev_id not in remote_by_id:
                when_ms = self._event_epoch_ms(ev)
                if when_ms > 0 and ev.get("title"):
                    self._write_agenda_doc(uid, ev_id, ev["title"], when_ms, False, token)
                    active_events[ev_id] = ev

        ordered = sorted(active_events.values(), key=lambda e: e.get("when", ""))
        sig = json.dumps(
            [{"id": e["id"], "title": e.get("title", ""), "when": e.get("when", "")} for e in ordered],
            ensure_ascii=False,
            sort_keys=True,
        )
        if sig != self._last_agenda_sig:
            self._last_agenda_sig = sig
            self.on_agenda_updated(ordered)
