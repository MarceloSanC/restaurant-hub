"""Use case: abrir o restaurante de um cadastro público já confirmado, com o seu dono pendente.

É o `ProvisionRestaurantUseCase` sem o admin da plataforma (Stage 13.5, ADR 13.5.0001). As
diferenças são três:

- **não autoriza, porque não há ator.** Só a fachada o chama, e é exclusão nomeada do inventário
  do ADR 0.0.0020. A autoridade é o link que chegou ao e-mail do dono, e quem o confere é billing,
  antes de chamar;
- **o id do restaurante vem de fora**: billing já gravou com ele a assinatura em teste. Repetir a
  chamada com o mesmo id não abre outro restaurante, porque o id é a chave;
- **o link de definição de senha volta no result, e não por e-mail** (ADR 3.5.0002): quem chama
  acabou de provar que lê aquela caixa.

**O papel é o literal `Role.OWNER`, aqui**, como no provisionamento pelo admin (ADR 0.0.0014 §3).
Restaurante, dono e token são uma unidade de trabalho: ou os três, ou nenhum.
"""

from datetime import timedelta

from restaurant_hub.features.identity.application.dtos.commands import OpenRestaurantCommand
from restaurant_hub.features.identity.application.dtos.results import OpenedRestaurantResult
from restaurant_hub.features.identity.application.dtos.setup_tokens import SetupTokenPurpose
from restaurant_hub.features.identity.application.ports.out.password_hasher import (
    PasswordHasher,
)
from restaurant_hub.features.identity.application.ports.out.password_setup_token_repository import (
    PasswordSetupTokenRepository,
)
from restaurant_hub.features.identity.application.ports.out.restaurant_repository import (
    RestaurantRepository,
)
from restaurant_hub.features.identity.application.ports.out.setup_token_issuer import (
    SetupTokenIssuer,
)
from restaurant_hub.features.identity.application.ports.out.unit_of_work import UnitOfWork
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.application.use_cases._invitation import issue_setup_token
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import UserId
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class OpenRestaurantUseCase:
    """Cria o restaurante e o seu `owner` pendente, tudo ou nada, e devolve o link da senha."""

    def __init__(  # noqa: PLR0913 — grafo de dependências, não parâmetros de chamada
        self,
        restaurants: RestaurantRepository,
        users: UserRepository,
        hasher: PasswordHasher,
        tokens: PasswordSetupTokenRepository,
        token_issuer: SetupTokenIssuer,
        id_generator: IdGenerator,
        clock: Clock,
        invitation_ttl: timedelta,
        base_url: str,
        unit_of_work: UnitOfWork,
    ) -> None:
        self._restaurants = restaurants
        self._users = users
        self._hasher = hasher
        self._tokens = tokens
        self._token_issuer = token_issuer
        self._id_generator = id_generator
        self._clock = clock
        self._invitation_ttl = invitation_ttl
        self._base_url = base_url
        self._unit_of_work = unit_of_work

    def execute(self, command: OpenRestaurantCommand) -> OpenedRestaurantResult:
        """Abre o restaurante.

        Raises:
            InvalidNameError: nome do restaurante vazio.
            RestaurantAlreadyExistsError: o id já é de um restaurante.
            EmailAlreadyRegisteredError: o e-mail do dono já tem conta. Quem decide as duas
                últimas é o banco, dentro da unidade, e nada fica gravado.
        """
        restaurant = Restaurant.create(id=command.restaurant_id, name=command.name)
        owner = User(
            id=UserId(str(self._id_generator.next_id())),
            email=command.owner_email,
            role=Role.OWNER,
            tenant_id=restaurant.id,
            name=command.owner_name,
        )
        with self._unit_of_work.transaction():
            self._restaurants.add(restaurant)
            self._users.add(owner, self._hasher.unusable_hash(), ())
            invitation = issue_setup_token(
                self._token_issuer,
                self._id_generator,
                user_id=owner.id,
                purpose=SetupTokenPurpose.INVITATION,
                now=self._clock.now(),
                ttl=self._invitation_ttl,
                base_url=self._base_url,
            )
            self._tokens.add(invitation.record)
        return OpenedRestaurantResult(owner_id=owner.id, setup_link=invitation.link)
