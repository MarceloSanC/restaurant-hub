---
title: Levantamento do backend — catálogo funcional para o frontend
description: Rotas implementadas, regras de domínio, escala (application sem HTTP), funcionalidades previstas e inventário de telas do restaurant-hub em 2026-11-09
when-use: Antes de integrar uma rota, tipar um contrato previsto ou decidir o que uma tela mostra
status: done
created_at: 2026-11-09
updated_at: 2026-11-09
source: restaurant-hub @ develop df6147c (+ branches feat/41, docs/106, feat/184)
---

> **Errata (2026-11-16):** onde este catálogo diz "26 operações: 10 de identity e 16 de staff", o
> OpenAPI medido (`openapi.snapshot.json`) tem **27**: 10 de identity e **17** de staff (4 de funções +
> 13 de funcionários). O conteúdo das tabelas de rotas está completo; só a soma estava errada.
>
> Fotografia do backend na data do levantamento. A fonte da verdade é o código do
> `restaurant-hub`; quando divergir, o código vence e este arquivo é regenerado.

# Restaurant Hub — Catálogo funcional do backend (para o time de frontend)

Fonte: `restaurant-hub` @ `develop` (`df6147ce`, 2026-11-09), mais as branches em andamento
`feat/41-job-function-unit-enablement`, `docs/106-scheduling-config-editing-owner` e
`feat/184-2-7-identity-application-authorization` (lidas só para leitura, junto com as worktrees).
Tudo o que está em **A** e **B** está implementado e coberto por testes. **C** existe só na
camada application (ainda sem HTTP). **D** é planejado. As formas HTTP de C e D estão marcadas
como **INFERRED**: são o contrato mais provável, não um contrato acordado.

Convenções deste documento: os tipos aparecem em notação TypeScript. Os literais de enum estão
escritos **exatamente como trafegam em JSON**. "PT" indica mensagens em português vindas do
servidor.

---

## 0. Fatos rápidos

