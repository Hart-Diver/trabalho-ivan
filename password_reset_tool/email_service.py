from __future__ import annotations

import re
import smtplib
from datetime import datetime
from email.message import EmailMessage

from .config import Settings


class EmailService:
    # Processo: envia emails reais por SMTP ou grava emails simulados em arquivo.
    def __init__(self, settings: Settings):
        self.settings = settings
        self.settings.outbox_dir.mkdir(parents=True, exist_ok=True)

    def send(self, to_email: str, subject: str, body: str) -> str:
        # Processo: escolhe entre modo demonstracao e envio real.
        if self.settings.email_dry_run:
            return self._write_outbox(to_email, subject, body)

        message = EmailMessage()
        message["From"] = self.settings.email_from
        message["To"] = to_email
        message["Subject"] = subject
        message.set_content(body)

        with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=20) as smtp:
            if self.settings.smtp_use_tls:
                smtp.starttls()
            if self.settings.smtp_username:
                smtp.login(self.settings.smtp_username, self.settings.smtp_password)
            smtp.send_message(message)

        return "smtp"

    def _write_outbox(self, to_email: str, subject: str, body: str) -> str:
        # Processo: registra o email em .txt para demonstracao do TCC.
        safe_email = re.sub(r"[^a-zA-Z0-9_.-]+", "_", to_email)
        safe_subject = re.sub(r"[^a-zA-Z0-9_.-]+", "_", subject)[:48].strip("_")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = self.settings.outbox_dir / f"{timestamp}_{safe_email}_{safe_subject}.txt"
        content = (
            f"TO: {to_email}\n"
            f"FROM: {self.settings.email_from}\n"
            f"SUBJECT: {subject}\n"
            "\n"
            f"{body}\n"
        )
        path.write_text(content, encoding="utf-8")
        return str(path)


def validate_email(email: str) -> bool:
    # Processo: valida formato basico do email informado.
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))
