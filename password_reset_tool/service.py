from __future__ import annotations

import csv
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .config import Settings
from .database import RequestRepository, ResetRequest, utc_now
from .email_service import EmailService, validate_email
from .employee_directory import EmployeeDirectory
from .passwords import generate_password
from .tokens import generate_token, hash_token
from .umov_client import PasswordChangeResult, UmovPasswordClient


class ValidationError(ValueError):
    # Processo: erro usado quando os dados informados nao passam na validacao.
    pass


class FlowError(RuntimeError):
    # Processo: erro usado quando o fluxo nao pode continuar.
    pass


@dataclass(frozen=True)
class CreatedRequest:
    # Processo: retorno da abertura da solicitacao.
    request: ResetRequest
    verification_link: str
    email_delivery: str


@dataclass(frozen=True)
class CompletedRequest:
    # Processo: retorno da verificacao concluida com troca de senha.
    request: ResetRequest
    password_change: PasswordChangeResult
    email_delivery: str


class PasswordResetService:
    # Processo: coordena validacao, banco, email, token e troca de senha.
    def __init__(
        self,
        settings: Settings,
        repository: RequestRepository | None = None,
        email_service: EmailService | None = None,
        employee_directory: EmployeeDirectory | None = None,
        password_client: UmovPasswordClient | None = None,
    ):
        self.settings = settings
        self.repository = repository or RequestRepository(settings.database_path)
        self.email_service = email_service or EmailService(settings)
        self.employee_directory = employee_directory or EmployeeDirectory(settings)
        self.password_client = password_client or UmovPasswordClient(settings)

    def create_request(
        self,
        *,
        user_code: str,
        requester_email: str,
        ambiente: str,
        reason: str = "",
    ) -> CreatedRequest:
        # Processo: abre solicitacao, gera protocolo/token e envia email de verificacao.
        user_code = user_code.strip().upper()
        requester_email = requester_email.strip().lower()
        ambiente = ambiente.strip()
        reason = reason.strip()

        employee = self._validate_request(user_code, requester_email, ambiente)

        raw_token = generate_token()
        protocol = self._new_protocol()
        expires_at = (
            datetime.now(timezone.utc) + timedelta(minutes=self.settings.verification_token_ttl_minutes)
        ).isoformat(timespec="seconds")

        request = self.repository.create(
            {
                "protocol": protocol,
                "expires_at": expires_at,
                "requester_name": employee.name,
                "requester_email": employee.email,
                "user_code": employee.user_code,
                "ambiente": ambiente,
                "login": employee.login,
                "reason": reason or "Pedido aberto pelo portal.",
                "token_hash": hash_token(raw_token, self.settings.app_secret_key),
            }
        )
        verification_link = f"{self.settings.app_base_url}/verificar?token={raw_token}"
        try:
            email_delivery = self.email_service.send(
                requester_email,
                f"Token para reset de senha - {protocol}",
                self._verification_email_body(request, verification_link),
            )
        except Exception as error:
            self.repository.update_status(
                request.id,
                "FAILED",
                error_message=f"Falha no envio do email de verificacao: {error}",
            )
            raise FlowError("Falha no envio do email de verificacao.") from error
        return CreatedRequest(
            request=request,
            verification_link=verification_link,
            email_delivery=email_delivery,
        )

    def verify_identity_and_reset(
        self,
        *,
        token: str,
        user_code: str,
    ) -> CompletedRequest:
        # Processo: valida identidade, gera senha, altera no sistema e envia email final.
        request = self._get_active_request(token)
        informed_user_code = user_code.strip().upper()

        if request.verification_attempts >= self.settings.max_verification_attempts:
            self.repository.update_status(
                request.id,
                "BLOCKED",
                error_message="Limite de tentativas de verificacao excedido.",
            )
            raise FlowError("Solicitacao bloqueada por excesso de tentativas.")

        if informed_user_code != request.user_code:
            self.repository.increment_attempts(request.id)
            raise ValidationError("Dados de verificacao nao conferem.")

        new_password = generate_password(self.settings.password_length, self.settings.password_symbols)
        try:
            password_change = self.password_client.change_password(
                request.ambiente,
                request.login,
                new_password,
            )
        except Exception as error:
            self.repository.update_status(
                request.id,
                "FAILED",
                error_message=f"Falha na alteracao de senha: {error}",
            )
            raise FlowError("Falha na alteracao de senha.") from error
        if not password_change.success:
            self.repository.update_status(
                request.id,
                "FAILED",
                error_message=password_change.message,
            )
            raise FlowError(password_change.message)

        changed_at = utc_now()
        updated_request = self.repository.update_status(
            request.id,
            "COMPLETED",
            verified_at=changed_at,
            password_changed_at=changed_at,
        )
        try:
            email_delivery = self.email_service.send(
                request.requester_email,
                f"Senha temporaria - {request.protocol}",
                self._password_email_body(updated_request, new_password, password_change),
            )
        except Exception as error:
            self.repository.update_status(
                request.id,
                "DELIVERY_FAILED",
                error_message=f"Senha alterada, mas email final falhou: {error}",
            )
            raise FlowError("Senha alterada, mas o email final falhou. Abra uma nova solicitacao.") from error
        updated_request = self.repository.update_status(
            request.id,
            "COMPLETED",
            delivery_channel=email_delivery,
        )
        return CompletedRequest(
            request=updated_request,
            password_change=password_change,
            email_delivery=email_delivery,
        )

    def export_report(self) -> str:
        # Processo: exporta CSV de auditoria sem incluir senhas.
        self.settings.reports_dir.mkdir(parents=True, exist_ok=True)
        path = self.settings.reports_dir / f"relatorio_solicitacoes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        rows = self.repository.list_recent(limit=500)
        columns = [
            "id",
            "protocol",
            "requested_at",
            "updated_at",
            "expires_at",
            "user_code",
            "requester_email",
            "ambiente",
            "login",
            "status",
            "verification_attempts",
            "verified_at",
            "password_changed_at",
            "delivery_channel",
            "error_message",
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow({column: getattr(row, column) for column in columns})
        return str(path)

    def _validate_request(
        self,
        user_code: str,
        requester_email: str,
        ambiente: str,
    ):
        # Processo: valida os campos minimos antes de criar a solicitacao.
        if not user_code:
            raise ValidationError("Informe o codigo de usuario.")
        if not validate_email(requester_email):
            raise ValidationError("Informe um email valido.")
        if not ambiente:
            raise ValidationError("Informe o sistema ou ambiente.")

        employee = self.employee_directory.find_active(user_code, requester_email)
        if employee is None:
            raise ValidationError("Codigo ou email nao encontrado no cadastro da empresa.")
        if self.settings.target_login_allowlist and employee.login.lower() not in self.settings.target_login_allowlist:
            raise ValidationError("Usuario fora da lista autorizada para este teste.")
        return employee

    def _get_active_request(self, token: str) -> ResetRequest:
        # Processo: recupera solicitacao pendente usando o hash do token.
        request = self.repository.get_by_token_hash(hash_token(token.strip(), self.settings.app_secret_key))
        if request is None:
            raise ValidationError("Token de verificacao invalido.")
        if request.status not in {"PENDING"}:
            raise FlowError(f"Solicitacao nao esta pendente. Status atual: {request.status}.")

        expires_at = datetime.fromisoformat(request.expires_at)
        if expires_at < datetime.now(timezone.utc):
            self.repository.update_status(request.id, "EXPIRED", error_message="Token expirado.")
            raise FlowError("Token de verificacao expirado.")

        return request

    def _new_protocol(self) -> str:
        # Processo: cria protocolo publico para acompanhamento.
        date_part = datetime.now().strftime("%Y%m%d")
        random_part = secrets.token_hex(3).upper()
        return f"REQ-{date_part}-{random_part}"

    def _verification_email_body(self, request: ResetRequest, verification_link: str) -> str:
        # Processo: monta o email inicial com link de verificacao.
        return (
            f"Ola, {request.requester_name}.\n\n"
            "Recebemos um pedido de reset de senha.\n"
            f"Pedido: {request.protocol}\n"
            f"Codigo de usuario: {request.user_code}\n"
            f"Sistema: {request.ambiente}\n"
            f"Login: {request.login}\n\n"
            "Para continuar, abra o link e confirme seu codigo de usuario:\n"
            f"{verification_link}\n\n"
            "Se voce nao pediu isso, ignore este email.\n"
        )

    def _password_email_body(
        self,
        request: ResetRequest,
        new_password: str,
        password_change: PasswordChangeResult,
    ) -> str:
        # Processo: monta o email final com a senha temporaria.
        return (
            f"Ola, {request.requester_name}.\n\n"
            "Sua identidade foi verificada e a senha temporaria foi gerada.\n"
            f"Pedido: {request.protocol}\n"
            f"Codigo de usuario: {request.user_code}\n"
            f"Sistema: {request.ambiente}\n"
            f"Login: {request.login}\n"
            f"Senha temporaria: {new_password}\n\n"
            "Altere esta senha no primeiro acesso e nao a compartilhe.\n"
            f"Resultado tecnico: {password_change.message}\n"
        )
