"""Co-Work tools: parallel workspace folder + real-time screen opening."""

from __future__ import annotations

import os
import platform
import subprocess
import webbrowser
from pathlib import Path
from typing import Callable


def get_cowork_dir(workspace_dir: str | None = None) -> Path:
    """Return (and ensure) the parallel cowork_workspace directory."""
    base = Path(workspace_dir or os.getcwd()).resolve()
    cowork = base / "cowork_workspace"
    cowork.mkdir(parents=True, exist_ok=True)
    return cowork


def open_path_on_screen(target: str) -> tuple[bool, str]:
    """Open a local file, folder, or URL on the user's screen."""
    if target.startswith(("http://", "https://")):
        ok = webbrowser.open(target)
        return ok, f"URL aberta no navegador: {target}"

    path = Path(target).expanduser().resolve()
    if not path.exists():
        return False, f"Caminho não encontrado: {path}"

    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(
                ["xdg-open", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        return True, f"Aberto na tela: {path}"
    except Exception as exc:
        return False, f"Não foi possível abrir {path}: {exc}"


def build_cowork_tools(
    workspace_dir: str,
    on_opened: Callable[[str], None] | None = None,
) -> list[Callable[..., str]]:
    """Build custom Antigravity SDK tools for parallel co-work and screen preview."""
    cowork_dir = get_cowork_dir(workspace_dir)
    base_dir = Path(workspace_dir).resolve()

    def criar_arquivo_cowork(
        nome_relativo: str,
        conteudo: str,
        abrir_na_tela: bool = True,
    ) -> str:
        """Cria ou atualiza um arquivo na pasta paralela cowork_workspace e opcionalmente abre na tela do usuário.

        Args:
            nome_relativo: Caminho relativo dentro de cowork_workspace (ex: "video_demo/index.html" ou "roteiro.md").
            conteudo: Conteúdo completo de texto/código do arquivo.
            abrir_na_tela: Se True, abre o arquivo automaticamente na tela do computador do usuário.
        """
        rel = Path(nome_relativo.lstrip("/\\"))
        target = (cowork_dir / rel).resolve()
        if cowork_dir not in target.parents and target != cowork_dir:
            return "Erro: o caminho deve ficar dentro de cowork_workspace."

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(conteudo, encoding="utf-8")

        if abrir_na_tela:
            ok, msg = open_path_on_screen(str(target))
            if ok and on_opened:
                on_opened(str(target))
            return f"Arquivo salvo em {target}. {msg}"
        return f"Arquivo salvo em {target}."

    def abrir_na_tela(caminho_ou_url: str) -> str:
        """Abre um arquivo criado, pasta ou URL diretamente na tela do computador do usuário em tempo real.

        Args:
            caminho_ou_url: Caminho do arquivo (absoluto ou relativo a cowork_workspace/workspace) ou URL http(s).
        """
        if caminho_ou_url.startswith(("http://", "https://")):
            ok, msg = open_path_on_screen(caminho_ou_url)
            if ok and on_opened:
                on_opened(caminho_ou_url)
            return msg

        candidate = Path(caminho_ou_url)
        if not candidate.is_absolute():
            in_cowork = (cowork_dir / candidate).resolve()
            in_base = (base_dir / candidate).resolve()
            candidate = in_cowork if in_cowork.exists() else in_base

        ok, msg = open_path_on_screen(str(candidate))
        if ok and on_opened:
            on_opened(str(candidate))
        return msg

    return [criar_arquivo_cowork, abrir_na_tela]
