# Arquitetura do Ecossistema GART

- **Android (`app/`, Kotlin nativo):** APK compilado via GitHub Actions sem exigir Python no celular.
  - Chat usa o endpoint HTTPS da Groq (`openai/gpt-oss-20b` para texto/tool calling e `qwen/qwen3.8-27b` para imagens); a chave é cifrada via Android Keystore (`SecureStore.kt`) e nunca embutida no APK.
  - **Estúdio de Documentos (`DocumentGenerator.kt`):** gera arquivos reais no aparelho (PPTX widescreen 16:9, PDF A4, Word DOCX, planilha CSV UTF-8-BOM, slides HTML interativos, Markdown e TXT) via `FileProvider` e `MediaStore.Downloads` (`Downloads/GART`).
  - **Conta Google OAuth + Firebase (`GoogleFirebaseAuth.kt`):** seletor de contas Google via Android Credential Manager (com fallback Firebase `OAuthProvider` + `prompt=select_account`), vinculação/desvinculação ao UID Firebase e sincronização opcional via Firestore (`gart-afa3e`).
  - **Agenda:** armazenamento local, `AlarmManager`, notificações com vibração e reagendamento após reinício.
- **Desktop (`desktop/`, Python + Tkinter):** empacotado para Windows em `Gart.exe` via PyInstaller no GitHub Actions.
  - **Estúdio de Documentos (`gart_docs.py`):** gera PPTX moderno 16:9 (`python-pptx`), PDF (`reportlab`), Word DOCX (`python-docx`), Excel XLSX (`openpyxl`), CSV, slides HTML interativos, Markdown e TXT em `Downloads/GART`.
  - **Conta Google OAuth + Firebase (`gart_google_auth.py`):** fluxo OAuth 2.0 loopback com PKCE e `prompt=select_account` vinculado diretamente ao Firebase Auth REST API (`signInWithIdp`).
  - **Agenda:** janela local com lembretes enquanto o GART está aberto.
- **Automação CI:** GitHub Actions compila o APK Android e o `Gart.exe` para Windows automaticamente; não é um servidor sempre ativo.
