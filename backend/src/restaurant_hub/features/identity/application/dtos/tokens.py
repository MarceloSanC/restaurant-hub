"""Material de token que atravessa o `TokenIssuer`.

A separação entre `value` e `fingerprint` é o que permite revogar sem guardar
segredo: o cliente recebe o `value`, o banco guarda só o `fingerprint`. Um dump
do banco, portanto, não devolve nenhum refresh token utilizável (ADR 2.2.0001).

`AccessTokenClaims` carrega `session_id` para que uma checagem de introspecção na
Stage 2.4 possa, no futuro, fechar a janela residual entre revogar a sessão e o
access token expirar por conta própria — sem precisar mudar a forma deste port.
"""

from dataclasses import dataclass
from datetime import datetime

from restaurant_hub.features.identity.application.dtos.identifiers import SessionId
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.role import Role


@dataclass(frozen=True)
class IssuedRefreshToken:
    """Refresh token recém-emitido.

    Attributes:
        value: valor opaco entregue ao cliente — **nunca** persistido.
        fingerprint: derivação determinística do valor, essa sim persistida.
            Vale a lei do port: `issuer.fingerprint(value) == fingerprint`.
    """

    value: str
    fingerprint: str


@dataclass(frozen=True)
class AccessTokenClaims:
    """Conteúdo do access token a ser assinado pelo adapter de segurança (2.4).

    Attributes:
        subject: usuário dono do token.
        role: papel fixo, para o guard não precisar reconsultar o banco.
        tenant_id: tenant do usuário; `None` para `platform_admin`.
        session_id: sessão que originou o token.
        expires_at: instante de expiração do access token.
        act_subject: o `platform_admin` que age como dono numa sessão de acesso
            (claim `act` da RFC 8693 §4.1; ADR 0.0.0028), ou `None` numa sessão
            normal. Numa sessão de acesso o `subject` **é** o próprio admin — o
            token não se passa por um dono real —, o papel é `owner` e o tenant é
            o restaurante escolhido.

    Raises:
        ValueError: `act_subject` incoerente com o resto do token — diferente do
            `subject`, papel que não é `owner` ou tenant ausente. O decode do
            adapter traduz em `InvalidAccessTokenError`, então um token com `act`
            malformado é recusado como qualquer outro inválido.
    """

    subject: UserId
    role: Role
    tenant_id: RestaurantId | None
    session_id: SessionId
    expires_at: datetime
    act_subject: UserId | None = None

    def __post_init__(self) -> None:
        if self.act_subject is None:
            return
        if (
            self.act_subject != self.subject
            or self.role is not Role.OWNER
            or self.tenant_id is None
        ):
            msg = "claim act incoerente: acesso como dono exige sub=act.sub, owner e tenant"
            raise ValueError(msg)

    @property
    def acting_tenant_id(self) -> RestaurantId | None:
        """O tenant em que o admin age como dono, ou `None` numa sessão normal."""
        return self.tenant_id if self.act_subject is not None else None
