"""Port de saída: persistência de unidades (filiais).

A unidade referencia o restaurante por id (`restaurant_id`, que é o seu
`tenant_id`) — nunca por objeto, conforme ADR 2.1.0001.
"""

from typing import Protocol

from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
)


class UnitRepository(Protocol):
    """Contrato de persistência da raiz de agregado `Unit`."""

    def add(self, unit: Unit) -> None:
        """Persiste uma unidade nova.

        **É inserção, não upsert** (ADR 2.3.0003): id já gravado levanta
        `UnitAlreadyExistsError`, imposto pela PK da tabela na 2.3.
        """
        ...

    def update_timezone(self, unit: Unit) -> None:
        """Grava o fuso da unidade recebida sobre a linha dela (issue #236).

        **É `UPDATE`, não upsert, e o endereço é (restaurante, unidade).** Unidade
        inexistente, ou gravada sob outro restaurante que o da entidade recebida,
        levanta `UnitNotFoundError` e **nada** é gravado: o `restaurant_id` não é
        atualizável e uma escrita não atravessa tenants.

        **Grava só o fuso.** Nome e restaurante ficam como estão gravados, qualquer
        que seja o da entidade, como `set_password_hash` toca só o hash. Recebe a
        entidade, e não a chave solta, para que a chave gravada seja a que passou
        por `Unit.change_timezone`; o adapter não confere a base IANA.
        """
        ...

    def update_name(self, unit: Unit) -> None:
        """Grava o nome da unidade recebida, e só ele (issue #451, ADR 0.0.0032).

        O endereço e a recusa são os de `update_timezone`: `UPDATE` por (restaurante, unidade),
        `UnitNotFoundError` sem gravar nada quando a linha não existe. Uma escrita por campo:
        trocar o nome não desfaz uma troca de fuso feita por outra pessoa ao mesmo tempo.
        """
        ...

    def find_by_id(self, unit_id: UnitId) -> Unit | None:
        """Devolve a unidade, ou `None` se não existir."""
        ...

    def list_by_restaurant(self, restaurant_id: RestaurantId) -> tuple[Unit, ...]:
        """Todas as unidades do restaurante, e nenhuma de outro (issue #258, ADR 0.0.0026).

        **Sem ordem prometida:** quem precisa de ordem a impõe (a leitura da própria
        conta ordena por nome e id). Restaurante desconhecido devolve `()`, não erro — para
        quem pergunta, "nenhuma unidade" é a resposta. A leitura **não filtra por
        visibilidade**: decidir o que um usuário enxerga é do `User` (ADR 0.0.0020
        §Decision 3), e o use case aplica `User.can_view_unit` sobre o que vem daqui.
        """
        ...
