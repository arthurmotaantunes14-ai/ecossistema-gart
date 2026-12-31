"""Co-Work tools: authorized folders, installed app/browser launcher, and live screen preview."""

from __future__ import annotations

import os
import platform
import shutil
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


def format_folder_listing(folder: Path, max_items: int = 40) -> str:
    """Return a readable listing of a folder's path and immediate contents."""
    resolved = folder.expanduser().resolve()
    if not resolved.exists():
        return f"Pasta não encontrada: {resolved}"
    if not resolved.is_dir():
        return f"Não é uma pasta: {resolved}"

    entries = sorted(
        resolved.iterdir(),
        key=lambda p: (not p.is_dir(), p.name.lower()),
    )
    lines = [f"📁 Local: {resolved} ({len(entries)} itens)"]
    for entry in entries[:max_items]:
        icon = "📁" if entry.is_dir() else "📄"
        size = "" if entry.is_dir() else f" ({entry.stat().st_size} B)"
        lines.append(f"  {icon} {entry.name}{size}")
    if len(entries) > max_items:
        lines.append(f"  ... e mais {len(entries) - max_items} itens.")
    return "\n".join(lines)


def open_path_on_screen(target: str) -> tuple[bool, str]:
    """Open a URL in the browser, a file/folder, or an installed desktop app."""
    cleaned = target.strip()
    if cleaned.startswith(("http://", "https://")):
        ok = webbrowser.open(cleaned)
        return ok, f"Navegador aberto em: {cleaned}"

    path = Path(cleaned).expanduser()
    system = platform.system()

    # If it exists as a file or directory, open with OS default app / Explorer
    if path.exists():
        resolved = path.resolve()
        try:
            if system == "Windows":
                os.startfile(str(resolved))  # type: ignore[attr-defined]
            elif system == "Darwin":
                subprocess.Popen(["open", str(resolved)])
            else:
                subprocess.Popen(
                    ["xdg-open", str(resolved)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            return True, f"Aberto na tela: {resolved}"
        except Exception as exc:
            return False, f"Não foi possível abrir {resolved}: {exc}"

    # Otherwise check if it's an installed application name (e.g. 'chrome', 'code', 'notepad')
    exe = shutil.which(cleaned)
    try:
        if system == "Windows":
            # On Windows, `start "" <app>` can launch registered App Paths like chrome, msedge, winword, etc.
            subprocess.Popen(
                ["cmd", "/c", "start", "", exe or cleaned],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, f"Aplicativo iniciado: {exe or cleaned}"
        if exe:
            subprocess.Popen(
                [exe],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, f"Aplicativo iniciado: {exe}"
        if system == "Darwin":
            subprocess.Popen(["open", "-a", cleaned])
            return True, f"Aplicativo iniciado: {cleaned}"
    except Exception as exc:
        return False, f"Não foi possível abrir '{cleaned}': {exc}"

    return False, f"Arquivo, pasta ou aplicativo não encontrado: {cleaned}"


def _is_within(target: Path, allowed_roots: list[Path]) -> bool:
    for root in allowed_roots:
        if target == root or root in target.parents:
            return True
    return False


def build_cowork_tools(
    workspace_dir: str,
    authorized_folders: list[str] | None = None,
    on_opened: Callable[[str], None] | None = None,
) -> list[Callable[..., str]]:
    """Build custom Antigravity SDK tools for authorized folders and live screen preview."""
    cowork_dir = get_cowork_dir(workspace_dir)
    base_dir = Path(workspace_dir).resolve()
    allowed_roots = [cowork_dir, base_dir]
    for folder in authorized_folders or []:
        p = Path(folder).expanduser().resolve()
        if p not in allowed_roots:
            allowed_roots.append(p)

    def listar_pasta(caminho: str = "") -> str:
        """Mostra o local completo e lista o que tem dentro de uma pasta autorizada (ou cowork_workspace).

        Args:
            caminho: Caminho da pasta (vazio para listar cowork_workspace).
        """
        target = Path(caminho).expanduser().resolve() if caminho.strip() else cowork_dir
        if not _is_within(target, allowed_roots):
            return (
                f"Pasta não autorizada: {target}. "
                "Peça ao usuário para autorizar com `/pasta <caminho>`."
            )
        return format_folder_listing(target)

    def criar_arquivo_cowork(
        nome_relativo: str,
        conteudo: str,
        abrir_na_tela: bool = True,
        pasta_destino: str = "",
    ) -> str:
        """Cria ou altera um arquivo em cowork_workspace (ou em uma pasta autorizada) e abre na tela do usuário.

        Args:
            nome_relativo: Nome ou subcaminho do arquivo (ex: "video/index.html" ou "notas.md").
            conteudo: Conteúdo completo do arquivo.
            abrir_na_tela: Se True, abre o arquivo na tela do computador do usuário.
            pasta_destino: Opcional — caminho de uma pasta autorizada específica onde salvar.
        """
        root = (
            Path(pasta_destino).expanduser().resolve()
            if pasta_destino.strip()
            else cowork_dir
        )
        if not _is_within(root, allowed_roots):
            return (
                f"Pasta não autorizada: {root}. "
                "Peça ao usuário para autorizar com `/pasta <caminho>`."
            )

        rel = Path(nome_relativo.lstrip("/\\"))
        target = (root / rel).resolve()
        if not _is_within(target, allowed_roots):
            return "Erro: o caminho final está fora das pastas autorizadas."

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(conteudo, encoding="utf-8")

        if abrir_na_tela:
            ok, msg = open_path_on_screen(str(target))
            if ok and on_opened:
                on_opened(str(target))
            return f"Arquivo salvo em {target}. {msg}"
        return f"Arquivo salvo em {target}."

    def abrir_na_tela(caminho_ou_app_ou_url: str) -> str:
        """Abre um arquivo, pasta, URL no navegador ou aplicativo instalado no computador do usuário.

        Args:
            caminho_ou_app_ou_url: Caminho de arquivo/pasta, URL http(s), ou nome do app (ex: 'chrome', 'code', 'notepad').
        """
        val = caminho_ou_app_ou_url.strip()
        if val.startswith(("http://", "https://")):
            ok, msg = open_path_on_screen(val)
            if ok and on_opened:
                on_opened(val)
            return msg

        candidate = Path(val).expanduser()
        if not candidate.is_absolute():
            in_cowork = (cowork_dir / candidate).resolve()
            in_base = (base_dir / candidate).resolve()
            if in_cowork.exists():
                candidate = in_cowork
            elif in_base.exists():
                candidate = in_base

        ok, msg = open_path_on_screen(str(candidate) if candidate.exists() else val)
        if ok and on_opened:
            on_opened(str(candidate) if candidate.exists() else val)
        return msg

    return [listar_pasta, criar_arquivo_cowork, abrir_na_tela]
