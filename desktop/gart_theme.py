"""Detecção automática de tema claro/escuro (Windows) e carregamento da logo do GART."""

import os
import sys

try:
    import winreg
except ImportError:
    winreg = None


DARK_PALETTE = {
    "name": "dark",
    "bg": "#0F172A",
    "sidebar": "#111827",
    "card": "#1E293B",
    "input_bg": "#334155",
    "border": "#334155",
    "primary": "#6366F1",
    "primary_hover": "#4F46E5",
    "sky": "#38BDF8",
    "success": "#34D399",
    "success_bg": "#064E3B",
    "success_fg": "#A7F3D0",
    "warning": "#FBBF24",
    "warning_bg": "#1E1B18",
    "warning_border": "#78350F",
    "danger": "#F87171",
    "danger_bg": "#7F1D1D",
    "text": "#F8FAFC",
    "muted": "#94A3B8",
    "gart_tag": "#A78BFA",
    "user_tag": "#38BDF8",
}

LIGHT_PALETTE = {
    "name": "light",
    "bg": "#F4F6FB",
    "sidebar": "#FFFFFF",
    "card": "#FFFFFF",
    "input_bg": "#F1F5F9",
    "border": "#E2E8F0",
    "primary": "#4F46E5",
    "primary_hover": "#4338CA",
    "sky": "#0284C7",
    "success": "#059669",
    "success_bg": "#ECFDF5",
    "success_fg": "#065F46",
    "warning": "#B45309",
    "warning_bg": "#FFFBEB",
    "warning_border": "#FDE68A",
    "danger": "#DC2626",
    "danger_bg": "#FEE2F2",
    "text": "#0F172A",
    "muted": "#64748B",
    "gart_tag": "#6D28D9",
    "user_tag": "#0284C7",
}


def detect_system_dark():
    """Detecta se o Windows (ou outro SO) está em modo escuro."""
    if winreg is not None and os.name == "nt":
        try:
            key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return int(value) == 0
        except Exception:
            return True
    # Fallback fora do Windows: verifica variáveis comuns de tema escuro
    gtk_theme = os.environ.get("GTK_THEME", "").lower()
    if "dark" in gtk_theme:
        return True
    if "light" in gtk_theme:
        return False
    return True


def get_palette(mode="auto"):
    """Retorna a paleta ativa para 'auto', 'light' ou 'dark'."""
    if mode == "light":
        return LIGHT_PALETTE
    if mode == "dark":
        return DARK_PALETTE
    return DARK_PALETTE if detect_system_dark() else LIGHT_PALETTE


def resource_path(filename):
    """Resolve arquivos de recursos tanto em dev quanto empacotados no PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = os.path.join(sys._MEIPASS, filename)
        if os.path.exists(candidate):
            return candidate
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, filename)


def logo_png_path():
    path = resource_path("gart_logo.png")
    return path if os.path.exists(path) else None


def logo_ico_path():
    path = resource_path("gart_logo.ico")
    return path if os.path.exists(path) else None
