"""`TimeRecordSource` sobre a API de nuvem do RHiD (Stage 7.3, ADR 7.1.0001).

Lê o AFD 671 por NSR e troca o CPF por um código antes de devolver qualquer coisa. O log
diz quantas marcações vieram e quantos avisos de cada tipo; nunca o conteúdo.
"""

import hashlib
import hmac
import logging
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from restaurant_hub.features.timeclock.adapters.out.controlid.afd import AfdFile, parse_afd
from restaurant_hub.features.timeclock.adapters.out.controlid.assumptions import (
    afd_query,
    decode_afd,
    last_sync_instant,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import (
    AfdRoute,
    RhidClient,
    RhidCredentials,
)
from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceError,
    TimeRecordSourceNotConfiguredError,
    TimeRecordSourceUnexpectedAnswerError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    LineIssue,
    RawTimeRecord,
    TimeRecordBatch,
)

logger = logging.getLogger(__name__)

RHID_MAX_PAGE = 50_000  # Swagger: "'limit' não pode exceder 50000"
_MIN_PAGE = 2  # a página relê o registro do cursor; com um só, nunca avançaria
_REP_P_OFFSET = 99_000_000
_MIN_KEY_BYTES = 32
_CPF_DIGITS = 11
_CPF_SHAPED = re.compile(r"(?<!\d)\d{3}[. ]?\d{3}[. ]?\d{3}[- .]?\d{2}(?!\d)")


def rep_p_equipment_id(company_id: int) -> int:
    """O `idEquipamento` do REP-P: "o idCompany somado a 99000000" (Swagger do RHiD)."""
    return company_id + _REP_P_OFFSET


@dataclass(frozen=True)
class RhidSourceConfig:
    """Como chegar a uma fonte no RHiD.

    `clock_device_ids` são os relógios cuja última comunicação sustenta `covered_until`.
    Vazio vale o próprio equipamento; no REP-P, que não é um relógio, é preciso informá-los,
    ou a cobertura fica desconhecida.
    """

    credentials: RhidCredentials
    equipment_id: int
    route: AfdRoute = AfdRoute.DEVICE
    clock_device_ids: frozenset[int] = frozenset()


