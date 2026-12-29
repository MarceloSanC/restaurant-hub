"""A migration inicial cria e reverte o schema do BC identity — CA1.

O comando `alembic upgrade head` sozinho só prova que **nada explodiu**. Estes
testes provam o que interessa: que as tabelas certas existem, que as constraints
que carregam invariante de domínio chegaram ao banco, e que o `downgrade` limpa o
que o `upgrade` criou.

O `downgrade` importa mais do que costuma parecer: é o caminho de rollback de um
deploy que deu errado, e é justamente o que ninguém exercita até precisar dele às
três da manhã.

A Stage 3.3 acrescentou a `0003_staff` e, com ela, a metade **staff** do mesmo
par (CA13): as cinco tabelas do BC existem após o `upgrade` e **nenhuma**
sobrevive ao `downgrade base`. O detalhe de constraint, índice e tipo daquele
schema fica em `features/staff/adapters/out/postgres/test_schema.py`; aqui só a
existência e a reversibilidade.

A Stage 4.4 acrescentou a `0006_scheduling`, sobre a `0005` (CA10): as seis tabelas de
scheduling e a extensão `btree_gist` existem após o `upgrade`; o `downgrade` de **um
passo** remove as seis, deixa as de staff e **deixa a extensão**, que pode ter existido
antes. O detalhe fica em `features/scheduling/adapters/out/postgres/test_schema.py`.

A issue #198 acrescentou a `0007_units_timezone`, sobre a `0006`: a coluna `timezone` em
`units`, e a unidade que já existia antes dela fica com o default `America/Sao_Paulo`
(ADR 4.1.0005); o `downgrade` de um passo remove só a coluna.

A issue #241 acrescentou a `0008_employees_one_login_per_unit`, sobre a `0007`: o índice
único parcial `uq_employees_tenant_unit_user` (ADR 0.0.0025). O `downgrade` de um passo
remove só o índice; o `upgrade` sobre duas linhas da mesma unidade com o mesmo login
**falha** e não aplica nada — a migration não conserta dados (fail-closed).

A Stage 4.8 acrescentou a `0009_scheduling_settings_version`, sobre a `0008`: a coluna
`version` de `scheduling_settings` (ADR 4.8.0001); a linha que já existia nasce na versão 1, e
o default de servidor sai na mesma migration.

A issue #282 acrescentou a `0010_sessions_acting_tenant`, sobre a `0009`: a coluna anulável
`acting_tenant_id` em `sessions`, com FK para `restaurants` (ADR 0.0.0029). O `downgrade` de
um passo remove só a coluna.

A Stage 4.6 acrescentou a `0011_scheduling_settings_notify_on_publish`, sobre a `0010`: a
coluna `notify_on_publish` (ADR 4.6.0001); a linha que já existia nasce desligada, e o default
de servidor sai na mesma migration.

A issue #259 acrescentou a `0012_users_is_active`, sobre a `0011`: a coluna `is_active` em
`users` (ADR 0.0.0036); a conta que já existia nasce ativa, e o default de servidor fica. O
`downgrade` de um passo remove só a coluna.

A Stage 9.1 acrescentou a `0013_catalog_products`: a tabela `products`, a primeira do BC catalog
(ADR 9.1.0001). O `downgrade` de um passo remove só ela.

A Stage 9.2 acrescentou a `0014_inventory`: as duas tabelas do BC inventory (ADR 9.2.0001).

A Stage 10.1 acrescentou a `0016_pos_sales`: as duas tabelas do BC pos (ADR 10.1.0001).

A Stage 11.3 acrescentou a `0021_catalog_menu`: as duas tabelas do cardápio e a chave
`(tenant_id, id)` de `products` (ADR 11.3.0001). O produto que já existia fica fora do cardápio.

A Stage 11.2 acrescentou a `0017_ordering`: as quatro tabelas do BC ordering (ADR 11.2.0001).

A Stage 13.2 acrescentou a `0019_billing`: as duas tabelas do BC billing (ADR 13.1.0002).

A Stage 7.4 acrescentou a `0020_timeclock`: as quatro tabelas do BC timeclock (ADR 7.4.0001).

A Stage 12.2 acrescentou a `0018_delivery`: as duas tabelas do BC delivery (ADR 12.1.0001).

A Stage 12.3 acrescentou a `0028_delivery_runs`: a saída e as paradas, e a chave de endereço de
`deliveries` (ADR 12.3.0001). Sem backfill: a entrega que já estava em rota segue sem saída.

A Stage 9.4 acrescentou a `0015_invoices`: notas recebidas, ligações de item de fornecedor e o
tipo `invoice` no livro (ADRs 9.4.0001 e 9.4.0002).

A Stage 13.6 acrescentou a `0023_module_settings`: a tabela `module_settings`, sem backfill
(ADR 13.6.0001). O `downgrade` de um passo remove só ela.

A Stage 9.5 acrescentou a `0022_recipes`: as duas tabelas da ficha técnica (ADR 9.5.0001).

A Stage 13.5 acrescentou a `0024_signups`: as duas tabelas do cadastro público (ADR 13.5.0001).

A Stage 13.3 acrescentou a `0025_subscription_charges`: uma tabela no BC billing (ADR 13.3.0001).

A Stage 10.3 acrescentou a `0026_pos_connection`: as chaves do PDV e a loja de cada unidade (ADRs
10.3.0001 e 10.3.0002).

A Stage 11.4 acrescentou a `0030_order_request_key`: a chave do envio do cliente em `orders`
(ADR 11.4.0001).

A Stage 12.5 acrescentou a `0034_delivery_pos_orders`: que pedido do PDV virou que entrega
(ADR 12.5.0001).

A Stage 9.6 acrescentou a `0027_sales_depletions`: os dias de venda baixados e o tipo `sale` no
livro (ADR 9.6.0001).

A Stage 9.7 acrescentou a `0029_replenishment`: o ponto de reposição e quem recebe o aviso, sem
backfill (ADR 9.7.0001).

A Stage 12.4 acrescentou a `0032_courier_link`: o link do entregador e por onde cada desfecho foi
marcado (ADR 12.4.0001). O desfecho que já existia fica como da equipe.

A Stage 11.5 acrescentou a `0033_till_submissions`: o envio de cada pedido ao caixa, sem backfill
(ADR 11.5.0001).

A issue #426 acrescentou a `0035_stock_entry_request_key`: a chave do envio no livro de estoque
(ADR 9.2.0001).

A issue #437 acrescentou a `0036_account_name`: o nome da pessoa em `users` (ADR 0.0.0039), nulo nas
contas que já existiam.

E a `0037_delivery_request_keys`: a chave do envio em `couriers` e em `deliveries` (ADR 12.1.0001).

A issue #445 acrescentou a `0038_not_stock_items`: a marca "não é estoque" na tabela das ligações e
os itens marcados de cada nota (ADR 9.4.0003).
"""

import logging

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import alembic_config, truncar_tudo

pytestmark = [pytest.mark.integration]

_TABELAS_ESPERADAS = {
    "restaurants",
    "units",
    "users",
    "unit_memberships",
    "sessions",
}

# Stage 3.3 — as cinco do BC staff, criadas pela `0003_staff`.
_TABELAS_DE_STAFF = {
    "job_functions",
    "employees",
    "employee_job_functions",
    "employee_unavailabilities",
    "employee_shift_preferences",
    # Stage 3.11 — criada pela `0005_job_function_units`.
    "job_function_units",
}


# Stage 4.4 — as seis do BC scheduling, criadas pela `0006_scheduling`.
_TABELAS_DE_SCHEDULING = {
    "schedules",
    "schedule_bands",
    "schedule_demands",
    "schedule_assignments",
    "schedule_changes",
    "scheduling_settings",
}

