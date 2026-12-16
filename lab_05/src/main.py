"""Лабораторная работа №5. Моделирование информационного центра."""


def main() -> None:
    try:
        import tkinter as tk
    except ImportError:
        raise SystemExit("Для графического окна нужен Python с Tkinter") from None

    from gui import Application

    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"Не удалось открыть графическое окно: {error}") from None

    Application(root, requests=300, seed=42)
    root.mainloop()


if __name__ == "__main__":
    main()
