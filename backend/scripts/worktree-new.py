"""Cria uma worktree git pronta para implementação de uma nova branch.

Permite trabalhar em uma branch separada em paralelo com a branch atual,
sem `git stash`/checkout no checkout principal. Em um único comando:

  1. Valida o nome da branch contra o padrão de CONVENTIONS.md §4.
  2. Confere que a issue referenciada existe no backlog do GitHub
     (gate "issue-first" — GIT-WORKFLOW.md §Princípios fundamentais #1).
     Opcionalmente cria a issue antes via `gh issue create`.
  3. Cria a worktree em `../<repo>-worktrees/<branch-slug>/` saindo de
     `origin/<base>` (default `develop`; `main` para `hotfix/...`). `<repo>`
     é o checkout principal, mesmo rodado de dentro de outra worktree.
  4. Copia `.env` (e `.env.local` se existir) do backend do checkout principal (e o
     `.env.local` do frontend, se houver) e gera
     portas livres no `.env` da worktree (`APP_PORT`/`POSTGRES_PORT`/
     `REDIS_PORT`), levando para elas as URLs que as embutem com host
     loopback: a `DATABASE_URL` (acrescentada se faltar) e a `REDIS_URL`,
     se houver. Livre = fora dos `.env` das worktrees registradas, sem
     container que a publique (inclusive parado) e sem nada ocupando-a no
     host (bind de teste) — o Postgres órfão de uma worktree removida não a
     empresta à nova (issue #84). Grava também o `COMPOSE_PROJECT_NAME` com o
     nome da pasta da worktree (issue #288, abaixo).
  5. Roda `uv sync --locked --extra dev` no backend da worktree (o venv dela, do
     `uv.lock` revisado — lock defasado falha em vez de ser reescrito, issue #65)
     e `npm ci` no frontend dela. Os hooks do git ficam como estão: são um só
     para todas as worktrees e só o checkout principal os instala
     (`scripts/install_hooks.py`, issue #100).
  6. Abre uma nova janela do VS Code na worktree (`code -n <path>`).

Monorepo (issue #288): a worktree é o checkout inteiro, com `backend/` e
`frontend/`. Este script mora em `backend/scripts/`; o `.env` (portas, URLs) e o
venv são do backend, em `<worktree>/backend/`, onde o compose lê. O compose dá ao
projeto o nome da pasta do arquivo, que seria `backend` em toda worktree, e os
Postgres de todas cairiam no mesmo projeto. O `COMPOSE_PROJECT_NAME` no `.env`
devolve a cada uma o nome da pasta dela, o que o `worktree_docker.py` espera.

Uso (de `backend/`):
    uv run python scripts/worktree-new.py <branch>
    uv run python scripts/worktree-new.py feat/42-add-google-login
    uv run python scripts/worktree-new.py feat/89-2-3-s3-adapter
    uv run python scripts/worktree-new.py hotfix/103-prod-bug

    # Criar issue automaticamente antes (substitui <num> no nome):
    uv run python scripts/worktree-new.py feat/-add-google-login \\
        --create-issue --issue-title "feat: adicionar login com Google"

    # Skips:
    uv run python scripts/worktree-new.py fix/57-timeout --no-setup --no-vscode

Convenções respeitadas:
    - Nome de branch em inglês (kebab-case ASCII) — CONVENTIONS.md §1.
    - Formato `<tipo>/<num-issue>-<slug>` ou Stage
      `<tipo>/<num-issue>-<N-M>-<slug>` — CONVENTIONS.md §4.
    - Base remota: `develop` (feat/fix/refactor/...) ou `main` (hotfix).
    - Toda branch nasce numa worktree criada por este script; sem teto
      de quantidade, só sem conflito; o checkout principal fica livre em
      `develop` (o hook `.claude/hooks/git_guard.py` recusa
      `git checkout -b` e `git worktree add` nele). Ver GIT-WORKFLOW.md
      §"Branches em execução".

Exit codes:
  0  worktree criada com sucesso
  1  validação falhou (nome de branch inválido, issue ausente, etc.)
  2  erro de execução de subprocess (git/gh/uv/make)
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import NoReturn
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent

# O critério de loopback é o da guarda da `DATABASE_URL` (issue #85): o script só
# reescreve a URL que a guarda confere. `python scripts/worktree-new.py` já põe
# `scripts/` no `sys.path`; carregado pelo caminho (os testes), não — daí a linha.
# O topo de `database_url_guard` é biblioteca padrão: o script segue rodando sem
# o venv.
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
import worktree_docker  # noqa: E402
from database_url_guard import is_loopback  # noqa: E402

# As pastas das stacks no monorepo (issue #288). `ROOT` é a do backend; a raiz do
# git (o checkout, principal ou worktree) é o pai.
STACK_DIR = ROOT.name
FRONTEND_DIR = "frontend"

# Tipos aceitos no prefixo do branch — espelha CONVENTIONS.md §4.
BRANCH_TYPES = {
    "feat",
    "fix",
    "refactor",
    "test",
    "docs",
    "style",
    "perf",
    "chore",
    "ci",
    "build",
    "hotfix",
}

# Slug do branch: <tipo>/<num>-<slug>  ou  <tipo>/<num>-<N-M>-<slug>
# - <tipo>: um dos BRANCH_TYPES
# - <num>: dígitos (id da issue)
# - <slug>: kebab-case ASCII (a-z, 0-9, -)
# - <N-M> (opcional, só para Stages): dois números separados por '-'
_BRANCH_RE = re.compile(
    r"^(?P<type>[a-z]+)/(?P<num>\d+)-(?:(?P<stage>\d+-\d+)-)?(?P<slug>[a-z0-9][a-z0-9-]{1,})$"
)
# Limite de chars do nome completo do branch (mesma ordem do CONVENTIONS.md §1).
BRANCH_MAX_LEN = 60

# Git e gh escrevem UTF-8; `text=True` sem `encoding` decodifica pelo locale — no
# Windows, cp1252 —, e a worktree em caminho com acento não tinha o `.env` achado:
# as portas dela voltavam à rotação (issue #143). `errors="replace"` porque uma
# mensagem ilegível não deve derrubar o script.
GIT_ENCODING = "utf-8"


# ---------------------------------------------------------------------------
# helpers de IO / processo
# ---------------------------------------------------------------------------


def _force_utf8_stdio() -> None:
    """Garante UTF-8 em stdout/stderr (Windows defaulta cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        if stream.encoding and stream.encoding.lower() == "utf-8":
            continue
        # `sys.stdout` é `TextIO` no typeshed; só o `TextIOWrapper` tem `reconfigure`
        # (sob captura do pytest, o stream é outro objeto e fica como está).
        if isinstance(stream, io.TextIOWrapper):
            with contextlib.suppress(OSError):
                stream.reconfigure(encoding="utf-8")


def _run(
    cmd: list[str], *, cwd: Path | None = None, check: bool = True, capture: bool = False
) -> subprocess.CompletedProcess[str]:
    """Wrapper de subprocess.run com mensagens claras de falha."""
    printable = " ".join(cmd)
    if not capture:
        print(f"  $ {printable}")
    try:
        return subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            check=check,
            text=True,
            encoding=GIT_ENCODING,
            errors="replace",
            capture_output=capture,
        )
    except FileNotFoundError as e:
        print(f"ERRO: executável não encontrado: {cmd[0]} ({e})", file=sys.stderr)
        sys.exit(2)
    except subprocess.CalledProcessError as e:
        print(f"ERRO: comando falhou (exit {e.returncode}): {printable}", file=sys.stderr)
        if capture and e.stdout:
            print(e.stdout, file=sys.stderr)
        if capture and e.stderr:
            print(e.stderr, file=sys.stderr)
        sys.exit(2)


