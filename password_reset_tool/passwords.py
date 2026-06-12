from __future__ import annotations

import secrets
import string


def generate_password(length: int = 16, symbols: str = "!@#$%*-_+=?") -> str:
    # Processo: gera uma senha temporaria forte usando aleatoriedade segura.
    length = max(length, 12)
    symbols = symbols or "!@#$%*-_+=?"
    alphabet = string.ascii_letters + string.digits + symbols
    rng = secrets.SystemRandom()

    required = [
        rng.choice(string.ascii_lowercase),
        rng.choice(string.ascii_uppercase),
        rng.choice(string.digits),
        rng.choice(symbols),
    ]
    remaining = [rng.choice(alphabet) for _ in range(length - len(required))]
    password_chars = required + remaining
    rng.shuffle(password_chars)
    return "".join(password_chars)
