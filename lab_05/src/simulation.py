"""Событийная модель информационного центра."""

from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
from heapq import heappop, heappush
from random import Random


ARRIVAL_INTERVAL = (8, 12)
# Порядок операторов задаёт приоритет. При равных средних временах
# обслуживания второй оператор выбирается раньше третьего.
OPERATOR_INTERVALS = ((15, 25), (30, 50), (20, 60))
OPERATOR_ROUTES = (0, 0, 1)
COMPUTER_TIMES = (15, 30)


class Event(IntEnum):
    COMPUTER_FINISH = 0
    OPERATOR_FINISH = 1
    ARRIVAL = 2


@dataclass(frozen=True)
class ComputerResult:
    processed: int
    in_queue: int
    in_service: int
    peak_queue: int
    lost: int


@dataclass(frozen=True)
class Result:
    duration: float
    arrivals: int
    refused: int
    operator_accepted: tuple[int, ...]
    at_operators: int
    computers: tuple[ComputerResult, ...]

    @property
    def refusal_probability(self) -> float:
        return self.refused / self.arrivals

    @property
    def processed(self) -> int:
        return sum(computer.processed for computer in self.computers)


@dataclass
class Computer:
    service_time: int
    capacity: int | None
    queue: deque[int] = field(default_factory=deque)
    busy: bool = False
    processed: int = 0
    peak_queue: int = 0
    lost: int = 0

    def result(self) -> ComputerResult:
        return ComputerResult(
            processed=self.processed,
            in_queue=len(self.queue),
            in_service=int(self.busy),
            peak_queue=self.peak_queue,
            lost=self.lost,
        )


def simulate(
    requests: int = 300,
    seed: int = 42,
    capacities: tuple[int | None, int | None] = (None, None),
) -> Result:
    """Моделирует работу до завершения заданного числа обработок на ЭВМ."""
    if requests < 1:
        raise ValueError("Число обработок должно быть положительным")
    if any(capacity is not None and capacity < 0 for capacity in capacities):
        raise ValueError("Ёмкость накопителя не может быть отрицательной")

    arrivals_rng = Random(seed)
    operator_rngs = [Random(seed + i + 1) for i in range(len(OPERATOR_INTERVALS))]
    operator_busy = [False] * len(OPERATOR_INTERVALS)
    operator_accepted = [0] * len(OPERATOR_INTERVALS)
    computers = [
        Computer(service_time, capacity)
        for service_time, capacity in zip(COMPUTER_TIMES, capacities, strict=True)
    ]
    events: list[tuple[float, Event, int, int]] = [
        (arrivals_rng.uniform(*ARRIVAL_INTERVAL), Event.ARRIVAL, 0, 1)
    ]
    arrivals = refused = processed = 0

    def start_computer(index: int, request: int, time: float) -> None:
        computer = computers[index]
        computer.busy = True
        heappush(events, (time + computer.service_time, Event.COMPUTER_FINISH, index, request))

    # При равенстве времени сначала завершают работу ЭВМ, затем операторы.
    # К моменту прихода клиента освободившиеся операторы уже доступны.
    while True:
        time, kind, index, request = heappop(events)
        if kind == Event.ARRIVAL:
            arrivals += 1
            heappush(events, (
                time + arrivals_rng.uniform(*ARRIVAL_INTERVAL), Event.ARRIVAL, 0, request + 1,
            ))
            for operator, busy in enumerate(operator_busy):
                if not busy:
                    operator_busy[operator] = True
                    operator_accepted[operator] += 1
                    finish = time + operator_rngs[operator].uniform(*OPERATOR_INTERVALS[operator])
                    heappush(events, (finish, Event.OPERATOR_FINISH, operator, request))
                    break
            else:
                refused += 1
        elif kind == Event.OPERATOR_FINISH:
            operator_busy[index] = False
            route = OPERATOR_ROUTES[index]
            computer = computers[route]
            if not computer.busy:
                start_computer(route, request, time)
            elif computer.capacity is None or len(computer.queue) < computer.capacity:
                computer.queue.append(request)
                computer.peak_queue = max(computer.peak_queue, len(computer.queue))
            else:
                computer.lost += 1
        else:
            computer = computers[index]
            computer.busy = False
            computer.processed += 1
            processed += 1
            if processed == requests:
                break
            if computer.queue:
                start_computer(index, computer.queue.popleft(), time)

    result = Result(
        duration=time,
        arrivals=arrivals,
        refused=refused,
        operator_accepted=tuple(operator_accepted),
        at_operators=sum(operator_busy),
        computers=tuple(computer.result() for computer in computers),
    )
    at_computers = sum(
        computer.processed + computer.in_queue + computer.in_service + computer.lost
        for computer in result.computers
    )
    accepted = sum(operator_accepted)
    if arrivals != refused + accepted or accepted != result.at_operators + at_computers:
        raise RuntimeError("Нарушен баланс запросов")
    return result


def find_capacities(requests: int = 300, seed: int = 42) -> Result:
    """Подбирает и проверяет минимальные ёмкости для одного прогона."""
    reference = simulate(requests, seed)
    first, second = reference.computers
    # До первой потери обе модели совпадают. Если мест меньше максимума
    # неограниченной очереди, первое переполнение изменит ход прогона.
    checked = simulate(requests, seed, (first.peak_queue, second.peak_queue))
    if checked != reference:
        raise RuntimeError("Накопители не прошли проверку на отсутствие потерь")
    return checked
