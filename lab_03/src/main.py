"""Стационарный режим конечной непрерывной марковской цепи.

Только стандартная библиотека; точные рациональные вычисления.
Запуск: python3 src/main.py; консоль: --cli; примеры: --demo 2/5/10.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path


@dataclass(frozen=True)
class Result:
    probabilities: tuple[Fraction, ...]
    holding_times: tuple[Fraction | None, ...]  # None означает бесконечное время.
    strongly_connected: bool
    closed_class: tuple[int, ...]


def parse_rate(value: object) -> Fraction:
    """Пустая ячейка означает отсутствие перехода; запятая допустима."""
    text = str(value).strip().replace(',', '.')
    if len(text) > 80:
        raise ValueError('Слишком длинная запись интенсивности (максимум 80 знаков).')
    try:
        rate = Fraction(text or '0')
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError(f'Некорректная интенсивность: {value!r}.') from exc
    if rate < 0:
        raise ValueError('Интенсивности не могут быть отрицательными.')
    return rate


def validate_matrix(values: list[list[object]]) -> list[list[Fraction]]:
    n = len(values)
    if not 2 <= n <= 10 or any(len(row) != n for row in values):
        raise ValueError('Требуется квадратная матрица размера от 2 до 10.')
    rates = [[parse_rate(x) for x in row] for row in values]
    # Самопереходы не меняют состояние и не участвуют в расчёте.
    for i in range(n):
        rates[i][i] = Fraction(0)
    return rates


def communication_classes(rates: list[list[Fraction]]) -> list[tuple[int, ...]]:
    """Классы сообщающихся состояний через транзитивное замыкание графа."""
    n = len(rates)
    reach = [[i == j or rates[i][j] > 0 for j in range(n)] for i in range(n)]
    for k in range(n):
        for i in range(n):
            for j in range(n):
                reach[i][j] |= reach[i][k] and reach[k][j]
    unseen = set(range(n))
    classes = []
    while unseen:
        i = min(unseen)
        component = tuple(j for j in sorted(unseen) if reach[i][j] and reach[j][i])
        classes.append(component)
        unseen.difference_update(component)
    return classes


def gauss(a: list[list[Fraction]], b: list[Fraction]) -> list[Fraction]:
    """Метод Гаусса с выбором ведущего элемента, без округления."""
    n = len(b)
    aug = [row[:] + [rhs] for row, rhs in zip(a, b)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(aug[row][col]))
        if aug[pivot][col] == 0:
            raise ValueError('Система не имеет единственного решения.')
        aug[col], aug[pivot] = aug[pivot], aug[col]
        for row in range(col + 1, n):
            factor = aug[row][col] / aug[col][col]
            for j in range(col, n + 1):
                aug[row][j] -= factor * aug[col][j]
    x = [Fraction(0) for _ in range(n)]
    for row in range(n - 1, -1, -1):
        x[row] = (aug[row][-1] - sum(aug[row][j] * x[j] for j in range(row + 1, n))) / aug[row][row]
    return x


def solve(values: list[list[object]]) -> Result:
    rates = validate_matrix(values)
    n = len(rates)
    classes = communication_classes(rates)
    closed = [c for c in classes if all(rates[i][j] == 0 for i in c for j in range(n) if j not in c)]
    if len(closed) != 1:
        raise ValueError(
            f'Граф не сильно связный; замкнутых классов: {len(closed)}. '
            'Единого предельного распределения нет: результат зависит от начального '
            'состояния или распределения. Задайте другую матрицу.'
        )
    q = [row[:] for row in rates]
    for i in range(n):
        q[i][i] = -sum(rates[i])
    a = [[q[j][i] for j in range(n)] for i in range(n)]
    a[-1] = [Fraction(1) for _ in range(n)]
    p = gauss(a, [Fraction(0)] * (n - 1) + [Fraction(1)])
    # Проверяются все исходные уравнения, включая заменённое нормировкой.
    if sum(p) != 1 or any(x < 0 for x in p):
        raise ArithmeticError('Нарушены условия вероятностного распределения.')
    if any(sum(p[j] * q[j][i] for j in range(n)) != 0 for i in range(n)):
        raise ArithmeticError('Не выполнены уравнения стационарного баланса.')
    holding_times = tuple(Fraction(1) / sum(row) if sum(row) else None for row in rates)
    return Result(tuple(p), holding_times, len(classes) == 1, closed[0])


def example(n: int) -> list[list[int]]:
    rates = [[0] * n for _ in range(n)]
    if n == 2:
        rates[0][1], rates[1][0] = 2, 3
    elif n == 5:
        # Процесс рождения и гибели: lambda_i = 2, mu_i = i (нумерация с 0).
        for i in range(n - 1):
            rates[i][i + 1] = 2
            rates[i + 1][i] = i + 1
    elif n == 10:
        # Направленный цикл с интенсивностями 1,...,10.
        for i in range(n):
            rates[i][(i + 1) % n] = i + 1
    else:
        raise ValueError('Доступны примеры для 2, 5 и 10 состояний.')
    return rates


def decimal(value: Fraction | None) -> str:
    return '∞' if value is None else f'{float(value):.3f}'


def exact_time(value: Fraction | None) -> str:
    return '∞' if value is None else str(value)


def print_result(result: Result) -> None:
    if not result.strongly_connected:
        print('Предупреждение: граф не сильно связный. Единственный замкнутый класс: '
              + ', '.join(f'S{i + 1}' for i in result.closed_class))
    print('\nСостояние | Вероятность p_i | Среднее время t_i | Точное время')
    for i, (p, time) in enumerate(zip(result.probabilities, result.holding_times), 1):
        print(f'S{i:<8} | {decimal(p):>15} | {decimal(time):>17} | {exact_time(time)}')
    # print('Сумма вероятностей = 1; стационарный баланс проверен точно.')
    # print('t_i = 1 / Σ(j ≠ i) λ_ij — среднее время одного пребывания в состоянии.')
    # print('Время измеряется в единицах, обратных единицам интенсивности; без выходов t_i = ∞.')


def export_examples(path: Path) -> None:
    records = []
    for n in (2, 5, 10):
        rates = example(n)
        result = solve(rates)
        records.append({'n': n, 'rates': rates, 'probabilities': [str(p) for p in result.probabilities],
                        'decimals': [decimal(p) for p in result.probabilities],
                        'holding_times': [exact_time(t) for t in result.holding_times],
                        'holding_time_decimals': [decimal(t) for t in result.holding_times]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def cli() -> None:
    n = int(input('Количество состояний (2–10): '))
    if not 2 <= n <= 10:
        raise ValueError('Количество состояний должно быть от 2 до 10.')
    rates = [['0'] * n for _ in range(n)]
    print('Введите только ненулевые переходы: откуда куда интенсивность.')
    print('Например: 1 2 0.5. Нумерация с 1; пустая строка завершает ввод.')
    print('Диагональные элементы можно вводить; они не учитываются в расчёте.')
    while line := input('Переход: ').strip():
        parts = line.split()
        if len(parts) != 3:
            print('Нужно три значения: откуда куда интенсивность.')
            continue
        try:
            i, j = int(parts[0]) - 1, int(parts[1]) - 1
            if not (0 <= i < n and 0 <= j < n):
                raise ValueError('Номера состояний должны быть в заданном диапазоне.')
            rates[i][j] = str(parse_rate(parts[2]))
        except ValueError as exc:
            print(f'Ошибка: {exc}')
    print_result(solve(rates))


def gui() -> None:
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title('Лабораторная работа № 3 — Марковские процессы')
    root.minsize(880, 700)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(4, weight=1)
    controls = ttk.Frame(root, padding=10)
    controls.grid(row=0, column=0, sticky='ew')
    ttk.Label(controls, text='Количество состояний:').pack(side='left')
    size = tk.StringVar(value='2')
    ttk.Spinbox(controls, from_=2, to=10, width=4, textvariable=size).pack(side='left', padx=8)
    matrix_frame = ttk.Frame(root, padding=10)
    matrix_frame.grid(row=2, column=0)
    entries: list[list[ttk.Entry]] = []
    status = tk.StringVar()
    output = ttk.Treeview(root, columns=('state', 'p', 'time', 'exact'), show='headings', height=10)
    for name, title, width in [('state', 'Состояние', 95), ('p', 'Вероятность p_i', 170),
                               ('time', 'Среднее время t_i', 170)]: # ('exact', 'Точное время', 220)
        output.heading(name, text=title)
        output.column(name, width=width, anchor='center')
    output.grid(row=4, column=0, padx=10, pady=8, sticky='nsew')
    ttk.Label(root, textvariable=status, wraplength=850, padding=10).grid(row=5, column=0, sticky='w')

    def clear_result(*_args: object) -> None:
        output.delete(*output.get_children())
        status.set('Введите интенсивности и нажмите «Рассчитать».')

    def create_matrix(data: list[list[int]] | None = None) -> None:
        try:
            n = int(size.get())
            if not 2 <= n <= 10:
                raise ValueError
        except ValueError:
            messagebox.showerror('Ошибка', 'Введите целое число от 2 до 10.')
            return
        for widget in matrix_frame.winfo_children():
            widget.destroy()
        entries.clear()
        ttk.Label(matrix_frame, text='из \\ в').grid(row=0, column=0)
        for i in range(n):
            ttk.Label(matrix_frame, text=f'S{i + 1}').grid(row=0, column=i + 1)
            ttk.Label(matrix_frame, text=f'S{i + 1}').grid(row=i + 1, column=0, padx=5)
            row = []
            for j in range(n):
                cell = ttk.Entry(matrix_frame, width=7, justify='center')
                cell.grid(row=i + 1, column=j + 1, padx=2, pady=2)
                if data and data[i][j]:
                    cell.insert(0, str(data[i][j]))
                cell.bind('<KeyRelease>', clear_result)
                row.append(cell)
            entries.append(row)
        clear_result()

    def calculate() -> None:
        clear_result()
        try:
            result = solve([[cell.get() for cell in row] for row in entries])
        except (ValueError, ArithmeticError) as exc:
            messagebox.showerror('Расчёт невозможен', str(exc))
            return
        for i, (p, time) in enumerate(zip(result.probabilities, result.holding_times), 1):
            output.insert('', 'end', values=(f'S{i}', decimal(p), decimal(time))) # exact_time(time)
        # text = ('Сумма p_i равна 1. Баланс проверен точно. '
        #         't_i = 1 / Σ(j ≠ i) λ_ij — среднее время одного пребывания. '
        #         'При интенсивностях в 1/с время получается в секундах. Без выходов t_i = ∞.')
        text = ''
        if not result.strongly_connected:
            text = 'Предупреждение: граф не сильно связный, замкнутый класс единственный. ' + text
        status.set(text)

    def load_example(n: int) -> None:
        size.set(str(n))
        create_matrix(example(n))
        calculate()

    ttk.Button(controls, text='Создать матрицу', command=create_matrix).pack(side='left', padx=5)
    for n in (2, 5, 10):
        ttk.Button(controls, text=f'Пример {n}', command=lambda n=n: load_example(n)).pack(side='left', padx=4)
    ttk.Label(root, padding=5, text='λ_ij: строка — откуда, столбец — куда. Пустая ячейка = 0. '
              'Диагональ не учитывается. Ввод: 0.5, 0,5, 1/2.').grid(row=1, column=0)
    ttk.Button(root, text='Рассчитать', command=calculate).grid(row=3, column=0, pady=5)
    create_matrix()
    root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--cli', action='store_true', help='консольный ввод ненулевых переходов')
    mode.add_argument('--demo', type=int, choices=(2, 5, 10), help='вывести готовый пример')
    mode.add_argument('--export-examples', type=Path, help='сохранить расчёты для отчёта в JSON')
    args = parser.parse_args()
    try:
        if args.cli:
            cli()
        elif args.demo:
            print_result(solve(example(args.demo)))
        elif args.export_examples:
            export_examples(args.export_examples)
        else:
            gui()
    except (ValueError, ArithmeticError, EOFError) as exc:
        parser.exit(1, f'Ошибка: {exc}\n')
    except KeyboardInterrupt:
        parser.exit(130, '\nВвод отменён.\n')


if __name__ == '__main__':
    main()
