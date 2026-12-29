"""O schema de timeclock no catálogo do Postgres, e as garantias do banco sem o adapter."""

from datetime import UTC, datetime
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, Table, text
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.timeclock.adapters.out.postgres.integrity_errors import (
    violated_constraint,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.tables import (
    clock_person_links,
    clock_sources,
    time_records,
    timeclock_metadata,
    timeclock_settings,
)

pytestmark = pytest.mark.integration

_NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
_FONTE: dict[str, Any] = {"tenant_id": "t1", "id": "c1", "unit_id": "u1", "last_synced_at": _NOW}
_MARCACAO: dict[str, Any] = {
    "tenant_id": "t1",
    "source_id": "c1",
    "sequence": 1,
    "punched_at": _NOW,
    "person_ref": "ref-a",
}
_VINCULO: dict[str, Any] = {
    "tenant_id": "t1",
    "unit_id": "u1",
    "person_ref": "ref-a",
    "employee_id": "ana",
}
_TOLERANCIA: dict[str, Any] = {"tenant_id": "t1", "late_minutes": 0, "early_leave_minutes": 120}
_CPF = "12345678909"


def test_a_migration_criou_as_colunas_e_os_nomes_de_tables_py(engine: Engine) -> None:
    with engine.connect() as conexao:
        contexto = MigrationContext.configure(
            conexao,
            opts={
                "compare_type": True,
                "include_object": lambda _objeto, nome, tipo, _refletido, _outro: (
                    tipo != "table" or nome in timeclock_metadata.tables
                ),
            },
        )
        assert compare_metadata(contexto, timeclock_metadata) == []
        for tabela in timeclock_metadata.sorted_tables:
            nomes = {
                linha[0]
                for linha in conexao.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE contype <> 'n' AND conrelid = to_regclass(:tabela)"
                    ),
                    {"tabela": tabela.name},
                )
            }
            assert nomes == {str(c.name) for c in tabela.constraints}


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
    vistas = 0
    with banco_limpo.connect() as conexao:
        for tabela in timeclock_metadata.sorted_tables:
            do_banco = _definicoes(conexao, f"public.{tabela.name}")
            conexao.execute(text("CREATE SCHEMA espelho"))
            conexao.execute(text("SET LOCAL search_path TO espelho"))
            timeclock_metadata.create_all(conexao)
            declaradas = _definicoes(conexao, f"espelho.{tabela.name}")
            conexao.rollback()
            assert do_banco == declaradas
            vistas += len(do_banco)
    assert vistas == 5  # noqa: PLR2004 — duas em marcações, uma no vínculo, duas nas tolerâncias


def test_nenhuma_coluna_guarda_nome_documento_ou_credencial() -> None:
    """Igualdade de conjunto: coluna nova só entra passando por aqui (`attendance.md` §7)."""
    colunas = {t.name: {c.name for c in t.columns} for t in timeclock_metadata.sorted_tables}

    assert colunas == {
        "clock_sources": {
            "tenant_id",
            "id",
            "unit_id",
            "last_sequence",
            "covered_until",
            "last_synced_at",
        },
        "time_records": {"tenant_id", "source_id", "sequence", "punched_at", "person_ref"},
        "clock_person_links": {"tenant_id", "unit_id", "person_ref", "employee_id"},
        "timeclock_settings": {"tenant_id", "late_minutes", "early_leave_minutes"},
    }


def test_as_linhas_legais_entram(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as conexao:
        conexao.execute(clock_sources.insert().values(_FONTE))
        conexao.execute(time_records.insert().values(_MARCACAO))
        conexao.execute(clock_person_links.insert().values(_VINCULO))
        conexao.execute(timeclock_settings.insert().values(_TOLERANCIA))


@pytest.mark.parametrize(
    ("tabela", "linhas", "constraint"),
    [
        (time_records, [_MARCACAO, _MARCACAO], "pk_time_records"),
        (time_records, [{**_MARCACAO, "tenant_id": "t2"}], "fk_time_records_source"),
        (time_records, [{**_MARCACAO, "sequence": 0}], "ck_time_records_sequence_positive"),
        (time_records, [{**_MARCACAO, "person_ref": _CPF}], "ck_time_records_person_ref_not_cpf"),
        (
            clock_person_links,
            [{**_VINCULO, "person_ref": _CPF}],
            "ck_clock_person_links_person_ref_not_cpf",
        ),
        (
            clock_person_links,
            [_VINCULO, {**_VINCULO, "employee_id": "bruno"}],
            "pk_clock_person_links",
        ),
        (
            clock_person_links,
            [_VINCULO, {**_VINCULO, "person_ref": "ref-b"}],
            "uq_clock_person_links_employee",
        ),
        (
            timeclock_settings,
            [{**_TOLERANCIA, "late_minutes": 121}],
            "ck_timeclock_settings_late_range",
        ),
        (
            timeclock_settings,
            [{**_TOLERANCIA, "early_leave_minutes": -1}],
            "ck_timeclock_settings_early_leave_range",
        ),
    ],
)
def test_a_linha_incoerente_e_recusada_pelo_banco(
    banco_limpo: Engine, tabela: Table, linhas: list[dict[str, Any]], constraint: str
) -> None:
    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(clock_sources.insert().values(_FONTE))
        for linha in linhas:
            conexao.execute(tabela.insert().values(linha))

    assert violated_constraint(excinfo.value) == constraint


def test_fonte_com_marcacao_nao_se_apaga(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as conexao:
        conexao.execute(clock_sources.insert().values(_FONTE))
        conexao.execute(time_records.insert().values(_MARCACAO))

    with pytest.raises(IntegrityError) as excinfo, banco_limpo.begin() as conexao:
        conexao.execute(clock_sources.delete())

    assert violated_constraint(excinfo.value) == "fk_time_records_source"
