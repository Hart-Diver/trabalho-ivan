from __future__ import annotations

import hashlib
import hmac
import secrets


def generate_token() -> str:
    # Processo: cria o token secreto enviado no link de verificacao.
    return secrets.token_urlsafe(32)


def hash_token(token: str, secret_key: str) -> str:
    # Processo: salva apenas o hash do token, nunca o token puro.
    return hmac.new(
        secret_key.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