# Stage 9.2 — as duas do BC inventory, criadas pela `0014_inventory`.
_TABELAS_DE_INVENTORY = {"ingredients", "stock_entries"}
# Stage 9.4 — as duas da `0015_invoices`.
_TABELAS_DE_NOTA = {"invoices", "supplier_item_links"}


@pytest.fixture(autouse=True)
def _sem_linhas_de_outros_testes(engine: Engine) -> None:
    """O `downgrade` da `0015` recusa um livro com lançamento de nota, que outro teste deixaria."""
    truncar_tudo(engine)


# Stage 10.1 — as duas do BC pos, criadas pela `0016_pos_sales`.
_TABELAS_DE_POS = {"sales_days", "sales_day_products"}

# Stage 13.2 — as duas do BC billing, criadas pela `0019_billing`.
_TABELAS_DE_BILLING = {"subscriptions", "subscription_payments"}

# Stage 7.4 — as quatro do BC timeclock, criadas pela `0020_timeclock`.
_TABELAS_DE_TIMECLOCK = {
    "clock_sources",
    "time_records",
    "clock_person_links",
    "timeclock_settings",
}

# Stage 12.2 — as duas do BC delivery, criadas pela `0018_delivery`.
_TABELAS_DE_DELIVERY = {"couriers", "deliveries"}
# Stage 12.3 — a saída e as paradas, criadas pela `0028_delivery_runs`.
_TABELAS_DA_SAIDA = {"delivery_runs", "delivery_run_stops"}
# Stage 12.4 — o link do entregador, criado pela `0032_courier_link`.
_TABELAS_DO_LINK = {"courier_links"}
# Stage 9.5 — as da ficha técnica, criadas pela `0022_recipes`.
_TABELAS_DA_FICHA = {"recipes", "recipe_items"}
# Stage 9.7 — as da `0029_replenishment`.
_TABELAS_DE_REPOSICAO = {"reorder_points", "stock_alert_subscriptions"}

# Stage 13.5 — as duas do cadastro público, criadas pela `0024_signups`.
_TABELAS_DO_CADASTRO = {"signups", "signup_attempts"}

# Stage 10.3 — as da ligação com o PDV, criadas pela `0026_pos_connection`.
_TABELAS_DA_LIGACAO_DE_POS = {"pos_credentials", "pos_shop_links"}


def _tabelas(engine: Engine) -> set[str]:
    with engine.connect() as conexao:
        linhas = conexao.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        return {linha[0] for linha in linhas}


def test_migration_criou_as_cinco_tabelas(engine: Engine) -> None:
    """A fixture de sessão aplica a migration; aqui só conferimos o resultado."""
    assert _tabelas(engine) >= _TABELAS_ESPERADAS


def test_migration_criou_as_cinco_tabelas_de_staff(engine: Engine) -> None:
    """CA13, metade do `upgrade` — a `0003_staff` chegou ao banco.

    A cadeia inteira é exercitada a cada sessão de pytest (`_recriar_schema` faz
    `downgrade base` + `upgrade head`), então uma `0003` com `down_revision`
    errado ou ordem de `create_table` inválida falha aqui, e não em quem clonar
    o repo depois.
    """
    assert _tabelas(engine) >= _TABELAS_DE_STAFF


def test_sessions_nao_tem_coluna_para_o_valor_do_refresh_token(engine: Engine) -> None:
    """I5 / CA9 contra o **banco real**, não contra a declaração em Python.

    A asserção é de igualdade de conjunto: qualquer coluna nova em `sessions`
    quebra o teste, inclusive uma chamada `token`, `secret` ou `raw_value`. Um
    dump deste banco não pode devolver refresh token utilizável (ADR 2.2.0001), e
    a garantia só vale se ninguém acrescentar a coluna sem perceber.
    """
    with engine.connect() as conexao:
        colunas = {
            linha[0]
            for linha in conexao.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'sessions'"
                )
            )
        }
    assert colunas == {
        "id",
        "user_id",
        "refresh_token_fingerprint",
        "issued_at",
        "expires_at",
        "revoked_at",
        # Issue #282 (ADR 0.0.0029): o restaurante da sessão de acesso como dono.
        "acting_tenant_id",
    }


def test_constraints_de_invariante_existem_no_banco(engine: Engine) -> None:
    """As constraints nomeadas chegaram ao banco com os nomes que o adapter espera.

    O adapter traduz `IntegrityError` → exceção de domínio identificando a regra
    **pelo nome da constraint**. Se um nome divergir entre `tables.py`, a migration
    e o banco, a tradução falha só em produção, no primeiro conflito real.
    """
    with engine.connect() as conexao:
        nomes = {linha[0] for linha in conexao.execute(text("SELECT conname FROM pg_constraint"))}

    esperadas = {
        "pk_restaurants",
        "pk_units",
        "fk_units_restaurant",
        "uq_units_id_restaurant",
        "pk_users",
        "uq_users_email",
        "ck_users_email_normalized",
        "ck_users_role_known",
        "ck_users_tenant_iff_platform_admin",
        "fk_users_tenant",
        "uq_users_id_tenant",
        "pk_unit_memberships",
        "fk_memberships_unit",
        "fk_memberships_user",
        "pk_sessions",
        "uq_sessions_fingerprint",
        "fk_sessions_user",
    }
    assert nomes >= esperadas, f"faltando no banco: {sorted(esperadas - nomes)}"


def test_indices_de_sessions_existem(engine: Engine) -> None:
    """Sem eles, `revoke_all_for_user` e `purge_expired` viram varredura sequencial."""
    with engine.connect() as conexao:
        indices = {
            linha[0]
            for linha in conexao.execute(
                text("SELECT indexname FROM pg_indexes WHERE tablename = 'sessions'")
            )
        }
    assert indices >= {"ix_sessions_user_id", "ix_sessions_expires_at"}


@pytest.mark.slow
def test_downgrade_remove_o_que_o_upgrade_criou(engine: Engine, database_url: str) -> None:
    """CA1, metade do `downgrade` — o caminho de rollback de um deploy que deu errado.

    Este teste existe porque a metade `downgrade` do CA1 estava sendo **afirmada** no
    docstring deste módulo e não verificada por nada: `migrations/` está no `omit` da
    cobertura, então nem o gate de cobertura a alcançava. Um `downgrade` com ordem de
    drop errada passaria despercebido até a madrugada em que alguém precisasse dele.

    O teste devolve o banco ao estado anterior no `finally`, inclusive se a asserção
    falhar — o `engine` é de escopo de sessão e compartilhado com o resto da suíte.
    """
    config = alembic_config(database_url)

    try:
        command.downgrade(config, "base")
        restantes = _tabelas(engine) & (
            _TABELAS_ESPERADAS
            | _TABELAS_DE_STAFF
            | _TABELAS_DE_SCHEDULING
            | _TABELAS_DE_INVENTORY
            | _TABELAS_DE_NOTA
            | _TABELAS_DE_TIMECLOCK
            | _TABELAS_DE_DELIVERY
            | _TABELAS_DA_SAIDA
            | _TABELAS_DO_LINK
        )
        assert restantes == set(), f"downgrade deixou tabelas para trás: {sorted(restantes)}"
    finally:
        command.upgrade(config, "head")

    # E o upgrade de volta reconstrói tudo — o par é reversível, não só destrutivo.
    assert _tabelas(engine) >= (
        _TABELAS_ESPERADAS
        | _TABELAS_DE_STAFF
        | _TABELAS_DE_SCHEDULING
        | _TABELAS_DE_INVENTORY
        | _TABELAS_DE_NOTA
        | _TABELAS_DE_TIMECLOCK
        | _TABELAS_DE_DELIVERY
        | _TABELAS_DA_SAIDA
        | _TABELAS_DO_LINK
    )


