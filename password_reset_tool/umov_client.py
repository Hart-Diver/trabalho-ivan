from __future__ import annotations

import csv
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.sax.saxutils import escape

from .config import Settings


@dataclass(frozen=True)
class PasswordChangeResult:
    # Processo: resume o resultado da troca de senha.
    success: bool
    message: str
    agent_id: str | None = None


class UmovPasswordClient:
    # Processo: integra com a API externa ou simula a troca em modo TCC.
    def __init__(self, settings: Settings):
        self.settings = settings

    def change_password(self, ambiente: str, login: str, new_password: str) -> PasswordChangeResult:
        # Processo: troca a senha do login informado ou retorna simulacao.
        if self.settings.umov_dry_run:
            return PasswordChangeResult(
                success=True,
                message="UMOV_DRY_RUN ativo: senha nao enviada para API externa.",
            )

        try:
            import requests
            import urllib3
        except ImportError as error:
            raise RuntimeError("Instale a dependencia 'requests' para usar a API externa.") from error

        if not self.settings.umov_verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        token = self._get_token_for_environment(ambiente)
        agent = self._find_agent_by_login(requests, token, login)
        xml = f"<agent><password>{escape(new_password)}</password></agent>"
        url = f"{self.settings.umov_base_url}/{token}/agent/{agent['id']}.xml"

        response = requests.post(
            url,
            data={"data": xml},
            headers={"Accept": "application/xml"},
            verify=self.settings.umov_verify_ssl,
            timeout=self.settings.request_timeout_seconds,
        )
        self._wait()
        response.raise_for_status()
        return PasswordChangeResult(
            success=True,
            message="Senha alterada na API externa.",
            agent_id=agent["id"],
        )

    def _get_token_for_environment(self, ambiente: str) -> str:
        # Processo: busca o token de API do ambiente configurado no CSV.
        path = self.settings.umov_environments_csv
        if not path.exists():
            raise FileNotFoundError(
                f"Arquivo de ambientes nao encontrado: {path}. Use ambientes.example.csv como modelo."
            )

        with path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                row_environment = (row.get("ambiente") or "").strip().lower()
                token = (row.get("token") or "").strip()
                if row_environment == ambiente.strip().lower() and token:
                    return token

        raise LookupError(f"Ambiente '{ambiente}' nao encontrado no CSV configurado.")

    def _find_agent_by_login(self, requests_module, token: str, login: str) -> dict[str, str]:
        # Processo: procura na API o agente que possui o login cadastrado.
        target_login = login.strip().lower()
        ids_url = f"{self.settings.umov_base_url}/{token}/agent.xml"
        response = requests_module.get(
            ids_url,
            params={"limit": 500},
            headers={"Accept": "application/xml"},
            verify=self.settings.umov_verify_ssl,
            timeout=self.settings.request_timeout_seconds,
        )
        self._wait()
        response.raise_for_status()

        root = ET.fromstring(response.text)
        agent_ids = [entry.attrib["id"] for entry in root.findall(".//entry") if entry.attrib.get("id")]

        for agent_id in agent_ids:
            agent = self._get_agent(requests_module, token, agent_id)
            if agent["login"].strip().lower() == target_login:
                return agent

        raise LookupError(f"Login '{login}' nao localizado no ambiente informado.")

    def _get_agent(self, requests_module, token: str, agent_id: str) -> dict[str, str]:
        # Processo: busca os dados de um agente especifico na API.
        url = f"{self.settings.umov_base_url}/{token}/agent/{agent_id}.xml"
        response = requests_module.get(
            url,
            headers={"Accept": "application/xml"},
            verify=self.settings.umov_verify_ssl,
            timeout=self.settings.request_timeout_seconds,
        )
        self._wait()
        response.raise_for_status()

        root = ET.fromstring(response.text)
        return {
            "id": _text(root, "id") or agent_id,
            "login": _text(root, "login"),
            "name": _text(root, "name"),
            "active": _text(root, "active"),
        }

    def _wait(self) -> None:
        # Processo: respeita intervalo entre chamadas para evitar excesso de requisicoes.
        if self.settings.umov_delay_seconds:
            time.sleep(self.settings.umov_delay_seconds)


def _text(root: ET.Element, tag: str) -> str:
    # Processo: extrai texto de uma tag XML com seguranca.
    item = root.find(tag)
    return (item.text or "").strip() if item is not None else ""