| Item | Valor |
|---|---|
| URL base (dev) | `http://localhost:8000` (`Settings.host`/`port`; `uvicorn restaurant_hub.main:app`) |
| Prefixo da API | **`/api/v1`**, usado por todas as rotas de feature (`API_PREFIX` em `shared/infrastructure/http/app.py`) |
| OpenAPI | `GET /openapi.json`, Swagger em `/docs`, ReDoc em `/redoc`, fora do prefixo. O título é `restaurant_hub` |
| Autenticação | `Authorization: Bearer <access_token>` (JWT HS256). **Sem cookies.** O refresh token vai no **corpo JSON** |
| Rotas | 26 operações: 10 de identity e 16 de staff. Scheduling ainda não tem nenhuma rota |
| Rotas GET | Só **duas**: `GET /job-functions` e `GET /units/{unit_id}/employees`. Não há `/me`, nem listagem de restaurantes, unidades ou usuários, nem GET de um funcionário por id |
| Ids | Strings opacas (UUID4 gerado pelo servidor em toda criação de identity/staff). Na escala (planejada), o **cliente** gera os ids de faixa, demanda e alocação |
| Datetimes | Tokens: `datetime` com fuso UTC (`...Z`). Indisponibilidades e escala: **ingênuos** (sem offset), no horário de parede da unidade. Um valor com offset é **recusado** (422), nunca convertido |
| Health check | Não existe (planejado para a 6.3) |
| Link de definir senha | `{APP_BASE_URL}/definir-senha?token=<token>`. **A SPA precisa ter a rota `/definir-senha`** e ler `?token=`. `app_base_url` vem de configuração e por default é `http://localhost:8000` (ajustar para a origem da SPA) |
| E-mail | Hoje só existe o `ConsoleSender`, que imprime o e-mail com o link no stdout do servidor. Ainda não há provedor real (issue #171) |

---

## A. API HTTP implementada

### A.1 Envelope de erro (toda resposta não-2xx tratada)

Todo erro tratado é JSON com o formato `{"detail": string, "type": ErrorType}`.

```ts
type ErrorType =
  | "unauthorized"      // 401 — corpo CONSTANTE
  | "forbidden"         // 403 — corpo CONSTANTE
  | "identity_error"    // 404/409/422 do BC identity — detail = mensagem PT específica
  | "staff_error"       // 404/409/422 do BC staff — detail = mensagem PT específica
  | "validation_error"  // 422 de forma/schema (Pydantic/FastAPI) — corpo CONSTANTE
  | "domain_error"      // 422 rede de segurança genérica (não deveria aparecer)
  | "internal_error";   // 500 tratado (hoje: falha de envio do e-mail de convite)
interface ApiError { detail: string; type: ErrorType }
```

| Status | Corpo exato | Cabeçalhos | Quando |
|---|---|---|---|
| 401 | `{"detail":"não autenticado","type":"unauthorized"}` | `WWW-Authenticate: Bearer` | Header ausente, esquema diferente de Bearer, token malformado, expirado ou com assinatura inválida, ator do token que não existe mais, credencial de login inválida, refresh inválido/expirado/reusado, token de definir senha inválido. **Todas as causas dão o mesmo corpo**: a causa real fica só no log do servidor |
| 403 | `{"detail":"acesso negado","type":"forbidden"}` | — | O papel não tem a permissão; tenant alheio; unidade não visível ou **inexistente** (unidade inexistente também dá 403, nunca 404); ator de papel escopado por unidade que não informou a unidade |
| 404 | `{"detail":"<PT>","type":"identity_error"\|"staff_error"}` | — | Recurso endereçado inexistente **no tenant do ator** (e, para funcionário, **na unidade do path**) |
| 409 | idem | — | Conflito com estado já gravado |
| 422 (domínio) | idem | — | Conteúdo viola uma regra (nome vazio, e-mail inválido, papel desconhecido, etc.) |
| 422 (schema) | `{"detail":"requisição inválida","type":"validation_error"}` | — | Corpo que não casa com o schema: campo faltando, tipo errado, campo extra numa união `extra="forbid"`, JSON inválido, query param inválido. **Constante**: o servidor não diz qual campo falhou, então valide no cliente |
| 500 (tratado) | `{"detail":"erro interno","type":"internal_error"}` | — | O e-mail de convite não saiu, **mas a conta já foi gravada** |
| 500 (não tratado) | texto `Internal Server Error` (não é JSON) | — | Defeito. Ver os gaps de hardening em A.9 |
| 404/405 de rota | `{"detail":"Not Found"}` / `{"detail":"Method Not Allowed"}` | — | Default do FastAPI |

**Ordem de avaliação em toda rota protegida: autenticar → validar o schema e os identificadores → autorizar → executar.** Uma requisição sem credencial recebe 401 mesmo com o corpo inválido.

**Cache:** as rotas cujo schema de resposta marca um campo como credencial (`x-credential: true`
no OpenAPI) sempre respondem com `Cache-Control: no-store` e `Pragma: no-cache`, inclusive nas
respostas 4xx: `POST /auth/login`, `POST /auth/refresh` e `POST /units/{u}/employees/{e}/login`.

### A.2 Modelo de autenticação e sessão

- **Access token:** JWT HS256 com as claims abaixo.
  ```json
  { "sub": "<user_id>", "role": "platform_admin|owner|manager|hr|employee",
    "tenant_id": "<restaurant_id>" | null, "sid": "<session_id>", "exp": <unix seconds> }
  ```
  - `tenant_id` é `null` **só** para `platform_admin`. Não há claim de e-mail, de unidades, `iat`, `aud` nem `iss`.
  - **As unidades do usuário não estão no token**, e nenhum endpoint as devolve (ver A.9).
  - TTL: `access_token_ttl_minutes` = **15 min** (configurável). A revogação (logout ou desligamento) só pega o access token quando ele expira, em até 15 min.
  - O cliente pode decodificar o payload (base64) para obter `role` e `tenant_id` e montar a UI. A assinatura é verificada só no servidor.
- **Refresh token:** valor opaco aleatório (`token_urlsafe(32)`, ~43 caracteres). O servidor guarda só o SHA-256. TTL de **14 dias**, renovado a cada rotação, **sem teto absoluto**.
  - Transportado **no corpo JSON** (`{"refresh_token": "..."}`), nunca em cookie. A SPA escolhe onde guardar (memória ou storage).
  - **Rotação obrigatória:** cada `POST /auth/refresh` revoga o refresh antigo e devolve um par novo.
  - **Detecção de reuso:** reapresentar um refresh já rotacionado **ou já deslogado** revoga **todas** as sessões do usuário e responde 401. Duas rotações concorrentes do mesmo refresh também contam como reuso: a perdedora responde 401 e derruba todas as sessões.
  - ⚠️ **Requisito para a SPA:** o refresh tem de ser *single-flight* entre abas e requisições paralelas (lock via BroadcastChannel/Web Locks e fila de requisições). Sem isso, duas abas que fazem refresh ao mesmo tempo deslogam o usuário em todos os dispositivos.
  - O refresh relê `role` e `tenant_id` do banco, então o token novo já reflete uma mudança de papel.
- **Logout:** revoga a sessão do refresh apresentado e responde 204 sempre. O access token continua válido até expirar, então a SPA deve descartá-lo localmente.
- **Revogar todas as sessões ("revoke-all"):** **não há rota.** O caso de uso existe e é chamado internamente quando um funcionário com login é desligado (A.4 e B.4).
- **Conta pendente:** quem é convidado ou recebe login de funcionário nasce **sem senha utilizável**. O login dá 401 até a senha ser definida pelo link.
- **Tokens de definir senha** (convite ou redefinição), com propósitos `invitation` e `password_reset`:

  | Origem | TTL (configurável) | Entrega |
  |---|---|---|
  | Convite por e-mail (`/users/invitations`, dono provisionado, login de funcionário canal `email`) | **72 h** (`invitation_token_ttl_hours`) | e-mail |
  | Link em mãos (login de funcionário canal `link`) | **168 h** (`handover_link_ttl_hours`) | volta na resposta da API, uma única vez |
  | Redefinição de senha | **30 min** (`password_reset_token_ttl_minutes`) | e-mail |

  - Pedir uma redefinição invalida as redefinições anteriores, mas **não** o convite pendente.
  - Definir a senha consome o token, **revoga todas as sessões** e **invalida todos os tokens** do usuário (de qualquer propósito). Ela **não loga**: o cliente faz o login normal em seguida.
  - Link perdido ou vencido: o caminho de recuperação é o pedido público de redefinição de senha (funciona também para conta pendente).
- **Política de senha:** **não existe** (nem mínimo, nem complexidade; a senha vazia é aceita). A SPA deve impor a própria política. O hash é argon2.

### A.3 Rotas de identity (tag `identity`)

Todos os paths abaixo levam o prefixo `/api/v1`.

#### A.3.1 `POST /auth/login` — pública
- Corpo: `{ "email": string, "password": string }`
- 200 `TokenResponse`, com `no-store`:
  ```ts
  interface TokenResponse {
    access_token: string;            // x-credential
    refresh_token: string;           // x-credential
    token_type: "bearer";            // sempre "bearer"
    access_token_expires_at: string; // ISO-8601 UTC
    refresh_token_expires_at: string;
  }
  ```
- Erros: 401 (e-mail inexistente ou senha errada, indistinguíveis; conta pendente); 422 `identity_error` para e-mail malformado (`"e-mail inválido: '<valor>'"`), checado antes de consultar o banco; 422 `validation_error` para corpo malformado.
- O e-mail é normalizado (trim + minúsculas). É **único globalmente** e não há seletor de tenant.

#### A.3.2 `POST /auth/refresh` — pública (a autoridade é a posse do refresh)
- Corpo: `{ "refresh_token": string }`
- 200 `TokenResponse` (par novo), com `no-store`.
- Erros: 401 para refresh desconhecido, expirado, de usuário apagado ou **reusado** (reuso revoga todas as sessões do usuário).

#### A.3.3 `POST /auth/logout` — pública
- Corpo: `{ "refresh_token": string }`
- **204 sempre**, inclusive para token desconhecido ou já revogado. O único erro possível é 422 de schema.

#### A.3.4 `POST /auth/password-reset-requests` — pública
- Corpo: `{ "email": string }`
- **202 com corpo vazio, sempre**, exista ou não a conta. Falhas de envio são absorvidas.
- Erros: só 422 (e-mail malformado → `identity_error`; schema → `validation_error`).

#### A.3.5 `POST /auth/password` — pública (definir senha pelo link)
- Corpo: `{ "token": string, "password": string }`. **Não leva user_id**: o alvo vem do token.
- **204 sem corpo.** Não autentica.
- Erros: 401 (token desconhecido, expirado, já usado ou de usuário apagado, com o mesmo corpo para todos, inclusive `WWW-Authenticate`); 422 de schema.

#### A.3.6 `POST /restaurants` — bearer, permissão `manage_platform` (**só `platform_admin`**)
- Provisiona o tenant e o seu primeiro dono, tudo ou nada. O dono é **convidado**: recebe um e-mail com o link e não há senha no corpo.
- Corpo: `{ "name": string, "owner": { "email": string } }`. Campos extras, inclusive `password`, são ignorados.
- 201 `ProvisionedRestaurantResponse`:
  ```ts
  interface UserResponse { id: string; email: string; role: Role; tenant_id: string | null; unit_ids: string[] }
  interface ProvisionedRestaurantResponse { id: string; name: string; owner: UserResponse } // owner.role = "owner", owner.unit_ids = []
  ```
- Erros: 401; 403 (qualquer papel que não seja `platform_admin`); 409 (`"e-mail já registrado: '<email>'"`); 422 (nome vazio: `"nome de restaurante não pode ser vazio"`; e-mail inválido); **500 `internal_error`** se o e-mail do convite falhar. Nesse caso o restaurante e o dono **já estão gravados**, e a recuperação é o dono pedir redefinição de senha.
- O nome do restaurante **não é único**, e não existe rota para listar restaurantes.

#### A.3.7 `POST /restaurants/{restaurant_id}/owners` — bearer, `manage_platform` (só `platform_admin`)
- Convida **mais um** dono para um restaurante existente. É a rota de suporte da plataforma.
- Corpo: `{ "email": string }`
- 201 `UserResponse` (`role: "owner"`).
- Erros: 401; 403; 404 (`"restaurante não encontrado: '<id>'"`); 409 (e-mail); 422; 500 `internal_error` (e-mail falhou, conta gravada).

#### A.3.8 `POST /restaurants/{restaurant_id}/units` — bearer, `manage_tenant` (**só `owner`**, do próprio tenant)
- Corpo: `{ "name": string }`
- 201 `UnitResponse`: `{ id: string; restaurant_id: string; name: string }`
- Erros: 401; 403 (não é `owner`, ou o restaurante é de outro tenant); 422 (nome vazio: `"nome de unidade não pode ser vazio"`).
- O nome da unidade não é único. Ainda **não há fuso (`timezone`) na unidade** (ver D).

#### A.3.9 `POST /users` — bearer (cria o usuário **com senha** dentro do tenant do ator)
- Corpo: `{ "email": string, "password": string, "role": Role, "unit_ids"?: string[] }` (o default de `unit_ids` é `[]`). **Não aceita `tenant_id`**: o tenant vem do ator.
- 201 `UserResponse`.
- **Autorização ("não se concede o que não se detém"):** o ator precisa de `manage_users` **e** de todas as permissões do papel-alvo, **em cada unidade de `unit_ids`**. Na prática:

  | Ator → pode criar | owner | manager | hr | employee | platform_admin |
  |---|---|---|---|---|---|
  | owner | ✅ | ✅ | ✅ | ✅ | ❌ 403 |
  | manager / hr | ❌ 403 | ✅ (com `unit_ids` não-vazio, só de unidades em que é membro) | ✅ (idem) | ✅ (idem) | ❌ |
  | employee / platform_admin | ❌ | ❌ | ❌ | ❌ | ❌ |

  `manager` e `hr` com `unit_ids: []` recebem 403 (precisam nomear unidades). `owner` pode passar `[]`, e o usuário criado então não enxerga unidade nenhuma, se tiver papel escopado.
- Erros: 401; 403 (permissão faltando, unidade não visível ou **inexistente**); 409 (e-mail já registrado); 422 (`"papel inválido: '<x>'"`, e-mail inválido, `"isolamento de tenant violado: ..."`); 422 de schema.
- Ordem: o papel inválido é checado (422) **antes** da autorização.

#### A.3.10 `POST /users/invitations` — bearer (convite **sem senha**)
- Corpo: `{ "email": string, "role": Role, "unit_ids"?: string[] }`
- 201 `UserResponse`, **sem token nem link** (o link só existe dentro do e-mail).
- Autorização e erros: os mesmos de `POST /users`, mais o 500 `internal_error` (e-mail falhou, conta gravada como pendente). Repetir o convite responde 409, porque a conta já existe; o reenvio é o "esqueci a senha".

`Role` (texto exato): `"platform_admin" | "owner" | "manager" | "hr" | "employee"`.

### A.4 Rotas de staff (tag `staff`)

Todas exigem bearer. **Nenhum request aceita `tenant_id`**: o tenant vem do token. Identificador
inválido (vazio, só espaços ou com o byte NUL) em path, query ou corpo dá **422 `staff_error`**
(`"identificador de <entidade> não pode ser vazio"`), checado **antes** da autorização.

Permissões (strings opacas avaliadas por identity):
- `manage_job_functions`: **tenant-wide**, sem unidade. Detida por `owner`, `manager` e `hr`.
- `manage_staff`: **por unidade**. `owner` alcança todas as unidades; `manager`/`hr` só as unidades em que são membros.
- `manage_users`: por unidade. Exigida só na rota de login de funcionário, junto com `manage_staff`.
- `employee` e `platform_admin` recebem 403 em toda rota de staff.

#### Schemas
```ts
interface JobFunctionResponse { id: string; tenant_id: string; name: string }

type WorkloadProfile =
  | { type: "fixed"; weekly_hours: string }   // decimal em STRING, ex. "40", "22.50" (a escala é preservada)
  | { type: "on_demand" };                      // NENHUM outro campo (extra="forbid")

type DayPeriod = "morning" | "afternoon" | "night" | "overnight"; // manhã, tarde, noite, madrugada

interface Unavailability { start: string; end: string } // datetimes ISO INGÊNUOS "2026-11-10T08:00:00", intervalo [start, end)

interface EmployeeResponse {
  id: string; tenant_id: string; unit_id: string; name: string;
  workload_profile: WorkloadProfile;
  shift_preference: DayPeriod[] | null;   // null = sem preferência; nunca []. Ordenado morning→afternoon→night→overnight
  job_function_ids: string[];             // ordenado por id
  unavailabilities: Unavailability[];     // ordenado por start
  active: boolean;
  user_id: string | null;                 // login vinculado, ou null
}

interface EmployeeLoginResponse {
  employee: EmployeeResponse;
  setup_link: string | null;              // x-credential; só no canal "link", senão null
}
```

#### Catálogo de funções de trabalho (escopo: o restaurante)

| Método e path | Corpo | Sucesso | Erros específicos |
|---|---|---|---|
| `POST /job-functions` | `{ "name": string }` | 201 `JobFunctionResponse` | 409 nome já usado no restaurante (`"nome de função de trabalho já usado no restaurante: '<n>'"`); 422 nome vazio ou com NUL |
| `GET /job-functions` | — | 200 `JobFunctionResponse[]`, o catálogo **inteiro** do tenant, ordenado por `name` (ordem de bytes/colação C, maiúsculas antes de minúsculas) e depois por `id` | — |
| `PATCH /job-functions/{job_function_id}` | `{ "name": string }` | 200 `JobFunctionResponse` | 404 função inexistente no tenant; 409 nome já usado (renomear para o próprio nome não é conflito); 422 |
| `DELETE /job-functions/{job_function_id}` | — | 204 | 404; **409** se algum funcionário, **ativo ou desligado**, ainda tem a função (`"função de trabalho em uso por algum funcionário: '<id>'"`) |

Todas exigem `manage_job_functions`. A função **não tem ciclo de vida** (não há ativa/inativa):
ou existe, ou foi apagada. O nome é guardado verbatim (sem trim e sem normalizar maiúsculas) e é
único no tenant pela comparação exata.

#### Funcionário (escopo: unidade do path). Permissão `manage_staff` sobre `{unit_id}`

| Método e path | Corpo / query | Sucesso | Erros específicos |
|---|---|---|---|
| `POST /units/{unit_id}/employees` | `{ name: string; workload_profile: WorkloadProfile; job_function_ids: string[]; shift_preference?: DayPeriod[] \| null }` (default de `shift_preference`: `null`) | 201 `EmployeeResponse` (`active: true`, `user_id: null`) | 404 alguma função inexistente no tenant (checado **antes** do nome); 422 `job_function_ids` vazio (`"funcionário exige ao menos uma função atribuída"`), nome vazio ou com NUL, `weekly_hours` inválido, período do dia desconhecido, `shift_preference: []` (`"preferência de turno exige ao menos um período"`) |
| `GET /units/{unit_id}/employees?include_inactive=false` | `include_inactive`: bool, default `false` | 200 `EmployeeResponse[]`, ordenado por `name` (colação C) e `id`. Sem paginação | — |
| `PATCH /units/{unit_id}/employees/{employee_id}` | `{ "name": string }` | 200 `EmployeeResponse` | 404 (funcionário inexistente **nesta unidade**); 422 |
| `DELETE /units/{unit_id}/employees/{employee_id}` | — | 204 | 404; **409** se o registro tem login (`"funcionário com login não pode ser removido; desligue-o: '<id>'"`), vale também para o desligado com login |
| `PUT /units/{unit_id}/employees/{employee_id}/job-functions` | `{ "job_function_ids": string[] }`: **substitui** o conjunto | 200 | 404 funcionário (checado primeiro) ou função; 422 conjunto vazio |
| `PUT /units/{unit_id}/employees/{employee_id}/workload-profile` | `{ "workload_profile": WorkloadProfile }` | 200 | 404; 422 |
| `PUT /units/{unit_id}/employees/{employee_id}/shift-preference` | `{ "shift_preference": DayPeriod[] \| null }`: **campo obrigatório**, e `null` **limpa** a preferência. O corpo `{}` dá 422 | 200 | 404; 422 (`[]`, período inválido) |
| `POST /units/{unit_id}/employees/{employee_id}/unavailabilities` | `{ "start": datetime, "end": datetime }` (ingênuos) | **200** (não 201) `EmployeeResponse` | 404; 422 `start >= end` (`"período de indisponibilidade inválido: início deve anteceder o fim"`), datetime com offset ou `Z` (`"... instantes devem ser ingênuos ..."`), **sobreposição** com período existente (`"períodos de indisponibilidade não podem se sobrepor"`; períodos adjacentes são aceitos) |
| `DELETE /units/{unit_id}/employees/{employee_id}/unavailabilities?start=…&end=…` | query `start` e `end` (datetime ingênuo, URL-encoded) | 200 `EmployeeResponse` | 404; **422** (não 404) se não houver período **exatamente igual** (`"período de indisponibilidade não encontrado no registro"`). A remoção é por igualdade de valor: período não tem id |
| `POST /units/{unit_id}/employees/{employee_id}/termination` | — | 200 `EmployeeResponse` (`active: false`) | 404. Idempotente (desligar o já desligado não é erro) |
| `POST /units/{unit_id}/employees/{employee_id}/rehire` | — | 200 (`active: true`) | 404. Idempotente |
| `POST /units/{unit_id}/employees/{employee_id}/copies` | `{ "target_unit_id": string }` | **201** `EmployeeResponse` (registro **novo**: id novo, `unit_id` = destino, `user_id: null`) | 403 se o destino não é visível, é inexistente ou de outro tenant (mesma resposta para os três); 404 origem; 422 destino igual à origem (`"cópia exige unidade destino diferente da origem: '<id>'"`). Autoriza `manage_staff` **nas duas** unidades |
| `POST /units/{unit_id}/employees/{employee_id}/login` | `{ "email": string; "delivery": "email" \| "link" }` (os dois obrigatórios) | **201** `EmployeeLoginResponse`, com `no-store` | 403 (precisa de `manage_staff` **e** `manage_users` na unidade); 404; **409**: registro já tem login (`"funcionário já tem login vinculado: ..."`), registro desligado (`"funcionário desligado não pode receber login: ..."`), e-mail já usado como login (`"e-mail já usado como login: ..."`); 422 e-mail inválido (`"e-mail de login inválido: ..."`); **500 `internal_error`** se `delivery:"email"` e o envio falhar. Nesse caso conta e vínculo **já foram gravados**, e a recuperação é a redefinição de senha |

**Detalhes de comportamento que a UI deve refletir:**
- Unidade inexistente ou não visível no path dá **403** em toda rota de staff, nunca 404.
- Funcionário de outra unidade, mesmo do mesmo tenant, dá **404** ("não existe *aqui*").
- A rota de login de funcionário cria a conta com papel **`employee`**, vinculada **só** à unidade do registro.
  - Canal `email`: a pessoa recebe o convite (TTL 72 h) e `setup_link` vem `null`.
  - Canal `link`: `setup_link` traz o URL completo `…/definir-senha?token=…` (TTL 168 h) para imprimir, gerar QR ou mandar por mensagem. **Esse valor sai uma vez só**: não existe rota que o reemita.
- **Desligar** (`/termination`): se o registro tem login, papel `employee`, e nenhum outro registro **ativo da mesma unidade** aponta para o mesmo login, as sessões da conta são revogadas **antes** de gravar. A conta continua existindo e pode logar, mas não alcança nada. Desligar um registro já desligado não mexe em sessões.
- **Recontratar** devolve o registro à listagem default, com o histórico preservado.
- **Copiar** duplica nome, perfil, preferência, funções, indisponibilidades **e o estado `active`**. Não copia o login. Os dois registros ficam independentes.
- **Apagar** é só para cadastro criado por engano. Para quem saiu da equipe, o caminho é desligar.
- Não existe GET de um funcionário isolado: a SPA trabalha a partir da listagem da unidade ou da resposta de cada escrita (toda escrita devolve o `EmployeeResponse` completo).

### A.5 CORS e cabeçalhos

- `CORSMiddleware` com `allow_origins=["*"]`, `allow_credentials=True`, `allow_methods=["*"]` e `allow_headers=["*"]` (Starlette 1.3.1). Como `allow_credentials` está ligado, o Starlette **ecoa a `Origin`** da requisição. Na prática, **qualquer origem de navegador é aceita**, inclusive no preflight e com `Authorization`. Há um FIXME para restringir em produção.
- Não há `expose_headers`. A SPA não precisa ler nenhum cabeçalho de resposta: o JS não enxerga `WWW-Authenticate`, então ela deve se basear só no status 401.
- O SPA não precisa de cookies.

### A.6 Catálogo de erros por BC (exceção → status → `detail`)

**identity** (`type: "identity_error"` nas faixas 404/409/422; corpo constante nas faixas 401/403/500):

| Exceção | Status | `detail` |
|---|---|---|
| InvalidCredentialsError, InvalidAccessTokenError, InvalidRefreshTokenError, RefreshTokenReuseError, InvalidSetupTokenError, SessionFingerprintAlreadyExistsError | 401 | constante |
| PermissionDeniedError, TenantScopeRequiredError, TenantNotVisibleError, UnitScopeRequiredError, UnitNotVisibleError | 403 | constante |
| RestaurantNotFoundError | 404 | `restaurante não encontrado: '<id>'` |
| UnitNotFoundError | 404 | `unidade não encontrada: '<id>'` (via guard vira 403) |
| UserNotFoundError | 404 | `usuário não encontrado: '<id>'` |
| EmailAlreadyRegisteredError | 409 | `e-mail já registrado: '<email>'` |
| RestaurantAlreadyExistsError / UnitAlreadyExistsError / UserAlreadyExistsError / UnitMembershipAlreadyExistsError / SessionAlreadyExistsError | 409 | colisões de id, praticamente inalcançáveis |
| InvalidEmailError | 422 | `e-mail inválido: '<valor>'` |
| InvalidRoleError | 422 | `papel inválido: '<valor>'` |
| InvalidNameError | 422 | `nome de <restaurante\|unidade> não pode ser vazio` |
| InvalidIdentifierError | 422 | `identificador de <x> não pode ser vazio` |
| MissingTenantError / PlatformAdminTenantError / PlatformAdminMembershipError / CrossTenantError | 422 | invariantes de tenancy |
| InvitationNotSentError | 500 | constante `erro interno` |

**staff** (`type: "staff_error"`):

| Exceção | Status |
|---|---|
| JobFunctionNotFoundError, EmployeeNotFoundError | 404 |
| JobFunctionNameAlreadyExistsError, JobFunctionInUseError, EmployeeAlreadyHasLoginError, TerminatedEmployeeLoginError, LoginEmailAlreadyInUseError, EmployeeHasLoginError (e as colisões de id / EmployeeInUseError, inalcançáveis hoje) | 409 |
| InvalidNameError (`nome de <entidade> não pode ser vazio` / `... não pode conter o byte NUL`), InvalidIdentifierError, InvalidWeeklyHoursError (`carga semanal contratada inválida: '<v>' (deve ser > 0 e finita)`), InvalidDayPeriodError (`período do dia inválido: '<v>'`), EmptyShiftPreferenceError, EmptyJobFunctionsError, InvalidUnavailabilityPeriodError, OverlappingUnavailabilityError, UnavailabilityNotFoundError, SameUnitCopyError, InvalidLoginEmailError, EmployeeRelocationError (inalcançável) | 422 |

Os 401 e 403 nas rotas de staff vêm do handler de identity e são byte-idênticos aos de identity.

### A.7 Limites de validação (o que o servidor checa de fato)

| Campo | Regra |
|---|---|
| E-mail | Trim + minúsculas; regex `^[^@\s]+@[^@\s]+\.[^@\s]+$`; sem NUL; único **globalmente** |
| Senha | **nenhuma** regra (aceita vazia) |
| Nome de restaurante e de unidade | Não pode ser vazio nem só espaços. **Sem** limite de tamanho e sem checagem de NUL |
| Nome de funcionário e de função | Não pode ser vazio nem só espaços, **sem byte NUL**, guardado verbatim (sem trim). **Sem** limite de tamanho. O de função é único no tenant; homônimos são permitidos entre funcionários |
| Identificadores de staff (path, query, corpo) | Rejeitados se vazios, só espaços ou com NUL. Nada mais é normalizado |
| `weekly_hours` | String decimal; sem espaço em volta (`" 40 "` dá 422); vírgula não é aceita (`"40,5"` dá 422); deve ser > 0 e finito. Fracionário é aceito (`"22.5"`). **Sem teto** |
| `shift_preference` | Subconjunto **não-vazio** de `morning`, `afternoon`, `night`, `overnight`, ou `null` |
| Indisponibilidade | `start < end`; ingênuo; segundos são aceitos; sem teto de duração (férias de semanas); não pode sobrepor outra do mesmo registro (intervalo semiaberto) |
| `job_function_ids` | Não-vazio; cada id precisa existir no tenant |

### A.8 Listagens e ordenação

- `GET /job-functions`: catálogo inteiro, ordem (`name` colação C, `id`).
- `GET /units/{u}/employees`: só a unidade pedida, só os ativos por default; ordem (`name` colação C, `id`).
- **Não existe listagem de funcionários do tenant inteiro**, e isso é por desenho.

### A.9 Lacunas da API que afetam a SPA (hoje)

1. **Nenhum `GET /me` e nenhuma listagem de unidades, usuários ou restaurantes.** A SPA consegue tirar `role` e `tenant_id` do JWT, mas **não tem como descobrir as unidades** do usuário logado nem os nomes delas. O seletor de unidade e a navegação dependem de um endpoint que não existe. Precisa ser pedido ao backend (não está em nenhuma Stage; o mais próximo é a 4.5, que "compõe as unidades do ator").
2. Não há rota para editar ou apagar restaurante ou unidade, mudar papel de usuário, adicionar ou remover unidades de um usuário, desativar conta, trocar e-mail ou reenviar convite (o reenvio de fato é o "esqueci a senha").
3. Não há GET de funcionário por id nem paginação.
4. Gaps de hardening (auditoria de 2026-09-28; alguns podem já ter sido corrigidos): senha vazia aceita; `unit_ids` com NUL em `/users` e listas gigantes dão 500; `weekly_hours="1e999999"` dá 500; nome de 5 MiB é aceito. **Valide no cliente:** tamanhos máximos razoáveis, sem caracteres de controle e listas pequenas sem duplicatas.

---

## B. Regras de domínio que a UI deve refletir

### B.1 Papéis e permissões (mapa atual, `identity/domain/value_objects/role.py`)

| Papel | Permissões | Escopo de unidade |
|---|---|---|
| `platform_admin` | `manage_platform` | Fora de qualquer tenant (`tenant_id = null`); não pode ser vinculado a unidade. **Nenhuma rota emite `platform_admin`**: não há seed nem criação via API |
| `owner` | `manage_tenant`, `manage_users`, `manage_staff`, `manage_job_functions` | **Ignora o vínculo**: enxerga todas as unidades do tenant |
| `manager` | `manage_users`, `manage_staff`, `manage_job_functions` | Só as unidades em que é membro |
| `hr` | idênticas às do `manager` em identity e staff | Só as unidades em que é membro. Diverge do manager só na **escala** (planejado: hr **lê** a escala, não edita) |
| `employee` | **nenhuma** (hoje recebe 403 em tudo) | Ganha `view_own_schedule` na 4.5 |

Permissões tenant-wide (dispensam unidade): só `manage_job_functions`. As demais exigem que a
rota nomeie a unidade quando o ator é escopado (`manager`, `hr`, `employee`).

Valores literais de `Permission`: `"manage_platform"`, `"manage_tenant"`, `"manage_users"`,
`"manage_staff"`, `"manage_job_functions"`. Valores de scheduling, já definidos no código mas
ainda não no mapa de papéis: `"view_schedule"`, `"manage_schedule"`, `"view_own_schedule"`.

**Matriz de capacidades para a UI (implementado):**

| Capacidade | platform_admin | owner | manager | hr | employee |
|---|---|---|---|---|---|
| Provisionar restaurante + dono; convidar dono extra | ✅ | — | — | — | — |
| Criar unidade | — | ✅ | — | — | — |
| Criar ou convidar usuário | — | ✅ (qualquer papel de tenant) | ✅ manager/hr/employee nas suas unidades | ✅ idem | — |
| Catálogo de funções (CRUD) | — | ✅ | ✅ (tenant inteiro) | ✅ (tenant inteiro) | — |
| Funcionários (CRUD, ciclo de vida, cópia) | — | ✅ todas as unidades | ✅ suas unidades | ✅ suas unidades | — |
| Criar login para funcionário | — | ✅ | ✅ | ✅ | — |

### B.2 Tenancy e unidades
- Restaurante = tenant. Cada restaurante tem N unidades, e cada usuário pertence a um único tenant, exceto o `platform_admin`.
- O vínculo usuário↔unidade (membership) define a **visibilidade**. Hoje ele só é definido na criação (`unit_ids`) e **não há como alterá-lo** depois.
- Um usuário escopado sem unidade é permitido e não enxerga nada. A UI deve avisar ao criar.
- Unidades não compartilham funcionários: o cadastro é **copiado** entre unidades e cada cópia tem vida própria.

### B.3 Ciclo de vida da conta (login)
- Os estados não são expostos como campo, mas existem:
  - **pendente:** criada por convite, login de funcionário ou provisionamento, sem senha;
  - **ativa:** senha definida.
- Não existe desativação de conta (é lacuna declarada).
- Fluxos da SPA:
  - **Login:** e-mail e senha.
  - **Esqueci a senha:** sempre "verifique seu e-mail", sem revelar se a conta existe.
  - **Definir senha:** tela `/definir-senha?token=` com o campo de senha. Em caso de 401, mostrar "link inválido ou expirado" e oferecer "esqueci a senha". Depois do 204, ir para o login.
  - **Logout.**

### B.4 Funcionário (registro de staff)

O funcionário **não é** um usuário: é um cadastro por unidade, e o login é opcional e vinculado.

| Campo | Regras |
|---|---|
| `name` | Verbatim; não único (homônimos permitidos) |
| `workload_profile` | `fixed` (**horas por semana**, decimal > 0) **ou** `on_demand` (extra, gerente ou dono acionado; sem carga). Não há valor monetário |
| `shift_preference` | Períodos nomeados (`morning`, `afternoon`, `night`, `overnight` = manhã, tarde, noite, **madrugada**) ou `null`. As fronteiras horárias de cada período **não estão definidas** (o mapa período → faixas é lacuna do Step 5) |
| `job_function_ids` | ≥ 1 função do catálogo do tenant |
| `unavailabilities` | Intervalos `[start, end)` ingênuos no horário de parede da unidade (férias, atestado), sem sobreposição. Não têm id: a remoção reenvia o valor exato |
| `active` | Desligar ou recontratar. O desligado some da listagem default (use `include_inactive=true`), continua endereçável por id e continua contando como uso da função |
| `user_id` | Definido **uma vez**, pela rota de login. Não há (ainda) vincular conta existente, desvincular ou trocar (Stage 3.10) |

Guardas:
- Registro **com login** não pode ser apagado: desligue.
- Registro **desligado** não recebe login.
- Registro **já vinculado** não recebe outro login.
- **Função** em uso, por registro ativo ou desligado, não pode ser apagada.

### B.5 Fuso
Tudo o que é horário de parede (indisponibilidade e, no futuro, escala) é **ingênuo**, no fuso da
unidade. `Unit.timezone` (chave IANA, default `America/Sao_Paulo`) está decidido (ADR 4.1.0005),
mas **ainda não existe**. A SPA deve enviar e exibir os horários como estão, sem converter.

---

## C. Escala (BC `scheduling`): application pronta, sem HTTP (Stage 4.5 em draft)

### C.1 Conceitos

- **Escala (`Schedule`):** a escala de **uma unidade** para **um período**.
  - Na v1 o período tem **7 dias operacionais** (o value object aceita de 1 a 31).
  - É a raiz única do agregado: contém faixas (`ShiftBand`), que contêm demandas (`ShiftDemand`), que contêm alocações (`Assignment`).
  - Tem `version` ≥ 1, incrementada a cada operação efetiva.
- **Salvar = publicar:** não há rascunho no servidor. Cada gravação **é** a escala vigente.
  - Concorrência otimista: toda gravação leva `expected_version`, e uma versão defasada é recusada.
- **Calendário operacional** (configuração do restaurante, **fotografado** na escala ao criar):
  - `week_start` (`Weekday`): `"monday" | "tuesday" | "wednesday" | "thursday" | "friday" | "saturday" | "sunday"`, default `monday`. O `first_day` da escala tem de cair nesse dia da semana.
  - `day_cutoff`: horário `HH:MM`, minuto inteiro, ingênuo, **sem teto**, default **05:00**. Um instante antes do corte pertence ao **dia operacional anterior**: o turno das 02:00 de sábado conta como sexta. Exatamente no corte, o instante já é do dia novo.
- **Faixa (`ShiftBand`)** = turno habilitado de um dia. Tem um `time_range`:
  - `start` e `end` são datetimes ingênuos, de **minuto inteiro**; `start < end`; `end - start ≤ 24h`. A faixa pode cruzar a meia-noite.
  - `break_minutes` é o intervalo declarado, com `0 ≤ break < nominal_minutes`.
  - O dia operacional da faixa é o dia do **início** dela pelo corte, e esse dia tem de estar no período.
  - Uma faixa que começa no último dia e termina depois dele é válida.
  - `(start, end)` é único na escala (sem contar o intervalo).
- **Demanda (`ShiftDemand`):** uma por (faixa, função). `quantity` ≥ 0 é um **alvo, não um teto**; 0 significa "faixa habilitada sem demanda dessa função".
- **Alocação (`Assignment`):** um registro de funcionário numa vaga de demanda. Um registro ocupa **no máximo uma vaga por faixa**. Marcas da alocação:
  - `counts_toward_workload` (default `true`): se as horas contam para a carga contratada (o "extra" que não conta);
  - `function_exception`: **derivada** pelo servidor no ato de alocar (a função da demanda não é uma das que o registro detém). O cliente não a envia;
  - `break_minutes`: `null` herda o intervalo da faixa; um valor próprio precisa ser `< nominal` da faixa.
- **Horas:** `worked_minutes = (end - start) - intervalo efetivo`, sempre em **minutos inteiros**. O servidor calcula e devolve o valor; a SPA não deve recalcular.
- **Desligamento é reconciliado na leitura:** alocação de registro inativo **não aparece** em nenhuma leitura (nem as passadas), e a vaga aparece como descoberta.
  - Se uma faixa ou demanda está presa **só** por alocações de inativos, a remoção é recusada com os ids dessas alocações, para a gerente desalocá-las explicitamente no mesmo lote.
- **Trilha de auditoria** (`ScheduleChange`): grava autor (user_id do token), instante, versão anterior, as operações efetivas e as violações `warn` aceitas.

### C.2 Configuração de validação do restaurante (`ValidationConfig`): uma só para todas as unidades

Modos (`EnforcementMode`):
- `"block"` **recusa** a gravação;
- `"warn"` exige **aceite consciente** para gravar.

Todos os parâmetros são em **minutos inteiros**.

| Campo | Tipo | Default | Restrição |
|---|---|---|---|
| `overlap` | `{enabled: bool, mode}` | `{true, "block"}` | — |
| `rest_between_shifts` | regra | `{true, "warn"}` | — |
| `daily_cap` | regra | `{true, "warn"}` | — |
| `weekly_cap` | regra | `{true, "warn"}` | — |
| `workload` | regra | `{true, "warn"}` | — |
| `function_mismatch` | regra | `{true, "warn"}` | — |
| `over_coverage` | regra | `{true, "warn"}` | — |
| `break_divergence` | regra | `{true, "warn"}` | — |
| `min_rest_minutes` | int | **660** (11 h, CLT art. 66) | ≥ 0 |
| `daily_cap_minutes` | int | **600** (10 h) | > 0 |
| `weekly_cap_minutes` | int | **2640** (44 h) | > 0 |
| `workload_tolerance_minutes` | int | **0** | ≥ 0 |
| `workload_direction` | `"excess" \| "both"` | `"excess"` | — |

A indisponibilidade (`unavailability`) **não é configurável**: é sempre `block` e sempre
habilitada. Hoje **nenhum tenant consegue gravar a configuração** (não há use case de escrita), e
todos rodam com os defaults. A edição chega na Stage 4.8 (D).

### C.3 Políticas e violações

```ts
type PolicyKind = "overlap" | "unavailability" | "rest_between_shifts" | "daily_cap" | "weekly_cap"
                | "workload" | "function_mismatch" | "over_coverage" | "break_divergence";
interface Violation {
  policy: PolicyKind;
  mode: "block" | "warn";
  employee_id: string | null;      // null só em over_coverage
  demand_id: string | null;        // só em over_coverage
  operational_days: string[];      // datas ISO, distintas e ordenadas
  assignment_ids: string[];        // alocações envolvidas (pode ser vazio em workload)
  observed: string;                // Decimal (INFERRED: string no fio)
  limit: string;
}
```

| Política | Sujeito | `observed` / `limit` | `assignment_ids` na chave de aceite? |
|---|---|---|---|
| `overlap` | Par de alocações do mesmo registro em faixas sobrepostas, incluindo as das escalas vizinhas | minutos de interseção / 0 | sim |
| `unavailability` | Alocação cuja faixa toca uma indisponibilidade | minutos dentro da indisponibilidade / 0 | sim |
| `rest_between_shifts` | Registro, entre dois dias operacionais consecutivos com alocação, incluindo as vizinhas | minutos de descanso (pode ser negativo) / `min_rest_minutes` | não |
| `daily_cap` | Registro × dia operacional | Σ minutos do dia / `daily_cap_minutes` | não |
| `weekly_cap` | Registro, na escala avaliada | Σ minutos / `weekly_cap_minutes` | não |
| `workload` | Registro **ativo de jornada fixa**, mesmo sem alocação | Σ minutos que contam / `weekly_hours×60` (viola se o desvio passa da tolerância; em `both`, se o desvio absoluto passa) | não |
| `function_mismatch` | Alocação em função que o registro **não detém hoje** | 1 / 0 | sim |
| `over_coverage` | Demanda com mais alocados ativos que `quantity` | alocados ativos / `quantity` | sim (o aceite é por alocação excedente) |
| `break_divergence` | Alocação com intervalo próprio diferente do da faixa | intervalo da alocação / intervalo da faixa | sim |

- **Chave de aceite (`ViolationKey`):** `(policy, employee_id, demand_id, operational_days, assignment_ids*)`, onde `*` vale só para as políticas marcadas "sim". Não inclui o modo nem a medida.
- **Uma violação é "introduzida"** por um lote quando a chave é nova, ou quando o desvio (`observed - limit`) trocou de sinal ou cresceu em magnitude.
- Violações **pré-existentes**, vindas de mudança no cadastro ou de mudança na configuração, são mostradas, mas nunca recusam nem pedem aceite.
- **Aceite** = `{key, observed, limit}` **como a gerente os viu**. Ele cobre uma `warn` introduzida de mesma chave cujo desvio tem o mesmo sinal e magnitude não maior.
- A mensagem de cada violação é responsabilidade da **borda/UI**: o servidor não manda texto livre. A SPA precisa de um dicionário PT por `PolicyKind`.

### C.4 Operações do lote (as 11 mutações)

As operações de um lote são aplicadas **em ordem e atomicamente**: a primeira recusa derruba o
lote inteiro.

```ts
// INFERRED: discriminador "op" (o nome do campo no fio será decidido na 4.5)
type ScheduleOperation =
  | { op: "enable_band"; band_id: string; time_range: { start: string; end: string; break_minutes: number } } // band_id gerado pelo CLIENTE (UUID)
  | { op: "reschedule_band"; band_id: string; start: string; end: string }   // mantém intervalo, demandas e alocações; não pode mudar o dia operacional
  | { op: "redeclare_band_break"; band_id: string; break_minutes: number }
  | { op: "disable_band"; band_id: string }                                   // recusada se houver alocação
  | { op: "declare_demand"; demand_id: string; band_id: string; job_function_id: string; quantity: number } // demand_id do CLIENTE
  | { op: "change_demand_quantity"; demand_id: string; quantity: number }     // ficar abaixo dos alocados é permitido
  | { op: "withdraw_demand"; demand_id: string }                              // recusada se houver alocação
  | { op: "assign_employee"; assignment_id: string; demand_id: string; employee_id: string; counts_toward_workload?: boolean } // assignment_id do CLIENTE; default true
  | { op: "unassign_employee"; assignment_id: string }
  | { op: "declare_workload_counting"; assignment_id: string; counts: boolean }
  | { op: "declare_allocation_break"; assignment_id: string; break_minutes: number | null }; // null volta a herdar o da faixa
```

- **No-ops:** remarcar a faixa para o mesmo `(start, end)`, redeclarar o mesmo intervalo, mudar para o mesmo N, ou reenviar o mesmo valor de contagem ou de intervalo **não** incrementa a versão. Um lote só de no-ops não grava nada.
- **Pré-checagens da application** por operação:
  - `assign_employee`: o registro precisa existir **na unidade** e estar **ativo**;
  - `declare_demand`: a função precisa estar no catálogo do tenant;
  - `reschedule_band`: instantes ingênuos e de minuto inteiro;
  - `disable_band` / `withdraw_demand`: recusa com os ids das alocações de inativos.
- **Ids de criação** que já existem na escala ou numa vizinha são recusados com `IdentifierInUseError`.

### C.5 Use cases (o que a 4.5 vai expor)

Todo use case autoriza o alvo `(tenant, unidade)` antes de qualquer outra coisa. O tenant vem do
token, a unidade vem do endereço, e "eu" é o `sub` do token.

| Use case | Entrada (além de actor/tenant/unit) | Permissão | Resultado | Erros |
|---|---|---|---|---|
| `CreateSchedule` | `first_day: date` | `manage_schedule` | `ScheduleSummaryResult` (versão 1, vazia, calendário atual fotografado; id gerado pelo **servidor**) | `InvalidScheduleRequestError` (não é date), `InvalidSchedulePeriodError` (desalinhado com `week_start`), `SchedulePeriodTakenError` (algum dia já coberto por outra escala da unidade) |
| `EvaluateSchedule` (ao vivo, **não grava**) | `schedule_id, expected_version, operations[]` | `manage_schedule` | `EvaluationResult { schedule: ScheduleResult (estado resultante + TODAS as violações), blocking: Violation[] (introduzidas block), warnings: Violation[] (introduzidas warn) }` | ScheduleNotFound, VersionConflict, IdentifierInUse, MissingStaffRecords, os erros por operação, domínio |
| `PublishSchedule` (= salvar) | `schedule_id, expected_version, operations[], acknowledgements[]` | `manage_schedule` | (INFERRED) a escala gravada | O mesmo do evaluate, mais `BlockingViolationsError(violations)` e `UnacknowledgedViolationsError(violations)` |
| `GetSchedule` | `schedule_id` | `view_schedule` | `ScheduleResult { summary, bands[], violations[] }` | ScheduleNotFound, MissingStaffRecords |
| `GetCalendar` | `first_day, last_day` (≤ **42** dias, first ≤ last) | `view_schedule` | `CalendarResult { first_day, last_day, schedules: Summary[] (por first_day), bands: BandResult[] (dia operacional no recorte, por início e id) }` | InvalidScheduleRequest, MissingStaffRecords |
| `ListPastSchedules` | `before: date, limit: 1..52 (default 10)` | `view_schedule` | `ScheduleSummaryResult[]` (terminam antes de `before`, mais recente primeiro) | InvalidScheduleRequest |
| `GetMySchedule` | `first_day, last_day` (≤ 42) | `view_own_schedule` | `MyScheduleResult { first_day, last_day, shifts: MyShiftResult[] }` (só os registros **ativos** da unidade vinculados ao login) | InvalidScheduleRequest |

Formas dos resultados:
```ts
interface ScheduleSummary { schedule_id: string; tenant_id: string; unit_id: string; first_day: string; last_day: string; version: number }
interface TimeRange { start: string; end: string; break_minutes: number }       // ingênuos
interface AssignmentResult { assignment_id: string; employee_id: string; display_name: string; counts_toward_workload: boolean; function_exception: boolean; break_minutes: number | null; worked_minutes: number }
interface DemandResult { demand_id: string; job_function_id: string; job_function_name: string | null; quantity: number; assignments: AssignmentResult[] } // alocações por (display_name, id); só registros ativos
interface BandResult { band_id: string; schedule_id: string; operational_day: string; time_range: TimeRange; demands: DemandResult[] } // demandas por (job_function_id, id)
interface ScheduleResult { summary: ScheduleSummary; bands: BandResult[]; violations: Violation[] }
interface EvaluationResult { schedule: ScheduleResult; blocking: Violation[]; warnings: Violation[] }
interface CalendarResult { first_day: string; last_day: string; schedules: ScheduleSummary[]; bands: BandResult[] }
interface MyShift { schedule_id: string; band_id: string; assignment_id: string; employee_id: string; operational_day: string; start: string; end: string; job_function_id: string; job_function_name: string | null; worked_minutes: number }
interface MySchedule { first_day: string; last_day: string; shifts: MyShift[] } // por (start, assignment_id)
```
- `job_function_name: null` significa que a função saiu do catálogo.
- "Minha escala" responde **por unidade**. Quem tem registros em várias unidades precisa de uma chamada por unidade, ou de uma composição feita na 4.5.

### C.6 Erros de scheduling (o status HTTP é decisão da 4.5; a coluna "INFERRED" segue o padrão de staff)

| Exceção | Carrega | Status INFERRED |
|---|---|---|
| ScheduleNotFoundError | — | 404 |
| StaffMemberNotFoundError (alvo de alocação) | employee_id | 404 ou 422 |
| JobFunctionNotFoundError | job_function_id | 404 ou 422 |
| ScheduleVersionConflictError | `expected_version`, `current_version` | **409**. O cliente relê com `GetSchedule` |
| SchedulePeriodTakenError | — | 409 |
| IdentifierInUseError | `id_type`, `value` | 409 |
| BlockingViolationsError | `violations[]` | 409 ou 422, com as violações no corpo |
| UnacknowledgedViolationsError | `violations[]` | 409 ou 422 com as violações. A UI mostra e pede aceite |
| InactiveStaffMemberError | employee_id | 409 |
| InactiveAllocationsInUseError | `assignment_ids[]`, `count` | 409. A UI oferece desalocá-las no mesmo lote |
| MissingStaffRecordsError | `assignment_ids[]` | 409 ou 500 (insumo incompleto) |
| InvalidScheduleRequestError | reason | 422 |
| Domínio (todas 422): InvalidTimeRange, InvalidWeekday, InvalidDayCutoff, InvalidSchedulePeriod, InvalidDemandQuantity, InvalidAssignmentBreak, DuplicateEntityId, DuplicateShiftBand, ShiftBandNotFound, ShiftBandInUse, ShiftBandDayChange, TimeRangeOutsidePeriod, DuplicateShiftDemand, ShiftDemandNotFound, ShiftDemandInUse, DuplicateAssignment, DuplicateAssignmentInBand, AssignmentNotFound, InvalidValidationConfig | mensagens PT | 422 (os "NotFound" internos são 422, como a indisponibilidade em staff) |

### C.7 Contrato HTTP plausível da 4.5 (INFERRED)

Tudo sob `/api/v1`, com a unidade no path, como em staff. O tenant vem do token.

| Rota INFERRED | Use case | Quem |
|---|---|---|
| `POST /units/{unit_id}/schedules` `{first_day}` → 201 Summary | CreateSchedule | owner, manager |
| `GET /units/{unit_id}/schedules/{schedule_id}` → ScheduleResult | GetSchedule | owner, manager, hr |
| `POST /units/{unit_id}/schedules/{schedule_id}/evaluations` `{expected_version, operations}` → EvaluationResult | EvaluateSchedule | owner, manager |
| `POST /units/{unit_id}/schedules/{schedule_id}/publications` (ou `PATCH`) `{expected_version, operations, acknowledgements:[{key, observed, limit}]}` → ScheduleResult | PublishSchedule | owner, manager |
| `GET /units/{unit_id}/calendar?first_day=&last_day=` → CalendarResult | GetCalendar | owner, manager, hr |
| `GET /units/{unit_id}/schedules?before=&limit=` → Summary[] | ListPastSchedules | owner, manager, hr |
| `GET /units/{unit_id}/my-schedule?first_day=&last_day=` (ou `/me/schedule` compondo as unidades) → MySchedule | GetMySchedule | employee (e, depois da 3.10, gerente ou dono vinculado) |

Mapa de papéis decidido (ADR 4.1.0004), ainda a gravar em identity na 4.5:
- `owner` e `manager` recebem `view_schedule` + `manage_schedule`;
- `hr` recebe `view_schedule`;
- `employee` recebe `view_own_schedule`;
- `platform_admin` não recebe nada.

Os nomes finais das permissões, a permissão da configuração (tenant-wide) e o formato UUID
canônico dos ids de criação são lacunas da 4.5. A 4.5 depende da 4.4 (persistência + auditoria)
e da 3.10.

---

## D. Funcionalidades planejadas / não implementadas

Cada item traz o que o usuário faz, quem pode, os dados envolvidos e a forma provável do endpoint
(**INFERRED** salvo indicação).

### D.1 Stage 2.7: autorização na application de identity (em andamento, branch `feat/184-2-7-…`)
Interna: o ator passa a entrar nos commands, e entra um `InviteOwnerUseCase` próprio. **Nenhuma
mudança em rotas, status ou corpos** (os e2e ficam intocados). A fachada passa a recusar papel
diferente de `employee` no provisionamento de login de funcionário.

### D.2 Stage 3.10: gerenciar o vínculo de login (draft)
- **O quê:** o gerente **vincula** uma conta já existente do restaurante a um registro, **desvincula** ou **troca** o login vinculado.
- **Caso típico:** o gerente ou dono que também trabalha na escala. Hoje ele tem login, a rota de login de funcionário responde 409, e "minha escala" não o alcança.
- **Quem:** pelo menos `manage_staff` + `manage_users` na unidade. Pode exigir mais quando a conta tem papel acima de `employee`, ponto aberto no concept.
- **Regras:** recusa conta de outro tenant, `platform_admin` e registro fora do alcance. Encerrar um vínculo ativo aplica a regra de revogação de sessões do desligamento.
- **Endpoints INFERRED:**
  - `PUT /units/{u}/employees/{e}/login` com `{ "user_id": string }` ou `{ "email": string }` para vincular ou trocar;
  - `DELETE /units/{u}/employees/{e}/login` para desvincular → `EmployeeResponse`;
  - erros 409 (já vinculado ou desligado) e 403/404.

### D.3 Stage 3.11 (issue #41): habilitação de função por unidade (concept em andamento na worktree; forks já decididos)
- **O quê:** cada unidade vê só as funções habilitadas nela. A função continua sendo do restaurante e é única por nome no restaurante.
- **Habilitação:** "todas as unidades", que inclui as futuras, **ou** um conjunto não-vazio de unidades. As funções que já existem migram como "todas".
- **Quem:**
  - criar ou alterar para unidades específicas exige `manage_job_functions` em **cada** unidade (visível);
  - "todas as unidades" exige também `manage_tenant`, ou seja, **só o dono**;
  - alterar exige alcance sobre a habilitação nova **e** a antiga.
- **Regra nova:** um funcionário só detém funções habilitadas na **sua** unidade. Ela vale para criar, atribuir, copiar (a cópia é recusada se a função não vale no destino) e estreitar (recusado se algum registro de uma unidade removida usa a função).
- **Endpoints (do concept):**
  - `POST /job-functions` ganha `unit_ids?: string[] | null` (`null`/ausente = todas as unidades). ⚠️ **Mudança que quebra clientes:** gerente ou RH que criar sem `unit_ids` passa a receber **403**;
  - `JobFunctionResponse` ganha `all_units: boolean` e `unit_ids: string[]` (ordenado);
  - **novo** `GET /units/{unit_id}/job-functions`: as funções que valem na unidade, com a unidade como alvo de autorização;
  - **novo** `PUT /job-functions/{job_function_id}/units` com `{ "unit_ids": string[] | null }` (campo obrigatório e anulável);
  - `GET /job-functions` continua devolvendo o catálogo inteiro;
  - erros novos: 422 `InvalidUnitEnablementError` (lista vazia, id em branco); 409 `JobFunctionNotEnabledInUnitError` (criar funcionário, atribuir, copiar); 409 `JobFunctionInUseError` ao estreitar.
- **UI:** um seletor multi-unidade com a opção "todas as unidades" (só para o dono). O formulário de funcionário deve usar `GET /units/{u}/job-functions`.

### D.4 Stage 4.4: persistência da escala + auditoria (draft)
Sem superfície HTTP. Introduz tabelas, trilha de auditoria por mutação, persistência da
configuração e provavelmente a coluna `Unit.timezone` (lacuna: 4.4 ou issue avulsa de identity).

### D.5 Stage 4.5: API do editor e da consulta de escala (draft)
Ver C.7. A DoD é o e2e "montar demanda → alocar → ver violações → aceitar warn → publicar →
funcionário consulta a própria escala". Inclui o mapa de papéis de escala, o texto das violações,
a UX "publicar edições acumuladas × gravar a cada ação" e a composição de "minha escala" sobre as
unidades do ator. Provavelmente também a desativação de conta, gatilho de ADR 3.5.0003 §5.

### D.6 Stage 4.6: notificação de publicação por e-mail (draft)
- **O quê:** uma opção do **restaurante**, "sempre notificar alterações na escala". Ligada, cada publicação manda e-mail aos funcionários **afetados** que têm login (o e-mail usado é o do login).
- **Quem configura:** dono, ou outro papel a decidir.
- **Dados:** uma flag booleana por tenant. O lugar onde ela persiste está em aberto e pode dividir a configuração com a 4.8.
- **Endpoint INFERRED:** um campo `notify_on_publish: boolean` no recurso de configuração (`GET/PUT /scheduling-settings`).
- **Lacunas:** agrupar envios (debounce), definir "afetados", o que acontece quando o envio falha, e o conteúdo do e-mail.

### D.7 Stage 4.7: imagem ou tabela da escala sob demanda (draft)
- **O quê:** um botão "gerar/imprimir" da escala vigente do período, para divulgar manualmente (WhatsApp). Mostra a **unidade inteira**, sem inativos.
- **Quem:** quem lê a escala (owner, manager, hr).
- **Endpoint INFERRED:** `GET /units/{u}/schedules/{id}/image` (`image/png`) ou `…/print` (HTML imprimível). O formato será decidido em ADR.

### D.8 Stage 4.8 (issue #106, branch `docs/106-…`): editar a configuração de escala (draft)
- **O quê:** o restaurante grava o **calendário operacional** (`week_start`, `day_cutoff`) e a **configuração de validação** (`enabled`, `mode` e limites de cada política, C.2).
- **Regras de vigência:**
  - a configuração gravada vale **dali para frente**: uma escala criada depois nasce no calendário novo;
  - a escala já gravada **mantém** o calendário em que nasceu;
  - a validação nova vale na próxima avaliação, inclusive de escalas existentes, mas violação que só existe porque a regra mudou **não recusa nem pede aceite**.
- **Pontos abertos (o concept vai decidir, e a UI precisa refletir):**
  - mudar `week_start` deixa de 1 a 6 dias sem escala possível (buraco, data de vigência ou período de transição);
  - mudar o corte cria uma janela sem período ou uma sobreposição;
  - a permissão tenant-wide (um gerente alteraria a configuração de todas as unidades);
  - auditoria e concorrência otimista da configuração.
- **Endpoints INFERRED:**
  - `GET /scheduling-settings` → `{ calendar: { week_start: Weekday, day_cutoff: "HH:MM" }, validation: ValidationConfig }`, com os defaults quando não há nada gravado;
  - `PUT /scheduling-settings` com o mesmo corpo, possivelmente com `version`.

### D.9 Step 5: auto-preenchimento (5.1 domínio, 5.2 entrega)
- **O quê:** com a demanda definida, um clique gera uma **proposta** de alocações que:
  - respeita a carga contratada, a preferência de turno e a indisponibilidade;
  - prioriza quem tem jornada fixa e usa os sob demanda como transbordo;
  - distribui com justiça os turnos ruins e os fins de semana, a partir do histórico.
- A proposta lista também as **vagas não preenchíveis**. A gerente revisa e **aplica**.
- **Quem:** owner, manager.
- **Endpoints INFERRED:**
  - `POST /units/{u}/schedules/{id}/autofill-preview` → `{ operations: ScheduleOperation[] (assign_employee…), unfilled: {demand_id, missing}[] }`;
  - "aplicar" deve virar um lote `publish`/`evaluate` com essas operações, porque salvar = publicar. Isso está em tensão com o "rascunho de edição" previsto no roadmap e será reavaliado.
- **Lacuna:** o mapa "período nomeado → faixas" (as horas de morning, night etc.) nasce aqui.

### D.10 Step 6: implantação piloto (6.1 estudo de hospedagem, 6.2 CD, 6.3 backup, healthcheck e runbook)
Sem tela de produto. Traz: `GET /health` (6.3), a configuração real de CORS e de
`app_base_url`, o provedor de e-mail real (**Resend**, issue #171, com fail-fast se subir com o
`ConsoleSender`) e a recusa de segredo de desenvolvimento no boot.

### D.11 Step 7: ponto Control iD (BC `timeclock`, 7.1–7.4)
- **O quê:** importar as marcações do Control iD Cloud (sincronização agendada ou manual) e mostrar o **previsto × realizado** por unidade, período e funcionário.
- **Status por alocação:** `cumprido`, `atraso`, `falta`, `extra fora de escala` (os literais vão ser definidos na 7.2), com **tolerâncias configuráveis** de atraso e antecipação.
- **Sem** cálculo monetário e sem alertas em tempo real.
- **Quem:** gestão (owner, manager; hr provavelmente).
- **Endpoints INFERRED:**
  - `POST /units/{u}/time-records/sync`;
  - `GET /units/{u}/attendance?first_day=&last_day=&employee_id=` → linhas com `{assignment_id, employee_id, planned_start, planned_end, actual_in, actual_out, status}`;
  - configuração de tolerâncias (`GET/PUT /timeclock-settings`).

### D.12 Step 8: Hub v1 (BC `hub`, 8.1–8.2)
- **O quê:** um painel do diretor com a aba escala. A visão principal é o **calendário** dia/semana/mês com mini-cards de funcionários sobre as faixas.
- **Métricas:** cobertura da demanda, previsto × realizado, horas contratadas × escaladas × cumpridas, uso de extras e pontualidade.
- Visão por unidade e a **"Unidade Geral"**, agregado e comparativo entre as unidades.
- **Quem:** o dono vê todas as unidades + a Unidade Geral; o gerente vê só a própria unidade.
- **Endpoints INFERRED:**
  - `GET /hub/schedule/coverage?unit_id=|general&first_day=&last_day=`;
  - `…/hours-summary`, `…/attendance-summary`, `…/on-demand-usage`.

### D.13 Steps 9–13: backlog, ainda sem decomposição
| Step | Módulo | O que a SPA terá (alto nível) |
|---|---|---|
| 9 | Estoque de insumos | Entrada por nota fiscal, baixa por fechamento × ficha técnica, alertas de reposição |
| 10 | Integração Eyemobile (PDV) | Fechamento de caixa importado automaticamente |
| 11 | Pedidos em mesa | Tablet ou QR code abrindo uma página web para o cliente |
| 12 | Delivery | Entregadores e rotas |
| 13 | Auto-cadastro e cobrança | O dono se cadastra, paga a assinatura e passa por onboarding guiado |

### D.14 Issues abertas com efeito em UX
- **#172: corrigir o convite de um dono provisionado com e-mail errado.**
  - Hoje não há conserto: reprovisionar cria um segundo restaurante, porque o nome não é único.
  - A forma ainda está aberta (decisão P): corrigir o e-mail de uma conta **pendente**, cancelar e reemitir o convite, ou desativar e reprovisionar. Qualquer opção é `manage_platform`, vale só para conta pendente e invalida os tokens antigos.
  - Endpoint INFERRED: `PATCH /restaurants/{id}/owners/{user_id}` com `{email}`, ou `POST …/owners/{user_id}/invitation`.
  - Momento: no primeiro erro real, ou junto com o Step 13.
- **#171: provedor de e-mail real** e fail-fast com o `ConsoleSender`. Sem efeito na API, mas, até ser resolvida, nenhum e-mail chega de verdade.
- **#41:** virou a Stage 3.11 (D.3).
- **#106:** virou a Stage 4.8 (D.8).
- **#82:** tripwire para campo de credencial sem a marca `x-credential`. O gatilho é justamente "primeiro frontend do Step 3".

### D.15 Lacunas declaradas, sem Stage, que a SPA vai sentir
- Listar e editar unidades, usuários e memberships (adicionar, retirar ou trocar unidade de um usuário); mudar papel; desativar conta.
- `GET /me` (perfil, papel e unidades do ator).
- `Unit.timezone`: está decidido, mas ainda não existe.
- Página de histórico de funcionários: registros inativos e as alocações deles são invisíveis em toda tela até ela existir.
- Copiar a escala anterior ou usar um template de demanda recorrente (hoje só é possível **ver** as anteriores).
- O funcionário ver a unidade inteira (a v1 mostra só as próprias alocações); troca de turno pelo funcionário (fora da v1).
- Feriados por unidade; períodos quinzenal e mensal; hora ficta noturna; regime 12x36; CCT como parâmetro.
- Trilha de auditoria das alterações de **acesso**, que não foi modelada.
- Reemitir o link em mãos (hoje o caminho é o "esqueci a senha"); para quem não tem e-mail, um link perdido é beco sem saída.

---

## E. Inventário de telas

Status:
- **IMPL**: tem HTTP pronto;
- **APP**: só a camada application existe (falta HTTP);
- **PLAN**: planejado;
- **GAP**: ninguém planejou e o backend precisa de algo.

| # | Fluxo / rotina | Rota SPA sugerida | Papéis | Endpoint(s) | Status |
|---|---|---|---|---|---|
| 1 | Login | `/login` | todos | `POST /auth/login` | IMPL |
| 2 | Renovar sessão (silencioso, single-flight) | — (interceptor) | todos | `POST /auth/refresh` | IMPL |
| 3 | Logout | menu | todos | `POST /auth/logout` | IMPL |
| 4 | Esqueci a senha | `/esqueci-senha` | público | `POST /auth/password-reset-requests` | IMPL |
| 5 | Definir senha (convite, redefinição, link em mãos) | **`/definir-senha?token=`** (path fixo pelo backend) | público | `POST /auth/password` | IMPL |
| 6 | Shell, perfil e seletor de unidade | layout | todos | (JWT: role, tenant) + **`GET /me` faltando** | GAP |
| 7 | Plataforma: provisionar restaurante + dono | `/plataforma/restaurantes/novo` | platform_admin | `POST /restaurants` | IMPL |
| 8 | Plataforma: convidar dono extra | `/plataforma/restaurantes/:id/donos` | platform_admin | `POST /restaurants/{id}/owners` | IMPL |
| 9 | Plataforma: listar restaurantes | `/plataforma/restaurantes` | platform_admin | — | GAP |
| 10 | Plataforma: corrigir o e-mail do dono pendente | idem | platform_admin | (#172) | PLAN |
| 11 | Unidades: criar | `/configuracoes/unidades` | owner | `POST /restaurants/{tenant}/units` | IMPL (sem listagem: GAP) |
| 12 | Unidades: fuso, renomear | `/configuracoes/unidades/:id` | owner | — | GAP (timezone PLAN 4.4) |
| 13 | Usuários: criar com senha | `/configuracoes/usuarios/novo` | owner, manager, hr | `POST /users` | IMPL |
| 14 | Usuários: convidar por e-mail | idem (opção "convidar") | owner, manager, hr | `POST /users/invitations` | IMPL |
| 15 | Usuários: listar, editar papel e unidades, desativar | `/configuracoes/usuarios` | owner, manager, hr | — | GAP |
| 16 | Funções de trabalho: catálogo CRUD | `/equipe/funcoes` | owner, manager, hr | `GET/POST /job-functions`, `PATCH/DELETE /job-functions/{id}` | IMPL |
| 17 | Funções: habilitar por unidade | idem + `/unidades/:u/funcoes` | owner (todas), manager/hr (suas unidades) | `PUT /job-functions/{id}/units`, `GET /units/{u}/job-functions` | PLAN 3.11 |
| 18 | Funcionários: lista da unidade (+ desligados) | `/unidades/:u/equipe` | owner, manager, hr | `GET /units/{u}/employees?include_inactive=` | IMPL |
| 19 | Funcionário: cadastrar | `/unidades/:u/equipe/novo` | owner, manager, hr | `POST /units/{u}/employees` | IMPL |
| 20 | Funcionário: renomear | `/unidades/:u/equipe/:e` | idem | `PATCH …/{e}` | IMPL |
| 21 | Funcionário: funções (substituir) | idem | idem | `PUT …/job-functions` | IMPL |
| 22 | Funcionário: jornada fixa / sob demanda | idem | idem | `PUT …/workload-profile` | IMPL |
| 23 | Funcionário: preferência de turno | idem | idem | `PUT …/shift-preference` | IMPL |
| 24 | Funcionário: indisponibilidades (adicionar, remover) | idem (aba) | idem | `POST`/`DELETE …/unavailabilities` | IMPL |
| 25 | Funcionário: desligar / recontratar | idem | idem | `POST …/termination`, `POST …/rehire` | IMPL |
| 26 | Funcionário: copiar para outra unidade | idem (diálogo) | idem (nas duas unidades) | `POST …/copies` | IMPL |
| 27 | Funcionário: apagar (cadastro por engano) | idem | idem | `DELETE …/{e}` | IMPL |
| 28 | Funcionário: criar login (e-mail ou link/QR em mãos) | idem (diálogo; mostrar o link **uma vez**, com QR e impressão) | owner, manager, hr | `POST …/login` | IMPL |
| 29 | Funcionário: vincular, desvincular ou trocar login | idem | owner, manager (+?) | — | PLAN 3.10 |
| 30 | Escala: criar a semana | `/unidades/:u/escalas/nova` | owner, manager | (CreateSchedule) | APP → 4.5 |
| 31 | Editor de escala: faixas, demandas, alocações, avaliação ao vivo, aceite de avisos, publicar | `/unidades/:u/escalas/:id/editar` | owner, manager | (Evaluate/Publish) | APP → 4.5 |
| 32 | Escala vigente (leitura + violações) | `/unidades/:u/escalas/:id` | owner, manager, hr | (GetSchedule) | APP → 4.5 |
| 33 | Calendário dia/semana/mês (≤ 42 dias) | `/unidades/:u/calendario` | owner, manager, hr | (GetCalendar) | APP → 4.5 |
| 34 | Escalas anteriores | `/unidades/:u/escalas` | owner, manager, hr | (ListPastSchedules) | APP → 4.5 |
| 35 | Minha escala | `/minha-escala` | employee (+ gerente ou dono vinculado, depois da 3.10) | (GetMySchedule, por unidade) | APP → 4.5 |
| 36 | Configuração de escala: calendário + políticas | `/configuracoes/escala` | owner (manager?) | (4.8) | PLAN 4.8 |
| 37 | Notificar a publicação por e-mail (toggle) | `/configuracoes/escala` | owner | (4.6) | PLAN 4.6 |
| 38 | Imagem ou impressão da escala | botão no #32 | owner, manager, hr | (4.7) | PLAN 4.7 |
| 39 | Auto-preenchimento: gerar proposta e aplicar | botão no #31 | owner, manager | (5.2) | PLAN |
| 40 | Ponto: sincronizar e ver o previsto × realizado | `/unidades/:u/ponto` | owner, manager (hr?) | (7.4) | PLAN |
| 41 | Hub: calendário + métricas, Unidade Geral | `/hub/escala` | owner (todas), manager (própria) | (8.2) | PLAN |
| 42 | Estoque, PDV, pedidos em mesa, delivery, auto-cadastro e cobrança | `/estoque`, `/pdv`, `/pedidos`, `/delivery`, `/assinatura` | a definir | — | PLAN (Steps 9–13) |

### E.1 Superfícies de configuração e customização

| Superfície | Nível | Campos | Status |
|---|---|---|---|
| Calendário operacional | restaurante | `week_start` (Weekday, default `monday`), `day_cutoff` (HH:MM, default `05:00`) | PLAN 4.8 (hoje só os defaults) |
| Políticas de validação | restaurante | 8 regras `{enabled, mode: block\|warn}` + `min_rest_minutes` 660, `daily_cap_minutes` 600, `weekly_cap_minutes` 2640, `workload_tolerance_minutes` 0, `workload_direction` excess\|both; a indisponibilidade é fixa em block | PLAN 4.8 |
| Período da escala | (sistema) | 7 dias na v1. Quinzena e mês são evolução | fixo |
| Fuso da unidade | unidade | `timezone` IANA, default `America/Sao_Paulo` | PLAN (4.4 ou issue de identity) |
| Notificar ao publicar | restaurante | `notify_on_publish: bool` | PLAN 4.6 |
| Habilitação de função por unidade | função | `all_units` / `unit_ids` | PLAN 3.11 |
| Tolerâncias de ponto | restaurante (provável) | atraso e antecipação em minutos | PLAN 7.2 |
| Catálogo de funções | restaurante | nomes livres | IMPL |
| Perfil de jornada e preferência por funcionário | registro | fixed/on_demand, horas por semana, períodos | IMPL |
| Parâmetros de segurança (servidor, não UI) | deploy | TTL do access (15 min), do refresh (14 d), do convite (72 h), da redefinição (30 min), do link em mãos (168 h), `app_base_url` | IMPL (env vars) |
| Módulos por tenant (feature toggles) | restaurante | — | **Não existe nem está planejado.** Os módulos chegam por Step; a SPA pode esconder o que não tem backend |
| Preferências de notificação por usuário ou unidade | usuário/unidade | — | Evolução (fora da v1) |
