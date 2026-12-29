"""Configuração da aplicação via pydantic-settings.

Lê variáveis de ambiente e/ou arquivo .env automaticamente. Campos com valores
padrão permitem que a aplicação inicie sem .env (útil em testes). Em produção,
sempre defina DATABASE_URL, SECRET_KEY e DEBUG=false via variáveis de ambiente
— nunca commite um .env com credenciais reais.

Uso em qualquer módulo:
    from restaurant_hub.shared.infrastructure.config.settings import get_settings
    settings = get_settings()
"""

from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Os valores de `APP_ENV` em que valem os defaults e adapters de desenvolvimento
# (ADRs 0.0.0030 e 0.0.0033). Lista de permitidos: ambiente novo nasce restrito.
LOCAL_ENVIRONMENTS = frozenset({"development", "test"})

_DEFAULT_PORTS = {"http": 80, "https": 443}


def _normalize_origin(raw: str) -> str:
    """A origem como o navegador a manda no cabeçalho `Origin`.

    O CORS compara por igualdade de texto: uma barra no fim, um caminho ou um
    curinga parcial nunca casariam, e a SPA pararia sem erro no servidor.
    """
    if raw == "*":
        return raw
    parts = urlsplit(raw)
    port = parts.port
    if (
        parts.scheme not in _DEFAULT_PORTS
        or not parts.hostname
        or "*" in parts.hostname
        or "@" in parts.netloc
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
    ):
        raise ValueError(f"origem inválida: {raw!r}; use esquema://host[:porta]")
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    suffix = "" if port in (None, _DEFAULT_PORTS[parts.scheme]) else f":{port}"
    return f"{parts.scheme}://{host}{suffix}"


class TimeclockSourceSettings(BaseModel):
    """Um relógio de ponto no RHiD e a unidade que ele atende (Stage 7.4, ADR 7.4.0001).

    Só dado de configuração: quem confere uma fonte contra a outra é o adapter.
    """

    # `extra="forbid"`: um campo com o nome errado calaria uma parte da configuração.
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    tenant_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    # Identidade das marcações guardadas: trocar o texto recomeça a leitura do zero.
    source_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    # O operador do RHiD criado só para a integração, com o mínimo de acesso.
    email: SecretStr = Field(min_length=1)
    password: SecretStr = Field(min_length=1)
    domain: str | None = None
    equipment_id: int = Field(gt=0)
    route: Literal["device", "collector"] = "device"
    clock_device_ids: frozenset[int] = frozenset()


