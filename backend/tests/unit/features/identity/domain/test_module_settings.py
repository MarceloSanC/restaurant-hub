"""Os módulos ligados do restaurante, no domínio (Stage 13.6, ADR 13.6.0001)."""

import pytest

from restaurant_hub.features.identity.domain.exceptions.errors import (
    MissingModuleError,
    RequiredModuleError,
    UnknownModuleError,
)
from restaurant_hub.features.identity.domain.value_objects.module_settings import (
    ModuleSettings,
    ProductModule,
)

pytestmark = pytest.mark.unit

_DEFAULT = {
    "scheduling": True,
    "timeclock": True,
    "inventory": False,
    "pos": False,
    "ordering": False,
    "delivery": False,
    "hub": True,
}


def test_o_default_liga_os_modulos_que_ja_tem_tela() -> None:
    """Conjunto exato: módulo novo, ou módulo que passa a nascer ligado, é ato deliberado."""
    assert ModuleSettings.default().choices() == _DEFAULT


def test_a_escolha_inteira_volta_como_foi_feita() -> None:
    escolha = {**_DEFAULT, "timeclock": False, "inventory": True}

    assert ModuleSettings.from_choices(escolha).choices() == escolha


@pytest.mark.parametrize("nome", ["billing", "", "SCHEDULING", "vendas"])
def test_modulo_desconhecido_e_recusado(nome: str) -> None:
    with pytest.raises(UnknownModuleError, match="módulo desconhecido"):
        ModuleSettings.from_choices({**_DEFAULT, nome: True})


@pytest.mark.parametrize("modulo", list(ProductModule))
def test_modulo_faltando_e_recusado_e_nomeado(modulo: ProductModule) -> None:
    escolha = {nome: ligado for nome, ligado in _DEFAULT.items() if nome != modulo.value}

    with pytest.raises(MissingModuleError, match=modulo.value):
        ModuleSettings.from_choices(escolha)


def test_a_escala_nao_se_desliga() -> None:
    with pytest.raises(RequiredModuleError, match="scheduling"):
        ModuleSettings.from_choices({**_DEFAULT, "scheduling": False})


def test_todo_outro_modulo_se_desliga() -> None:
    desligados = {nome: nome == "scheduling" for nome in _DEFAULT}

    assert ModuleSettings.from_choices(desligados).enabled == {ProductModule.SCHEDULING}


@pytest.mark.parametrize("modulo", list(ProductModule))
def test_modulo_que_a_linha_nao_conhece_vale_o_default(modulo: ProductModule) -> None:
    """O aceite da issue #358: módulo novo não pede migration de dados por restaurante.

    A linha gravada antes do módulo é a que não o tem. As demais escolhas ficam as contrárias do
    default, para que ler tudo pelo default reprove.
    """
    gravado = {nome: not ligado for nome, ligado in _DEFAULT.items() if nome != modulo.value}

    lido = ModuleSettings.from_stored(gravado).choices()

    assert lido == {**gravado, modulo.value: _DEFAULT[modulo.value], "scheduling": True}


def test_modulo_gravado_que_o_codigo_nao_conhece_mais_e_ignorado() -> None:
    assert ModuleSettings.from_stored({**_DEFAULT, "extinto": True}) == ModuleSettings.default()
