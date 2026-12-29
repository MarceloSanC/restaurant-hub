"""Port de saída: persistência de usuários, credenciais e vínculos de unidade.

Três decisões de forma que valem explicação, porque a Stage 2.3 implementa este
contrato e mudá-lo depois custa caro:

1. **`add` grava usuário, hash e vínculos numa só operação.** Na 2.3 os três são
   a mesma transação; separá-los em três chamadas convidaria a um usuário
   persistido sem credencial.
2. **`exists_by_email` é global, não escopado por tenant** (decisão de kickoff
   #2): o mesmo e-mail não pode existir em dois restaurantes. Existe *além* de
   `find_credentials_by_email` para que a checagem de unicidade não precise
   carregar o hash de uma credencial alheia.
3. **`list_memberships` não precisa filtrar** — quem casa `user_id` **e**
   `unit_id` é `User.can_view_unit`, no domínio. Um adapter que devolva vínculo
   de terceiro não abre buraco de visibilidade, e o teste prova isso.
"""

from collections.abc import Collection, Mapping, Sequence
from typing import Protocol

from restaurant_hub.features.identity.application.dtos.credentials import UserCredentials
from restaurant_hub.features.identity.application.dtos.identifiers import PasswordHash
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UserId,
)
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)


class UserRepository(Protocol):
    """Contrato de persistência da raiz de agregado `User` e do que a acompanha."""

    def add(
        self,
        user: User,
        password_hash: PasswordHash,
        memberships: Sequence[UnitMembership] = (),
    ) -> None:
        """Persiste usuário, credencial e vínculos como uma única unidade.

        **É inserção, não upsert.** Três violações distintas, três erros distintos
        (ADR 2.3.0003) — e a **ordem** das checagens faz parte do contrato:

        1. `user_id` já gravado levanta `UserAlreadyExistsError`, checado
           **antes** do e-mail. Re-gravar o mesmo usuário não é conflito de
           e-mail (o e-mail é dele), e reportá-lo como tal faria a 2.4 responder
           "e-mail já registrado" a uma requisição cujo e-mail está livre.
        2. E-mail já registrado por **outro** usuário levanta
           `EmailAlreadyRegisteredError`.
        3. Vínculo repetido na mesma escrita levanta
           `UnitMembershipAlreadyExistsError` — a tabela tem PK composta
           `(user_id, unit_id)`, então vínculo é relação, não multiconjunto.

        `EmailAlreadyRegisteredError` é o mesmo erro que `exists_by_email`
        antecipa. A checagem prévia do use case resolve o caso comum com uma
        mensagem melhor; esta regra é a garantia dura, que continua valendo sob
        concorrência, quando duas requisições passam pela checagem antes de
        qualquer uma gravar. Na 2.3 ela é o índice único global sobre o e-mail,
        cujo `IntegrityError` o adapter traduz para esta exceção.

        Sem essa regra no contrato, o fake sobrescreveria em silêncio e o
        Postgres levantaria — divergência que só apareceria no teste de contrato
        da 2.3.
        """
        ...

    def find_by_id(self, user_id: UserId) -> User | None:
        """Devolve o usuário, ou `None` se não existir."""
        ...

    def exists_by_email(self, email: Email) -> bool:
        """True se o e-mail já pertence a algum usuário, em **qualquer** tenant."""
        ...

    def find_credentials_by_email(self, email: Email) -> UserCredentials | None:
        """Devolve usuário + hash numa ida só, ou `None` se o e-mail não existir."""
        ...

    def set_password_hash(self, user_id: UserId, password_hash: PasswordHash) -> None:
        """Substitui o hash de senha do usuário (Stage 2.5).

        **É `UPDATE`, não upsert** — usuário inexistente levanta
        `UserNotFoundError` e **nada** é gravado. Criar a linha aqui seria pior
        que inútil: este método é alcançado por uma rota **pública**, a partir de
        um token de e-mail, e um upsert transformaria um token com `user_id`
        órfão numa conta nova, sem e-mail, sem papel e sem tenant.

        Toca **apenas** o hash. E-mail, papel e tenant não mudam por este
        caminho; quem redefine a própria senha não redefine quem é.

        Não revoga sessão nem invalida token: isso é decisão de quem orquestra
        (`SetPasswordWithTokenUseCase`, ADR 2.5.0003), e enterrá-la aqui faria
        toda futura troca de senha herdar um efeito colateral que o port não
        anuncia.
        """
        ...

    def list_memberships(self, user_id: UserId) -> tuple[UnitMembership, ...]:
        """Vínculos de unidade associados ao usuário."""
        ...

    def list_by_tenant(self, tenant_id: RestaurantId) -> tuple[User, ...]:
        """Todas as contas do restaurante, e nenhuma de outro (issue #328, ADR 0.0.0035).

        **Sem ordem prometida e sem filtro de visibilidade**, como
        `UnitRepository.list_by_restaurant`: quem lista ordena e aplica
        `User.can_view_account`. Restaurante desconhecido devolve `()`. A credencial
        não vem junto.
        """
        ...

    def list_memberships_by_tenant(self, tenant_id: RestaurantId) -> tuple[UnitMembership, ...]:
        """Os vínculos de todas as contas do restaurante, numa leitura só (issue #328).

        Existe para a listagem não fazer uma leitura por conta. Sem ordem prometida.
        """
        ...

    def lock_access_changes(self, tenant_id: RestaurantId) -> None:
        """Põe em fila as edições de acesso do restaurante (issue #328, ADR 0.0.0035).

        Chamado como primeira instrução de uma unidade de trabalho, espera a edição em
        curso do **mesmo** restaurante terminar e segura a vez até o fim da unidade. O
        que for lido depois é o estado que a edição anterior deixou — é o que faz "não
        sobra dono" valer com dois pedidos simultâneos. Outro restaurante não espera, e
        criar conta também não.

        Fora de uma unidade não protege nada: a vez dura só a própria chamada.
        """
        ...

    def list_names(
        self, tenant_id: RestaurantId, user_ids: Collection[UserId]
    ) -> Mapping[UserId, PersonName]:
        """O nome das contas pedidas que são do restaurante e têm nome (issue #437, ADR 0.0.0039).

        Uma leitura só, qualquer que seja o número de contas. A desativada entra: o histórico
        segue dizendo quem lançou. Conta sem nome, inexistente, de outro restaurante ou de
        restaurante nenhum fica de fora, sem distinção.
        """
        ...

    def update_access(self, user: User, memberships: Sequence[UnitMembership]) -> None:
        """Grava o papel da conta e **substitui** os vínculos dela (issue #328).

        **É `UPDATE`, não upsert, e o endereço é (restaurante, conta):** conta
        inexistente ou de outro restaurante levanta `UserNotFoundError`, e nada é
        gravado. Papel e vínculos vão juntos ou não vão. E-mail, credencial,
        restaurante e situação não mudam por aqui, qualquer que seja o valor na entidade.

        Não revoga sessão: decidir isso é de quem orquestra, como em
        `set_password_hash`.
        """
        ...

    def update_active(self, user: User) -> None:
        """Grava **só** se a conta está ativa, `user.is_active` (issue #259, ADR 0.0.0036).

        Mesmo endereço e mesma recusa de `update_access`: conta inexistente ou de outro
        restaurante levanta `UserNotFoundError`. Não revoga sessão, idem.
        """
        ...

    def update_email(self, user: User) -> None:
        """Grava **só** o e-mail de login, `user.email` (issue #451, ADR 0.0.0040).

        Mesmo endereço e mesma recusa de `update_access`: conta inexistente ou de outro
        restaurante levanta `UserNotFoundError`. E-mail de **outra** conta, em qualquer
        restaurante, levanta `EmailAlreadyRegisteredError`, como em `add`; o e-mail que a
        própria conta já tem não é conflito. Não invalida token: é de quem orquestra.
        """
        ...

    def set_name(self, user_id: UserId, name: PersonName | None) -> None:
        """Grava **só** o nome da conta; `None` apaga (issue #437, ADR 0.0.0039).

        É `UPDATE`, não upsert, como `set_password_hash`: conta inexistente levanta
        `UserNotFoundError`. O endereço é só a conta porque quem troca o nome é ela mesma, e o
        admin da plataforma não tem restaurante.
        """
        ...
