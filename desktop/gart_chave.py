"""Guarda a chave da Groq em JSON, cifrada pelo Windows (DPAPI)."""
import base64
import ctypes
import json
import os
from ctypes import wintypes

ARQUIVO = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "GART", "chave.json")


class _Blob(ctypes.Structure):
    _fields_ = [("tamanho", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]


def _dpapi(funcao, dados):
    buffer = ctypes.create_string_buffer(dados, len(dados))
    entrada = _Blob(len(dados), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    saida = _Blob()
    if not funcao(ctypes.byref(entrada), None, None, None, None, 0, ctypes.byref(saida)):
        raise OSError("Falha na proteção do Windows")
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        ctypes.windll.kernel32.LocalFree(saida.dados)


def ler_chave():
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            cifrada = base64.b64decode(json.load(f)["groq_api_key"])
        return _dpapi(ctypes.windll.crypt32.CryptUnprotectData, cifrada).decode("utf-8")
    except Exception:
        return ""


def salvar_chave(chave):
    try:
        if not chave:
            if os.path.exists(ARQUIVO):
                os.remove(ARQUIVO)
            return
        cifrada = _dpapi(ctypes.windll.crypt32.CryptProtectData, chave.encode("utf-8"))
        os.makedirs(os.path.dirname(ARQUIVO), exist_ok=True)
        with open(ARQUIVO, "w", encoding="utf-8") as f:
            json.dump({"groq_api_key": base64.b64encode(cifrada).decode("ascii")}, f)
    except Exception as erro:
        print("Não consegui salvar a chave:", erro)
