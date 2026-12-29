"""Erros da camada de aplicação do BC billing (ADR 3.9.0001).

Sob `BillingApplicationError`, o caso de uso que não pôde ser atendido. As regras da assinatura
são do domínio e sobem como estão.
"""

from restaurant_hub.shared.application.errors import ApplicationError


class BillingApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de billing que não são regra de negócio."""


class RestaurantNotFoundError(BillingApplicationError):
    """Restaurante que identity não conhece."""

    def __init__(self, tenant_id: str) -> None:
        super().__init__(f"restaurante não encontrado: {tenant_id!r}")


class CollectionNotFoundError(BillingApplicationError):
    """Cobrança recorrente que o provedor de pagamento não conhece."""

    def __init__(self, reference: str) -> None:
        super().__init__(f"cobrança recorrente não encontrada no provedor: {reference!r}")


# --- Stage 13.5: cadastro público (ADR 13.5.0002) ---


class TermsVersionOutdatedError(BillingApplicationError):
    """O aceite nomeia uma versão dos termos que não é a que está em vigor."""

    def __init__(self) -> None:
        super().__init__("os termos de uso mudaram: leia e aceite a versão atual")


class TooManySignupsError(BillingApplicationError):
    """A origem ou o e-mail passou do limite de tentativas.

    A mensagem não diz qual dos dois: dizer que foi o e-mail contaria a um estranho que alguém
    o usou há pouco.
    """

    def __init__(self) -> None:
        super().__init__("muitas tentativas de cadastro: espere uma hora e tente de novo")


class InvalidSignupLinkError(BillingApplicationError):
    """O link de confirmação não vale.

    Uma exceção só para link desconhecido, vencido, já usado, e para o e-mail que ganhou conta
    enquanto isso, sem dizer qual.
    """

    def __init__(self) -> None:
        super().__init__("link de confirmação inválido ou vencido")
