# Conta Google (OAuth) + Firebase no GART

O GART agora permite **escolher qual conta Google usar** (OAuth com seletor de conta) e **vincular essa conta ao projeto Firebase `gart-afa3e`** tanto no Android quanto no Windows.

## 1. Ativar o provedor Google no Firebase Console

1. Acesse [Firebase Console](https://console.firebase.google.com/project/gart-afa3e/authentication/providers).
2. Abra **Authentication → Sign-in method → Google**.
3. Clique em **Ativar**, escolha o e-mail de suporte e salve.
4. Na mesma tela, expanda **Configuração SDK da Web** e copie o **ID do cliente da Web** (`...apps.googleusercontent.com`).

## 2. Configurar no Android (`app.gart.mobile`)

1. No Firebase Console → **Configurações do projeto → Seus apps**, adicione (ou selecione) o app Android com pacote `app.gart.mobile`.
2. Cadastre a impressão digital **SHA-1** do keystore usado para assinar o APK (para APK debug: `keytool -list -v -keystore ~/.android/debug.keystore -alias androiddebugkey -storepass android`).
3. Baixe o arquivo `google-services.json` e salve em `app/google-services.json`.
   - *Obs.:* não envie segredos Groq nesse arquivo; o `google-services.json` contém apenas configuração pública do cliente Firebase.
4. No app Android, abra a aba **Conta**:
   - **Entrar com Google (escolher conta)**: usa o Android Credential Manager para exibir o seletor nativo de contas Google do aparelho e autentica no Firebase. Se o Credential Manager/SHA-1 não estiver configurado, o app usa automaticamente o fluxo OAuth Web do Firebase com `prompt=select_account`.
   - **Vincular conta Google ao Firebase**: se você já entrou com e-mail/senha, vincula a conta Google ao **mesmo UID Firebase**, mantendo histórico e agenda unificados.
   - **Trocar conta Google**: limpa o estado da credencial lembrada e abre o seletor novamente.

## 3. Configurar no Windows (`desktop/GART.py`)

1. No [Google Cloud Console](https://console.cloud.google.com/apis/credentials?project=gart-afa3e), clique em **Criar credenciais → ID do cliente OAuth**.
2. Escolha o tipo **App para computador (Desktop app)**.
3. Copie o **Client ID** (e o **Client Secret**, se exigido pelo Google Cloud).
4. No Firebase Console → **Configurações do projeto → Geral**, copie a **Chave de API da Web** (`AIza...`).
5. No GART Windows, clique em **Conta Google / Firebase**, cole esses valores e clique em **Salvar configuração OAuth**.
   - As configurações e a sessão ficam apenas em `%APPDATA%\GART\` (`.gart_auth_config.json` e `.gart_firebase_session.json`), fora do repositório.
6. Clique em **Entrar / Trocar conta Google (OAuth)**: o navegador abrirá o seletor de contas Google (`prompt=select_account`) com proteção **PKCE** e conectará diretamente ao Firebase Auth do projeto `gart-afa3e`.
   - Se já estiver logado com e-mail/senha, clique em **Vincular Google à conta Firebase atual** para associar os dois provedores ao mesmo UID.

## 4. Segurança

- As regras do Firestore em `firestore.rules` já restringem leitura e escrita por `request.auth.uid`, funcionando de forma idêntica para E-mail/Senha, Google e contas vinculadas.
- A chave da Groq **nunca** é enviada ao Firebase nem incluída no repositório ou no APK.
