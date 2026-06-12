from __future__ import annotations

import argparse
import sys

from .config import load_settings
from .database import RequestRepository
from .service import PasswordResetService
from .web import run_server


def main(argv: list[str] | None = None) -> int:
    # Processo: executa os comandos de terminal do projeto.
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()

    if settings.is_dev_secret:
        print("AVISO: APP_SECRET_KEY esta com valor de demonstracao. Ajuste no .env para uso real.")

    if args.command is None:
        args.command = "runserver"
        args.abrir_navegador = True

    if args.command == "runserver":
        run_server(settings, abrir_navegador=getattr(args, "abrir_navegador", False))
        return 0

    service = PasswordResetService(settings)

    if args.command == "init-db":
        RequestRepository(settings.database_path)
        print(f"Banco inicializado em: {settings.database_path}")
        return 0

    if args.command == "solicitar":
        created = service.create_request(
            user_code=args.codigo_usuario,
            requester_email=args.email,
            ambiente=args.ambiente,
            reason=args.motivo,
        )
        print(f"Solicitacao criada: {created.request.protocol}")
        print(f"Email de verificacao: {created.email_delivery}")
        if settings.email_dry_run:
            print(f"Link de demonstracao: {created.verification_link}")
        return 0

    if args.command == "relatorio":
        report_path = service.export_report()
        print(f"Relatorio gerado: {report_path}")
        return 0

    parser.print_help()
    return 0


def build_parser() -> argparse.ArgumentParser:
    # Processo: define os comandos disponiveis para demonstracao e operacao.
    parser = argparse.ArgumentParser(
        prog="atualizador_de_senhas.py",
        description="Ferramenta simples para reset de senhas.",
    )
    subparsers = parser.add_subparsers(dest="command")

    runserver_parser = subparsers.add_parser("runserver", help="Inicia o site de solicitacao e verificacao.")
    runserver_parser.add_argument(
        "--abrir-navegador",
        action="store_true",
        help="Abre o site no navegador automaticamente.",
    )
    subparsers.add_parser("init-db", help="Cria o banco SQLite local.")
    subparsers.add_parser("relatorio", help="Exporta um relatorio CSV das solicitacoes.")

    request_parser = subparsers.add_parser("solicitar", help="Abre uma solicitacao pela linha de comando.")
    request_parser.add_argument("--codigo-usuario", required=True, help="Codigo do usuario no cadastro da empresa.")
    request_parser.add_argument("--email", required=True, help="Email corporativo do solicitante.")
    request_parser.add_argument("--ambiente", required=True, help="Sistema ou ambiente afetado.")
    request_parser.add_argument("--motivo", default="", help="Observacao opcional.")

    return parser


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
