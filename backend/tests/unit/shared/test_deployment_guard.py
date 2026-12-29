"""Fora de development/test, o boot recusa CORS aberto e link sem https (ADR 0.0.0033)."""

import io
from typing import Any

import pytest

from restaurant_hub.shared.infrastructure.config.deployment_guard import (
    refuse_local_configuration,
    refuse_signup_without_terms,
)
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.email.console_sender import ConsoleSender
from restaurant_hub.shared.infrastructure.http.app import create_app

pytestmark = pytest.mark.unit

_SAFE: dict[str, Any] = {
    "app_env": "production",
    "cors_allowed_origins": ("https://app.example.com",),
    "app_base_url": "https://app.example.com",
}


@pytest.fixture(autouse=True)
def _sem_variaveis_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CORS_ALLOWED_ORIGINS", "APP_BASE_URL", "SIGNUP_ENABLED", "SIGNUP_TERMS_VERSION"):
        monkeypatch.delenv(name, raising=False)


def _settings(**overrides: Any) -> Settings:  # noqa: ANN401
    return Settings(**{"_env_file": None, **overrides})


def test_defaults_em_production_param_no_boot_com_os_dois_problemas() -> None:
    """O entrypoint real: um deploy que esquece as variáveis não sobe."""
    with pytest.raises(RuntimeError) as error:
        create_app(
            _settings(app_env="production"), email_sender=ConsoleSender(stream=io.StringIO())
        )

    message = str(error.value)
    assert "APP_ENV=production" in message
    assert "CORS_ALLOWED_ORIGINS" in message
    assert "APP_BASE_URL" in message


def test_production_com_https_sobe() -> None:
    assert create_app(_settings(**_SAFE), email_sender=ConsoleSender(stream=io.StringIO()))


def test_production_sem_origem_cruzada_e_aceita() -> None:
    refuse_local_configuration(_settings(**{**_SAFE, "cors_allowed_origins": ()}))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cors_allowed_origins", "*"),
        ("cors_allowed_origins", "https://app.example.com,*"),
        ("cors_allowed_origins", "http://app.example.com"),
        ("app_base_url", "http://app.example.com"),
        ("app_base_url", "https://"),
        ("app_base_url", ""),
    ],
)
def test_production_recusa_curinga_e_url_sem_https(field: str, value: str) -> None:
    with pytest.raises(RuntimeError, match=field.upper()):
        refuse_local_configuration(_settings(**{**_SAFE, field: value}))


@pytest.mark.parametrize("environment", ["development", "test"])
def test_development_e_test_aceitam_curinga_e_http(environment: str) -> None:
    refuse_local_configuration(
        _settings(app_env=environment, cors_allowed_origins="*", app_base_url="http://localhost")
    )


@pytest.mark.parametrize("versao", ["", "  "])
def test_cadastro_ligado_sem_versao_dos_termos_para_no_boot_em_todo_ambiente(versao: str) -> None:
    """O entrypoint real: um aceite sem versão não provaria nada (ADR 13.5.0001)."""
    with pytest.raises(RuntimeError, match="SIGNUP_TERMS_VERSION"):
        create_app(
            _settings(app_env="test", signup_enabled=True, signup_terms_version=versao),
            email_sender=ConsoleSender(stream=io.StringIO()),
        )


def test_cadastro_desligado_ou_com_versao_sobe() -> None:
    refuse_signup_without_terms(_settings())
    refuse_signup_without_terms(_settings(signup_enabled=True, signup_terms_version="2027-01"))
