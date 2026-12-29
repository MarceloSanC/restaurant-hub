"""Schema PostgreSQL do BC timeclock, em SQLAlchemy Core — a fonte única dele.

A migration `0020_timeclock` é o registro congelado. Quatro tabelas:

1. **`clock_sources`** — o que se sabe de cada fonte já sincronizada: o cursor (`last_sequence`),
   a cobertura e a última leitura. Nasce na primeira sincronização. A credencial **não** mora
   aqui (ADR 7.4.0001).
2. **`time_records`** — as marcações, só de acréscimo (nenhum método do adapter altera ou
   apaga). A PK `(tenant_id, source_id, sequence)` é o que torna a reimportação inofensiva, e
   a FK leva o `tenant_id`. É `RESTRICT`: fonte com marcação não se apaga.
3. **`clock_person_links`** — quem é quem na unidade, um para um nos dois sentidos.
4. **`timeclock_settings`** — as tolerâncias; a linha só existe depois da primeira gravação.

`person_ref` é código opaco, e a `CHECK` recusa onze dígitos seguidos: é a última barreira
contra um CPF em claro. Nenhuma FK atravessa o bounded context (ADR 3.3.0002): `tenant_id`,
`unit_id` e `employee_id` são texto opaco.
"""

from sqlalchemy import (
    TIMESTAMP,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

# `MetaData` próprio do BC, somado aos outros em `migrations/env.py`.
timeclock_metadata = MetaData()

_NOT_A_CPF = "person_ref !~ '^[0-9]{11}$'"

# Nomes que o tradutor de integridade e os testes citam.
PK_CLOCK_PERSON_LINKS = "pk_clock_person_links"
UQ_CLOCK_PERSON_LINKS_EMPLOYEE = "uq_clock_person_links_employee"


clock_sources = Table(
    "clock_sources",
    timeclock_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("last_sequence", Integer, nullable=True),
    Column("covered_until", TIMESTAMP(timezone=True), nullable=True),
    Column("last_synced_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("tenant_id", "id", name="pk_clock_sources"),
)


time_records = Table(
    "time_records",
    timeclock_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("source_id", Text, nullable=False),
    Column("sequence", Integer, nullable=False),
    Column("punched_at", TIMESTAMP(timezone=True), nullable=False),
    Column("person_ref", Text, nullable=False),
    PrimaryKeyConstraint("tenant_id", "source_id", "sequence", name="pk_time_records"),
    ForeignKeyConstraint(
        ["tenant_id", "source_id"],
        ["clock_sources.tenant_id", "clock_sources.id"],
        name="fk_time_records_source",
        ondelete="RESTRICT",
    ),
    CheckConstraint("sequence > 0", name="ck_time_records_sequence_positive"),
    CheckConstraint(_NOT_A_CPF, name="ck_time_records_person_ref_not_cpf"),
    # A leitura do relatório: uma fonte, um intervalo de instantes.
    Index("ix_time_records_punched_at", "tenant_id", "source_id", "punched_at"),
)


clock_person_links = Table(
    "clock_person_links",
    timeclock_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("person_ref", Text, nullable=False),
    Column("employee_id", Text, nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "person_ref", name=PK_CLOCK_PERSON_LINKS),
    UniqueConstraint("tenant_id", "unit_id", "employee_id", name=UQ_CLOCK_PERSON_LINKS_EMPLOYEE),
    CheckConstraint(_NOT_A_CPF, name="ck_clock_person_links_person_ref_not_cpf"),
)


timeclock_settings = Table(
    "timeclock_settings",
    timeclock_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("late_minutes", Integer, nullable=False),
    Column("early_leave_minutes", Integer, nullable=False),
    PrimaryKeyConstraint("tenant_id", name="pk_timeclock_settings"),
    CheckConstraint("late_minutes BETWEEN 0 AND 120", name="ck_timeclock_settings_late_range"),
    CheckConstraint(
        "early_leave_minutes BETWEEN 0 AND 120", name="ck_timeclock_settings_early_leave_range"
    ),
)