def _info(msg: str) -> None:
    print(f"  • {msg}")


def _section(title: str) -> None:
    print()
    print(f"== {title} ==")


def _fail(msg: str, *, exit_code: int = 1) -> NoReturn:
    print(f"ERRO: {msg}", file=sys.stderr)
    sys.exit(exit_code)


# ---------------------------------------------------------------------------
# validação de nome de branch
# ---------------------------------------------------------------------------


def parse_branch(branch: str) -> dict[str, str]:
    """Valida e decompõe o nome do branch conforme CONVENTIONS.md §4.

    Retorna dict com keys: type, num, stage (pode ser ''), slug, full.
    """
    if len(branch) > BRANCH_MAX_LEN:
        _fail(f"branch tem {len(branch)} chars (limite {BRANCH_MAX_LEN}). Use slug mais curto.")
    m = _BRANCH_RE.match(branch)
    if m is None:
        _fail(
            f"nome de branch inválido: {branch!r}\n"
            "Esperado: <tipo>/<num-issue>-<slug>  ou  <tipo>/<num-issue>-<N-M>-<slug>\n"
            "Exemplos:\n"
            "  feat/42-add-google-login\n"
            "  fix/57-fix-timeout\n"
            "  feat/89-2-3-s3-source-adapter   (Stage 2.3)\n"
            "  hotfix/103-prod-cors\n"
            "Tipo deve ser um de: " + ", ".join(sorted(BRANCH_TYPES))
        )
    parts = m.groupdict()
    if parts["type"] not in BRANCH_TYPES:
        _fail(
            f"tipo de branch inválido: {parts['type']!r}. "
            f"Use um de: {', '.join(sorted(BRANCH_TYPES))}"
        )
    parts["stage"] = parts["stage"] or ""
    parts["full"] = branch
    return parts