class RhidTimeRecordSource:
    """Implementa `TimeRecordSource`.

    `resolve_config` recebe a fonte inteira, restaurante incluído, e devolve `None` quando
    aquele restaurante não a configurou. `person_key` é um segredo do servidor só para isto:
    trocá-lo muda todos os `person_ref`.
    """

    def __init__(
        self,
        *,
        client: RhidClient,
        resolve_config: Callable[[ClockSourceRef], RhidSourceConfig | None],
        person_key: bytes,
        page_limit: int = RHID_MAX_PAGE,
    ) -> None:
        if len(person_key) < _MIN_KEY_BYTES:
            raise ValueError(f"a chave das pessoas precisa de ao menos {_MIN_KEY_BYTES} bytes")
        if not _MIN_PAGE <= page_limit <= RHID_MAX_PAGE:
            raise ValueError(f"a página vai de {_MIN_PAGE} a {RHID_MAX_PAGE} registros")
        self._client = client
        self._resolve_config = resolve_config
        self._person_key = person_key
        self._page_limit = page_limit

    def fetch_after(self, source: ClockSourceRef, after: int | None) -> TimeRecordBatch:
        config = self._config_of(source)
        token = self._client.login(config.credentials)
        # Antes do arquivo: o que o relógio entregou até aqui já está no que se vai baixar.
        last_sync = self._last_sync(token, config, source)
        afd = self._download(token, config, after)

        last_sequence = max(
            (value for value in (after, afd.last_sequence) if value is not None), default=None
        )
        has_more = afd.line_count >= self._page_limit
        if has_more and last_sequence == after:
            raise TimeRecordSourceUnexpectedAnswerError(
                "o RHiD devolveu uma página cheia sem nenhuma linha nova e confiável"
            )
        batch = TimeRecordBatch(
            records=tuple(
                RawTimeRecord(punch.sequence, punch.punched_at, self._person_ref(source, punch.cpf))
                for punch in afd.punches
                if after is None or punch.sequence > after
            ),
            issues=tuple(issue for issue in afd.issues if _is_new(issue, after)),
            last_sequence=last_sequence,
            has_more=has_more,
            covered_until=None if has_more else _covered_until(afd, last_sync),
        )
        self._log(source, batch)
        return batch

    def list_people(self, source: ClockSourceRef) -> tuple[ClockPerson, ...]:
        config = self._config_of(source)
        token = self._client.login(config.credentials)
        return tuple(
            ClockPerson(
                person_ref=self._person_ref_of_number(source, person.get("cpf")),
                name=_shown(person.get("name"), person.get("cpf")) or "",
                registration=_shown(person.get("registration"), person.get("cpf")),
            )
            for person in self._client.list_people(token)
        )

    def _config_of(self, source: ClockSourceRef) -> RhidSourceConfig:
        config = self._resolve_config(source)
        if config is None:
            raise TimeRecordSourceNotConfiguredError(
                f"a fonte {source.source_id!r} não está configurada para este restaurante"
            )
        return config

    def _download(self, token: str, config: RhidSourceConfig, after: int | None) -> AfdFile:
        query = afd_query(config.equipment_id, after, self._page_limit)
        answer = self._client.download_afd(token, config.route, query)
        text = decode_afd(answer.body, answer.charset)
        if text is not None:
            afd = parse_afd(text)
            # Corpo vazio é aceito: não se sabe o que o RHiD devolve sem marcações (V4).
            if afd.recognized or not text.strip():
                return afd
        raise TimeRecordSourceUnexpectedAnswerError("o RHiD devolveu algo que não é um AFD")

    def _last_sync(
        self, token: str, config: RhidSourceConfig, source: ClockSourceRef
    ) -> datetime | None:
        """A comunicação mais antiga entre os relógios da fonte, ou `None` se faltar alguma.

        Sem isto ainda dá para ler as marcações, então a falha aqui só tira a cobertura.
        """
        try:
            devices = self._client.list_devices(token)
        except TimeRecordSourceError as error:
            logger.warning(
                "relógio %s: sem a última comunicação (%s)",
                source.source_id,
                type(error).__name__,
            )
            return None
        zone = ZoneInfo(source.timezone)
        found = {
            device.get("id"): last_sync_instant(device.get("lastSyncDate"), zone)
            for device in devices
        }
        expected = config.clock_device_ids or {config.equipment_id}
        known = [moment for device in expected if (moment := found.get(device)) is not None]
        return min(known) if len(known) == len(expected) else None

    def _person_ref_of_number(self, source: ClockSourceRef, cpf: object) -> str | None:
        """O `cpf` de `/person` é um inteiro: perdeu os zeros à esquerda."""
        if not isinstance(cpf, int) or isinstance(cpf, bool) or cpf <= 0:
            return None
        document = f"{cpf:0{_CPF_DIGITS}d}"
        return self._person_ref(source, document) if len(document) == _CPF_DIGITS else None

    def _person_ref(self, source: ClockSourceRef, cpf: str) -> str:
        """HMAC-SHA-256 do restaurante e do CPF de 11 dígitos (ADR 7.1.0001, decisão 6)."""
        message = f"{source.tenant_id}:{cpf}".encode()
        return hmac.new(self._person_key, message, hashlib.sha256).hexdigest()

    @staticmethod
    def _log(source: ClockSourceRef, batch: TimeRecordBatch) -> None:
        logger.info("relógio %s: %d marcações lidas", source.source_id, len(batch.records))
        if batch.issues:
            totals = Counter(issue.reason.value for issue in batch.issues)
            logger.warning(
                "relógio %s: avisos na leitura: %s",
                source.source_id,
                ", ".join(f"{reason}={total}" for reason, total in sorted(totals.items())),
            )


def _is_new(issue: LineIssue, after: int | None) -> bool:
    """Falso só para a linha que já ficou para trás do cursor."""
    return after is None or issue.sequence is None or issue.sequence > after


def _covered_until(afd: AfdFile, last_sync: datetime | None) -> datetime | None:
    """A mais antiga entre a geração do arquivo e a última comunicação (domínio §5.1)."""
    if not afd.complete or afd.generated_at is None or last_sync is None:
        return None
    return min(afd.generated_at, last_sync)


def _shown(value: object, cpf: object) -> str | None:
    """O texto que pode aparecer na tela, ou `None` se não sobra nada.

    Nome e matrícula são digitados por gente, e há quem use o CPF como matrícula. Sai o que tem
    a forma de um, e o próprio número da pessoa sem os zeros da frente.
    """
    if not isinstance(value, str):
        return None
    text = _CPF_SHAPED.sub("", value).strip()
    digits = re.sub(r"\D", "", text).lstrip("0")
    return None if digits and digits == str(cpf) else text or None
