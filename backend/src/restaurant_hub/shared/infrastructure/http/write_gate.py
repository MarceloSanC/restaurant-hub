"""O ponto único que fecha a escrita do restaurante que só consulta (ADR 13.4.0001).

Roda antes de **toda** rota dos routers de feature (`app.py` o põe na inclusão), decide pelo
método HTTP e não conhece rota nenhuma além das de `OPEN_WRITES`. Quem responde se o restaurante
grava é injetado: este módulo não sabe o que é assinatura.

**Falha fechada para rota nova.** O restaurante vem do token. A escrita que chega sem um token
válido e não está em `OPEN_WRITES` recebe o 401 do próprio guard, então uma rota pública nova não
passa por aqui calada: ou entra na lista, com o motivo, ou não responde. Quem acusa a falta antes
do deploy é `tests/unit/test_write_gate_covers_every_route.py`.

Conta sem restaurante (o admin da plataforma) passa. O admin que age como dono traz o
restaurante no token e segue a regra dele.

É dependência, e não middleware, porque a rota casada só existe depois do roteamento, e porque a
leitura é síncrona: o FastAPI já a roda fora do laço de eventos.
"""

from collections.abc import Callable
from typing import Final

from fastapi import Request

# Os métodos seguros da RFC 9110 §9.2.1 que a API serve. Lista de permitidos: método novo nasce
# como escrita.
READ_METHODS: Final = frozenset({"GET", "HEAD", "OPTIONS"})

# As escritas que o restaurante suspenso continua fazendo, sem o prefixo da API, com o motivo.
# Entrar aqui é decisão de acesso. **Rota sem login que grava num restaurante** também entra,
# mas só se ela mesma perguntar `BillingWriteAccessFacade.accepts_writes`, e o motivo diz isso; a
# que tem de funcionar também para o suspenso diz por quê.
OPEN_WRITES: Final[dict[tuple[str, str], str]] = {
    ("POST", "/auth/login"): "entrar: sem isso ninguém consulta nem paga",
    ("POST", "/auth/refresh"): "continuar com a sessão aberta",
    ("POST", "/auth/logout"): "sair",
    ("POST", "/auth/password-reset-requests"): "pedir a troca da senha",
    ("POST", "/auth/password"): "trocar a senha pelo link recebido",
    ("POST", "/subscription/charges"): "pagar: é a saída da suspensão, e só o dono pede",
    (
        "POST",
        "/webhooks/asaas",
    ): "o provedor avisa do pagamento, sem conta nem token nosso",
    ("POST", "/signups"): "cadastro público: o restaurante ainda não existe",
    ("POST", "/signups/confirmations"): "cadastro público: é aqui que o restaurante nasce",
    ("POST", "/table-ordering/orders"): (
        "o cliente na mesa não tem token: o caso de uso pergunta `accepts_writes` pelo "
        "restaurante da mesa"
    ),
    ("PUT", "/courier-run/stops/{delivery_id}/outcome"): (
        "o entregador não tem token, e encerra só o que já está na rua: o suspenso não põe outra "
        "saída em rota, então isto não o deixa operar (ADR 12.4.0001)"
    ),
}


class WriteGate:
    """Dependência do FastAPI: deixa passar, ou recusa a escrita.

    Args:
        tenant_of: o restaurante do token da requisição; `None` se a conta não tem um. Levanta o
            401 de identity sem token válido.
        accepts_writes: se o restaurante pode gravar.
        confirm_account: relê a conta do token e levanta o 401 se ela não vale mais. Só roda
            antes de recusar: quem foi desativado recebe a resposta de sempre, que encerra a
            sessão, e não fica sabendo da assinatura (ADR 0.0.0036 §6).
        refusal: a exceção da recusa, que o BC dono traduz em HTTP.
    """

    def __init__(
        self,
        *,
        tenant_of: Callable[[Request], str | None],
        accepts_writes: Callable[[str], bool],
        confirm_account: Callable[[Request], object],
        refusal: Callable[[], Exception],
    ) -> None:
        self._tenant_of = tenant_of
        self._accepts_writes = accepts_writes
        self._confirm_account = confirm_account
        self._refusal = refusal

    def __call__(self, request: Request) -> None:
        if request.method in READ_METHODS:
            return
        # O modelo do endereço (`/units/{unit_id}/...`), como a rota o declara no router.
        if (request.method, request.scope["route"].path) in OPEN_WRITES:
            return
        tenant_id = self._tenant_of(request)
        if tenant_id is None or self._accepts_writes(tenant_id):
            return
        self._confirm_account(request)
        raise self._refusal()
