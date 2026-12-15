"""Issue #171 (ADR 0.0.0030): fora de development/test, o boot recusa o `ConsoleSender`.

O `ConsoleSender` escreve no stdout o corpo do e-mail, e o corpo leva o link de
convite e de redefinição de senha. Em produção, quem lê o log definiria a senha
do dono antes dele. Os testes montam o grafo real (`wire_dependencies` e
`create_app`), sem banco: `create_engine` não abre conexão.
"""

import io

import pytest

from restaurant_hub.composition_root import wire_dependencies
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.email.console_sender import ConsoleSender
from restaurant_hub.shared.infrastructure.http.app import create_app

pytestmark = pytest.mark.unit


def test_default_de_app_env_e_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """O default falha fechado: um deploy que esquece a variável cai em `production`."""
    monkeypatch.delenv("APP_ENV", raising=False)

    assert Settings(_env_file=None).app_env == "production"


def test_app_env_fora_dos_valores_conhecidos_e_recusado() -> None:
    """Um erro de digitação (`prod`, `dev`) não vira um quarto ambiente silencioso."""
    with pytest.raises(ValueError, match="app_env"):
        Settings(_env_file=None, app_env="dev")  # type: ignore[arg-type]


def test_boot_em_production_sem_sender_real_falha_com_mensagem_clara() -> None:
    with pytest.raises(RuntimeError) as erro:
        wire_dependencies(Settings(_env_file=None, app_env="production"))

    mensagem = str(erro.value)
    assert "APP_ENV=production" in mensagem
    assert "ConsoleSender" in mensagem
    assert "APP_ENV=development" in mensagem


def test_create_app_em_production_sem_sender_real_nao_sobe() -> None:
    """O entrypoint real (`restaurant_hub.main` chama `create_app()`) para no boot."""
    with pytest.raises(RuntimeError, match="recusa subir com o ConsoleSender"):
        create_app(Settings(_env_file=None, app_env="production"))


def test_sender_injetado_sobe_em_production() -> None:
    """A trava é sobre o console, não sobre o ambiente: um sender real sobe."""
    outro = ConsoleSender(stream=io.StringIO())

    deps = wire_dependencies(Settings(_env_file=None, app_env="production"), email_sender=outro)

    assert deps.identity_invite_user._email_sender is outro


@pytest.mark.parametrize("ambiente", ["development", "test"])
def test_development_e_test_continuam_com_o_console_sender(ambiente: str) -> None:
    deps = wire_dependencies(Settings(_env_file=None, app_env=ambiente))  # type: ignore[arg-type]

    assert isinstance(deps.identity_invite_user._email_sender, ConsoleSender)
    assert isinstance(deps.identity_request_password_reset._email_sender, ConsoleSender)


@pytest.mark.parametrize("ambiente", ["production", "staging", ""])
def test_for_environment_recusa_todo_ambiente_fora_de_development_e_test(ambiente: str) -> None:
    """Lista de permitidos, não de proibidos: ambiente desconhecido também é recusado."""
    with pytest.raises(RuntimeError, match="recusa subir com o ConsoleSender"):
        ConsoleSender.for_environment(ambiente)


@pytest.mark.parametrize("ambiente", ["development", "test"])
def test_for_environment_devolve_o_console_sender_em_development_e_test(ambiente: str) -> None:
    assert isinstance(ConsoleSender.for_environment(ambiente), ConsoleSender)
