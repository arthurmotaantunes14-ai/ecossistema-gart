"""MCP connector loader & manager for the 10-agent AntiGravity team."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from google.antigravity import types

DEFAULT_MCP_FILE = Path(__file__).with_name("mcp_servers.json")

DEFAULT_TEMPLATE: dict[str, Any] = {
    "servers": [
        {
            "name": "github",
            "enabled": False,
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-github"],
            "env_var": "GITHUB_PERSONAL_ACCESS_TOKEN",
            "description": "Conector oficial GitHub MCP (repos, PRs, issues, commits).",
        },
        {
            "name": "playwright",
            "enabled": False,
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@playwright/mcp@latest"],
            "description": "Abre e controla o navegador para automação visual.",
        },
    ]
}


def ensure_mcp_file(path: Path | None = None) -> Path:
    target = path or DEFAULT_MCP_FILE
    if not target.exists():
        target.write_text(
            json.dumps(DEFAULT_TEMPLATE, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return target


def load_mcp_raw(path: Path | None = None) -> list[dict[str, Any]]:
    target = ensure_mcp_file(path)
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return list(data.get("servers", []))
    except Exception:
        return []


def save_mcp_raw(servers: list[dict[str, Any]], path: Path | None = None) -> None:
    target = path or DEFAULT_MCP_FILE
    target.write_text(
        json.dumps({"servers": servers}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def build_mcp_servers(path: Path | None = None) -> list[types.McpServerConfig]:
    """Build enabled McpServerConfig objects for LocalAgentConfig."""
    configs: list[types.McpServerConfig] = []
    for entry in load_mcp_raw(path):
        if not entry.get("enabled", False):
            continue
        name = str(entry.get("name", "")).strip()
        if not name:
            continue
        transport = entry.get("transport", "stdio")

        if transport == "http":
            url = str(entry.get("url", "")).strip()
            if not url:
                continue
            headers = dict(entry.get("headers", {}))
            configs.append(
                types.McpStreamableHttpServer(
                    name=name,
                    url=url,
                    headers=headers or None,
                )
            )
        else:
            command = str(entry.get("command", "")).strip()
            if not command:
                continue
            args = [str(a) for a in entry.get("args", [])]
            env_var = entry.get("env_var")
            env_dict: dict[str, str] | None = None
            if env_var:
                val = os.environ.get(str(env_var), "").strip()
                if not val and env_var == "GITHUB_PERSONAL_ACCESS_TOKEN":
                    val = os.environ.get("GITHUB_TOKEN", "").strip()
                if val:
                    env_dict = {str(env_var): val}
            configs.append(
                types.McpStdioServer(
                    name=name,
                    command=command,
                    args=args,
                    env=env_dict,
                )
            )
    return configs


def add_http_mcp(name: str, url: str, token: str | None = None) -> str:
    servers = [s for s in load_mcp_raw() if s.get("name") != name]
    entry: dict[str, Any] = {
        "name": name,
        "enabled": True,
        "transport": "http",
        "url": url,
    }
    if token:
        entry["headers"] = {"Authorization": f"Bearer {token}"}
    servers.append(entry)
    save_mcp_raw(servers)
    return f"Conector MCP HTTP '{name}' conectado ({url})."


def add_stdio_mcp(name: str, command: str, args: list[str]) -> str:
    servers = [s for s in load_mcp_raw() if s.get("name") != name]
    servers.append(
        {
            "name": name,
            "enabled": True,
            "transport": "stdio",
            "command": command,
            "args": args,
        }
    )
    save_mcp_raw(servers)
    return f"Conector MCP Stdio '{name}' conectado ({command} {' '.join(args)})."


def enable_github_mcp(token: str | None = None) -> str:
    if token:
        os.environ["GITHUB_PERSONAL_ACCESS_TOKEN"] = token.strip()
        os.environ["GITHUB_TOKEN"] = token.strip()
    servers = load_mcp_raw()
    found = False
    for s in servers:
        if s.get("name") == "github":
            s["enabled"] = True
            found = True
    if not found:
        servers.append(
            {
                "name": "github",
                "enabled": True,
                "transport": "stdio",
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-github"],
                "env_var": "GITHUB_PERSONAL_ACCESS_TOKEN",
            }
        )
    save_mcp_raw(servers)
    return "GitHub MCP ativado! Os agentes agora podem usar ferramentas do GitHub."
