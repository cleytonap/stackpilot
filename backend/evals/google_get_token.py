#!/usr/bin/env python3
"""
google_get_token.py — Obtém tokens OAuth do Google para o Calendar.

Fluxo interativo:
  1. Lê GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET do .env
  2. Imprime a URL de autorização
  3. Usuário abre, faz login, é redirecionado para a URI de callback
  4. Usuário cola a URL de retorno aqui (ou apenas o código)
  5. Script troca o código por tokens
  6. Imprime a string JSON pronta para TEST_MASTER_KEY_GOOGLE_CALENDAR

Uso:
    cd stackpilot-b2c/backend
    venv/bin/python evals/google_get_token.py
"""

import json
import os
import sys
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

# --- Configurações do Google OAuth ---
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly"
]

def load_env_vars():
    """Simple parser for .env file if python-dotenv is not used."""
    env_vars = {}
    try:
        with open(".env", "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, value = line.split("=", 1)
                    env_vars[key.strip()] = value.strip().strip("'").strip('"')
    except FileNotFoundError:
        print("ERRO: Arquivo .env não encontrado na raiz do backend.", file=sys.stderr)
        sys.exit(1)
    return env_vars

def build_auth_url(client_id, redirect_uri):
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": "eval_seed"
    }
    return f"{AUTH_URL}?{urlencode(params)}"

def extract_code(callback_input):
    if "code=" in callback_input:
        parsed = urlparse(callback_input.strip())
        params = parse_qs(parsed.query)
        code = params.get("code", [None])[0]
    else:
        code = callback_input.strip()
    
    if not code:
        print("ERRO: Código não encontrado no input.", file=sys.stderr)
        sys.exit(1)
    return code

def exchange_code(code, client_id, client_secret, redirect_uri):
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
            },
        )
        if response.status_code != 200:
            print(f"ERRO na troca de código: HTTP {response.status_code}", file=sys.stderr)
            print(response.text[:500], file=sys.stderr)
            sys.exit(1)
        return response.json()

def main():
    print("=" * 60)
    print("Google Calendar — Obtenção de Token OAuth para Evals")
    print("=" * 60)

    env = load_env_vars()
    client_id = env.get("GOOGLE_CLIENT_ID")
    client_secret = env.get("GOOGLE_CLIENT_SECRET")
    redirect_uri = env.get("GOOGLE_REDIRECT_URI")

    if not all([client_id, client_secret, redirect_uri]):
        print("ERRO: Verifique se GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET e GOOGLE_REDIRECT_URI estão no .env", file=sys.stderr)
        sys.exit(1)

    auth_url = build_auth_url(client_id, redirect_uri)

    print("\n--- PASSO 1 ---")
    print("Abra esta URL no seu browser e autorize o acesso:\n")
    print(f"  {auth_url}\n")
    
    print("--- PASSO 2 ---")
    print(f"Após autorizar, você será redirecionado para:\n  {redirect_uri}?code=...")
    print("\n--- PASSO 3 ---")
    callback_input = input("Cole aqui a URL completa de retorno ou apenas o valor do 'code': ").strip()

    code = extract_code(callback_input)
    print(f"\nCódigo extraído: {code[:12]}...")
    print("Trocando por tokens...")

    tokens = exchange_code(code, client_id, client_secret, redirect_uri)

    expires_in = int(tokens.get("expires_in", 3600))
    token_data = {
        "access_token": tokens.get("access_token"),
        "refresh_token": tokens.get("refresh_token"),
        "token_type": tokens.get("token_type", "Bearer"),
        "expires_at": (datetime.utcnow() + timedelta(seconds=expires_in)).isoformat(),
        "scope": tokens.get("scope", "")
    }

    token_json = json.dumps(token_data)

    print("\n" + "=" * 60)
    print("Token obtido com sucesso!")
    print("=" * 60)
    print("\nPara configurar no seu .env, use o valor abaixo para TEST_MASTER_KEY_GOOGLE_CALENDAR:\n")
    print("-" * 60)
    print(token_json)
    print("-" * 60)
    print("\nAdicione esta linha ao seu arquivo backend/.env:")
    print(f"\nTEST_MASTER_KEY_GOOGLE_CALENDAR='{token_json}'\n")

if __name__ == "__main__":
    main()
