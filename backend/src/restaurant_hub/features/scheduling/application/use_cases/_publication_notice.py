"""Aviso por e-mail da publicação da escala — Stage 4.6, ADR 4.6.0001; link, ADR 4.7.0001.

Módulo privado (fora da varredura de use cases por começar com `_`); quem o chama é o
`execute` do publish, **depois** do `save` — o e-mail é efeito da publicação gravada, não
parte dela (ADR 2.6.0002 §3: um rollback não desenvia e-mail).

- **Afetado** (`affected_employees`) é o registro cujos turnos **nesta escala**, como a
  "minha escala" os mostra (`MyShiftResult`: faixa, alocação, início, fim, função e minutos
  trabalhados), diferem entre antes e depois do lote: alocação introduzida, removida ou
  mudada — inclusive pela faixa (horário, intervalo) ou pelo intervalo próprio. Mudança que
  o funcionário não vê (quantidade da demanda, contagem de jornada) não afeta ninguém.
- **Destinatário** é o afetado **ativo** com login vinculado e conta do tenant
  (`LoginEmailDirectory`); sem login, sem e-mail (doc de domínio §3.8).
- **Link** (`my_schedule_link`): "Minha escala" na semana publicada, a tela que todo papel do
  restaurante abre; a folha de impressão exige `view_schedule`, que o funcionário não tem.
- **Falha absorvida** (`notify_affected`): a leitura dos e-mails ou um envio que falha não
  desfaz nem recusa a publicação, que já foi gravada; vai ao log sem o endereço nem a
  mensagem da exceção (precedente `request_password_reset`), e os demais envios seguem.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

from restaurant_hub.features.scheduling.application.ports.out.login_email_directory import (
    LoginEmailDirectory,
)
from restaurant_hub.features.scheduling.application.use_cases._inputs import StaffView
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
    ShiftBandId,
)
from restaurant_hub.shared.application.ports.out.email_sender import (
    EmailMessage,
    EmailSender,
)

_log = logging.getLogger(__name__)

_WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


@dataclass(frozen=True, order=True)
class _Shift:
    """Um turno do registro na escala, como a "minha escala" o mostra."""

    start: datetime
    end: datetime
    operational_day: date
    band_id: ShiftBandId
    assignment_id: AssignmentId
    job_function_id: JobFunctionId
    worked_minutes: int


def _shifts_by_employee(schedule: Schedule) -> dict[EmployeeId, frozenset[_Shift]]:
    shifts: dict[EmployeeId, set[_Shift]] = {}
    for band in schedule.bands:
        for demand in band.demands:
            for assignment in demand.assignments:
                shifts.setdefault(assignment.employee_id, set()).add(
                    _Shift(
                        start=band.time_range.start,
                        end=band.time_range.end,
                        operational_day=schedule.operational_day_of(band),
                        band_id=band.id,
                        assignment_id=assignment.id,
                        job_function_id=demand.job_function_id,
                        worked_minutes=schedule.worked_minutes_of(assignment.id),
                    )
                )
    return {employee: frozenset(own) for employee, own in shifts.items()}


def affected_employees(before: Schedule, after: Schedule) -> frozenset[EmployeeId]:
    """Os registros cujos turnos nesta escala mudaram entre antes e depois do lote."""
    prior = _shifts_by_employee(before)
    current = _shifts_by_employee(after)
    return frozenset(
        employee
        for employee in prior.keys() | current.keys()
        if prior.get(employee, frozenset()) != current.get(employee, frozenset())
    )


def my_schedule_link(base_url: str, first_day: date) -> str:
    """A "Minha escala" da SPA na semana de `first_day`.

    O path e o parâmetro são rota do frontend (`frontend/src/app/router.tsx`): mudar um lado
    sem o outro quebra o link dos e-mails já enviados. `rstrip('/')` como em `setup_link`.
    """
    return f"{base_url.rstrip('/')}/minha-escala?semana={first_day.isoformat()}"


def _format_day(day: date) -> str:
    return f"{_WEEKDAYS[day.weekday()]} {day:%d/%m}"


def _message(  # noqa: PLR0913 — o destinatário, a escala e o que a mensagem mostra dela
    to: str,
    name: str,
    schedule: Schedule,
    shifts: frozenset[_Shift],
    view: StaffView,
    base_url: str,
) -> EmailMessage:
    period = schedule.period
    first, last = f"{period.first_day:%d/%m/%Y}", f"{period.last_day:%d/%m/%Y}"
    lines = [
        f"Olá, {name}.",
        "",
        f"A escala de {first} a {last} foi publicada com mudanças nos seus turnos.",
        "",
    ]
    if shifts:
        lines.append("Seus turnos nesta escala:")
        for shift in sorted(shifts):
            function = view.function_names.get(shift.job_function_id, shift.job_function_id)
            # O dia civil do início, não o operacional: a faixa de 01:00 de domingo, com
            # corte às 05:00, é do dia operacional de sábado, mas é no domingo que se chega.
            lines.append(
                f"- {_format_day(shift.start.date())}, "
                f"{shift.start:%H:%M}–{shift.end:%H:%M} · {function}"
            )
    else:
        lines.append("Você não tem mais turnos nesta escala.")
    lines += ["", "Veja a sua escala:", my_schedule_link(base_url, period.first_day)]
    return EmailMessage(
        to=to,
        subject=f"Sua escala de {first} a {last} mudou",
        body_text="\n".join(lines) + "\n",
    )


def _failure(exc: Exception) -> str:
    kind = type(exc)
    return f"{kind.__module__}.{kind.__qualname__}"


def publication_notices(
    before: Schedule,
    after: Schedule,
    view: StaffView,
    emails: Mapping[str, str],
    base_url: str,
) -> tuple[tuple[EmployeeId, EmailMessage], ...]:
    """Uma mensagem por afetado ativo cujo login tem e-mail, em ordem de `employee_id`."""
    current = _shifts_by_employee(after)
    notices: list[tuple[EmployeeId, EmailMessage]] = []
    for employee in sorted(affected_employees(before, after)):
        member = view.members.get(employee)
        if member is None or not member.active or member.user_id is None:
            continue
        to = emails.get(member.user_id)
        if to is None:
            continue
        own = current.get(employee, frozenset())
        message = _message(to, member.display_name, after, own, view, base_url)
        notices.append((employee, message))
    return tuple(notices)


def _notices(
    directory: LoginEmailDirectory,
    before: Schedule,
    after: Schedule,
    view: StaffView,
    base_url: str,
) -> tuple[tuple[EmployeeId, EmailMessage], ...]:
    user_ids = frozenset(
        member.user_id
        for employee in affected_employees(before, after)
        if (member := view.members.get(employee)) is not None
        and member.active
        and member.user_id is not None
    )
    if not user_ids:
        return ()
    emails = directory.login_emails(after.tenant_id, user_ids)
    return publication_notices(before, after, view, emails, base_url)


def notify_affected(  # noqa: PLR0913 — os dois ports, o antes e o depois, os nomes e a base do link
    directory: LoginEmailDirectory,
    sender: EmailSender,
    before: Schedule,
    after: Schedule,
    view: StaffView,
    base_url: str,
) -> None:
    """Envia o aviso a cada afetado com e-mail. **Nunca levanta** (ADR 4.6.0001 §3).

    Tudo o que roda depois do `save` fica dentro de um `try`: o cálculo dos afetados, a
    leitura dos e-mails e a montagem das mensagens num só; cada envio no seu, para que os
    demais sigam.
    """
    try:
        notices = _notices(directory, before, after, view, base_url)
    except Exception as exc:  # a publicação já foi gravada; só registra
        _log.error(
            "aviso da publicação não enviado (falha absorvida): schedule_id=%s erro=%s",
            after.id,
            _failure(exc),
        )
        return
    for employee, message in notices:
        try:
            sender.send(message)
        except Exception as exc:  # idem; os demais envios seguem
            _log.error(
                "aviso da publicação não enviado (falha absorvida): schedule_id=%s "
                "employee_id=%s erro=%s",
                after.id,
                employee,
                _failure(exc),
            )
