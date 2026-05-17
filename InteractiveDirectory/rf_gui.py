# -*- coding: utf-8 -*-
"""
GUI-модуль для интеграции расчётов в справочник
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sys
from pathlib import Path
import logging

# Добавляем путь к модулю расчётов
sys.path.insert(0, str(Path(__file__).parent))

try:
    from core.rf_calculations import (
        MaterialDatabase, MicrostripLine, CoaxialLine, 
        StripLine, LCCalculator, QuarterWaveTransformer
    )
    from services.material_service import (
        load_material_database,
        load_materials_json,
        save_materials_json,
        export_materials_csv,
        import_materials_csv,
    )
    from resource_manager import materials_json_path
    from services.report_service import write_html_report, write_text_report
    from services.input_helpers import parse_positive_float, require_range
except ImportError as e:
    logging.getLogger(__name__).exception("Ошибка импорта: %s", e)
    MaterialDatabase = None
    MicrostripLine = CoaxialLine = StripLine = LCCalculator = QuarterWaveTransformer = None  # type: ignore[misc, assignment]
    load_material_database = None  # type: ignore[misc, assignment]
    load_materials_json = save_materials_json = None  # type: ignore[misc, assignment]
    export_materials_csv = import_materials_csv = None  # type: ignore[misc, assignment]
    materials_json_path = None  # type: ignore[misc, assignment]
    write_html_report = write_text_report = None  # type: ignore[misc, assignment]
    parse_positive_float = None  # type: ignore[misc, assignment]
    require_range = None  # type: ignore[misc, assignment]

logger = logging.getLogger(__name__)

# --- Небольшие константы для читаемости ---
# В UI пользователь вводит "удобные" единицы (мм, мкм, ГГц, МГц и т.п.),
# а формулы в ядре расчётов ожидают согласованные величины (обычно: длины в мм,
# частоты в Гц). Чтобы не путаться, выносим коэффициенты перевода в константы.
MM_PER_UM = 1.0 / 1000.0
HZ_PER_MHZ = 1_000_000.0
HZ_PER_GHZ = 1_000_000_000.0


def _classify_dielectric(name: str, description: str) -> str:
    """Грубая классификация диэлектриков для более удобного чтения справочника."""
    text = f"{name} {description}".lower()
    if any(k in text for k in ("rogers", "taconic", "isola", "megtron", "arlon", "fr-4", "laminat")):
        return "PCB/СВЧ ламинаты"
    if any(k in text for k in ("керами", "al2o3", "aln", "beo", "ситал", "стеатит", "sapphire", "сапфир")):
        return "Керамика и подложки"
    if any(k in text for k in ("кварц", "silica", "стекл", "fused")):
        return "Стекло и кварц"
    if any(k in text for k in ("gaas", "gan", "si", "кремний", "карбид")):
        return "Полупроводниковые подложки"
    if any(k in text for k in ("ptfe", "poly", "lcp", "поли", "тефлон", "эпоксид")):
        return "Полимеры и композиты"
    if any(k in text for k in ("воздух", "vacuum", "вакуум")):
        return "Эталонные среды"
    return "Прочее"


def _classify_conductor(name: str, description: str) -> str:
    """Классификация проводников для группировки в интерфейсе."""
    text = f"{name} {description}".lower()
    if any(k in text for k in ("фольга", "copper", "медь", "ofhc", "посереб", "позолоч")):
        return "Медь и покрытия"
    if any(k in text for k in ("сереб", "золот", "никел", "олов", "припой")):
        return "Покрытия и припои"
    if any(k in text for k in ("латун", "бронз", "бериллиевая")):
        return "Конструкционные сплавы"
    if any(k in text for k in ("нихром", "графит", "вольфрам", "молибден")):
        return "Специальные материалы"
    return "Прочее"


def _ensure_treeview_theme(colors: dict[str, str]) -> None:
    """Единый стиль таблиц под GitHub Dark-палитру приложения."""
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "Rf.Treeview",
        background=colors["content_bg"],
        fieldbackground=colors["content_bg"],
        foreground=colors["text_primary"],
        bordercolor=colors["content_bg"],
        lightcolor=colors["content_bg"],
        darkcolor=colors["content_bg"],
        borderwidth=0,
        relief="flat",
        rowheight=24,
        font=("Segoe UI", 10),
    )
    style.map(
        "Rf.Treeview",
        background=[("selected", colors["accent"])],
        foreground=[("selected", colors["text_primary"])],
    )
    style.configure(
        "Rf.Treeview.Heading",
        background=colors["sidebar_bg"],
        foreground=colors["text_primary"],
        borderwidth=0,
        relief="flat",
        font=("Segoe UI", 10, "bold"),
    )
    style.map(
        "Rf.Treeview.Heading",
        background=[("active", colors["btn_hover"])],
    )

    style.configure(
        "Rf.Vertical.TScrollbar",
        background=colors["scroll_thumb"],
        troughcolor=colors["scroll_trough"],
        bordercolor=colors["scroll_trough"],
        lightcolor=colors["scroll_trough"],
        darkcolor=colors["scroll_trough"],
        arrowcolor=colors["text_secondary"],
        relief="flat",
        borderwidth=0,
        arrowsize=12,
    )
    style.map(
        "Rf.Vertical.TScrollbar",
        background=[("active", colors["scroll_thumb_hover"])],
    )
    style.configure(
        "Rf.Horizontal.TScrollbar",
        background=colors["scroll_thumb"],
        troughcolor=colors["scroll_trough"],
        bordercolor=colors["scroll_trough"],
        lightcolor=colors["scroll_trough"],
        darkcolor=colors["scroll_trough"],
        arrowcolor=colors["text_secondary"],
        relief="flat",
        borderwidth=0,
        arrowsize=12,
    )
    style.map(
        "Rf.Horizontal.TScrollbar",
        background=[("active", colors["scroll_thumb_hover"])],
    )


def _create_themed_scrollbar(parent, orient: str, command, colors: dict[str, str]) -> ttk.Scrollbar:
    """Скроллбар таблицы в той же палитре, что и скролл в окне раздела."""
    style_name = "Rf.Vertical.TScrollbar" if orient == "vertical" else "Rf.Horizontal.TScrollbar"
    return ttk.Scrollbar(
        parent,
        orient=orient,
        command=command,
        style=style_name,
    )


def _db_and_default_materials():
    """
    Берём базу материалов и выбираем "разумные" значения по умолчанию.

    Идея: калькуляторы должны запускаться "из коробки" даже если пользователь
    не менял материалы. Поэтому ищем FR-4 и медь, а если их нет — берём первый
    доступный материал из базы.
    """
    if not load_material_database or not materials_json_path:
        raise RuntimeError("Модули данных не загружены")
    path = materials_json_path()
    db = load_material_database(path)
    diel = db.get_dielectric("FR-4")
    cond = db.get_conductor("Медь (Cu)")
    if diel is None and db.list_dielectrics():
        diel = db.get_dielectric(db.list_dielectrics()[0])
    if cond is None and db.list_conductors():
        cond = db.get_conductor(db.list_conductors()[0])
    return db, diel, cond


def _export_calc_report_txt(title: str, input_lines: list[str], output_lines: list[str]) -> None:
    """
    Экспорт отчёта в TXT.

    В отчёт кладём:
    - исходные данные (то, что вводил пользователь, вместе с единицами)
    - результаты расчёта
    """
    report_path = filedialog.asksaveasfilename(
        title="Сохранить отчёт (TXT)",
        defaultextension=".txt",
        filetypes=[("Текст", "*.txt"), ("Все файлы", "*.*")],
    )
    if not report_path:
        return
    write_text_report(Path(report_path), title, input_lines, output_lines)
    messagebox.showinfo("Экспорт отчёта", f"Отчёт сохранён:\n{report_path}")


def _export_calc_report_html(
    title: str, input_lines: list[str], output_lines: list[str], image_png: bytes | None = None
) -> None:
    """
    Экспорт отчёта в HTML (удобно отправлять/печатать).

    Параметр image_png оставлен "на будущее": если появятся графики,
    их можно будет вложить в HTML-отчёт.
    """
    report_path = filedialog.asksaveasfilename(
        title="Сохранить отчёт (HTML)",
        defaultextension=".html",
        filetypes=[("HTML", "*.html"), ("Все файлы", "*.*")],
    )
    if not report_path:
        return
    write_html_report(Path(report_path), title, input_lines, output_lines, image_png)
    messagebox.showinfo("Экспорт отчёта", f"HTML сохранён:\n{report_path}")


def create_materials_content(parent, colors):
    """Создаёт содержимое раздела Материалы."""
    if not MaterialDatabase:
        tk.Label(parent, text="Модуль расчётов не загружен", 
                bg=colors["card_bg"], fg=colors["text_secondary"]).pack()
        return []
    
    materials_path = materials_json_path()
    db = load_material_database(materials_path)
    labels = []
    _ensure_treeview_theme(colors)

    overview_text = (
        "Структура справочника:\n"
        "• Диэлектрики сгруппированы по типам материалов.\n"
        "• Проводники разделены на медные группы, покрытия и спецматериалы.\n"
        "• Таблицы ниже можно прокручивать, чтобы читать большие наборы данных без перегруза текста."
    )
    overview = create_card(parent, "Навигация по базе материалов", overview_text, colors)
    labels.append(overview[2])

    # Диэлектрики (таблица + категория)
    card1 = create_card(parent, "Диэлектрики", "", colors)
    d_summary = tk.Label(
        card1[1],
        text=f"Всего материалов: {len(db.list_dielectrics())}",
        font=("Segoe UI", 10, "bold"),
        bg=colors["card_bg"],
        fg=colors["accent"],
        anchor="w",
    )
    d_summary.grid(row=2, column=0, sticky="w", padx=20, pady=(0, 8))
    d_table_wrap = tk.Frame(card1[1], bg=colors["card_bg"])
    d_table_wrap.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 24))
    d_table_wrap.grid_columnconfigure(0, weight=1)

    d_cols = ("Категория", "Название", "εᵣ", "tan δ", "Описание")
    d_tree = ttk.Treeview(
        d_table_wrap,
        columns=d_cols,
        show="headings",
        height=12,
        style="Rf.Treeview",
    )
    for col, w in (("Категория", 180), ("Название", 260), ("εᵣ", 90), ("tan δ", 90), ("Описание", 760)):
        d_tree.heading(col, text=col)
        d_tree.column(col, width=w, minwidth=70, anchor="w", stretch=False)
    d_y_scroll = _create_themed_scrollbar(d_table_wrap, "vertical", d_tree.yview, colors)
    d_x_scroll = _create_themed_scrollbar(d_table_wrap, "horizontal", d_tree.xview, colors)
    d_tree.configure(yscrollcommand=d_y_scroll.set, xscrollcommand=d_x_scroll.set)
    d_tree.configure(selectmode="browse")
    d_tree.grid(row=0, column=0, sticky="nsew")
    d_y_scroll.grid(row=0, column=1, sticky="ns")
    d_x_scroll.grid(row=1, column=0, sticky="ew")

    for name in db.list_dielectrics():
        d = db.get_dielectric(name)
        if d is None:
            continue
        desc = (d.description or "").replace("\n", " ").strip()
        category = _classify_dielectric(name, desc)
        d_tree.insert("", "end", values=(category, name, f"{d.epsilon_r:.3g}", f"{d.tan_delta:.3g}", desc))

    # Проводники (таблица + категория)
    card2 = create_card(parent, "Проводники", "", colors)
    c_summary = tk.Label(
        card2[1],
        text=f"Всего материалов: {len(db.list_conductors())}",
        font=("Segoe UI", 10, "bold"),
        bg=colors["card_bg"],
        fg=colors["accent"],
        anchor="w",
    )
    c_summary.grid(row=2, column=0, sticky="w", padx=20, pady=(0, 8))
    c_table_wrap = tk.Frame(card2[1], bg=colors["card_bg"])
    c_table_wrap.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 24))
    c_table_wrap.grid_columnconfigure(0, weight=1)

    c_cols = ("Категория", "Название", "Проводимость (См/м)", "ρ (Ом·м)", "Описание")
    c_tree = ttk.Treeview(
        c_table_wrap,
        columns=c_cols,
        show="headings",
        height=10,
        style="Rf.Treeview",
    )
    for col, w in (
        ("Категория", 180),
        ("Название", 260),
        ("Проводимость (См/м)", 180),
        ("ρ (Ом·м)", 140),
        ("Описание", 620),
    ):
        c_tree.heading(col, text=col)
        c_tree.column(col, width=w, minwidth=70, anchor="w", stretch=False)
    c_y_scroll = _create_themed_scrollbar(c_table_wrap, "vertical", c_tree.yview, colors)
    c_x_scroll = _create_themed_scrollbar(c_table_wrap, "horizontal", c_tree.xview, colors)
    c_tree.configure(yscrollcommand=c_y_scroll.set, xscrollcommand=c_x_scroll.set)
    c_tree.configure(selectmode="browse")
    c_tree.grid(row=0, column=0, sticky="nsew")
    c_y_scroll.grid(row=0, column=1, sticky="ns")
    c_x_scroll.grid(row=1, column=0, sticky="ew")

    for name in db.list_conductors():
        c = db.get_conductor(name)
        if c is None:
            continue
        desc = (c.description or "").replace("\n", " ").strip()
        category = _classify_conductor(name, desc)
        c_tree.insert(
            "",
            "end",
            values=(category, name, f"{c.conductivity:.3e}", f"{c.resistivity:.3e}", desc),
        )
    
    # row 0 в parent занят заголовком раздела в 1.py — контент с row=1
    overview[0].grid(row=1, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    card1[0].grid(row=2, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    card2[0].grid(row=3, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))

    actions = tk.Frame(parent, bg=colors["content_bg"])
    actions.grid(row=4, column=0, sticky="w", pady=(0, 16), padx=(0, 24))

    def _refresh():
        for w in parent.winfo_children():
            w.destroy()
        create_materials_content(parent, colors)

    def _manage_materials():
        w = tk.Toplevel(parent)
        w.title("База материалов")
        w.configure(bg=colors["card_bg"])
        w.resizable(True, True)

        data = load_materials_json(materials_path)
        selection: dict[str, str | int | None] = {"kind": None, "index": None}

        tk.Label(w, text="Выберите материал", bg=colors["card_bg"], fg=colors["text_secondary"]).grid(
            row=0, column=0, sticky="w", padx=12, pady=6)
        combo = ttk.Combobox(w, state="readonly", width=42)
        combo.grid(row=0, column=1, padx=12, pady=6, sticky="ew")

        mapping: dict[str, tuple[str, int]] = {}

        def _rebuild_combo():
            opts: list[tuple[str, int, str]] = []
            for i, d in enumerate(data["dielectrics"]):
                opts.append(("d", i, f"[Д] {d['name']}"))
            for i, c in enumerate(data["conductors"]):
                opts.append(("c", i, f"[П] {c['name']}"))
            labels_disp = [x[2] for x in opts]
            combo["values"] = labels_disp
            mapping.clear()
            mapping.update({x[2]: (x[0], x[1]) for x in opts})

        _rebuild_combo()

        tk.Label(w, text="Тип", bg=colors["card_bg"], fg=colors["text_secondary"]).grid(row=1, column=0, sticky="w", padx=12, pady=6)
        type_box = ttk.Combobox(w, values=["dielectric", "conductor"], state="readonly", width=20)
        type_box.set("dielectric")
        type_box.grid(row=1, column=1, padx=12, pady=6, sticky="w")

        field_names = ["Название", "epsilon_r", "tan_delta", "mu_r", "conductivity", "description"]
        entries: dict[str, tk.Entry] = {}
        for i, name in enumerate(field_names, start=2):
            tk.Label(w, text=name, bg=colors["card_bg"], fg=colors["text_secondary"]).grid(
                row=i, column=0, sticky="w", padx=12, pady=6)
            e = tk.Entry(w, width=40, bg=colors["content_bg"], fg=colors["text_primary"], insertbackground=colors["text_primary"])
            e.grid(row=i, column=1, padx=12, pady=6, sticky="ew")
            entries[name] = e

        def _clear_form():
            for e in entries.values():
                e.delete(0, tk.END)
            selection["kind"] = None
            selection["index"] = None
            combo.set("")

        def _load_from_selection(_evt=None):
            key = combo.get()
            if not key or key not in mapping:
                return
            kind, idx = mapping[key]
            selection["kind"], selection["index"] = kind, idx
            if kind == "d":
                item = data["dielectrics"][idx]
                type_box.set("dielectric")
                entries["Название"].delete(0, tk.END)
                entries["Название"].insert(0, item.get("name", ""))
                entries["epsilon_r"].delete(0, tk.END)
                entries["epsilon_r"].insert(0, str(item.get("epsilon_r", "")))
                entries["tan_delta"].delete(0, tk.END)
                entries["tan_delta"].insert(0, str(item.get("tan_delta", "")))
                entries["mu_r"].delete(0, tk.END)
                entries["mu_r"].insert(0, str(item.get("mu_r", 1.0)))
                entries["conductivity"].delete(0, tk.END)
                entries["description"].delete(0, tk.END)
                entries["description"].insert(0, item.get("description", ""))
            else:
                item = data["conductors"][idx]
                type_box.set("conductor")
                entries["Название"].delete(0, tk.END)
                entries["Название"].insert(0, item.get("name", ""))
                entries["epsilon_r"].delete(0, tk.END)
                entries["tan_delta"].delete(0, tk.END)
                entries["mu_r"].delete(0, tk.END)
                entries["conductivity"].delete(0, tk.END)
                entries["conductivity"].insert(0, str(item.get("conductivity", "")))
                entries["description"].delete(0, tk.END)
                entries["description"].insert(0, item.get("description", ""))

        combo.bind("<<ComboboxSelected>>", _load_from_selection)

        def _new():
            _clear_form()
            type_box.set("dielectric")

        def _save():
            nonlocal data
            try:
                name = entries["Название"].get().strip()
                if not name:
                    raise ValueError("Введите название материала")
                item_type = type_box.get()
                if selection["kind"] is None or selection["index"] is None:
                    if item_type == "dielectric":
                        data["dielectrics"].append(
                            {
                                "name": name,
                                "epsilon_r": float(entries["epsilon_r"].get() or 0),
                                "tan_delta": float(entries["tan_delta"].get() or 0),
                                "mu_r": float(entries["mu_r"].get() or 1.0),
                                "description": entries["description"].get().strip(),
                            }
                        )
                    else:
                        row = {
                            "name": name,
                            "conductivity": float(entries["conductivity"].get() or 0),
                            "description": entries["description"].get().strip(),
                        }
                        data["conductors"].append(row)
                else:
                    kind, idx = selection["kind"], selection["index"]
                    if item_type == "dielectric":
                        new_d = {
                            "name": name,
                            "epsilon_r": float(entries["epsilon_r"].get() or 0),
                            "tan_delta": float(entries["tan_delta"].get() or 0),
                            "mu_r": float(entries["mu_r"].get() or 1.0),
                            "description": entries["description"].get().strip(),
                        }
                        if kind == "d":
                            data["dielectrics"][idx] = new_d
                        else:
                            data["conductors"].pop(idx)
                            data["dielectrics"].append(new_d)
                    else:
                        new_c = {
                            "name": name,
                            "conductivity": float(entries["conductivity"].get() or 0),
                            "description": entries["description"].get().strip(),
                        }
                        if kind == "c":
                            data["conductors"][idx] = new_c
                        else:
                            data["dielectrics"].pop(idx)
                            data["conductors"].append(new_c)
                save_materials_json(materials_path, data)
                data = load_materials_json(materials_path)
                _rebuild_combo()
                _clear_form()
                try:
                    from visualization import clear_plot_cache

                    clear_plot_cache()
                except ImportError:
                    pass
                _refresh()
                messagebox.showinfo("База материалов", "Сохранено.")
            except Exception as exc:
                messagebox.showerror("Ошибка", f"{exc}\n\nПроверьте поля и формат данных.")

        def _delete():
            nonlocal data
            if selection["kind"] is None or selection["index"] is None:
                messagebox.showwarning("Удаление", "Выберите материал в списке.")
                return
            if not messagebox.askyesno("Удаление", "Удалить выбранный материал?"):
                return
            kind, idx = selection["kind"], selection["index"]
            if kind == "d":
                data["dielectrics"].pop(idx)
            else:
                data["conductors"].pop(idx)
            save_materials_json(materials_path, data)
            data = load_materials_json(materials_path)
            _rebuild_combo()
            _clear_form()
            try:
                from visualization import clear_plot_cache

                clear_plot_cache()
            except ImportError:
                pass
            _refresh()

        btn_row = tk.Frame(w, bg=colors["card_bg"])
        btn_row.grid(row=9, column=0, columnspan=2, pady=12, padx=12, sticky="ew")
        tk.Button(btn_row, text="Новый", command=_new, bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Button(btn_row, text="Сохранить", command=_save, bg=colors["accent"], fg=colors["text_primary"], relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Button(btn_row, text="Удалить", command=_delete, bg=colors["close_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        w.columnconfigure(1, weight=1)

    def _export_json():
        target = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not target:
            return
        data = load_materials_json(materials_path)
        save_materials_json(Path(target), data)
        messagebox.showinfo("Экспорт", f"Экспортировано в:\n{target}")

    def _import_json():
        src = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not src:
            return
        data = load_materials_json(Path(src))
        save_materials_json(materials_path, data)
        _refresh()
        messagebox.showinfo("Импорт", "JSON успешно импортирован")

    def _export_csv():
        target = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not target:
            return
        data = load_materials_json(materials_path)
        export_materials_csv(Path(target), data)
        messagebox.showinfo("Экспорт", f"CSV экспортирован в:\n{target}")

    def _import_csv():
        src = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not src:
            return
        data = import_materials_csv(Path(src))
        save_materials_json(materials_path, data)
        _refresh()
        messagebox.showinfo("Импорт", "CSV успешно импортирован")

    tk.Button(actions, text="База материалов", command=_manage_materials,
        bg=colors["accent"], fg=colors["text_primary"], relief="flat", padx=10, pady=6).grid(row=0, column=0, padx=(0, 8))
    tk.Button(actions, text="Импорт JSON", command=_import_json,
        bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=10, pady=6).grid(row=0, column=1, padx=4)
    tk.Button(actions, text="Экспорт JSON", command=_export_json,
        bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=10, pady=6).grid(row=0, column=2, padx=4)
    tk.Button(actions, text="Импорт CSV", command=_import_csv,
        bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=10, pady=6).grid(row=0, column=3, padx=4)
    tk.Button(actions, text="Экспорт CSV", command=_export_csv,
        bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=10, pady=6).grid(row=0, column=4, padx=4)
    
    return labels


def create_transmission_lines_content(parent, colors):
    """Создаёт содержимое раздела Линии передачи."""
    labels = []
    
    # Описание типов линий
    desc_card = create_card(parent, "Типы линий передачи", 
        "• Микрополосковая линия\n• Коаксиальная линия\n• Полосковая линия\n• Двухпроводная линия",
        colors)
    desc_card[0].grid(row=1, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    labels.append(desc_card[2])
    
    row = 2
    calc_card = create_calculator_card(parent, colors)
    calc_card.grid(row=row, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    row += 1
    coax_card = create_coax_calculator_card(parent, colors)
    coax_card.grid(row=row, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    row += 1
    strip_card = create_stripline_calculator_card(parent, colors)
    strip_card.grid(row=row, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    
    return labels


def create_calculator_card(parent, colors):
    """Карточка-калькулятор для микрополосковой линии."""
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)
    
    # Заголовок
    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    header_frame.grid_columnconfigure(0, weight=1)
    
    tk.Label(header_frame, text="Калькулятор микрополосковой линии",
        font=("Segoe UI", 15, "bold"), bg=colors["card_bg"], 
        fg=colors["accent"], anchor="w").grid(row=0, column=0, sticky="w")
    
    sep = tk.Frame(header_frame, bg=colors["border"], height=1)
    sep.grid(row=1, column=0, sticky="ew", pady=(8, 0))
    
    # Поля ввода
    input_frame = tk.Frame(card, bg=colors["card_bg"])
    input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
    
    fields = {}
    labels_text = ["Ширина:", "Толщина диэл.:", "Частота:"]
    defaults = ["3.0", "1.6", "2.4"]
    
    for i, (label_text, default) in enumerate(zip(labels_text, defaults)):
        tk.Label(input_frame, text=label_text, bg=colors["card_bg"], 
            fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
            row=i, column=0, sticky="w", pady=4)
        
        entry = tk.Entry(input_frame, bg=colors["content_bg"], 
            fg=colors["text_primary"], insertbackground=colors["text_primary"],
            relief="flat", font=("Segoe UI", 10), width=15)
        entry.insert(0, default)
        entry.grid(row=i, column=1, sticky="w", padx=10, pady=4)
        fields[label_text] = entry
    
    tk.Label(input_frame, text="Ед. ширины/толщины:", bg=colors["card_bg"],
        fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(row=0, column=2, sticky="w", padx=(14, 4))
    length_unit = ttk.Combobox(input_frame, values=["мм", "мкм"], width=8, state="readonly")
    length_unit.set("мм")
    length_unit.grid(row=0, column=3, sticky="w")
    
    tk.Label(input_frame, text="Ед. частоты:", bg=colors["card_bg"],
        fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(row=1, column=2, sticky="w", padx=(14, 4))
    freq_unit = ttk.Combobox(input_frame, values=["ГГц", "МГц"], width=8, state="readonly")
    freq_unit.set("ГГц")
    freq_unit.grid(row=1, column=3, sticky="w")
    
    # Кнопка расчёта
    calc_btn = tk.Button(input_frame, text="Рассчитать", 
        bg=colors["accent"], fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2",
        padx=20, pady=6)
    calc_btn.grid(row=3, column=0, columnspan=2, pady=10)

    export_txt = tk.Button(input_frame, text="Отчёт TXT",
        bg=colors["btn_hover"], fg=colors["text_primary"],
        font=("Segoe UI", 10), relief="flat", cursor="hand2",
        padx=12, pady=6)
    export_txt.grid(row=3, column=2, pady=10, padx=(12, 4), sticky="w")
    export_html = tk.Button(input_frame, text="Отчёт HTML",
        bg=colors["btn_hover"], fg=colors["text_primary"],
        font=("Segoe UI", 10), relief="flat", cursor="hand2",
        padx=12, pady=6)
    export_html.grid(row=3, column=3, pady=10, padx=4, sticky="w")

    # Результат
    result_label = tk.Label(card, text="", bg=colors["card_bg"], 
        fg=colors["text_secondary"], font=("Consolas", 10),
        justify="left", anchor="nw")
    result_label.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 20))
    
    def calculate():
        if not MaterialDatabase or not parse_positive_float or not require_range:
            result_label.configure(text="Модуль расчётов не загружен")
            return
        
        try:
            # 1) Читаем "сырой" ввод как числа.
            w = parse_positive_float(fields["Ширина:"].get(), "Ширина проводника")
            h = parse_positive_float(fields["Толщина диэл.:"].get(), "Толщина диэлектрика")
            f = parse_positive_float(fields["Частота:"].get(), "Частота")

            # 2) Переводим в единицы, которые ожидает модель.
            # Длины в этой UI-части используем в мм; частоту — в Гц.
            if length_unit.get() == "мкм":
                w *= MM_PER_UM
                h *= MM_PER_UM
            f *= HZ_PER_MHZ if freq_unit.get() == "МГц" else HZ_PER_GHZ

            # 3) Проверяем диапазоны. Это не "украшательство": без валидации
            # формулы могут давать бессмысленные значения (или деление на ноль).
            require_range("Ширина (после перевода в мм)", w, 0.01, 100, "Проверьте единицы: в мм это обычно доли миллиметра — сотые.")
            require_range("Толщина диэлектрика (мм)", h, 0.01, 20, "Типичные платы 0.2…3 мм; если вводите мкм — переключите единицы.")
            require_range("Частота (Гц)", f, 1e6, 2e11, "Введите частоту в МГц или ГГц согласно выбранной единице.")
            
            _, fr4, cu = _db_and_default_materials()
            if fr4 is None or cu is None:
                raise ValueError("В базе нет диэлектрика или проводника — откройте «Материалы» и проверьте JSON.")
            
            # 4) Вызываем модель из core-слоя и собираем результаты.
            line = MicrostripLine(fr4, cu, f, w, h)
            Z0 = line.characteristic_impedance()
            lam = line.wavelength() * 1000
            alpha_d = line.attenuation_dielectric()
            alpha_c = line.attenuation_conductor()
            
            result = f"Результаты:\n"
            result += f"  Z₀ = {Z0:.2f} Ом\n"
            result += f"  λ = {lam:.2f} мм\n"
            result += f"  Затухание (диэл.) = {alpha_d:.4f} дБ/м\n"
            result += f"  Затухание (пров.) = {alpha_c:.4f} дБ/м\n"
            result += f"  Общее затухание = {alpha_d + alpha_c:.4f} дБ/м"
            
            result_label.configure(text=result)

            # 5) Для экспорта отчёта запоминаем последние входные данные и результаты.
            # Здесь используется атрибут функции calculate (простое решение без класса/состояния).
            calculate._last_report = (
                [
                    f"Ширина: {fields['Ширина:'].get()} {length_unit.get()}",
                    f"Толщина диэл.: {fields['Толщина диэл.:'].get()} {length_unit.get()}",
                    f"Частота: {fields['Частота:'].get()} {freq_unit.get()}",
                ],
                [
                    f"Z0 = {Z0:.2f} Ом",
                    f"lambda = {lam:.2f} мм",
                    f"Затухание (диэл.) = {alpha_d:.4f} дБ/м",
                    f"Затухание (пров.) = {alpha_c:.4f} дБ/м",
                    f"Общее затухание = {alpha_d + alpha_c:.4f} дБ/м",
                ],
            )
        except Exception as e:
            logger.exception("Ошибка расчёта микрополосковой линии")
            messagebox.showerror("Ошибка ввода", f"{e}\n\nПроверьте единицы и диапазоны.")
    
    calc_btn.configure(command=calculate)
    
    def _export_report_txt():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        input_lines, output_lines = calculate._last_report
        _export_calc_report_txt("Отчёт: микрополосковая линия", input_lines, output_lines)

    def _export_report_html():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        input_lines, output_lines = calculate._last_report
        _export_calc_report_html("Отчёт: микрополосковая линия", input_lines, output_lines)

    export_txt.configure(command=_export_report_txt)
    export_html.configure(command=_export_report_html)
    
    return border_wrap


def create_calculator_content(parent, colors):
    """Создаёт содержимое раздела Калькулятор."""
    labels = []
    
    lc_card = create_lc_calculator_card(parent, colors)
    lc_card.grid(row=1, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    qwt_card = create_quarterwave_calculator_card(parent, colors)
    qwt_card.grid(row=2, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
    
    return labels


def create_lc_calculator_card(parent, colors):
    """Карточка-калькулятор LC-контура."""
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)
    
    # Заголовок
    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    header_frame.grid_columnconfigure(0, weight=1)
    
    tk.Label(header_frame, text="Калькулятор LC-контура",
        font=("Segoe UI", 15, "bold"), bg=colors["card_bg"], 
        fg=colors["accent"], anchor="w").grid(row=0, column=0, sticky="w")
    
    sep = tk.Frame(header_frame, bg=colors["border"], height=1)
    sep.grid(row=1, column=0, sticky="ew", pady=(8, 0))
    
    # Поля ввода
    input_frame = tk.Frame(card, bg=colors["card_bg"])
    input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
    
    fields = {}
    labels_text = ["L:", "C:", "R (Ом):"]
    defaults = ["10.0", "4.4", "1.0"]
    
    for i, (label_text, default) in enumerate(zip(labels_text, defaults)):
        tk.Label(input_frame, text=label_text, bg=colors["card_bg"], 
            fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
            row=i, column=0, sticky="w", pady=4)
        
        entry = tk.Entry(input_frame, bg=colors["content_bg"], 
            fg=colors["text_primary"], insertbackground=colors["text_primary"],
            relief="flat", font=("Segoe UI", 10), width=15)
        entry.insert(0, default)
        entry.grid(row=i, column=1, sticky="w", padx=10, pady=4)
        fields[label_text] = entry
    
    tk.Label(input_frame, text="Ед. L:", bg=colors["card_bg"],
        fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(row=0, column=2, sticky="w", padx=(14, 4))
    l_unit = ttk.Combobox(input_frame, values=["нГн", "мкГн"], width=8, state="readonly")
    l_unit.set("нГн")
    l_unit.grid(row=0, column=3, sticky="w")
    
    tk.Label(input_frame, text="Ед. C:", bg=colors["card_bg"],
        fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(row=1, column=2, sticky="w", padx=(14, 4))
    c_unit = ttk.Combobox(input_frame, values=["пФ", "нФ"], width=8, state="readonly")
    c_unit.set("пФ")
    c_unit.grid(row=1, column=3, sticky="w")
    
    # Кнопка расчёта
    calc_btn = tk.Button(input_frame, text="Рассчитать", 
        bg=colors["accent"], fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2",
        padx=20, pady=6)
    calc_btn.grid(row=3, column=0, columnspan=2, pady=10)

    export_txt = tk.Button(input_frame, text="Отчёт TXT",
        bg=colors["btn_hover"], fg=colors["text_primary"],
        font=("Segoe UI", 10), relief="flat", cursor="hand2",
        padx=12, pady=6)
    export_txt.grid(row=3, column=2, pady=10, padx=(12, 4), sticky="w")
    export_html = tk.Button(input_frame, text="Отчёт HTML",
        bg=colors["btn_hover"], fg=colors["text_primary"],
        font=("Segoe UI", 10), relief="flat", cursor="hand2",
        padx=12, pady=6)
    export_html.grid(row=3, column=3, pady=10, padx=4, sticky="w")

    # Результат
    result_label = tk.Label(card, text="", bg=colors["card_bg"], 
        fg=colors["text_secondary"], font=("Consolas", 10),
        justify="left", anchor="nw")
    result_label.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 20))
    
    def calculate():
        if not LCCalculator or not parse_positive_float or not require_range:
            result_label.configure(text="Модуль расчётов не загружен")
            return
        
        try:
            # Читаем ввод. Единицы L и C — "человеческие" (нГн/мкГн, пФ/нФ),
            # а расчётные формулы проще вести в СИ: Генри, Фарады, Герцы.
            L = parse_positive_float(fields["L:"].get(), "Индуктивность L")
            C = parse_positive_float(fields["C:"].get(), "Ёмкость C")
            R = parse_positive_float(fields["R (Ом):"].get(), "Сопротивление R")
            
            if l_unit.get() == "мкГн":
                L *= 1e-6
            else:
                L *= 1e-9
            if c_unit.get() == "нФ":
                C *= 1e-9
            else:
                C *= 1e-12
            
            # Валидация диапазонов нужна, чтобы:
            # - не получать некорректные значения (например Q → бесконечность при R≈0)
            # - подсказать пользователю, что, возможно, он выбрал не те единицы измерения
            require_range("L (Гн)", L, 1e-15, 0.1, "После перевода в генри: типично пГн…мГн. Проверьте единицы (нГн / мкГн).")
            require_range("C (Ф)", C, 1e-18, 0.01, "После перевода в фарады: типично фПф…нФ. Проверьте единицы (пФ / нФ).")
            require_range("R (Ом)", R, 1e-6, 1e8, "Для модели добротности укажите реалистичное R (не ноль).")
            
            f0 = LCCalculator.resonant_frequency(L, C)
            require_range("f₀ (Гц)", f0, 1e3, 500e9, "Слишком низкая или высокая частота — измените L и C или единицы измерения.")
            
            Q = LCCalculator.quality_factor(L, C, R)
            if Q > 1e6:
                raise ValueError("Q слишком велико: увеличьте R или проверьте, что модель подходит для ваших значений.")
            BW = LCCalculator.bandwidth(f0, Q)
            
            result = f"Результаты:\n"
            result += f"  f₀ = {f0/1e9:.3f} ГГц\n"
            result += f"  Q = {Q:.1f}\n"
            result += f"  BW = {BW/1e6:.1f} МГц"
            
            result_label.configure(text=result)
            # Запоминаем для экспорта отчёта.
            calculate._last_report = (
                [
                    f"L: {fields['L:'].get()} {l_unit.get()}",
                    f"C: {fields['C:'].get()} {c_unit.get()}",
                    f"R: {fields['R (Ом):'].get()} Ом",
                ],
                [
                    f"f0 = {f0/1e9:.3f} ГГц",
                    f"Q = {Q:.1f}",
                    f"BW = {BW/1e6:.1f} МГц",
                ],
            )
        except Exception as e:
            logger.exception("Ошибка расчёта LC-контура")
            messagebox.showerror("Ошибка ввода", f"{e}\n\nПроверьте единицы и диапазоны.")
    
    calc_btn.configure(command=calculate)
    
    def _export_report_txt():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        input_lines, output_lines = calculate._last_report
        _export_calc_report_txt("Отчёт: LC-контур", input_lines, output_lines)

    def _export_report_html():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        input_lines, output_lines = calculate._last_report
        _export_calc_report_html("Отчёт: LC-контур", input_lines, output_lines)

    export_txt.configure(command=_export_report_txt)
    export_html.configure(command=_export_report_html)
    
    return border_wrap


def create_coax_calculator_card(parent, colors):
    """Калькулятор коаксиальной линии (диаметры в мм или мкм)."""
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)

    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    tk.Label(
        header_frame,
        text="Калькулятор коаксиальной линии",
        font=("Segoe UI", 15, "bold"),
        bg=colors["card_bg"],
        fg=colors["accent"],
        anchor="w",
    ).grid(row=0, column=0, sticky="w")
    tk.Frame(header_frame, bg=colors["border"], height=1).grid(row=1, column=0, sticky="ew", pady=(8, 0))

    input_frame = tk.Frame(card, bg=colors["card_bg"])
    input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))

    fields: dict[str, tk.Entry] = {}
    for i, (lbl, default) in enumerate(
        [("Внутр. диаметр:", "1.0"), ("Внеш. диаметр:", "4.0"), ("Частота:", "2.4")]
    ):
        tk.Label(input_frame, text=lbl, bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
            row=i, column=0, sticky="w", pady=4
        )
        e = tk.Entry(
            input_frame,
            bg=colors["content_bg"],
            fg=colors["text_primary"],
            insertbackground=colors["text_primary"],
            relief="flat",
            font=("Segoe UI", 10),
            width=15,
        )
        e.insert(0, default)
        e.grid(row=i, column=1, sticky="w", padx=10, pady=4)
        fields[lbl] = e

    tk.Label(input_frame, text="Ед. диаметров:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=0, column=2, sticky="w", padx=(14, 4)
    )
    len_u = ttk.Combobox(input_frame, values=["мм", "мкм"], width=8, state="readonly")
    len_u.set("мм")
    len_u.grid(row=0, column=3, sticky="w")
    tk.Label(input_frame, text="Ед. частоты:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=1, column=2, sticky="w", padx=(14, 4)
    )
    fq_u = ttk.Combobox(input_frame, values=["ГГц", "МГц"], width=8, state="readonly")
    fq_u.set("ГГц")
    fq_u.grid(row=1, column=3, sticky="w")

    tk.Label(input_frame, text="Диэлектрик:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=3, column=0, sticky="w", pady=4
    )
    db0, _, _ = _db_and_default_materials()
    dnames = db0.list_dielectrics()
    die_combo = ttk.Combobox(input_frame, values=dnames, width=28, state="readonly")
    die_combo.set("FR-4" if "FR-4" in dnames else (dnames[0] if dnames else ""))
    die_combo.grid(row=3, column=1, columnspan=3, sticky="w", padx=10, pady=4)

    calc_btn = tk.Button(
        input_frame,
        text="Рассчитать",
        bg=colors["accent"],
        fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        cursor="hand2",
        padx=20,
        pady=6,
    )
    calc_btn.grid(row=4, column=0, columnspan=2, pady=10)
    export_txt = tk.Button(
        input_frame, text="Отчёт TXT", bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6
    )
    export_txt.grid(row=4, column=2, pady=10, padx=(12, 4), sticky="w")
    export_html = tk.Button(
        input_frame, text="Отчёт HTML", bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6
    )
    export_html.grid(row=4, column=3, pady=10, padx=4, sticky="w")

    result_label = tk.Label(card, text="", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Consolas", 10), justify="left", anchor="nw")
    result_label.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 20))

    def calculate():
        if not CoaxialLine or not parse_positive_float or not require_range:
            result_label.configure(text="Модуль расчётов не загружен")
            return
        try:
            di = parse_positive_float(fields["Внутр. диаметр:"].get(), "Внутренний диаметр")
            do = parse_positive_float(fields["Внеш. диаметр:"].get(), "Внешний диаметр")
            f = parse_positive_float(fields["Частота:"].get(), "Частота")
            if len_u.get() == "мкм":
                di *= MM_PER_UM
                do *= MM_PER_UM
            f *= HZ_PER_MHZ if fq_u.get() == "МГц" else HZ_PER_GHZ
            require_range("Внутренний диаметр (мм)", di, 0.01, 80, "Проверьте единицы (мм/мкм).")
            require_range("Внешний диаметр (мм)", do, 0.02, 200, "Внешний должен быть больше внутреннего.")
            if do <= di:
                raise ValueError("Внешний диаметр должен быть строго больше внутреннего.")
            require_range("Частота (Гц)", f, 1e6, 2e11, "Частота вне допустимого диапазона.")
            db, _, cu = _db_and_default_materials()
            if cu is None:
                raise ValueError("Нет проводника в базе материалов.")
            name = die_combo.get().strip()
            diel = db.get_dielectric(name)
            if diel is None:
                raise ValueError("Выберите диэлектрик из списка.")
            line = CoaxialLine(diel, cu, f, di, do)
            z0 = line.characteristic_impedance()
            lam = line.wavelength() * 1000
            ad = line.attenuation_dielectric()
            ac = line.attenuation_conductor()
            result_label.configure(
                text=(
                    f"Результаты:\n"
                    f"  Z₀ = {z0:.2f} Ом\n"
                    f"  λ = {lam:.2f} мм\n"
                    f"  Затухание (диэл.) = {ad:.4f} дБ/м\n"
                    f"  Затухание (пров.) = {ac:.4f} дБ/м\n"
                    f"  Суммарно ≈ {ad + ac:.4f} дБ/м"
                )
            )
            calculate._last_report = (
                [
                    f"Внутр. D: {fields['Внутр. диаметр:'].get()} {len_u.get()}",
                    f"Внеш. D: {fields['Внеш. диаметр:'].get()} {len_u.get()}",
                    f"Частота: {fields['Частота:'].get()} {fq_u.get()}",
                    f"Диэлектрик: {name}",
                ],
                [
                    f"Z0 = {z0:.2f} Ом",
                    f"lambda = {lam:.2f} мм",
                    f"alpha_d = {ad:.4f} дБ/м",
                    f"alpha_c = {ac:.4f} дБ/м",
                ],
            )
        except Exception as e:
            logger.exception("Ошибка расчёта коаксиала")
            messagebox.showerror("Ошибка ввода", f"{e}\n\nПроверьте геометрию и единицы.")

    calc_btn.configure(command=calculate)

    def _ex_txt():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        a, b = calculate._last_report
        _export_calc_report_txt("Отчёт: коаксиальная линия", a, b)

    def _ex_html():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        a, b = calculate._last_report
        _export_calc_report_html("Отчёт: коаксиальная линия", a, b)

    export_txt.configure(command=_ex_txt)
    export_html.configure(command=_ex_html)
    return border_wrap


def create_stripline_calculator_card(parent, colors):
    """Калькулятор симметричной полосковой линии (ширина полоски и зазор до земли)."""
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)

    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    tk.Label(
        header_frame,
        text="Калькулятор полосковой линии",
        font=("Segoe UI", 15, "bold"),
        bg=colors["card_bg"],
        fg=colors["accent"],
        anchor="w",
    ).grid(row=0, column=0, sticky="w")
    tk.Frame(header_frame, bg=colors["border"], height=1).grid(row=1, column=0, sticky="ew", pady=(8, 0))

    input_frame = tk.Frame(card, bg=colors["card_bg"])
    input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))

    fields: dict[str, tk.Entry] = {}
    for i, (lbl, default) in enumerate([("Ширина полоски:", "0.3"), ("Зазор (половина толщины диэлектрика):", "0.8"), ("Частота:", "2.4")]):
        tk.Label(input_frame, text=lbl, bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
            row=i, column=0, sticky="w", pady=4
        )
        e = tk.Entry(
            input_frame,
            bg=colors["content_bg"],
            fg=colors["text_primary"],
            insertbackground=colors["text_primary"],
            relief="flat",
            font=("Segoe UI", 10),
            width=12,
        )
        e.insert(0, default)
        e.grid(row=i, column=1, sticky="w", padx=10, pady=4)
        fields[lbl] = e

    tk.Label(input_frame, text="Ед. длины:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=0, column=2, sticky="w", padx=(14, 4)
    )
    len_u = ttk.Combobox(input_frame, values=["мм", "мкм"], width=8, state="readonly")
    len_u.set("мм")
    len_u.grid(row=0, column=3, sticky="w")
    tk.Label(input_frame, text="Ед. частоты:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=1, column=2, sticky="w", padx=(14, 4)
    )
    fq_u = ttk.Combobox(input_frame, values=["ГГц", "МГц"], width=8, state="readonly")
    fq_u.set("ГГц")
    fq_u.grid(row=1, column=3, sticky="w")

    tk.Label(input_frame, text="Диэлектрик:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=3, column=0, sticky="w", pady=4
    )
    db0, _, _ = _db_and_default_materials()
    dnames = db0.list_dielectrics()
    die_combo = ttk.Combobox(input_frame, values=dnames, width=28, state="readonly")
    die_combo.set("FR-4" if "FR-4" in dnames else (dnames[0] if dnames else ""))
    die_combo.grid(row=3, column=1, columnspan=3, sticky="w", padx=10, pady=4)

    calc_btn = tk.Button(
        input_frame,
        text="Рассчитать",
        bg=colors["accent"],
        fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        padx=20,
        pady=6,
    )
    calc_btn.grid(row=4, column=0, columnspan=2, pady=10)
    export_txt = tk.Button(input_frame, text="Отчёт TXT", bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6)
    export_txt.grid(row=4, column=2, pady=10, padx=(12, 4), sticky="w")
    export_html = tk.Button(input_frame, text="Отчёт HTML", bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6)
    export_html.grid(row=4, column=3, pady=10, padx=4, sticky="w")

    result_label = tk.Label(card, text="", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Consolas", 10), justify="left", anchor="nw")
    result_label.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 20))

    def calculate():
        if not StripLine or not parse_positive_float or not require_range:
            result_label.configure(text="Модуль расчётов не загружен")
            return
        try:
            w = parse_positive_float(fields["Ширина полоски:"].get(), "Ширина полоски")
            s = parse_positive_float(fields["Зазор (половина толщины диэлектрика):"].get(), "Зазор до плоскости заземления")
            f = parse_positive_float(fields["Частота:"].get(), "Частота")
            if len_u.get() == "мкм":
                w *= MM_PER_UM
                s *= MM_PER_UM
            f *= HZ_PER_MHZ if fq_u.get() == "МГц" else HZ_PER_GHZ
            require_range("Ширина (мм)", w, 0.01, 50, "Слишком узкая или широкая полоска для модели.")
            require_range("Зазор (мм)", s, 0.01, 30, "Это расстояние от полоски до одной обкладки «земли».")
            require_range(
                "w/s",
                w / s,
                0.02,
                1.38,
                "Для используемой формулы w/s должно быть < ~1.4; увеличьте зазор или уменьшите ширину полоски.",
            )
            require_range("Частота (Гц)", f, 1e6, 2e11, "Частота вне диапазона.")
            db, _, cu = _db_and_default_materials()
            if cu is None:
                raise ValueError("Нет проводника в базе.")
            diel = db.get_dielectric(die_combo.get().strip())
            if diel is None:
                raise ValueError("Выберите диэлектрик.")
            line = StripLine(diel, cu, f, w, s)
            z0 = line.characteristic_impedance()
            lam = line.wavelength() * 1000
            ad = line.attenuation_dielectric()
            result_label.configure(
                text=(
                    f"Результаты:\n"
                    f"  Z₀ = {z0:.2f} Ом\n"
                    f"  λ = {lam:.2f} мм\n"
                    f"  Затухание (диэл., оценка) = {ad:.4f} дБ/м\n"
                    f"  (потери в металле в этой модели не выводятся)"
                )
            )
            calculate._last_report = (
                [
                    f"w: {fields['Ширина полоски:'].get()} {len_u.get()}",
                    f"зазор: {fields['Зазор (половина толщины диэлектрика):'].get()} {len_u.get()}",
                    f"Частота: {fields['Частота:'].get()} {fq_u.get()}",
                    f"Диэлектрик: {die_combo.get()}",
                ],
                [
                    f"Z0 = {z0:.2f} Ом",
                    f"lambda = {lam:.2f} мм",
                    f"alpha_d = {ad:.4f} дБ/м",
                ],
            )
        except Exception as e:
            logger.exception("Ошибка расчёта полосковой линии")
            messagebox.showerror("Ошибка ввода", f"{e}\n\nПроверьте геометрию и единицы.")

    calc_btn.configure(command=calculate)

    def _ex_txt():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        a, b = calculate._last_report
        _export_calc_report_txt("Отчёт: полосковая линия", a, b)

    def _ex_html():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        a, b = calculate._last_report
        _export_calc_report_html("Отчёт: полосковая линия", a, b)

    export_txt.configure(command=_ex_txt)
    export_html.configure(command=_ex_html)
    return border_wrap


def create_quarterwave_calculator_card(parent, colors):
    """Четвертьволновый согласующий трансформатор."""
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)

    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    tk.Label(
        header_frame,
        text="Четвертьволновый трансформатор",
        font=("Segoe UI", 15, "bold"),
        bg=colors["card_bg"],
        fg=colors["accent"],
        anchor="w",
    ).grid(row=0, column=0, sticky="w")
    tk.Frame(header_frame, bg=colors["border"], height=1).grid(row=1, column=0, sticky="ew", pady=(8, 0))

    input_frame = tk.Frame(card, bg=colors["card_bg"])
    input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))

    fields: dict[str, tk.Entry] = {}
    for i, (lbl, default) in enumerate([("Z₁ (Ом):", "50"), ("Z₂ (Ом):", "100"), ("Частота:", "2.4")]):
        tk.Label(input_frame, text=lbl, bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
            row=i, column=0, sticky="w", pady=4
        )
        e = tk.Entry(
            input_frame,
            bg=colors["content_bg"],
            fg=colors["text_primary"],
            insertbackground=colors["text_primary"],
            relief="flat",
            font=("Segoe UI", 10),
            width=15,
        )
        e.insert(0, default)
        e.grid(row=i, column=1, sticky="w", padx=10, pady=4)
        fields[lbl] = e

    tk.Label(input_frame, text="Ед. частоты:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=1, column=2, sticky="w", padx=(14, 4)
    )
    fq_u = ttk.Combobox(input_frame, values=["ГГц", "МГц"], width=8, state="readonly")
    fq_u.set("ГГц")
    fq_u.grid(row=1, column=3, sticky="w")

    tk.Label(input_frame, text="Диэлектрик линии:", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Segoe UI", 10)).grid(
        row=3, column=0, sticky="w", pady=4
    )
    db0, _, _ = _db_and_default_materials()
    dnames = db0.list_dielectrics()
    die_combo = ttk.Combobox(input_frame, values=dnames, width=28, state="readonly")
    die_combo.set("FR-4" if "FR-4" in dnames else (dnames[0] if dnames else ""))
    die_combo.grid(row=3, column=1, columnspan=3, sticky="w", padx=10, pady=4)

    calc_btn = tk.Button(
        input_frame,
        text="Рассчитать",
        bg=colors["accent"],
        fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        padx=20,
        pady=6,
    )
    calc_btn.grid(row=4, column=0, columnspan=2, pady=10)
    export_txt = tk.Button(input_frame, text="Отчёт TXT", bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6)
    export_txt.grid(row=4, column=2, pady=10, padx=(12, 4), sticky="w")
    export_html = tk.Button(input_frame, text="Отчёт HTML", bg=colors["btn_hover"], fg=colors["text_primary"], relief="flat", padx=12, pady=6)
    export_html.grid(row=4, column=3, pady=10, padx=4, sticky="w")

    result_label = tk.Label(card, text="", bg=colors["card_bg"], fg=colors["text_secondary"], font=("Consolas", 10), justify="left", anchor="nw")
    result_label.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 20))

    def calculate():
        if not QuarterWaveTransformer or not parse_positive_float or not require_range:
            result_label.configure(text="Модуль расчётов не загружен")
            return
        try:
            z1 = parse_positive_float(fields["Z₁ (Ом):"].get(), "Z₁")
            z2 = parse_positive_float(fields["Z₂ (Ом):"].get(), "Z₂")
            f = parse_positive_float(fields["Частота:"].get(), "Частота")
            f *= HZ_PER_MHZ if fq_u.get() == "МГц" else HZ_PER_GHZ
            require_range("Z₁ (Ом)", z1, 0.1, 2000, "Типично волновые 5…377 Ом; проверьте ввод.")
            require_range("Z₂ (Ом)", z2, 0.1, 2000, "Типично волновые 5…377 Ом; проверьте ввод.")
            require_range("Частота (Гц)", f, 1e6, 2e11, "Частота вне диапазона.")
            diel = _db_and_default_materials()[0].get_dielectric(die_combo.get().strip())
            if diel is None:
                raise ValueError("Выберите диэлектрик.")
            q = QuarterWaveTransformer(z1, z2, f, diel)
            zt = float(q.impedance())
            length_mm = float(q.length())
            result_label.configure(
                text=(
                    f"Результаты:\n"
                    f"  Z трансформатора = √(Z₁·Z₂) = {zt:.2f} Ом\n"
                    f"  Длина λ/4 в линии ≈ {length_mm:.3f} мм\n"
                    f"  (εᵣ среды = {diel.epsilon_r:.3f})"
                )
            )
            calculate._last_report = (
                [
                    f"Z1 = {fields['Z₁ (Ом):'].get()} Ом",
                    f"Z2 = {fields['Z₂ (Ом):'].get()} Ом",
                    f"Частота: {fields['Частота:'].get()} {fq_u.get()}",
                    f"Диэлектрик: {die_combo.get()}",
                ],
                [
                    f"Z_transformer = {zt:.2f} Ом",
                    f"length_lambda4 = {length_mm:.3f} мм",
                ],
            )
        except Exception as e:
            logger.exception("Ошибка расчёта четвертьволнового трансформатора")
            messagebox.showerror("Ошибка ввода", f"{e}\n\nПроверьте импедансы и частоту.")

    calc_btn.configure(command=calculate)

    def _ex_txt():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        a, b = calculate._last_report
        _export_calc_report_txt("Отчёт: четвертьволновый трансформатор", a, b)

    def _ex_html():
        if not hasattr(calculate, "_last_report"):
            messagebox.showwarning("Экспорт отчёта", "Сначала выполните расчёт.")
            return
        a, b = calculate._last_report
        _export_calc_report_html("Отчёт: четвертьволновый трансформатор", a, b)

    export_txt.configure(command=_ex_txt)
    export_html.configure(command=_ex_html)
    return border_wrap


def create_card(parent, title, text, colors):
    """Создаёт карточку с заголовком и текстом."""
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)
    
    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    header_frame.grid_columnconfigure(0, weight=1)
    
    tk.Label(header_frame, text=title, font=("Segoe UI", 15, "bold"),
        bg=colors["card_bg"], fg=colors["accent"], anchor="w").grid(
        row=0, column=0, sticky="w")
    
    sep = tk.Frame(header_frame, bg=colors["border"], height=1)
    sep.grid(row=1, column=0, sticky="ew", pady=(8, 0))
    
    content = tk.Label(card, text=text, font=("Segoe UI", 11),
        bg=colors["card_bg"], fg=colors["text_secondary"],
        justify="left", anchor="nw", wraplength=680)
    content.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 24))
    
    return (border_wrap, card, content)
