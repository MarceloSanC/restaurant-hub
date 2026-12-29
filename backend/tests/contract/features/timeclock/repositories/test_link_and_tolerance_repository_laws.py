"""L-LR1 a L-LR4 e L-TC1 a L-TC3, contra o fake e o Postgres."""

import pytest

from restaurant_hub.features.timeclock.application.errors import (
    ClockPersonAlreadyLinkedError,
    EmployeeAlreadyLinkedError,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.tolerance_config_repository import (
    ToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)
from tests.contract.features.timeclock.repositories.support import T1, T2, U1, U2

pytestmark = pytest.mark.contract


def _link(
    ref: str = "ref-a", employee: str = "ana", tenant: TenantId = T1, unit: UnitId = U1
) -> ClockPersonLink:
    return ClockPersonLink(tenant, unit, PersonRef(ref), EmployeeId(employee))


def test_l_lr1_l_lr2_um_para_um_e_repetir_nao_e_erro(links: ClockPersonLinkRepository) -> None:
    links.add(_link())
    links.add(_link())

    with pytest.raises(ClockPersonAlreadyLinkedError):
        links.add(_link(employee="bruno"))
    with pytest.raises(EmployeeAlreadyLinkedError):
        links.add(_link(ref="ref-b"))

    assert links.list_links(T1, U1) == (_link(),)


def test_l_lr1_as_duas_pontas_ocupadas_por_vinculos_diferentes(
    links: ClockPersonLinkRepository,
) -> None:
    links.add(_link("ref-a", "ana"))
    links.add(_link("ref-b", "bruno"))

    with pytest.raises(ClockPersonAlreadyLinkedError):
        links.add(_link("ref-a", "bruno"))


def test_l_lr3_a_mesma_pessoa_em_outra_unidade_e_outro_vinculo(
    links: ClockPersonLinkRepository,
) -> None:
    every = [_link(), _link(unit=U2), _link(tenant=T2)]
    for link in every:
        links.add(link)

    assert [links.list_links(link.tenant_id, link.unit_id) for link in every] == [
        (link,) for link in every
    ]


def test_l_lr4_remover_diz_se_havia_e_so_tira_aquele(links: ClockPersonLinkRepository) -> None:
    links.add(_link())
    links.add(_link("ref-b", "bruno"))
    links.add(_link(unit=U2))

    assert links.remove(T1, U1, PersonRef("ref-a")) is True
    assert links.remove(T1, U1, PersonRef("ref-a")) is False
    assert links.list_links(T1, U1) == (_link("ref-b", "bruno"),)
    assert links.list_links(T1, U2) == (_link(unit=U2),)
    links.add(_link("ref-c", "ana"))


def test_l_tc1_l_tc2_l_tc3_as_tolerancias(config: ToleranceConfigRepository) -> None:
    assert config.find_tolerances(T1) is None

    config.save_tolerances(T1, ToleranceConfig(10, 0))
    config.save_tolerances(T1, ToleranceConfig(0, 120))

    assert config.find_tolerances(T1) == ToleranceConfig(0, 120)
    assert config.find_tolerances(T2) is None