def _colunas_de_employees(engine: Engine) -> set[str]:
    with engine.connect() as conexao:
        linhas = conexao.execute(
            text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'employees'"
            )
        )
        return {linha[0] for linha in linhas}


def _colunas_de(engine: Engine, tabela: str) -> set[str]:
    with engine.connect() as conexao:
        linhas = conexao.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = :t"),
            {"t": tabela},
        )
        return {linha[0] for linha in linhas}


@pytest.mark.slow
def test_ca4_funcao_anterior_a_0005_nasce_em_todas_as_unidades(
    engine: Engine, database_url: str
) -> None:
    """CA4 da Stage 3.11 — o dado que já existe migra para "todas as unidades".

    A função é gravada **no schema da 0004** (sem a coluna nova) e o `upgrade`
    roda por cima dela: o `DEFAULT true` da coluna é o que a mantém visível em toda
    unidade, e nenhuma linha de vínculo é escrita (a migration não lê `units`).
    """
    config = alembic_config(database_url)
    try:
        command.downgrade(config, "0004")
        assert "enabled_in_all_units" not in _colunas_de(engine, "job_functions")
        with engine.begin() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO job_functions (id, tenant_id, name) "
                    "VALUES ('f-antiga', 't-mig', 'Cozinheiro')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            flag = conexao.execute(
                text("SELECT enabled_in_all_units FROM job_functions WHERE id = 'f-antiga'")
            ).scalar_one()
            vinculos = conexao.execute(
                text("SELECT count(*) FROM job_function_units WHERE job_function_id = 'f-antiga'")
            ).scalar_one()
        assert flag is True
        assert vinculos == 0
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM job_functions WHERE id = 'f-antiga'"))


@pytest.mark.slow
def test_downgrade_da_0005_remove_so_o_que_ela_criou(engine: Engine, database_url: str) -> None:
    """Descer até a 0004: a tabela de vínculo e a flag somem; `job_functions` fica."""
    config = alembic_config(database_url)
    try:
        command.downgrade(config, "0004")
        assert "job_function_units" not in _tabelas(engine)
        colunas = _colunas_de(engine, "job_functions")
        assert "enabled_in_all_units" not in colunas
        assert colunas >= {"id", "tenant_id", "name"}
        with engine.connect() as conexao:
            indices = {
                linha[0] for linha in conexao.execute(text("SELECT indexname FROM pg_indexes"))
            }
        assert "ix_job_function_units_tenant_unit" not in indices
    finally:
        command.upgrade(config, "head")
    assert "job_function_units" in _tabelas(engine)


@pytest.mark.slow
def test_downgrade_da_0004_remove_so_a_coluna_user_id(engine: Engine, database_url: str) -> None:
    """CA19 da Stage 3.5, metade do `downgrade` — descer **até a 0003**, não até `base`.

    Achado do Checkpoint C (bloco 2): `test_downgrade_remove_o_que_o_upgrade_criou`
    desce até `base`, e a `0003.downgrade` derruba a tabela `employees` inteira —
    então uma `0004.downgrade` vazia (`pass`), ou que dropasse a coluna errada,
    sobrevivia a ele e a toda a suíte. O único ponto em que o `downgrade` da `0004`
    é observável isoladamente é o estado `0003`: a tabela **existe** e a coluna
    **não**. É isso que este teste mede, e devolve o banco a `head` no `finally`.
    """
    config = alembic_config(database_url)

    assert "user_id" in _colunas_de_employees(engine)
    try:
        command.downgrade(config, "0003")
        colunas = _colunas_de_employees(engine)
        assert "employees" in _tabelas(engine), "a 0004 não pode derrubar a tabela"
        assert "user_id" not in colunas, "downgrade da 0004 deixou `user_id` para trás"
        assert colunas >= {"id", "tenant_id", "unit_id", "name", "active"}, colunas
    finally:
        command.upgrade(config, "head")

    assert "user_id" in _colunas_de_employees(engine)


def test_rodar_as_migrations_nao_desliga_logger_que_ja_existe(
    engine: Engine, database_url: str
) -> None:
    """Issue #26 (finding F1 da #6) — o Alembic in-process não cega o log da app.

    O `fileConfig` de `migrations/env.py` roda a cada comando do Alembic; com o
    default `disable_existing_loggers=True`, todo `logging.getLogger(__name__)`
    criado antes — na suíte, na coleta — ficava `disabled=True`, e um teste de
    `caplog` só passava se rodasse antes do primeiro uso de `engine`. Aqui o
    logger nasce **antes** de um comando do Alembic e é conferido depois dele, no
    mesmo teste: o resultado não depende da ordem da suíte.

    Desde a #86 o `alembic_config` da suíte pula o `fileConfig`
    (`configure_logger=False`); este teste tira a chave para que o `fileConfig`
    rode de fato — é o caminho de um chamador in-process que não a passa. O
    `fileConfig` troca handlers e nível do root, devolvidos no `finally`.
    """
    logger = logging.getLogger("restaurant_hub.tests.sentinela_do_alembic")
    logger.disabled = False
    config = alembic_config(database_url)
    del config.attributes["configure_logger"]
    root = logging.getLogger()
    handlers, nivel = list(root.handlers), root.level

    try:
        command.upgrade(config, "head")
        assert root.level == logging.WARNING, "o fileConfig não rodou: o teste perdeu o objeto"
    finally:
        root.handlers[:] = handlers
        root.setLevel(nivel)

    assert not logger.disabled


def _extensoes(engine: Engine) -> set[str]:
    with engine.connect() as conexao:
        return {linha[0] for linha in conexao.execute(text("SELECT extname FROM pg_extension"))}


def test_migration_criou_as_seis_tabelas_de_scheduling_e_a_extensao(engine: Engine) -> None:
    """CA10, metade do `upgrade` — a `0006_scheduling` chegou ao banco, com `btree_gist`."""
    assert _tabelas(engine) >= _TABELAS_DE_SCHEDULING
    assert "btree_gist" in _extensoes(engine)


@pytest.mark.slow
def test_downgrade_da_0006_remove_as_seis_tabelas_e_deixa_a_extensao(
    engine: Engine, database_url: str
) -> None:
    """CA10, metade do `downgrade` — descer **um passo**, até a revisão anterior à `0006`.

    O alvo é lido do `down_revision` da própria `0006`, não escrito à mão: a cadeia já
    foi reencadeada uma vez (a `0005` da Stage 3.11 correu em paralelo). Descer
    até `base` não mediria nada: a `0003.downgrade` derruba staff junto, e uma
    `0006.downgrade` vazia sobreviveria. A extensão fica — pode ter existido antes, e
    outro objeto pode depender dela.
    """
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0006").down_revision
    assert isinstance(anterior, str), anterior

    try:
        command.downgrade(config, anterior)
        tabelas = _tabelas(engine)
        assert tabelas & _TABELAS_DE_SCHEDULING == set(), sorted(tabelas & _TABELAS_DE_SCHEDULING)
        assert tabelas >= _TABELAS_DE_STAFF | _TABELAS_ESPERADAS
        assert "btree_gist" in _extensoes(engine)
    finally:
        command.upgrade(config, "head")

    assert _tabelas(engine) >= _TABELAS_DE_SCHEDULING


