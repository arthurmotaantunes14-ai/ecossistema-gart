import os
import json
import shutil
import time
import asyncio
import tempfile
import threading
import subprocess
import tkinter as tk
from tkinter import scrolledtext, simpledialog
from gart_calendar import GartCalendar

# Tenta carregar a biblioteca da OpenAI
try:
    from openai import OpenAI
    OPENAI_DISPONIVEL = True
except ImportError:
    OPENAI_DISPONIVEL = False

# Tenta carregar o gerador de slides (.pptx)
try:
    from pptx import Presentation
    SLIDES_DISPONIVEL = True
except ImportError:
    SLIDES_DISPONIVEL = False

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


class GartApp:
    def __init__(self, root):
        self.root = root
        self.root.title("G.A.R.T. - Assistente Autônomo")
        self.root.geometry("940x680")
        self.root.configure(bg="#121214")

        # Configurações da API
        self.API_KEY = GROQ_API_KEY or simpledialog.askstring(
            "GART — chave da Groq",
            "Digite sua chave da Groq. Ela ficará apenas na memória desta sessão:",
            show="*",
            parent=self.root,
        ) or ""
        self.MODELO = "openai/gpt-oss-20b"
        self.client = None

        if OPENAI_DISPONIVEL and self.API_KEY and self.API_KEY != "SUA_CHAVE_GROQ_AQUI":
            self.client = OpenAI(
                base_url="https://api.groq.com/openai/v1",
                api_key=self.API_KEY
            )

        self.prompt_sistema = (
            "Você é o GART, um engenheiro de software autônomo sênior especialista em "
            "Python, HTML, CSS e JavaScript. Você executa ordens técnicas com precisão "
            "absoluta em qualquer arquivo do sistema. Responda de forma clara e direta."
        )

        # Arquivo JSON oculto para guardar todas as conversas entre sessões
        self.pasta_base = os.path.dirname(os.path.abspath(__file__))
        self.agenda = GartCalendar(self.root, self.pasta_base)
        self.arquivo_memoria_json = os.path.join(self.pasta_base, ".gart_memoria.json")
        self.historico = self.carregar_memoria_json()

        # Controle de voz: começa DESLIGADA por padrão (você ainda pode falar no microfone!)
        self.voz_ativa = False
        self.ouvindo = False
        self.voz_neural_nome = "pt-BR-AntonioNeural"

        if VOZ_NEURAL_DISPONIVEL:
            try:
                pygame.mixer.init()
            except Exception:
                pass

        self.montar_interface()
        self.verificar_dependencias()
        self.restaurar_conversa_na_tela()

    def carregar_memoria_json(self):
        """Carrega o histórico salvo no arquivo JSON oculto."""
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
        """Salva toda a conversa no arquivo JSON oculto (e oculta o arquivo no Windows)."""
        try:
            with open(self.arquivo_memoria_json, "w", encoding="utf-8") as f:
                json.dump(self.historico, f, ensure_ascii=False, indent=2)

            if os.name == "nt" and os.path.exists(self.arquivo_memoria_json):
                subprocess.run(
                    ["attrib", "+h", self.arquivo_memoria_json],
                    creationflags=0x08000000,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
        except Exception:
            pass

    def restaurar_conversa_na_tela(self):
        """Mostra na tela as mensagens anteriores salvas no JSON ao abrir o GART."""
        mensagens_anteriores = self.historico[1:]
        if not mensagens_anteriores:
            return

        self.escrever_chat("💾 Memória JSON carregada — retomando conversa anterior:\n\n", "aviso")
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
        """Entende pedidos de automação mesmo sem o usuário falar ou digitar '@computador'."""
        limpo = texto.strip()
        baixo = limpo.lower()

        if baixo.startswith("@computador"):
            return limpo

        gatilhos_automacao = (
            "criar pasta", "crie uma pasta", "crie pasta", "nova pasta",
            "criar arquivo", "crie um arquivo", "crie arquivo", "novo arquivo",
            "excluir ", "apagar ", "deletar ", "remover ", "remova ",
            "mover ", "mova ",
            "leia ", "ler ", "o que tem no arquivo", "o que tem na pasta",
            "criar slides", "gerar slides", "fazer slides", "criar apresentação", "gerar apresentação",
            "altere o arquivo", "modifique o arquivo", "mude o arquivo", "edite o arquivo"
        )

        if any(baixo.startswith(g) or f" {g}" in f" {baixo}" for g in gatilhos_automacao):
            return f"@computador {limpo}"

        return limpo

    def montar_interface(self):
        # --- BARRA LATERAL (ATALHOS) ---
        sidebar = tk.Frame(self.root, bg="#18181b", width=220)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        lbl_logo = tk.Label(
            sidebar, text="⚡ G.A.R.T.", font=("Segoe UI", 18, "bold"),
            bg="#18181b", fg="#00e5ff", pady=20
        )
        lbl_logo.pack()

        lbl_sub = tk.Label(
            sidebar, text="ATALHOS RÁPIDOS", font=("Segoe UI", 9, "bold"),
            bg="#18181b", fg="#71717a", pady=5
        )
        lbl_sub.pack(fill=tk.X, padx=15, anchor="w")

        atalhos = [
            ("📁 Criar Pasta", "@computador criar pasta "),
            ("📄 Criar Arquivo", "@computador criar arquivo "),
            ("📖 Ler Arquivo", "@computador leia "),
            ("📦 Mover Item", "@computador mover [item] para "),
            ("🗑️ Excluir Item", "@computador excluir "),
            ("📊 Gerar Slides", "@computador criar slides sobre "),
            ("🛠️ Alterar Código", "@computador altere o arquivo "),
            ("📜 Ver Histórico", "historico"),
            ("📅 Agenda", "CALENDARIO"),
            ("🧹 Limpar Tela", "LIMPAR_TELA")
        ]

        for texto, cmd in atalhos:
            btn = tk.Button(
                sidebar, text=texto, font=("Segoe UI", 10),
                bg="#27272a", fg="#e4e4e7", activebackground="#3f3f46",
                activeforeground="#ffffff", relief=tk.FLAT, anchor="w",
                padx=15, pady=8, cursor="hand2",
                command=lambda c=cmd: self.usar_atalho(c)
            )
            btn.pack(fill=tk.X, padx=12, pady=4)

        # --- ÁREA PRINCIPAL (CHAT + CAIXA DE FALHA + INPUT) ---
        main_area = tk.Frame(self.root, bg="#121214")
        main_area.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Barra de Status Superior + Botão de Voz do GART
        top_bar = tk.Frame(main_area, bg="#18181b", height=44)
        top_bar.pack(fill=tk.X)

        self.lbl_status = tk.Label(
            top_bar, text="● Online e pronto", font=("Segoe UI", 10),
            bg="#18181b", fg="#22c55e", padx=15, pady=8
        )
        self.lbl_status.pack(side=tk.LEFT)

        self.btn_voz = tk.Button(
            top_bar, text="🔇 Voz: OFF", font=("Segoe UI", 9, "bold"),
            bg="#27272a", fg="#a1a1aa", activebackground="#3f3f46",
            activeforeground="#ffffff", relief=tk.FLAT, padx=12, pady=5,
            cursor="hand2", command=self.alternar_voz
        )
        self.btn_voz.pack(side=tk.RIGHT, padx=12, pady=6)

        # Área de Texto do Chat
        self.chat_box = scrolledtext.ScrolledText(
            main_area, wrap=tk.WORD, font=("Consolas", 11),
            bg="#121214", fg="#e4e4e7", insertbackground="white",
            relief=tk.FLAT, padx=15, pady=15, state=tk.DISABLED
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 6))

        # Tags de cores para o chat
        self.chat_box.tag_config("user", foreground="#38bdf8", font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("gart", foreground="#a855f7", font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("sucesso", foreground="#22c55e")
        self.chat_box.tag_config("erro", foreground="#ef4444")
        self.chat_box.tag_config("aviso", foreground="#eab308")
        self.chat_box.tag_config("normal", foreground="#e4e4e7")

        # --- CAIXA DEDICADA: O QUE NÃO FUNCIONOU ---
        falha_frame = tk.Frame(
            main_area, bg="#1c1917", pady=8, padx=10,
            highlightbackground="#78350f", highlightthickness=1
        )
        falha_frame.pack(fill=tk.X, padx=10, pady=(0, 6))

        lbl_falha = tk.Label(
            falha_frame, text="⚠️ Não funcionou:", font=("Segoe UI", 9, "bold"),
            bg="#1c1917", fg="#fbbf24"
        )
        lbl_falha.pack(side=tk.LEFT, padx=(4, 8))

        self.entry_falha = tk.Entry(
            falha_frame, font=("Segoe UI", 10), bg="#292524", fg="#fde68a",
            insertbackground="#fbbf24", relief=tk.FLAT
        )
        self.entry_falha.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
        self.entry_falha.bind("<Return>", lambda event: self.registrar_falha())

        self.btn_falha = tk.Button(
            falha_frame, text="Registrar", font=("Segoe UI", 9, "bold"),
            bg="#d97706", fg="#09090b", activebackground="#b45309",
            relief=tk.FLAT, padx=14, pady=6, cursor="hand2",
            command=self.registrar_falha
        )
        self.btn_falha.pack(side=tk.RIGHT)

        # --- ÁREA DE DIGITAÇÃO E VOZ INFERIOR ---
        input_frame = tk.Frame(main_area, bg="#18181b", pady=10, padx=10)
        input_frame.pack(fill=tk.X)

        self.btn_mic = tk.Button(
            input_frame, text="🎙️ Falar", font=("Segoe UI", 10, "bold"),
            bg="#a855f7", fg="#ffffff", activebackground="#9333ea",
            activeforeground="#ffffff", relief=tk.FLAT, padx=14, pady=8,
            cursor="hand2", command=self.iniciar_escuta_voz
        )
        self.btn_mic.pack(side=tk.LEFT, padx=(0, 8))

        self.entry_comando = tk.Entry(
            input_frame, font=("Segoe UI", 11), bg="#27272a", fg="#ffffff",
            insertbackground="white", relief=tk.FLAT
        )
        self.entry_comando.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 10))
        self.entry_comando.bind("<Return>", lambda event: self.enviar_comando())

        self.btn_enviar = tk.Button(
            input_frame, text="Enviar ➤", font=("Segoe UI", 10, "bold"),
            bg="#00e5ff", fg="#09090b", activebackground="#0284c7",
            relief=tk.FLAT, padx=20, pady=8, cursor="hand2",
            command=self.enviar_comando
        )
        self.btn_enviar.pack(side=tk.RIGHT)

    def alternar_voz(self):
        if not VOZ_SAIDA_DISPONIVEL:
            self.escrever_chat("⚠️ Instale 'edge-tts pygame' (voz natural) ou 'pyttsx3' no CMD.\n", "aviso")
            return
        self.voz_ativa = not self.voz_ativa
        if self.voz_ativa:
            self.btn_voz.config(text="🔊 Voz: ON", fg="#22c55e")
            self.falar_texto("Voz natural ativada.")
        else:
            self.btn_voz.config(text="🔇 Voz: OFF", fg="#a1a1aa")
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
            # 1. Tenta voz neural natural (edge-tts + pygame)
            if VOZ_NEURAL_DISPONIVEL:
                temp_mp3 = None
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
                        temp_mp3 = tmp.name

                    async def _gerar_audio():
                        comunicador = edge_tts.Communicate(
                            texto_limpo,
                            self.voz_neural_nome,
                            rate="+8%"
                        )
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

            # 2. Fallback offline (pyttsx3)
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
            self.escrever_chat(
                "⚠️ Para falar pelo microfone, instale SpeechRecognition e PyAudio no CMD:\n"
                "pip install SpeechRecognition pyaudio\n",
                "aviso"
            )
            return

        if self.ouvindo:
            return

        self.ouvindo = True
        self.root.after(0, lambda: self.btn_mic.config(text="🔴 Ouvindo...", bg="#ef4444"))
        self.atualizar_status("● Ouvindo seu microfone...", "#a855f7")

        def _ouvir():
            recognizer = sr.Recognizer()
            try:
                with sr.Microphone() as source:
                    recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    audio = recognizer.listen(source, timeout=6, phrase_time_limit=12)

                self.atualizar_status("● Convertendo voz em texto...", "#38bdf8")
                frase = recognizer.recognize_google(audio, language="pt-BR").strip()

                frase_limpa = frase
                for prefixo in ["gart,", "garti,", "gartie,", "gart ", "garti "]:
                    if frase_limpa.lower().startswith(prefixo):
                        frase_limpa = frase_limpa[len(prefixo):].strip()
                        break

                if not frase_limpa:
                    frase_limpa = frase

                self.escrever_chat("\n🎙️ Você (voz): ", "user")
                self.escrever_chat(f"{frase}\n", "normal")
                self.processar_comando(frase_limpa)

            except sr.WaitTimeoutError:
                self.escrever_chat("⚠️ Não ouvi nada. Tente clicar em '🎙️ Falar' novamente.\n", "aviso")
            except sr.UnknownValueError:
                self.escrever_chat("⚠️ Não consegui entender o que você falou.\n", "aviso")
            except Exception as e:
                self.escrever_chat(f"❌ Erro no microfone: {e}\n", "erro")
            finally:
                self.ouvindo = False
                self.root.after(0, lambda: self.btn_mic.config(text="🎙️ Falar", bg="#a855f7"))
                self.atualizar_status("● Online e pronto", "#22c55e")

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
        self.atualizar_status("● Falha salva no JSON", "#eab308")

    def verificar_dependencias(self):
        if not OPENAI_DISPONIVEL:
            self.escrever_chat("❌ ERRO CRÍTICO: A biblioteca 'openai' não está instalada.\nAbra o terminal e digite: pip install openai\n\n", "erro")
            self.atualizar_status("● Erro de biblioteca", "#ef4444")
        elif not self.client:
            self.escrever_chat("⚠️ Chave da API não configurada em GROQ_API_KEY (comandos locais ainda funcionam).\n" + "-" * 50 + "\n", "aviso")
        else:
            self.escrever_chat("GART Iniciado (Microfone pronto | Voz silenciada por padrão).\n" + "-" * 50 + "\n", "sucesso")

    def escrever_chat(self, texto, tag="normal"):
        def _append():
            self.chat_box.config(state=tk.NORMAL)
            self.chat_box.insert(tk.END, texto, tag)
            self.chat_box.see(tk.END)
            self.chat_box.config(state=tk.DISABLED)
        self.root.after(0, _append)

    def atualizar_status(self, texto, cor="#22c55e"):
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
        diretorio_atual = os.path.dirname(os.path.abspath(__file__))

        if os.path.exists(nome_alvo_limpo):
            return os.path.abspath(nome_alvo_limpo)

        for raiz, dirs, arquivos in os.walk(diretorio_atual):
            for d in dirs:
                if nome_alvo_limpo in d.lower():
                    return os.path.abspath(os.path.join(raiz, d))
            for a in arquivos:
                if nome_alvo_limpo in a.lower():
                    return os.path.abspath(os.path.join(raiz, a))
        return None

    def processar_comando(self, comando):
        comando = self.normalizar_comando_automacao(comando)

        if comando.lower() in ["sair", "exit"]:
            self.salvar_memoria_json()
            self.falar_texto("Desligando o GART. Até logo!")
            self.escrever_chat("Desligando o GART. Até logo!\n", "aviso")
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

        # =====================================================================
        # COMANDO AUTÔNOMO @COMPUTADOR
        # =====================================================================
        if comando.lower().startswith("@computador"):
            self.atualizar_status("● Executando automação...", "#eab308")
            sub_comando = comando.replace("@computador", "").strip()
            sub_lower = sub_comando.lower()

            pasta_atual_script = os.path.dirname(os.path.abspath(__file__))
            pasta_usuario = os.path.expanduser("~")

            # 1. CRIAR PASTA
            if "pasta" in sub_lower and ("criar" in sub_lower or "crie" in sub_lower or "nova" in sub_lower):
                nome_pasta = ""
                for termo in ["criar pasta", "nova pasta", "crie uma pasta", "crie pasta"]:
                    if termo in sub_lower:
                        idx = sub_lower.find(termo) + len(termo)
                        nome_pasta = sub_comando[idx:].strip()
                        break

                if not nome_pasta:
                    for p in sub_comando.split():
                        cand = p.strip(" .,'\"`")
                        if len(cand) > 1 and cand.lower() not in ["computador", "criar", "crie", "nova", "pasta", "uma", "um"]:
                            nome_pasta = cand
                            break

                if not nome_pasta:
                    nome_pasta = "nova_pasta"

                for prepo in ["um", "uma", "de", "do", "da"]:
                    if nome_pasta.lower().startswith(prepo + " "):
                        nome_pasta = nome_pasta[len(prepo) + 1:].strip()

                caminho_pasta = os.path.join(pasta_atual_script, nome_pasta)
                try:
                    os.makedirs(caminho_pasta, exist_ok=True)
                    self.escrever_chat(f"✅ SUCESSO! Pasta criada em: {caminho_pasta}\n", "sucesso")
                    self.falar_texto(f"Pasta {nome_pasta} criada.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao criar pasta: {e}\n", "erro")
                self.atualizar_status("● Online e pronto", "#22c55e")
                return

            # 2. CRIAR ARQUIVO
            if sub_lower.startswith(("criar", "crie", "novo")) and "pasta" not in sub_lower and not any(k in sub_lower for k in ["slide", "apresentação", "apresentacao", "pptx"]):
                trecho_alvo = sub_comando
                for termo in ["criar arquivo", "crie um arquivo", "crie arquivo", "criar", "crie", "novo arquivo", "novo"]:
                    if termo in sub_lower:
                        idx = sub_lower.find(termo) + len(termo)
                        trecho_alvo = sub_comando[idx:].strip()
                        break

                palavras_trecho = trecho_alvo.split()
                nome_limpo_partes = []
                ignorando = True
                for p in palavras_trecho:
                    p_low = p.strip(" .,'\"`").lower()
                    if ignorando and p_low in ["um", "uma", "o", "a", "de", "do", "da"]:
                        continue
                    ignorando = False
                    if p_low in ["na", "no", "em", "para"]:
                        break
                    nome_limpo_partes.append(p.strip(" .,'\"`"))

                nome_arquivo = " ".join(nome_limpo_partes)

                if not nome_arquivo or len(nome_arquivo) < 2 or nome_arquivo.lower() in ["arquivo", "txt"]:
                    for palavra in sub_comando.split():
                        cand = palavra.strip(" .,'\"`")
                        if "." in cand or len(cand) > 3:
                            if cand.lower() not in ["computador", "criar", "crie", "arquivo", "novo", "na", "pasta", "downloads", "um", "uma"]:
                                nome_arquivo = cand
                                break

                if not nome_arquivo or nome_arquivo.lower() in ["arquivo", "txt"]:
                    nome_arquivo = "novo_arquivo.txt"

                pasta_destino = pasta_atual_script
                if "downloads" in sub_lower:
                    pasta_destino = os.path.join(pasta_usuario, "Downloads")

                caminho_arquivo = os.path.join(pasta_destino, nome_arquivo)

                try:
                    os.makedirs(os.path.dirname(caminho_arquivo), exist_ok=True)
                    with open(caminho_arquivo, "w", encoding="utf-8") as f:
                        f.write("")
                    self.escrever_chat(f"✅ SUCESSO! Arquivo criado em: {caminho_arquivo}\n", "sucesso")
                    self.falar_texto(f"Arquivo {nome_arquivo} criado.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao criar arquivo: {e}\n", "erro")
                self.atualizar_status("● Online e pronto", "#22c55e")
                return

            # 3. EXCLUIR PASTA OU ARQUIVO
            if sub_lower.startswith(("excluir", "apagar", "deletar", "remova", "remover")):
                palavras = sub_comando.split()
                alvo = ""
                for p in palavras:
                    cand = p.strip(" .,'\"`")
                    if len(cand) > 1 and cand.lower() not in ["excluir", "apagar", "deletar", "remova", "remover", "o", "a", "arquivo", "pasta"]:
                        alvo = self.buscar_caminho_global(cand)
                        if alvo:
                            break

                if alvo and os.path.exists(alvo):
                    if os.path.abspath(alvo) == os.path.abspath(__file__):
                        self.escrever_chat("❌ Operação negada: O GART não pode se auto-excluir por segurança!\n", "erro")
                        self.atualizar_status("● Online e pronto", "#22c55e")
                        return
                    try:
                        if os.path.isdir(alvo):
                            shutil.rmtree(alvo)
                        else:
                            os.remove(alvo)
                        self.escrever_chat("✅ Item excluído com sucesso do computador!\n", "sucesso")
                        self.falar_texto("Item excluído.")
                    except Exception as e:
                        self.escrever_chat(f"❌ Erro ao excluir: {e}\n", "erro")
                else:
                    self.escrever_chat("❌ Item não encontrado para exclusão.\n", "erro")
                self.atualizar_status("● Online e pronto", "#22c55e")
                return

            # 4. MOVER PASTA OU ARQUIVO
            if "mover" in sub_lower or "mova" in sub_lower:
                if "para" in sub_lower:
                    partes = sub_lower.split("para")
                    destino_termo = partes[1].strip(" .,'\"`").lower()
                    termo_origem = partes[0]

                    origem_path = None
                    for p in termo_origem.split():
                        cand = p.strip(" .,'\"`")
                        if len(cand) > 1 and cand.lower() not in ["mover", "mova", "o", "arquivo", "pasta"]:
                            encontrado = self.buscar_caminho_global(cand)
                            if encontrado:
                                origem_path = encontrado
                                break

                    pasta_destino = pasta_atual_script
                    if "downloads" in destino_termo:
                        pasta_destino = os.path.join(pasta_usuario, "Downloads")
                    elif os.path.exists(destino_termo):
                        pasta_destino = os.path.abspath(destino_termo)

                    if origem_path and os.path.exists(origem_path):
                        try:
                            os.makedirs(pasta_destino, exist_ok=True)
                            destino_final = os.path.join(pasta_destino, os.path.basename(origem_path))

                            if os.path.exists(destino_final):
                                if os.path.isdir(destino_final):
                                    shutil.rmtree(destino_final)
                                else:
                                    os.remove(destino_final)

                            shutil.move(origem_path, pasta_destino)
                            self.escrever_chat(f"✅ SUCESSO REAL! Movido para: {destino_final}\n", "sucesso")
                            self.falar_texto("Item movido com sucesso.")
                        except Exception as e:
                            self.escrever_chat(f"❌ Erro crítico ao mover: {e}\n", "erro")
                    else:
                        self.escrever_chat("❌ Não consegui achar o arquivo de origem no PC.\n", "erro")
                else:
                    self.escrever_chat("⚠️ Use o formato: @computador mover [item] para [destino]\n", "aviso")
                self.atualizar_status("● Online e pronto", "#22c55e")
                return

            # 5. LEITURA DE ARQUIVO GLOBAL
            if sub_lower.startswith(("leia", "ler", "conteúdo", "o que tem")):
                arquivo_alvo = None
                for p in sub_comando.split():
                    cand = p.strip(" .,'\"`")
                    if len(cand) > 1 and cand.lower() not in ["leia", "ler", "o", "que", "tem", "no", "arquivo", "conteudo"]:
                        encontrado = self.buscar_caminho_global(cand)
                        if encontrado and os.path.isfile(encontrado):
                            arquivo_alvo = encontrado
                            break

                if arquivo_alvo:
                    try:
                        with open(arquivo_alvo, "r", encoding="utf-8", errors="ignore") as f:
                            conteudo_lido = f.read()
                            self.escrever_chat(f"\n📄 --- CONTEÚDO DE '{os.path.basename(arquivo_alvo)}' ---\n", "aviso")
                            self.escrever_chat(conteudo_lido + "\n", "normal")
                            self.escrever_chat("-" * 50 + "\n", "aviso")
                            self.falar_texto(f"Conteúdo de {os.path.basename(arquivo_alvo)}: {conteudo_lido[:250]}")
                    except Exception as e:
                        self.escrever_chat(f"❌ Erro ao ler o arquivo: {e}\n", "erro")
                else:
                    self.escrever_chat("❌ Arquivo especificado não foi encontrado para leitura.\n", "erro")
                self.atualizar_status("● Online e pronto", "#22c55e")
                return

            # 6. GERAR SLIDES (.pptx)
            if any(k in sub_lower for k in ["slide", "apresentação", "apresentacao", "pptx"]):
                if not SLIDES_DISPONIVEL:
                    self.escrever_chat("⚠️ A biblioteca 'python-pptx' não está instalada. Execute 'pip install python-pptx' no terminal.\n", "aviso")
                    self.atualizar_status("● Online e pronto", "#22c55e")
                    return

                if not OPENAI_DISPONIVEL or not self.client:
                    self.escrever_chat("❌ Cliente da IA não inicializado para gerar slides.\n", "erro")
                    self.atualizar_status("● Online e pronto", "#22c55e")
                    return

                self.atualizar_status("● Gerando slides com IA...", "#38bdf8")
                prompt_slides = [
                    {
                        "role": "system",
                        "content": (
                            "Retorne slides separados por '---SLIDE---'. "
                            "Em cada slide, a primeira linha é o título e as 3 seguintes são tópicos curtos, sem markdown."
                        )
                    },
                    {"role": "user", "content": f"Tema: {sub_comando}"}
                ]
                try:
                    resp_s = self.client.chat.completions.create(model=self.MODELO, messages=prompt_slides, temperature=0.4)
                    conteudo_slides = resp_s.choices[0].message.content or ""

                    prs = Presentation()
                    slide = prs.slides.add_slide(prs.slide_layouts[0])
                    if slide.shapes.title:
                        slide.shapes.title.text = "G.A.R.T. Slides"
                    if len(slide.placeholders) > 1:
                        slide.placeholders[1].text = sub_comando.strip()

                    blocos = conteudo_slides.split("---SLIDE---")
                    if len(blocos) == 1:
                        blocos = conteudo_slides.split("\n\n")

                    for bloco in blocos:
                        linhas = [
                            l.strip().lstrip("#*-•0123456789. ").strip()
                            for l in bloco.splitlines()
                            if l.strip().lstrip("#*-•0123456789. ").strip()
                        ]
                        if linhas:
                            s = prs.slides.add_slide(prs.slide_layouts[1])
                            if s.shapes.title:
                                s.shapes.title.text = linhas[0][:120]
                            topicos = linhas[1:5]
                            if len(s.placeholders) > 1 and topicos:
                                s.placeholders[1].text = "\n".join([f"• {t}" for t in topicos])

                    caminho_ppt = os.path.join(pasta_atual_script, "apresentacao_gart.pptx")
                    prs.save(caminho_ppt)
                    self.escrever_chat(f"✅ Slides criados em: {caminho_ppt}\n", "sucesso")
                    self.falar_texto("Apresentação de slides criada com sucesso.")
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao gerar slides: {e}\n", "erro")
                self.atualizar_status("● Online e pronto", "#22c55e")
                return

            # 7. MODIFICAÇÃO UNIVERSAL DE CÓDIGO
            arquivo_alvo = None
            palavras_comando = sub_comando.split()
            for p in palavras_comando:
                cand = p.strip(" .,'\"`")
                if len(cand) > 2 and cand.lower() not in ["escreva", "modifique", "mude", "altere", "arquivo", "no", "final", "do", "para", "com", "melhore", "adicione", "crie"]:
                    encontrado = self.buscar_caminho_global(cand)
                    if encontrado and os.path.isfile(encontrado) and os.path.abspath(encontrado) != os.path.abspath(__file__):
                        arquivo_alvo = encontrado
                        break

            if not arquivo_alvo and ("gart" in sub_lower or "proprio" in sub_lower or "próprio" in sub_lower or "código" in sub_lower or "codigo" in sub_lower):
                arquivo_alvo = os.path.abspath(__file__)

            if arquivo_alvo and os.path.exists(arquivo_alvo):
                self.escrever_chat(f"📂 Alvo localizado para alteração: {os.path.basename(arquivo_alvo)}\n", "aviso")
                try:
                    with open(arquivo_alvo, "r", encoding="utf-8", errors="ignore") as f:
                        conteudo_atual = f.read()
                except Exception as e:
                    self.escrever_chat(f"❌ Erro ao ler arquivo: {e}\n", "erro")
                    self.atualizar_status("● Online e pronto", "#22c55e")
                    return

                prompt_alteracao = [
                    {
                        "role": "system",
                        "content": "Você é um engenheiro sênior especialista em Python, HTML, CSS e JavaScript. Receba o código atual e a ordem de alteração do usuário. Você DEVE retornar o código inteiro atualizado aplicando a alteração pedida. NUNCA apague funções existentes ou resuma o código. Retorne APENAS o código puro dentro de um bloco de markdown."
                    },
                    {
                        "role": "user",
                        "content": f"Ordem: {sub_comando}\n\nCódigo atual completo:\n{conteudo_atual}"
                    }
                ]

                sucesso_ia = False
                novo_conteudo = ""
                self.atualizar_status("● Reescrevendo código com segurança...", "#a855f7")

                for tentativa in range(3):
                    try:
                        resp = self.client.chat.completions.create(model=self.MODELO, messages=prompt_alteracao, temperature=0.1)
                        novo_conteudo = resp.choices[0].message.content

                        if "```" in novo_conteudo:
                            partes = novo_conteudo.split("```")
                            if len(partes) >= 2:
                                bloco = partes[1]
                                if bloco.startswith(("python", "html", "css", "javascript", "js")):
                                    bloco = "\n".join(bloco.split("\n")[1:])
                                novo_conteudo = bloco

                        if len(novo_conteudo) >= (len(conteudo_atual) * 0.75):
                            sucesso_ia = True
                            break
                        else:
                            time.sleep(1)
                    except Exception as e:
                        if "429" in str(e):
                            time.sleep(5)
                        else:
                            break

                if sucesso_ia and len(novo_conteudo) > 0:
                    try:
                        with open(arquivo_alvo, "w", encoding="utf-8") as f:
                            f.write(novo_conteudo.strip())
                        self.escrever_chat(f"✅ SUCESSO! O arquivo '{os.path.basename(arquivo_alvo)}' foi atualizado e salvo com segurança!\n", "sucesso")
                        self.falar_texto(f"Código do arquivo {os.path.basename(arquivo_alvo)} atualizado.")
                    except Exception as e:
                        self.escrever_chat(f"❌ Erro ao gravar no disco: {e}\n", "erro")
                else:
                    self.escrever_chat("⚠️ A IA tentou encurtar o código e a alteração foi bloqueada por segurança para não perder dados.\n", "aviso")
            else:
                self.escrever_chat("❌ Nenhum arquivo correspondente encontrado para alteração.\n", "erro")

            self.atualizar_status("● Online e pronto", "#22c55e")
            return

        # =====================================================================
        # DIÁLOGO GERAL DE PESQUISA E CONVERSA
        # =====================================================================
        if not OPENAI_DISPONIVEL or not self.client:
            self.escrever_chat("❌ Biblioteca OpenAI não disponível para conversar.\n", "erro")
            return

        self.atualizar_status("● GART está pensando...", "#38bdf8")
        self.historico.append({"role": "user", "content": comando})
        self.salvar_memoria_json()

        for tentativa in range(3):
            try:
                resp = self.client.chat.completions.create(model=self.MODELO, messages=self.historico, temperature=0.7)
                ultima_resposta = resp.choices[0].message.content
                self.historico.append({"role": "assistant", "content": ultima_resposta})
                self.salvar_memoria_json()

                self.escrever_chat("GART:\n", "gart")
                self.escrever_chat(f"{ultima_resposta}\n", "normal")
                self.falar_texto(ultima_resposta)
                break
            except Exception as e:
                if "429" in str(e):
                    self.atualizar_status("● Limite atingido, aguardando 5s...", "#eab308")
                    time.sleep(5)
                else:
                    self.escrever_chat(f"❌ Erro na comunicação com a IA: {e}\n", "erro")
                    break

        self.atualizar_status("● Online e pronto", "#22c55e")


if __name__ == "__main__":
    root = tk.Tk()
    app = GartApp(root)
    root.mainloop()


