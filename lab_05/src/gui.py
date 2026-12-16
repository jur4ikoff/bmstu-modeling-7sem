"""Графический интерфейс лабораторной работы №5."""

from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import font, ttk

from simulation import Result, find_capacities


class Application:
    def __init__(self, root: tk.Tk, requests: int, seed: int) -> None:
        self.root = root
        self.messages: Queue[Result | Exception] = Queue()
        self.requests = tk.StringVar(value=str(requests))
        self.seed = tk.StringVar(value=str(seed))
        self.status = tk.StringVar()
        self.run_details = tk.StringVar(value="Ожидается первый расчёт")
        self.metrics = [tk.StringVar(value="—") for _ in range(4)]

        root.title("Лабораторная работа №5 — Информационный центр")
        root.columnconfigure(0, weight=1)
        self.configure_styles()

        page = ttk.Frame(root, padding=20)
        page.grid(sticky="nsew")
        page.columnconfigure(0, weight=1)
        ttk.Label(page, text="Модель информационного центра", style="LabTitle.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 14),
        )

        controls = ttk.LabelFrame(page, text="Параметры прогона", padding=12)
        controls.grid(row=1, column=0, sticky="ew")
        controls.columnconfigure(4, weight=1)
        self.requests_entry = self.add_field(controls, 0, "Число обработок на ЭВМ", self.requests)
        self.seed_entry = self.add_field(controls, 2, "Начальное значение (seed)", self.seed)
        self.run_button = ttk.Button(controls, text="Моделировать", command=self.start)
        self.run_button.grid(row=0, column=4, sticky="e")
        self.progress = ttk.Progressbar(controls, mode="indeterminate", length=90)
        self.progress.grid(row=1, column=4, sticky="e", pady=(8, 0))
        controls.rowconfigure(1, minsize=self.progress.winfo_reqheight() + 8)
        self.progress.grid_remove()

        summary = ttk.LabelFrame(page, text="Результаты прогона", padding=12)
        summary.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        ttk.Label(summary, textvariable=self.run_details).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 8),
        )
        for column, (title, value) in enumerate(zip(
            ("Поступило запросов", "Отказано", "Вероятность отказа", "Модельное время"),
            self.metrics,
            strict=True,
        )):
            summary.columnconfigure(column, weight=1, uniform="metrics")
            ttk.Label(summary, textvariable=value, style="LabMetric.TLabel").grid(
                row=1, column=column, sticky="w",
            )
            ttk.Label(summary, text=title).grid(row=2, column=column, sticky="w")

        self.operators = self.add_table(page, 3, "Операторы", (
            ("Оператор", 120), ("Принято запросов", 185),
        ), height=3)
        self.computers = self.add_table(page, 4, "ЭВМ и накопители", (
            ("ЭВМ", 65), ("Обработано", 105), ("В обработке", 105),
            ("В очереди", 90), ("Мин. ёмкость", 115), ("Потеряно", 80),
        ), height=2)
        ttk.Label(page, textvariable=self.status).grid(
            row=5, column=0, sticky="w", pady=(10, 0),
        )

        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
        self.requests_entry.focus_set()
        root.bind("<Return>", self.on_return)

    def configure_styles(self) -> None:
        style = ttk.Style(self.root)
        default = font.nametofont("TkDefaultFont")
        self.title_font = default.copy()
        self.title_font.configure(size=default.cget("size") + 7, weight="bold")
        self.metric_font = default.copy()
        self.metric_font.configure(size=default.cget("size") + 4, weight="bold")
        style.configure("LabTitle.TLabel", font=self.title_font)
        style.configure("LabMetric.TLabel", font=self.metric_font)
        style.configure("Lab.Treeview", rowheight=27)

    @staticmethod
    def add_field(parent, column: int, label: str, value: tk.StringVar) -> ttk.Entry:
        ttk.Label(parent, text=label).grid(row=0, column=column, sticky="w", padx=(0, 6))
        entry = ttk.Entry(parent, textvariable=value, width=9)
        entry.grid(row=0, column=column + 1, sticky="w", padx=(0, 14))
        return entry

    @staticmethod
    def add_table(parent, row: int, title: str, columns: tuple, height: int) -> ttk.Treeview:
        frame = ttk.LabelFrame(parent, text=title, padding=8)
        frame.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        keys = tuple(str(index) for index in range(len(columns)))
        table = ttk.Treeview(frame, columns=keys, show="headings", height=height,
                             selectmode="none", style="Lab.Treeview")
        for key, (heading, width) in zip(keys, columns, strict=True):
            table.heading(key, text=heading)
            table.column(key, width=width, minwidth=width, anchor="center")
        table.pack(fill="x")
        return table

    def on_return(self, _event) -> None:
        self.run_button.invoke()

    def start(self) -> None:
        try:
            requests = int(self.requests.get())
            if requests < 1:
                raise ValueError
        except ValueError:
            self.status.set("Введите положительное целое число обработок.")
            self.requests_entry.focus_set()
            return
        try:
            seed = int(self.seed.get())
        except ValueError:
            self.status.set("Введите целое начальное значение (seed).")
            self.seed_entry.focus_set()
            return

        self.run_button.state(["disabled"])
        self.progress.grid()
        self.progress.start()
        self.status.set("Выполняется моделирование и проверка ёмкостей…")
        Thread(target=self.calculate, args=(requests, seed), daemon=True).start()
        self.root.after(50, self.poll, seed)

    def calculate(self, requests: int, seed: int) -> None:
        try:
            self.messages.put(find_capacities(requests, seed))
        except Exception as error:
            self.messages.put(error)

    def poll(self, seed: int) -> None:
        try:
            result = self.messages.get_nowait()
        except Empty:
            self.root.after(50, self.poll, seed)
            return
        self.progress.stop()
        self.progress.grid_remove()
        self.run_button.state(["!disabled"])
        if isinstance(result, Exception):
            self.status.set(f"Ошибка расчёта — {result}")
            return
        self.show_results(result, seed)

    def show_results(self, result: Result, seed: int) -> None:
        self.run_details.set(f"Обработано на ЭВМ — {result.processed}   ·   Seed — {seed}")
        for variable, value in zip(self.metrics, (
            str(result.arrivals), str(result.refused),
            f"{100 * result.refusal_probability:.2f} %".replace(".", ","),
            f"{result.duration:.2f} мин".replace(".", ","),
        ), strict=True):
            variable.set(value)
        self.operators.delete(*self.operators.get_children())
        for index, accepted in enumerate(result.operator_accepted, 1):
            self.operators.insert("", "end", values=(index, accepted))
        self.computers.delete(*self.computers.get_children())
        for index, computer in enumerate(result.computers, 1):
            self.computers.insert("", "end", values=(
                index, computer.processed, computer.in_service, computer.in_queue,
                computer.peak_queue, computer.lost,
            ))
        self.status.set(f"Проверочный прогон завершён без потерь в накопителях. "
                        f"У операторов осталось запросов — {result.at_operators}.")