class Settings(BaseSettings):
    """Configurações da aplicação carregadas do ambiente ou do arquivo .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # Ignora variáveis de ambiente extras não declaradas aqui
        extra="ignore",
        # Erro de validação não repete o valor recebido: ele pode ser um segredo, e o
        # texto do erro vai para o log do boot.
        hide_input_in_errors=True,
    )

    # ---------------------------------------------------------------------------
    # Application
    # ---------------------------------------------------------------------------
    app_name: str = "restaurant_hub"
    debug: bool = False  # Em produção: DEBUG=false

    # Onde a app roda (issue #171, ADR 0.0.0030). É o sinal de "desenvolvimento"
    # que o `debug` não pode ser: `debug=false` é também o default da suíte.
    #
    # O default é `production` porque falha fechado: um deploy que esquece a
    # variável cai no modo mais restrito, e o composition root recusa subir com
    # o `ConsoleSender`, que escreve no log o corpo do e-mail (link de convite e
    # de redefinição de senha). Quem roda local declara `APP_ENV=development`
    # (`.env.example`, docker-compose); a suíte declara `test` no conftest.
    app_env: Literal["development", "test", "production"] = "production"

    # ---------------------------------------------------------------------------
    # Database
    # ---------------------------------------------------------------------------
    # Formato: postgresql+psycopg://usuario:senha@host:porta/banco
    #
    # O esquema nomeia o driver de propósito (Stage 2.3): `postgresql://` sozinho
    # faz o SQLAlchemy procurar o psycopg2, que este projeto não declara. Nomear
    # o driver impede que a escolha dependa de um default silencioso.
    database_url: str = "postgresql+psycopg://user:pass@localhost:5432/restaurant_hub"

    # ---------------------------------------------------------------------------
    # Server
    # ---------------------------------------------------------------------------
    host: str = "0.0.0.0"
    port: int = 8000

    # Origens que podem chamar a API pelo navegador (issue #329, ADR 0.0.0033), no
    # ambiente separadas por vírgula. O default é a prévia local do Vite, e fora
    # de development/test o boot o recusa (`deployment_guard.py`). Vazio: nenhuma
    # origem cruzada, para a SPA servida na mesma origem da API.
    cors_allowed_origins: Annotated[tuple[str, ...], NoDecode] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        """Aceita o texto do ambiente e normaliza cada origem."""
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, (list, tuple)):
            return value
        return tuple(_normalize_origin(item.strip()) for item in value if item.strip())

    # ---------------------------------------------------------------------------
    # Segurança / tokens (Stage 2.4 — ADR 2.4.0004)
    # ---------------------------------------------------------------------------
    # Segredo de assinatura do access token (HS256).
    #
    # O default é deliberadamente inseguro E deliberadamente óbvio: um valor que
    # parecesse plausível seria pior, porque passaria despercebido em revisão.
    #
    # NÃO há fail-fast de boot quando `debug=false` e o segredo é o default, e a
    # razão é concreta: a suíte de testes sobe com `debug=false` (é o default de
    # `Settings`), então a checagem quebraria os testes em vez da produção.
    # Escalado como `[finding]` para `6.2-deploy-pipeline`, onde um gate de
    # configuração de boot é o lugar certo — concept §10 e §13.
    #
    # O preenchimento até 32+ bytes não é enfeite: HS256 usa a chave como chave
    # HMAC-SHA256, e a RFC 7518 §3.2 exige chave de pelo menos o tamanho do
    # digest (32 bytes). O PyJWT emite `InsecureKeyLengthWarning` abaixo disso —
    # foi assim que se notou. Um default curto ensinaria o formato errado a quem
    # copiasse o `.env.example` e trocasse só as palavras.
    jwt_secret_key: str = "dev-insecure-change-me-0000000000000000"

    # Algoritmo de assinatura. Simétrico porque um único serviço assina e
    # verifica; a troca para RS256 é mudança de configuração + adapter, sem
    # tocar no port (ADR 2.4.0002).
    jwt_algorithm: str = "HS256"

    # TTL do access token, em minutos.
    #
    # **É configuração, não constante** — decisão do sponsor de 2026-07-19. A
    # janela de revogação do sistema é justamente este número: revogar a sessão
    # corta o refresh na hora, e o access sobrevive no máximo este tempo. Fixá-lo
    # em código tornaria a principal alavanca de segurança do sistema
    # inalcançável sem deploy.
    access_token_ttl_minutes: int = 15

    # TTL do refresh token, em dias. Renovado a cada rotação — não há teto
    # absoluto de vida de sessão nesta Stage (`[finding]`, concept §13).
    refresh_token_ttl_days: int = 14

    # ---------------------------------------------------------------------------
    # Convite e definição de senha (Stage 2.5)
    # ---------------------------------------------------------------------------
    # Base do link que vai no e-mail. É a URL da aplicação **web**, não da API:
    # quem clica é uma pessoa, e o destino é a tela de definir senha. O default é
    # a prévia local do Vite; fora de development/test, o boot exige https
    # (`deployment_guard.py`).
    app_base_url: str = "http://localhost:5173"

    # Não há `email_from` aqui, e a ausência é deliberada. O `ConsoleSender` não
    # tem remetente (escreve local) e `EmailMessage` não tem campo para ele — a
    # CA1 fixa os três campos do DTO justamente para o port não crescer por
    # antecipação. Um campo de configuração sem leitor é pior que ausência: quem
    # o define no `.env` recebe silêncio. Entra na 6.2, junto com o adapter que
    # vai lê-lo (`[finding]`).

    # TTLs dos tokens de definição de senha, em unidades **diferentes** de
    # propósito, porque os dois prazos não são o mesmo tipo de coisa:
    #
    # - um convite tolera o atraso humano de alguém que só abre o e-mail no dia
    #   seguinte, então conta-se em dias;
    # - uma redefinição de senha é uma emergência — normalmente a pessoa está com
    #   o e-mail aberto agora —, e a janela curta é a própria defesa: reduz o
    #   tempo em que um e-mail interceptado ainda vale.
    #
    # Configuráveis pela mesma razão do TTL do access token: são alavancas de
    # segurança do produto, e fixá-las em código as tornaria inalcançáveis sem
    # deploy.
    invitation_token_ttl_hours: int = 72
    password_reset_token_ttl_minutes: int = 30

    # Stage 3.5 — o prazo do link de definição de senha **entregue em mãos**
    # (canal `link` de R17: impresso, QR, mensagem). Mais longo que o do convite
    # por e-mail porque o link não chega em minutos — o gestor imprime hoje e a
    # pessoa começa segunda. É a alternativa escolhida à reemissão do link
    # (ADR 3.5.0002): o prazo do canal absorve a demora, e o link perdido é
    # recuperado pelo pedido público de redefinição de senha, como qualquer
    # convite. Em horas, como o do convite, porque é o mesmo tipo de coisa.
    handover_link_ttl_hours: int = 168

    # ---------------------------------------------------------------------------
    # Cobrança da plataforma (Stage 13.2, ADR 13.1.0001)
    # ---------------------------------------------------------------------------
    # O preço mensal de cada unidade, em reais com ponto decimal. Sem default: enquanto o
    # dono da plataforma não o define, as assinaturas funcionam e saem sem valor. Valor fora
    # do domínio (`Money`, `Plan`) impede o boot.
    billing_unit_price: Decimal | None = None
    # O teste de quem se cadastra sozinho (Stage 13.5).
    billing_trial_days: int = 14
    # Quantos dias a assinatura vencida fica em atraso antes de suspensa.
    billing_overdue_grace_days: int = 7
    # Se o restaurante suspenso ou cancelado fica só com a consulta (ADR 13.4.0001). Desligado
    # até haver cobrança real.
    billing_blocks_writes: bool = False

    @field_validator("billing_unit_price", mode="before")
    @classmethod
    def _blank_price_is_undefined(cls, value: object) -> object:
        """`BILLING_UNIT_PRICE=` no `.env` é "não definido", não um número malformado."""
        return None if isinstance(value, str) and not value.strip() else value

    # ---------------------------------------------------------------------------
    # Relógio de ponto (Stage 7.4, ADR 7.4.0001)
    # ---------------------------------------------------------------------------
    # As fontes de marcações, uma lista em JSON. Vazia: nenhuma unidade tem relógio, e a
    # app sobe do mesmo jeito. A credencial do RHiD mora só aqui, nunca no banco.
    timeclock_sources: tuple[TimeclockSourceSettings, ...] = ()

    # O segredo que troca o CPF pelo código da pessoa. Obrigatório com alguma fonte
    # declarada, com 32 bytes ou mais. **Trocá-lo muda todos os códigos**: os vínculos
    # gravados deixam de casar com as marcações novas.
    timeclock_person_key: SecretStr = SecretStr("")

    # ---------------------------------------------------------------------------
    # Cadastro público (Stage 13.5, ADR 13.5.0002)
    # ---------------------------------------------------------------------------
    # Desligado, as rotas não existem. Abrir ao público espera o envio real de e-mail (#171), a
    # hospedagem (6.2) e os termos de uso.
    signup_enabled: bool = False
    # A versão dos termos em vigor, que o cadastro precisa nomear ao aceitar. Ligar sem ela
    # impede o boot (`deployment_guard.py`).
    signup_terms_version: str = ""
    # Pedidos por hora. Atrás de um proxy, `FORWARDED_ALLOW_IPS` (uvicorn) precisa nomeá-lo, ou
    # todos os visitantes dividem a contagem dele.
    signup_max_per_origin: int = 10
    signup_max_per_email: int = 3

    # ---------------------------------------------------------------------------
    # Provedor de pagamento, Asaas (Stage 13.3, ADR 13.3.0002)
    # ---------------------------------------------------------------------------
    # As duas juntas, ou nenhuma: sem elas não há cobrança pelo provedor, a rota do aviso não
    # existe e o admin da plataforma marca o pagamento. `SecretStr` para não sair em `repr`. A
    # forma de cada uma é conferida no boot, por quem a usa.
    #
    # A chave de API. O prefixo dela diz o ambiente (testes ou produção), e o endereço sai daí.
    asaas_api_key: SecretStr | None = None
    # O token que o Asaas manda em todo aviso: 32 a 255 caracteres, sem espaço, sorteado para
    # isto. Não é a chave de API.
    asaas_webhook_token: SecretStr | None = None

    @field_validator("asaas_api_key", "asaas_webhook_token", mode="before")
    @classmethod
    def _blank_secret_is_undefined(cls, value: object) -> object:
        """`ASAAS_API_KEY=` no `.env` é "não definida"; a quebra de linha da colagem sai."""
        return (value.strip() or None) if isinstance(value, str) else value

    # ---------------------------------------------------------------------------
    # Ligação com o PDV (Stage 10.3, ADR 10.3.0001)
    # ---------------------------------------------------------------------------
    # As chaves que cifram a credencial do PDV no banco: `id:chave`, separadas por vírgula. A
    # primeira cifra; todas abrem. Vazio: a API sobe, e gravar a credencial é recusado. Quem lê o
    # formato é o composition root, para a migration e o backup não dependerem dele.
    pos_credential_keys: SecretStr = SecretStr("")

    # O endereço da API do Eyemobile. Só muda nos testes, para um servidor local.
    eyemobile_base_url: str = "https://api.eyemobile.com.br/v1"

    # Enviar ao PDV o pedido feito na mesa (Stage 11.5, ADR 11.5.0001). Desligado até a validação
    # com a chave real (Stage 10.6): o pedido criado lá não se desfaz pela API. Desligado, a
    # unidade ligada ao PDV usa as mesas como se não estivesse.
    pos_order_sending_enabled: bool = False

    # ---------------------------------------------------------------------------
    # Pedido do cliente na mesa, sem login (Stage 11.4, ADR 11.4.0001 §6)
    # ---------------------------------------------------------------------------
    # Requisições por minuto. Por origem, que é o endereço de rede: o restaurante inteiro no wi-fi
    # da casa é uma só. Atrás de um proxy, ela só é a do cliente com `FORWARDED_ALLOW_IPS`
    # declarado no uvicorn; sem isso, todos os restaurantes dividem a mesma contagem.
    table_ordering_origin_limit: int = Field(default=1200, gt=0)
    # Da mesma origem, com código que não abre mesa nenhuma: conta à parte, para que sortear códigos
    # não pare as mesas (issue #440).
    table_ordering_refused_limit: int = Field(default=120, gt=0)
    # Por mesa, somados os celulares nela.
    table_ordering_table_limit: int = Field(default=120, gt=0)
    # Pedidos enviados por mesa, também os recusados.
    table_ordering_order_limit: int = Field(default=10, gt=0)

    # ---------------------------------------------------------------------------
    # Link do entregador, sem login (Stage 12.4, ADR 12.4.0001 §6)
    # ---------------------------------------------------------------------------
    # Requisições por minuto. Por origem, que na rede de celular é dividida entre clientes da
    # operadora; vale o mesmo aviso de proxy dos limites acima.
    courier_link_origin_limit: int = Field(default=600, gt=0)
    # Da mesma origem, com link que não vale; conta à parte, como o da mesa.
    courier_link_refused_limit: int = Field(default=60, gt=0)
    # Pelo link de uma mesma saída.
    courier_link_run_limit: int = Field(default=60, gt=0)

    # ---------------------------------------------------------------------------
    # Tentativas de login e de redefinição de senha (ADR 0.0.0038)
    # ---------------------------------------------------------------------------
    # Por minuto. Por origem, que é o endereço de rede: a equipe inteira no wi-fi do restaurante é
    # uma só. Atrás de um proxy, sem `FORWARDED_ALLOW_IPS` declarado no uvicorn, todos dividem a
    # mesma origem, e o limite por conta deixa qualquer um trancar a conta de outra pessoa.
    login_origin_limit: int = Field(default=60, gt=0)
    # De uma origem para um mesmo e-mail, tenha ele conta ou não.
    login_account_limit: int = Field(default=10, gt=0)
    password_reset_origin_limit: int = Field(default=20, gt=0)
    # Cada pedido envia um e-mail e invalida o link anterior.
    password_reset_account_limit: int = Field(default=2, gt=0)

    # ---------------------------------------------------------------------------
    # Logging
    # ---------------------------------------------------------------------------
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL


@lru_cache
def get_settings() -> Settings:
    """Retorna a instância singleton de Settings.

    O cache é mantido pelo functools.lru_cache do Python — uma única instância
    por processo. Em testes, sobrescreva via:

        from restaurant_hub.shared.infrastructure.config.settings import get_settings, Settings

        get_settings.cache_clear()
        # então monkeypatch ou substitua via dependency_overrides do FastAPI
    """
    return Settings()