def default_base(branch_type: str) -> str:
    """Default da base remota: hotfix → main; resto → develop."""
    return "main" if branch_type == "hotfix" else "develop"


# ---------------------------------------------------------------------------
# git / gh helpers
# ---------------------------------------------------------------------------


def git_common_dir() -> Path:
    """O `.git` comum a todas as worktrees — o do checkout principal —, absoluto."""
    cp = _run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], capture=True)
    return Path(cp.stdout.strip()).resolve()


def main_checkout_root() -> Path:
    """Raiz do checkout principal, rodado dele ou de dentro de uma worktree.

    É o pai do `.git` comum (repositório não bare). O `--show-toplevel` dava a
    raiz da worktree atual: rodado de dentro de uma, a nova ia para
    `<worktree-atual>-worktrees/` com o `.env` da atual (issue #143).
    """
    return git_common_dir().parent


def branch_exists(branch: str) -> tuple[bool, bool]:
    """Retorna (local_exists, remote_exists)."""
    local = (
        subprocess.run(
            ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
            check=False,
        ).returncode
        == 0
    )
    remote = (
        subprocess.run(
            ["git", "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}"],
            check=False,
        ).returncode
        == 0
    )
    return local, remote


def gh_available() -> bool:
    if shutil.which("gh") is None:
        return False
    cp = subprocess.run(
        ["gh", "auth", "status"],
        capture_output=True,
        text=True,
        encoding=GIT_ENCODING,
        errors="replace",
        check=False,
    )
    return cp.returncode == 0


def gh_issue_exists(num: int) -> bool:
    cp = subprocess.run(
        ["gh", "issue", "view", str(num), "--json", "number,state"],
        capture_output=True,
        text=True,
        encoding=GIT_ENCODING,
        errors="replace",
        check=False,
    )
    if cp.returncode != 0:
        return False
    try:
        data = json.loads(cp.stdout)
        return bool(data.get("number") == num)
    except json.JSONDecodeError:
        return False


def gh_issue_create(title: str, body: str) -> int:
    """Cria issue via `gh issue create` e retorna o número."""
    cp = _run(
        ["gh", "issue", "create", "--title", title, "--body", body],
        capture=True,
    )
    # `gh issue create` imprime a URL no stdout, no formato:
    #   https://github.com/<owner>/<repo>/issues/<num>
    lines = cp.stdout.strip().splitlines()
    if not lines:  # exit 0 sem a URL: erro tratado, não `IndexError` (issue #143)
        _fail("`gh issue create` não imprimiu a URL da issue criada.", exit_code=2)
    last_line = lines[-1]
    m = re.search(r"/issues/(\d+)\s*$", last_line)
    if m is None:
        _fail(f"não foi possível extrair o número da issue criada: {last_line!r}", exit_code=2)
    return int(m.group(1))


# ---------------------------------------------------------------------------
# passos principais
# ---------------------------------------------------------------------------


def ensure_issue(num: int, *, create_title: str | None, create_body: str | None) -> int:
    """Garante que a issue existe; cria se solicitado. Retorna o número final.

    Sem `gh`, o número do nome segue sem conferência (aviso, best-effort); sem
    número — o placeholder do `--create-issue` —, não há issue a criar nem a
    conferir, e o script para antes de criar `<tipo>/0-<slug>` (issue #143).
    """
    if not gh_available():
        if num == 0:
            _fail(
                "sem `gh` (indisponível ou não autenticado), a issue do `--create-issue`\n"
                "não pode ser criada, e a branch nasceria sem issue — GIT-WORKFLOW.md\n"
                "§Princípios fundamentais #1. Instale o `gh` e rode `gh auth login`, ou\n"
                "crie a issue à mão e passe o número no nome do branch."
            )
        print(
            "  AVISO: `gh` indisponível ou não autenticado — não posso validar a issue\n"
            "  no GitHub. Prosseguindo (best-effort). Para ativar, instale `gh` e\n"
            "  rode `gh auth login`.",
            file=sys.stderr,
        )
        return num

    if create_title is not None:
        if num != 0:
            _info(f"--create-issue ignorado: já há issue #{num} no nome do branch.")
        else:
            body = create_body or "_criada via scripts/worktree-new.py_"
            _info(f"criando issue: {create_title!r}")
            num = gh_issue_create(create_title, body)
            _info(f"issue criada: #{num}")
            return num

    if num == 0:
        _fail(
            "nome de branch sem número de issue (use `<tipo>/<num>-<slug>` ou "
            "`--create-issue --issue-title ...` para criar uma)."
        )

    if not gh_issue_exists(num):
        _fail(
            f"issue #{num} não encontrada no GitHub (`gh issue view {num}` falha).\n"
            "Toda branch precisa carregar uma issue válida — GIT-WORKFLOW.md "
            "§Princípios fundamentais #1. Crie a issue antes (ou passe "
            "`--create-issue --issue-title ...`)."
        )
    _info(f"issue #{num} OK")
    return num


