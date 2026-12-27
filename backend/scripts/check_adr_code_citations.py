"""Guard: doc cita ADR, código/config do repo e doc de processo por âncora, nunca por linha.

Uso:
    python scripts/check_adr_code_citations.py
    python scripts/check_adr_code_citations.py --repo .

Issue #154, ADR 0.0.0019; os docs de processo (`LAYOUT.md`, runbooks, concept e
technical de Stage) entraram na issue #174 (ADR 0.0.0031). Ligado em
`make docs-check`. Terceiro da família de
`check_roadmap_citations.py` (ADR 0.0.0012) e `check_domain_citations.py` (ADR
0.0.0017, que também cobre o `overview.md`).

---

**Por que número de linha não serve.** Um ADR `accepted` ganha banner de errata
no topo e seção de supersessão parcial no fim (CONVENTIONS §5); o código muda a
cada PR. `ADR 4.1.0003 (c) linhas 95–97` e `employee.py 113–116` passam a apontar
para o vizinho sem erro em lugar nenhum.

**A forma estável** (CONVENTIONS §5, "Citação a ADR e a código"):

    ADR 4.1.0003 (c) › "`block` for overlap (one person in two places)"
    ADR 3.1.0001 §Decision (i) › "adjacent intervals do not conflict"
    `employee.py` › `Employee.__post_init__`
    `.importlinter` › `[importlinter:contract:bc-independence]`

*ADR:* `ADR N.N.NNNN` (ou `ADRs`, lista `/0002`, link, nome do arquivo
`N_N_NNNN-slug.md`), um localizador livre sem número de linha (`§Decision 2`,
`(c)`, `§Alternative B`) e, para apontar dentro dele, ` › "<trecho>"` — texto do
ADR, comparado sem `*`, crase, `>` de citação e com o espaço normalizado.

*Código e config:* o arquivo (`<nome>.py`, caminho, `.importlinter`,
`pyproject.toml`, `*.yml`...) e o símbolo depois de ` › ` (`Classe.metodo`,
constante, chave de config, nome de teste).

*Doc de processo:* o `LAYOUT.md`, um runbook (`docs/runbooks/*.md`, pelo nome) ou o
concept/technical de uma Stage (pelo caminho ou por `Stage 3.6 concept`/`concept
3.5`), a seção (`§2`, `§Maintenance`) e um rótulo opcional depois de ` › `.

**As regras.**

1. *Sem número de linha* depois de uma referência a ADR ou a arquivo de código do
   repo (`x.py:113`, `x.py 113–116`, `linha 130`, `#L130`, `ADR N.N.NNNN:79`), no
   mesmo trecho de citação (até `|`, fim de frase, parágrafo ou outra fonte).
2. *O trecho do ADR resolve*: o ADR existe em `docs/adr/` e cada `"<trecho>"`
   depois de ` › ` está no texto dele. O localizador não é conferido (os ADRs não
   têm forma única de subseção).

**O símbolo de código e a seção de doc de processo não são conferidos.** Os
concepts e technicals de Stages `done` descrevem o código do seu tempo; conferir
o símbolo contra o HEAD reprovaria o histórico a cada refatoração. O ganho do
símbolo é que ele não se desloca com uma linha inserida acima e é buscável
(`git log -S`). Pelo mesmo motivo a seção do LAYOUT (que perdeu a §8 em
`ccb97aea`) e a do concept não são.
Depois de um doc de processo, o número logo após a referência é linha mesmo
seguido de palavra (`LAYOUT.md 38 marca`); depois de código, não.

**Fora do gate.**
- Arquivo que não é do repo (`engine/base.py` do SQLAlchemy 2.0.51,
  `fastapi/routing.py`): cita uma versão fixa de terceiro, que não muda. É do
  repo o arquivo cujo caminho citado é sufixo de um arquivo do repo, ou cujo nome
  sem pasta é nome de um arquivo do repo.
- Bloco cercado (```` ``` ````): é saída capturada (traceback), não ponteiro.
- Doc de processo num literal que continua com espaço (`` `concept.md 301–308` ``):
  é a forma proibida citada como exemplo (ADR 0.0.0019), não ponteiro.
- A §7 dos `technical.md` (registro histórico), como nos outros dois gates.

Códigos de saída:
  0  nenhuma citação por linha e todo trecho de ADR resolve
  1  há citação por linha ou trecho que não resolve (arquivo:linha + motivo)
  2  `docs/adr/` sem ADR (fail closed)
"""

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ADR_DIR = Path("docs") / "adr"