@pytest.mark.slow
def test_0007_unidade_anterior_fica_com_o_fuso_default(engine: Engine, database_url: str) -> None:
    """Issue #198 — a unidade gravada **no schema anterior** ganha `America/Sao_Paulo`.

    A unidade é inserida com o banco na revisão anterior à `0007` (sem a coluna), e o
    `upgrade` roda por cima dela: é o `DEFAULT` do `ADD COLUMN` que a preenche. O alvo
    é lido do `down_revision` da própria `0007`, para sobreviver a um reencadeamento.
    """
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0007").down_revision
    assert isinstance(anterior, str), anterior
    try:
        command.downgrade(config, anterior)
        assert "timezone" not in _colunas_de(engine, "units")
        with engine.begin() as conexao:
            conexao.execute(
                text("INSERT INTO restaurants (id, name) VALUES ('r-tz', 'Cantina do Fuso')")
            )
            conexao.execute(
                text(
                    "INSERT INTO units (id, restaurant_id, name) VALUES ('u-tz', 'r-tz', 'Centro')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            fuso = conexao.execute(
                text("SELECT timezone FROM units WHERE id = 'u-tz'")
            ).scalar_one()
        assert fuso == "America/Sao_Paulo"
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM units WHERE id = 'u-tz'"))
            conexao.execute(text("DELETE FROM restaurants WHERE id = 'r-tz'"))


@pytest.mark.slow
def test_downgrade_da_0007_remove_so_a_coluna_timezone(engine: Engine, database_url: str) -> None:
    """Descer um passo: `units` fica, com as colunas anteriores, e `timezone` some."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0007").down_revision
    assert isinstance(anterior, str), anterior

    assert "timezone" in _colunas_de(engine, "units")
    try:
        command.downgrade(config, anterior)
        colunas = _colunas_de(engine, "units")
        assert "timezone" not in colunas
        assert colunas >= {"id", "restaurant_id", "name"}, colunas
    finally:
        command.upgrade(config, "head")

    assert "timezone" in _colunas_de(engine, "units")


# ---------------------------------------------------------------------------
# Issue #241 — `0008_employees_one_login_per_unit` (ADR 0.0.0025)
# ---------------------------------------------------------------------------

_INDICE_DA_0008 = "uq_employees_tenant_unit_user"


def _indices_de_employees(engine: Engine) -> set[str]:
    with engine.connect() as conexao:
        linhas = conexao.execute(
            text("SELECT indexname FROM pg_indexes WHERE tablename = 'employees'")
        )
        return {linha[0] for linha in linhas}


def _revisao_atual(engine: Engine) -> str:
    with engine.connect() as conexao:
        return str(conexao.execute(text("SELECT version_num FROM alembic_version")).scalar_one())


@pytest.mark.slow
def test_downgrade_da_0008_remove_so_o_indice_de_um_login_por_unidade(
    engine: Engine, database_url: str
) -> None:
    """Descer um passo: `employees` fica com os outros índices, e o da `0008` some."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0008").down_revision
    assert isinstance(anterior, str), anterior

    assert _INDICE_DA_0008 in _indices_de_employees(engine)
    try:
        command.downgrade(config, anterior)
        indices = _indices_de_employees(engine)
        assert _INDICE_DA_0008 not in indices
        assert {"pk_employees", "ix_employees_tenant_unit"} <= indices, indices
    finally:
        command.upgrade(config, "head")

    assert _INDICE_DA_0008 in _indices_de_employees(engine)


@pytest.mark.slow
def test_0008_sobre_duplicata_da_unidade_falha_e_nao_aplica_nada(
    engine: Engine, database_url: str
) -> None:
    """ADR 0.0.0025 §5 — a migration não conserta dados: aborta, e o banco fica na `0007`.

    As duas linhas são gravadas com o banco na revisão anterior (sem o índice), como só a
    corrida da issue as produzia pela API. Depois de apagá-las, o `upgrade` passa.
    """
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0008").down_revision
    assert isinstance(anterior, str), anterior
    try:
        command.downgrade(config, anterior)
        with engine.begin() as conexao:
            for id_ in ("e-dup-1", "e-dup-2"):
                conexao.execute(
                    text(
                        "INSERT INTO employees "
                        "(id, tenant_id, unit_id, name, workload_kind, weekly_hours, active, "
                        "user_id) VALUES (:id, 't-dup', 'u-dup', 'Ana', 'on_demand', NULL, "
                        "true, 'login-dup')"
                    ),
                    {"id": id_},
                )

        with pytest.raises(IntegrityError):
            command.upgrade(config, "head")

        assert _revisao_atual(engine) == anterior
        assert _INDICE_DA_0008 not in _indices_de_employees(engine)
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM employees WHERE tenant_id = 't-dup'"))
        command.upgrade(config, "head")

    assert _INDICE_DA_0008 in _indices_de_employees(engine)


# ---------------------------------------------------------------------------
# Stage 4.8 — `0009_scheduling_settings_version` (ADR 4.8.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0009_poe_a_versao_1_na_linha_existente_e_o_downgrade_a_remove(
    engine: Engine, database_url: str
) -> None:
    """A linha semeada antes da `0009` nasce na versão 1; descer um passo tira só a coluna."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0009").down_revision
    assert isinstance(anterior, str), anterior
    politicas = (
        "overlap",
        "rest_between_shifts",
        "daily_cap",
        "weekly_cap",
        "workload",
        "function_mismatch",
        "over_coverage",
        "break_divergence",
    )
    colunas = ", ".join(f"{p}_enabled, {p}_mode" for p in politicas)
    valores = ", ".join("true, 'warn'" for _ in politicas)
    try:
        command.downgrade(config, anterior)
        assert "version" not in _colunas_de(engine, "scheduling_settings")
        with engine.begin() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO scheduling_settings (tenant_id, week_start, day_cutoff, "
                    f"{colunas}, min_rest_minutes, daily_cap_minutes, weekly_cap_minutes, "
                    "workload_tolerance_minutes, workload_direction) VALUES "
                    f"('t-0009', 'monday', '05:00', {valores}, 660, 600, 2640, 0, 'excess')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            versao = conexao.execute(
                text("SELECT version FROM scheduling_settings WHERE tenant_id = 't-0009'")
            ).scalar_one()
            padrao = conexao.execute(
                text(
                    "SELECT column_default FROM information_schema.columns "
                    "WHERE table_name = 'scheduling_settings' AND column_name = 'version'"
                )
            ).scalar_one()
        assert (versao, padrao) == (1, None)
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM scheduling_settings WHERE tenant_id = 't-0009'"))
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Issue #282 — `0010_sessions_acting_tenant` (ADR 0.0.0029)
# ---------------------------------------------------------------------------


def _fks_de_sessions(engine: Engine) -> set[str]:
    with engine.connect() as conexao:
        linhas = conexao.execute(
            text(
                "SELECT constraint_name FROM information_schema.table_constraints "
                "WHERE table_name = 'sessions' AND constraint_type = 'FOREIGN KEY'"
            )
        )
        return {linha[0] for linha in linhas}


@pytest.mark.slow
def test_downgrade_da_0010_remove_so_a_coluna_do_acesso_como_dono(
    engine: Engine, database_url: str
) -> None:
    """Descer um passo: `sessions` volta às colunas de antes, com a FK do usuário."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0010").down_revision
    assert anterior == "0009"

    assert "acting_tenant_id" in _colunas_de(engine, "sessions")
    assert "fk_sessions_acting_tenant" in _fks_de_sessions(engine)
    try:
        command.downgrade(config, anterior)
        assert "acting_tenant_id" not in _colunas_de(engine, "sessions")
        assert _fks_de_sessions(engine) == {"fk_sessions_user"}
    finally:
        command.upgrade(config, "head")

    assert "acting_tenant_id" in _colunas_de(engine, "sessions")


