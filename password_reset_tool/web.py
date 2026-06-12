from __future__ import annotations

import html
import mimetypes
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .config import BASE_DIR, Settings
from .service import FlowError, PasswordResetService, ValidationError


STATIC_DIR = BASE_DIR / "static"


class IdentityVerificationHandler(BaseHTTPRequestHandler):
    # Processo: recebe requisicoes HTTP do site interno.
    settings: Settings
    service: PasswordResetService

    def do_GET(self) -> None:
        # Processo: direciona paginas acessadas por navegador.
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send_html(home_page(self.service, self.settings))
            return
        if parsed.path == "/verificar":
            token = parse_qs(parsed.query).get("token", [""])[0]
            self._send_html(verification_page(token=token))
            return
        if parsed.path == "/admin":
            admin_token = parse_qs(parsed.query).get("token", [""])[0]
            if self.settings.admin_token and admin_token != self.settings.admin_token:
                self._send_html(error_page("Acesso administrativo nao autorizado."), HTTPStatus.FORBIDDEN)
                return
            self._send_html(admin_page(self.service))
            return
        if parsed.path == "/saude":
            self._send_text("ok\n")
            return
        if parsed.path.startswith("/static/"):
            self._send_static(parsed.path.removeprefix("/static/"))
            return
        self._send_html(error_page("Pagina nao encontrada."), HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        # Processo: recebe formularios de solicitacao e verificacao.
        parsed = urlparse(self.path)
        data = self._read_form()

        if parsed.path == "/solicitacoes":
            self._handle_create_request(data)
            return
        if parsed.path == "/verificar":
            self._handle_verify(data)
            return

        self._send_html(error_page("Rota nao encontrada."), HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args) -> None:
        # Processo: registra acessos simples no terminal.
        print(f"[web] {self.address_string()} - {format % args}")

    def _handle_create_request(self, data: dict[str, str]) -> None:
        # Processo: trata envio do formulario de abertura.
        try:
            created = self.service.create_request(
                user_code=data.get("user_code", ""),
                requester_email=data.get("requester_email", ""),
                ambiente=data.get("ambiente", ""),
                reason=data.get("reason", ""),
            )
            self._send_html(created_page(created, self.settings))
        except (ValidationError, FlowError) as error:
            self._send_html(home_page(self.service, self.settings, alert=str(error)), HTTPStatus.BAD_REQUEST)
        except Exception as error:
            self._send_html(error_page(f"Falha ao criar solicitacao: {error}"), HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_verify(self, data: dict[str, str]) -> None:
        # Processo: trata envio do formulario de verificacao de identidade.
        token = data.get("token", "")
        try:
            completed = self.service.verify_identity_and_reset(
                token=token,
                user_code=data.get("user_code", ""),
            )
            self._send_html(completed_page(completed))
        except ValidationError as error:
            self._send_html(verification_page(token=token, alert=str(error)), HTTPStatus.BAD_REQUEST)
        except FlowError as error:
            self._send_html(error_page(str(error)), HTTPStatus.BAD_REQUEST)
        except Exception as error:
            self._send_html(error_page(f"Falha ao concluir fluxo: {error}"), HTTPStatus.INTERNAL_SERVER_ERROR)

    def _read_form(self) -> dict[str, str]:
        # Processo: converte dados do formulario HTML em dicionario.
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        parsed = parse_qs(body, keep_blank_values=True)
        return {key: values[0] for key, values in parsed.items()}

    def _send_html(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        # Processo: envia resposta HTML para o navegador.
        payload = body.encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_text(self, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        # Processo: envia resposta simples em texto.
        payload = body.encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_static(self, relative_path: str) -> None:
        # Processo: entrega arquivos estaticos, como o CSS.
        path = (STATIC_DIR / relative_path).resolve()
        if STATIC_DIR.resolve() not in path.parents or not path.exists():
            self._send_html(error_page("Arquivo estatico nao encontrado."), HTTPStatus.NOT_FOUND)
            return

        payload = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK.value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def run_server(settings: Settings, *, abrir_navegador: bool = False) -> None:
    # Processo: inicia o servidor local do site.
    service = PasswordResetService(settings)
    handler = type(
        "ConfiguredIdentityVerificationHandler",
        (IdentityVerificationHandler,),
        {"settings": settings, "service": service},
    )
    server = ThreadingHTTPServer((settings.app_host, settings.app_port), handler)
    print(f"Site iniciado em {settings.app_base_url}", flush=True)
    print("Use Ctrl+C para encerrar.", flush=True)
    if abrir_navegador:
        webbrowser.open(settings.app_base_url)
    server.serve_forever()


def layout(title: str, content: str, alert: str = "") -> str:
    # Processo: monta a estrutura HTML comum das paginas.
    alert_html = f'<div class="alert">{html.escape(alert)}</div>' if alert else ""
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="topbar">
    <a class="brand" href="/">Portal de Senhas</a>
    <nav>
      <a href="/">Pedir</a>
      <a href="/verificar">Validar</a>
      <a href="/admin">Status</a>
    </nav>
  </header>
  <main class="shell">
    {alert_html}
    {content}
  </main>
</body>
</html>"""


def home_page(service: PasswordResetService, settings: Settings, alert: str = "") -> str:
    # Processo: monta a pagina inicial de abertura de solicitacao.
    recent = service.repository.list_recent(limit=5)
    rows = "".join(
        f"""
        <tr>
          <td>{html.escape(item.user_code)}</td>
          <td>{html.escape(item.requester_email)}</td>
          <td>{html.escape(item.login)}</td>
          <td><span class="status">{html.escape(item.status)}</span></td>
        </tr>
        """
        for item in recent
    )
    if not rows:
        rows = '<tr><td colspan="4" class="muted">Nenhum pedido ainda.</td></tr>'

    content = f"""
    <section class="page-title">
      <div>
        <h1>Reset de senha</h1>
        <p class="lead">Preencha os dados do cadastro. Se estiver tudo certo, o token vai para o email.</p>
      </div>
    </section>

    <section class="grid">
      <form class="panel form" method="post" action="/solicitacoes">
        <label>
          Codigo do usuario
          <input name="user_code" placeholder="ex.: USR001" required>
        </label>
        <label>
          Email corporativo
          <input name="requester_email" type="email" autocomplete="email" required>
        </label>
        <label>
          Sistema ou ambiente
          <input name="ambiente" placeholder="ex.: producao" required>
        </label>
        <label>
          Observacao
          <textarea name="reason" rows="4"></textarea>
        </label>
        <button type="submit">Enviar token</button>
      </form>

      <aside class="panel">
        <h2>Ultimos pedidos</h2>
        <table>
          <thead>
            <tr><th>Codigo</th><th>Email</th><th>Login</th><th>Status</th></tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
      </aside>
    </section>
    """
    return layout("Reset de senha", content, alert)


def verification_page(token: str = "", alert: str = "") -> str:
    # Processo: monta a pagina de verificacao de identidade.
    content = f"""
    <section class="page-title">
      <div>
        <h1>Validar token</h1>
        <p class="lead">Use o token recebido no email e confirme seu codigo de usuario.</p>
      </div>
    </section>

    <form class="panel form narrow" method="post" action="/verificar">
      <label>
        Token de verificacao
        <input name="token" value="{html.escape(token)}" required>
      </label>
      <label>
        Codigo do usuario
        <input name="user_code" placeholder="ex.: USR001" required>
      </label>
      <button type="submit">Trocar senha</button>
    </form>
    """
    return layout("Validar token", content, alert)


def created_page(created, settings: Settings) -> str:
    # Processo: mostra o protocolo apos abertura da solicitacao.
    demo_link = ""
    if settings.email_dry_run:
        demo_link = (
            f'<a class="button secondary" href="{html.escape(created.verification_link)}">'
            "Abrir verificacao</a>"
        )
    content = f"""
    <section class="panel result">
      <h1>Token enviado</h1>
      <p>Pedido: {html.escape(created.request.protocol)}</p>
      <p>Email: {html.escape(created.request.requester_email)}</p>
      <p>Arquivo gerado: {html.escape(created.email_delivery)}</p>
      <div class="actions">
        {demo_link}
        <a class="button" href="/">Novo pedido</a>
      </div>
    </section>
    """
    return layout("Token enviado", content)


def completed_page(completed) -> str:
    # Processo: mostra a conclusao do fluxo de troca de senha.
    content = f"""
    <section class="panel result">
      <h1>Senha alterada</h1>
      <p>Pedido: {html.escape(completed.request.protocol)}</p>
      <p>A senha temporaria foi enviada para o email cadastrado.</p>
      <p>Entrega: {html.escape(completed.email_delivery)}</p>
      <p>Resultado: {html.escape(completed.password_change.message)}</p>
      <a class="button" href="/">Voltar</a>
    </section>
    """
    return layout("Senha atualizada", content)


def admin_page(service: PasswordResetService) -> str:
    # Processo: mostra solicitacoes recentes para acompanhamento.
    rows = "".join(
        f"""
        <tr>
          <td>{html.escape(item.protocol)}</td>
          <td>{html.escape(item.requested_at)}</td>
          <td>{html.escape(item.user_code)}</td>
          <td>{html.escape(item.requester_email)}</td>
          <td>{html.escape(item.ambiente)}</td>
          <td>{html.escape(item.login)}</td>
          <td><span class="status">{html.escape(item.status)}</span></td>
          <td>{item.verification_attempts}</td>
        </tr>
        """
        for item in service.repository.list_recent(limit=30)
    )
    if not rows:
        rows = '<tr><td colspan="8" class="muted">Nenhum pedido ainda.</td></tr>'

    content = f"""
    <section class="page-title">
      <div>
        <h1>Status</h1>
      </div>
    </section>
    <section class="panel">
      <table>
        <thead>
          <tr>
            <th>Pedido</th><th>Abertura</th><th>Codigo</th><th>Email</th><th>Sistema</th>
            <th>Login</th><th>Status</th><th>Tentativas</th>
          </tr>
        </thead>
        <tbody>{rows}</tbody>
      </table>
    </section>
    """
    return layout("Status", content)


def error_page(message: str) -> str:
    # Processo: mostra mensagens de erro de forma amigavel.
    return layout(
        "Erro",
        f"""
        <section class="panel result">
          <h1>Nao deu certo</h1>
          <p>{html.escape(message)}</p>
          <a class="button" href="/">Voltar</a>
        </section>
        """,
    )
