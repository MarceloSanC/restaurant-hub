"""Value objects dos módulos ligados por restaurante (Stage 13.6, ADR 13.6.0001).

`ProductModule` é o conjunto **fechado** de módulos do produto; `ModuleSettings` diz quais estão
ligados num restaurante. Desligar tira o módulo do menu e **não** é controle de acesso: as rotas
do módulo continuam respondendo a quem tem a permissão. A exceção é a rota sem login de ordering,
que não tem permissão a conferir e fecha com o módulo (ADR 11.4.0001 §4).

Um módulo novo é um membro de `ProductModule` e, se nascer ligado, de `_ENABLED_BY_DEFAULT`. O
restaurante que já gravou a sua escolha não tem o módulo novo na linha dele e recebe o default do
código (`from_stored`): nenhuma migration de dados.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from restaurant_hub.features.identity.domain.exceptions.errors import (
    MissingModuleError,
    RequiredModuleError,
    UnknownModuleError,
)


class ProductModule(StrEnum):
    """Um módulo do produto. O valor vai para o banco e para a API: não se renomeia."""

    SCHEDULING = "scheduling"
    TIMECLOCK = "timeclock"
    INVENTORY = "inventory"
    POS = "pos"
    ORDERING = "ordering"
    DELIVERY = "delivery"
    HUB = "hub"


# Os que têm tela hoje. Mesas e entregas nascem desligados até terem a sua.
# `ORDERING` fica fora também depois da tela: ligá-lo abre rotas sem login (ADR 11.4.0001 §4).
_ENABLED_BY_DEFAULT = frozenset(
    {
        ProductModule.SCHEDULING,
        ProductModule.TIMECLOCK,
        ProductModule.INVENTORY,
        ProductModule.POS,
        ProductModule.HUB,
    }
)

# A escala é o núcleo do produto e não se desliga, como já era na tela (ADR 0.0.0007 do frontend).
_REQUIRED = frozenset({ProductModule.SCHEDULING})


@dataclass(frozen=True)
class ModuleSettings:
    """Os módulos ligados de um restaurante; o que não está em `enabled` está desligado."""

    enabled: frozenset[ProductModule]

    def __post_init__(self) -> None:
        missing = _REQUIRED - self.enabled
        if missing:
            raise RequiredModuleError(min(missing).value)

    @classmethod
    def default(cls) -> "ModuleSettings":
        """A configuração de quem nunca gravou."""
        return cls(_ENABLED_BY_DEFAULT)

    @classmethod
    def from_choices(cls, choices: Mapping[str, bool]) -> "ModuleSettings":
        """A escolha **inteira** de quem edita: cada módulo conhecido, ligado ou desligado.

        Raises:
            UnknownModuleError: há um módulo fora do conjunto.
            MissingModuleError: falta um módulo do conjunto. Preencher com o default apagaria
                em silêncio a escolha gravada.
            RequiredModuleError: a escolha desliga um módulo que não se desliga.
        """
        known = {module.value for module in ProductModule}
        for name in choices:
            if name not in known:
                raise UnknownModuleError(name)
        for module in ProductModule:
            if module.value not in choices:
                raise MissingModuleError(module.value)
        return cls(frozenset(module for module in ProductModule if choices[module.value]))

    @classmethod
    def from_stored(cls, stored: Mapping[str, bool]) -> "ModuleSettings":
        """A escolha gravada, lida pelo conjunto de módulos **de hoje**.

        Módulo que a linha não conhece vale o default; o que a linha tem e o código não conhece
        mais é ignorado; o obrigatório vale ligado, diga a linha o que disser.
        """
        chosen = (m for m in ProductModule if stored.get(m.value, m in _ENABLED_BY_DEFAULT))
        return cls(frozenset(chosen) | _REQUIRED)

    def choices(self) -> dict[str, bool]:
        """Cada módulo do conjunto, na ordem dele, e se está ligado."""
        return {module.value: module in self.enabled for module in ProductModule}
