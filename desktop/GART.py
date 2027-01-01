import os
import json
import shutil
import time
import uuid
import asyncio
import tempfile
import threading
import subprocess
import sys
import tkinter as tk
from tkinter import scrolledtext, simpledialog, messagebox, Toplevel, ttk
from gart_calendar import GartCalendar
from gart_docs import (
    FORMATOS_SUPORTADOS,
    gerar_documento,
    pasta_saida_padrao,
    prompt_estruturado_para_formato,
)
from gart_firebase_sync import GartFirestoreSync
from gart_google_auth import GartGoogleFirebaseAuth
from gart_theme import detect_system_dark, get_palette, logo_ico_path, logo_png_path

# Tenta carregar a biblioteca da OpenAI (endpoint compatível Groq)
try:
    from openai import OpenAI
    OPENAI_DISPONIVEL = True
except ImportError:
    OPENAI_DISPONIVEL = False

# Tenta carregar reconhecimento de voz (microfone -> texto)
try:
    import speech_recognition as sr
    VOZ_ENTRADA_DISPONIVEL = True
except ImportError:
    VOZ_ENTRADA_DISPONIVEL = False

# Tenta carregar voz neural natural (Edge TTS + Pygame)
try:
    import edge_tts
    import pygame
    VOZ_NEURAL_DISPONIVEL = True
except ImportError:
    VOZ_NEURAL_DISPONIVEL = False

# Fallback offline para voz (pyttsx3)
try:
    import pyttsx3
    VOZ_OFFLINE_DISPONIVEL = True
except ImportError:
    VOZ_OFFLINE_DISPONIVEL = False

VOZ_SAIDA_DISPONIVEL = VOZ_NEURAL_DISPONIVEL or VOZ_OFFLINE_DISPONIVEL

from gart_chave import ler_chave, salvar_chave

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip() or ler_chave()


