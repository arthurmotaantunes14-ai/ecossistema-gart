"""Persistent multi-chat history and API key storage for the AntiGravity team."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

SESSIONS_DIR = Path(__file__).with_name(".sessions")


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_")
    return cleaned or "principal"


def save_api_key_to_env(api_key: str, workspace_dir: str | None = None) -> Path:
    """Save GEMINI_API_KEY to .env and current process environment."""
    cleaned = api_key.strip()
    os.environ["GEMINI_API_KEY"] = cleaned

    env_path = Path(workspace_dir or os.getcwd()).resolve() / ".env"
    lines: list[str] = []
    if env_path.exists():
        lines = [
            line
            for line in env_path.read_text(encoding="utf-8").splitlines()
            if not line.startswith("GEMINI_API_KEY=")
        ]
    lines.append(f"GEMINI_API_KEY={cleaned}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


class ChatHistoryStore:
    """Manages multiple named chat sessions so agents remember previous turns."""

    def __init__(self, initial_chat: str = "principal") -> None:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        self.current_chat = _safe_name(initial_chat)
        self.messages: list[dict[str, Any]] = self._load(self.current_chat)

    def _path_for(self, chat_name: str) -> Path:
        return SESSIONS_DIR / f"{_safe_name(chat_name)}.json"

    def _load(self, chat_name: str) -> list[dict[str, Any]]:
        path = self._path_for(chat_name)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return list(data.get("messages", []))
        except Exception:
            return []

    def _save(self) -> None:
        path = self._path_for(self.current_chat)
        path.write_text(
            json.dumps(
                {
                    "chat": self.current_chat,
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                    "messages": self.messages,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def list_chats(self) -> list[str]:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        names = sorted(p.stem for p in SESSIONS_DIR.glob("*.json"))
        if self.current_chat not in names:
            names.append(self.current_chat)
        return sorted(names)

    def switch_chat(self, chat_name: str) -> list[dict[str, Any]]:
        self.current_chat = _safe_name(chat_name)
        self.messages = self._load(self.current_chat)
        return self.messages

    def add_entry(self, role: str, author: str, text: str) -> None:
        self.messages.append(
            {
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "role": role,
                "author": author,
                "text": text,
            }
        )
        # Keep last 80 entries per chat so context stays crisp
        if len(self.messages) > 80:
            self.messages = self.messages[-80:]
        self._save()

    def build_context_summary(self, max_entries: int = 8) -> str:
        """Return recent turns formatted for injection into agent prompts."""
        if not self.messages:
            return ""
        recent = self.messages[-max_entries:]
        lines = ["Histórico recente desta conversa:"]
        for m in recent:
            snippet = str(m.get("text", "")).replace("\n", " ")[:240]
            lines.append(f"- [{m.get('author', m.get('role'))}]: {snippet}")
        return "\n".join(lines)
