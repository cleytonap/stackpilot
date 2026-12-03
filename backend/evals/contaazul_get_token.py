#!/usr/bin/env python3
"""
contaazul_get_token.py — Obtém tokens OAuth do Conta Azul via portal de dev.

Usa as credenciais do app de teste do portal CA (redirect_uri=https://contaazul.com).
Fluxo interativo:
  1. Imprime a URL de autorização
  2. Usuário abre, faz login, é redirecionado para https://contaazul.com/?code=...
  3. Usuário cola a URL de retorno aqui
  4. Script extrai o código e troca por tokens
  5. Imprime o JSON de credencial pronto para o seed

Uso:
    cd stackpilot-b2c/backend
    venv/bin/python evals/contaazul_get_token.py
"""

import base64
import json
import os
import sys
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

# ── Credenciais do app de teste do portal CA ──────────────────────────────────
# Estas credenciais são do app de desenvolvimento fornecido pelo CA para testes.
# O redirect_uri registrado neste app é https://contaazul.com.

_DEV_CLIENT_ID     = os.environ.get("CONTAAZUL_CLIENT_ID", "YOUR_CONTAAZUL_CLIENT_ID_HERE")
_DEV_CLIENT_SECRET = os.environ.get("CONTAAZUL_CLIENT_SECRET", "YOUR_CONTAAZUL_CLIENT_SECRET_HERE")
_DEV_REDIRECT_URI  = "https://contaazul.com"
_DEV_BASIC_AUTH    = base64.b64encode(
    f"{_DEV_CLIENT_ID}:{_DEV_CLIENT_SECRET}".encode()
).decode()

AUTH_URL  = "https://auth.contaazul.com/login"
TOKEN_URL = "https://auth.contaazul.com/oauth2/token"
SCOPES    = "openid profile aws.cognito.signin.user.admin"

# Usuário/senha de teste fornecidos via variáveis de ambiente
_TEST_USER = os.environ.get("CONTAAZUL_TEST_USER", "user@example.com")
_TEST_PASS = os.environ.get("CONTAAZUL_TEST_PASS", "YOUR_TEST_PASSWORD_HERE")


def _build_auth_url() -> str:
    params = {
        "response_type": "code",
        "client_id": _DEV_CLIENT_ID,
        "redirect_uri": _DEV_REDIRECT_URI,
        "scope": SCOPES,
        "state": "eval_seed",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def _extract_code(callback_url: str) -> str:
    parsed = urlparse(callback_url.strip())
    params = parse_qs(parsed.query)
    code = params.get("code", [None])[0]
    if not code:
        print("ERRO: 'code' nao encontrado na URL.", file=sys.stderr)
        print(f"URL recebida: {callback_url}", file=sys.stderr)
        sys.exit(1)
    return code


def _exchange_code(code: str) -> dict:
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            TOKEN_URL,
            headers={
                "Authorization": f"Basic {_DEV_BASIC_AUTH}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": _DEV_REDIRECT_URI,
            },
        )
        if response.status_code != 200:
            print(f"ERRO na troca de codigo: HTTP {response.status_code}", file=sys.stderr)
            print(response.text[:500], file=sys.stderr)
            sys.exit(1)
        return response.json()


def main():
    auth_url = _build_auth_url()

    print("=" * 60)
    print("Conta Azul — Obtencao de Token OAuth (portal de dev)")
    print("=" * 60)
    print(f"\nUsuario de teste: {_TEST_USER}")
    print(f"Senha de teste:   {_TEST_PASS}")
    print("\n--- PASSO 1 ---")
    print("Abra esta URL no browser:\n")
    print(f"  {auth_url}\n")
    print("--- PASSO 2 ---")
    print("Faca login com o usuario e senha acima.")
    print("Voce sera redirecionado para https://contaazul.com/?code=...")
    print("\n--- PASSO 3 ---")
    callback_url = input("Cole aqui a URL completa de retorno: ").strip()

    code = _extract_code(callback_url)
    print(f"\nCodigo extraido: {code[:12]}...")
    print("Trocando por tokens...")

    tokens = _exchange_code(code)

    expires_in = int(tokens.get("expires_in", 3600))
    credential = {
        "access_token":  tokens.get("access_token") or tokens.get("id_token", ""),
        "refresh_token": tokens.get("refresh_token", ""),
        "token_type":    tokens.get("token_type", "Bearer"),
        "expires_at":    (datetime.now() + timedelta(seconds=expires_in - 300)).isoformat(),
        "scope":         tokens.get("scope", ""),
        # Guarda as credenciais do app de dev para renovacao automatica
        "client_id":     _DEV_CLIENT_ID,
        "client_secret": _DEV_CLIENT_SECRET,
    }

    if not credential["access_token"]:
        print("ERRO: access_token nao encontrado na resposta.", file=sys.stderr)
        print(f"Campos retornados: {list(tokens.keys())}", file=sys.stderr)
        sys.exit(1)

    credential_json = json.dumps(credential)

    print("\n" + "=" * 60)
    print("Token obtido com sucesso!")
    print("=" * 60)
    print("\nCredencial JSON:\n")
    print(credential_json)
    print("\n" + "=" * 60)
    print("\nPara continuar, escolha uma das opções abaixo:\n")
    print("Opção 1: Rodar o seed para recriar o dataset (primeira vez ou para resetar dados):")
    print(f"    CONTAAZUL_CREDENTIAL='{credential_json}' \\\n        python evals/seed_contaazul.py\n")
    print("Opção 2: Apenas atualizar a credencial no banco local (se o dataset já existe e você só quer renovar o token expirado):")
    print(f"    CONTAAZUL_CREDENTIAL='{credential_json}' \\\n        python evals/seed_contaazul.py --update-credentials\n")


if __name__ == "__main__":
    main()