class GartApp:
    def __init__(self, root):
        self.root = root
        self.root.title("G.A.R.T. — Assistente, Estúdio de Documentos & Sync Firebase")
        self.root.geometry("1100x750")
        self.root.minsize(920, 620)

        # Pastas e persistência local
        self.diretorio_app = (
            os.path.dirname(os.path.abspath(sys.executable))
            if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__))
        )
        if os.name == "nt":
            self.pasta_base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "GART")
        else:
            self.pasta_base = os.path.join(os.path.expanduser("~"), ".gart")
        os.makedirs(self.pasta_base, exist_ok=True)

        # Autenticação Google/Firebase + preferência de tema
        self.auth = GartGoogleFirebaseAuth(self.pasta_base)
        self.theme_mode = self.auth.theme_mode()
        self.palette = get_palette(self.theme_mode)
        self._last_system_dark = detect_system_dark()
        self.root.configure(bg=self.palette["bg"])

        # Carrega a logo oficial do GART (idêntica à do app Android)
        self.logo_icon_img = None
        self.logo_header_img = None
        self._carregar_logo()

        # Configurações da API Groq
        self.API_KEY = GROQ_API_KEY or simpledialog.askstring(
            "GART — chave da Groq",
            "Digite sua chave pessoal da Groq (ou deixe em branco para configurar depois):",
            show="*",
            parent=self.root,
        ) or ""
        if self.API_KEY and not os.getenv("GROQ_API_KEY"):
            salvar_chave(self.API_KEY.strip())
        self.MODELO = "openai/gpt-oss-20b"
        self.client = None
        self._init_client()

        self.prompt_sistema = (
            "Você é o GART, um assistente autônomo especialista em produtividade, criação de "
            "documentos (slides PPTX, PDF, Word DOCX, planilhas XLSX/CSV, slides HTML e Markdown) "
            "e engenharia de software (Python, HTML, CSS e JavaScript). Responda em português de forma clara e direta."
        )

        # Sincronização em tempo real com Firebase (chat + agenda)
        self.sync = GartFirestoreSync(
            self.auth,
            on_chat_updated=self._on_cloud_chat_updated,
            on_agenda_updated=self._on_cloud_agenda_updated,
            on_status=self._on_sync_status,
            poll_interval=3.0,
        )

        self.agenda = GartCalendar(
            self.root,
            self.pasta_base,
            palette=self.palette,
            on_change=lambda ev, deleted: self.sync.push_event(ev, deleted),
        )
        self.arquivo_memoria_json = os.path.join(self.pasta_base, ".gart_memoria.json")
        self.historico = self.carregar_memoria_json()
        self._garantir_metadados_chat()

        # Controle de voz
        self.voz_ativa = False
        self.ouvindo = False
        self.voz_neural_nome = "pt-BR-AntonioNeural"
        self._sync_status_text = "○ Sync desligada"
        self._sync_status_ok = False

        if VOZ_NEURAL_DISPONIVEL:
            try:
                pygame.mixer.init()
            except Exception:
                pass

        self.main_shell = None
        self.montar_interface()
        self.atualizar_badge_conta()
        self.verificar_dependencias()
        self.restaurar_conversa_na_tela()
        self._iniciar_sync_se_permitido()
        self._monitorar_tema_sistema()

    def _carregar_logo(self):
        ico = logo_ico_path()
        if ico and os.name == "nt":
            try:
                self.root.iconbitmap(ico)
            except Exception:
                pass

        png = logo_png_path()
        if png:
            try:
                full = tk.PhotoImage(file=png)
                self.logo_icon_img = full
                self.root.iconphoto(True, self.logo_icon_img)
                # Reduz de 256px para ~42px (subsample 6 = 42x42 nítido)
                self.logo_header_img = full.subsample(6, 6)
            except Exception:
                self.logo_icon_img = None
                self.logo_header_img = None

    def _init_client(self):
        if OPENAI_DISPONIVEL and self.API_KEY and self.API_KEY != "SUA_CHAVE_GROQ_AQUI":
            self.client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=self.API_KEY)
        else:
            self.client = None

    def _monitorar_tema_sistema(self):
        if self.theme_mode == "auto":
            atual = detect_system_dark()
            if atual != self._last_system_dark:
                self._last_system_dark = atual
                self.aplicar_tema("auto", salvar=False)
        self.root.after(4000, self._monitorar_tema_sistema)

    def alternar_tema(self):
        ciclo = {"auto": "light", "light": "dark", "dark": "auto"}
        proximo = ciclo.get(self.theme_mode, "auto")
        self.aplicar_tema(proximo, salvar=True)

    def _texto_botao_tema(self):
        if self.theme_mode == "auto":
            sis = "Escuro" if detect_system_dark() else "Claro"
            return f"◐ Auto ({sis})"
        return "☀ Claro" if self.theme_mode == "light" else "☾ Escuro"

    def aplicar_tema(self, modo, salvar=True):
        self.theme_mode = modo
        if salvar:
            self.auth.set_theme_mode(modo)
        self.palette = get_palette(modo)
        self._last_system_dark = detect_system_dark()
        self.agenda.set_palette(self.palette)
        self.root.configure(bg=self.palette["bg"])
        if self.main_shell and self.main_shell.winfo_exists():
            self.main_shell.destroy()
        self.montar_interface()
        self.atualizar_badge_conta()
        self.restaurar_conversa_na_tela()
        self._atualizar_label_sync()

    # =========================================================================
    # Memória local + sincronização em tempo real com Firebase (Firestore)
    # =========================================================================
    def carregar_memoria_json(self):
        padrao = [{"role": "system", "content": self.prompt_sistema}]
        if not os.path.exists(self.arquivo_memoria_json):
            return padrao
        try:
            with open(self.arquivo_memoria_json, "r", encoding="utf-8") as f:
                dados = json.load(f)
            if isinstance(dados, list) and len(dados) > 0:
                if dados[0].get("role") != "system":
                    dados.insert(0, {"role": "system", "content": self.prompt_sistema})
                else:
                    dados[0]["content"] = self.prompt_sistema
                return dados
        except Exception:
            pass
        return padrao

    def _garantir_metadados_chat(self):
        alterado = False
        agora = int(time.time() * 1000)
        for i in range(1, len(self.historico)):
            msg = self.historico[i]
            if not isinstance(msg, dict):
                continue
            if not msg.get("id"):
                msg["id"] = str(uuid.uuid4())
                alterado = True
            if not msg.get("createdAt"):
                msg["createdAt"] = agora + i
                alterado = True
        if alterado:
            self.salvar_memoria_json()

    def _adicionar_mensagem_historico(self, role, content):
        item = {
            "id": str(uuid.uuid4()),
            "role": role,
            "content": content,
            "createdAt": int(time.time() * 1000),
        }
        self.historico.append(item)
        self.salvar_memoria_json()
        self.sync.push_message(item)
        return item

    def salvar_memoria_json(self):
        try:
            with open(self.arquivo_memoria_json, "w", encoding="utf-8") as f:
                json.dump(self.historico, f, ensure_ascii=False, indent=2)
            if os.name == "nt" and os.path.exists(self.arquivo_memoria_json):
                subprocess.run(
                    ["attrib", "+h", self.arquivo_memoria_json],
                    creationflags=0x08000000,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except Exception:
            pass

    def _iniciar_sync_se_permitido(self):
        user = self.auth.current_user()
        if user and self.auth.sync_enabled():
            self.sync.start(
                get_local_chat=lambda: list(self.historico[1:]),
                get_local_agenda=lambda: self.agenda.all_events(),
            )
        else:
            self.sync.stop()
            self._sync_status_text = "○ Sync pausada" if user else "○ Sem sync"
            self._sync_status_ok = False
            self._atualizar_label_sync()

    def _on_cloud_chat_updated(self, ordered_messages):
        self.historico = [{"role": "system", "content": self.prompt_sistema}] + list(ordered_messages)
        self.salvar_memoria_json()

        def _render():
            self.chat_box.config(state=tk.NORMAL)
            self.chat_box.delete(1.0, tk.END)
            self.chat_box.config(state=tk.DISABLED)
            self.restaurar_conversa_na_tela()

        self.root.after(0, _render)

    def _on_cloud_agenda_updated(self, ordered_events):
        self.agenda.replace_from_cloud(ordered_events)

    def _on_sync_status(self, text, ok):
        self._sync_status_text = f"● {text}" if ok else f"▲ {text}"
        self._sync_status_ok = ok
        self.root.after(0, self._atualizar_label_sync)

    def _atualizar_label_sync(self):
        if hasattr(self, "lbl_sync") and self.lbl_sync.winfo_exists():
            p = self.palette
            cor = p["success"] if self._sync_status_ok else p["muted"]
            self.lbl_sync.config(text=self._sync_status_text, fg=cor)

    def restaurar_conversa_na_tela(self):
        mensagens_anteriores = self.historico[1:]
        if not mensagens_anteriores:
            return
        for msg in mensagens_anteriores[-40:]:
            role = msg.get("role", "")
            conteudo = msg.get("content", "")
            if role == "user":
                if conteudo.startswith("[NÃO FUNCIONOU]:"):
                    self.escrever_chat(f"⚠️ {conteudo}\n", "aviso")
                else:
                    self.escrever_chat("Você: ", "user")
                    self.escrever_chat(f"{conteudo}\n", "normal")
            elif role == "assistant":
                self.escrever_chat("GART:\n", "gart")
                self.escrever_chat(f"{conteudo}\n\n", "normal")

    def normalizar_comando_automacao(self, texto):
        limpo = texto.strip()
        baixo = limpo.lower()
        if baixo.startswith("@computador"):
            return limpo

        gatilhos = (
            "criar pasta", "crie uma pasta", "crie pasta", "nova pasta",
            "criar arquivo", "crie um arquivo", "crie arquivo", "novo arquivo",
            "excluir ", "apagar ", "deletar ", "remover ", "remova ",
            "mover ", "mova ",
            "leia ", "ler ", "o que tem no arquivo", "o que tem na pasta",
            "criar slides", "gerar slides", "fazer slides", "criar apresentação", "gerar apresentação",
            "gerar pdf", "criar pdf", "fazer pdf", "crie um pdf",
            "gerar word", "criar word", "gerar docx", "criar docx", "criar documento",
            "gerar excel", "criar excel", "gerar planilha", "criar planilha", "gerar xlsx", "gerar csv",
            "gerar html", "slides web", "gerar markdown", "criar markdown",
            "altere o arquivo", "modifique o arquivo", "mude o arquivo", "edite o arquivo",
        )
        if any(baixo.startswith(g) or f" {g}" in f" {baixo}" for g in gatilhos):
            return f"@computador {limpo}"
        return limpo

    # =========================================================================
    # Construção da Interface (adaptativa Claro / Escuro + Logo GART)
    # =========================================================================
    def _sidebar_section(self, parent, title):
        p = self.palette
        tk.Label(
            parent, text=title, font=("Segoe UI", 8, "bold"),
            bg=p["sidebar"], fg=p["muted"], anchor="w", padx=16
        ).pack(fill=tk.X, pady=(12, 4))

    def _sidebar_btn(self, parent, text, cmd, accent=False):
        p = self.palette
        bg_col = p["primary"] if accent else p["input_bg"]
        fg_col = "#FFFFFF" if accent else p["text"]
        hover_col = p["primary_hover"] if accent else p["border"]
        btn = tk.Button(
            parent, text=text, font=("Segoe UI", 9, "bold" if accent else "normal"),
            bg=bg_col, fg=fg_col, activebackground=hover_col, activeforeground=fg_col,
            relief=tk.FLAT, anchor="w", padx=14, pady=6, cursor="hand2", command=cmd
        )
        btn.pack(fill=tk.X, padx=12, pady=2)
        return btn

    def montar_interface(self):
        p = self.palette
        self.main_shell = tk.Frame(self.root, bg=p["bg"])
        self.main_shell.pack(fill=tk.BOTH, expand=True)

        # --- BARRA LATERAL ---
        sidebar = tk.Frame(self.main_shell, bg=p["sidebar"], width=258)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        # Cabeçalho da marca com a logo idêntica ao Android
        brand = tk.Frame(sidebar, bg=p["sidebar"], pady=14, padx=14)
        brand.pack(fill=tk.X)
        if self.logo_header_img is not None:
            tk.Label(brand, image=self.logo_header_img, bg=p["sidebar"]).pack(side=tk.LEFT, padx=(0, 10))
        brand_text = tk.Frame(brand, bg=p["sidebar"])
        brand_text.pack(side=tk.LEFT, fill=tk.X)
        tk.Label(brand_text, text="G.A.R.T.", font=("Segoe UI", 17, "bold"), bg=p["sidebar"], fg=p["text"]).pack(anchor="w")
        tk.Label(brand_text, text="IA · Docs · Sync Firebase", font=("Segoe UI", 8), bg=p["sidebar"], fg=p["sky"]).pack(anchor="w")

        self._sidebar_section(sidebar, "ESTÚDIO DE DOCUMENTOS")
        self._sidebar_btn(sidebar, "✨ Abrir Estúdio Completo", lambda: self.abrir_estudio_docs("pptx"), accent=True)
        self._sidebar_btn(sidebar, "📊 Slides PowerPoint (.pptx)", lambda: self.abrir_estudio_docs("pptx"))
        self._sidebar_btn(sidebar, "📕 Documento PDF (.pdf)", lambda: self.abrir_estudio_docs("pdf"))
        self._sidebar_btn(sidebar, "📘 Documento Word (.docx)", lambda: self.abrir_estudio_docs("docx"))
        self._sidebar_btn(sidebar, "📗 Planilha Excel (.xlsx)", lambda: self.abrir_estudio_docs("xlsx"))
        self._sidebar_btn(sidebar, "🌐 Slides Web (.html)", lambda: self.abrir_estudio_docs("html"))
        self._sidebar_btn(sidebar, "📝 Notas Markdown (.md)", lambda: self.abrir_estudio_docs("md"))

        self._sidebar_section(sidebar, "CONTA & SINCRONIZAÇÃO")
        self._sidebar_btn(sidebar, "🔐 Conta Google / Firebase", self.abrir_dialog_conta)
        self._sidebar_btn(sidebar, "📅 Agenda", lambda: self.usar_atalho("CALENDARIO"))
        self._sidebar_btn(sidebar, "📂 Abrir Downloads/GART", self.abrir_pasta_saida)

        self._sidebar_section(sidebar, "AUTOMAÇÃO DO PC")
        self._sidebar_btn(sidebar, "📁 Criar Pasta", lambda: self.usar_atalho("@computador criar pasta "))
        self._sidebar_btn(sidebar, "📄 Criar Arquivo", lambda: self.usar_atalho("@computador criar arquivo "))
        self._sidebar_btn(sidebar, "📖 Ler Arquivo", lambda: self.usar_atalho("@computador leia "))
        self._sidebar_btn(sidebar, "🛠️ Alterar Código", lambda: self.usar_atalho("@computador altere o arquivo "))
        self._sidebar_btn(sidebar, "📜 Histórico", lambda: self.usar_atalho("historico"))
        self._sidebar_btn(sidebar, "🧹 Limpar Tela", lambda: self.usar_atalho("LIMPAR_TELA"))

        # Divisor sutil entre barra lateral e conteúdo
        tk.Frame(self.main_shell, bg=p["border"], width=1).pack(side=tk.LEFT, fill=tk.Y)

        # --- ÁREA PRINCIPAL ---
        main_area = tk.Frame(self.main_shell, bg=p["bg"])
        main_area.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Barra superior
        top_bar = tk.Frame(main_area, bg=p["card"], height=54, padx=14)
        top_bar.pack(fill=tk.X)

        self.lbl_status = tk.Label(
            top_bar, text="● Online e pronto", font=("Segoe UI", 9, "bold"),
            bg=p["card"], fg=p["success"]
        )
        self.lbl_status.pack(side=tk.LEFT, pady=12)

        self.lbl_sync = tk.Label(
            top_bar, text=self._sync_status_text, font=("Segoe UI", 8, "bold"),
            bg=p["card"], fg=p["muted"], cursor="hand2"
        )
        self.lbl_sync.pack(side=tk.LEFT, padx=(14, 0), pady=12)
        self.lbl_sync.bind("<Button-1>", lambda e: self.abrir_dialog_conta())

        self.btn_voz = tk.Button(
            top_bar, text="🔊 Voz: ON" if self.voz_ativa else "🔇 Voz: OFF",
            font=("Segoe UI", 8, "bold"), bg=p["input_bg"],
            fg=p["success"] if self.voz_ativa else p["muted"],
            activebackground=p["primary"], activeforeground="#FFFFFF",
            relief=tk.FLAT, padx=9, pady=5, cursor="hand2", command=self.alternar_voz
        )
        self.btn_voz.pack(side=tk.RIGHT, padx=(5, 0), pady=10)

        self.btn_tema = tk.Button(
            top_bar, text=self._texto_botao_tema(), font=("Segoe UI", 8, "bold"),
            bg=p["input_bg"], fg=p["text"], activebackground=p["primary"], activeforeground="#FFFFFF",
            relief=tk.FLAT, padx=9, pady=5, cursor="hand2", command=self.alternar_tema
        )
        self.btn_tema.pack(side=tk.RIGHT, padx=(5, 0), pady=10)

        self.btn_chave = tk.Button(
            top_bar, text="🔑 Groq", font=("Segoe UI", 8, "bold"),
            bg=p["input_bg"], fg=p["text"], activebackground=p["primary"], activeforeground="#FFFFFF",
            relief=tk.FLAT, padx=9, pady=5, cursor="hand2", command=self.configurar_chave_groq
        )
        self.btn_chave.pack(side=tk.RIGHT, padx=(5, 0), pady=10)

        self.btn_conta = tk.Button(
            top_bar, text="G  Entrar com Google", font=("Segoe UI", 8, "bold"),
            bg=p["primary"], fg="#FFFFFF", activebackground=p["primary_hover"], activeforeground="#FFFFFF",
            relief=tk.FLAT, padx=11, pady=5, cursor="hand2", command=self.abrir_dialog_conta
        )
        self.btn_conta.pack(side=tk.RIGHT, padx=(5, 0), pady=10)

        tk.Frame(main_area, bg=p["border"], height=1).pack(fill=tk.X)

        # Chat
        self.chat_box = scrolledtext.ScrolledText(
            main_area, wrap=tk.WORD, font=("Segoe UI", 10),
            bg=p["bg"], fg=p["text"], insertbackground=p["text"],
            relief=tk.FLAT, padx=18, pady=14, state=tk.DISABLED
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 6))

        self.chat_box.tag_config("user", foreground=p["user_tag"], font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("gart", foreground=p["gart_tag"], font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("sucesso", foreground=p["success"], font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("erro", foreground=p["danger"], font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("aviso", foreground=p["warning"])
        self.chat_box.tag_config("normal", foreground=p["text"])

        # Caixa dedicada de feedback
        falha_frame = tk.Frame(
            main_area, bg=p["warning_bg"], pady=6, padx=10,
            highlightbackground=p["warning_border"], highlightthickness=1
        )
        falha_frame.pack(fill=tk.X, padx=12, pady=(0, 6))

        tk.Label(
            falha_frame, text="⚠️ Não funcionou:", font=("Segoe UI", 9, "bold"),
            bg=p["warning_bg"], fg=p["warning"]
        ).pack(side=tk.LEFT, padx=(4, 8))

        self.entry_falha = tk.Entry(
            falha_frame, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"],
            insertbackground=p["text"], relief=tk.FLAT
        )
        self.entry_falha.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 8))
        self.entry_falha.bind("<Return>", lambda event: self.registrar_falha())

        tk.Button(
            falha_frame, text="Registrar", font=("Segoe UI", 9, "bold"),
            bg="#D97706", fg="#FFFFFF", activebackground="#B45309",
            relief=tk.FLAT, padx=12, pady=4, cursor="hand2", command=self.registrar_falha
        ).pack(side=tk.RIGHT)

        # Barra de entrada inferior
        input_frame = tk.Frame(main_area, bg=p["card"], pady=10, padx=12)
        input_frame.pack(fill=tk.X)

        self.btn_mic = tk.Button(
            input_frame, text="🎙️ Falar", font=("Segoe UI", 10, "bold"),
            bg="#7C3AED", fg="#FFFFFF", activebackground="#6D28D9", activeforeground="#FFFFFF",
            relief=tk.FLAT, padx=14, pady=8, cursor="hand2", command=self.iniciar_escuta_voz
        )
        self.btn_mic.pack(side=tk.LEFT, padx=(0, 8))

        self.entry_comando = tk.Entry(
            input_frame, font=("Segoe UI", 11), bg=p["input_bg"], fg=p["text"],
            insertbackground=p["text"], relief=tk.FLAT
        )
        self.entry_comando.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 10))
        self.entry_comando.bind("<Return>", lambda event: self.enviar_comando())

        tk.Button(
            input_frame, text="Enviar ➤", font=("Segoe UI", 10, "bold"),
            bg=p["primary"], fg="#FFFFFF", activebackground=p["primary_hover"], activeforeground="#FFFFFF",
            relief=tk.FLAT, padx=20, pady=8, cursor="hand2", command=self.enviar_comando
        ).pack(side=tk.RIGHT)

    def configurar_chave_groq(self):
        nova = simpledialog.askstring(
            "Chave da Groq",
            "Use a mesma chave gsk_ do celular (salva apenas na memória desta sessão).\n"
            "Obs.: a sincronização das conversas usa a sua conta Google/Firebase, não a chave Groq.",
            show="*",
            parent=self.root,
        )
        if nova is None:
            return
        self.API_KEY = nova.strip()
        salvar_chave(self.API_KEY)
        self._init_client()
        self.verificar_dependencias()

    def atualizar_badge_conta(self):
        p = self.palette
        user = self.auth.current_user()
        if user:
            nome = (user.get("displayName") or user.get("email") or "Conta").split()[0][:14]
            self.btn_conta.config(text=f"● {nome}", bg=p["success_bg"], fg=p["success_fg"])
        else:
            self.btn_conta.config(text="G  Entrar com Google", bg=p["primary"], fg="#FFFFFF")

    def abrir_pasta_saida(self):
        pasta = pasta_saida_padrao()
        if os.name == "nt":
            os.startfile(pasta)
        else:
            subprocess.Popen(["xdg-open", pasta])

    # =========================================================================
    # ESTÚDIO DE DOCUMENTOS (UI Modal)
    # =========================================================================
    def abrir_estudio_docs(self, formato_inicial="pptx"):
        p = self.palette
        win = Toplevel(self.root)
        win.title("Estúdio de Documentos — GART")
        win.geometry("560x480")
        win.configure(bg=p["bg"])
        win.transient(self.root)

        tk.Label(win, text="✨ Estúdio de Documentos", font=("Segoe UI", 16, "bold"), bg=p["bg"], fg=p["text"]).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(
            win, text="Gere apresentações, PDFs, Word, Excel, CSV, HTML e Markdown com IA.",
            font=("Segoe UI", 9), bg=p["bg"], fg=p["muted"]
        ).pack(anchor="w", padx=20, pady=(0, 12))

        form = tk.Frame(win, bg=p["card"], padx=18, pady=16)
        form.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 14))

        tk.Label(form, text="Formato", font=("Segoe UI", 9, "bold"), bg=p["card"], fg=p["text"]).pack(anchor="w")
        fmt_map = {label: key for key, label in FORMATOS_SUPORTADOS}
        fmt_labels = [label for _, label in FORMATOS_SUPORTADOS]
        inicial_label = next((l for k, l in FORMATOS_SUPORTADOS if k == formato_inicial), fmt_labels[0])
        fmt_var = tk.StringVar(value=inicial_label)
        ttk.Combobox(form, textvariable=fmt_var, values=fmt_labels, state="readonly").pack(fill=tk.X, pady=(4, 10))

        tk.Label(form, text="Tema ou título", font=("Segoe UI", 9, "bold"), bg=p["card"], fg=p["text"]).pack(anchor="w")
        entry_tema = tk.Entry(form, font=("Segoe UI", 10), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT)
        entry_tema.pack(fill=tk.X, ipady=6, pady=(4, 10))
        entry_tema.focus()

        tk.Label(form, text="Instruções extras (opcional)", font=("Segoe UI", 9, "bold"), bg=p["card"], fg=p["text"]).pack(anchor="w")
        txt_detalhes = tk.Text(form, height=4, font=("Segoe UI", 10), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT)
        txt_detalhes.pack(fill=tk.X, pady=(4, 10))

        tk.Label(form, text="Extensão", font=("Segoe UI", 9, "bold"), bg=p["card"], fg=p["text"]).pack(anchor="w")
        ext_var = tk.StringVar(value="Padrão")
        ext_row = tk.Frame(form, bg=p["card"])
        ext_row.pack(fill=tk.X, pady=(4, 10))
        for opt in ("Curto", "Padrão", "Completo"):
            tk.Radiobutton(
                ext_row, text=opt, variable=ext_var, value=opt,
                bg=p["card"], fg=p["text"], selectcolor=p["primary"],
                activebackground=p["card"], activeforeground=p["text"]
            ).pack(side=tk.LEFT, padx=(0, 14))

        lbl_prog = tk.Label(form, text="", font=("Segoe UI", 9, "bold"), bg=p["card"], fg=p["sky"])
        lbl_prog.pack(anchor="w", pady=(2, 8))

        def _gerar():
            tema = entry_tema.get().strip()
            if not tema:
                messagebox.showwarning("Tema obrigatório", "Informe o tema ou título do documento.", parent=win)
                return
            if not self.client:
                messagebox.showwarning("Chave Groq", "Configure sua chave Groq antes de gerar documentos com IA.", parent=win)
                return
            fmt_key = fmt_map.get(fmt_var.get(), "pptx")
            detalhes = txt_detalhes.get("1.0", tk.END).strip()
            extensao = ext_var.get()
            btn_gerar.config(state=tk.DISABLED)
            lbl_prog.config(text=f"Gerando {fmt_key.upper()} com IA…", fg=p["sky"])

            def _worker():
                try:
                    msgs = prompt_estruturado_para_formato(fmt_key, tema, detalhes, extensao)
                    resp = self.client.chat.completions.create(model=self.MODELO, messages=msgs, temperature=0.4)
                    conteudo = resp.choices[0].message.content or ""
                    caminho = gerar_documento(fmt_key, tema, conteudo, subtitulo=f"Gerado pelo GART · {extensao}")
                    self.escrever_chat(f"\n✅ Arquivo gerado: {caminho}\n", "sucesso")
                    self.falar_texto(f"Arquivo {os.path.basename(caminho)} criado com sucesso.")

                    def _done():
                        lbl_prog.config(text=f"Pronto! {os.path.basename(caminho)}", fg=p["success"])
                        btn_gerar.config(state=tk.NORMAL)
                        if messagebox.askyesno("Arquivo criado!", f"Salvo em:\n{caminho}\n\nDeseja abrir agora?", parent=win):
                            if os.name == "nt":
                                os.startfile(caminho)
                    self.root.after(0, _done)
                except Exception as e:
                    def _err():
                        lbl_prog.config(text=f"Erro: {e}", fg=p["danger"])
                        btn_gerar.config(state=tk.NORMAL)
                    self.root.after(0, _err)

            threading.Thread(target=_worker, daemon=True).start()

        btn_gerar = tk.Button(
            form, text="✨ Gerar arquivo agora", font=("Segoe UI", 10, "bold"),
            bg=p["primary"], fg="#FFFFFF", activebackground=p["primary_hover"], activeforeground="#FFFFFF",
            relief=tk.FLAT, pady=8, cursor="hand2", command=_gerar
        )
        btn_gerar.pack(fill=tk.X, pady=(4, 0))

    # =========================================================================
    # CONTA GOOGLE (OAuth PKCE) + FIREBASE REAL-TIME SYNC (CELULAR <-> PC)
    # =========================================================================
    def abrir_dialog_conta(self):
        p = self.palette
        win = Toplevel(self.root)
        win.title("Conta Google & Sync Firebase — GART")
        win.geometry("560x650")
        win.configure(bg=p["bg"])
        win.transient(self.root)

        hdr = tk.Frame(win, bg=p["bg"], padx=20, pady=12)
        hdr.pack(fill=tk.X)
        if self.logo_header_img is not None:
            tk.Label(hdr, image=self.logo_header_img, bg=p["bg"]).pack(side=tk.LEFT, padx=(0, 10))
        ht = tk.Frame(hdr, bg=p["bg"])
        ht.pack(side=tk.LEFT, fill=tk.X)
        tk.Label(ht, text="Conta Google & Sync Firebase", font=("Segoe UI", 15, "bold"), bg=p["bg"], fg=p["text"]).pack(anchor="w")
        tk.Label(
            ht, text="Entre com a mesma conta Google do celular para sincronizar conversas em tempo real.",
            font=("Segoe UI", 8), bg=p["bg"], fg=p["muted"]
        ).pack(anchor="w")

        body = tk.Frame(win, bg=p["card"], padx=16, pady=14)
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 14))

        status_frame = tk.Frame(body, bg=p["card"])
        status_frame.pack(fill=tk.X, pady=(0, 10))

        def _render_status():
            for w in status_frame.winfo_children():
                w.destroy()
            user = self.auth.current_user()
            if user:
                provs = ", ".join(user.get("providers", [])) or "firebase"
                tk.Label(
                    status_frame, text=f"● Conectado: {user.get('displayName') or user.get('email')}",
                    font=("Segoe UI", 10, "bold"), bg=p["success_bg"], fg=p["success_fg"], anchor="w", padx=10, pady=4
                ).pack(fill=tk.X)
                tk.Label(
                    status_frame,
                    text=f"E-mail: {user.get('email')}  |  UID: {user.get('localId', '')[:12]}…  |  {provs}",
                    font=("Segoe UI", 8), bg=p["success_bg"], fg=p["success_fg"], anchor="w", padx=10, pady=3
                ).pack(fill=tk.X)
            else:
                tk.Label(
                    status_frame, text="○ Nenhuma conta conectada",
                    font=("Segoe UI", 9, "bold"), bg=p["input_bg"], fg=p["muted"], anchor="w", padx=10, pady=6
                ).pack(fill=tk.X)
            self.atualizar_badge_conta()

        _render_status()

        # Controle de Sync em tempo real
        sync_var = tk.BooleanVar(value=self.auth.sync_enabled())

        def _toggle_sync():
            self.auth.set_sync_enabled(sync_var.get())
            self._iniciar_sync_se_permitido()

        sync_row = tk.Frame(body, bg=p["card"])
        sync_row.pack(fill=tk.X, pady=(0, 10))
        tk.Checkbutton(
            sync_row, text="Sincronizar conversas e agenda em tempo real (celular ↔ PC)",
            variable=sync_var, command=_toggle_sync,
            bg=p["card"], fg=p["text"], selectcolor=p["primary"],
            activebackground=p["card"], activeforeground=p["text"], font=("Segoe UI", 9, "bold")
        ).pack(side=tk.LEFT)
        tk.Button(
            sync_row, text="Sync agora", font=("Segoe UI", 8, "bold"),
            bg=p["input_bg"], fg=p["text"], relief=tk.FLAT, padx=8, pady=3, cursor="hand2",
            command=lambda: threading.Thread(target=self.sync.sync_once, daemon=True).start()
        ).pack(side=tk.RIGHT)

        # Configuração OAuth / Firebase
        tk.Label(body, text="Firebase Project ID", font=("Segoe UI", 8, "bold"), bg=p["card"], fg=p["muted"]).pack(anchor="w")
        entry_pid = tk.Entry(body, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT)
        entry_pid.insert(0, self.auth.project_id())
        entry_pid.pack(fill=tk.X, ipady=4, pady=(2, 6))

        tk.Label(body, text="Firebase Web API Key (projeto gart-afa3e)", font=("Segoe UI", 8, "bold"), bg=p["card"], fg=p["muted"]).pack(anchor="w")
        entry_fb_key = tk.Entry(body, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT, show="*")
        entry_fb_key.insert(0, self.auth.config.get("firebase_api_key", ""))
        entry_fb_key.pack(fill=tk.X, ipady=4, pady=(2, 6))

        tk.Label(body, text="Google OAuth Client ID (tipo Desktop App)", font=("Segoe UI", 8, "bold"), bg=p["card"], fg=p["muted"]).pack(anchor="w")
        entry_cid = tk.Entry(body, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT)
        entry_cid.insert(0, self.auth.config.get("google_client_id", ""))
        entry_cid.pack(fill=tk.X, ipady=4, pady=(2, 6))

        tk.Label(body, text="Google Client Secret (opcional)", font=("Segoe UI", 8, "bold"), bg=p["card"], fg=p["muted"]).pack(anchor="w")
        entry_csec = tk.Entry(body, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT, show="*")
        entry_csec.insert(0, self.auth.config.get("google_client_secret", ""))
        entry_csec.pack(fill=tk.X, ipady=4, pady=(2, 6))

        def _salvar_cfg():
            self.auth.save_config(entry_fb_key.get(), entry_cid.get(), entry_csec.get(), entry_pid.get())
            messagebox.showinfo("Salvo", "Configuração OAuth/Firebase salva em %APPDATA%\\GART.", parent=win)

        tk.Button(body, text="Salvar configuração OAuth", font=("Segoe UI", 8, "bold"), bg=p["input_bg"], fg=p["text"], relief=tk.FLAT, pady=5, cursor="hand2", command=_salvar_cfg).pack(fill=tk.X, pady=(0, 8))

        lbl_auth_msg = tk.Label(body, text="", font=("Segoe UI", 8, "bold"), bg=p["card"], fg=p["sky"], wraplength=480, justify="left")
        lbl_auth_msg.pack(anchor="w", pady=(0, 6))

        def _run_google(link_mode=False):
            self.auth.save_config(entry_fb_key.get(), entry_cid.get(), entry_csec.get(), entry_pid.get())
            lbl_auth_msg.config(text="Abrindo seletor de contas Google no navegador…", fg=p["sky"])

            def _worker():
                try:
                    user = self.auth.sign_in_or_link_google(link_to_current=link_mode)
                    msg = (
                        f"Conta Google vinculada: {user.get('email')}. Sync em tempo real ativada!"
                        if link_mode
                        else f"Conectado como {user.get('displayName') or user.get('email')}. Sync em tempo real ativada!"
                    )
                    self.root.after(0, lambda: (
                        lbl_auth_msg.config(text=msg, fg=p["success"]),
                        _render_status(),
                        self._iniciar_sync_se_permitido(),
                    ))
                except Exception as e:
                    self.root.after(0, lambda: lbl_auth_msg.config(text=f"Erro: {e}", fg=p["danger"]))

            threading.Thread(target=_worker, daemon=True).start()

        tk.Button(
            body, text="G  Entrar / Trocar conta Google (OAuth)", font=("Segoe UI", 10, "bold"),
            bg=p["primary"], fg="#FFFFFF", activebackground=p["primary_hover"], activeforeground="#FFFFFF",
            relief=tk.FLAT, pady=8, cursor="hand2", command=lambda: _run_google(False)
        ).pack(fill=tk.X, pady=2)

        tk.Button(
            body, text="🔗 Vincular Google à conta Firebase atual", font=("Segoe UI", 9, "bold"),
            bg="#0284C7", fg="#FFFFFF", relief=tk.FLAT, pady=6, cursor="hand2", command=lambda: _run_google(True)
        ).pack(fill=tk.X, pady=2)

        # Login e-mail/senha Firebase
        tk.Label(body, text="Ou entrar com E-mail/Senha Firebase", font=("Segoe UI", 8, "bold"), bg=p["card"], fg=p["muted"]).pack(anchor="w", pady=(8, 2))
        row_em = tk.Frame(body, bg=p["card"])
        row_em.pack(fill=tk.X)
        e_mail = tk.Entry(row_em, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT)
        e_mail.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 4))
        e_pass = tk.Entry(row_em, font=("Segoe UI", 9), bg=p["input_bg"], fg=p["text"], insertbackground=p["text"], relief=tk.FLAT, show="*")
        e_pass.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(4, 0))

        def _email_login(create=False):
            self.auth.save_config(entry_fb_key.get(), entry_cid.get(), entry_csec.get(), entry_pid.get())
            try:
                user = self.auth.sign_in_email_password(e_mail.get(), e_pass.get(), create=create)
                lbl_auth_msg.config(text=f"Conectado: {user.get('email')}. Sync ativada!", fg=p["success"])
                _render_status()
                self._iniciar_sync_se_permitido()
            except Exception as ex:
                lbl_auth_msg.config(text=f"Erro: {ex}", fg=p["danger"])

        row_eb = tk.Frame(body, bg=p["card"])
        row_eb.pack(fill=tk.X, pady=(6, 4))
        tk.Button(row_eb, text="Entrar (E-mail)", bg=p["input_bg"], fg=p["text"], relief=tk.FLAT, pady=4, command=lambda: _email_login(False)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        tk.Button(row_eb, text="Criar conta", bg=p["input_bg"], fg=p["text"], relief=tk.FLAT, pady=4, command=lambda: _email_login(True)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(3, 3))
        tk.Button(
            row_eb, text="Sair", bg=p["danger_bg"], fg="#FFFFFF", relief=tk.FLAT, pady=4,
            command=lambda: (
                self.sync.stop(),
                self.auth.sign_out(),
                _render_status(),
                self._iniciar_sync_se_permitido(),
                lbl_auth_msg.config(text="Você saiu da conta.", fg=p["warning"]),
            )
        ).pack(side=tk.LEFT, padx=(3, 0))

    # =========================================================================
    # VOZ, STATUS & UTILIDADES
    # =========================================================================
    def alternar_voz(self):
        if not VOZ_SAIDA_DISPONIVEL:
            self.escrever_chat("⚠️ Instale 'edge-tts pygame' ou 'pyttsx3'.\n", "aviso")
            return
        self.voz_ativa = not self.voz_ativa
        if self.voz_ativa:
            self.btn_voz.config(text="🔊 Voz: ON", fg=self.palette["success"])
            self.falar_texto("Voz natural ativada.")
        else:
            self.btn_voz.config(text="🔇 Voz: OFF", fg=self.palette["muted"])
            if VOZ_NEURAL_DISPONIVEL:
                try:
                    pygame.mixer.music.stop()
                except Exception:
                    pass

    def falar_texto(self, texto):
        if not self.voz_ativa or not VOZ_SAIDA_DISPONIVEL or not texto:
            return
        texto_limpo = texto.replace("```", " ").replace("*", "").replace("#", "").strip()
        if len(texto_limpo) > 500:
            texto_limpo = texto_limpo[:500] + "... veja o restante na tela."

        def _speak():
            if VOZ_NEURAL_DISPONIVEL:
                temp_mp3 = None
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
                        temp_mp3 = tmp.name

                    async def _gerar_audio():
                        comunicador = edge_tts.Communicate(texto_limpo, self.voz_neural_nome, rate="+8%")
                        await comunicador.save(temp_mp3)

                    asyncio.run(_gerar_audio())
                    if self.voz_ativa and os.path.exists(temp_mp3):
                        pygame.mixer.music.load(temp_mp3)
                        pygame.mixer.music.play()
                        while pygame.mixer.music.get_busy() and self.voz_ativa:
                            time.sleep(0.1)
                        pygame.mixer.music.unload()
                    return
                except Exception:
                    pass
                finally:
                    if temp_mp3 and os.path.exists(temp_mp3):
                        try:
                            os.remove(temp_mp3)
                        except Exception:
                            pass
            if VOZ_OFFLINE_DISPONIVEL and self.voz_ativa:
                try:
                    engine = pyttsx3.init()
                    engine.setProperty("rate", 180)
                    engine.say(texto_limpo)
                    engine.runAndWait()
                    engine.stop()
                except Exception:
                    pass

        threading.Thread(target=_speak, daemon=True).start()

    def iniciar_escuta_voz(self):
        if not VOZ_ENTRADA_DISPONIVEL:
            self.escrever_chat("⚠️ Instale SpeechRecognition e PyAudio para usar o microfone.\n", "aviso")
            return
        if self.ouvindo:
            return
        self.ouvindo = True
        self.root.after(0, lambda: self.btn_mic.config(text="🔴 Ouvindo...", bg=self.palette["danger"]))
        self.atualizar_status("● Ouvindo seu microfone...", self.palette["gart_tag"])

        def _ouvir():
            recognizer = sr.Recognizer()
            try:
                with sr.Microphone() as source:
                    recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    audio = recognizer.listen(source, timeout=6, phrase_time_limit=12)
                self.atualizar_status("● Convertendo voz em texto...", self.palette["sky"])
                frase = recognizer.recognize_google(audio, language="pt-BR").strip()
                frase_limpa = frase
                for prefixo in ["gart,", "garti,", "gartie,", "gart ", "garti "]:
                    if frase_limpa.lower().startswith(prefixo):
                        frase_limpa = frase_limpa[len(prefixo):].strip()
                        break
                self.escrever_chat("\n🎙️ Você (voz): ", "user")
                self.escrever_chat(f"{frase}\n", "normal")
                self.processar_comando(frase_limpa or frase)
            except sr.WaitTimeoutError:
                self.escrever_chat("⚠️ Não ouvi nada. Tente falar novamente.\n", "aviso")
            except sr.UnknownValueError:
                self.escrever_chat("⚠️ Não consegui entender o que você falou.\n", "aviso")
            except Exception as e:
                self.escrever_chat(f"❌ Erro no microfone: {e}\n", "erro")
            finally:
                self.ouvindo = False
                self.root.after(0, lambda: self.btn_mic.config(text="🎙️ Falar", bg="#7C3AED"))
                self.atualizar_status("● Online e pronto", self.palette["success"])

        threading.Thread(target=_ouvir, daemon=True).start()

    def registrar_falha(self):
        relato = self.entry_falha.get().strip()
        if not relato:
            return
        self.entry_falha.delete(0, tk.END)
        mensagem_falha = f"[NÃO FUNCIONOU]: {relato}"
        self._adicionar_mensagem_historico("user", mensagem_falha)
        self.escrever_chat(f"\n⚠️ {mensagem_falha}\n", "aviso")
        self.atualizar_status("● Falha salva no histórico", self.palette["warning"])

    def verificar_dependencias(self):
        if not OPENAI_DISPONIVEL:
            self.escrever_chat("❌ Biblioteca 'openai' não instalada.\n", "erro")
            self.atualizar_status("● Erro de biblioteca", self.palette["danger"])
        elif not self.client:
            self.escrever_chat("⚠️ Chave Groq não configurada. Clique em '🔑 Groq' no topo (comandos locais ainda funcionam).\n" + "─" * 56 + "\n", "aviso")
        else:
            self.escrever_chat("GART pronto! Conecte sua conta Google para sincronizar conversas com o celular em tempo real.\n" + "─" * 56 + "\n", "sucesso")

    def escrever_chat(self, texto, tag="normal"):
        def _append():
            if not self.chat_box.winfo_exists():
                return
            self.chat_box.config(state=tk.NORMAL)
            self.chat_box.insert(tk.END, texto, tag)
            self.chat_box.see(tk.END)
            self.chat_box.config(state=tk.DISABLED)
        self.root.after(0, _append)

    def atualizar_status(self, texto, cor=None):
        c = cor or self.palette["success"]
        self.root.after(0, lambda: self.lbl_status.config(text=texto, fg=c) if self.lbl_status.winfo_exists() else None)

    def usar_atalho(self, cmd):
        if cmd == "CALENDARIO":
            self.agenda.open()
            return
        if cmd == "LIMPAR_TELA":
            self.chat_box.config(state=tk.NORMAL)
            self.chat_box.delete(1.0, tk.END)
            self.chat_box.config(state=tk.DISABLED)
            return
        if cmd == "historico":
            self.entry_comando.delete(0, tk.END)
            self.entry_comando.insert(0, cmd)
            self.enviar_comando()
            return
        self.entry_comando.delete(0, tk.END)
        self.entry_comando.insert(0, cmd)
        self.entry_comando.focus()

    def enviar_comando(self):
        comando = self.entry_comando.get().strip()
        if not comando:
            return
        self.entry_comando.delete(0, tk.END)
        self.escrever_chat("\nVocê: ", "user")
        self.escrever_chat(f"{comando}\n", "normal")
        threading.Thread(target=self.processar_comando, args=(comando,), daemon=True).start()

    def buscar_caminho_global(self, nome_alvo):
        if not nome_alvo:
            return None
        nome_alvo_limpo = nome_alvo.strip(" .,'\"`").lower()
        if os.path.exists(nome_alvo_limpo):
            return os.path.abspath(nome_alvo_limpo)
        for raiz, dirs, arquivos in os.walk(self.diretorio_app):
            for d in dirs:
                if nome_alvo_limpo in d.lower():
                    return os.path.abspath(os.path.join(raiz, d))
            for a in arquivos:
                if nome_alvo_limpo in a.lower():
                    return os.path.abspath(os.path.join(raiz, a))
        return None

    def _detectar_formato_documento(self, sub_lower):
        if any(k in sub_lower for k in ("slides web", "apresentação web", "apresentacao web", "html")):
            return "html"
        if any(k in sub_lower for k in ("slide", "apresentação", "apresentacao", "pptx", "powerpoint")):
            return "pptx"
        if "pdf" in sub_lower:
            return "pdf"
        if any(k in sub_lower for k in ("word", "docx", "documento")):
            return "docx"
        if any(k in sub_lower for k in ("xlsx", "excel", "planilha")):
            return "xlsx"
        if "csv" in sub_lower:
            return "csv"
        if any(k in sub_lower for k in ("markdown", ".md")):
            return "md"
        return None

    def _historico_para_api(self):
        """Envia somente role e content aceitos pela API Groq (sem id/createdAt locais)."""
        limpo = []
        for msg in self.historico:
            if isinstance(msg, dict) and msg.get("role") in ("system", "user", "assistant"):
                limpo.append({"role": msg["role"], "content": str(msg.get("content", ""))})
        return limpo

    def processar_comando(self, comando):
        comando = self.normalizar_comando_automacao(comando)

        if comando.lower() in ["sair", "exit"]:
            self.sync.stop()
            self.salvar_memoria_json()
            self.falar_texto("Desligando o GART. Até logo!")
            time.sleep(1)
            self.root.quit()
            return

        if comando.lower() == "gart":
            msg = "Online e pronto."
            self.escrever_chat("GART: ", "gart")
            self.escrever_chat(f"{msg}\n", "sucesso")
            self.falar_texto(msg)
            return

        if comando.lower() in ["historico", "ctrl+h", "ctrl + h"]:
            self.escrever_chat("\n--- HISTÓRICO DA CONVERSA ---\n", "aviso")
            for msg in self.historico[1:]:
                role = "Você" if msg["role"] == "user" else "GART"
                tag_role = "user" if msg["role"] == "user" else "gart"
                self.escrever_chat(f"{role}: ", tag_role)
                self.escrever_chat(f"{msg['content']}\n\n", "normal")
            self.escrever_chat("-----------------------------\n", "aviso")
            return

        if comando.lower().startswith("@computador"):
            self.atualizar_status("● Executando automação...", self.palette["warning"])
            sub_comando = comando.replace("@computador", "").strip()
            sub_lower = sub_comando.lower()
            pasta_atual = self.diretorio_app
            pasta_usuario = os.path.expanduser("~")

            # 1. GERAR DOCUMENTOS (PPTX, PDF, DOCX, XLSX, CSV, HTML, MD)
            fmt_doc = self._detectar_formato_documento(sub_lower)
            if fmt_doc and any(v in sub_lower for v in ("cri", "ger", "faz", "faç", "mont", "nov")):
                if not self.client:
                    self.escrever_chat("❌ Configure a chave Groq para gerar documentos com IA.\n", "erro")
                    self.atualizar_status("● Online e pronto")
                    return
                self.atualizar_status(f"● Gerando {fmt_doc.upper()} com IA...", self.palette["sky"])
                try:
                    msgs = prompt_estruturado_para_formato(fmt_doc, sub_comando, "", "Padrão")
                    resp = self.client.chat.completions.create(model=self.MODELO, messages=msgs, temperature=0.4)
                    conteudo = resp.choices[0].message.content or ""
                    caminho = gerar_documento(fmt_doc, sub_comando[:60], conteudo)
                    self.escrever_chat(f"✅ Arquivo {fmt_doc.upper()} criado em: {caminho}\n", "sucesso")
                    self.falar_texto(f"Arquivo {fmt_doc} criado com sucesso.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao gerar {fmt_doc.upper()}: {e}\n", "erro")
                self.atualizar_status("● Online e pronto")
                return

            # 2. CRIAR PASTA
            if "pasta" in sub_lower and ("criar" in sub_lower or "crie" in sub_lower or "nova" in sub_lower):
                nome_pasta = ""
                for termo in ["criar pasta", "nova pasta", "crie uma pasta", "crie pasta"]:
                    if termo in sub_lower:
                        idx = sub_lower.find(termo) + len(termo)
                        nome_pasta = sub_comando[idx:].strip()
                        break
                nome_pasta = nome_pasta or "nova_pasta"
                caminho_pasta = os.path.join(pasta_atual, nome_pasta)
                try:
                    os.makedirs(caminho_pasta, exist_ok=True)
                    self.escrever_chat(f"✅ Pasta criada em: {caminho_pasta}\n", "sucesso")
                    self.falar_texto(f"Pasta {nome_pasta} criada.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao criar pasta: {e}\n", "erro")
                self.atualizar_status("● Online e pronto")
                return

            # 3. CRIAR ARQUIVO
            if sub_lower.startswith(("criar", "crie", "novo")) and "pasta" not in sub_lower:
                trecho_alvo = sub_comando
                for termo in ["criar arquivo", "crie um arquivo", "crie arquivo", "criar", "crie", "novo arquivo", "novo"]:
                    if termo in sub_lower:
                        idx = sub_lower.find(termo) + len(termo)
                        trecho_alvo = sub_comando[idx:].strip()
                        break
                partes = [p.strip(" .,'\"`") for p in trecho_alvo.split()]
                partes = [p for p in partes if p.lower() not in ("um", "uma", "o", "a", "de", "do", "da")]
                nome_arquivo = " ".join(partes) or "novo_arquivo.txt"
                pasta_destino = os.path.join(pasta_usuario, "Downloads") if "downloads" in sub_lower else pasta_atual
                caminho_arquivo = os.path.join(pasta_destino, nome_arquivo)
                try:
                    os.makedirs(os.path.dirname(caminho_arquivo), exist_ok=True)
                    with open(caminho_arquivo, "w", encoding="utf-8") as f:
                        f.write("")
                    self.escrever_chat(f"✅ Arquivo criado em: {caminho_arquivo}\n", "sucesso")
                    self.falar_texto(f"Arquivo {nome_arquivo} criado.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao criar arquivo: {e}\n", "erro")
                self.atualizar_status("● Online e pronto")
                return

            # 4. EXCLUIR
            if sub_lower.startswith(("excluir", "apagar", "deletar", "remova", "remover")):
                alvo = None
                for pt in sub_comando.split():
                    cand = pt.strip(" .,'\"`")
                    if len(cand) > 1 and cand.lower() not in ("excluir", "apagar", "deletar", "remova", "remover", "o", "a", "arquivo", "pasta"):
                        alvo = self.buscar_caminho_global(cand)
                        if alvo:
                            break
                if alvo and os.path.exists(alvo):
                    if os.path.abspath(alvo) == os.path.abspath(__file__):
                        self.escrever_chat("❌ Operação negada: o GART não pode se auto-excluir.\n", "erro")
                    else:
                        try:
                            shutil.rmtree(alvo) if os.path.isdir(alvo) else os.remove(alvo)
                            self.escrever_chat("✅ Item excluído com sucesso!\n", "sucesso")
                        except Exception as e:
                            self.escrever_chat(f"❌ Erro ao excluir: {e}\n", "erro")
                else:
                    self.escrever_chat("❌ Item não encontrado.\n", "erro")
                self.atualizar_status("● Online e pronto")
                return

            # 5. MOVER
            if "mover" in sub_lower or "mova" in sub_lower:
                if "para" in sub_lower:
                    partes = sub_lower.split("para")
                    destino_termo = partes[1].strip(" .,'\"`").lower()
                    origem_path = None
                    for pt in partes[0].split():
                        cand = pt.strip(" .,'\"`")
                        if len(cand) > 1 and cand.lower() not in ("mover", "mova", "o", "arquivo", "pasta"):
                            origem_path = self.buscar_caminho_global(cand)
                            if origem_path:
                                break
                    pasta_destino = os.path.join(pasta_usuario, "Downloads") if "downloads" in destino_termo else (
                        os.path.abspath(destino_termo) if os.path.exists(destino_termo) else pasta_atual
                    )
                    if origem_path and os.path.exists(origem_path):
                        try:
                            os.makedirs(pasta_destino, exist_ok=True)
                            destino_final = os.path.join(pasta_destino, os.path.basename(origem_path))
                            if os.path.exists(destino_final):
                                shutil.rmtree(destino_final) if os.path.isdir(destino_final) else os.remove(destino_final)
                            shutil.move(origem_path, pasta_destino)
                            self.escrever_chat(f"✅ Movido para: {destino_final}\n", "sucesso")
                        except Exception as e:
                            self.escrever_chat(f"❌ Erro ao mover: {e}\n", "erro")
                    else:
                        self.escrever_chat("❌ Origem não encontrada.\n", "erro")
                else:
                    self.escrever_chat("⚠️ Use: @computador mover [item] para [destino]\n", "aviso")
                self.atualizar_status("● Online e pronto")
                return

            # 6. LER
            if sub_lower.startswith(("leia", "ler", "conteúdo", "o que tem")):
                arquivo_alvo = None
                for pt in sub_comando.split():
                    cand = pt.strip(" .,'\"`")
                    if len(cand) > 1 and cand.lower() not in ("leia", "ler", "o", "que", "tem", "no", "arquivo", "conteudo"):
                        encontrado = self.buscar_caminho_global(cand)
                        if encontrado and os.path.isfile(encontrado):
                            arquivo_alvo = encontrado
                            break
                if arquivo_alvo:
                    try:
                        with open(arquivo_alvo, "r", encoding="utf-8", errors="ignore") as f:
                            conteudo_lido = f.read()
                        self.escrever_chat(f"\n📄 --- {os.path.basename(arquivo_alvo)} ---\n", "aviso")
                        self.escrever_chat(conteudo_lido + "\n" + "─" * 50 + "\n", "normal")
                    except Exception as e:
                        self.escrever_chat(f"❌ Erro ao ler: {e}\n", "erro")
                else:
                    self.escrever_chat("❌ Arquivo não encontrado.\n", "erro")
                self.atualizar_status("● Online e pronto")
                return

            # 7. MODIFICAR CÓDIGO
            arquivo_alvo = None
            for pt in sub_comando.split():
                cand = pt.strip(" .,'\"`")
                if len(cand) > 2 and cand.lower() not in ("escreva", "modifique", "mude", "altere", "arquivo", "no", "final", "do", "para", "com", "melhore", "adicione", "crie"):
                    encontrado = self.buscar_caminho_global(cand)
                    if encontrado and os.path.isfile(encontrado) and os.path.abspath(encontrado) != os.path.abspath(__file__):
                        arquivo_alvo = encontrado
                        break
            if not arquivo_alvo and any(k in sub_lower for k in ("gart", "proprio", "próprio", "código", "codigo")):
                arquivo_alvo = os.path.abspath(__file__)

            if arquivo_alvo and os.path.exists(arquivo_alvo) and self.client:
                try:
                    with open(arquivo_alvo, "r", encoding="utf-8", errors="ignore") as f:
                        conteudo_atual = f.read()
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao ler arquivo: {e}\n", "erro")
                    self.atualizar_status("● Online e pronto")
                    return

                prompt_alt = [
                    {"role": "system", "content": "Retorne o código inteiro atualizado aplicando a alteração pedida, dentro de um bloco markdown. Nunca apague funções existentes."},
                    {"role": "user", "content": f"Ordem: {sub_comando}\n\nCódigo atual:\n{conteudo_atual}"},
                ]
                sucesso_ia = False
                novo_conteudo = ""
                for _ in range(3):
                    try:
                        resp = self.client.chat.completions.create(model=self.MODELO, messages=prompt_alt, temperature=0.1)
                        novo_conteudo = resp.choices[0].message.content or ""
                        if "```" in novo_conteudo:
                            partes = novo_conteudo.split("```")
                            if len(partes) >= 2:
                                bloco = partes[1]
                                if bloco.startswith(("python", "html", "css", "javascript", "js")):
                                    bloco = "\n".join(bloco.split("\n")[1:])
                                novo_conteudo = bloco
                        if len(novo_conteudo) >= len(conteudo_atual) * 0.75:
                            sucesso_ia = True
                            break
                    except Exception as e:
                        if "429" in str(e):
                            time.sleep(5)
                        else:
                            break
                if sucesso_ia and novo_conteudo.strip():
                    with open(arquivo_alvo, "w", encoding="utf-8") as f:
                        f.write(novo_conteudo.strip())
                    self.escrever_chat(f"✅ '{os.path.basename(arquivo_alvo)}' atualizado!\n", "sucesso")
                else:
                    self.escrever_chat("⚠️ Alteração bloqueada por segurança (resposta incompleta).\n", "aviso")
            else:
                self.escrever_chat("❌ Nenhum arquivo correspondente encontrado (ou Groq não configurada).\n", "erro")
            self.atualizar_status("● Online e pronto")
            return

        # CONVERSA GERAL (sincronizada em tempo real via Firebase)
        if not OPENAI_DISPONIVEL or not self.client:
            self.escrever_chat("❌ Configure a chave Groq no topo para conversar com a IA.\n", "erro")
            return

        self.atualizar_status("● GART está pensando...", self.palette["sky"])
        self._adicionar_mensagem_historico("user", comando)

        for _ in range(3):
            try:
                resp = self.client.chat.completions.create(
                    model=self.MODELO,
                    messages=self._historico_para_api(),
                    temperature=0.6,
                )
                ultima_resposta = resp.choices[0].message.content or ""
                self._adicionar_mensagem_historico("assistant", ultima_resposta)
                self.escrever_chat("GART:\n", "gart")
                self.escrever_chat(f"{ultima_resposta}\n", "normal")
                self.falar_texto(ultima_resposta)
                break
            except Exception as e:
                if "429" in str(e):
                    self.atualizar_status("● Limite atingido, aguardando 5s...", self.palette["warning"])
                    time.sleep(5)
                else:
                    self.escrever_chat(f"❌ Erro na IA: {e}\n", "erro")
                    break
        self.atualizar_status("● Online e pronto")


if __name__ == "__main__":
    root = tk.Tk()
    app = GartApp(root)
    root.mainloop()