def compute_worktree_path(repo_root: Path, branch: str, override: str | None) -> Path:
    """Calcula onde a nova worktree vai morar."""
    if override:
        return Path(override).resolve()
    # Slug do branch usado como nome de pasta — substitui '/' por '-'.
    slug = branch.replace("/", "-")
    parent = repo_root.parent / f"{repo_root.name}-worktrees"
    return (parent / slug).resolve()


def create_worktree(
    branch: str, base: str, path: Path, local_exists: bool, remote_exists: bool
) -> None:
    """`git worktree add` saindo de origin/<base> ou da branch existente."""
    path.parent.mkdir(parents=True, exist_ok=True)

    if local_exists:
        _info("branch local já existe — fazendo checkout dela na worktree")
        _run(["git", "worktree", "add", str(path), branch])
    elif remote_exists:
        _info(f"branch remota existe (origin/{branch}) — checkout com tracking")
        _run(["git", "worktree", "add", "--track", "-b", branch, str(path), f"origin/{branch}"])
    else:
        _info(f"criando branch {branch} a partir de origin/{base}")
        _run(["git", "worktree", "add", "-b", branch, str(path), f"origin/{base}"])


def stack_dir(checkout: Path) -> Path:
    """A pasta do backend de um checkout (principal ou worktree): onde ficam `.env` e venv.

    Branch de antes do monorepo (um `hotfix/` saído de `main` antes da release que
    trouxe a #288) não tem `backend/`: aí o backend é a raiz do checkout.
    """
    backend = checkout / STACK_DIR
    return backend if backend.is_dir() else checkout


def copy_env_files(src: Path, dst: Path) -> None:
    """Copia .env e .env.local do backend do checkout principal, se existirem."""
    for name in (".env", ".env.local"):
        f = src / name
        if f.is_file():
            shutil.copy2(f, dst / name)
            _info(f"copiado {name}")


def setup_env(path: Path) -> None:
    """Cria o venv da worktree com `uv sync --locked --extra dev` — sem tocar nos hooks do git.

    Não roda `make setup`: o `pre-commit install` grava no hook, que é do
    diretório comum e vale para todas as worktrees, o python de quem o rodou.
    Com o venv desta worktree lá, removê-la quebrava o commit das outras
    (issue #100). Os hooks são do checkout principal (`scripts/install_hooks.py`).
    """
    if shutil.which("uv") is None:
        print("  AVISO: `uv` não encontrado no PATH — pulando setup do venv.", file=sys.stderr)
        return
    _run(["uv", "sync", "--locked", "--extra", "dev"], cwd=path, check=False)


def setup_frontend(path: Path) -> None:
    """`npm ci` no frontend da worktree, do `package-lock.json` revisado (issue #288).

    Sem o `package.json` (branch de antes do monorepo) não há o que instalar; sem o
    `npm` no PATH, avisa e segue — a worktree do backend continua utilizável.
    """
    if not (path / "package.json").is_file():
        _info(f"sem {path.name}/package.json — nada a instalar no frontend")
        return
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        print("  AVISO: `npm` não encontrado no PATH — pulando o `npm ci`.", file=sys.stderr)
        return
    _run([npm, "ci"], cwd=path, check=False)


def open_vscode(path: Path) -> None:
    code = shutil.which("code") or shutil.which("code.cmd")
    if code is None:
        print(f"\n  `code` não está no PATH. Abra manualmente:\n     {path}")
        return
    # `-n` força nova janela (não reaproveita a janela atual).
    _run([code, "-n", str(path)], check=False)


# ---------------------------------------------------------------------------
# auto-geração de portas para worktrees paralelas
# ---------------------------------------------------------------------------

# Defaults espelham os do docker-compose.yml e .env.example.
PORT_DEFAULTS: dict[str, int] = {
    "APP_PORT": 8000,
    "POSTGRES_PORT": 5432,
    "REDIS_PORT": 6379,
}
# Limite de offset para detectar caso degenerado (>100 worktrees).
PORT_OFFSET_MAX = 100