# ---------------------------------------------------------------------------
# Stage 4.6 — `0011_scheduling_settings_notify_on_publish` (ADR 4.6.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0011_desliga_o_aviso_na_linha_existente_e_o_downgrade_o_remove(
    engine: Engine, database_url: str
) -> None:
    """A linha gravada antes da `0011` nasce sem aviso; descer um passo tira só a coluna."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0011").down_revision
    assert anterior == "0010", anterior
    politicas = (
        "overlap",
        "rest_between_shifts",
        "daily_cap",
        "weekly_cap",
        "workload",
        "function_mismatch",
        "over_coverage",
        "break_divergence",
    )
    colunas = ", ".join(f"{p}_enabled, {p}_mode" for p in politicas)
    valores = ", ".join("true, 'warn'" for _ in politicas)
    try:
        command.downgrade(config, anterior)
        assert "notify_on_publish" not in _colunas_de(engine, "scheduling_settings")
        assert "version" in _colunas_de(engine, "scheduling_settings")
        with engine.begin() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO scheduling_settings (tenant_id, week_start, day_cutoff, "
                    f"{colunas}, min_rest_minutes, daily_cap_minutes, weekly_cap_minutes, "
                    "workload_tolerance_minutes, workload_direction, version) VALUES "
                    f"('t-0011', 'monday', '05:00', {valores}, 660, 600, 2640, 0, 'excess', 3)"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            aviso, versao = conexao.execute(
                text(
                    "SELECT notify_on_publish, version FROM scheduling_settings "
                    "WHERE tenant_id = 't-0011'"
                )
            ).one()
            padrao = conexao.execute(
                text(
                    "SELECT column_default FROM information_schema.columns "
                    "WHERE table_name = 'scheduling_settings' "
                    "AND column_name = 'notify_on_publish'"
                )
            ).scalar_one()
        assert (aviso, versao, padrao) == (False, 3, None)
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM scheduling_settings WHERE tenant_id = 't-0011'"))
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Issue #259 — `0012_users_is_active` (ADR 0.0.0036)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0012_a_conta_existente_nasce_ativa_e_o_downgrade_remove_so_a_coluna(
    engine: Engine, database_url: str
) -> None:
    """Conta que nascesse desativada na migração deixaria todo mundo do lado de fora."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0012").down_revision
    assert anterior == "0011", anterior
    try:
        command.downgrade(config, "0012")
        depois = _colunas_de(engine, "users")
        assert "is_active" in depois
        command.downgrade(config, anterior)
        assert _colunas_de(engine, "users") == depois - {"is_active"}
        with engine.begin() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO users (id, email, role, tenant_id, password_hash) "
                    "VALUES ('u-0012', 'u-0012@x.com', 'platform_admin', NULL, 'h')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            ativa = conexao.execute(
                text("SELECT is_active FROM users WHERE id = 'u-0012'")
            ).scalar_one()
        assert ativa is True
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM users WHERE id = 'u-0012'"))
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Stage 9.1 — `0013_catalog_products` (ADR 9.1.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0013_cria_products_e_o_downgrade_remove_so_ela(engine: Engine, database_url: str) -> None:
    """A revisão anterior sai do script: quem integra as branches da onda a reencadeia."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0013").down_revision
    assert isinstance(anterior, str), anterior
    no_head = _tabelas(engine)
    try:
        # As tabelas das migrations seguintes saem antes, para medir só este passo.
        command.downgrade(config, "0013")
        antes = _tabelas(engine)
        assert "products" in antes
        # Primeiro até a própria 0013: as revisões seguintes também removem tabelas.
        command.downgrade(config, "0013")
        na_0013 = _tabelas(engine)
        command.downgrade(config, anterior)
        assert na_0013 - _tabelas(engine) == {"products"}
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 9.2 — `0014_inventory` (ADR 9.2.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_downgrade_da_0014_remove_so_as_tabelas_de_inventory(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0014").down_revision
    assert isinstance(anterior, str)

    assert _tabelas(engine) >= _TABELAS_DE_INVENTORY
    try:
        command.downgrade(config, anterior)
        restantes = _tabelas(engine)
        assert restantes & _TABELAS_DE_INVENTORY == set()
        assert restantes >= _TABELAS_ESPERADAS | _TABELAS_DE_STAFF | _TABELAS_DE_SCHEDULING
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) >= _TABELAS_DE_INVENTORY


# ---------------------------------------------------------------------------
# Stage 10.1 — `0016_pos_sales` (ADR 10.1.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_downgrade_da_0016_remove_as_tabelas_de_pos_e_o_upgrade_as_refaz(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0016").down_revision
    assert isinstance(anterior, str)

    assert _tabelas(engine) >= _TABELAS_DE_POS
    try:
        command.downgrade(config, anterior)
        assert _tabelas(engine) & _TABELAS_DE_POS == set()
        assert _tabelas(engine) >= _TABELAS_ESPERADAS
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) >= _TABELAS_DE_POS


# ---------------------------------------------------------------------------
# Stage 11.3 — `0021_catalog_menu` (ADR 11.3.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0021_cria_o_cardapio_preserva_o_produto_e_o_downgrade_desfaz(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0021").down_revision
    assert isinstance(anterior, str)
    chave = text("SELECT count(*) FROM pg_constraint WHERE conname = 'uq_products_tenant_id'")
    try:
        command.downgrade(config, "0021")
        na_0021 = _tabelas(engine)
        command.downgrade(config, anterior)
        assert na_0021 - _tabelas(engine) == {"menu_items", "sold_out_products"}
        with engine.begin() as conexao:
            assert conexao.execute(chave).scalar_one() == 0
            conexao.execute(
                text(
                    "INSERT INTO products (id, tenant_id, name, active, version) "
                    "VALUES ('p-0021', 't-0021', 'Moqueca', true, 1)"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            assert conexao.execute(chave).scalar_one() == 1
            assert conexao.execute(text("SELECT count(*) FROM menu_items")).scalar_one() == 0
            assert conexao.execute(
                text("SELECT name FROM products WHERE id = 'p-0021'")
            ).scalar_one()
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM products WHERE id = 'p-0021'"))
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Stage 11.2 — `0017_ordering` (ADR 11.2.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0017_cria_as_tabelas_de_ordering_e_o_downgrade_remove_so_elas(
    engine: Engine, database_url: str
) -> None:
    """A partir da própria revisão, e não do `head`: outras migrations podem vir depois dela."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0017").down_revision
    assert isinstance(anterior, str), anterior
    try:
        command.downgrade(config, "0017")
        com_ordering = _tabelas(engine)
        command.downgrade(config, anterior)
        assert com_ordering - _tabelas(engine) == {
            "dining_tables",
            "table_services",
            "orders",
            "order_items",
        }
    finally:
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Stage 13.2 — `0019_billing` (ADR 13.1.0002)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0019_cria_so_as_tabelas_de_billing_e_nenhuma_linha(
    engine: Engine, database_url: str
) -> None:
    """O restaurante que já existia não ganha linha: sem linha, está em teste sem prazo."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0019").down_revision
    assert isinstance(anterior, str)
    try:
        command.downgrade(config, anterior)
        antes = _tabelas(engine)
        assert antes & _TABELAS_DE_BILLING == set()
        with engine.begin() as conexao:
            conexao.execute(text("INSERT INTO restaurants (id, name) VALUES ('r-0019', 'Antigo')"))
        command.upgrade(config, "0019")
        assert _tabelas(engine) - antes == _TABELAS_DE_BILLING
        with engine.connect() as conexao:
            assert conexao.execute(text("SELECT count(*) FROM subscriptions")).scalar_one() == 0
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM restaurants WHERE id = 'r-0019'"))


# ---------------------------------------------------------------------------
# Stage 7.4 — `0020_timeclock` (ADR 7.4.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_downgrade_da_0020_remove_so_as_tabelas_de_timeclock(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0020").down_revision
    assert isinstance(anterior, str)

    assert _tabelas(engine) >= _TABELAS_DE_TIMECLOCK
    try:
        command.downgrade(config, anterior)
        restantes = _tabelas(engine)
        assert restantes & _TABELAS_DE_TIMECLOCK == set()
        assert restantes >= _TABELAS_ESPERADAS | _TABELAS_DE_STAFF | _TABELAS_DE_SCHEDULING
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) >= _TABELAS_DE_TIMECLOCK


# ---------------------------------------------------------------------------
# Stage 12.2 — `0018_delivery` (ADR 12.1.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_downgrade_da_0018_remove_so_as_tabelas_de_delivery(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0018").down_revision
    assert isinstance(anterior, str)
    no_head = _tabelas(engine)
    try:
        # As tabelas das migrations seguintes saem antes, para medir só este passo.
        command.downgrade(config, "0018")
        antes = _tabelas(engine)
        assert antes >= _TABELAS_DE_DELIVERY
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == _TABELAS_DE_DELIVERY
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 9.4 — `0015_invoices` (ADRs 9.4.0001 e 9.4.0002)
# ---------------------------------------------------------------------------

_LANCAMENTO_MANUAL = (
    "INSERT INTO stock_entries (tenant_id, unit_id, ingredient_id, number, kind, delta, "
    "balance_after, recorded_by, recorded_at) "
    "VALUES ('t1', 'u1', 'i1', 1, 'receipt', 2, 2, 'ana', now())"
)
_NOTA = (
    "INSERT INTO invoices (id, tenant_id, unit_id, access_key, supplier_tax_id, supplier_name, "
    "issued_at, received_by, received_at) "
    "VALUES ('n1', 't1', 'u1', 'chave', '11222333000181', 'F', now(), 'ana', now())"
)
_LANCAMENTO_DE_NOTA = (
    "INSERT INTO stock_entries (tenant_id, unit_id, ingredient_id, number, kind, delta, "
    "balance_after, recorded_by, recorded_at, invoice_id, invoice_item) "
    "VALUES ('t1', 'u1', 'i1', 2, 'invoice', 2, 4, 'ana', now(), 'n1', 1)"
)


@pytest.mark.slow
def test_a_0015_preserva_o_livro_e_so_volta_sem_lancamento_de_nota(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    try:
        command.downgrade(config, "0014")
        assert _tabelas(engine) & _TABELAS_DE_NOTA == set()
        with engine.begin() as conexao:
            conexao.execute(
                text("INSERT INTO ingredients VALUES ('i1', 't1', 'Tomate', 'kg')"),
            )
            conexao.execute(text(_LANCAMENTO_MANUAL))

        command.upgrade(config, "0015")
        assert _tabelas(engine) >= _TABELAS_DE_NOTA
        with engine.begin() as conexao:
            conexao.execute(text(_NOTA))
            conexao.execute(text(_LANCAMENTO_DE_NOTA))
        with pytest.raises(IntegrityError):
            command.downgrade(config, "0014")

        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM stock_entries WHERE kind = 'invoice'"))
        command.downgrade(config, "0014")
        with engine.connect() as conexao:
            livro = conexao.execute(text("SELECT number, kind FROM stock_entries")).all()
        assert [tuple(linha) for linha in livro] == [(1, "receipt")]
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM stock_entries"))
            conexao.execute(text("DELETE FROM ingredients"))
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Stage 13.6 — `0023_module_settings` (ADR 13.6.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0023_cria_module_settings_vazia_e_o_downgrade_remove_so_ela(
    engine: Engine, database_url: str
) -> None:
    """Sem backfill: o restaurante que já existia fica sem linha e recebe o default do código."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0023").down_revision
    assert isinstance(anterior, str), anterior
    try:
        command.downgrade(config, "0023")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == {"module_settings"}
        with engine.begin() as conexao:
            conexao.execute(text("INSERT INTO restaurants (id, name) VALUES ('r-0023', 'R')"))
        command.upgrade(config, "head")
        with engine.connect() as conexao:
            linhas = conexao.execute(
                text("SELECT count(*) FROM module_settings WHERE restaurant_id = 'r-0023'")
            ).scalar_one()
        assert linhas == 0
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM restaurants WHERE id = 'r-0023'"))


