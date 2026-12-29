"""Use case: o cadastro público está aberto, e com qual versão dos termos (issue #425).

**Público, sem ator**, como os dois do cadastro: quem pergunta é a tela de quem ainda não tem conta.
Só diz o que a configuração do servidor diz, e não lê o banco.
"""

from restaurant_hub.features.billing.application.dtos.results import SignupAvailabilityResult


class GetSignupAvailabilityUseCase:
    """Diz se `POST /signups` existe agora e qual versão dos termos ele aceita."""

    def __init__(self, *, enabled: bool, terms_version: str) -> None:
        self._enabled = enabled
        self._terms_version = terms_version

    def execute(self) -> SignupAvailabilityResult:
        """Fechado, a versão não sai: pode ser a de um texto que ainda não está em vigor."""
        return SignupAvailabilityResult(
            is_open=self._enabled, terms_version=self._terms_version if self._enabled else None
        )