# URLs que carregam, por dentro, a porta que o compose publica no host. A app lê
# a URL inteira (`DATABASE_URL`, settings.py), não as portas soltas: deslocar só a
# `POSTGRES_PORT` deixava a worktree com a URL do checkout principal — ou, sem a
# chave, com o default do Settings, porta 5432 — e a suíte recriava o schema do
# banco de outra frente (issue #58).
URL_PORT_KEYS: dict[str, str] = {
    "DATABASE_URL": "POSTGRES_PORT",
    "REDIS_URL": "REDIS_PORT",
}
# Ausente do `.env`, a URL entra com o default que a app usaria, na porta da
# worktree: sem `DATABASE_URL`, o checkout principal fala com o default do
# Settings, e a worktree passa a falar com o mesmo banco deslocado. Só a
# `DATABASE_URL` tem leitor hoje; a `REDIS_URL` é reescrita se existir, nunca
# acrescentada. Quando a app ganhar leitor de outra URL, o default dela entra
# aqui — sem ele, a worktree que não herdar a chave fica no default do Settings,
# na porta do checkout principal. `tests/unit/test_worktree_new.py` cobra a
# igualdade com o default de `Settings.database_url`.
URL_DEFAULTS: dict[str, str] = {
    "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/restaurant_hub",
}


def _list_worktree_paths() -> list[Path]:
    """Caminhos de todas as worktrees registradas (inclui a principal)."""
    cp = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        encoding=GIT_ENCODING,
        errors="replace",
        check=False,
    )
    if cp.returncode != 0:
        return []
    out: list[Path] = []
    for line in cp.stdout.splitlines():
        if line.startswith("worktree "):
            out.append(Path(line.split(" ", 1)[1]))
    return out


def _collect_used_ports(skip: Path | None = None) -> dict[str, set[int]]:
    """Lê `.env` de todas as worktrees existentes e retorna as portas já
    em uso por chave. Os defaults (8000/5432/6379) entram como "usados"
    porque a worktree principal os herda do compose quando não há `.env`.
    """
    used: dict[str, set[int]] = {k: {v} for k, v in PORT_DEFAULTS.items()}
    skip_resolved = skip.resolve() if skip else None
    for wt in _list_worktree_paths():
        try:
            if skip_resolved and wt.resolve() == skip_resolved:
                continue
        except OSError:
            continue
        # O `.env` do backend (issue #288) e o da raiz, de worktree de antes do
        # monorepo ainda em voo: as duas seguram portas.
        text = ""
        for envfile in (wt / STACK_DIR / ".env", wt / ".env"):
            try:
                text += envfile.read_text(encoding="utf-8", errors="replace") + "\n"
            except OSError:
                continue
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, _, value = stripped.partition("=")
            key = key.strip()
            if key not in used:
                continue
            try:
                used[key].add(int(value.strip().split()[0]))
            except (ValueError, IndexError):
                continue
    return used


# Quanto esperar o `connect` da sonda: porta fechada no loopback recusa na hora;
# o teto só existe para o Windows, que repete o SYN antes de desistir.
CONNECT_PROBE_TIMEOUT = 0.2


def host_port_busy(port: int) -> bool:
    """Algo já ocupa `port` no host — o que os `.env` das worktrees não mostram.

    Ocupada = o bind de teste é recusado em `0.0.0.0` ou em `127.0.0.1`, ou o
    `127.0.0.1` aceita conexão. É assim que se vê o Postgres órfão de uma
    worktree removida, publicado pelo Docker (no Windows, pelo
    `com.docker.backend`), e qualquer outro serviço na porta. No Windows o bind
    vai com `SO_EXCLUSIVEADDRUSE`: sem ele, um socket pode se ligar por cima do
    de outro processo, e a sonda diria "livre".
    """
    for host in ("0.0.0.0", "127.0.0.1"):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((host, port))
            except OSError:
                return True
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(CONNECT_PROBE_TIMEOUT)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def docker_reserved_ports() -> set[int] | None:
    """Portas que algum container publica (de pé ou parado); None com o Docker parado."""
    try:
        return worktree_docker.published_host_ports()
    except worktree_docker.DockerUnavailable as e:
        print(
            f"  AVISO: Docker indisponível ({e}).\n"
            "  As portas de containers parados — o Postgres órfão de uma worktree\n"
            "  removida — não foram conferidas; o bind de teste só vê o que está de pé.\n"
            "  Com o Docker de volta, no checkout principal: make worktree-orphans",
            file=sys.stderr,
        )
        return None


