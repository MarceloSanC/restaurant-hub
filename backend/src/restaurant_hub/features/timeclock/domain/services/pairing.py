"""Pareamento — de marcações sem direção a períodos trabalhados (`attendance.md` §4.2)."""

from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise

from restaurant_hub.features.timeclock.domain.services.instants import (
    ShiftSpan,
    midpoint,
    minutes_between,
)

# Marcação a menos disto da anterior é a mesma batida repetida; período que passa da troca de
# turno por menos disto não é presença no turno vizinho.
_SAME_PUNCH = timedelta(minutes=5)


@dataclass(frozen=True)
class Period:
    """Período trabalhado `[start, end)`; a borda inferida não veio de marcação."""

    start: datetime
    end: datetime
    start_inferred: bool = False
    end_inferred: bool = False

    @property
    def minutes(self) -> int:
        """Duração em minutos inteiros."""
        return minutes_between(self.start, self.end)

    def split_at(self, instant: datetime) -> tuple["Period", "Period"]:
        """Divide em dois; a borda nova é inferida nos dois lados."""
        return (
            Period(self.start, instant, self.start_inferred, end_inferred=True),
            Period(instant, self.end, start_inferred=True, end_inferred=self.end_inferred),
        )


@dataclass(frozen=True)
class Block:
    """Turnos encostados ou sobrepostos: entre eles não se espera marcação."""

    spans: tuple[ShiftSpan, ...]

    @property
    def start(self) -> datetime:
        """O início do primeiro turno."""
        return self.spans[0].start

    @property
    def end(self) -> datetime:
        """O último fim — não o do último turno, que pode estar dentro de outro."""
        return max(span.end for span in self.spans)

    def is_entry(self, punch: datetime) -> bool:
        """Se uma marcação sozinha é entrada: mais perto do início do bloco, ou no empate."""
        return abs(punch - self.start) <= abs(self.end - punch)

    def handovers(self) -> tuple[datetime, ...]:
        """As trocas entre turnos encostados. Entre sobrepostos não há troca."""
        return tuple(
            following.start
            for position, following in enumerate(self.spans[1:], start=1)
            if following.start == max(span.end for span in self.spans[:position])
        )


@dataclass(frozen=True)
class BlockReading:
    """O que as marcações dizem de um bloco.

    Attributes:
        block: o bloco.
        punches: as marcações repartidas para ele.
        periods: os períodos trabalhados; `None` quando a marcação é ímpar.
    """

    block: Block
    punches: tuple[datetime, ...]
    periods: tuple[Period, ...] | None


def form_blocks(spans: Sequence[ShiftSpan]) -> list[Block]:
    """Agrupa os turnos, já em ordem de início, em blocos."""
    blocks: list[Block] = []
    for span in spans:
        if blocks and span.start <= blocks[-1].end:
            blocks[-1] = Block((*blocks[-1].spans, span))
        else:
            blocks.append(Block((span,)))
    return blocks


def drop_repeated(punches: Iterable[datetime], handovers: Sequence[datetime]) -> list[datetime]:
    """Tira as marcações feitas a menos de 5 minutos da última mantida.

    Exceção: junto de uma troca entre turnos encostados, duas marcações em minutos diferentes
    são a saída de um e a entrada do outro. São duas: a terceira é repetida.
    """
    kept: list[datetime] = []
    for punch in sorted(punches):
        if (
            not kept
            or punch - kept[-1] >= _SAME_PUNCH
            or (punch != kept[-1] and _closes_handover(punch, kept, handovers))
        ):
            kept.append(punch)
    return kept


def _closes_handover(
    punch: datetime, kept: Sequence[datetime], handovers: Sequence[datetime]
) -> bool:
    """Se é a segunda marcação junto de uma troca: exatamente uma mantida já está ali."""
    return any(
        abs(punch - handover) < _SAME_PUNCH
        and sum(abs(other - handover) < _SAME_PUNCH for other in kept[-2:]) == 1
        for handover in handovers
    )


def pair(punches: Sequence[datetime]) -> tuple[Period, ...] | None:
    """Pareia em sequência: entrada, saída, entrada, saída. `None` se sobrar uma."""
    if len(punches) % 2:
        return None
    return tuple(Period(start, end) for start, end in zip(punches[::2], punches[1::2], strict=True))


def read_blocks(blocks: Sequence[Block], punches: Iterable[datetime]) -> list[BlockReading]:
    """Reparte as marcações pelo meio dos vãos entre os blocos e pareia dentro de cada um."""
    gaps = [midpoint(before.end, after.start) for before, after in pairwise(blocks)]
    shares: list[list[datetime]] = [[] for _ in blocks]
    for punch in punches:
        shares[bisect_right(gaps, punch)].append(punch)

    readings: list[BlockReading] = []
    for block, share in zip(blocks, shares, strict=True):
        previous = readings[-1] if readings else None
        if previous is not None and _worked_through(previous, block, share):
            whole = Period(previous.punches[0], share[0])
            before, after = whole.split_at(gaps[len(readings) - 1])
            readings[-1] = BlockReading(previous.block, previous.punches, (before,))
            readings.append(BlockReading(block, tuple(share), (after,)))
        else:
            readings.append(BlockReading(block, tuple(share), pair(share)))
    return readings


def _worked_through(previous: BlockReading, block: Block, share: Sequence[datetime]) -> bool:
    """Entrou num bloco e só saiu no seguinte: uma marcação em cada, nas pontas de fora."""
    return (
        previous.periods is None
        and len(previous.punches) == 1
        and len(share) == 1
        and previous.block.is_entry(previous.punches[0])
        and not block.is_entry(share[0])
    )


def share_between_shifts(periods: Iterable[Period], block: Block) -> list[list[Period]]:
    """Divide os períodos do bloco entre os turnos dele, no início de cada turno seguinte.

    Passar da troca por menos de 5 minutos não é ter trabalhado no turno vizinho: o período
    fica inteiro do lado em que está quase todo.
    """
    starts = [span.start for span in block.spans[1:]]
    shares: list[list[Period]] = [[] for _ in block.spans]
    for period in periods:
        rest = period
        for start in starts:
            if start - rest.start >= _SAME_PUNCH and rest.end - start >= _SAME_PUNCH:
                piece, rest = rest.split_at(start)
                shares[_owner(piece, starts)].append(piece)
        shares[_owner(rest, starts)].append(rest)
    return shares


def _owner(piece: Period, starts: Sequence[datetime]) -> int:
    """O turno em que está o meio do período."""
    return bisect_right(starts, piece.start + (piece.end - piece.start) / 2)
