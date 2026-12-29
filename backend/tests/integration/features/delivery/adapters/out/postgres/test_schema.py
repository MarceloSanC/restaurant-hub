"""O schema de delivery no catálogo do Postgres, e as garantias do banco sem o adapter."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.delivery.adapters.out.postgres.tables import (
    courier_links,
    couriers,
    deliveries,
    delivery_metadata,
    delivery_run_stops,
    delivery_runs,
)

pytestmark = pytest.mark.integration

_AT = datetime(2026, 12, 28, tzinfo=UTC)
_ENTREGADOR: dict[str, Any] = {
    "id": "c1",
    "tenant_id": "t1",
    "unit_id": "u1",
    "name": "João",
    "phone": "11 97777-6666",
    "active": True,
    "version": 1,
}
_PENDENTE: dict[str, Any] = {
    "id": "d1",
    "tenant_id": "t1",
    "unit_id": "u1",
    "customer_name": "Maria",
    "customer_address": "Rua B, 2",
    "customer_phone": None,
    "amount_due": Decimal("45.90"),
    "note": None,
    "status": "pending",
    "courier_id": None,
    "not_delivered_reason": None,
    "created_at": _AT,
    "dispatched_at": None,
    "finished_at": None,
    "version": 1,
}
_EM_ROTA = {**_PENDENTE, "status": "en_route", "courier_id": "c1", "dispatched_at": _AT}
_ENTREGUE = {**_EM_ROTA, "status": "delivered", "finished_at": _AT}
_CANCELADA = {
    **_PENDENTE,
    "status": "not_delivered",
    "not_delivered_reason": "cancelled",
    "finished_at": _AT,
}
_MONTAGEM: dict[str, Any] = {
    "id": "r1",
    "tenant_id": "t1",
    "unit_id": "u1",
    "courier_id": "c1",
    "status": "planned",
    "created_at": _AT,
    "departed_at": None,
    "finished_at": None,
    "version": 1,
}
_PARADA: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "run_id": "r1",
    "position": 1,
    "delivery_id": "d1",
    "active": True,
    "outcome": None,
    "not_delivered_reason": None,
    "finished_at": None,
    "settled_by": None,
}
_LINK: dict[str, Any] = {
    "run_id": "r1",
    "tenant_id": "t1",
    "unit_id": "u1",
    "courier_id": "c1",
    "fingerprint": "a" * 64,
    "issued_at": _AT,
}
_OUTRO_LINK = {"run_id": "r2", "fingerprint": "b" * 64}
_MARCADA = {"finished_at": _AT, "settled_by": "team"}
_SEM_DADO = {"customer_name": None, "customer_address": None}


def test_a_migration_criou_as_colunas_e_os_nomes_de_tables_py(engine: Engine) -> None:
    with engine.connect() as conexao:
        contexto = MigrationContext.configure(
            conexao,
            opts={
                "compare_type": True,
                "include_object": lambda _objeto, nome, tipo, _refletido, _outro: (
                    tipo != "table" or nome in delivery_metadata.tables
                ),
            },
        )
        assert compare_metadata(contexto, delivery_metadata) == []
        nomes = {
            linha[0]
            for linha in conexao.execute(
                text(
                    "SELECT conname FROM pg_constraint WHERE contype <> 'n' AND conrelid IN "
                    "('couriers'::regclass, 'deliveries'::regclass, "
                    "'delivery_runs'::regclass, 'delivery_run_stops'::regclass, "
                    "'courier_links'::regclass, 'delivery_pos_orders'::regclass)"
                )
            )
        }
    declarados = {
        str(c.name) for tabela in delivery_metadata.tables.values() for c in tabela.constraints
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
        for tabela in delivery_metadata.sorted_tables:
            do_banco = _definicoes(conexao, f"public.{tabela.name}")
            conexao.execute(text("CREATE SCHEMA espelho"))
            conexao.execute(text("SET LOCAL search_path TO espelho"))
            delivery_metadata.create_all(conexao)
            declaradas = _definicoes(conexao, f"espelho.{tabela.name}")
            conexao.rollback()
            assert do_banco == declaradas
            assert do_banco


def _grava(conexao: Connection, *linhas: dict[str, Any]) -> None:
    conexao.execute(couriers.insert().values(_ENTREGADOR))
    for linha in linhas:
        conexao.execute(deliveries.insert().values(linha))


def test_as_linhas_legais_entram(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as conexao:
        _grava(
            conexao,
            _PENDENTE,
            {**_EM_ROTA, "id": "d2"},
            {**_ENTREGUE, "id": "d3"},
            {**_CANCELADA, "id": "d4"},
            {**_CANCELADA, "id": "d5", "courier_id": "c1", "dispatched_at": _AT},
            {**_ENTREGUE, **_SEM_DADO, "id": "d6", "amount_due": Decimal(0)},
        )


@pytest.mark.parametrize(
    ("linha", "constraint"),
    [
        ({**_EM_ROTA, "courier_id": "c2"}, "fk_deliveries_courier"),
        ({**_EM_ROTA, "unit_id": "u2"}, "fk_deliveries_courier"),
        ({**_EM_ROTA, "tenant_id": "t2"}, "fk_deliveries_courier"),
        ({**_PENDENTE, "version": 0}, "ck_deliveries_version_positive"),
        ({**_PENDENTE, "amount_due": Decimal("-0.01")}, "ck_deliveries_amount_due_not_negative"),
        ({**_EM_ROTA, "status": "lost"}, "ck_deliveries_status_known"),
        ({**_CANCELADA, "not_delivered_reason": "rain"}, "ck_deliveries_reason_known"),
        ({**_PENDENTE, "customer_name": None}, "ck_deliveries_customer_whole_or_erased"),
        ({**_PENDENTE, "customer_address": None}, "ck_deliveries_customer_whole_or_erased"),
        ({**_PENDENTE, **_SEM_DADO, "note": "x"}, "ck_deliveries_customer_whole_or_erased"),
        (
            {**_PENDENTE, **_SEM_DADO, "customer_phone": "1"},
            "ck_deliveries_customer_whole_or_erased",
        ),
        ({**_EM_ROTA, "dispatched_at": None}, "ck_deliveries_courier_iff_dispatched"),
        (
            {**_PENDENTE, "courier_id": "c1", "dispatched_at": _AT},
            "ck_deliveries_courier_matches_status",
        ),
        (
            {**_ENTREGUE, "courier_id": None, "dispatched_at": None},
            "ck_deliveries_courier_matches_status",
        ),
        ({**_ENTREGUE, "finished_at": None}, "ck_deliveries_finished_iff_final"),
        ({**_EM_ROTA, "finished_at": _AT}, "ck_deliveries_finished_iff_final"),
        (
            {**_CANCELADA, "not_delivered_reason": None},
            "ck_deliveries_reason_iff_not_delivered",
        ),
        (
            {**_ENTREGUE, "not_delivered_reason": "other"},
            "ck_deliveries_reason_iff_not_delivered",
        ),
    ],
)
def test_a_linha_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, linha: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava(conexao, linha)

    assert _constraint(excinfo.value) == constraint


def test_o_entregador_com_versao_invalida_e_recusado(banco_limpo: Engine) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(couriers.insert().values({**_ENTREGADOR, "version": 0}))

    assert _constraint(excinfo.value) == "ck_couriers_version_positive"


def test_entregador_com_historico_nao_se_apaga_nem_por_fora_do_adapter(
    banco_limpo: Engine,
) -> None:
    with banco_limpo.begin() as conexao:
        _grava(conexao, _ENTREGUE)

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(couriers.delete())

    assert _constraint(excinfo.value) == "fk_deliveries_courier"


def _grava_saida(conexao: Connection, saida: dict[str, Any], *paradas: dict[str, Any]) -> None:
    _grava(conexao, _PENDENTE, {**_PENDENTE, "id": "d2"})
    conexao.execute(delivery_runs.insert().values(saida))
    for parada in paradas:
        conexao.execute(delivery_run_stops.insert().values(parada))


def test_as_saidas_legais_entram(banco_limpo: Engine) -> None:
    """A mesma entrega em duas saídas, desde que só uma esteja aberta."""
    encerrada = {**_MONTAGEM, "id": "r2", "status": "finished", "departed_at": _AT}
    nao_entregue = {"outcome": "not_delivered", "not_delivered_reason": "other"}
    with banco_limpo.begin() as conexao:
        _grava_saida(conexao, _MONTAGEM, _PARADA, {**_PARADA, "position": 2, "delivery_id": "d2"})
        conexao.execute(delivery_runs.insert().values({**encerrada, "finished_at": _AT}))
        conexao.execute(
            delivery_run_stops.insert().values(
                {**_PARADA, **nao_entregue, **_MARCADA, "run_id": "r2", "active": False}
            )
        )
        conexao.execute(
            delivery_run_stops.insert().values(
                {
                    **_PARADA,
                    **_MARCADA,
                    "run_id": "r2",
                    "position": 2,
                    "delivery_id": "d2",
                    "active": False,
                    "outcome": "delivered",
                    "settled_by": "courier_link",
                }
            )
        )


@pytest.mark.parametrize(
    ("saida", "constraint"),
    [
        ({"courier_id": "c2"}, "fk_delivery_runs_courier"),
        ({"unit_id": "u2"}, "fk_delivery_runs_courier"),
        ({"version": 0}, "ck_delivery_runs_version_positive"),
        ({"status": "lost"}, "ck_delivery_runs_status_known"),
        ({"status": "en_route"}, "ck_delivery_runs_departed_iff_left"),
        ({"departed_at": _AT}, "ck_delivery_runs_departed_iff_left"),
        ({"status": "cancelled"}, "ck_delivery_runs_finished_iff_closed"),
        ({"finished_at": _AT}, "ck_delivery_runs_finished_iff_closed"),
    ],
)
def test_a_saida_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, saida: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava_saida(conexao, {**_MONTAGEM, **saida})

    assert _constraint(excinfo.value) == constraint


@pytest.mark.parametrize(
    ("parada", "constraint"),
    [
        ({"run_id": "r9"}, "fk_delivery_run_stops_run"),
        ({"delivery_id": "d9"}, "fk_delivery_run_stops_delivery"),
        ({"position": 0}, "ck_delivery_run_stops_position_positive"),
        ({"outcome": "en_route", **_MARCADA}, "ck_delivery_run_stops_outcome_known"),
        (
            {"outcome": "not_delivered", "not_delivered_reason": "rain", **_MARCADA},
            "ck_delivery_run_stops_reason_known",
        ),
        (
            {"outcome": "delivered", "settled_by": "team"},
            "ck_delivery_run_stops_finished_iff_outcome",
        ),
        ({"finished_at": _AT}, "ck_delivery_run_stops_finished_iff_outcome"),
        (
            {"outcome": "not_delivered", **_MARCADA},
            "ck_delivery_run_stops_reason_iff_not_delivered",
        ),
        ({"not_delivered_reason": "other"}, "ck_delivery_run_stops_reason_iff_not_delivered"),
        (
            {"outcome": "delivered", **_MARCADA, "settled_by": "customer"},
            "ck_delivery_run_stops_settled_by_known",
        ),
        (
            {"outcome": "delivered", "finished_at": _AT},
            "ck_delivery_run_stops_settled_by_iff_outcome",
        ),
        ({"settled_by": "team"}, "ck_delivery_run_stops_settled_by_iff_outcome"),
    ],
)
def test_a_parada_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, parada: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava_saida(conexao, _MONTAGEM, {**_PARADA, **parada})

    assert _constraint(excinfo.value) == constraint


@pytest.mark.parametrize(
    ("segunda", "constraint"),
    [
        ({"delivery_id": "d2"}, "pk_delivery_run_stops"),
        ({"position": 2, "active": False}, "uq_delivery_run_stops_delivery"),
        ({"run_id": "r2"}, "uq_delivery_run_stops_active_delivery"),
    ],
)
def test_a_parada_repetida_e_recusada_pelo_banco(
    banco_limpo: Engine, segunda: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        _grava_saida(conexao, _MONTAGEM, _PARADA)
        conexao.execute(delivery_runs.insert().values({**_MONTAGEM, "id": "r2"}))
        conexao.execute(delivery_run_stops.insert().values({**_PARADA, **segunda}))

    assert _constraint(excinfo.value) == constraint


@pytest.mark.parametrize(
    ("link", "constraint"),
    [
        ({**_OUTRO_LINK, "run_id": "r9"}, "fk_courier_links_run"),
        ({**_OUTRO_LINK, "unit_id": "u2"}, "fk_courier_links_run"),
        ({**_OUTRO_LINK, "tenant_id": "t2"}, "fk_courier_links_run"),
        # O próprio valor do link, em vez da impressão digital.
        ({"fingerprint": "Zm9v" * 10 + "abc"}, "ck_courier_links_fingerprint_digest"),
        ({"fingerprint": "A" * 64}, "ck_courier_links_fingerprint_digest"),
        ({"fingerprint": "b" * 64}, "pk_courier_links"),
        ({"run_id": "r2"}, "uq_courier_links_fingerprint"),
    ],
)
def test_o_link_que_o_adapter_nao_grava_e_recusado_pelo_banco(
    banco_limpo: Engine, link: dict[str, Any], constraint: str
) -> None:
    with banco_limpo.begin() as conexao:
        _grava_saida(conexao, _MONTAGEM)
        conexao.execute(delivery_runs.insert().values({**_MONTAGEM, "id": "r2"}))
        conexao.execute(courier_links.insert().values(_LINK))

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(courier_links.insert().values({**_LINK, **link}))

    assert _constraint(excinfo.value) == constraint


def _constraint(error: IntegrityError) -> str | None:
    diag = getattr(error.orig, "diag", None)
    name: str | None = getattr(diag, "constraint_name", None)
    return name