def assign_worktree_ports(new_wt: Path) -> dict[str, int]:
    """Escolhe portas livres para a worktree paralela.

    Pula a porta que já está no `.env` da principal ou de outra worktree
    registrada, a que algum container publica — inclusive parado, que a toma de
    volta no `start` — e a que está ocupada no host (issue #84): o Postgres de
    uma worktree removida sem `docker compose down -v` segue publicando a dele,
    e a worktree nova que a recebesse rodaria a suíte contra o banco velho.
    """
    used = _collect_used_ports(skip=new_wt)
    reserved = docker_reserved_ports() or set()
    chosen: dict[str, int] = {}
    for key, default in PORT_DEFAULTS.items():
        for offset in range(1, PORT_OFFSET_MAX + 1):
            candidate = default + offset
            if candidate in used[key]:
                continue
            if candidate in reserved:
                _info(f"{key}: {candidate} reservada por um container — pulando")
                continue
            if host_port_busy(candidate):
                _info(f"{key}: {candidate} ocupada no host — pulando")
                continue
            chosen[key] = candidate
            used[key].add(candidate)
            break
        else:
            _fail(f"sem porta livre para {key} dentro de +{PORT_OFFSET_MAX} do default {default}.")
    return chosen


def url_with_port(url: str, port: int) -> str | None:
    """`url` com a porta trocada por `port`, ou None quando não aponta para loopback.

    Só o trecho `host:porta` muda — usuário, senha, banco e query ficam byte a
    byte. URL sem porta ganha a porta. URL ilegível (porta não numérica, sem
    host) também volta None: fica como está, e a guarda
    (`scripts/database_url_guard.py`) é quem recusa a divergência que sobrar.
    """
    try:
        parts = urlsplit(url)  # colchete de IPv6 sem par levanta ValueError
        _ = parts.port  # porta não numérica ou fora de 0..65535, idem
    except ValueError:
        return None
    start = url.find("//") + 2
    if not is_loopback(parts.hostname) or not url.startswith(parts.netloc, start):
        return None
    userinfo, at, hostport = parts.netloc.rpartition("@")
    if hostport.startswith("["):  # IPv6: o host vai até o colchete
        host = hostport[: hostport.index("]") + 1]
    else:
        host = hostport.split(":", 1)[0]
    return f"{url[:start]}{userinfo}{at}{host}:{port}{url[start + len(parts.netloc) :]}"


def _env_entry(line: str) -> tuple[str | None, str, str]:
    """`(chave, valor cru, prefixo)` de uma linha `CHAVE=valor`; `(None, "", "")` se não for uma.

    O prefixo é `export ` quando a linha o traz: o python-dotenv o aceita e lê a
    chave sem ele. Sem reconhecê-lo, a URL do `.env` não era achada, o default do
    Settings era acrescentado no fim e vencia — trocando usuário, senha e banco em
    silêncio.
    """
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None, "", ""
    prefix = ""
    if stripped.startswith("export") and stripped[6:7].isspace():
        prefix, stripped = "export ", stripped[6:].lstrip()
    key, _, raw = stripped.partition("=")
    return key.strip(), raw, prefix


def _env_value(raw: str) -> str:
    """O valor como o dotenv o lê: sem aspas envolventes nem comentário no fim."""
    value = raw.strip()
    if value[:1] in ("'", '"'):
        end = value.find(value[0], 1)
        return value[1:end] if end > 0 else value[1:]
    return value.split(maxsplit=1)[0] if value else ""


