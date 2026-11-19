"""ЛР4: запуск GUI — python3 lab_04/src/main.py; консоль — --cli."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from queue import Empty, Queue
import random
import threading

from simulation import (
    METHOD_NAMES, Parameters, Result,
    find_capacity, simulate,
)


METRICS = [
    ("Вместимость очереди", "capacity", "capacity"),
    ("Сгенерировано сообщений", "generated", "int"),
    ("Потеряно новых", "lost_new", "int"),
    ("Потеряно при возврате", "lost_return", "int"),
    ("Начато обслуживаний", "started", "int"),
    ("Завершено обслуживаний", "completed", "int"),
    ("Попыток возврата", "return_attempts", "int"),
    ("Возвращено в очередь/аппарат", "returned", "int"),
    ("Вышло из системы", "departed", "int"),
    ("Осталось в очереди", "in_queue", "int"),
    ("Осталось в аппарате", "in_service", "int"),
    ("Максимальная длина очереди", "max_queue", "int"),
    ("Средняя длина очереди", "average_queue", "float"),
    ("Среднее ожидание за обслуживание", "average_wait", "float"),
    ("Максимальное ожидание", "max_wait", "float"),
    ("Среднее время в системе для вышедших", "average_system_time", "float"),
    ("Загрузка аппарата", "utilization", "percent"),
]


def format_value(value: object, kind: str) -> str:
    if value is None:
        return "неограниченная"
    if kind == "percent":
        return f"{value * 100:.2f} %"
    if kind == "float":
        return f"{value:.5f}"
    return str(value)


def experiment(parameters: Parameters, methods: tuple[str, ...], search: bool) -> list[Result]:
    runner = find_capacity if search else simulate
    return [runner(parameters, method) for method in methods]


def export_data(parameters: Parameters, results: list[Result], search: bool) -> dict:
    return {
        "parameters": asdict(parameters),
        "capacity_search": search,
        "results": [dict(asdict(result), lost=result.lost) for result in results],
    }


class Application:
    def __init__(self, root) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.root = root
        self.results: list[Result] = []
        self.last_parameters: Parameters | None = None
        self.last_search = False
        self.messages: Queue = Queue()
        self.running = False
        root.title("Лабораторная работа №4 — система массового обслуживания")
        root.geometry("1130x900")
        root.minsize(960, 760)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)

        controls = ttk.LabelFrame(root, text="Параметры модели", padding=12)
        controls.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        self.fields = {}
        definitions = [
            ("a", "Минимальный интервал a", "1"),
            ("b", "Максимальный интервал b", "3"),
            ("capacity", "Вместимость очереди L", "10"),
            ("rate", "Интенсивность Эрланга λ", "3"),
            ("return_percent", "Возврат, %", "20"),
            ("duration", "Время моделирования T", "1000"),
            ("order", "Порядок Эрланга k", "3"),
            ("dt", "Шаг Δt", "0.01"),
        ]
        for index, (key, label, value) in enumerate(definitions):
            row, group = divmod(index, 3)
            column = group * 2
            ttk.Label(controls, text=label).grid(row=row, column=column, sticky="w", pady=4)
            variable = tk.StringVar(value=value)
            self.fields[key] = variable
            ttk.Entry(controls, textvariable=variable, width=13).grid(
                row=row, column=column + 1, sticky="ew", padx=(8, 22), pady=4)
        for column in (1, 3, 5):
            controls.columnconfigure(column, weight=1)

        self.method = tk.StringVar(value="Оба метода")
        ttk.Label(controls, text="Метод").grid(row=2, column=4, sticky="w", pady=4)
        ttk.Combobox(controls, textvariable=self.method, state="readonly", width=20,
                     values=("Оба метода", "Событийный", "Δt")).grid(
            row=2, column=5, sticky="ew", padx=(8, 22), pady=4)

        actions = ttk.Frame(root, padding=(12, 4))
        actions.grid(row=1, column=0, sticky="ew")
        self.run_button = ttk.Button(actions, text="Моделировать", command=lambda: self.start(False))
        self.run_button.pack(side="left")
        self.search_button = ttk.Button(actions, text="Подобрать L без потерь", command=lambda: self.start(True))
        self.search_button.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=140)
        self.progress.pack(side="right")

        output = ttk.Frame(root, padding=(12, 6))
        output.grid(row=2, column=0, sticky="nsew")
        output.columnconfigure(0, weight=1)
        output.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(output, columns=("metric", "event", "step"), show="headings", height=17)
        for name, title, width in (("metric", "Показатель", 440), ("event", "Событийный", 230),
                                   ("step", "Δt", 230)):
            self.table.heading(name, text=title)
            self.table.column(name, width=width, anchor="w" if name == "metric" else "center")
        self.table.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(output, orient="vertical", command=self.table.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scrollbar.set)
        ttk.Label(output, text="Результаты моделирования", anchor="center").grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        self.canvas = tk.Canvas(root, height=225, background="white", highlightthickness=1,
                                highlightbackground="#c8cdd4")
        self.canvas.grid(row=3, column=0, sticky="ew", padx=12, pady=6)
        self.canvas.bind("<Configure>", lambda _event: self.draw_history())
        self.status = tk.StringVar(value="Задайте параметры и запустите модель.")
        ttk.Label(root, textvariable=self.status, wraplength=1080, padding=(12, 5)).grid(
            row=4, column=0, sticky="ew")
        ttk.Label(root, text="Подбор L относится к текущему случайному опыту и времени T. "
                  "Среднее ожидание — по начатым обслуживаниям, включая повторные.\n"
                  "В методе Δt события обнаруживаются на границе шага; уменьшайте Δt для сравнения. "
                  "Сообщения, оставшиеся к T, не дообрабатываются.",
                  wraplength=1080, padding=(12, 4, 12, 12)).grid(row=5, column=0, sticky="ew")
        self.root.after(100, self.poll)

    def read_parameters(self) -> Parameters:
        def number(key):
            return float(self.fields[key].get().strip().replace(",", "."))

        try:
            parameters = Parameters(
                a=number("a"), b=number("b"), order=int(self.fields["order"].get()),
                rate=number("rate"), return_probability=number("return_percent") / 100,
                duration=number("duration"), dt=number("dt"),
                capacity=int(self.fields["capacity"].get()),
                seed=random.SystemRandom().randrange(2**64),
            )
        except ValueError as error:
            raise ValueError("Проверьте числа: k и L — целые; десятичный разделитель — точка или запятая") from error
        parameters.validate()
        return parameters

    def start(self, search: bool) -> None:
        from tkinter import messagebox

        if self.running:
            return
        try:
            parameters = self.read_parameters()
        except ValueError as error:
            messagebox.showerror("Некорректные параметры", str(error), parent=self.root)
            return
        methods = {"Оба метода": ("event", "step"), "Событийный": ("event",), "Δt": ("step",)}[self.method.get()]
        self.running = True
        for button in (self.run_button, self.search_button):
            button.configure(state="disabled")
        self.progress.start(12)
        self.status.set("Подбор вместимости и проверка отсутствия потерь…" if search else "Моделирование…")

        def worker():
            try:
                results = experiment(parameters, methods, search)
                self.messages.put(("ok", (parameters, results, search)))
            except Exception as error:
                self.messages.put(("error", str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self) -> None:
        from tkinter import messagebox

        try:
            kind, payload = self.messages.get_nowait()
        except Empty:
            pass
        else:
            self.running = False
            self.progress.stop()
            for button in (self.run_button, self.search_button):
                button.configure(state="normal")
            if kind == "error":
                self.status.set("Расчёт не завершён. Проверьте параметры.")
                messagebox.showerror("Ошибка моделирования", payload, parent=self.root)
            else:
                self.last_parameters, self.results, self.last_search = payload
                self.show_results()
        self.root.after(100, self.poll)

    def show_results(self) -> None:
        self.table.delete(*self.table.get_children())
        by_method = {result.method: result for result in self.results}
        for label, attribute, kind in METRICS:
            values = [label]
            for method in ("event", "step"):
                result = by_method.get(method)
                values.append(format_value(getattr(result, attribute), kind) if result else "—")
            self.table.insert("", "end", values=values)
        if self.last_search:
            capacities = "; ".join(f"{METHOD_NAMES[r.method]}: L = {r.capacity}" for r in self.results)
            self.status.set(f"Минимальная вместимость для этого опыта: {capacities}. "
                            "Проверочный прогон: потерь нет.")
        else:
            losses = "; ".join(f"{METHOD_NAMES[r.method]}: потеряно {r.lost}" for r in self.results)
            self.status.set(f"Расчёт завершён. {losses}.")
        self.draw_history()

    def draw_history(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 100:
            return
        canvas.create_text(width / 2, height - 12, text="Длина очереди во времени",
                           font=("Arial", 11, "bold"), fill="#303030")
        if not self.results:
            return
        left, right, top, bottom = 60, width - 25, 16, height - 78
        maximum = max(1, *(result.max_queue for result in self.results))
        duration = self.last_parameters.duration
        for index in range(5):
            x = left + (right - left) * index / 4
            y = bottom - (bottom - top) * index / 4
            canvas.create_line(left, y, right, y, fill="#edf0f4")
            canvas.create_text(left - 9, y, text=f"{maximum * index / 4:.1f}", anchor="e", fill="#303030")
            canvas.create_text(x, bottom + 14, text=f"{duration * index / 4:.3g}", fill="#303030")
        canvas.create_line(left, top, left, bottom, right, bottom, fill="#596575")
        colors = {"event": "#2166b1", "step": "#d46b15"}
        for index, result in enumerate(self.results):
            points = []
            previous_y = None
            for time, length in result.history:
                x = left + (right - left) * time / duration
                y = bottom - (bottom - top) * length / maximum
                if previous_y is not None:
                    points.extend((x, previous_y))
                points.extend((x, y))
                previous_y = y
            if len(points) >= 4:
                canvas.create_line(*points, fill=colors[result.method], width=2)
            legend_x = width / 2 + (index - (len(self.results) - 1) / 2) * 160
            canvas.create_text(legend_x, height - 39, text=METHOD_NAMES[result.method],
                               fill=colors[result.method])

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", action="store_true", help="консольный запуск без GUI")
    parser.add_argument("--method", choices=("both", "event", "step"), default="both")
    parser.add_argument("--a", type=float, default=1.0)
    parser.add_argument("--b", type=float, default=3.0)
    parser.add_argument("--order", type=int, default=3)
    parser.add_argument("--rate", type=float, default=3.0)
    parser.add_argument("--return-percent", type=float, default=20.0)
    parser.add_argument("--duration", type=float, default=1000.0)
    parser.add_argument("--capacity", type=int, default=10)
    parser.add_argument("--unlimited", action="store_true")
    parser.add_argument("--dt", type=float, default=0.01)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--find-capacity", action="store_true")
    parser.add_argument("--output", type=Path, help="сохранить JSON при консольном запуске")
    args = parser.parse_args()
    if not args.cli:
        import tkinter as tk
        root = tk.Tk()
        Application(root)
        root.mainloop()
        return
    parameters = Parameters(
        a=args.a, b=args.b, order=args.order, rate=args.rate,
        return_probability=args.return_percent / 100, duration=args.duration,
        capacity=None if args.unlimited else args.capacity, dt=args.dt, seed=args.seed,
    )
    methods = ("event", "step") if args.method == "both" else (args.method,)
    try:
        results = experiment(parameters, methods, args.find_capacity)
        if args.find_capacity:
            print("Минимальная вместимость без потерь для заданных T, seed и метода:")
        print(f"{'Показатель':43}" + "".join(f"{METHOD_NAMES[r.method]:>20}" for r in results))
        for label, attribute, kind in METRICS:
            print(f"{label:43}" + "".join(f"{format_value(getattr(r, attribute), kind):>20}" for r in results))
        if args.output:
            args.output.write_text(json.dumps(export_data(parameters, results, args.find_capacity),
                                              ensure_ascii=False, indent=2), encoding="utf-8")
    except (ValueError, OSError, OverflowError) as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
