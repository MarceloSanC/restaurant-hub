"""Adapter de saída: `PosProductReader` sobre a fachada de pos.

**A aresta catalog → pos** (ADR 10.5.0001), na forma da de inventory sobre catalog: este pacote é o
único de catalog que importa pos, e só `pos.application.facade`, pelo par nomeado no contrato
`bc-independence`. As mensagens de pos passam adiante: a lei L-FD5 proíbe a chave nelas.
"""

from restaurant_hub.features.catalog.application.errors import (
    PosNotReadyError,
    PosUnavailableError,
    PosUnexpectedAnswerError,
)
from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import PosProduct
from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.pos.application.facade import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
    PosConnectionMissingError,
    PosProductFacade,
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
    SalesFeedUnavailableError,
)


class LocalPosProductReader:
    """O `PosProductReader` sobre a `PosProductFacade`, no mesmo processo."""

    def __init__(self, facade: PosProductFacade) -> None:
        self._facade = facade

    def list_products(self, tenant_id: TenantId) -> tuple[PosProduct, ...]:
        """Os produtos do PDV, com a falha traduzida para a língua de catalog."""
        try:
            found = self._facade.list_products(tenant_id)
        except (
            PosConnectionMissingError,
            CredentialUnreadableError,
            SalesFeedCredentialsRefusedError,
        ) as error:
            raise PosNotReadyError(str(error)) from error
        except (
            CredentialEncryptionNotConfiguredError,
            SalesFeedBusyError,
            SalesFeedUnavailableError,
        ) as error:
            raise PosUnavailableError(str(error)) from error
        except SalesFeedError as error:
            raise PosUnexpectedAnswerError(str(error)) from error
        return tuple(PosProduct(code=p.code, name=p.name, active=p.active) for p in found)