# ---------------------------------------------------------------------------
# Stage 9.5 — `0022_recipes` (ADR 9.5.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0022_cria_as_tabelas_da_ficha_e_o_downgrade_remove_so_elas(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0022").down_revision
    assert isinstance(anterior, str), anterior
    no_head = _tabelas(engine)
    try:
        # As tabelas das migrations seguintes saem antes, para medir só este passo.
        command.downgrade(config, "0022")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == _TABELAS_DA_FICHA
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 13.5 — `0024_signups` (ADR 13.5.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0024_cria_e_remove_so_as_tabelas_do_cadastro(engine: Engine, database_url: str) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0024").down_revision
    assert isinstance(anterior, str)
    try:
        command.downgrade(config, anterior)
        antes = _tabelas(engine)
        assert antes & _TABELAS_DO_CADASTRO == set()
        command.upgrade(config, "0024")
        assert _tabelas(engine) - antes == _TABELAS_DO_CADASTRO
    finally:
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Stage 13.3 — `0025_subscription_charges` (ADR 13.3.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_o_downgrade_da_0025_remove_so_as_cobrancas(engine: Engine, database_url: str) -> None:
    """O pagamento registrado fica: a cobrança aponta para ele, não o contrário."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0025").down_revision
    assert isinstance(anterior, str)
    no_head = _tabelas(engine)
    try:
        command.downgrade(config, "0025")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == {"subscription_charges"}
        assert _tabelas(engine) >= _TABELAS_DE_BILLING
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 10.3 — `0026_pos_connection` (ADRs 10.3.0001 e 10.3.0002)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_downgrade_da_0026_remove_a_ligacao_com_o_pdv_e_deixa_a_venda(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0026").down_revision
    assert isinstance(anterior, str)

    assert _tabelas(engine) >= _TABELAS_DA_LIGACAO_DE_POS
    try:
        command.downgrade(config, anterior)
        assert _tabelas(engine) & _TABELAS_DA_LIGACAO_DE_POS == set()
        assert _tabelas(engine) >= _TABELAS_DE_POS
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) >= _TABELAS_DA_LIGACAO_DE_POS


# ---------------------------------------------------------------------------
# Stage 12.3 — `0028_delivery_runs` (ADR 12.3.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0028_cria_a_saida_e_o_downgrade_remove_so_o_que_ela_criou(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0028").down_revision
    assert isinstance(anterior, str), anterior
    no_head = _tabelas(engine)

    def tem_a_chave() -> bool:
        with engine.connect() as conexao:
            return bool(
                conexao.execute(
                    text(
                        "SELECT count(*) FROM pg_constraint WHERE conname = 'uq_deliveries_address'"
                    )
                ).scalar_one()
            )

    try:
        # As tabelas das migrations seguintes saem antes, para medir só este passo.
        command.downgrade(config, "0028")
        antes = _tabelas(engine)
        assert tem_a_chave()
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == _TABELAS_DA_SAIDA
        assert not tem_a_chave()
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 11.4 — `0030_order_request_key` (ADR 11.4.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0030_poe_a_chave_do_envio_nula_no_pedido_que_ja_existia(
    engine: Engine, database_url: str
) -> None:
    """A coluna vai e volta sem tocar no pedido gravado, e só ela muda em `orders`."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0030").down_revision
    assert isinstance(anterior, str), anterior
    colunas = text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = 'orders'"
    )
    truncar_tudo(engine)
    try:
        command.downgrade(config, "0030")
        with engine.connect() as conexao:
            depois = set(conexao.execute(colunas).scalars())
        command.downgrade(config, anterior)
        with engine.begin() as conexao:
            assert depois - set(conexao.execute(colunas).scalars()) == {"request_key"}
            conexao.execute(
                text(
                    "INSERT INTO dining_tables (id, tenant_id, unit_id, name, code, active) "
                    "VALUES ('m', 't', 'u', '1', 'c', true)"
                )
            )
            conexao.execute(
                text(
                    "INSERT INTO table_services "
                    "(id, tenant_id, unit_id, table_id, opened_by, opened_at) "
                    "VALUES ('s', 't', 'u', 'm', 'ana', now())"
                )
            )
            conexao.execute(
                text(
                    "INSERT INTO orders (id, tenant_id, unit_id, service_id, table_id, "
                    "author_kind, author_id, placed_at, status, version) "
                    "VALUES ('o1', 't', 'u', 's', 'm', 'attendant', 'ana', now(), 'received', 1), "
                    "('o2', 't', 'u', 's', 'm', 'attendant', 'ana', now(), 'received', 1)"
                )
            )
        command.upgrade(config, "0030")
        with engine.connect() as conexao:
            assert conexao.execute(
                text("SELECT request_key FROM orders ORDER BY id")
            ).scalars().all() == [None, None]
    finally:
        command.upgrade(config, "head")
        truncar_tudo(engine)


