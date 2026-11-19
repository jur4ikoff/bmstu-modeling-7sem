"""Модель: равномерный источник → FIFO → аппарат Эрланга → выход/возврат."""

from collections import deque
from dataclasses import dataclass, field, replace
import math
import random
from typing import Literal


Method = Literal["event", "step"]
METHOD_NAMES = {"event": "Событийный", "step": "Δt"}
MAX_OPERATIONS = 2_000_000


@dataclass(frozen=True)
class Parameters:
    a: float = 1.0
    b: float = 3.0
    order: int = 3
    rate: float = 3.0
    return_probability: float = 0.2
    duration: float = 1000.0
    capacity: int | None = 10
    dt: float = 0.01
    seed: int = 42

    def validate(self) -> None:
        values = (self.a, self.b, self.rate, self.return_probability,
                  self.duration, self.dt)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Все вещественные параметры должны быть конечными")
        if not 0 < self.a < self.b:
            raise ValueError("Для интервалов генерации требуется 0 < a < b")
        if type(self.order) is not int or self.order < 1:
            raise ValueError("Порядок Эрланга k должен быть положительным целым")
        if self.rate <= 0:
            raise ValueError("Интенсивность Эрланга λ должна быть положительной")
        if not 0 <= self.return_probability <= 1:
            raise ValueError("Процент возврата должен быть от 0 до 100")
        if self.duration <= 0 or self.dt <= 0:
            raise ValueError("Время моделирования и шаг Δt должны быть положительными")
        if self.capacity is not None and (
            type(self.capacity) is not int or self.capacity < 0
        ):
            raise ValueError("Вместимость очереди должна быть целым числом ≥ 0")
        if type(self.seed) is not int:
            raise ValueError("Seed должен быть целым числом")


class Generator:
    """Независимые равномерные интервалы между приходами сообщений."""

    def __init__(self, a: float, b: float, rng: random.Random | None = None) -> None:
        if not math.isfinite(a) or not math.isfinite(b) or not 0 < a < b:
            raise ValueError("Требуются конечные границы 0 < a < b")
        self.a = a
        self.b = b
        self.rng = rng if rng is not None else random.Random()

    def next_interval(self) -> float:
        return self.rng.uniform(self.a, self.b)


@dataclass
class Message:
    number: int
    arrival_time: float
    queued_at: float


class ExecuteMachine:
    """Один аппарат; после завершения возвратом управляет модель."""

    def __init__(
        self, order: int, rate: float, p: float = 0.0,
        rng: random.Random | None = None,
    ) -> None:
        if type(order) is not int or order < 1:
            raise ValueError("Порядок Эрланга k должен быть положительным целым")
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError("Интенсивность λ должна быть конечной и положительной")
        if not 0 <= p <= 1:
            raise ValueError("Вероятность возврата p должна быть в [0, 1]")
        self.order = order
        self.rate = rate
        self.p = p
        self.rng = rng if rng is not None else random.Random()
        self.current_message: Message | None = None
        self.finish_time: float | None = None
        self.started_at = 0.0
        self.started_count = 0
        self.processed_count = 0
        self.total_waiting_time = 0.0
        self.max_waiting_time = 0.0

    @property
    def is_busy(self) -> bool:
        return self.current_message is not None

    def next_interval(self) -> float:
        # Erlang(k, λ) = Gamma(k, scale=1/λ), среднее время k/λ.
        return self.rng.gammavariate(self.order, 1.0 / self.rate)

    def start_processing(self, queue: deque[Message], current_time: float) -> bool:
        if self.is_busy or not queue:
            return False
        if queue[0].queued_at > current_time:
            raise ValueError("Сообщение ещё не поступило в очередь")
        finish_time = future_time(current_time, self.next_interval())
        self.current_message = queue.popleft()
        waiting_time = current_time - self.current_message.queued_at
        self.total_waiting_time += waiting_time
        self.max_waiting_time = max(self.max_waiting_time, waiting_time)
        self.started_count += 1
        self.started_at = current_time
        self.finish_time = finish_time
        return True

    def finish_processing(self, current_time: float) -> Message | None:
        if self.finish_time is None or current_time < self.finish_time:
            return None
        message = self.current_message
        self.current_message = None
        self.finish_time = None
        self.processed_count += 1
        return message


def future_time(current_time: float, interval: float) -> float:
    """Не допускает бесконечного цикла из-за потери точности float."""
    result = current_time + interval
    if not math.isfinite(result) or result <= current_time:
        raise ValueError("Интервал времени слишком мал или велик для вычислений; измените параметры")
    return result


@dataclass
class Result:
    method: Method
    capacity: int | None
    generated: int = 0
    lost_new: int = 0
    lost_return: int = 0
    started: int = 0
    completed: int = 0
    return_attempts: int = 0
    returned: int = 0
    departed: int = 0
    in_queue: int = 0
    in_service: int = 0
    max_queue: int = 0
    average_queue: float = 0.0
    average_wait: float = 0.0
    max_wait: float = 0.0
    average_system_time: float = 0.0
    utilization: float = 0.0
    history: list[tuple[float, int]] = field(default_factory=list)

    @property
    def lost(self) -> int:
        return self.lost_new + self.lost_return


