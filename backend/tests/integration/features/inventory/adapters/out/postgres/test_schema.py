"""O schema de inventory no catálogo do Postgres, e as garantias do banco sem o adapter."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import CheckConstraint, Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.integrity_errors import violates
from restaurant_hub.features.inventory.adapters.out.postgres.tables import (
    ingredients,
    inventory_metadata,
    invoice_not_stock_items,
    invoices,
    recipe_items,
    recipes,
    reorder_points,
    sales_depletions,
    stock_alert_subscriptions,
    stock_entries,
    supplier_item_links,
)
from tests.contract.features.inventory.support import ingredient

pytestmark = pytest.mark.integration

_INSUMO: dict[str, Any] = {"id": "i1", "tenant_id": "t1", "name": "Tomate", "measure": "kg"}
_ALHO = {**_INSUMO, "name": "Alho"}
_ENTRADA: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "ingredient_id": "i1",
    "number": 1,
    "kind": "receipt",
    "delta": Decimal(2),
    "balance_after": Decimal(2),
    "recorded_by": "ana",
    "recorded_at": datetime(2026, 12, 28, tzinfo=UTC),
    "note": None,
    "reverses": None,
    "invoice_id": None,
    "invoice_item": None,
    "sales_day": None,
    "sales_revision": None,
    "request_key": None,
}
_ESTORNO = {**_ENTRADA, "number": 2, "kind": "reversal", "delta": -2, "balance_after": 0}
_NOTA: dict[str, Any] = {
    "id": "n1",
    "tenant_id": "t1",
    "unit_id": "u1",
    "access_key": "chave",
    "supplier_tax_id": "11222333000181",
    "supplier_name": "Hortifruti",
    "issued_at": _ENTRADA["recorded_at"],
    "received_by": "ana",
    "received_at": _ENTRADA["recorded_at"],
    "reversed_by": None,
    "reversed_at": None,
}
_NOTA_ESTORNADA = {**_NOTA, "reversed_by": "bia", "reversed_at": _ENTRADA["recorded_at"]}
_DE_NOTA = {**_ENTRADA, "kind": "invoice", "invoice_id": "n1", "invoice_item": 1}
_LIGACAO: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "supplier_tax_id": "11222333000181",
    "item_code": "TOM-01",
    "item_unit": "CX",
    "ingredient_id": "i1",
    "factor": Decimal("0.000001"),
}
_FRETE: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "invoice_id": "n1",
    "item_number": 2,
    "item_code": "FRETE",
    "item_unit": "UN",
    "description": "FRETE ENTREGA",
    "sold_quantity": Decimal(1),
    "total": Decimal("35.00"),
}

_DIA: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "day": date(2026, 12, 27),
    "revision": 1,
    "first_depleted_at": _ENTRADA["recorded_at"],
    "depleted_by": "ana",
    "depleted_at": _ENTRADA["recorded_at"],
}
_VENDA = {
    **_ENTRADA,
    "kind": "sale",
    "delta": -2,
    "balance_after": -2,
    "sales_day": _DIA["day"],
    "sales_revision": 1,
}


def test_a_migration_criou_as_colunas_e_os_nomes_de_tables_py(engine: Engine) -> None:
    with engine.connect() as conexao:
        contexto = MigrationContext.configure(
            conexao,
            opts={
                "compare_type": True,
                "include_object": lambda _objeto, nome, tipo, _refletido, _outro: (
                    tipo != "table" or nome in inventory_metadata.tables
                ),
            },
        )
        assert compare_metadata(contexto, inventory_metadata) == []
        nomes = {
            linha[0]
            for linha in conexao.execute(
                text(
                    "SELECT conname FROM pg_constraint WHERE contype <> 'n' "
                    "AND conrelid = ANY(CAST(:tabelas AS regclass[]))"
                ),
                {"tabelas": list(inventory_metadata.tables)},
            )
        }
    declarados = {
        str(c.name) for tabela in inventory_metadata.tables.values() for c in tabela.constraints
    }
    assert nomes == declarados


def _definicoes(conexao: Connection, tabela: str) -> dict[str, str]:
    linhas = conexao.execute(
        text(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE contype = 'c' AND conrelid = to_regclass(:tabela)"
        ),
        {"tabela": tabela},
    )
    return {linha[0]: linha[1] for linha in linhas}


def test_as_check_do_banco_sao_as_de_tables_py(banco_limpo: Engine) -> None:
    """A mesma `CHECK`, recriada do texto de `tables.py`, tem a mesma definição no catálogo."""
    with banco_limpo.connect() as conexao:
        for tabela in inventory_metadata.sorted_tables:
            do_banco = _definicoes(conexao, f"public.{tabela.name}")
            conexao.execute(text("CREATE SCHEMA espelho"))
            conexao.execute(text("SET LOCAL search_path TO espelho"))
            inventory_metadata.create_all(conexao)
            declaradas = _definicoes(conexao, f"espelho.{tabela.name}")
            conexao.rollback()
            assert do_banco == declaradas
            assert bool(do_banco) == any(isinstance(c, CheckConstraint) for c in tabela.constraints)


def _grava(conexao: Connection, *linhas: dict[str, Any]) -> None:
    conexao.execute(ingredients.insert().values(_INSUMO))
    conexao.execute(invoices.insert().values(_NOTA))
    conexao.execute(sales_depletions.insert().values(_DIA))
    for linha in linhas:
        conexao.execute(stock_entries.insert().values(linha))


def test_as_linhas_legais_entram(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as conexao:
        _grava(
            conexao,
            _ENTRADA,
            {**_ESTORNO, "reverses": 1},
            {**_ENTRADA, "number": 3, "kind": "loss", "delta": -1, "balance_after": -1},
            {**_ENTRADA, "number": 4, "kind": "count", "delta": 1, "balance_after": 0},
            {**_DE_NOTA, "number": 5},
            {**_DE_NOTA, "number": 6, "invoice_item": 2, "balance_after": 4},
            {**_VENDA, "number": 7},
            {**_VENDA, "number": 8, "sales_revision": 2},
            {**_ENTRADA, "number": 9, "request_key": "k1"},
            {**_ENTRADA, "number": 10, "request_key": "k2"},
            {**_ENTRADA, "unit_id": "u2", "request_key": "k1"},
        )


@pytest.mark.parametrize(
    ("linhas", "constraint"),
    [
        ([{**_ENTRADA, "ingredient_id": "i2"}], "fk_stock_entries_ingredient"),
        ([{**_ENTRADA, "tenant_id": "t2"}], "fk_stock_entries_ingredient"),
        ([_ENTRADA, _ENTRADA], "pk_stock_entries"),
        ([{**_ENTRADA, "number": 0}], "ck_stock_entries_number_positive"),
        ([{**_ENTRADA, "balance_after": 3}], "ck_stock_entries_first_from_zero"),
        ([{**_ENTRADA, "kind": "gift"}], "ck_stock_entries_kind_known"),
        ([{**_ENTRADA, "delta": -2, "balance_after": -2}], "ck_stock_entries_delta_matches_kind"),
        ([{**_ENTRADA, "kind": "loss"}], "ck_stock_entries_delta_matches_kind"),
        (
            [{**_ENTRADA, "kind": "count", "delta": -2, "balance_after": -2}],
            "ck_stock_entries_delta_matches_kind",
        ),
        ([_ENTRADA, _ESTORNO], "ck_stock_entries_reverses_iff_reversal"),
        ([_ENTRADA, {**_ESTORNO, "reverses": 9}], "fk_stock_entries_reverses"),
        (
            [_ENTRADA, {**_ESTORNO, "reverses": 1}, {**_ESTORNO, "reverses": 1, "number": 3}],
            "uq_stock_entries_reverses",
        ),
        ([{**_DE_NOTA, "delta": -2, "balance_after": -2}], "ck_stock_entries_delta_matches_kind"),
        ([{**_ENTRADA, "kind": "invoice"}], "ck_stock_entries_invoice_iff_kind"),
        ([{**_DE_NOTA, "kind": "receipt"}], "ck_stock_entries_invoice_iff_kind"),
        ([{**_DE_NOTA, "invoice_item": None}], "ck_stock_entries_invoice_iff_kind"),
        ([{**_ENTRADA, "invoice_item": 1}], "ck_stock_entries_invoice_iff_kind"),
        ([{**_DE_NOTA, "invoice_id": "n2"}], "fk_stock_entries_invoice"),
        ([{**_DE_NOTA, "unit_id": "u2"}], "fk_stock_entries_invoice"),
        ([_DE_NOTA, {**_DE_NOTA, "number": 2}], "uq_stock_entries_invoice_item"),
        ([{**_VENDA, "delta": 2, "balance_after": 2}], "ck_stock_entries_delta_matches_kind"),
        ([{**_VENDA, "kind": "loss"}], "ck_stock_entries_sales_day_iff_kind"),
        (
            [{**_VENDA, "sales_day": None, "sales_revision": None}],
            "ck_stock_entries_sales_day_iff_kind",
        ),
        ([{**_VENDA, "sales_revision": None}], "ck_stock_entries_sales_day_iff_kind"),
        ([{**_ENTRADA, "sales_revision": 1}], "ck_stock_entries_sales_day_iff_kind"),
        ([{**_VENDA, "sales_day": date(2026, 12, 26)}], "fk_stock_entries_sales_day"),
        ([{**_VENDA, "unit_id": "u2"}], "fk_stock_entries_sales_day"),
        # A mesma baixa do dia não entra duas vezes no livro.
        ([_VENDA, {**_VENDA, "number": 2}], "uq_stock_entries_sales_day"),
        (
            [{**_ENTRADA, "request_key": "k1"}, {**_ENTRADA, "number": 2, "request_key": "k1"}],
            "uq_stock_entries_request",
        ),
    ],
)
def test_a_linha_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, linhas: list[dict[str, Any]], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava(conexao, *linhas)

    assert violates(excinfo.value, constraint), excinfo.value


@pytest.mark.parametrize(
    ("operacao", "constraint"),
    [
        (
            lambda c: c.execute(ingredients.insert().values([_INSUMO, _ALHO])),
            "pk_ingredients",
        ),
        (
            lambda c: c.execute(ingredients.insert().values({**_INSUMO, "measure": "lb"})),
            "ck_ingredients_measure_known",
        ),
    ],
)
def test_o_cadastro_e_protegido_pelo_banco(
    banco_limpo: Engine, operacao: Callable[[Connection], object], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        operacao(conexao)

    assert violates(excinfo.value, constraint), excinfo.value


def test_insumo_com_lancamento_nao_se_apaga_nem_por_fora_do_adapter(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as conexao:
        _grava(conexao, _ENTRADA)

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(ingredients.delete())

    assert violates(excinfo.value, "fk_stock_entries_ingredient")


def test_violacao_sem_traducao_sobe_intacta(banco_limpo: Engine) -> None:
    """Id repetido é defeito do gerador, e não nome repetido: o repositório não o disfarça."""
    repository = PostgresIngredientRepository(banco_limpo)
    repository.add(ingredient("i1", "Tomate"))

    with pytest.raises(IntegrityError) as excinfo:
        repository.add(ingredient("i1", "Alho"))

    assert violates(excinfo.value, "pk_ingredients")


def test_a_chave_de_acesso_vale_uma_vez_entre_as_nao_estornadas(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as conexao:
        for linha in (
            _NOTA_ESTORNADA,
            {**_NOTA_ESTORNADA, "id": "n2"},
            {**_NOTA, "id": "n3"},
            {**_NOTA, "id": "n4", "tenant_id": "t2"},
        ):
            conexao.execute(invoices.insert().values(linha))

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(invoices.insert().values({**_NOTA, "id": "n5", "unit_id": "u2"}))

    assert violates(excinfo.value, "uq_invoices_active_access_key")


@pytest.mark.parametrize(
    ("operacao", "constraint"),
    [
        (
            lambda c: c.execute(invoices.update().values(reversed_by="bia")),
            "ck_invoices_reversal_complete",
        ),
        (lambda c: c.execute(invoices.delete()), "fk_stock_entries_invoice"),
        (
            lambda c: c.execute(supplier_item_links.insert().values([_LIGACAO, _LIGACAO])),
            "pk_supplier_item_links",
        ),
        (
            lambda c: c.execute(supplier_item_links.insert().values({**_LIGACAO, "factor": 0})),
            "ck_supplier_item_links_factor_positive",
        ),
        (
            lambda c: c.execute(
                supplier_item_links.insert().values({**_LIGACAO, "tenant_id": "t2"})
            ),
            "fk_supplier_item_links_ingredient",
        ),
        # Issue #445 — ou os dois, que é a ligação, ou nenhum, que é a marca.
        *(
            (
                lambda c, falta=falta: c.execute(
                    supplier_item_links.insert().values({**_LIGACAO, falta: None})
                ),
                "ck_supplier_item_links_linked_or_marked",
            )
            for falta in ("ingredient_id", "factor")
        ),
        (
            lambda c: c.execute(
                supplier_item_links.insert().values(
                    [_LIGACAO, {**_LIGACAO, "ingredient_id": None, "factor": None}]
                )
            ),
            "pk_supplier_item_links",
        ),
        (
            lambda c: c.execute(invoice_not_stock_items.insert().values([_FRETE, _FRETE])),
            "pk_invoice_not_stock_items",
        ),
        (
            lambda c: c.execute(
                invoice_not_stock_items.insert().values({**_FRETE, "unit_id": "u2"})
            ),
            "fk_invoice_not_stock_items_invoice",
        ),
        (
            lambda c: c.execute(
                invoice_not_stock_items.insert().values({**_FRETE, "sold_quantity": 0})
            ),
            "ck_invoice_not_stock_items_quantity_positive",
        ),
    ],
)
def test_a_nota_e_a_ligacao_sao_protegidas_pelo_banco(
    banco_limpo: Engine, operacao: Callable[[Connection], object], constraint: str
) -> None:
    with banco_limpo.begin() as conexao:
        _grava(conexao, _DE_NOTA)

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        operacao(conexao)

    assert violates(excinfo.value, constraint), excinfo.value


_FICHA: dict[str, Any] = {"tenant_id": "t1", "product_id": "p1", "version": 1}
_ITEM: dict[str, Any] = {
    "tenant_id": "t1",
    "product_id": "p1",
    "ingredient_id": "i1",
    "quantity": Decimal("0.001"),
}


@pytest.mark.parametrize(
    ("ficha", "itens", "constraint"),
    [
        ({**_FICHA, "version": 0}, [], "ck_recipes_version_positive"),
        (_FICHA, [_ITEM, _ITEM], "pk_recipe_items"),
        (_FICHA, [{**_ITEM, "quantity": 0}], "ck_recipe_items_quantity_positive"),
        (_FICHA, [{**_ITEM, "product_id": "p2"}], "fk_recipe_items_recipe"),
        (_FICHA, [{**_ITEM, "ingredient_id": "i2"}], "fk_recipe_items_ingredient"),
        # Ficha de um restaurante com insumo de outro é irrepresentável.
        (
            {**_FICHA, "tenant_id": "t2"},
            [{**_ITEM, "tenant_id": "t2"}],
            "fk_recipe_items_ingredient",
        ),
    ],
)
def test_a_ficha_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, ficha: dict[str, Any], itens: list[dict[str, Any]], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava(conexao)
        conexao.execute(recipes.insert().values(ficha))
        for item in itens:
            conexao.execute(recipe_items.insert().values(item))

    assert violates(excinfo.value, constraint), excinfo.value


@pytest.mark.parametrize(
    ("operacao", "constraint"),
    [
        (lambda c: c.execute(sales_depletions.insert().values(_DIA)), "pk_sales_depletions"),
        (
            lambda c: c.execute(sales_depletions.update().values(revision=0)),
            "ck_sales_depletions_revision_positive",
        ),
        (lambda c: c.execute(sales_depletions.delete()), "fk_stock_entries_sales_day"),
    ],
)
def test_o_dia_baixado_e_protegido_pelo_banco(
    banco_limpo: Engine, operacao: Callable[[Connection], object], constraint: str
) -> None:
    with banco_limpo.begin() as conexao:
        _grava(conexao, _VENDA)

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        operacao(conexao)

    assert violates(excinfo.value, constraint), excinfo.value


_PONTO: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "ingredient_id": "i1",
    "quantity": Decimal(0),
}
_AVISO: dict[str, Any] = {"tenant_id": "t1", "unit_id": "u1", "user_id": "ana"}


@pytest.mark.parametrize(
    ("operacao", "constraint"),
    [
        (
            lambda c: c.execute(reorder_points.insert().values([_PONTO, _PONTO])),
            "pk_reorder_points",
        ),
        (
            lambda c: c.execute(
                reorder_points.insert().values({**_PONTO, "quantity": Decimal("-0.001")})
            ),
            "ck_reorder_points_quantity_not_negative",
        ),
        # Ponto de um restaurante sobre insumo de outro é irrepresentável.
        (
            lambda c: c.execute(reorder_points.insert().values({**_PONTO, "tenant_id": "t2"})),
            "fk_reorder_points_ingredient",
        ),
        (
            lambda c: c.execute(stock_alert_subscriptions.insert().values([_AVISO, _AVISO])),
            "pk_stock_alert_subscriptions",
        ),
    ],
)
def test_o_ponto_e_o_aviso_sao_protegidos_pelo_banco(
    banco_limpo: Engine, operacao: Callable[[Connection], object], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava(conexao)
        operacao(conexao)

    assert violates(excinfo.value, constraint), excinfo.value
