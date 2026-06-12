from __future__ import annotations

import shutil
from pathlib import Path

from password_reset_tool.config import Settings
from password_reset_tool.service import PasswordResetService, ValidationError


BASE_DIR = Path(__file__).resolve().parent
TEST_DIR = BASE_DIR / "tmp_smoke_test"


def build_settings() -> Settings:
    # Processo: cria configuracao isolada para teste sem API real.
    return Settings(
        app_base_url="http://127.0.0.1:8080",
        app_host="127.0.0.1",
        app_port=8080,
        app_secret_key="smoke-test-secret-key",
        admin_token="",
        database_path=TEST_DIR / "data" / "solicitacoes.db",
        company_users_csv=TEST_DIR / "usuarios_empresa.csv",
        reports_dir=TEST_DIR / "reports",
        outbox_dir=TEST_DIR / "outbox",
        verification_token_ttl_minutes=30,
        max_verification_attempts=5,
        password_length=16,
        password_symbols="!@#$%*-_+=?",
        target_login_allowlist=set(),
        email_dry_run=True,
        email_from="seguranca@example.edu",
        smtp_host="",
        smtp_port=587,
        smtp_username="",
        smtp_password="",
        smtp_use_tls=True,
        umov_dry_run=True,
        umov_base_url="https://api.umov.me/CenterWeb/api",
        umov_environments_csv=TEST_DIR / "ambientes.csv",
        umov_verify_ssl=True,
        umov_delay_seconds=0,
        request_timeout_seconds=15,
    )


def assert_true(condition: bool, message: str) -> None:
    # Processo: falha o teste quando uma condicao esperada nao acontece.
    if not condition:
        raise AssertionError(message)


def main() -> int:
    # Processo: executa o caminho completo de demonstracao.
    if TEST_DIR.exists():
        shutil.rmtree(TEST_DIR)
    TEST_DIR.mkdir(parents=True)

    settings = build_settings()
    settings.company_users_csv.write_text(
        "codigo_usuario,nome,email,login,ativo\n"
        "USR001,Maria Exemplo,maria.exemplo@example.edu,maria.exemplo,sim\n",
        encoding="utf-8",
    )
    service = PasswordResetService(settings)

    created = service.create_request(
        user_code="USR001",
        requester_email="maria.exemplo@example.edu",
        ambiente="homologacao",
        reason="Teste automatizado.",
    )
    assert_true(created.request.status == "PENDING", "Solicitacao deveria iniciar como PENDING.")
    assert_true("token=" in created.verification_link, "Link de verificacao deveria conter token.")
    assert_true(Path(created.email_delivery).exists(), "Email de verificacao deveria existir no outbox.")

    token = created.verification_link.split("token=", 1)[1]

    try:
        service.verify_identity_and_reset(
            token=token,
            user_code="USR999",
        )
        raise AssertionError("Verificacao incorreta deveria falhar.")
    except ValidationError:
        pass

    after_error = service.repository.get_by_id(created.request.id)
    assert_true(after_error.verification_attempts == 1, "Tentativa invalida deveria ser contabilizada.")

    completed = service.verify_identity_and_reset(
        token=token,
        user_code="USR001",
    )
    assert_true(completed.request.status == "COMPLETED", "Solicitacao deveria finalizar como COMPLETED.")
    assert_true(Path(completed.email_delivery).exists(), "Email final deveria existir no outbox.")

    report_path = Path(service.export_report())
    assert_true(report_path.exists(), "Relatorio CSV deveria ser gerado.")

    outbox_files = list(settings.outbox_dir.glob("*.txt"))
    assert_true(len(outbox_files) == 2, "Fluxo completo deveria gerar dois emails simulados.")

    print("OK - smoke test concluido com sucesso.")
    print(f"Banco de teste: {settings.database_path}")
    print(f"Emails simulados: {settings.outbox_dir}")
    print(f"Relatorio: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