class Simulation:
    def __init__(self, parameters: Parameters, method: Method) -> None:
        parameters.validate()
        if method not in METHOD_NAMES:
            raise ValueError("Неизвестный метод моделирования")
        self.parameters = parameters
        self.method = method
        # Раздельные потоки сохраняют одинаковые приходы в обоих методах,
        # даже если число обслуживаний и возвратов уже различается.
        self.generator = Generator(parameters.a, parameters.b,
                                   random.Random(parameters.seed))
        self.machine = ExecuteMachine(parameters.order, parameters.rate,
                                      parameters.return_probability,
                                      random.Random(parameters.seed + 1))
        self.feedback_rng = random.Random(parameters.seed + 2)
        self.queue: deque[Message] = deque()
        self.result = Result(method, parameters.capacity)
        self.time = 0.0
        self.next_arrival = future_time(0.0, self.generator.next_interval())
        self.queue_area = 0.0
        self.busy_area = 0.0
        self.total_system_time = 0.0
        self.sample_index = 0
        self.operations = 0

    def _count_operation(self) -> None:
        self.operations += 1
        if self.operations > MAX_OPERATIONS:
            raise ValueError("Превышено 2 000 000 операций: уменьшите время моделирования "
                             "или увеличьте интервалы и шаг Δt")

    def _advance(self, time: float) -> None:
        elapsed = time - self.time
        self.queue_area += len(self.queue) * elapsed
        self.busy_area += int(self.machine.is_busy) * elapsed
        # Равномерные отсчёты только для графика; статистика считается
        # интегрированием фактической длины очереди между событиями/шагами.
        while self.sample_index <= 600:
            sample_time = self.parameters.duration * (self.sample_index / 600)
            if sample_time >= time:
                break
            self.result.history.append((sample_time, len(self.queue)))
            self.sample_index += 1
        self.time = time

    def _admit(self, message: Message) -> bool:
        # Свободный аппарат принимает сообщение даже при вместимости 0.
        if not self.machine.is_busy and not self.queue:
            self.queue.append(message)
            self.machine.start_processing(self.queue, self.time)
            return True
        capacity = self.parameters.capacity
        if capacity is not None and len(self.queue) >= capacity:
            return False
        self.queue.append(message)
        self.result.max_queue = max(self.result.max_queue, len(self.queue))
        return True

    def _arrival(self) -> None:
        self._count_operation()
        self.result.generated += 1
        message = Message(self.result.generated, self.next_arrival, self.next_arrival)
        if not self._admit(message):
            self.result.lost_new += 1
        # Следующий приход отсчитывается от предыдущего прихода,
        # независимо от длительности обработки и размера шага.
        self.next_arrival = future_time(self.next_arrival, self.generator.next_interval())

    def _completion(self) -> None:
        self._count_operation()
        message = self.machine.finish_processing(self.time)
        if message is None:
            raise RuntimeError("Нет сообщения для завершения обработки")
        # Возврат сначала пытается занять место в конце очереди.
        # Если очередь полна, возвращённое сообщение теряется.
        if self.feedback_rng.random() < self.machine.p:
            self.result.return_attempts += 1
            message.queued_at = self.time
            if self._admit(message):
                self.result.returned += 1
            else:
                self.result.lost_return += 1
        else:
            self.result.departed += 1
            self.total_system_time += self.time - message.arrival_time
        # Аппарат всегда выбирает голову FIFO, включая случай возврата.
        self.machine.start_processing(self.queue, self.time)

    def _run_event(self) -> None:
        while True:
            finish = self.machine.finish_time
            event_time = min(self.next_arrival, finish if finish is not None else math.inf)
            if event_time > self.parameters.duration:
                break
            self._advance(event_time)
            # При совпадении моментов сначала освобождаем аппарат.
            if finish is not None and finish == event_time:
                self._completion()
            else:
                self._arrival()

    def _run_step(self) -> None:
        tick = 1
        while self.time < self.parameters.duration:
            self._count_operation()
            time = min(tick * self.parameters.dt, self.parameters.duration)
            if time <= self.time:
                raise ValueError("Шаг Δt слишком мал для выбранного времени моделирования")
            self._advance(time)
            finish = self.machine.finish_time
            if finish is not None and finish <= time:
                self._completion()
            # Обрабатываем ВСЕ приходы за шаг, а не только один.
            while self.next_arrival <= time:
                self._arrival()
            tick += 1

    def run(self) -> Result:
        if self.method == "event":
            self._run_event()
        else:
            self._run_step()
        self._advance(self.parameters.duration)
        result = self.result
        result.history.append((self.time, len(self.queue)))
        result.started = self.machine.started_count
        result.completed = self.machine.processed_count
        result.in_queue = len(self.queue)
        result.in_service = int(self.machine.is_busy)
        result.average_queue = self.queue_area / self.time
        result.utilization = self.busy_area / self.time
        result.average_wait = self.machine.total_waiting_time / result.started if result.started else 0.0
        result.max_wait = self.machine.max_waiting_time
        result.average_system_time = self.total_system_time / result.departed if result.departed else 0.0
        # Каждое исходное сообщение находится ровно в одном из состояний.
        if result.generated != (result.lost + result.departed + result.in_queue + result.in_service):
            raise RuntimeError("Нарушен баланс сообщений")
        return result


def simulate(parameters: Parameters, method: Method = "event") -> Result:
    return Simulation(parameters, method).run()


def find_capacity(parameters: Parameters, method: Method = "event") -> Result:
    """Минимальная вместимость без потерь для данных seed, T и метода.

    До первой потери ограниченная и неограниченная модели совпадают.
    Поэтому максимум неограниченной очереди необходим и достаточен.
    Это результат конкретного опыта, а не гарантия для других seed и T.
    """
    reference = simulate(replace(parameters, capacity=None), method)
    checked = simulate(replace(parameters, capacity=reference.max_queue), method)
    if checked.lost:
        raise RuntimeError("Проверка найденной вместимости завершилась с потерями")
    return checked