# ---------------------------------------------------------------------------
# Stage 9.6 — `0027_sales_depletions` (ADR 9.6.0001)
# ---------------------------------------------------------------------------

_DIA_BAIXADO = (
    "INSERT INTO sales_depletions (tenant_id, unit_id, day, revision, first_depleted_at, "
    "depleted_by, depleted_at) VALUES ('t1', 'u1', '2026-12-27', 1, now(), 'ana', now())"
)
_LANCAMENTO_DE_VENDA = (
    "INSERT INTO stock_entries (tenant_id, unit_id, ingredient_id, number, kind, delta, "
    "balance_after, recorded_by, recorded_at, sales_day, sales_revision) "
    "VALUES ('t1', 'u1', 'i1', 2, 'sale', -3, -1, 'ana', now(), '2026-12-27', 1)"
)


@pytest.mark.slow
def test_a_0027_preserva_o_livro_e_so_volta_sem_lancamento_de_venda(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0027").down_revision
    assert isinstance(anterior, str), anterior
    try:
        # As migrations seguintes saem antes, para medir só este passo.
        command.downgrade(config, "0027")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == {"sales_depletions"}
        with engine.begin() as conexao:
            conexao.execute(text("INSERT INTO ingredients VALUES ('i1', 't1', 'Tomate', 'kg')"))
            conexao.execute(text(_LANCAMENTO_MANUAL))

        command.upgrade(config, "0027")
        with engine.begin() as conexao:
            conexao.execute(text(_DIA_BAIXADO))
            conexao.execute(text(_LANCAMENTO_DE_VENDA))
        with pytest.raises(IntegrityError):
            command.downgrade(config, anterior)

        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM stock_entries WHERE kind = 'sale'"))
        command.downgrade(config, anterior)
        with engine.connect() as conexao:
            livro = conexao.execute(text("SELECT number, kind FROM stock_entries")).all()
        assert [tuple(linha) for linha in livro] == [(1, "receipt")]
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("DELETE FROM stock_entries"))
            conexao.execute(text("DELETE FROM ingredients"))
        command.upgrade(config, "head")


# ---------------------------------------------------------------------------
# Stage 9.7 — `0029_replenishment` (ADR 9.7.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0029_cria_as_tabelas_de_reposicao_e_o_downgrade_remove_so_elas(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0029").down_revision
    assert isinstance(anterior, str), anterior
    no_head = _tabelas(engine)
    try:
        command.downgrade(config, "0029")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == _TABELAS_DE_REPOSICAO
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 12.4 — `0032_courier_link` (ADR 12.4.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0032_poe_a_equipe_no_desfecho_que_ja_existia(engine: Engine, database_url: str) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0032").down_revision
    assert isinstance(anterior, str), anterior
    paradas = text("SELECT * FROM delivery_run_stops ORDER BY position")
    truncar_tudo(engine)
    try:
        command.downgrade(config, "0032")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == _TABELAS_DO_LINK
        with engine.begin() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO couriers (id, tenant_id, unit_id, name, phone, active, version) "
                    "VALUES ('c', 't', 'u', 'João', '11 97777-6666', true, 1)"
                )
            )
            conexao.execute(
                text(
                    "INSERT INTO deliveries (id, tenant_id, unit_id, customer_name, "
                    "customer_address, amount_due, status, courier_id, created_at, dispatched_at, "
                    "finished_at, version) VALUES "
                    "('d1', 't', 'u', 'Ana', 'Rua B', 1, 'delivered', 'c', now(), now(), now(), 3),"
                    "('d2', 't', 'u', 'Bia', 'Rua C', 1, 'en_route', 'c', now(), now(), NULL, 2)"
                )
            )
            conexao.execute(
                text(
                    "INSERT INTO delivery_runs (id, tenant_id, unit_id, courier_id, status, "
                    "created_at, departed_at, version) "
                    "VALUES ('r', 't', 'u', 'c', 'en_route', now(), now(), 3)"
                )
            )
            conexao.execute(
                text(
                    "INSERT INTO delivery_run_stops (tenant_id, unit_id, run_id, position, "
                    "delivery_id, active, outcome, finished_at) VALUES "
                    "('t', 'u', 'r', 1, 'd1', true, 'delivered', now()), "
                    "('t', 'u', 'r', 2, 'd2', true, NULL, NULL)"
                )
            )
            originais = [dict(linha) for linha in conexao.execute(paradas).mappings()]
        command.upgrade(config, "0032")
        with engine.connect() as conexao:
            assert [dict(linha) for linha in conexao.execute(paradas).mappings()] == [
                {**originais[0], "settled_by": "team"},
                {**originais[1], "settled_by": None},
            ]
    finally:
        command.upgrade(config, "head")
        truncar_tudo(engine)


# ---------------------------------------------------------------------------
# Stage 12.5 — `0034_delivery_pos_orders` (ADR 12.5.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_0034_cria_e_tira_so_a_tabela_dos_pedidos_do_pdv(engine: Engine, database_url: str) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0034").down_revision
    assert isinstance(anterior, str), anterior
    no_head = _tabelas(engine)
    truncar_tudo(engine)
    try:
        # As tabelas das migrations seguintes saem antes, para medir só este passo.
        command.downgrade(config, "0034")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == {"delivery_pos_orders"}
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Stage 11.5 — `0033_till_submissions` (ADR 11.5.0001)
# ---------------------------------------------------------------------------

_UNICA_DE_ORDERS = "SELECT count(*) FROM pg_constraint WHERE conname = 'uq_orders_unit_id'"


