"""As fontes que a configuração do servidor declara (ADR 7.4.0001).

Um só objeto responde às duas perguntas, para não haver duas listas: quais relógios a unidade
tem (`ClockSourceCatalog`) e como chegar a cada um (`resolve`, que o adapter do RHiD recebe).
A credencial só sai por `resolve`.
"""

import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import SecretStr

from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import (
    AfdRoute,
    RhidCredentials,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidSourceConfig,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ConfiguredClockSource,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockSourceRef,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    TenantId,
    UnitId,
)


class SourceDeclaration(Protocol):
    """Uma fonte como a configuração do servidor a declara.

    Forma, e não o tipo de `Settings`: adapter de feature não importa a infraestrutura
    (LAYOUT §3), e quem entrega os objetos é o `composition_root`.
    """

    @property
    def tenant_id(self) -> str: ...
    @property
    def unit_id(self) -> str: ...
    @property
    def source_id(self) -> str: ...
    @property
    def name(self) -> str: ...
    @property
    def email(self) -> SecretStr: ...
    @property
    def password(self) -> SecretStr: ...
    @property
    def domain(self) -> str | None: ...
    @property
    def equipment_id(self) -> int: ...
    @property
    def route(self) -> Literal["device", "collector"]: ...
    @property
    def clock_device_ids(self) -> frozenset[int]: ...


@dataclass(frozen=True)
class ConfiguredRhidSource:
    """Um relógio do RHiD: de qual unidade é, como se chama e como chegar a ele."""

    tenant_id: str
    unit_id: str
    source_id: str
    name: str
    config: RhidSourceConfig


class ConfiguredSources:
    """Implementa `ClockSourceCatalog` e resolve a configuração do RHiD.

    Recusa a declaração incoerente ao ser montado, e não na primeira sincronização:

    - identificador repetido no restaurante: um cursor serviria a dois relógios (L-CS2);
    - o mesmo equipamento em duas fontes do restaurante: as marcações dele entrariam duas
      vezes, ou na unidade errada.
    """

    def __init__(self, sources: Iterable[ConfiguredRhidSource]) -> None:
        self._sources = tuple(sources)
        self._by_address: dict[tuple[str, str], RhidSourceConfig] = {}
        equipment: set[tuple[str, str, int]] = set()
        for source in self._sources:
            address = (source.tenant_id, source.source_id)
            if address in self._by_address:
                raise ValueError(f"fonte de ponto repetida no restaurante: {source.source_id!r}")
            device = (source.tenant_id, source.config.route.name, source.config.equipment_id)
            if device in equipment:
                raise ValueError(
                    f"a fonte de ponto {source.source_id!r} repete o equipamento de outra"
                )
            self._by_address[address] = source.config
            equipment.add(device)

    @classmethod
    def from_declarations(cls, declared: Iterable[SourceDeclaration]) -> "ConfiguredSources":
        """As fontes de `TIMECLOCK_SOURCES`."""
        return cls(
            ConfiguredRhidSource(
                tenant_id=source.tenant_id,
                unit_id=source.unit_id,
                source_id=source.source_id,
                name=source.name,
                config=RhidSourceConfig(
                    credentials=RhidCredentials(
                        email=source.email.get_secret_value(),
                        password=source.password.get_secret_value(),
                        domain=source.domain,
                    ),
                    equipment_id=source.equipment_id,
                    route=AfdRoute[source.route.upper()],
                    clock_device_ids=source.clock_device_ids,
                ),
            )
            for source in declared
        )

    def list_unit_sources(
        self, tenant_id: TenantId, unit_id: UnitId
    ) -> tuple[ConfiguredClockSource, ...]:
        """L-CS1."""
        return tuple(
            ConfiguredClockSource(ClockSourceId(source.source_id), source.name)
            for source in self._sources
            if (source.tenant_id, source.unit_id) == (tenant_id, unit_id)
        )

    def resolve(self, source: ClockSourceRef) -> RhidSourceConfig | None:
        """A configuração da fonte daquele restaurante, ou `None` (L-TR5)."""
        return self._by_address.get((source.tenant_id, source.source_id))

    def person_key(self, declared: SecretStr) -> bytes:
        """O segredo dos códigos de pessoa, de `TIMECLOCK_PERSON_KEY`.

        Sem fonte nenhum código é gerado, e uma chave sorteada serve: a app sobe sem a
        variável. Com fonte, a falta dela para o boot, porque uma chave sorteada a cada boot
        trocaria o código de todo mundo.

        Raises:
            ValueError: há fonte e a chave falta. A curta, quem recusa é o adapter do RHiD.
        """
        if key := declared.get_secret_value():
            return key.encode()
        if self._sources:
            raise ValueError(
                "TIMECLOCK_SOURCES declara relógio de ponto e TIMECLOCK_PERSON_KEY está vazia: "
                "gere um segredo de 32 bytes ou mais e guarde-o"
            )
        return secrets.token_bytes(32)
