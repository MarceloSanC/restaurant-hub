"""Erros da camada de aplicação do BC pos: recurso inexistente e pedido malformado."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.shared.application.errors import ApplicationError


class PosApplicationError(ApplicationError):
    """Raiz das falhas de caso de uso de venda que não são regra de negócio."""


class SalesDayNotFoundError(PosApplicationError):
    """Ninguém importou a venda deste dia nesta unidade."""

    def __init__(self, day: date) -> None:
        super().__init__(f"não há venda importada para o dia {day.isoformat()}")


class SalesFileTooLargeError(PosApplicationError):
    """O arquivo passa do tamanho aceito; o excedente nem é lido."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(f"o arquivo passa do limite de {max_bytes // 1024} KB")


@dataclass(frozen=True)
class FileProblem:
    """Um defeito do arquivo, para quem vai corrigi-lo na planilha.

    Attributes:
        line: a linha do arquivo, a partir de 1 (o cabeçalho).
        column: a coluna do modelo, ou `None` quando o defeito é da linha ou do arquivo.
        reason: o defeito. **Não repete o conteúdo da célula**: um arquivo exportado do PDV por
            engano pode trazer dado do cliente final, que não pode ir parar em log.
    """

    line: int
    column: str | None
    reason: str


class SalesFileRejectedError(PosApplicationError):
    """O arquivo tem defeito e nada foi gravado.

    Attributes:
        problems: os primeiros defeitos, em ordem de linha.
        problem_count: quantos foram encontrados ao todo.
    """

    def __init__(self, problems: tuple[FileProblem, ...], problem_count: int) -> None:
        first = problems[0]
        where = f"linha {first.line}" + (f", coluna {first.column}" if first.column else "")
        super().__init__(f"arquivo de venda recusado: {where}: {first.reason}")
        self.problems = problems
        self.problem_count = problem_count


class SalesFeedError(PosApplicationError):
    """O PDV não entregou o que se pediu. A mensagem nunca traz corpo, cabeçalho nem URL."""


class SalesFeedCredentialsRefusedError(SalesFeedError):
    """O PDV recusou as chaves do restaurante; repetir não resolve."""


class SalesFeedShopNotFoundError(SalesFeedError):
    """A loja pedida não existe na conta das chaves."""

    def __init__(self) -> None:
        super().__init__("a loja não existe na conta do PDV")


class SalesFeedBusyError(SalesFeedError):
    """O PDV pediu para esperar (limite de requisições), e a espera não coube na operação."""


class SalesFeedUnavailableError(SalesFeedError):
    """O PDV está fora do ar ou lento, depois das repetições."""


class SalesFeedUnexpectedAnswerError(SalesFeedError):
    """O PDV respondeu algo fora da especificação dele."""


class PosConnectionMissingError(PosApplicationError):
    """O restaurante não gravou as chaves do PDV."""

    def __init__(self) -> None:
        super().__init__("as chaves do PDV não foram gravadas neste restaurante")


class CredentialEncryptionNotConfiguredError(PosApplicationError):
    """O servidor não tem chave de cifragem: a chave do PDV não é gravada nem aberta."""

    def __init__(self) -> None:
        super().__init__(
            "o servidor ainda não está pronto para guardar as chaves do PDV; avise o suporte"
        )


class CredentialUnreadableError(PosApplicationError):
    """A chave gravada não abre mais com as chaves do servidor."""

    def __init__(self) -> None:
        super().__init__("as chaves do PDV precisam ser gravadas de novo")


class UnitNotLinkedError(PosApplicationError):
    """A unidade não tem loja do PDV."""

    def __init__(self) -> None:
        super().__init__("a unidade não está ligada a uma loja do PDV")


class ShopAlreadyLinkedError(PosApplicationError):
    """A loja já é de outra unidade; em duas, a venda contaria em dobro."""

    def __init__(self) -> None:
        super().__init__("a loja já está ligada a outra unidade")


class InvalidSyncPeriodError(PosApplicationError):
    """O período pedido não se sincroniza."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"período inválido: {reason}")
