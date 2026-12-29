"""Adapter Postgres de `ProductRepository` — L-PR1…L-PR6.

Recebe o `Engine` e abre a própria transação por método, como os de staff (concept 2.3 §7).

**A edição é otimista e atômica numa instrução** (L-PR4): `UPDATE … WHERE version = :anterior`.
De duas edições sobre a mesma versão, a segunda espera o lock da primeira, relê o predicado
(READ COMMITTED) e não casa mais. A versão atual é lida depois da recusa, só para informar.

**A unicidade do código é do índice** (L-PR3), traduzida pelo **nome** da constraint, nunca
pelo texto da mensagem. Constraint sem significado de negócio sobe intacta.

**A importação do PDV** (L-PR6) trava o restaurante contra outra importação e trava primeiro os
produtos que vai ligar. Assim ela nunca espera um produto enquanto segura um código, e não há
impasse com quem edita um deles.
"""

from collections.abc import Sequence
from typing import Final

from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.catalog.adapters.out.postgres import mappers
from restaurant_hub.features.catalog.adapters.out.postgres.tables import products
from restaurant_hub.features.catalog.application.errors import (
    PosCodeAlreadyUsedError,
    ProductAlreadyExistsError,
    ProductNotFoundError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode

_PRIMARY_KEY: Final = "pk_products"
_UNIQUE_POS_CODE: Final = "uq_products_tenant_pos_code"

# Prefixo da chave do lock da importação; o separador não cabe em identificador.
_IMPORT_LOCK_PREFIX: Final = "catalog.pos_import"
_LOCK_KEY_SEPARATOR: Final = "\x1f"

# L-PR5: a mesma ordem do fake, que ordena por ponto de código (ADR 3.3.0003).
_TOTAL_ORDER = (products.c.name.collate("C"), products.c.id.collate("C"))


class PostgresProductRepository:
    """Implementação PostgreSQL do port `ProductRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, product: Product) -> None:
        """`INSERT` puro, sem `ON CONFLICT` (L-PR1)."""
        try:
            with self._engine.begin() as connection:
                connection.execute(products.insert().values(**mappers.product_to_row(product)))
        except IntegrityError as error:
            raise _translate(error, product) from error

    def update(self, product: Product) -> None:
        """Grava sobre a versão anterior; `id` e `tenant_id` só no `WHERE` (L-PR2, L-PR4)."""
        columns = mappers.product_to_row(product)
        del columns["id"], columns["tenant_id"]
        expected_version = product.version - 1
        address = (products.c.tenant_id == product.tenant_id, products.c.id == product.id)
        try:
            with self._engine.begin() as connection:
                written = connection.execute(
                    products.update()
                    .where(*address, products.c.version == expected_version)
                    .values(**columns)
                )
                if written.rowcount == 1:
                    return
                current_version = connection.execute(
                    select(products.c.version).where(*address)
                ).scalar_one_or_none()
        except IntegrityError as error:
            raise _translate(error, product) from error
        if current_version is None:
            raise ProductNotFoundError(product.id)
        raise ProductVersionConflictError(expected_version, current_version)

    def import_products(
        self, tenant_id: TenantId, new: Sequence[Product], linked: Sequence[Product]
    ) -> frozenset[ProductId]:
        """L-PR6 — liga os que existem e insere os novos; o que não cabe fica de fora."""
        key = _LOCK_KEY_SEPARATOR.join((_IMPORT_LOCK_PREFIX, tenant_id))
        written: set[ProductId] = set()
        with self._engine.begin() as connection:
            connection.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))
            versions = {
                row.id: row.version
                for row in connection.execute(
                    select(products.c.id, products.c.version)
                    .where(
                        products.c.tenant_id == tenant_id,
                        products.c.id.in_([product.id for product in linked]),
                    )
                    .order_by(products.c.id)
                    .with_for_update()
                )
            }
            for product in linked:
                if versions.get(product.id) == product.version - 1 and _link(connection, product):
                    written.add(product.id)
            if new:
                inserted = connection.scalars(
                    insert(products)
                    .values([mappers.product_to_row(product) for product in new])
                    .on_conflict_do_nothing()
                    .returning(products.c.id)
                )
                written.update(ProductId(product_id) for product_id in inserted)
        return frozenset(written)

    def find_by_id(self, tenant_id: TenantId, product_id: ProductId) -> Product | None:
        """O produto do tenant, ou `None` (L-PR2)."""
        with self._engine.connect() as connection:
            row = connection.execute(
                select(products).where(
                    products.c.tenant_id == tenant_id, products.c.id == product_id
                )
            ).one_or_none()
        return mappers.row_to_product(row) if row is not None else None

    def list_by_tenant(
        self, tenant_id: TenantId, *, include_inactive: bool, limit: int | None, offset: int
    ) -> tuple[Product, ...]:
        """Uma página dos produtos do tenant, na ordem total (L-PR5)."""
        statement = select(products).where(products.c.tenant_id == tenant_id)
        if not include_inactive:
            statement = statement.where(products.c.active)
        with self._engine.connect() as connection:
            rows = connection.execute(
                statement.order_by(*_TOTAL_ORDER).limit(limit).offset(offset)
            ).all()
        return tuple(mappers.row_to_product(row) for row in rows)

    def list_by_ids(
        self, tenant_id: TenantId, product_ids: frozenset[ProductId]
    ) -> tuple[Product, ...]:
        """Os produtos pedidos que são do tenant (L-PR2)."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(products)
                .where(products.c.tenant_id == tenant_id, products.c.id.in_(product_ids))
                .order_by(*_TOTAL_ORDER)
            ).all()
        return tuple(mappers.row_to_product(row) for row in rows)

    def list_by_pos_codes(
        self, tenant_id: TenantId, pos_codes: frozenset[PosCode]
    ) -> tuple[Product, ...]:
        """Os produtos do tenant com um dos códigos (L-PR3)."""
        codes = [code.value for code in pos_codes]
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(products)
                .where(products.c.tenant_id == tenant_id, products.c.pos_code.in_(codes))
                .order_by(*_TOTAL_ORDER)
            ).all()
        return tuple(mappers.row_to_product(row) for row in rows)


def _link(connection: Connection, product: Product) -> bool:
    """Grava só o código e a versão do produto já travado; `False` se o código tem dono."""
    code = product.pos_code
    try:
        with connection.begin_nested():
            connection.execute(
                products.update()
                .where(products.c.tenant_id == product.tenant_id, products.c.id == product.id)
                .values(pos_code=code.value if code else None, version=product.version)
            )
    except IntegrityError as error:
        if isinstance(_translate(error, product), PosCodeAlreadyUsedError):
            return False
        raise
    return True


def _translate(error: IntegrityError, product: Product) -> Exception:
    """A exceção de aplicação da constraint violada, ou o próprio erro."""
    diag = getattr(error.orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    if constraint == _UNIQUE_POS_CODE and product.pos_code is not None:
        return PosCodeAlreadyUsedError(product.pos_code.value)
    if constraint == _PRIMARY_KEY:
        return ProductAlreadyExistsError(product.id)
    return error