@pytest.mark.slow
def test_a_0033_cria_o_envio_vazio_e_o_downgrade_remove_so_ele(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0033").down_revision
    assert isinstance(anterior, str), anterior
    no_head = _tabelas(engine)
    try:
        command.downgrade(config, "0033")
        antes = _tabelas(engine)
        command.downgrade(config, anterior)
        assert antes - _tabelas(engine) == {"till_submissions"}
        with engine.connect() as conexao:
            assert conexao.execute(text(_UNICA_DE_ORDERS)).scalar_one() == 0
        command.upgrade(config, "0033")
        with engine.connect() as conexao:
            assert conexao.execute(text(_UNICA_DE_ORDERS)).scalar_one() == 1
    finally:
        command.upgrade(config, "head")
    assert _tabelas(engine) == no_head


# ---------------------------------------------------------------------------
# Issue #426 — `0035_stock_entry_request_key` (ADR 9.2.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0035_poe_a_chave_do_envio_nula_no_lancamento_que_ja_existia(
    engine: Engine, database_url: str
) -> None:
    """A coluna vai e volta sem tocar no livro gravado, e só ela muda em `stock_entries`."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0035").down_revision
    assert isinstance(anterior, str), anterior
    livro = text("SELECT * FROM stock_entries ORDER BY number")
    truncar_tudo(engine)
    try:
        command.downgrade(config, "0035")
        command.downgrade(config, anterior)
        with engine.begin() as conexao:
            conexao.execute(text("INSERT INTO ingredients VALUES ('i1', 't1', 'Tomate', 'kg')"))
            conexao.execute(text(_LANCAMENTO_MANUAL))
            (original,) = [dict(linha) for linha in conexao.execute(livro).mappings()]
        command.upgrade(config, "0035")
        with engine.connect() as conexao:
            depois = [dict(linha) for linha in conexao.execute(livro).mappings()]
        assert depois == [{**original, "request_key": None}]
        command.downgrade(config, anterior)
        with engine.connect() as conexao:
            assert [dict(linha) for linha in conexao.execute(livro).mappings()] == [original]
    finally:
        command.upgrade(config, "head")
        truncar_tudo(engine)


# ---------------------------------------------------------------------------
# Issue #437 — `0036_account_name` (ADR 0.0.0039)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0036_deixa_sem_nome_a_conta_que_ja_existia(engine: Engine, database_url: str) -> None:
    """A coluna vai e volta sem tocar na conta gravada, e só ela muda em `users`."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0036").down_revision
    assert isinstance(anterior, str), anterior
    contas = text("SELECT * FROM users")
    truncar_tudo(engine)
    try:
        command.downgrade(config, "0036")
        command.downgrade(config, anterior)
        with engine.begin() as conexao:
            conexao.execute(
                text(
                    "INSERT INTO users (id, email, role, tenant_id, password_hash) "
                    "VALUES ('u1', 'u1@x.com', 'platform_admin', NULL, 'h')"
                )
            )
            (original,) = [dict(linha) for linha in conexao.execute(contas).mappings()]
        command.upgrade(config, "0036")
        with engine.connect() as conexao:
            depois = [dict(linha) for linha in conexao.execute(contas).mappings()]
        assert depois == [{**original, "name": None}]
        command.downgrade(config, anterior)
        with engine.connect() as conexao:
            assert [dict(linha) for linha in conexao.execute(contas).mappings()] == [original]
    finally:
        command.upgrade(config, "head")
        truncar_tudo(engine)


# ---------------------------------------------------------------------------
# Issue #437 — `0037_delivery_request_keys` (ADR 12.1.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0037_poe_a_chave_do_envio_nula_no_que_ja_existia(
    engine: Engine, database_url: str
) -> None:
    """A coluna vai e volta sem tocar no que estava gravado, nas duas tabelas."""
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0037").down_revision
    assert isinstance(anterior, str), anterior
    gravar = {
        "couriers": "INSERT INTO couriers (id, tenant_id, unit_id, name, phone, active, version) "
        "VALUES ('c', 't', 'u', 'João', '11 97777-6666', true, 1)",
        "deliveries": "INSERT INTO deliveries (id, tenant_id, unit_id, customer_name, "
        "customer_address, amount_due, status, created_at, version) "
        "VALUES ('d', 't', 'u', 'Ana', 'Rua B', 1, 'pending', now(), 1)",
    }

    def linhas() -> dict[str, dict[str, object]]:
        with engine.connect() as conexao:
            return {
                tabela: dict(conexao.execute(text(f"SELECT * FROM {tabela}")).mappings().one())
                for tabela in gravar
            }

    truncar_tudo(engine)
    try:
        command.downgrade(config, "0037")
        command.downgrade(config, anterior)
        with engine.begin() as conexao:
            for comando in gravar.values():
                conexao.execute(text(comando))
        originais = linhas()
        command.upgrade(config, "0037")
        assert linhas() == {t: {**linha, "request_key": None} for t, linha in originais.items()}
        command.downgrade(config, anterior)
        assert linhas() == originais
    finally:
        command.upgrade(config, "head")
        truncar_tudo(engine)


# ---------------------------------------------------------------------------
# Issue #445 — `0038_not_stock_items` (ADR 9.4.0003)
# ---------------------------------------------------------------------------

_LIGACAO_DE_ITEM = (
    "INSERT INTO supplier_item_links (tenant_id, unit_id, supplier_tax_id, item_code, item_unit, "
    "ingredient_id, factor) VALUES ('t1', 'u1', '11222333000181', 'TOM-01', 'CX', 'i1', 20)"
)
_MARCA_DE_ITEM = (
    "INSERT INTO supplier_item_links (tenant_id, unit_id, supplier_tax_id, item_code, item_unit) "
    "VALUES ('t1', 'u1', '11222333000181', 'FRETE', 'UN')"
)
_ITEM_FORA_DO_ESTOQUE = (
    "INSERT INTO invoice_not_stock_items (tenant_id, unit_id, invoice_id, item_number, item_code, "
    "item_unit, description, sold_quantity, total) "
    "VALUES ('t1', 'u1', 'n1', 2, 'FRETE', 'UN', 'FRETE ENTREGA', 1, 35)"
)


@pytest.mark.slow
def test_a_0038_preserva_a_ligacao_e_so_apaga_a_marca_na_volta(
    engine: Engine, database_url: str
) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0038").down_revision
    assert isinstance(anterior, str), anterior
    ligacoes = text("SELECT * FROM supplier_item_links ORDER BY item_code")
    truncar_tudo(engine)
    try:
        command.downgrade(config, "0038")
        command.downgrade(config, anterior)
        assert "invoice_not_stock_items" not in _tabelas(engine)
        with engine.begin() as conexao:
            conexao.execute(text("INSERT INTO ingredients VALUES ('i1', 't1', 'Tomate', 'kg')"))
            conexao.execute(text(_NOTA))
            conexao.execute(text(_LIGACAO_DE_ITEM))
            original = conexao.execute(ligacoes).all()
        with pytest.raises(IntegrityError), engine.begin() as conexao:
            conexao.execute(text(_MARCA_DE_ITEM))

        command.upgrade(config, "0038")
        with engine.begin() as conexao:
            assert conexao.execute(ligacoes).all() == original
            conexao.execute(text(_MARCA_DE_ITEM))
            conexao.execute(text(_ITEM_FORA_DO_ESTOQUE))

        command.downgrade(config, anterior)
        with engine.begin() as conexao:
            assert conexao.execute(ligacoes).all() == original
            assert conexao.execute(text("SELECT id FROM invoices")).scalar_one() == "n1"
        with pytest.raises(IntegrityError), engine.begin() as conexao:
            conexao.execute(text(_MARCA_DE_ITEM))
    finally:
        command.upgrade(config, "head")
        truncar_tudo(engine)


# ---------------------------------------------------------------------------
# Issue #453 — `0039_schedule_assignments_index` (ADR 4.4.0001)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_0039_poe_e_tira_so_o_indice_das_alocacoes(engine: Engine, database_url: str) -> None:
    config = alembic_config(database_url)
    anterior = ScriptDirectory.from_config(config).get_revision("0039").down_revision
    assert isinstance(anterior, str), anterior

    def indices() -> set[str | None]:
        return {indice["name"] for indice in inspect(engine).get_indexes("schedule_assignments")}

    truncar_tudo(engine)
    try:
        command.downgrade(config, "0039")
        assert indices() == {"ix_schedule_assignments_schedule_demand"}
        command.downgrade(config, anterior)
        assert indices() == set()
        command.upgrade(config, "0039")
        assert indices() == {"ix_schedule_assignments_schedule_demand"}
    finally:
        command.upgrade(config, "head")
