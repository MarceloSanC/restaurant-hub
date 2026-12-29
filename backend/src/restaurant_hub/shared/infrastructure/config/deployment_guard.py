"""Recusa subir fora de desenvolvimento com configuração de desenvolvimento.

Mesmo desenho da recusa do `ConsoleSender` (ADR 0.0.0030): o default serve ao
desenvolvimento, e um deploy que esquece a variável para no boot em vez de rodar
com ela (issue #329, ADR 0.0.0033).
"""

from urllib.parse import urlsplit

from restaurant_hub.shared.infrastructure.config.settings import LOCAL_ENVIRONMENTS, Settings


def refuse_local_configuration(settings: Settings) -> None:
    """Levanta `RuntimeError` com todos os problemas de uma vez.

    Mora no boot, e não num validator do `Settings`, porque as migrations e os
    scripts também montam `Settings` e não dependem destes campos.
    """
    if settings.app_env in LOCAL_ENVIRONMENTS:
        return

    problems = [
        f"CORS_ALLOWED_ORIGINS contém {origin!r}: use a origem https da SPA, sem curinga "
        "(ou deixe a variável vazia se a SPA e a API dividem a mesma origem)."
        for origin in settings.cors_allowed_origins
        if not origin.startswith("https://")
    ]
    base_url = urlsplit(settings.app_base_url)
    if base_url.scheme != "https" or not base_url.hostname:
        problems.append(
            f"APP_BASE_URL={settings.app_base_url!r}: use a URL https da SPA. É a base dos "
            "links de convite e de redefinição de senha, que levam um token."
        )
    if settings.asaas_api_key is not None and not (
        settings.asaas_api_key.get_secret_value().startswith("$aact_prod_")
    ):
        problems.append(
            "ASAAS_API_KEY não é uma chave de produção. No ambiente de testes do Asaas qualquer "
            "um paga com cartão de teste, e a assinatura seria estendida sem dinheiro."
        )
    if problems:
        raise RuntimeError(
            f"APP_ENV={settings.app_env}: a app recusa subir com configuração de "
            "desenvolvimento.\n- " + "\n- ".join(problems)
        )


def refuse_signup_without_terms(settings: Settings) -> None:
    """Levanta `RuntimeError` se o cadastro público está ligado sem a versão dos termos.

    Vale em todo ambiente: o aceite gravado sem versão não prova nada (ADR 13.5.0001).
    """
    if settings.signup_enabled and not settings.signup_terms_version.strip():
        raise RuntimeError(
            "SIGNUP_ENABLED=true sem SIGNUP_TERMS_VERSION: defina a versão dos termos de uso "
            "que o cadastro aceita."
        )


def refuse_half_payment_configuration(settings: Settings) -> None:
    """A chave e o token do Asaas vêm juntos ou não vêm, em qualquer ambiente (ADR 13.3.0002).

    Só a chave cobraria sem ouvir o pagamento; só o token ouviria avisos que não confere.
    """
    if (settings.asaas_api_key is None) != (settings.asaas_webhook_token is None):
        raise RuntimeError(
            "ASAAS_API_KEY e ASAAS_WEBHOOK_TOKEN precisam ser definidas juntas, ou nenhuma."
        )
