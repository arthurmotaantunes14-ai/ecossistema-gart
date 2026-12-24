"""Login Google OAuth 2.0 (PKCE + seletor de conta) vinculado ao Firebase Auth (gart-afa3e)."""

import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser


class GartGoogleFirebaseAuth:
    """
    Gerencia autenticação Google OAuth no Windows usando fluxo loopback com PKCE
    e prompt=select_account (permite escolher qualquer conta Google), trocando o
    id_token Google diretamente com o Firebase Auth (signInWithIdp) ou vinculando
    a conta Google a uma conta Firebase e-mail/senha existente.
    Também renova o idToken automaticamente via refreshToken para manter a
    sincronização em tempo real ativa.
    """

    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.config_path = os.path.join(base_dir, ".gart_auth_config.json")
        self.session_path = os.path.join(base_dir, ".gart_firebase_session.json")
        self.config = self._load_json(self.config_path, {
            "firebase_api_key": "",
            "firebase_project_id": "gart-afa3e",
            "google_client_id": "",
            "google_client_secret": "",
            "theme_mode": "auto",
            "sync_enabled": True,
        })
        self.session = self._load_json(self.session_path, {})

    def _load_json(self, path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                merged = dict(default)
                merged.update(data)
                return merged
            return dict(default)
        except Exception:
            return dict(default)

    def _save_json(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def save_config(self, firebase_api_key, google_client_id, google_client_secret="", project_id=None):
        self.config["firebase_api_key"] = firebase_api_key.strip()
        self.config["google_client_id"] = google_client_id.strip()
        self.config["google_client_secret"] = google_client_secret.strip()
        if project_id is not None:
            self.config["firebase_project_id"] = project_id.strip() or "gart-afa3e"
        self._save_json(self.config_path, self.config)

    def set_theme_mode(self, mode):
        if mode in ("auto", "light", "dark"):
            self.config["theme_mode"] = mode
            self._save_json(self.config_path, self.config)

    def theme_mode(self):
        return self.config.get("theme_mode", "auto")

    def set_sync_enabled(self, enabled):
        self.config["sync_enabled"] = bool(enabled)
        self._save_json(self.config_path, self.config)

    def sync_enabled(self):
        return bool(self.config.get("sync_enabled", True))

    def project_id(self):
        return self.config.get("firebase_project_id", "gart-afa3e") or "gart-afa3e"

    def is_configured(self):
        return bool(self.config.get("firebase_api_key") and self.config.get("google_client_id"))

    def current_user(self):
        return self.session if self.session.get("localId") else None

    def sign_out(self):
        self.session = {}
        if os.path.exists(self.session_path):
            try:
                os.remove(self.session_path)
            except OSError:
                pass

    def ensure_valid_token(self):
        """Retorna um idToken válido do Firebase, renovando via refreshToken se necessário."""
        if not self.session.get("localId"):
            return None
        expires_at = float(self.session.get("expiresAt", 0))
        if self.session.get("idToken") and time.time() < expires_at - 120:
            return self.session["idToken"]

        refresh_token = self.session.get("refreshToken", "").strip()
        api_key = self.config.get("firebase_api_key", "").strip()
        if not refresh_token or not api_key:
            return self.session.get("idToken")

        url = f"https://securetoken.googleapis.com/v1/token?key={urllib.parse.quote(api_key)}"
        data = urllib.parse.urlencode({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            self.session["idToken"] = res.get("id_token", self.session.get("idToken", ""))
            self.session["refreshToken"] = res.get("refresh_token", refresh_token)
            self.session["expiresAt"] = time.time() + int(res.get("expires_in", 3600))
            self._save_json(self.session_path, self.session)
            return self.session["idToken"]
        except Exception:
            return self.session.get("idToken")

    def _post_json(self, url, payload, headers=None):
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                msg = json.loads(raw).get("error", {}).get("message", raw)
            except Exception:
                msg = raw
            raise RuntimeError(f"Erro Firebase/OAuth ({e.code}): {msg}") from e

    def sign_in_email_password(self, email, password, create=False):
        api_key = self.config.get("firebase_api_key", "").strip()
        if not api_key:
            raise RuntimeError("Informe a Firebase Web API Key antes de entrar.")
        endpoint = "accounts:signUp" if create else "accounts:signInWithPassword"
        url = f"https://identitytoolkit.googleapis.com/v1/{endpoint}?key={urllib.parse.quote(api_key)}"
        res = self._post_json(url, {
            "email": email.strip(),
            "password": password,
            "returnSecureToken": True,
        })
        self.session = {
            "localId": res.get("localId", ""),
            "email": res.get("email", email.strip()),
            "displayName": res.get("displayName", ""),
            "idToken": res.get("idToken", ""),
            "refreshToken": res.get("refreshToken", ""),
            "expiresAt": time.time() + int(res.get("expiresIn", 3600)),
            "providers": ["password"],
        }
        self._save_json(self.session_path, self.session)
        return self.session

    def sign_in_or_link_google(self, link_to_current=False, timeout_sec=180):
        """
        Abre o navegador padrão com o seletor de contas Google (prompt=select_account)
        e vincula ou autentica no Firebase Auth do projeto gart-afa3e.
        """
        api_key = self.config.get("firebase_api_key", "").strip()
        client_id = self.config.get("google_client_id", "").strip()
        client_secret = self.config.get("google_client_secret", "").strip()
        if not api_key or not client_id:
            raise RuntimeError(
                "Configure a Firebase Web API Key e o Google OAuth Client ID (tipo Desktop App) antes de continuar."
            )

        code_verifier = secrets.token_urlsafe(64)
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        state = secrets.token_urlsafe(16)
        result = {"code": None, "error": None}
        done = threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                params = urllib.parse.parse_qs(parsed.query)
                if params.get("state", [""])[0] != state:
                    result["error"] = "Estado OAuth inválido."
                elif "error" in params:
                    result["error"] = params["error"][0]
                else:
                    result["code"] = params.get("code", [None])[0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                msg = (
                    "<h2>Conta Google conectada ao GART!</h2><p>Você já pode fechar esta aba e voltar ao app.</p>"
                    if result["code"]
                    else f"<h2>Falha no login Google</h2><p>{result['error']}</p>"
                )
                self.wfile.write(
                    f"<html><body style='font-family:Segoe UI;text-align:center;padding:40px'>{msg}</body></html>".encode("utf-8")
                )
                done.set()

            def log_message(self, format, *args):
                return

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        redirect_uri = f"http://127.0.0.1:{port}/callback"

        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        try:
            auth_params = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "state": state,
                "prompt": "select_account",
                "access_type": "offline",
            }
            auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(auth_params)
            webbrowser.open(auth_url)

            if not done.wait(timeout=timeout_sec):
                raise RuntimeError("Tempo esgotado aguardando a escolha da conta Google no navegador.")
            if result["error"]:
                raise RuntimeError(f"Login Google cancelado ou recusado: {result['error']}")
            if not result["code"]:
                raise RuntimeError("O Google não retornou o código de autorização.")
        finally:
            server.shutdown()
            server.server_close()

        token_data = {
            "client_id": client_id,
            "code": result["code"],
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        if client_secret:
            token_data["client_secret"] = client_secret

        tok_req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=urllib.parse.urlencode(token_data).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(tok_req, timeout=25) as resp:
                tokens = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Erro ao obter token do Google ({e.code}): {raw}") from e

        google_id_token = tokens.get("id_token")
        if not google_id_token:
            raise RuntimeError("O Google não retornou id_token. Confira os escopos OAuth.")

        fb_url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key={urllib.parse.quote(api_key)}"
        payload = {
            "postBody": f"id_token={urllib.parse.quote(google_id_token)}&providerId=google.com",
            "requestUri": "http://localhost",
            "returnIdpCredential": True,
            "returnSecureToken": True,
        }
        if link_to_current and self.ensure_valid_token():
            payload["idToken"] = self.ensure_valid_token()

        fb_res = self._post_json(fb_url, payload)
        providers = set(self.session.get("providers", [])) if link_to_current else set()
        providers.add("google.com")
        self.session = {
            "localId": fb_res.get("localId", ""),
            "email": fb_res.get("email", ""),
            "displayName": fb_res.get("displayName", ""),
            "photoUrl": fb_res.get("photoUrl", ""),
            "idToken": fb_res.get("idToken", ""),
            "refreshToken": fb_res.get("refreshToken", ""),
            "expiresAt": time.time() + int(fb_res.get("expiresIn", 3600)),
            "providers": sorted(providers),
        }
        self._save_json(self.session_path, self.session)
        return self.session