PASTAS_VARRIDAS = ("docs", ".claude", ".github")


# Monorepo (issue #288): `--repo` é o backend, e o `.claude/`, o `.github/` e os
# `.md` de entrada moram na raiz do git, um nível acima. Varridos de lá quando o
# pai do repo é a raiz de um checkout (tem `.git`); numa árvore de teste solta, não.
PASTAS_DA_RAIZ = (".claude", ".github")


def raiz_do_monorepo(repo_root: Path) -> Path | None:
    """O pai de `repo_root`, se ele é a raiz do checkout (o monorepo); senão `None`."""
    pai = repo_root.parent
    return pai if (pai / ".git").exists() and not (repo_root / ".git").exists() else None


def _rel(caminho: Path, repo_root: Path) -> str:
    """O caminho relativo ao repo, com `../` para o que mora na raiz do monorepo."""
    return Path(os.path.relpath(caminho, repo_root)).as_posix()


# Onde mora o código e a config que os docs citam.
PASTAS_DE_CODIGO = ("src", "tests", "scripts", "migrations", ".github", ".claude")
_IGNORADAS = {".venv", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache", "htmlcov"}

_SECAO_7 = re.compile(r"^## 7\.", re.MULTILINE)
_ERRATA = re.compile(r"^## Errata\b.*$", re.MULTILINE)
_PROXIMA_SECAO = re.compile(r"^## ", re.MULTILINE)
_CERCA = re.compile(r"^\s*(```|~~~)")

# --- Referências ---------------------------------------------------------------

_ID = r"\d+\.\d+\.\d{4}"
_REF_ADR = re.compile(
    rf"\[?\bADRs?\s+(?P<id>{_ID})"
    # lista: 3.4.0006/0008, 4.1.0007–0012
    rf"(?:\s*(?:[/–,-]|\be\b|\band\b)\s*(?:{_ID}|\d{{4}})\b)*"
    r"\]?(?:\([^)\s]*\))?"
    r"|`?\[?`?(?P<arquivo>\d+_\d+_\d{4})-[\w-]+\.md`?\]?(?:\([^)\s]*\))?`?"
)
_EXT_DE_CODIGO = r"py|pyi|toml|ini|cfg|yml|yaml|json|sh|ps1|lock"
_REF_CODIGO = re.compile(
    rf"(?<![\w./-])(?P<caminho>(?:[\w.-]+/)*(?:[\w-][\w.-]*\.(?:{_EXT_DE_CODIGO})|\.importlinter"
    r"|Makefile|Dockerfile|\.pre-commit-config\.yaml))"
    r"(?![\w-])`?(?:\]\([^)\s]*\))?"
)

# Docs de processo (issue #174, ADR 0.0.0031): o `LAYOUT.md`, um runbook de
# `docs/runbooks/` e o concept/technical de uma Stage — pelo nome do arquivo (com
# caminho, crase ou link) ou, para a Stage, pela prosa com o número
# (`Stage 3.6 concept`, `the 4.1 technical`, `concept 4.2`, `concept da Stage 3.1`).
RUNBOOKS_DIR = Path("docs") / "runbooks"
_TIPO_DE_STAGE = r"concept|technical"
_N_M = r"(?<![\w.])\d+\.\d+(?![\d.]*\d)"


def regex_de_doc_de_processo(runbooks: list[str]) -> re.Pattern[str]:
    """Referência a doc de processo; `runbooks` são os nomes sem `.md` de `docs/runbooks/`."""
    nomes = "|".join(["LAYOUT", "concept", "technical", *(re.escape(n) for n in runbooks)])
    return re.compile(
        rf"(?<![\w./-])(?P<caminho>(?:[\w.-]+/)*(?:{nomes})\.md)"
        r"(?![\w-])`?(?:\]\([^)\s]*\))?"
        rf"|\bLAYOUT\b(?=[ \t]+§)"
        rf"|(?:\b(?:Stage\s+)?{_N_M}\s+(?:{_TIPO_DE_STAGE})\b"
        rf"|\b(?:{_TIPO_DE_STAGE})\s+(?:(?:da|of(?:\s+the)?)\s+)?(?:Stage\s+)?{_N_M})",
        re.IGNORECASE,
    )


def runbooks(repo_root: Path) -> list[str]:
    """Os nomes sem `.md` dos runbooks do repo."""
    return sorted(c.stem for c in (repo_root / RUNBOOKS_DIR).glob("*.md"))


# --- Regra 1: número de linha (mesma leitura dos outros dois gates) ------------

_FIM_DO_TRECHO = re.compile(
    r"\||(?<!\bl)(?<!\bll)\.(?=[\s*_)\]]|$)|\n\s*\n"
    r"|`?[\w./-]+\.(?:md|py|toml|yml|yaml|ini|cfg)`?|`\.[\w-]+`"
    r"|\bADRs?\s+\d|\boverview\b|\bCLT\b|\b(?:concept|technical)\b"
)
_MAX_TRECHO = 240
_NEUTROS = (
    re.compile(r"§\S*"),  # localizador de seção (ADR §2): o número dele não é linha
    re.compile(r'\*?"(?:[^"\n]|\n(?![ \t>]*\n))*"\*?'),  # texto citado (pode quebrar linha)
    re.compile(r"\*[^*\n]+\*"),  # ênfase / citação em itálico
    re.compile(r"`[^`\n]*`"),  # literal
    re.compile(r"\d{4}-\d{2}(?:-\d{2})?(?:/\d{2})?"),  # data (e 2026-08-08/09)
    re.compile(r"\b\d[\d.]*/\d{4}\b"),  # número/ano de norma (Decreto 9.772/2019)
    re.compile(r"\d+(?:\.\d+)+(?:\s*[–-]\s*\d+)?"),  # seção/versão/ADR, com faixa (antes de Stage)
    re.compile(r"\b(?:Stages?|Steps?)\s+\d+(?:\.\d+)?(?:\s*[–/-]\s*\d+(?:\.\d+)?)?", re.IGNORECASE),
    re.compile(r"#\d+"),  # issue / PR
    re.compile(r"https?://\S+"),  # URL
    re.compile(r"\btask-\d+|\bTasks?\s+\d+(?:\s*[/–,-]\s*\d+)*", re.IGNORECASE),  # Task
    re.compile(r"\b0\d\b"),  # número com zero à esquerda (Task 06): linha não tem
    re.compile(r"\b\d+,\d+(?=[^\W\d_]|\b)"),  # decimal com vírgula (22,33h)
    re.compile(r"\b(?:default|padrão)\s+\d+", re.IGNORECASE),  # valor default
    re.compile(r"(?:→|->|=)\s*[1-5]\d{2}\b"),  # → 201, = 422
    re.compile(r"\b[1-5]\d{2}(?:/[1-5]\d{2})+\b"),  # lista de status (401/403/404)
    re.compile(  # status HTTP depois de verbo ou artigo
        r"\b(?:HTTP|status|responde|devolve|retorna|returns?|produced?|vira|a|o|em|um|uma|do|da|ao|no"
        r"|the|an?|for|with|by|is|are|same|answers?)\s+[1-5]\d{2}\b",
        re.IGNORECASE,
    ),
    re.compile(  # número de regra, lei, invariante, critério, decisão, divergência
        r"\b(?:invariantes?|regras?|rules?|passos?|itens?|item|CA|decisão|decision|divergência"
        r"|laws?|leis?)\s+#?\d+",
        re.IGNORECASE,
    ),
    re.compile(r"\b\d{1,2}:\d{2}\b"),  # hora (08:00)
    re.compile(r"\b[^\W\d_]{3,9}/\d{4}\b"),  # mês/ano (jul/2026)
    re.compile(r"\d+\(\d+\)|,\s*(?:19|20)\d{2}\b|\b\w+\d:\d{4}\b"),  # bibliografia
    re.compile(r"\b(?:PEP|RFC)\s+\d+"),  # PEP 615, RFC 9110
)
_NUMERO_DE_LINHA = re.compile(r"(?<![\w])\d{2,4}(?=\s*(?:[,;:)/–\]-]|$|\(|(?:e|and)\s+\d))")
_LINHA_EXPLICITA = re.compile(
    r"\b(?:linhas?|lines?|ll?\.|ln)\s*~?\d{1,4}\b|(?<![\w#])L\d{2,4}\b", re.IGNORECASE
)
_FRAGMENTO_DE_LINHA = re.compile(r"#L\d+")
# Logo depois da referência: `x.py:113`, `x.py 113`, `x.py (113)`, `ADR N:79`, `x.py` linha 3,
# `x.py`, 113–116, `x.py` — 113, `x.py` @113 e o par com barra (`x.py` 113/116).
_NUMERO_IMEDIATO = re.compile(
    r"^`?[ \t]*[:,@—]?[ \t]*\(?[ \t]*(?:(?:linhas?|lines?|ll?\.)[ \t]*)?\d{1,4}\b"
    r"(?!\.\d|-\d{2}-\d)"  # versão (2.2) e data (2026-07-27) não são linha
    r"(?!\s*\N{MULTIPLICATION SIGN}|\s+(?!(?:e|and)\s+\d)[^\W\d_])",  # "(25 tests)": quantidade
    re.IGNORECASE,
)
# Logo depois de um doc de processo, o número de 2 a 4 dígitos é linha mesmo seguido de
# palavra (`LAYOUT.md` 38 marca o diretório): prosa sobre um doc não o conta, como faz com
# código ("13 → 15"). Um dígito só é linha com a palavra (`(1)` enumera).
_NUMERO_IMEDIATO_DE_DOC = re.compile(
    r"^`?[ \t]*[:,@—]?[ \t]*\(?[ \t]*(?:(?:(?:linhas?|lines?|ll?\.)[ \t]*)?\d{2,4}"
    r"|(?:linhas?|lines?|ll?\.)[ \t]*\d)\b(?!\.\d|-\d{2}-\d)",
    re.IGNORECASE,
)


# Depois do nome, o literal continua com espaço: `` `concept.md 301–308` `` é a forma
# proibida citada como exemplo (ADR 0.0.0019), não ponteiro — como no gate de domínio.
_RESTO_DO_LITERAL = re.compile(r"[ \t][^`\n]*`")


def _e_exemplo_em_literal(texto: str, ref: re.Match[str]) -> bool:
    """A referência está num literal que continua depois do nome (a forma citada como exemplo)."""
    inicio_da_linha = texto.rfind("\n", 0, ref.start()) + 1
    dentro = texto.count("`", inicio_da_linha, ref.start()) % 2 == 1
    return (
        dentro
        and ref.group(0)[-1] not in "`)"  # o literal fechou (ou é link) antes do número
        and _RESTO_DO_LITERAL.match(texto, ref.end()) is not None
    )


# --- Regra 2: trecho do ADR ------------------------------------------------------

_LOCALIZADOR = re.compile(
    r"(?:[ \t]+(?:§[\w.-]+(?:[ \t]+(?:[A-Z]\b|\d+\b|\([a-z]{1,4}\)))?|\([a-z]{1,4}\)"
    r"|(?:Decision|Alternative|Option)[ \t]+[\w.]+))*"
)
_ROTULO = r'(?:"[^"\n]+"|`[^`\n]+`)'
_TRECHOS = re.compile(rf" › (?P<rotulos>{_ROTULO}(?:, {_ROTULO})*)")
_ROTULO_ITEM = re.compile(_ROTULO)
_ROTULO_MAL_FORMADO = re.compile(r'[ \t]*(?:->|>|›)[ \t]*["`]')


def normaliza(texto: str) -> str:
    """Sem `*`, sem crase, sem o `>` de citação no começo da linha e com o espaço colapsado."""
    sem_citacao = re.sub(r"^\s*>\s?", "", texto, flags=re.MULTILINE)
    return " ".join(re.sub(r"[*`]", "", sem_citacao).split())


@dataclass(frozen=True)
class Adr:
    """Um ADR: caminho relativo e texto normalizado."""

    rel: str
    texto: str
    cru: str


def adrs(repo_root: Path) -> dict[str, Adr]:
    """`N.N.NNNN` → ADR, a partir do nome do arquivo `N_N_NNNN-slug.md`."""
    resultado: dict[str, Adr] = {}
    for caminho in sorted((repo_root / ADR_DIR).glob("*.md")):
        m = re.match(r"(\d+)_(\d+)_(\d{4})-", caminho.name)
        if m:
            cru = caminho.read_text(encoding="utf-8-sig")
            resultado[".".join(m.groups())] = Adr(
                caminho.relative_to(repo_root).as_posix(), normaliza(cru), cru
            )
    return resultado


def arquivos_de_codigo(repo_root: Path) -> tuple[set[str], set[str]]:
    """(caminhos relativos, nomes sem pasta) dos arquivos de código e config do repo."""
    caminhos: set[str] = set()
    for item in repo_root.iterdir():
        if item.is_file():
            caminhos.add(item.name)
    for pasta in PASTAS_DE_CODIGO:
        base = repo_root / pasta
        if not base.is_dir():
            continue
        for item in base.rglob("*"):
            partes = set(item.relative_to(repo_root).parts)
            if item.is_file() and not partes & _IGNORADAS:
                caminhos.add(item.relative_to(repo_root).as_posix())
    return caminhos, {c.rsplit("/", 1)[-1] for c in caminhos}


def e_do_repo(citado: str, caminhos: set[str], nomes: set[str]) -> bool:
    """O arquivo citado é do repo: caminho que é sufixo de um arquivo do repo, ou nome sem pasta."""
    if "/" not in citado:
        return citado in nomes
    sufixo = re.sub(r"^(?:\.\.?/)+", "", citado)
    return any(c == sufixo or c.endswith("/" + sufixo) for c in caminhos)


_ID_NA_LISTA = re.compile(rf"(?<![\w.]){_ID}|(?<=[/–,\s-])\d{{4}}\b")


def ids_da_lista(citacao: str, primeiro: str) -> list[str]:
    """Os ADRs de uma referência em lista: `ADRs 3.4.0006/0008` → `3.4.0006`, `3.4.0008`."""
    if not citacao.lstrip("[").startswith("ADR"):
        return [primeiro]
    ids: list[str] = []
    prefixo = ""
    for m in _ID_NA_LISTA.finditer(citacao.split("](", 1)[0]):
        if "." in m.group(0):
            ids.append(m.group(0))
            prefixo = m.group(0).rsplit(".", 1)[0]
        else:
            ids.append(f"{prefixo}.{m.group(0)}")
    return ids or [primeiro]


def _linha_de(texto: str, pos: int) -> int:
    return texto.count("\n", 0, pos) + 1


def _trecho(texto: str, fim_da_ref: int) -> tuple[str, str]:
    resto = texto[fim_da_ref : fim_da_ref + _MAX_TRECHO]
    fim = _FIM_DO_TRECHO.search(resto)
    if fim:
        return resto, resto[: fim.start()]
    if fim_da_ref + _MAX_TRECHO < len(texto):
        # Janela cortada no meio da frase: a última palavra pode continuar ("404 for"),
        # e o `$` do número de linha a leria como fim de citação.
        return resto, resto[: resto.rstrip().rfind(" ") + 1]
    return resto, resto


def _tem_numero_de_linha(resto: str, trecho: str, *, solto: bool = True) -> bool:
    """Número de linha no trecho. `solto=False` (código) só lê o número logo depois do arquivo
    e a palavra "linha": prosa sobre código conta coisas ("13 → 15", "sobe de 22 para 34")."""
    limpo = trecho
    for neutro in _NEUTROS:
        limpo = neutro.sub(" ", limpo)
    return bool(
        _NUMERO_IMEDIATO.match(resto)
        or _LINHA_EXPLICITA.search(limpo)
        or (solto and _NUMERO_DE_LINHA.search(limpo))
    )


def sem_blocos_cercados(texto: str) -> str:
    """O texto com o frontmatter e os blocos cercados em branco (a numeração das linhas fica)."""
    linhas = texto.split("\n")
    if linhas and linhas[0] == "---" and "---" in linhas[1:]:
        fim = linhas.index("---", 1)
        linhas[: fim + 1] = [""] * (fim + 1)
    dentro = False
    for i, linha in enumerate(linhas):
        if _CERCA.match(linha):
            dentro = not dentro
            linhas[i] = ""
        elif dentro:
            linhas[i] = ""
    return "\n".join(linhas)


def problemas_no_texto(
    texto: str,
    todos: dict[str, Adr],
    caminhos: set[str],
    nomes: set[str],
    nomes_de_runbook: list[str] | None = None,
) -> list[tuple[int, str]]:
    """(linha, motivo) de cada citação por linha a ADR ou código e de cada trecho quebrado."""
    texto = sem_blocos_cercados(texto)
    achados: list[tuple[int, str]] = []
    for ref in _REF_ADR.finditer(texto):
        ident = ref.group("id") or ".".join(ref.group("arquivo").split("_"))
        linha = _linha_de(texto, ref.start())
        resto, trecho = _trecho(texto, ref.end())
        if _FRAGMENTO_DE_LINHA.search(ref.group(0)) or _tem_numero_de_linha(resto, trecho):
            citado = (ref.group(0) + trecho).replace("\n", " ").strip()
            achados.append((linha, f"citação por número de linha ao ADR {ident}: {citado[:100]!r}"))
        local = _LOCALIZADOR.match(texto, ref.end())
        pos = local.end() if local else ref.end()
        if (m := _TRECHOS.match(texto, pos)) is None:
            if _ROTULO_MAL_FORMADO.match(texto, pos) and not texto.startswith(" › ", pos):
                achados.append((linha, f'trecho do ADR {ident} fora da forma ` › "trecho"`'))
            continue
        lista = ids_da_lista(ref.group(0), ident)
        faltam = [i for i in lista if i not in todos]
        if faltam:
            achados.append((linha, f"ADR {faltam[0]} não existe em {ADR_DIR.as_posix()}/"))
            continue
        adr = todos[ident]
        for rotulo in _ROTULO_ITEM.findall(m.group("rotulos")):
            # Numa lista (`ADRs 3.4.0006/0008 › "x"`), o trecho pode estar em qualquer um deles.
            achou = any(
                rotulo.strip("`") in todos[i].cru
                if rotulo.startswith("`")
                else normaliza(rotulo.strip('"')) in todos[i].texto
                for i in lista
            )
            if not achou:
                achados.append((linha, f"trecho {rotulo} não existe no ADR {ident} ({adr.rel})"))
    for ref in _REF_CODIGO.finditer(texto):
        citado = ref.group("caminho")
        if not e_do_repo(citado, caminhos, nomes):
            continue
        resto, trecho = _trecho(texto, ref.end())
        if (
            _FRAGMENTO_DE_LINHA.search(ref.group(0))
            or _FRAGMENTO_DE_LINHA.match(resto)
            or _tem_numero_de_linha(resto, trecho, solto=False)
        ):
            linha = _linha_de(texto, ref.start())
            mostrado = (ref.group(0) + trecho).replace("\n", " ").strip()
            achados.append((linha, f"citação por número de linha a {citado}: {mostrado[:100]!r}"))
    achados.extend(linhas_a_docs_de_processo(texto, nomes_de_runbook or []))
    return sorted(achados)


def linhas_a_docs_de_processo(texto: str, nomes_de_runbook: list[str]) -> list[tuple[int, str]]:
    """(linha, motivo) de cada citação por linha ao LAYOUT, a runbook ou a concept/technical."""
    achados: list[tuple[int, str]] = []
    for ref in regex_de_doc_de_processo(nomes_de_runbook).finditer(texto):
        if _e_exemplo_em_literal(texto, ref):
            continue
        resto, trecho = _trecho(texto, ref.end())
        if (
            _FRAGMENTO_DE_LINHA.search(ref.group(0))
            or _FRAGMENTO_DE_LINHA.match(resto)
            or _NUMERO_IMEDIATO_DE_DOC.match(resto)
            or _tem_numero_de_linha("", trecho, solto=False)
        ):
            citado = ref.group("caminho") or " ".join(ref.group(0).split())
            mostrado = (ref.group(0) + trecho).replace("\n", " ").strip()
            motivo = f"citação por número de linha a {citado}: {mostrado[:100]!r}"
            achados.append((_linha_de(texto, ref.start()), motivo))
    return achados


def texto_varrido(caminho: Path) -> str:
    """O arquivo inteiro, menos a §7 de um technical.md e a `## Errata` de um ADR.

    As duas são registro histórico: a errata de ponteiro de um ADR conta o número que ele
    *dizia* e o que passou a dizer (ADR 3.4.0001), e reescrevê-la apagaria o fato registrado.
    As linhas cortadas viram linhas em branco, para o `arquivo:linha` dos achados não mudar.
    """
    texto = caminho.read_text(encoding="utf-8-sig")
    if caminho.name == "technical.md" and (m := _SECAO_7.search(texto)):
        return texto[: m.start()]
    if caminho.parent.name == "adr" and (m := _ERRATA.search(texto)):
        fim = _PROXIMA_SECAO.search(texto, m.end())
        corte = fim.start() if fim else len(texto)
        return texto[: m.start()] + "\n" * texto.count("\n", m.start(), corte) + texto[corte:]
    return texto


def arquivos(repo_root: Path) -> list[Path]:
    """Os .md que podem citar ADR ou código."""
    candidatos = list(repo_root.glob("*.md"))
    for pasta in PASTAS_VARRIDAS:
        candidatos.extend((repo_root / pasta).rglob("*.md"))
    if (raiz := raiz_do_monorepo(repo_root)) is not None:
        candidatos.extend(raiz.glob("*.md"))
        for pasta in PASTAS_DA_RAIZ:
            candidatos.extend((raiz / pasta).rglob("*.md"))
    return sorted(set(candidatos))


def problemas(repo_root: Path) -> list[str]:
    """Todas as violações (`arquivo:linha: motivo`); `FATAL:` se não há ADR para conferir."""
    todos = adrs(repo_root)
    if not todos:
        return [f"FATAL: nenhum ADR em {ADR_DIR.as_posix()}/"]
    caminhos, nomes = arquivos_de_codigo(repo_root)
    de_runbook = runbooks(repo_root)
    saida: list[str] = []
    for arquivo in arquivos(repo_root):
        rel = _rel(arquivo, repo_root)
        texto = texto_varrido(arquivo)
        for linha, motivo in problemas_no_texto(texto, todos, caminhos, nomes, de_runbook):
            saida.append(f"{rel}:{linha}: {motivo}")
    return saida


def main() -> int:
    """Varre os docs e reprova citação por linha a ADR ou código e trecho de ADR que não resolve."""
    parser = argparse.ArgumentParser(
        description=(
            "Reprova citação a ADR, a código ou a doc de processo por número de linha"
            " (issues #154 e #174)"
        )
    )
    parser.add_argument("--repo", default=".", help="Raiz do repositório (padrão: .)")
    args = parser.parse_args()

    achados = problemas(Path(args.repo).resolve())
    if achados and achados[0].startswith("FATAL:"):
        print(f"check_adr_code_citations: {achados[0]}", file=sys.stderr)
        return 2
    if achados:
        print(
            f"check_adr_code_citations: {len(achados)} problema(s). Cite o ADR por localizador e"
            ' trecho (ADR 4.1.0003 (c) › "trecho") e o código por símbolo'
            " (`x.py` › `Classe.metodo`), e o LAYOUT, o runbook e o concept por seção"
            " (`LAYOUT.md` §2) — CONVENTIONS §5, ADRs 0.0.0019 e 0.0.0031:\n",
            file=sys.stderr,
        )
        for achado in achados:
            print(f"  {achado}", file=sys.stderr)
        return 1
    print(
        "check_adr_code_citations: nenhuma citação por linha a ADR, a código ou a doc de processo."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