def write_worktree_env_ports(wt_path: Path, ports: dict[str, int]) -> None:
    """Mescla as portas no `.env` da worktree e reescreve as URLs que as embutem.

    `APP_PORT`/`POSTGRES_PORT`/`REDIS_PORT` sobrescrevem a chave se ela já
    existir — **toda** ocorrência: o dotenv e o compose ficam com a última, e
    reescrever só a primeira deixava a antiga valendo. Cada URL de
    `URL_PORT_KEYS` com host loopback passa à porta da worktree; com outro host,
    fica como está. Ausentes, as portas e as URLs de `URL_DEFAULTS` entram num
    bloco no fim do arquivo.
    """
    envfile = wt_path / ".env"
    existing = envfile.read_text(encoding="utf-8") if envfile.is_file() else ""

    seen: set[str] = set()
    notes: list[str] = []
    out_lines: list[str] = []
    for line in existing.splitlines():
        key, raw, prefix = _env_entry(line)
        if key is not None and key in ports:
            out_lines.append(f"{prefix}{key}={ports[key]}")
            seen.add(key)
        elif key is not None and URL_PORT_KEYS.get(key) in ports:
            port = ports[URL_PORT_KEYS[key]]
            new_url = url_with_port(_env_value(raw), port)
            if new_url is None:
                out_lines.append(line)
                notes.append(f"{key} mantida: não aponta para localhost/127.0.0.1/::1")
            else:
                out_lines.append(f"{prefix}{key}={new_url}")
                notes.append(f"{key} reescrita na porta {port}")
            seen.add(key)
        else:
            out_lines.append(line)

    pending = [f"{key}={ports[key]}" for key in PORT_DEFAULTS if key in ports and key not in seen]
    for key, default in URL_DEFAULTS.items():
        port_key = URL_PORT_KEYS[key]
        if key not in seen and port_key in ports:
            pending.append(f"{key}={url_with_port(default, ports[port_key])}")
            notes.append(f"{key} acrescentada na porta {ports[port_key]}")

    if pending:
        if out_lines and out_lines[-1].strip():
            out_lines.append("")
        out_lines.append(
            "# Portas e URLs auto-geradas para esta worktree paralela (scripts/worktree-new.py)"
        )
        out_lines.extend(pending)

    envfile.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    summary = ", ".join(f"{k}={v}" for k, v in ports.items())
    _info(f".env atualizado: {summary}")
    for note in notes:
        _info(note)


COMPOSE_PROJECT_KEY = "COMPOSE_PROJECT_NAME"


def write_compose_project_name(wt_path: Path) -> None:
    """Grava no `.env` do backend o projeto compose com o nome da pasta da worktree.

    Sem a chave, o compose nomeia o projeto pela pasta do arquivo (`backend`), igual
    em toda worktree (issue #288). Toda ocorrência herdada do principal sai: o
    compose fica com a última, e a do principal apontaria para o banco dele.
    """
    envfile = stack_dir(wt_path) / ".env"
    existing = envfile.read_text(encoding="utf-8") if envfile.is_file() else ""
    lines = [line for line in existing.splitlines() if _env_entry(line)[0] != COMPOSE_PROJECT_KEY]
    project = worktree_docker.compose_project_name(wt_path)
    if lines and lines[-1].strip():
        lines.append("")
    lines.append("# Projeto compose = pasta da worktree (scripts/worktree-new.py, issue #288)")
    lines.append(f"{COMPOSE_PROJECT_KEY}={project}")
    envfile.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _info(f".env: {COMPOSE_PROJECT_KEY}={project}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "branch",
        help="Nome completo da branch (ex.: feat/42-add-google-login). "
        "Para criar a issue dentro do script, use `<tipo>/-<slug>` "
        "(sem número) + --create-issue --issue-title.",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Branch base remota (default: develop; main para hotfix/).",
    )
    parser.add_argument(
        "--path",
        default=None,
        help="Override do diretório da worktree (default: ../<repo>-worktrees/<branch-slug>).",
    )
    parser.add_argument(
        "--create-issue",
        action="store_true",
        help="Cria a issue via `gh issue create` antes (precisa de --issue-title).",
    )
    parser.add_argument(
        "--issue-title", default=None, help="Título da issue a criar (Conventional PT)."
    )
    parser.add_argument("--issue-body", default=None, help="Corpo da issue a criar (markdown PT).")
    parser.add_argument(
        "--no-setup",
        action="store_true",
        help="Pula o `uv sync --locked --extra dev` e o `npm ci` na nova worktree.",
    )
    parser.add_argument(
        "--no-env", action="store_true", help="Não copia .env / .env.local do checkout principal."
    )
    parser.add_argument(
        "--no-port-assign",
        action="store_true",
        help="Não escreve APP_PORT/POSTGRES_PORT/REDIS_PORT nem COMPOSE_PROJECT_NAME, nem "
        "reescreve DATABASE_URL/REDIS_URL no .env da worktree (default: gera portas livres).",
    )
    parser.add_argument("--no-vscode", action="store_true", help="Não abre VS Code ao final.")
    parser.add_argument(
        "--no-fetch",
        action="store_true",
        help="Pula `git fetch --prune origin` (assume base já fresca).",
    )
    return parser


def _validate_branch(branch: str, *, create_issue: bool) -> tuple[dict[str, str], int, bool]:
    """Valida o nome do branch (aceita placeholder `<tipo>/-<slug>` se
    --create-issue). Retorna (parts, num, create_mode_no_num).
    """
    create_mode_no_num = create_issue and "/" in branch and branch.split("/", 1)[1].startswith("-")
    if create_mode_no_num:
        tipo, rest = branch.split("/", 1)
        # "feat/-add-foo" → "feat/0-add-foo" só pra passar no regex
        branch_for_validation = f"{tipo}/0{rest}"
    else:
        branch_for_validation = branch
    parts = parse_branch(branch_for_validation)
    num = 0 if create_mode_no_num else int(parts["num"])
    return parts, num, create_mode_no_num


