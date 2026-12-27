"""Leis L-LE1 e L-LE2 do `LoginEmailDirectory` (Stage 4.6, ADR 4.6.0001).

Parametrizada por implementação (fixture `diretorio` do `conftest.py`): o fake e o adapter
real, este ligado como no `composition_root` — sobre a `IdentityFacade` com os use cases reais
(issue #322) — e o repositório de usuários em memória; a leitura do Postgres por id é lei do
`UserRepository`, coberta pela suíte dele. O mundo é o mesmo: duas contas do tenant, uma de
outro tenant e um `platform_admin` sem tenant.
"""

import pytest

from restaurant_hub.features.scheduling.application.ports.out.login_email_directory import (
    LoginEmailDirectory,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId

pytestmark = pytest.mark.contract

_T1, _T2 = TenantId("t1"), TenantId("t2")


def test_l_le2_uma_entrada_por_conta_pedida_do_tenant(diretorio: LoginEmailDirectory) -> None:
    assert dict(diretorio.login_emails(_T1, frozenset({"user-ana", "user-ger"}))) == {
        "user-ana": "ana@example.com",
        "user-ger": "gerente@example.com",
    }
    assert dict(diretorio.login_emails(_T1, frozenset({"user-ana"}))) == {
        "user-ana": "ana@example.com"
    }
    assert dict(diretorio.login_emails(_T1, frozenset())) == {}


def test_l_le2_conta_desconhecida_e_omitida(diretorio: LoginEmailDirectory) -> None:
    assert dict(diretorio.login_emails(_T1, frozenset({"user-ana", "user-x"}))) == {
        "user-ana": "ana@example.com"
    }


def test_l_le1_conta_de_outro_tenant_ou_sem_tenant_e_omitida(
    diretorio: LoginEmailDirectory,
) -> None:
    pedidos = frozenset({"user-ana", "user-dani", "user-adm"})
    assert dict(diretorio.login_emails(_T1, pedidos)) == {"user-ana": "ana@example.com"}
    assert dict(diretorio.login_emails(_T2, pedidos)) == {"user-dani": "dani@example.com"}
