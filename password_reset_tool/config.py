from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    # Processo: carrega variaveis do arquivo .env sem expor dados no codigo.
    env_path = path or BASE_DIR / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def env_bool(name: str, default: bool) -> bool:
    # Processo: converte textos do .env em verdadeiro ou falso.
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "sim", "on"}


def env_int(name: str, default: int) -> int:
    # Processo: le numeros inteiros configurados no .env.
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return int(value)


def env_float(name: str, default: float) -> float:
    # Processo: le numeros decimais configurados no .env.
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return float(value)


def env_list(name: str) -> set[str]:
    # Processo: transforma listas separadas por virgula em conjunto de valores.
    value = os.getenv(name, "")
    return {item.strip().lower() for item in value.split(",") if item.strip()}


@dataclass(frozen=True)
class Settings:
    # Processo: centraliza todas as configuracoes usadas pela aplicacao.
    app_base_url: str
    app_host: str
    app_port: int
    app_secret_key: str
    admin_token: str
    database_path: Path
    company_users_csv: Path
    reports_dir: Path
    outbox_dir: Path
    verification_token_ttl_minutes: int
    max_verification_attempts: int
    password_length: int
    password_symbols: str
    target_login_allowlist: set[str]
    email_dry_run: bool
    email_from: str
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_use_tls: bool
    umov_dry_run: bool
    umov_base_url: str
    umov_environments_csv: Path
    umov_verify_ssl: bool
    umov_delay_seconds: float
    request_timeout_seconds: int

    @property
    def is_dev_secret(self) -> bool:
        # Processo: avisa quando a chave padrao de demonstracao ainda esta ativa.
        return self.app_secret_key == "dev-only-change-me"


def load_settings() -> Settings:
    # Processo: monta as configuracoes finais a partir do .env e dos valores padrao.
    load_dotenv()
    app_host = os.getenv("APP_HOST", "127.0.0.1")
    app_port = env_int("APP_PORT", 8080)
    app_base_url = os.getenv("APP_BASE_URL") or f"http://{app_host}:{app_port}"

    return Settings(
        app_base_url=app_base_url.rstrip("/"),
        app_host=app_host,
        app_port=app_port,
        app_secret_key=os.getenv("APP_SECRET_KEY", "dev-only-change-me"),
        admin_token=os.getenv("ADMIN_TOKEN", ""),
        database_path=BASE_DIR / os.getenv("DATABASE_PATH", "data/solicitacoes.db"),
        company_users_csv=BASE_DIR / os.getenv("COMPANY_USERS_CSV", "usuarios_empresa.csv"),
        reports_dir=BASE_DIR / os.getenv("REPORTS_DIR", "reports"),
        outbox_dir=BASE_DIR / os.getenv("OUTBOX_DIR", "outbox"),
        verification_token_ttl_minutes=env_int("VERIFICATION_TOKEN_TTL_MINUTES", 30),
        max_verification_attempts=env_int("MAX_VERIFICATION_ATTEMPTS", 5),
        password_length=max(env_int("PASSWORD_LENGTH", 16), 12),
        password_symbols=os.getenv("PASSWORD_SYMBOLS", "!@#$%*-_+=?") or "!@#$%*-_+=?",
        target_login_allowlist=env_list("TARGET_LOGIN_ALLOWLIST"),
        email_dry_run=env_bool("EMAIL_DRY_RUN", True),
        email_from=os.getenv("EMAIL_FROM", "seguranca@example.edu"),
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=env_int("SMTP_PORT", 587),
        smtp_username=os.getenv("SMTP_USERNAME", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_use_tls=env_bool("SMTP_USE_TLS", True),
        umov_dry_run=env_bool("UMOV_DRY_RUN", True),
        umov_base_url=os.getenv("UMOV_BASE_URL", "https://api.umov.me/CenterWeb/api").rstrip("/"),
        umov_environments_csv=BASE_DIR / os.getenv("UMOV_ENVIRONMENTS_CSV", "ambientes.csv"),
        umov_verify_ssl=env_bool("UMOV_VERIFY_SSL", True),
        umov_delay_seconds=env_float("UMOV_DELAY_SECONDS", 0.3),
        request_timeout_seconds=env_int("REQUEST_TIMEOUT_SECONDS", 15),
    )
