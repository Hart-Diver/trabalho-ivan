from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .config import BASE_DIR, Settings


@dataclass(frozen=True)
class Employee:
    # Processo: representa um usuario vindo da base da empresa.
    user_code: str
    name: str
    email: str
    login: str


class EmployeeDirectory:
    # Processo: consulta a base local que simula o cadastro da empresa.
    def __init__(self, settings: Settings):
        self.path = settings.company_users_csv
        self.fallback_path = BASE_DIR / "usuarios_empresa.example.csv"

    def find_active(self, user_code: str, email: str) -> Employee | None:
        user_code = user_code.strip().upper()
        email = email.strip().lower()
        for employee in self._load():
            if employee.user_code == user_code and employee.email == email:
                return employee
        return None

    def _load(self) -> list[Employee]:
        path = self.path if self.path.exists() else self.fallback_path
        if not path.exists():
            return []

        employees: list[Employee] = []
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if not self._is_active(row.get("ativo", "sim")):
                    continue

                user_code = (row.get("codigo_usuario") or row.get("codigo") or "").strip().upper()
                email = (row.get("email") or "").strip().lower()
                login = (row.get("login") or "").strip()
                name = (row.get("nome") or login or user_code).strip()
                if user_code and email and login:
                    employees.append(Employee(user_code=user_code, name=name, email=email, login=login))
        return employees

    @staticmethod
    def _is_active(value: str) -> bool:
        return value.strip().lower() not in {"0", "false", "nao", "no", "inativo"}
