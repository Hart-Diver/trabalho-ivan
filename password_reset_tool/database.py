from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    # Processo: padroniza datas em UTC para auditoria.
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class ResetRequest:
    # Processo: representa uma solicitacao de troca de senha no sistema.
    id: int
    protocol: str
    requested_at: str
    updated_at: str
    expires_at: str
    requester_name: str
    requester_email: str
    user_code: str
    ambiente: str
    login: str
    reason: str
    token_hash: str
    status: str
    verification_attempts: int
    verified_at: str | None
    password_changed_at: str | None
    delivery_channel: str | None
    error_message: str | None


class RequestRepository:
    # Processo: concentra todas as operacoes do banco SQLite.
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        # Processo: abre conexao com retorno por nome de coluna.
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        # Processo: cria tabela e indice se o banco ainda nao existir.
        with self.connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reset_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    protocol TEXT NOT NULL UNIQUE,
                    requested_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    requester_name TEXT NOT NULL,
                    requester_email TEXT NOT NULL,
                    user_code TEXT NOT NULL DEFAULT '',
                    ambiente TEXT NOT NULL,
                    login TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    verification_attempts INTEGER NOT NULL DEFAULT 0,
                    verified_at TEXT,
                    password_changed_at TEXT,
                    delivery_channel TEXT,
                    error_message TEXT
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(reset_requests)").fetchall()
            }
            if "user_code" not in columns:
                connection.execute("ALTER TABLE reset_requests ADD COLUMN user_code TEXT NOT NULL DEFAULT ''")
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_reset_requests_status
                ON reset_requests(status)
                """
            )

    def create(self, values: dict[str, Any]) -> ResetRequest:
        # Processo: registra uma nova solicitacao pendente.
        now = utc_now()
        payload = {
            "requested_at": now,
            "updated_at": now,
            "status": "PENDING",
            "verification_attempts": 0,
            "verified_at": None,
            "password_changed_at": None,
            "delivery_channel": None,
            "error_message": None,
            **values,
        }

        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO reset_requests (
                    protocol, requested_at, updated_at, expires_at,
                    requester_name, requester_email, user_code, ambiente, login, reason,
                    token_hash, status, verification_attempts, verified_at,
                    password_changed_at, delivery_channel, error_message
                ) VALUES (
                    :protocol, :requested_at, :updated_at, :expires_at,
                    :requester_name, :requester_email, :user_code, :ambiente, :login, :reason,
                    :token_hash, :status, :verification_attempts, :verified_at,
                    :password_changed_at, :delivery_channel, :error_message
                )
                """,
                payload,
            )
            request_id = cursor.lastrowid
            connection.commit()
        return self.get_by_id(request_id)

    def get_by_id(self, request_id: int) -> ResetRequest:
        # Processo: busca uma solicitacao pelo identificador interno.
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM reset_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
        if row is None:
            raise LookupError("Solicitacao nao encontrada")
        return self._map(row)

    def get_by_token_hash(self, token_hash: str) -> ResetRequest | None:
        # Processo: localiza solicitacao pelo hash do token de verificacao.
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM reset_requests WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
        return self._map(row) if row else None

    def list_recent(self, limit: int = 20) -> list[ResetRequest]:
        # Processo: lista solicitacoes recentes para auditoria e tela admin.
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM reset_requests
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._map(row) for row in rows]

    def increment_attempts(self, request_id: int) -> None:
        # Processo: contabiliza tentativa incorreta de verificacao.
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE reset_requests
                SET verification_attempts = verification_attempts + 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (utc_now(), request_id),
            )

    def update_status(
        self,
        request_id: int,
        status: str,
        *,
        verified_at: str | None = None,
        password_changed_at: str | None = None,
        delivery_channel: str | None = None,
        error_message: str | None = None,
    ) -> ResetRequest:
        # Processo: atualiza o andamento da solicitacao.
        with self.connect() as connection:
            connection.execute(
                """
                UPDATE reset_requests
                SET status = ?,
                    updated_at = ?,
                    verified_at = COALESCE(?, verified_at),
                    password_changed_at = COALESCE(?, password_changed_at),
                    delivery_channel = COALESCE(?, delivery_channel),
                    error_message = ?
                WHERE id = ?
                """,
                (
                    status,
                    utc_now(),
                    verified_at,
                    password_changed_at,
                    delivery_channel,
                    error_message,
                    request_id,
                ),
            )
        return self.get_by_id(request_id)

    def _map(self, row: sqlite3.Row) -> ResetRequest:
        # Processo: converte a linha do banco em objeto Python.
        return ResetRequest(
            id=row["id"],
            protocol=row["protocol"],
            requested_at=row["requested_at"],
            updated_at=row["updated_at"],
            expires_at=row["expires_at"],
            requester_name=row["requester_name"],
            requester_email=row["requester_email"],
            user_code=row["user_code"],
            ambiente=row["ambiente"],
            login=row["login"],
            reason=row["reason"],
            token_hash=row["token_hash"],
            status=row["status"],
            verification_attempts=row["verification_attempts"],
            verified_at=row["verified_at"],
            password_changed_at=row["password_changed_at"],
            delivery_channel=row["delivery_channel"],
            error_message=row["error_message"],
        )
