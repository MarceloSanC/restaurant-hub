"""Todo texto e toda lista que a API recebe no corpo têm teto (issue #451, ADR 0.0.0041).

O que se varre sai do documento OpenAPI da app real: campo novo, em rota nova ou velha, entra
sozinho. Cada um prova o teto de um dos dois jeitos:

- **no schema**, com `maxLength`, `maxItems` ou `maxProperties`, conferidos pelo framework;
- **no domínio** (`_NO_DOMINIO`), que diz o motivo da recusa. O conferidor de verdade recebe o mesmo
  texto curto e comprido, e só o comprido pode ser recusado: um conferidor que perca o teto reprova.

Ficam de fora o texto que o próprio formato limita (data, hora, UUID, valor de enum) e o do
endereço e dos cabeçalhos, que o servidor HTTP limita antes da app. O corpo que não é JSON tem teto
em bytes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from functools import cache
from typing import Any

import pytest

from restaurant_hub.features.billing.adapters.inbound.http.schemas import to_amount as to_payment
from restaurant_hub.features.billing.application.use_cases._payer import to_payer
from restaurant_hub.features.billing.domain.entities.signup import Signup
from restaurant_hub.features.billing.domain.value_objects.identifiers import (
    TenantId as BillingTenantId,
)
from restaurant_hub.features.catalog.adapters.inbound.http.schemas import to_price_amount
from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    TenantId as CatalogTenantId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.delivery.adapters.inbound.http.schemas import to_amount as to_due
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    TenantId as DeliveryTenantId,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    UnitId as DeliveryUnitId,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId, UnitId
from restaurant_hub.features.identity.domain.value_objects.new_password import NewPassword
from restaurant_hub.features.identity.domain.value_objects.person_name import PersonName
from restaurant_hub.features.inventory.adapters.inbound.http.schemas import to_factor, to_quantity
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    TenantId as InventoryTenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import SupplierItem
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId as OrderedProductId,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    TenantId as OrderingTenantId,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    UnitId as OrderingUnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.features.staff.adapters.inbound.http.schemas import to_weekly_hours
from restaurant_hub.features.staff.domain.value_objects.new_name import assert_new_name
from restaurant_hub.shared.application.errors import ApplicationError
from restaurant_hub.shared.domain.exceptions.base import DomainError
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app

pytestmark = pytest.mark.unit

_COMPRIDO = 100_000
_AGORA = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
_CNPJ = "12345678000195"
# O formato que já limita o texto.
_FORMATOS_LIMITADOS = frozenset({"date", "date-time", "time", "uuid"})


@dataclass(frozen=True)
class _Teto:
    """O conferidor do domínio, e como fazer um texto válido crescer."""

    confere: Callable[[str], object]
    inicio: str = ""
    letra: str = "n"
    curto: int = 1
    fim: str = ""

    def texto(self, tamanho: int) -> str:
        return f"{self.inicio}{self.letra * tamanho}{self.fim}"


def _signup(
    restaurant_name: str = "n", owner_name: str = "n", owner_email: str = "a@x.com"
) -> Signup:
    return Signup(
        tenant_id=BillingTenantId("t"),
        terms_version="1",
        accepted_at=_AGORA,
        link_fingerprint="f",
        expires_at=_AGORA,
        restaurant_name=restaurant_name,
        owner_name=owner_name,
        owner_email=owner_email,
    )


def _produto(name: str = "n", group: str | None = None) -> Product:
    return Product(id=ProductId("p"), tenant_id=CatalogTenantId("t"), name=name, group=group)


def _entrega(note: str) -> Delivery:
    return Delivery(
        id=DeliveryId("d"),
        tenant_id=DeliveryTenantId("t"),
        unit_id=DeliveryUnitId("u"),
        customer=Customer(name="n", address="r"),
        amount_due=AmountDue(Decimal(1)),
        created_at=_AGORA,
        note=note,
    )


_EMAIL = _Teto(Email, letra="a", fim="@x.com")
_PESSOA = _Teto(PersonName)
_SENHA = _Teto(NewPassword, curto=12)
_PRODUTO = _Teto(_produto)
_GRUPO = _Teto(lambda t: _produto(group=t))
_CODIGO_NO_PDV = _Teto(PosCode)
_ENTREGADOR = _Teto(
    lambda t: Courier(
        id=CourierId("c"),
        tenant_id=DeliveryTenantId("t"),
        unit_id=DeliveryUnitId("u"),
        name=t,
        phone=Phone("11987654321"),
    )
)
_TELEFONE = _Teto(Phone, letra="1", curto=11)
_ENTREGA = {
    "customer_name": _Teto(lambda t: Customer(name=t, address="r")),
    "address": _Teto(lambda t: Customer(name="n", address=t)),
    "customer_phone": _TELEFONE,
    "amount_due": _Teto(to_due, letra="1"),
    "note": _Teto(_entrega),
}
_MESA = _Teto(
    lambda t: DiningTable(
        id=DiningTableId("m"),
        tenant_id=OrderingTenantId("t"),
        unit_id=OrderingUnitId("u"),
        name=t,
        code=TableCode("a" * 32),
    )
)
_ITEM_DO_PEDIDO = _Teto(
    lambda t: OrderItem(
        product_id=OrderedProductId("p"),
        name="n",
        unit_price=Price(Decimal(1)),
        quantity=1,
        note=t,
    )
)
_FUNCIONARIO = _Teto(lambda t: assert_new_name("funcionário", t))
_FUNCAO = _Teto(lambda t: assert_new_name("função", t))
_INSUMO = _Teto(
    lambda t: Ingredient.create(
        id=IngredientId("i"), tenant_id=InventoryTenantId("t"), name=t, measure=Measure.KILOGRAM
    )
)
_QUANTIDADE = _Teto(to_quantity, letra="1")
_OBSERVACAO = _Teto(lambda t: EntryStamp(recorded_by="c", recorded_at=_AGORA, note=t))
_ITEM_DA_NOTA = {
    "supplier_tax_id": _Teto(lambda t: SupplierItem(t, "c", "un"), letra="1", curto=len(_CNPJ)),
    "item_code": _Teto(lambda t: SupplierItem(_CNPJ, t, "un")),
    "item_unit": _Teto(lambda t: SupplierItem(_CNPJ, "c", t)),
}

# Schema -> campo -> o teto no domínio.
_NO_DOMINIO: dict[str, dict[str, _Teto]] = {
    # identity
    "LoginRequest": {"email": _EMAIL},
    "RequestPasswordResetRequest": {"email": _EMAIL},
    "SetPasswordRequest": {"password": _SENHA},
    "CreateUserRequest": {"email": _EMAIL, "name": _PESSOA, "password": _SENHA},
    "InviteUserRequest": {"email": _EMAIL, "name": _PESSOA},
    "InviteOwnerRequest": {"email": _EMAIL, "name": _PESSOA},
    "CorrectOwnerEmailRequest": {"email": _EMAIL},
    "ChangeMyNameRequest": {"name": _PESSOA},
    "ProvisionRestaurantRequest": {
        "name": _Teto(lambda t: Restaurant.create(id=RestaurantId("r"), name=t))
    },
    "CreateUnitRequest": {
        "name": _Teto(
            lambda t: Unit.create(id=UnitId("u"), restaurant_id=RestaurantId("r"), name=t)
        )
    },
    "UpdateUnitRequest": {
        "name": _Teto(
            lambda t: Unit(id=UnitId("u"), restaurant_id=RestaurantId("r"), name="n").rename(t)
        )
    },
    # billing
    "SignupRequest": {
        "restaurant_name": _Teto(lambda t: _signup(restaurant_name=t)),
        "owner_name": _Teto(lambda t: _signup(owner_name=t)),
        "email": _EMAIL,
    },
    "PayerRequest": {
        "name": _Teto(lambda t: to_payer(t, _CNPJ, "a@x.com")),
        "tax_id": _Teto(lambda t: to_payer("n", t, "a@x.com"), letra="1", curto=len(_CNPJ)),
        "email": _Teto(lambda t: to_payer("n", _CNPJ, t), letra="a", fim="@x.com"),
    },
    "RecordPaymentRequest": {"amount": _Teto(to_payment, letra="1")},
    # catalog
    "CreateProductRequest": {"name": _PRODUTO, "group": _GRUPO, "pos_code": _CODIGO_NO_PDV},
    "UpdateProductRequest": {"name": _PRODUTO, "group": _GRUPO, "pos_code": _CODIGO_NO_PDV},
    "NewPosProductRequest": {"name": _PRODUTO, "group": _GRUPO, "pos_code": _CODIGO_NO_PDV},
    "PosProductLinkRequest": {"pos_code": _CODIGO_NO_PDV},
    "EditMenuItemRequest": {
        "price": _Teto(to_price_amount, letra="1"),
        "description": _Teto(
            lambda t: MenuItem(
                product_id=ProductId("p"), tenant_id=CatalogTenantId("t"), description=t
            )
        ),
    },
    # delivery
    "CreateCourierRequest": {"name": _ENTREGADOR, "phone": _TELEFONE},
    "UpdateCourierRequest": {"name": _ENTREGADOR, "phone": _TELEFONE},
    "CreateDeliveryRequest": _ENTREGA,
    "UpdateDeliveryRequest": _ENTREGA,
    # ordering
    "CreateTableRequest": {"name": _MESA},
    "UpdateTableRequest": {"name": _MESA},
    "OrderItemRequest": {"note": _ITEM_DO_PEDIDO},
    "CustomerOrderItemRequest": {"note": _ITEM_DO_PEDIDO},
    # pos
    "SavePosCredentialsRequest": {
        "access_key": _Teto(lambda t: PosCredentials(access_key=t, secret_key="s")),
        "secret_key": _Teto(lambda t: PosCredentials(access_key="a", secret_key=t)),
    },
    # staff
    "CreateEmployeeRequest": {"name": _FUNCIONARIO},
    "RenameEmployeeRequest": {"name": _FUNCIONARIO},
    "CreateJobFunctionRequest": {"name": _FUNCAO},
    "RenameJobFunctionRequest": {"name": _FUNCAO},
    "CreateLoginRequest": {"email": _EMAIL},
    "ExistingLoginRequest": {"email": _EMAIL},
    "FixedSchedulePayload": {"weekly_hours": _Teto(to_weekly_hours, letra="1")},
    # inventory
    "CreateIngredientRequest": {"name": _INSUMO},
    "RenameIngredientRequest": {"name": _INSUMO},
    "RecordMovementRequest": {"quantity": _QUANTIDADE, "note": _OBSERVACAO},
    "RecordCountRequest": {"counted_quantity": _QUANTIDADE, "note": _OBSERVACAO},
    "ReverseEntryRequest": {"note": _OBSERVACAO},
    "ReverseInvoiceRequest": {"note": _OBSERVACAO},
    "RecipeItemRequest": {"quantity": _QUANTIDADE},
    "SetReorderPointRequest": {"quantity": _QUANTIDADE},
    "LinkSupplierItemRequest": _ITEM_DA_NOTA | {"factor": _Teto(to_factor, letra="1")},
    "SetNotStockRequest": _ITEM_DA_NOTA,
}

# Corpo que não é JSON: quem o lê conta os bytes e responde 413 (`MAX_INVOICE_BYTES`,
# `MAX_FILE_BYTES`), com teste próprio em cada BC.
_CORPOS_BRUTOS = {
    ("/units/{unit_id}/invoices/preview", "application/xml"),
    ("/units/{unit_id}/invoices", "application/xml"),
    ("/units/{unit_id}/sales/imports", "text/csv"),
}


@cache
def _documento() -> dict[str, Any]:
    app = create_app(
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            app_env="test",
            database_url="postgresql+psycopg://x:x@localhost:1/x",
            jwt_secret_key="segredo-de-teste-dos-tetos-com-32-bytes-ou-mais",
            # As rotas que só existem com o cadastro ligado também são cobradas.
            signup_enabled=True,
            signup_terms_version="2027-01",
        )
    )
    return app.openapi()


def _sem_teto(no: dict[str, Any], schemas: dict[str, Any], onde: str = "?") -> set[str]:
    """`Schema.campo` de cada texto, lista e mapa sem teto no schema, em qualquer nível."""
    if "$ref" in no:
        nome = no["$ref"].rsplit("/", 1)[-1]
        return _sem_teto(schemas[nome], schemas, nome)
    achados: set[str] = set()
    for variante in ("anyOf", "oneOf", "allOf"):
        for parte in no.get(variante, []):
            achados |= _sem_teto(parte, schemas, onde)
    tipo = no.get("type")
    if tipo == "object":
        for campo, filho in no.get("properties", {}).items():
            achados |= _sem_teto(filho, schemas, f"{onde}.{campo}")
        extra = no.get("additionalProperties")
        if isinstance(extra, dict):
            achados |= _sem_teto(extra, schemas, f"{onde}{{}}")
            if "maxProperties" not in no:
                achados.add(onde)
    elif tipo == "array":
        achados |= _sem_teto(no["items"], schemas, f"{onde}[]")
        if "maxItems" not in no:
            achados.add(onde)
    elif tipo == "string":
        fechado = "enum" in no or "const" in no or no.get("format") in _FORMATOS_LIMITADOS
        if "maxLength" not in no and not fechado:
            achados.add(onde)
    return achados


def _corpos() -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (caminho.removeprefix("/api/v1"), midia, conteudo["schema"])
        for caminho, operacoes in _documento()["paths"].items()
        for operacao in operacoes.values()
        for midia, conteudo in operacao.get("requestBody", {}).get("content", {}).items()
    ]


def test_todo_texto_e_toda_lista_do_corpo_tem_teto() -> None:
    schemas = _documento()["components"]["schemas"]
    sem_teto: set[str] = set()
    for _, midia, schema in _corpos():
        if midia == "application/json":
            sem_teto |= _sem_teto(schema, schemas)

    # Faltando à direita: campo novo sem teto. Sobrando: campo que saiu ou ganhou teto no schema.
    assert sem_teto == {f"{s}.{c}" for s, campos in _NO_DOMINIO.items() for c in campos}


def test_todo_corpo_que_nao_e_json_esta_declarado() -> None:
    brutos = {(caminho, midia) for caminho, midia, _ in _corpos() if midia != "application/json"}

    assert brutos == _CORPOS_BRUTOS


@pytest.mark.parametrize(
    "teto",
    [
        pytest.param(teto, id=f"{schema}.{campo}")
        for schema, campos in _NO_DOMINIO.items()
        for campo, teto in campos.items()
    ],
)
def test_o_dominio_recusa_o_texto_comprido_e_so_pelo_tamanho(teto: _Teto) -> None:
    teto.confere(teto.texto(teto.curto))

    with pytest.raises((DomainError, ApplicationError)):
        teto.confere(teto.texto(_COMPRIDO))


@pytest.mark.parametrize(
    ("no", "esperado"),
    [
        ({"type": "string"}, {"S.x"}),
        ({"type": "string", "format": "password"}, {"S.x"}),
        ({"type": "string", "maxLength": 10}, set()),
        ({"type": "string", "format": "uuid"}, set()),
        ({"anyOf": [{"type": "string"}, {"type": "null"}]}, {"S.x"}),
        ({"type": "array", "items": {"type": "integer"}}, {"S.x"}),
        ({"type": "array", "maxItems": 3, "items": {"type": "string"}}, {"S.x[]"}),
        ({"type": "object", "additionalProperties": {"type": "boolean"}}, {"S.x"}),
        ({"$ref": "#/components/schemas/T"}, {"T.y"}),
    ],
)
def test_a_varredura_acha_o_campo_sem_teto(no: dict[str, Any], esperado: set[str]) -> None:
    """A guarda da varredura: sem isto, um caminhador que não acha nada passaria."""
    outros = {"T": {"type": "object", "properties": {"y": {"type": "string"}}}}

    assert _sem_teto({"type": "object", "properties": {"x": no}}, outros, "S") == esperado
