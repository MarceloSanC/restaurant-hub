"""Erros da camada de aplicação do BC staff.

Duas raízes, uma por significado (ADR 3.9.0001, que supera o 2.2.0003):

- `StaffError` (domínio, Stage 3.1) — uma regra que o produto enuncia foi violada:
  nome de função único no tenant, função ou registro em uso, localização imutável,
  cópia para a própria unidade, as recusas de login.
- `StaffApplicationError` (abaixo, sobre `ApplicationError`) — o caso de uso não
  pôde ser atendido por motivo que não é regra: o recurso endereçado não existe
  **no tenant/unidade consultado**, ou um id gerado colide no armazenamento.

Cada classe tem **uma** base. A resposta que cada erro produz para quem chamou é
decidida pelo adapter de entrada, num mapa explícito e testado por totalidade.

O `UnavailabilityNotFoundError` do domínio 3.1 não é um destes: fala de um **valor
dentro do agregado** (um período que aquele registro não tem), não de um recurso
endereçável — o funcionário existe e foi encontrado (concept 3.2 §4) —, e por isso
segue sob `StaffError`.

Erros de invariante do domínio (`InvalidNameError`, `EmptyJobFunctionsError`,
`OverlappingUnavailabilityError` etc.) **não** são reembrulhados: sobem como estão,
com a raiz `StaffError` (concept 3.2 §5.15).
"""

from restaurant_hub.features.staff.domain.exceptions.errors import StaffError
from restaurant_hub.shared.application.errors import ApplicationError


class StaffApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de staff que não são regra de negócio.

    Par de `StaffError` (domínio): todo erro deste BC descende de exatamente uma
    das duas (ADR 3.9.0001 §2).
    """


class JobFunctionNotFoundError(StaffApplicationError):
    """Função de trabalho inexistente **no tenant consultado**.

    Como todo acesso é escopado por tenant (ADR 3.2.0002), uma função que
    existe em **outro** restaurante cai aqui: id alheio é indistinguível de
    inexistente, e nenhum erro pode confirmar a existência do registro alheio
    (concept §5.4).
    """

    def __init__(self, job_function_id: str) -> None:
        super().__init__(f"função de trabalho não encontrada: {job_function_id!r}")


class EmployeeNotFoundError(StaffApplicationError):
    """Registro de funcionário inexistente **no tenant consultado**.

    Mesma regra de escopo de `JobFunctionNotFoundError`: registro de outro
    tenant devolve este erro, nunca `EmployeeRelocationError` (concept §5.4
    vence a L-E3).
    """

    def __init__(self, employee_id: str) -> None:
        super().__init__(f"funcionário não encontrado: {employee_id!r}")


class JobFunctionEnablementChangedError(StaffApplicationError):
    """A habilitação gravada não é mais a que o caso de uso leu (issue #206).

    `update_enablement` (L-JF7) é escrita **condicional**: recebe a habilitação que
    o use case leu e sobre a qual autorizou a diferença, e recusa quando a gravada
    mudou desde então — outra alteração de unidades comitou no meio. Aplicar o
    conjunto novo por cima seria autorizar contra um estado que não é mais o
    gravado: com a função em `{A}`, o dono alarga para `{A, B}` e um gerente de A
    reenvia `{A}` — B sairia por um ator sem alcance sobre B (ADR 3.11.0001 §5).
    Desde a issue #207 renomear (`update`, L-JF2) e apagar (`delete`, L-JF3) também
    são autorizados contra a habilitação lida e recusam pela mesma condição.

    Fica sob a raiz de **aplicação** (ADR 3.9.0001 §3): não há regra de produto de
    concorrência em staff, como a F8 é para a escala; a condição nasce da forma
    da escrita. Quem recebe relê a função e reenvia sobre o estado atual. A
    mensagem cita só o id que o próprio pedido nomeou.
    """

    def __init__(self, job_function_id: str) -> None:
        super().__init__(
            "as unidades da função de trabalho mudaram desde a leitura; "
            f"releia e reenvie: {job_function_id!r}"
        )


class JobFunctionNameAlreadyExistsError(StaffError):
    """Nome de função já usado no tenant, comparado **verbatim**.

    Sem trim e sem case-folding (workforce §3.2): `"Cozinheiro"` e
    `"cozinheiro "` são nomes distintos e ambos são aceitos. Na 3.3 a guarda
    vira o índice único `(tenant_id, name)`.
    """

    def __init__(self, name: str) -> None:
        super().__init__(f"nome de função de trabalho já usado no restaurante: {name!r}")


class JobFunctionAlreadyExistsError(StaffApplicationError):
    """Função com o mesmo id já gravada — `add` é inserção, não upsert (L-JF1).

    A colisão de id é checada **globalmente**, não por tenant: na 3.3 o id é a
    chave primária, e um fake que só olhasse dentro do tenant aceitaria uma
    inserção que o Postgres rejeita (ADR 2.3.0003).
    """

    def __init__(self, job_function_id: str) -> None:
        super().__init__(f"função de trabalho já existe: {job_function_id!r}")


class EmployeeAlreadyExistsError(StaffApplicationError):
    """Funcionário com o mesmo id já gravado — `add` é inserção (L-E1).

    Escopo global do id, pelo mesmo motivo de `JobFunctionAlreadyExistsError`.
    """

    def __init__(self, employee_id: str) -> None:
        super().__init__(f"funcionário já existe: {employee_id!r}")


class JobFunctionInUseError(StaffError):
    """Remoção de função referenciada por algum funcionário (L-JF3) ou por alguma escala.

    A referência conta em **qualquer** unidade do tenant e
    **independentemente do estado** do funcionário: registro desligado ainda
    aponta para a função, e apagá-la deixaria o cadastro apontando para função
    inexistente, furando a invariante "ao menos uma função" da 3.1.

    **Também o estreitamento da habilitação** (Stage 3.11, ADR 3.11.0002): tirar a
    função de uma unidade em que algum registro — ativo ou desligado — a detém é
    recusado pela mesma razão e com o mesmo erro. Nos dois casos o pedido está
    correto e é **outro registro** que impede.

    **Também a função pedida numa escala** (`by_schedule`, issue #194), em qualquer unidade e
    data. A mensagem diz qual dos dois motivos é, porque a saída é outra, e não diz a unidade:
    quem apaga pode não alcançá-la.
    """

    def __init__(self, job_function_id: str, *, by_schedule: bool = False) -> None:
        reason = "pedida em alguma escala" if by_schedule else "em uso por algum funcionário"
        super().__init__(f"função de trabalho {reason}: {job_function_id!r}")


class JobFunctionNotEnabledInUnitError(StaffError):
    """Função atribuída a um registro de unidade em que ela não vale (Stage 3.11).

    Um registro de funcionário só detém funções **habilitadas na sua unidade**
    (ADR 3.11.0002). A regra é uma só e tem três produtores: criar o registro,
    substituir o conjunto de funções dele, e copiá-lo para uma unidade em que
    alguma das funções não está habilitada — a cópia é **recusada**, sem habilitar
    a função junto nem deixar a função para trás.

    O pedido está bem-formado e a função existe; é o **estado do catálogo** que
    impede — daí a mesma faixa de `JobFunctionInUseError`. A mensagem nomeia a
    função e a unidade para que quem recebe saiba o que habilitar; as duas vêm do
    próprio pedido, já autorizado.
    """

    def __init__(self, job_function_id: str, unit_id: str) -> None:
        super().__init__(
            f"função de trabalho {job_function_id!r} não está habilitada na unidade {unit_id!r}"
        )


class EmployeeInUseError(StaffError):
    """Remoção de funcionário que a escala ou o ponto ainda cita (L-E5).

    Quem a levanta é o `delete_employee`, pelo port `EmployeeReferences` (issue #194,
    ADR 0.0.0043). O caminho é **desligar**: o registro fica, e com ele a escala e o ponto que o
    citam. É conflito com estado já gravado.
    """

    def __init__(self, employee_id: str) -> None:
        super().__init__(
            f"funcionário citado na escala ou no ponto não pode ser removido; "
            f"desligue-o: {employee_id!r}"
        )


class EmployeeRelocationError(StaffError):
    """`update` que mudaria a unidade do registro — localização é imutável (L-E3).

    A lei tem erro **nomeado** de propósito: sem ele, a única saída seria
    gravar o que veio (mover o registro em silêncio) ou gravar o que estava
    (descartar a escrita em silêncio), e as duas são corrupção silenciosa. O
    único caminho para existir em outra unidade é a cópia (concept §5.10).

    É erro **intra-tenant**: só alcançável quando o registro foi encontrado no
    tenant pedido e a unidade diverge. Com tenant divergente o erro é
    `EmployeeNotFoundError` (concept §5.4) — por isso a mensagem cita as duas
    unidades e **não** cita o tenant.
    """

    def __init__(self, employee_id: str, stored_unit_id: str, requested_unit_id: str) -> None:
        super().__init__(
            f"funcionário {employee_id!r} não pode ser relocalizado: "
            f"gravado na unidade {stored_unit_id!r}, recebido com {requested_unit_id!r}"
        )


class SameUnitCopyError(StaffError):
    """Cópia cujo destino é a própria unidade de origem (concept §5.11).

    Detectável **sem** vínculo — são dois `unit_id` que o use case já tem em
    mãos. Copiar duas vezes para um destino **diferente** da origem, por outro
    lado, não é detectável nesta camada e é limite declarado, não erro.
    """

    def __init__(self, unit_id: str) -> None:
        super().__init__(f"cópia exige unidade destino diferente da origem: {unit_id!r}")


class LoginEmailAlreadyInUseError(StaffError):
    """O e-mail já é login de alguém — em **qualquer** tenant (kickoff #2).

    É a tradução, pelo gateway, do `EmailAlreadyRegisteredError` de identity
    (L-IG2, concept 3.5 §4): staff nomeia a condição no seu vocabulário porque o
    gerente precisa distingui-la das demais recusas de R17. A mensagem cita
    **só** o e-mail enviado — nunca de quem é, nem em que tenant: dizer mais
    seria o oráculo de existência global de conta que a 2.5 §13 registrou e que
    esta Stage mantém por coerência (concept 3.5 §10). É conflito com estado já
    gravado do outro lado da fronteira.
    """

    def __init__(self, email: str) -> None:
        super().__init__(f"e-mail já usado como login: {email!r}")


class InvalidLoginEmailError(StaffError):
    """O conteúdo enviado como e-mail de login não é um e-mail.

    Tradução do `InvalidEmailError` de identity (L-IG2): staff **não** valida
    e-mail — o VO `Email` é de identity, e é a fachada quem o constrói (concept
    3.5 §5.7). Inclui o byte NUL, que o VO passa a recusar nesta Stage (D8). É
    invariante violada pelo conteúdo enviado.
    """

    def __init__(self, email: str) -> None:
        super().__init__(f"e-mail de login inválido: {email!r}")


class EmployeeHasLoginError(StaffError):
    """Remoção definitiva de registro **com login** — recusada (ADR 3.5.0003 §1b).

    Irmã de `EmployeeInUseError`: as duas guardam a remoção (L-E5), com causas
    diferentes. Remoção definitiva existe para *cadastro criado por engano*
    (ADR 3.2.0006); um registro que recebeu login não é engano, e apagá-lo
    deixaria em identity uma conta que ninguém aponta — e-mail tomado
    globalmente, membership viva, irrecuperável até existir "desvincular". O
    caminho é **desligar** (R13), que preserva o registro e corta o acesso que
    ele concede (as sessões do login de funcionário — ADR 3.8.0001).
    Vale também para o desligado com login: o vínculo é história (concept 3.5
    §5.5). É conflito com estado já gravado.
    """

    def __init__(self, employee_id: str) -> None:
        super().__init__(
            f"funcionário com login não pode ser removido; desligue-o: {employee_id!r}"
        )


class LoginAccountNotFoundError(StaffApplicationError):
    """Nenhuma conta elegível com o e-mail informado (Stage 3.10, ADR 3.10.0002 §3).

    Vincular ou trocar o login exige uma conta que já existe, do **restaurante do
    registro**, que alcança a **unidade do registro**. Conta inexistente, de outro
    restaurante, de administrador da plataforma ou sem alcance sobre a unidade caem
    **todas** aqui, com a mesma mensagem: nenhuma resposta distingue "não existe" de
    "existe fora do seu alcance" (ADR 3.4.0007 §4). Recurso referenciado ausente,
    como `JobFunctionNotFoundError` — por isso a raiz de aplicação. A mensagem cita
    só o e-mail enviado.
    """

    def __init__(self, email: str) -> None:
        super().__init__(f"nenhuma conta deste restaurante com o e-mail nesta unidade: {email!r}")


class LoginAlreadyLinkedInUnitError(StaffError):
    """A conta já está vinculada a outro registro da mesma unidade (Stage 3.10).

    Um login por unidade: a mesma pessoa pode ter vários registros, **um por
    unidade** (workforce §3.1; ADR 3.1.0001 iii). Regra de negócio que consulta os
    outros registros da unidade, não transição do agregado — por isso mora aqui,
    como `LoginEmailAlreadyInUseError`, sob a raiz de domínio (ADR 3.10.0001 §6).
    Conflito com estado já gravado. Nomeia o registro que se tentou vincular, não
    o outro.
    """

    def __init__(self, employee_id: str) -> None:
        super().__init__(f"a conta já está vinculada a outro registro da unidade: {employee_id!r}")