def _assemble_branch(parts: dict[str, str], final_num: int) -> str:
    tipo, slug, stage = parts["type"], parts["slug"], parts["stage"]
    if stage:
        return f"{tipo}/{final_num}-{stage}-{slug}"
    return f"{tipo}/{final_num}-{slug}"


def _print_summary(*, branch: str, path: Path, issue: int, base: str) -> None:
    print()
    print("=" * 60)
    print(f"  ✓ Worktree pronta — branch {branch}")
    print(f"  ✓ Path: {path}")
    if issue:
        print(f"  ✓ Issue: #{issue}")
    print(f"  ✓ Base: origin/{base}")
    print("=" * 60)
    print()
    print("Próximos passos:")
    print(f"  cd {stack_dir(path)}")
    print("  docker compose up -d --wait postgres   # o banco desta worktree, antes do 1º pytest")
    print("  # implementar, commitar (1 commit = 1 mudança, body em bullets);")
    print(f"  # depois: git push -u origin {branch} && gh pr create --base {base}")
    print()
    print("Quando terminar a worktree (após PR mergeado — GIT-WORKFLOW §Merge e limpeza):")
    print("  git pull --ff-only origin develop   # no checkout principal, antes do worktree-rm")
    print(f"  python scripts/worktree-rm.py {branch} --delete-remote   # em backend/ do principal")
    print("  # o worktree-rm derruba também o Postgres desta worktree (containers e volumes)")


def main() -> int:
    _force_utf8_stdio()
    args = _build_parser().parse_args()

    parts, num, create_mode_no_num = _validate_branch(
        args.branch,
        create_issue=args.create_issue,
    )
    base = args.base or default_base(parts["type"])

    _section("1. Validando nome do branch")
    _info(
        f"tipo={parts['type']}  num={num or '(será criado)'}  "
        f"stage={parts['stage'] or '-'}  slug={parts['slug']}"
    )
    _info(f"base remota: origin/{base}")

    _section("2. Verificando repositório git")
    repo_root = main_checkout_root()
    _info(f"repositório raiz: {repo_root}")

    if not args.no_fetch:
        _section("3. Atualizando refs remotas")
        _run(["git", "fetch", "--prune", "origin"])

    _section("4. Validando issue (gate issue-first)")
    if args.create_issue and not args.issue_title:
        _fail("--create-issue requer --issue-title")
    final_num = ensure_issue(
        num,
        create_title=args.issue_title if args.create_issue else None,
        create_body=args.issue_body,
    )

    final_branch = _assemble_branch(parts, final_num) if create_mode_no_num else args.branch
    if create_mode_no_num:
        _info(f"nome final do branch: {final_branch}")

    _section("5. Preparando path da worktree")
    wt_path = compute_worktree_path(repo_root, final_branch, args.path)
    if wt_path.exists():
        _fail(f"path já existe: {wt_path}. Remova ou passe --path.")
    _info(f"worktree em: {wt_path}")

    _section("6. Criando worktree")
    local_e, remote_e = branch_exists(final_branch)
    create_worktree(final_branch, base, wt_path, local_e, remote_e)

    if not args.no_env:
        _section("7. Copiando arquivos de ambiente")
        copy_env_files(stack_dir(repo_root), stack_dir(wt_path))
        # O `.env.local` do frontend (modo de dados, URL da API), se o principal tem.
        if (wt_path / FRONTEND_DIR).is_dir():
            copy_env_files(repo_root / FRONTEND_DIR, wt_path / FRONTEND_DIR)

    if not args.no_port_assign:
        _section("8. Atribuindo portas livres e a DATABASE_URL (worktree paralela)")
        ports = assign_worktree_ports(wt_path)
        write_worktree_env_ports(stack_dir(wt_path), ports)
        write_compose_project_name(wt_path)

    if args.no_setup:
        _info("setup pulado (--no-setup)")
    else:
        _section(
            "9. Instalando dependências (`uv sync --locked --extra dev` e `npm ci`; "
            "hooks do git intocados)"
        )
        setup_env(stack_dir(wt_path))
        setup_frontend(wt_path / FRONTEND_DIR)

    if not args.no_vscode:
        _section("10. Abrindo VS Code")
        open_vscode(wt_path)

    _print_summary(branch=final_branch, path=wt_path, issue=final_num, base=base)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
