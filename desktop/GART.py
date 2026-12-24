import os
import json
import shutil
import time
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
from gart_google_auth import GartGoogleFirebaseAuth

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

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

# Paleta moderna slate-indigo
BG = "#0F172A"
SIDEBAR = "#111827"
CARD = "#1E293B"
INPUT_BG = "#334155"
PRIMARY = "#6366F1"
PRIMARY_HOVER = "#4F46E5"
SKY = "#38BDF8"
SUCCESS = "#22C55E"
WARNING = "#F59E0B"
DANGER = "#EF4444"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"


class GartApp:
    def __init__(self, root):
        self.root = root
        self.root.title("G.A.R.T. — Assistente, Estúdio de Documentos & Google/Firebase")
        self.root.geometry("1080x740")
        self.root.minsize(920, 620)
        self.root.configure(bg=BG)

        # Configurações da API Groq
        self.API_KEY = GROQ_API_KEY or simpledialog.askstring(
            "GART — chave da Groq",
            "Digite sua chave pessoal da Groq (ou deixe em branco para configurar depois):",
            show="*",
            parent=self.root,
        ) or ""
        self.MODELO = "openai/gpt-oss-20b"
        self.client = None
        self._init_client()

        self.prompt_sistema = (
            "Você é o GART, um assistente autônomo especialista em produtividade, criação de "
            "documentos (slides PPTX, PDF, Word DOCX, planilhas XLSX/CSV, slides HTML e Markdown) "
            "e engenharia de software (Python, HTML, CSS e JavaScript). Responda em português de forma clara e direta."
        )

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

        self.agenda = GartCalendar(self.root, self.pasta_base)
        self.auth = GartGoogleFirebaseAuth(self.pasta_base)
        self.arquivo_memoria_json = os.path.join(self.pasta_base, ".gart_memoria.json")
        self.historico = self.carregar_memoria_json()

        # Controle de voz
        self.voz_ativa = False
        self.ouvindo = False
        self.voz_neural_nome = "pt-BR-AntonioNeural"

        if VOZ_NEURAL_DISPONIVEL:
            try:
                pygame.mixer.init()
            except Exception:
                pass

        self.montar_interface()
        self.atualizar_badge_conta()
        self.verificar_dependencias()
        self.restaurar_conversa_na_tela()

    def _init_client(self):
        if OPENAI_DISPONIVEL and self.API_KEY and self.API_KEY != "SUA_CHAVE_GROQ_AQUI":
            self.client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=self.API_KEY)
        else:
            self.client = None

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

    def restaurar_conversa_na_tela(self):
        mensagens_anteriores = self.historico[1:]
        if not mensagens_anteriores:
            return
        self.escrever_chat("💾 Memória carregada — retomando conversa anterior:\n\n", "aviso")
        for msg in mensagens_anteriores[-12:]:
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

    def _sidebar_section(self, parent, title):
        tk.Label(
            parent, text=title, font=("Segoe UI", 8, "bold"),
            bg=SIDEBAR, fg=MUTED, anchor="w", padx=16
        ).pack(fill=tk.X, pady=(12, 4))

    def _sidebar_btn(self, parent, text, cmd, accent=False):
        bg_col = PRIMARY if accent else CARD
        hover_col = PRIMARY_HOVER if accent else INPUT_BG
        btn = tk.Button(
            parent, text=text, font=("Segoe UI", 9, "bold" if accent else "normal"),
            bg=bg_col, fg=TEXT, activebackground=hover_col, activeforeground=TEXT,
            relief=tk.FLAT, anchor="w", padx=14, pady=6, cursor="hand2", command=cmd
        )
        btn.pack(fill=tk.X, padx=12, pady=2)
        return btn

    def montar_interface(self):
        # --- BARRA LATERAL ---
        sidebar = tk.Frame(self.root, bg=SIDEBAR, width=250)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        brand = tk.Frame(sidebar, bg=SIDEBAR, pady=16, padx=16)
        brand.pack(fill=tk.X)
        tk.Label(brand, text="◆ G.A.R.T.", font=("Segoe UI", 18, "bold"), bg=SIDEBAR, fg=TEXT).pack(anchor="w")
        tk.Label(brand, text="IA · Slides · PDF · Google", font=("Segoe UI", 9), bg=SIDEBAR, fg=SKY).pack(anchor="w")

        self._sidebar_section(sidebar, "ESTÚDIO DE DOCUMENTOS")
        self._sidebar_btn(sidebar, "✨ Abrir Estúdio Completo", lambda: self.abrir_estudio_docs("pptx"), accent=True)
        self._sidebar_btn(sidebar, "📊 Slides PowerPoint (.pptx)", lambda: self.abrir_estudio_docs("pptx"))
        self._sidebar_btn(sidebar, "📕 Documento PDF (.pdf)", lambda: self.abrir_estudio_docs("pdf"))
        self._sidebar_btn(sidebar, "📘 Documento Word (.docx)", lambda: self.abrir_estudio_docs("docx"))
        self._sidebar_btn(sidebar, "📗 Planilha Excel (.xlsx)", lambda: self.abrir_estudio_docs("xlsx"))
        self._sidebar_btn(sidebar, "🌐 Slides Web (.html)", lambda: self.abrir_estudio_docs("html"))
        self._sidebar_btn(sidebar, "📝 Notas Markdown (.md)", lambda: self.abrir_estudio_docs("md"))

        self._sidebar_section(sidebar, "CONTA & ORGANIZAÇÃO")
        self._sidebar_btn(sidebar, "🔐 Conta Google / Firebase", self.abrir_dialog_conta)
        self._sidebar_btn(sidebar, "📅 Agenda", lambda: self.usar_atalho("CALENDARIO"))
        self._sidebar_btn(sidebar, "📂 Abrir Downloads/GART", self.abrir_pasta_saida)

        self._sidebar_section(sidebar, "AUTOMAÇÃO DO PC")
        self._sidebar_btn(sidebar, "📁 Criar Pasta", lambda: self.usar_atalho("@computador criar pasta "))
        self._sidebar_btn(sidebar, "📄 Criar Arquivo", lambda: self.usar_atalho("@computador criar arquivo "))
        self._sidebar_btn(sidebar, "📖 Ler Arquivo", lambda: self.usar_atalho("@computador leia "))
        self._sidebar_btn(sidebar, "🛠️ Alterar Código", lambda: self.usar_atalho("@computador altere o arquivo "))
        self._sidebar_btn(sidebar, "📜 Histórico", lambda: self.usar_atalho("historico"))
        self._sidebar_btn(sidebar, "🧹 Limpar Chat", lambda: self.usar_atalho("LIMPAR_TELA"))

        # --- ÁREA PRINCIPAL ---
        main_area = tk.Frame(self.root, bg=BG)
        main_area.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Barra superior
        top_bar = tk.Frame(main_area, bg=CARD, height=52, padx=14)
        top_bar.pack(fill=tk.X)

        self.lbl_status = tk.Label(
            top_bar, text="● Online e pronto", font=("Segoe UI", 10, "bold"),
            bg=CARD, fg=SUCCESS
        )
        self.lbl_status.pack(side=tk.LEFT, pady=12)

        self.btn_voz = tk.Button(
            top_bar, text="🔇 Voz: OFF", font=("Segoe UI", 9, "bold"),
            bg=INPUT_BG, fg=MUTED, activebackground=PRIMARY, activeforeground=TEXT,
            relief=tk.FLAT, padx=10, pady=5, cursor="hand2", command=self.alternar_voz
        )
        self.btn_voz.pack(side=tk.RIGHT, padx=(6, 0), pady=9)

        self.btn_chave = tk.Button(
            top_bar, text="🔑 Chave Groq", font=("Segoe UI", 9, "bold"),
            bg=INPUT_BG, fg=TEXT, activebackground=PRIMARY, activeforeground=TEXT,
            relief=tk.FLAT, padx=10, pady=5, cursor="hand2", command=self.configurar_chave_groq
        )
        self.btn_chave.pack(side=tk.RIGHT, padx=(6, 0), pady=9)

        self.btn_conta = tk.Button(
            top_bar, text="G  Entrar com Google", font=("Segoe UI", 9, "bold"),
            bg=PRIMARY, fg=TEXT, activebackground=PRIMARY_HOVER, activeforeground=TEXT,
            relief=tk.FLAT, padx=12, pady=5, cursor="hand2", command=self.abrir_dialog_conta
        )
        self.btn_conta.pack(side=tk.RIGHT, padx=(6, 0), pady=9)

        # Chat
        self.chat_box = scrolledtext.ScrolledText(
            main_area, wrap=tk.WORD, font=("Segoe UI", 10),
            bg=BG, fg=TEXT, insertbackground=TEXT,
            relief=tk.FLAT, padx=18, pady=14, state=tk.DISABLED
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 6))

        self.chat_box.tag_config("user", foreground=SKY, font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("gart", foreground="#A78BFA", font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("sucesso", foreground=SUCCESS, font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("erro", foreground=DANGER, font=("Segoe UI", 10, "bold"))
        self.chat_box.tag_config("aviso", foreground=WARNING)
        self.chat_box.tag_config("normal", foreground=TEXT)

        # Caixa dedicada de feedback/falha
        falha_frame = tk.Frame(
            main_area, bg="#1E1B18", pady=6, padx=10,
            highlightbackground="#78350F", highlightthickness=1
        )
        falha_frame.pack(fill=tk.X, padx=12, pady=(0, 6))

        tk.Label(
            falha_frame, text="⚠️ Não funcionou:", font=("Segoe UI", 9, "bold"),
            bg="#1E1B18", fg="#FBBF24"
        ).pack(side=tk.LEFT, padx=(4, 8))

        self.entry_falha = tk.Entry(
            falha_frame, font=("Segoe UI", 9), bg="#292524", fg="#FDE68A",
            insertbackground="#FBBF24", relief=tk.FLAT
        )
        self.entry_falha.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 8))
        self.entry_falha.bind("<Return>", lambda event: self.registrar_falha())

        tk.Button(
            falha_frame, text="Registrar", font=("Segoe UI", 9, "bold"),
            bg="#D97706", fg="#09090B", activebackground="#B45309",
            relief=tk.FLAT, padx=12, pady=4, cursor="hand2", command=self.registrar_falha
        ).pack(side=tk.RIGHT)

        # Barra de entrada inferior
        input_frame = tk.Frame(main_area, bg=CARD, pady=10, padx=12)
        input_frame.pack(fill=tk.X)

        self.btn_mic = tk.Button(
            input_frame, text="🎙️ Falar", font=("Segoe UI", 10, "bold"),
            bg="#7C3AED", fg=TEXT, activebackground="#6D28D9", activeforeground=TEXT,
            relief=tk.FLAT, padx=14, pady=8, cursor="hand2", command=self.iniciar_escuta_voz
        )
        self.btn_mic.pack(side=tk.LEFT, padx=(0, 8))

        self.entry_comando = tk.Entry(
            input_frame, font=("Segoe UI", 11), bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief=tk.FLAT
        )
        self.entry_comando.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 10))
        self.entry_comando.bind("<Return>", lambda event: self.enviar_comando())

        tk.Button(
            input_frame, text="Enviar ➤", font=("Segoe UI", 10, "bold"),
            bg=PRIMARY, fg=TEXT, activebackground=PRIMARY_HOVER, activeforeground=TEXT,
            relief=tk.FLAT, padx=20, pady=8, cursor="hand2", command=self.enviar_comando
        ).pack(side=tk.RIGHT)

    def configurar_chave_groq(self):
        nova = simpledialog.askstring(
            "Chave da Groq",
            "Cole sua chave pessoal gsk_ da Groq (salva somente na memória desta sessão):",
            show="*",
            parent=self.root,
        )
        if nova is None:
            return
        self.API_KEY = nova.strip()
        self._init_client()
        self.verificar_dependencias()

    def atualizar_badge_conta(self):
        user = self.auth.current_user()
        if user:
            nome = (user.get("displayName") or user.get("email") or "Conta").split()[0][:14]
            self.btn_conta.config(text=f"● {nome}", bg="#065F46", fg=TEXT)
        else:
            self.btn_conta.config(text="G  Entrar com Google", bg=PRIMARY, fg=TEXT)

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
        win = Toplevel(self.root)
        win.title("Estúdio de Documentos — GART")
        win.geometry("560x470")
        win.configure(bg=BG)
        win.transient(self.root)

        tk.Label(win, text="✨ Estúdio de Documentos", font=("Segoe UI", 16, "bold"), bg=BG, fg=TEXT).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(
            win, text="Gere apresentações, PDFs, Word, Excel, CSV, HTML e Markdown com IA.",
            font=("Segoe UI", 9), bg=BG, fg=MUTED
        ).pack(anchor="w", padx=20, pady=(0, 12))

        form = tk.Frame(win, bg=CARD, padx=18, pady=16)
        form.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 14))

        tk.Label(form, text="Formato", font=("Segoe UI", 9, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
        fmt_map = {label: key for key, label in FORMATOS_SUPORTADOS}
        fmt_labels = [label for _, label in FORMATOS_SUPORTADOS]
        inicial_label = next((l for k, l in FORMATOS_SUPORTADOS if k == formato_inicial), fmt_labels[0])
        fmt_var = tk.StringVar(value=inicial_label)
        combo_fmt = ttk.Combobox(form, textvariable=fmt_var, values=fmt_labels, state="readonly")
        combo_fmt.pack(fill=tk.X, pady=(4, 10))

        tk.Label(form, text="Tema ou título", font=("Segoe UI", 9, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
        entry_tema = tk.Entry(form, font=("Segoe UI", 10), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT)
        entry_tema.pack(fill=tk.X, ipady=6, pady=(4, 10))
        entry_tema.focus()

        tk.Label(form, text="Instruções extras (opcional)", font=("Segoe UI", 9, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
        txt_detalhes = tk.Text(form, height=4, font=("Segoe UI", 10), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT)
        txt_detalhes.pack(fill=tk.X, pady=(4, 10))

        tk.Label(form, text="Extensão", font=("Segoe UI", 9, "bold"), bg=CARD, fg=TEXT).pack(anchor="w")
        ext_var = tk.StringVar(value="Padrão")
        ext_row = tk.Frame(form, bg=CARD)
        ext_row.pack(fill=tk.X, pady=(4, 10))
        for opt in ("Curto", "Padrão", "Completo"):
            tk.Radiobutton(
                ext_row, text=opt, variable=ext_var, value=opt,
                bg=CARD, fg=TEXT, selectcolor=PRIMARY, activebackground=CARD, activeforeground=TEXT
            ).pack(side=tk.LEFT, padx=(0, 14))

        lbl_prog = tk.Label(form, text="", font=("Segoe UI", 9, "bold"), bg=CARD, fg=SKY)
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
            lbl_prog.config(text=f"Gerando {fmt_key.upper()} com IA…", fg=SKY)

            def _worker():
                try:
                    msgs = prompt_estruturado_para_formato(fmt_key, tema, detalhes, extensao)
                    resp = self.client.chat.completions.create(model=self.MODELO, messages=msgs, temperature=0.4)
                    conteudo = resp.choices[0].message.content or ""
                    caminho = gerar_documento(fmt_key, tema, conteudo, subtitulo=f"Gerado pelo GART · {extensao}")
                    self.escrever_chat(f"\n✅ Arquivo gerado: {caminho}\n", "sucesso")
                    self.falar_texto(f"Arquivo {os.path.basename(caminho)} criado com sucesso.")

                    def _done():
                        lbl_prog.config(text=f"Pronto! {os.path.basename(caminho)}", fg=SUCCESS)
                        btn_gerar.config(state=tk.NORMAL)
                        if messagebox.askyesno("Arquivo criado!", f"Salvo em:\n{caminho}\n\nDeseja abrir agora?", parent=win):
                            if os.name == "nt":
                                os.startfile(caminho)
                    self.root.after(0, _done)
                except Exception as e:
                    def _err():
                        lbl_prog.config(text=f"Erro: {e}", fg=DANGER)
                        btn_gerar.config(state=tk.NORMAL)
                    self.root.after(0, _err)

            threading.Thread(target=_worker, daemon=True).start()

        btn_gerar = tk.Button(
            form, text="✨ Gerar arquivo agora", font=("Segoe UI", 10, "bold"),
            bg=PRIMARY, fg=TEXT, activebackground=PRIMARY_HOVER, activeforeground=TEXT,
            relief=tk.FLAT, pady=8, cursor="hand2", command=_gerar
        )
        btn_gerar.pack(fill=tk.X, pady=(4, 0))

    # =========================================================================
    # CONTA GOOGLE (OAuth PKCE + Seletor de conta) & FIREBASE
    # =========================================================================
    def abrir_dialog_conta(self):
        win = Toplevel(self.root)
        win.title("Conta Google & Firebase — GART")
        win.geometry("540x580")
        win.configure(bg=BG)
        win.transient(self.root)

        tk.Label(win, text="🔐 Conta Google & Firebase", font=("Segoe UI", 16, "bold"), bg=BG, fg=TEXT).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(
            win, text="Escolha qualquer conta Google no navegador (OAuth) e vincule ao Firebase (gart-afa3e).",
            font=("Segoe UI", 9), bg=BG, fg=MUTED
        ).pack(anchor="w", padx=20, pady=(0, 10))

        body = tk.Frame(win, bg=CARD, padx=16, pady=14)
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 14))

        def _render_status():
            for w in status_frame.winfo_children():
                w.destroy()
            user = self.auth.current_user()
            if user:
                provs = ", ".join(user.get("providers", [])) or "firebase"
                tk.Label(status_frame, text=f"● Conectado: {user.get('displayName') or user.get('email')}", font=("Segoe UI", 10, "bold"), bg="#064E3B", fg="#A7F3D0", anchor="w", padx=10, pady=4).pack(fill=tk.X)
                tk.Label(status_frame, text=f"E-mail: {user.get('email')}  |  UID: {user.get('localId', '')[:12]}…  |  Provedores: {provs}", font=("Segoe UI", 8), bg="#064E3B", fg="#D1FAE5", anchor="w", padx=10, pady=3).pack(fill=tk.X)
            else:
                tk.Label(status_frame, text="○ Nenhuma conta conectada", font=("Segoe UI", 9, "bold"), bg=INPUT_BG, fg=MUTED, anchor="w", padx=10, pady=6).pack(fill=tk.X)
            self.atualizar_badge_conta()

        status_frame = tk.Frame(body, bg=CARD)
        status_frame.pack(fill=tk.X, pady=(0, 12))
        _render_status()

        # Configuração OAuth / Firebase
        tk.Label(body, text="Firebase Web API Key (projeto gart-afa3e)", font=("Segoe UI", 8, "bold"), bg=CARD, fg=MUTED).pack(anchor="w")
        entry_fb_key = tk.Entry(body, font=("Segoe UI", 9), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, show="*")
        entry_fb_key.insert(0, self.auth.config.get("firebase_api_key", ""))
        entry_fb_key.pack(fill=tk.X, ipady=5, pady=(2, 8))

        tk.Label(body, text="Google OAuth Client ID (tipo Desktop App)", font=("Segoe UI", 8, "bold"), bg=CARD, fg=MUTED).pack(anchor="w")
        entry_cid = tk.Entry(body, font=("Segoe UI", 9), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT)
        entry_cid.insert(0, self.auth.config.get("google_client_id", ""))
        entry_cid.pack(fill=tk.X, ipady=5, pady=(2, 8))

        tk.Label(body, text="Google Client Secret (opcional se exigido pelo Desktop client)", font=("Segoe UI", 8, "bold"), bg=CARD, fg=MUTED).pack(anchor="w")
        entry_csec = tk.Entry(body, font=("Segoe UI", 9), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, show="*")
        entry_csec.insert(0, self.auth.config.get("google_client_secret", ""))
        entry_csec.pack(fill=tk.X, ipady=5, pady=(2, 8))

        def _salvar_cfg():
            self.auth.save_config(entry_fb_key.get(), entry_cid.get(), entry_csec.get())
            messagebox.showinfo("Salvo", "Configuração OAuth/Firebase salva localmente em %APPDATA%\\GART.", parent=win)

        tk.Button(body, text="Salvar configuração OAuth", font=("Segoe UI", 9), bg=INPUT_BG, fg=TEXT, relief=tk.FLAT, pady=5, cursor="hand2", command=_salvar_cfg).pack(fill=tk.X, pady=(0, 12))

        lbl_auth_msg = tk.Label(body, text="", font=("Segoe UI", 9), bg=CARD, fg=SKY, wraplength=460, justify="left")
        lbl_auth_msg.pack(anchor="w", pady=(0, 6))

        def _run_google(link_mode=False):
            self.auth.save_config(entry_fb_key.get(), entry_cid.get(), entry_csec.get())
            lbl_auth_msg.config(text="Abrindo seletor de contas Google no navegador…", fg=SKY)

            def _worker():
                try:
                    user = self.auth.sign_in_or_link_google(link_to_current=link_mode)
                    msg = (
                        f"Conta Google vinculada com sucesso: {user.get('email')}"
                        if link_mode
                        else f"Conectado como {user.get('displayName') or user.get('email')}"
                    )
                    self.root.after(0, lambda: (lbl_auth_msg.config(text=msg, fg=SUCCESS), _render_status()))
                except Exception as e:
                    self.root.after(0, lambda: lbl_auth_msg.config(text=f"Erro: {e}", fg=DANGER))

            threading.Thread(target=_worker, daemon=True).start()

        tk.Button(
            body, text="G  Entrar / Trocar conta Google (OAuth)", font=("Segoe UI", 10, "bold"),
            bg=PRIMARY, fg=TEXT, activebackground=PRIMARY_HOVER, activeforeground=TEXT,
            relief=tk.FLAT, pady=8, cursor="hand2", command=lambda: _run_google(False)
        ).pack(fill=tk.X, pady=3)

        tk.Button(
            body, text="🔗 Vincular Google à conta Firebase atual", font=("Segoe UI", 9, "bold"),
            bg="#0284C7", fg=TEXT, relief=tk.FLAT, pady=6, cursor="hand2", command=lambda: _run_google(True)
        ).pack(fill=tk.X, pady=3)

        # Login e-mail/senha para vincular depois
        tk.Label(body, text="Ou entrar com E-mail/Senha Firebase", font=("Segoe UI", 8, "bold"), bg=CARD, fg=MUTED).pack(anchor="w", pady=(10, 2))
        row_em = tk.Frame(body, bg=CARD)
        row_em.pack(fill=tk.X)
        e_mail = tk.Entry(row_em, font=("Segoe UI", 9), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT)
        e_mail.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 4))
        e_pass = tk.Entry(row_em, font=("Segoe UI", 9), bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, show="*")
        e_pass.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(4, 0))

        def _email_login(create=False):
            self.auth.save_config(entry_fb_key.get(), entry_cid.get(), entry_csec.get())
            try:
                user = self.auth.sign_in_email_password(e_mail.get(), e_pass.get(), create=create)
                lbl_auth_msg.config(text=f"Conectado: {user.get('email')}. Agora você pode clicar em Vincular Google.", fg=SUCCESS)
                _render_status()
            except Exception as ex:
                lbl_auth_msg.config(text=f"Erro: {ex}", fg=DANGER)

        row_eb = tk.Frame(body, bg=CARD)
        row_eb.pack(fill=tk.X, pady=(6, 4))
        tk.Button(row_eb, text="Entrar (E-mail)", bg=INPUT_BG, fg=TEXT, relief=tk.FLAT, pady=4, command=lambda: _email_login(False)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        tk.Button(row_eb, text="Criar conta", bg=INPUT_BG, fg=TEXT, relief=tk.FLAT, pady=4, command=lambda: _email_login(True)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(3, 3))
        tk.Button(row_eb, text="Sair", bg="#7F1D1D", fg=TEXT, relief=tk.FLAT, pady=4, command=lambda: (self.auth.sign_out(), _render_status(), lbl_auth_msg.config(text="Você saiu da conta.", fg=WARNING))).pack(side=tk.LEFT, padx=(3, 0))

    # =========================================================================
    # VOZ, STATUS & UTILIDADES
    # =========================================================================
    def alternar_voz(self):
        if not VOZ_SAIDA_DISPONIVEL:
            self.escrever_chat("⚠️ Instale 'edge-tts pygame' ou 'pyttsx3'.\n", "aviso")
            return
        self.voz_ativa = not self.voz_ativa
        if self.voz_ativa:
            self.btn_voz.config(text="🔊 Voz: ON", fg=SUCCESS)
            self.falar_texto("Voz natural ativada.")
        else:
            self.btn_voz.config(text="🔇 Voz: OFF", fg=MUTED)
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
        self.root.after(0, lambda: self.btn_mic.config(text="🔴 Ouvindo...", bg=DANGER))
        self.atualizar_status("● Ouvindo seu microfone...", "#A78BFA")

        def _ouvir():
            recognizer = sr.Recognizer()
            try:
                with sr.Microphone() as source:
                    recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    audio = recognizer.listen(source, timeout=6, phrase_time_limit=12)
                self.atualizar_status("● Convertendo voz em texto...", SKY)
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
                self.atualizar_status("● Online e pronto", SUCCESS)

        threading.Thread(target=_ouvir, daemon=True).start()

    def registrar_falha(self):
        relato = self.entry_falha.get().strip()
        if not relato:
            return
        self.entry_falha.delete(0, tk.END)
        mensagem_falha = f"[NÃO FUNCIONOU]: {relato}"
        self.historico.append({"role": "user", "content": mensagem_falha})
        self.salvar_memoria_json()
        self.escrever_chat(f"\n⚠️ {mensagem_falha}\n", "aviso")
        self.atualizar_status("● Falha salva no histórico", WARNING)

    def verificar_dependencias(self):
        if not OPENAI_DISPONIVEL:
            self.escrever_chat("❌ Biblioteca 'openai' não instalada.\n", "erro")
            self.atualizar_status("● Erro de biblioteca", DANGER)
        elif not self.client:
            self.escrever_chat("⚠️ Chave Groq não configurada. Clique em '🔑 Chave Groq' no topo (comandos locais ainda funcionam).\n" + "─" * 56 + "\n", "aviso")
        else:
            self.escrever_chat("GART pronto! Use o Estúdio na barra lateral ou peça slides, PDFs, Word e planilhas no chat.\n" + "─" * 56 + "\n", "sucesso")

    def escrever_chat(self, texto, tag="normal"):
        def _append():
            self.chat_box.config(state=tk.NORMAL)
            self.chat_box.insert(tk.END, texto, tag)
            self.chat_box.see(tk.END)
            self.chat_box.config(state=tk.DISABLED)
        self.root.after(0, _append)

    def atualizar_status(self, texto, cor=SUCCESS):
        self.root.after(0, lambda: self.lbl_status.config(text=texto, fg=cor))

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

    def processar_comando(self, comando):
        comando = self.normalizar_comando_automacao(comando)

        if comando.lower() in ["sair", "exit"]:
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
            self.atualizar_status("● Executando automação...", WARNING)
            sub_comando = comando.replace("@computador", "").strip()
            sub_lower = sub_comando.lower()
            pasta_atual = self.diretorio_app
            pasta_usuario = os.path.expanduser("~")

            # 1. GERAR DOCUMENTOS (PPTX, PDF, DOCX, XLSX, CSV, HTML, MD)
            fmt_doc = self._detectar_formato_documento(sub_lower)
            if fmt_doc and any(v in sub_lower for v in ("cri", "ger", "faz", "faç", "mont", "nov")):
                if not self.client:
                    self.escrever_chat("❌ Configure a chave Groq para gerar documentos com IA.\n", "erro")
                    self.atualizar_status("● Online e pronto", SUCCESS)
                    return
                self.atualizar_status(f"● Gerando {fmt_doc.upper()} com IA...", SKY)
                try:
                    msgs = prompt_estruturado_para_formato(fmt_doc, sub_comando, "", "Padrão")
                    resp = self.client.chat.completions.create(model=self.MODELO, messages=msgs, temperature=0.4)
                    conteudo = resp.choices[0].message.content or ""
                    caminho = gerar_documento(fmt_doc, sub_comando[:60], conteudo)
                    self.escrever_chat(f"✅ Arquivo {fmt_doc.upper()} criado em: {caminho}\n", "sucesso")
                    self.falar_texto(f"Arquivo {fmt_doc} criado com sucesso.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao gerar {fmt_doc.upper()}: {e}\n", "erro")
                self.atualizar_status("● Online e pronto", SUCCESS)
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
                self.atualizar_status("● Online e pronto", SUCCESS)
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
                self.atualizar_status("● Online e pronto", SUCCESS)
                return

            # 4. EXCLUIR
            if sub_lower.startswith(("excluir", "apagar", "deletar", "remova", "remover")):
                alvo = None
                for p in sub_comando.split():
                    cand = p.strip(" .,'\"`")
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
                self.atualizar_status("● Online e pronto", SUCCESS)
                return

            # 5. MOVER
            if "mover" in sub_lower or "mova" in sub_lower:
                if "para" in sub_lower:
                    partes = sub_lower.split("para")
                    destino_termo = partes[1].strip(" .,'\"`").lower()
                    origem_path = None
                    for p in partes[0].split():
                        cand = p.strip(" .,'\"`")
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
                self.atualizar_status("● Online e pronto", SUCCESS)
                return

            # 6. LER
            if sub_lower.startswith(("leia", "ler", "conteúdo", "o que tem")):
                arquivo_alvo = None
                for p in sub_comando.split():
                    cand = p.strip(" .,'\"`")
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
                self.atualizar_status("● Online e pronto", SUCCESS)
                return

            # 7. MODIFICAR CÓDIGO
            arquivo_alvo = None
            for p in sub_comando.split():
                cand = p.strip(" .,'\"`")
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
                    self.atualizar_status("● Online e pronto", SUCCESS)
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
            self.atualizar_status("● Online e pronto", SUCCESS)
            return

        # CONVERSA GERAL
        if not OPENAI_DISPONIVEL or not self.client:
            self.escrever_chat("❌ Configure a chave Groq no topo para conversar com a IA.\n", "erro")
            return

        self.atualizar_status("● GART está pensando...", SKY)
        self.historico.append({"role": "user", "content": comando})
        self.salvar_memoria_json()

        for _ in range(3):
            try:
                resp = self.client.chat.completions.create(model=self.MODELO, messages=self.historico, temperature=0.6)
                ultima_resposta = resp.choices[0].message.content or ""
                self.historico.append({"role": "assistant", "content": ultima_resposta})
                self.salvar_memoria_json()
                self.escrever_chat("GART:\n", "gart")
                self.escrever_chat(f"{ultima_resposta}\n", "normal")
                self.falar_texto(ultima_resposta)
                break
            except Exception as e:
                if "429" in str(e):
                    self.atualizar_status("● Limite atingido, aguardando 5s...", WARNING)
                    time.sleep(5)
                else:
                    self.escrever_chat(f"❌ Erro na IA: {e}\n", "erro")
                    break
        self.atualizar_status("● Online e pronto", SUCCESS)


if __name__ == "__main__":
    root = tk.Tk()
    app = GartApp(root)
    root.mainloop()
