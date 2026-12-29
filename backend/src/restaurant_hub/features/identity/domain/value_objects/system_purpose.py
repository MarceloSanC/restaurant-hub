"""Value object SystemPurpose — a finalidade de um ator de sistema (ADR 0.0.0037).

Comando agendado não tem usuário. Em vez de emprestar a conta de alguém ou de ganhar um
curinga, ele age por uma **finalidade**: conjunto fechado, em que cada uma tem o seu conjunto
fixo e mínimo de permissões, como `Role` tem o dele. A finalidade não é papel: não entra em
`Role`, não se grava em `users` e nenhuma conta a recebe.
"""

from enum import StrEnum

from restaurant_hub.features.identity.domain.value_objects.permission import Permission


class SystemPurpose(StrEnum):
    """Para que um comando sem usuário age num restaurante."""

    TIMECLOCK_SYNC = "timeclock_sync"
    SALES_SYNC = "sales_sync"
    TABLE_ORDER_SENDING = "table_order_sending"

    @property
    def permissions(self) -> frozenset[Permission]:
        """Conjunto fixo de permissões desta finalidade."""
        return _PURPOSE_PERMISSIONS[self]


# Mapa total finalidade -> permissões. Acrescentar membro é ato deliberado: há teste com a lista
# esperada explícita, como em `TENANT_WIDE_PERMISSIONS`. Só entra a permissão que o use case do
# comando exige — nunca a da plataforma, a de contas ou a do restaurante inteiro
# (`manage_platform`, `manage_users`, `manage_tenant`), que o mesmo teste proíbe.
#
# Uma permissão por finalidade, a do módulo do comando: `manage_attendance` (ponto, Stage 7.4) e
# `manage_sales` (vendas, Stage 10.1), como previu o ADR 0.0.0037 §Decision 3.
_PURPOSE_PERMISSIONS: dict[SystemPurpose, frozenset[Permission]] = {
    SystemPurpose.TIMECLOCK_SYNC: frozenset({Permission.MANAGE_ATTENDANCE}),
    SystemPurpose.SALES_SYNC: frozenset({Permission.MANAGE_SALES}),
    # Stage 11.5: levar ao PDV o pedido da mesa.
    SystemPurpose.TABLE_ORDER_SENDING: frozenset({Permission.OPERATE_ORDERING}),
}
