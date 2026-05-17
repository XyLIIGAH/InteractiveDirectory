# -*- coding: utf-8 -*-
"""
Интерактивный справочник по радиоматериалам (Tkinter GUI).

Файл `1.py` — точка входа и “каркас” приложения:
- создаёт основное окно и кастомную панель заголовка (title bar);
- формирует левую навигацию и прокручиваемую область контента;
- переключает “страницы” (разделы) и встраивает контент из модулей `ui/*`.

Практическая идея архитектуры:
- вся разметка/навигация и поведение окна живут здесь;
- расчётные экраны (калькуляторы/визуализация/материалы) подключаются как готовые блоки.
"""
import sys
import ctypes
import logging
import tkinter as tk
from tkinter import ttk

from resource_manager import app_log_path, icon_path, materials_json_path


# Импорт “экранов” приложения (карточки/калькуляторы/визуализация).
# Если по какой-то причине модуль не подгрузился, приложение всё равно запускается,
# но показывает “справочные” страницы из `_SECTIONS`.
try:
    from ui import (
        create_calculator_content,
        create_materials_content,
        create_transmission_lines_content,
        create_visualization_card,
    )
    RF_GUI_AVAILABLE = True
except ImportError as e:
    logging.getLogger(__name__).exception("Модули расчётов не загружены: %s", e)
    RF_GUI_AVAILABLE = False

# WinAPI используется только на Windows: скругление углов окна и получение рабочей области.
# На других платформах функции становятся no-op, чтобы код оставался переносимым.
_IS_WIN = sys.platform == "win32"
_user32 = ctypes.windll.user32 if _IS_WIN else None
_gdi32 = ctypes.windll.gdi32 if _IS_WIN else None

# Цветовая палитра — GitHub Dark
COLORS = {
    "bg_main": "#0d1117", "sidebar_bg": "#161b22", "sidebar_header": "#161b22",
    "titlebar_bg": "#1a1f26",
    "accent": "#58a6ff", "text_primary": "#c9d1d9", "text_secondary": "#8b949e",
    "content_bg": "#0d1117", "card_bg": "#161b22", "border": "#30363d",
    "btn_hover": "#30363d", "close_hover": "#f85149",
    "scroll_trough": "#161b22", "scroll_thumb": "#30363d", "scroll_thumb_hover": "#58a6ff",
}


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def _create_rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    """Скруглённый прямоугольник: 4 дуги + центр."""
    r = min(r, (x2-x1)//2, (y2-y1)//2)
    items = []
    if r > 0:
        items.append(canvas.create_arc(x1, y1, x1+2*r, y1+2*r, start=90, extent=90, style="pieslice", **kwargs))
        items.append(canvas.create_arc(x2-2*r, y1, x2, y1+2*r, start=0, extent=90, style="pieslice", **kwargs))
        items.append(canvas.create_arc(x2-2*r, y2-2*r, x2, y2, start=270, extent=90, style="pieslice", **kwargs))
        items.append(canvas.create_arc(x1, y2-2*r, x1+2*r, y2, start=180, extent=90, style="pieslice", **kwargs))
    items.append(canvas.create_rectangle(x1+r, y1, x2-r, y2, **kwargs))
    items.append(canvas.create_rectangle(x1, y1+r, x1+r, y2-r, **kwargs))
    items.append(canvas.create_rectangle(x2-r, y1+r, x2, y2-r, **kwargs))
    return items


class RoundedScrollbar:
    """Скруглённая вертикальная полоса прокрутки тёмно-синего цвета."""
    def __init__(self, parent, canvas, **kwargs):
        self.canvas = canvas
        self._r = 3  # Радиус скругления уменьшен
        self._w = 6  # Ширина бегунка уменьшена с 10 до 6
        self._thumb_y, self._thumb_h = 4, 50
        self._drag_y = None
        self._is_hover = False
        self.cv = tk.Canvas(parent, width=self._w+4, bg=COLORS["content_bg"],
            highlightthickness=0, **kwargs)
        self.cv.pack(side="right", fill="y", padx=(0, 2))
        # `yscrollcommand` вызывается Canvas'ом при любом изменении “окна просмотра”.
        # Здесь мы используем его, чтобы пересчитать положение/размер бегунка.
        canvas.configure(yscrollcommand=self.set)
        self.cv.bind("<Configure>", self._redraw)
        self.cv.bind("<Button-1>", self._on_press)
        self.cv.bind("<B1-Motion>", self._on_drag)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.cv.bind("<Enter>", self._on_enter)
        self.cv.bind("<Leave>", self._on_leave)

    def set(self, lo, hi):
        lo, hi = float(lo), float(hi)
        # Всегда обновляем, даже если контент весь виден
        self.cv.after_idle(self._update_thumb, lo, hi)

    def _update_thumb(self, lo, hi):
        h = self.cv.winfo_height()
        if h <= 10:
            return
        pad = 3  # Используем тот же pad, что и в _redraw
        ah = h - 2*pad
        # Размер бегунка пропорционален видимой части
        self._thumb_h = max(20, int(ah * (hi - lo)))
        # Позиция бегунка с учётом нормализации
        if hi - lo >= 1.0:
            # Весь контент виден, бегунок занимает всё пространство
            self._thumb_y = pad
        else:
            # Позиция бегунка рассчитывается относительно доступного пространства
            available_space = ah - self._thumb_h
            self._thumb_y = pad + int(available_space * (lo / (1.0 - (hi - lo))))
        self._redraw(None)

    def _redraw(self, e):
        w, h = self._w, self.cv.winfo_height() or 100
        pad = 3
        self.cv.delete("all")
        # Канавка (фон) — полоса, по которой “ездит” бегунок.
        _create_rounded_rect(self.cv, 1, pad, w+1, h-pad, self._r,
            fill=COLORS["scroll_trough"], outline="")
        ty = max(pad, min(self._thumb_y, h - self._thumb_h - pad))
        thumb_color = COLORS["scroll_thumb_hover"] if self._is_hover else COLORS["scroll_thumb"]
        # Бегунок — прямоугольник, который пользователь может перетаскивать.
        _create_rounded_rect(self.cv, 1, ty, w+1, ty+self._thumb_h, self._r,
            fill=thumb_color, outline="")
    
    def _on_enter(self, e):
        self._is_hover = True
        self._redraw(None)
    
    def _on_leave(self, e):
        self._is_hover = False
        self._redraw(None)

    def _on_press(self, e):
        h = self.cv.winfo_height()
        if h <= 0:
            return
        pad = 3
        ty = max(pad, min(self._thumb_y, h - self._thumb_h - pad))
        if ty <= e.y <= ty + self._thumb_h:
            # Нажали на бегунок: запоминаем сдвиг, чтобы не “прыгать” при драге.
            self._drag_y = e.y - ty
        else:
            # Клик по канавке: грубо перемещаем окно просмотра к нужной доле.
            frac = (e.y - pad) / (h - 2*pad)
            self.canvas.yview_moveto(max(0, min(1, frac - (self._thumb_h/(h-2*pad))/2)))

    def _on_drag(self, e):
        if self._drag_y is not None:
            h = self.cv.winfo_height()
            if h > 0:
                pad = 3
                new_y = max(pad, min(e.y - self._drag_y, h - self._thumb_h - pad))
                ah = h - 2*pad - self._thumb_h
                frac = (new_y - pad) / ah if ah > 0 else 0
                # Двигаем сам Canvas, а бегунок просто “догоняет” его состояние.
                self.canvas.yview_moveto(max(0, min(1, frac)))
                self._thumb_y = new_y
                self._redraw(None)

    def _release(self, e):
        self._drag_y = None

    def _wheel(self, e):
        # Обработчик оставлен для совместимости (больше не биндим на MouseWheel).
        self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        current_pos = self.canvas.yview()
        if current_pos[0] <= 0.001:
            self.canvas.yview_moveto(0)


def _get_hwnd(root):
    if not _IS_WIN or not _user32:
        return None
    try:
        return _user32.GetParent(root.winfo_id())
    except Exception:
        return None


def _move_window(root, x, y, hwnd=None):
    root.geometry(f"+{x}+{y}")
    return False


def _rounded_window(root, radius=12):
    if not _IS_WIN or not _user32 or not _gdi32:
        return
    try:
        # Важно: размеры окна должны быть уже вычислены, иначе регион будет “0x0”.
        root.update_idletasks()
        hwnd = _get_hwnd(root)
        if hwnd:
            w, h = root.winfo_width(), root.winfo_height()
            rgn = _gdi32.CreateRoundRectRgn(0, 0, w + 1, h + 1, radius, radius)
            _user32.SetWindowRgn(hwnd, rgn, True)
    except Exception:
        pass


def _get_work_area():
    if not _IS_WIN or not _user32:
        return None
    try:
        # SPI_GETWORKAREA (48): прямоугольник рабочей области без панели задач.
        r = _RECT()
        if _user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0):
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    except Exception:
        pass
    return None


def _reset_window_region(root):
    if not _IS_WIN or not _user32 or not _gdi32:
        return
    try:
        root.update_idletasks()
        hwnd = _get_hwnd(root)
        if hwnd:
            w, h = root.winfo_width(), root.winfo_height()
            _user32.SetWindowRgn(hwnd, _gdi32.CreateRectRgn(0, 0, w + 1, h + 1), True)
    except Exception:
        pass


class TitleBarButton:
    def __init__(self, parent, text, command, hover_color, font_size=12, label_pady=None):
        self._hover, self._def = hover_color, COLORS["titlebar_bg"]
        self._fg_active, self._fg_def = COLORS["text_primary"], COLORS["text_secondary"]
        self._wrap = None
        if label_pady:
            self._wrap = tk.Frame(parent, bg=self._def, cursor="hand2")
            self._wrap.pack(side="right", fill="y", expand=True)
            self.btn = tk.Label(self._wrap, text=text, font=("Segoe UI", font_size, "bold"),
                bg=self._def, fg=self._fg_def, padx=14, cursor="hand2")
            self.btn.pack(pady=label_pady)
        else:
            self.btn = tk.Label(parent, text=text, font=("Segoe UI", font_size, "bold"),
                bg=self._def, fg=self._fg_def, padx=14, cursor="hand2")
            self.btn.pack(side="right", fill="y", expand=True)
        for w in ([self._wrap, self.btn] if self._wrap else [self.btn]):
            w.bind("<Button-1>", lambda e: command())
            w.bind("<Enter>", lambda e: self._set_hover(True))
            w.bind("<Leave>", lambda e: self._set_hover(False))

    def _set_hover(self, on):
        bg = self._hover if on else self._def
        fg = self._fg_active if on else self._fg_def
        self.btn.configure(bg=bg, fg=fg)
        if self._wrap:
            self._wrap.configure(bg=bg)


_SB, _AC, _TP, _TS = COLORS["sidebar_bg"], COLORS["accent"], COLORS["text_primary"], COLORS["text_secondary"]
_FONT_NORM, _FONT_BOLD = ("Segoe UI", 11), ("Segoe UI", 11, "bold")

_SECTIONS = {
    "Материалы": [
        ("Диэлектрики", "• FR-4 (εr ≈ 4.3–4.7)\n• Rogers RO4003C (εr ≈ 3.38)\n• Тефлон PTFE (εr ≈ 2.1)\n• Керамика Al2O3 (εr ≈ 9.8)\n• Arlon 25N (εr ≈ 3.38)\n• Rogers RT/duroid 5880 (εr ≈ 2.2)\n• Taconic TLY-5 (εr ≈ 2.17)"),
        ("Проводники", "• Медь, серебро, золото — низкие потери на СВЧ.\n• Алюминий — лёгкий, но хуже проводимость.\n• Покрытия: ENIG, HASL, иммерсионное серебро"),
        ("Подложки", "• Кварц (SiO2) — низкие потери, высокая стабильность\n• Сапфир (Al2O3) — очень низкие потери\n• GaAs — для интегральных схем СВЧ\n• Кремний — широко доступен"),
        ("Магнитные материалы", "• Ферриты — для циркуляторов, изоляторов\n• YIG (иттрий-железный гранат) — фильтры, генераторы\n• Магнитодиэлектрики — компактные антенны"),
    ],
    "Линии передачи": [
        ("Типы линий", "Микрополосковые, копланарные, полосковые, коаксиальные линии."),
        ("Параметры", "Волновое сопротивление, коэффициент затухания, фазовая скорость, эффективная диэлектрическая проницаемость."),
        ("Применение", "Согласование импедансов, фильтры, делители мощности, направленные ответвители.")
    ],
    "Калькулятор": [("LC-контуры", "Расчёт резонансной частоты, добротности, полосы пропускания.")],
    "Визуализация": [("Графики", "Зависимости затухания, волнового сопротивления от частоты и геометрии.")],
}

class NavButton:
    def __init__(self, parent, text, command, font_style):
        self.frame = tk.Frame(parent, bg=_SB, cursor="hand2")
        self.frame.pack(fill="x", padx=(12, 0), pady=5)  # отступ справа 0 — индикатор у края
        self.btn = tk.Label(self.frame, text=text, font=font_style, bg=_SB, fg=_TS,
            anchor="w", padx=12, pady=8, cursor="hand2")
        self.btn.pack(side="left", fill="x", expand=True)
        self.indicator = tk.Frame(self.frame, width=4, bg=_SB, height=28)
        self.indicator.pack(side="right", fill="y")
        cb = lambda e, c=command: c()
        self.btn.bind("<Button-1>", cb)
        self.frame.bind("<Button-1>", cb)
        for w in (self.frame, self.btn):
            w.bind("<Enter>", self._hover)
            w.bind("<Leave>", self._unhover)
        self.is_active = False

    def _hover(self, e=None):
        if not self.is_active:
            self.btn.configure(fg=_TP)
            self.frame.configure(bg=_SB)

    def _unhover(self, e=None):
        if not self.is_active:
            self.btn.configure(fg=_TS)

    def set_active(self, active):
        self.is_active = active
        self.btn.configure(fg=_AC if active else _TS, font=_FONT_BOLD if active else _FONT_NORM)
        self.indicator.configure(bg=_AC if active else _SB)


class App:
    def __init__(self, root):
        self.root = root
        # Заголовок окна намеренно без версии/номера сборки (для учебной сдачи/демо).
        self.root.title("Справочник RF")
        self.root.configure(bg=COLORS["bg_main"])
        _ico = icon_path()
        if _ico and _ico.is_file():
            try:
                self.root.iconbitmap(default=str(_ico))
            except tk.TclError:
                pass

        self._font_title = ("Segoe UI", 16, "bold")
        self._font_norm = ("Segoe UI", 11)

        # Фиксированный размер — контент полностью помещается
        self._win_width = 1060
        self._win_height = 720
        self._normal_geometry = None
        self._is_maximized = False

        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - self._win_width) // 2
        y = (screen_height - self._win_height) // 2
        self.root.geometry(f"{self._win_width}x{self._win_height}+{x}+{y}")
        self.root.minsize(self._win_width, self._win_height)
        self.root.maxsize(self._win_width, self._win_height)
        self.root.resizable(False, False)

        self.root.overrideredirect(True)

        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=0)

        # ─── Кастомная панель заголовка ───────────────────────────────────
        self._drag_x = self._drag_y = None
        self._drag_target = None
        self._drag_after_id = None
        self._is_unmaximizing = False  # Флаг для отслеживания процесса сворачивания
        self._snap_indicator = None  # Индикатор для подсветки при приближении к краю
        self._title_bar = tk.Frame(self.root, bg=COLORS["titlebar_bg"], height=40)
        self._title_bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._title_bar.grid_propagate(False)
        self._title_bar.grid_columnconfigure(0, weight=1)

        self._title_bar.bind("<Button-1>", self._start_drag)
        self._title_bar.bind("<B1-Motion>", self._on_drag)
        self._title_bar.bind("<ButtonRelease-1>", self._stop_drag)

        self._title_label = tk.Label(
            self._title_bar,
            text="Справочник по радиоматериалам",
            font=("Segoe UI", 11),
            bg=COLORS["titlebar_bg"],
            fg=COLORS["text_primary"],
            anchor="w",
        )
        self._title_label.grid(row=0, column=0, sticky="w", padx=16, pady=0)
        self._title_label.bind("<Button-1>", self._start_drag)
        self._title_label.bind("<B1-Motion>", self._on_drag)
        self._title_label.bind("<ButtonRelease-1>", self._stop_drag)

        btn_frame = tk.Frame(self._title_bar, bg=COLORS["titlebar_bg"])
        btn_frame.grid(row=0, column=1, sticky="nse")
        btn_frame.grid_rowconfigure(0, weight=1)

        TitleBarButton(btn_frame, "✕", self._close, COLORS["close_hover"])
        self._max_btn = TitleBarButton(btn_frame, "□", self._toggle_maximize, COLORS["btn_hover"], font_size=16, label_pady=(0, 5))
        TitleBarButton(btn_frame, "─", self._minimize, COLORS["btn_hover"])

        btn_frame.bind("<Button-1>", self._start_drag)
        btn_frame.bind("<B1-Motion>", self._on_drag)
        btn_frame.bind("<ButtonRelease-1>", self._stop_drag)

        # ─── Sidebar (фиксированная ширина) ───────────────────────────────
        self.sidebar = tk.Frame(self.root, bg=COLORS["sidebar_bg"], width=280)
        self.sidebar.grid(row=1, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        header = tk.Frame(self.sidebar, bg=COLORS["sidebar_header"], height=60)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(header, text="Справочник", font=self._font_title,
            bg=COLORS["sidebar_header"], fg=COLORS["text_primary"]).pack(expand=True)

        sections = ["Введение", "Материалы", "Линии передачи", "Калькулятор", "Визуализация"]
        self.nav_buttons = []

        nav_frame = tk.Frame(self.sidebar, bg=COLORS["sidebar_bg"])
        nav_frame.pack(fill="both", expand=True, pady=16)

        for section in sections:
            nb = NavButton(nav_frame, section, lambda s=section: self.show_page(s), self._font_norm)
            self.nav_buttons.append((section, nb))

        # ─── Контент ─────────────────────────────────────────────────────
        content_outer = tk.Frame(self.root, bg=COLORS["content_bg"], padx=24, pady=24)
        content_outer.grid(row=1, column=1, sticky="nsew")
        content_outer.grid_rowconfigure(0, weight=1)
        content_outer.grid_columnconfigure(0, weight=1)
        # Сохраняем ссылку на контейнер контента:
        # дальше она нужна, чтобы корректно определить, находится ли курсор мыши
        # над контентом (и только тогда прокручивать колёсиком).
        self._content_outer = content_outer

        # Прокручиваемая область
        self.scroll_frame = tk.Frame(content_outer, bg=COLORS["content_bg"])
        self.scroll_frame.grid(row=0, column=0, sticky="nsew")
        self.scroll_frame.grid_columnconfigure(0, weight=1)
        self.scroll_frame.grid_rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            self.scroll_frame,
            bg=COLORS["content_bg"],
            highlightthickness=0
        )
        canvas = self.canvas
        RoundedScrollbar(self.scroll_frame, canvas)
        canvas.pack(side="left", fill="both", expand=True)

        self.inner_content = tk.Frame(canvas, bg=COLORS["content_bg"])
        self.inner_content.grid_columnconfigure(0, weight=1)
        self._canvas_win = canvas.create_window((0, 0), window=self.inner_content, anchor="nw")
        self._wraplength_labels = []

        def _on_cfg(e=None):
            bbox = canvas.bbox("all")
            if bbox:
                # Устанавливаем scrollregion
                canvas.configure(scrollregion=(0, 0, bbox[2], bbox[3]))
        self.inner_content.bind("<Configure>", _on_cfg)

        # Важно: скролл делаем отдельной функцией, потому что на страницах с большим
        # количеством полей ввода (Entry/Combobox) события колеса мыши приходят в эти поля.
        # В Tkinter они, как правило, НЕ "всплывают" до родительских фреймов, поэтому
        # простые bind'ы на canvas работают нестабильно.
        self._install_mousewheel_scrolling()

        def _on_resize(e):
            canvas.itemconfig(self._canvas_win, width=e.width)
            self.root.after_idle(self._update_wraplength)
        canvas.bind("<Configure>", _on_resize)

        self.show_page(sections[0])
        self.root.after(10, self._apply_rounded)
        self.root.after(50, self._update_wraplength)

    def _install_mousewheel_scrolling(self) -> None:
        """
        Настраивает прокрутку колёсиком мыши для контентной части приложения.

        Почему именно так:
        - На Windows событие <MouseWheel> приходит в виджет ПОД курсором (например Entry),
          и обычно не доходит до canvas/родителей.
        - Поэтому используем один "глобальный" биндинг (bind_all), но прокручиваем
          только если курсор реально находится над областью контента.
        - Так не нужно "отвязывать" обработчик при перемещении мыши между дочерними
          виджетами, и прокрутка не начинает работать рывками/случайно.
        """

        def _is_descendant(child: tk.Misc | None, ancestor: tk.Misc) -> bool:
            w = child
            while w is not None:
                if w == ancestor:
                    return True
                w = getattr(w, "master", None)
            return False

        def _find_treeview_ancestor(widget: tk.Misc | None) -> tk.Misc | None:
            """Ищет ближайший родительский ttk.Treeview для локального скролла таблиц."""
            w = widget
            while w is not None:
                try:
                    if w.winfo_class() == "Treeview":
                        return w
                except Exception:
                    return None
                w = getattr(w, "master", None)
            return None

        def _scroll_handler(e):
            target = self.root.winfo_containing(e.x_root, e.y_root)
            if not _is_descendant(target, self._content_outer):
                return

            # Если курсор над таблицей (или её внутренним виджетом), прокручиваем
            # саму таблицу, а не общий Canvas страницы.
            tree = _find_treeview_ancestor(target)
            if tree is not None:
                tree.yview_scroll(int(-1 * (e.delta / 120)), "units")
                return "break"

            # e.delta на Windows обычно кратен 120. Делим на 120, чтобы получить
            # "шаги" колеса, и переводим в int для yview_scroll.
            self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

            # Защита от скролла выше начала. У canvas нет жёсткой верхней границы,
            # поэтому на быстрых скроллах иногда появляется очень маленькое отрицательное
            # значение — фиксируем это порогом.
            current_pos = self.canvas.yview()
            if current_pos[0] <= 0.001:
                self.canvas.yview_moveto(0)

        # add=True: не перетираем чужие обработчики, если они появятся позже.
        self.root.bind_all("<MouseWheel>", _scroll_handler, add=True)

    def _start_drag(self, event):
        # Запоминаем “захват” относительно левого верхнего угла окна, чтобы
        # при движении мыши окно следовало за курсором без скачков.
        self._drag_x = event.x_root - self.root.winfo_x()
        self._drag_y = event.y_root - self.root.winfo_y()

    def _stop_drag(self, event=None):
        # Возвращаем обычный цвет title bar и текста
        self._title_bar.configure(bg=COLORS["titlebar_bg"])
        self._title_label.configure(bg=COLORS["titlebar_bg"])
        
        # Проверяем, нужно ли развернуть окно при перемещении к верху экрана
        if not self._is_maximized and event is not None:
            # Получаем координату Y курсора
            if event.y_root <= 5:  # Если курсор в пределах 5 пикселей от верха экрана
                # Разворачиваем окно
                self._toggle_maximize()
        
        self._drag_x = self._drag_y = None
        self._is_unmaximizing = False

    def _on_drag(self, event):
        if self._drag_x is not None:
            # Если окно развёрнуто и ещё не начали сворачивание
            if self._is_maximized and not self._is_unmaximizing:
                self._is_unmaximizing = True
                
                # Вычисляем относительную позицию курсора в развёрнутом окне:
                # это позволяет “схлопнуть” окно так, чтобы курсор остался над той же
                # точкой заголовка (похоже на поведение Windows).
                rel_x = event.x_root / self.root.winfo_width()
                
                # Вычисляем новую позицию окна
                new_x = int(event.x_root - (self._win_width * rel_x))
                new_y = event.y_root - 20  # 20px от верха окна
                
                # Временно скрываем окно для корректной перерисовки
                self.root.withdraw()
                
                # Изменяем состояние
                self._is_maximized = False
                self.root.resizable(False, False)
                self.root.maxsize(self._win_width, self._win_height)
                self._max_btn.btn.configure(text="□")
                
                # Изменяем размер и позицию одной командой
                self.root.geometry(f"{self._win_width}x{self._win_height}+{new_x}+{new_y}")
                
                # Показываем окно снова
                self.root.deiconify()
                
                # Обновляем координаты для дальнейшего перетаскивания
                self._drag_x = int(self._win_width * rel_x)
                self._drag_y = 20
                
                # Применяем визуальные эффекты
                self.root.after(10, self._apply_rounded)
                self.root.after(20, self._update_wraplength)
                
                # Сбрасываем флаг, чтобы продолжить перетаскивание
                self._is_unmaximizing = False
                
            elif not self._is_maximized:
                # Проверяем, приближается ли окно к верху экрана
                if event.y_root <= 5:
                    # Подсвечиваем заголовок и текст, чтобы показать, что окно развернётся
                    self._title_bar.configure(bg=COLORS["accent"])
                    self._title_label.configure(bg=COLORS["accent"])
                else:
                    # Возвращаем обычный цвет
                    self._title_bar.configure(bg=COLORS["titlebar_bg"])
                    self._title_label.configure(bg=COLORS["titlebar_bg"])
                
                # Обычное перетаскивание неразвёрнутого окна
                self._drag_target = (event.x_root - self._drag_x, event.y_root - self._drag_y)
                if self._drag_after_id is None:
                    self._drag_after_id = self.root.after(0, self._do_drag_update)
    
    def _unmaximize_and_move(self, mouse_x, mouse_y):
        """
        Заглушка для возможной альтернативной логики перетаскивания.

        Сейчас разворачивание/“схлопывание” окна реализовано в `_on_drag`, поэтому
        этот метод не вызывается. Оставлен как точка расширения, если понадобится
        вынести поведение в отдельную функцию.
        """
        return None

    def _do_drag_update(self):
        self._drag_after_id = None
        if self._drag_target is not None and not self._is_maximized:
            x, y = self._drag_target
            self._drag_target = None
            _move_window(self.root, x, y)

    def _toggle_maximize(self):
        work = _get_work_area()
        if work:
            wx, wy, ww, wh = work
        else:
            wx, wy = 0, 0
            ww = self.root.winfo_screenwidth()
            wh = self.root.winfo_screenheight()

        if self._is_maximized:
            self._is_maximized = False
            self.root.resizable(False, False)
            self.root.maxsize(self._win_width, self._win_height)
            x, y = self._normal_geometry
            self.root.geometry(f"{self._win_width}x{self._win_height}+{x}+{y}")
            self._max_btn.btn.configure(text="□")
            self.root.after(10, self._apply_rounded)
            self.root.after(20, self._update_wraplength)
        else:
            self._is_maximized = True
            self._normal_geometry = (self.root.winfo_x(), self.root.winfo_y())
            self.root.resizable(True, True)
            self.root.maxsize(ww, wh)
            self.root.geometry(f"{ww}x{wh}+{wx}+{wy}")
            self._max_btn.btn.configure(text="❐")
            self.root.after(10, lambda: _reset_window_region(self.root))
            self.root.after(20, self._update_wraplength)

    def _minimize(self):
        def _restore(e=None):
            self.root.overrideredirect(True)
            self.root.unbind("<Map>")
        self.root.bind("<Map>", _restore)
        self.root.overrideredirect(False)
        self.root.iconify()

    def _close(self):
        self.root.quit()
        self.root.destroy()

    def _update_wraplength(self):
        try:
            # Получаем ширину canvas (это область контента без скроллбара)
            canvas_width = self.canvas.winfo_width()
            if canvas_width > 100:  # Проверяем, что canvas уже отрисован
                # Вычитаем отступы: padx карточек (24*2) + внутренние отступы (40*2)
                w = max(300, canvas_width - 100)
                for lbl in self._wraplength_labels:
                    lbl.configure(wraplength=w)
        except Exception:
            pass

    def _apply_rounded(self):
        _rounded_window(self.root)
        if not getattr(self, "_resize_bound", False):
            self._resize_bound = True
            self._prev_size = (0, 0)
            def _on_resize(e=None):
                if e.widget != self.root or self._is_maximized:
                    return
                w, h = self.root.winfo_width(), self.root.winfo_height()
                # Скругление только при изменении РАЗМЕРА — перемещение не трогаем
                if (w, h) != self._prev_size and w > 1 and h > 1:
                    self._prev_size = (w, h)
                    self.root.after_idle(lambda: _rounded_window(self.root))
            self.root.bind("<Configure>", _on_resize)

    def _welcome_hero(self, parent):
        """Крупная приветственная плашка в стиле GitHub."""
        border_wrap = tk.Frame(parent, bg=COLORS["border"], padx=1, pady=1)
        border_wrap.grid_columnconfigure(0, weight=1)
        hero = tk.Frame(border_wrap, bg=COLORS["card_bg"], relief="flat")
        hero.grid(row=0, column=0, sticky="ew")
        hero.grid_columnconfigure(0, weight=1)

        header_frame = tk.Frame(hero, bg=COLORS["card_bg"])
        header_frame.grid(row=0, column=0, sticky="ew", padx=40, pady=(40, 16))
        header_frame.grid_columnconfigure(0, weight=1)

        hero_title = tk.Label(
            header_frame,
            text="Добро пожаловать в справочник",
            font=("Segoe UI", 22, "bold"),
            bg=COLORS["card_bg"],
            fg=COLORS["accent"],
        )
        hero_title.grid(row=0, column=0, sticky="w")

        sep = tk.Frame(header_frame, bg=COLORS["border"], height=1)
        sep.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        hero_text = tk.Label(
            hero,
            text=(
                "Этот справочник сфокусирован на радиоматериалах для ВЧ/СВЧ задач.\n\n"
                "Что внутри:\n"
                "• Большая база диэлектриков, подложек и проводников.\n"
                "• Быстрые инженерные калькуляторы линий передачи и LC-цепей.\n"
                "• Визуализация влияния параметров на RF-поведение.\n\n"
                "Начните с раздела «Материалы», затем переходите к расчётам."
            ),
            font=("Segoe UI", 13),
            bg=COLORS["card_bg"],
            fg=COLORS["text_secondary"],
            justify="left",
            anchor="nw",
            wraplength=600,
        )
        hero_text.grid(row=1, column=0, sticky="nw", padx=40, pady=(24, 48))
        self._wraplength_labels.append(hero_text)

        return border_wrap

    def _format_card_text(self, text: str) -> str:
        """
        Делает плотный текст более читаемым:
        - разделяет длинные блоки пустыми строками;
        - группирует маркированные пункты визуально.
        """
        if not text:
            return text
        if "•" in text:
            lines = [line.strip() for line in text.split("\n") if line.strip()]
            out: list[str] = []
            for line in lines:
                if line.startswith("•"):
                    out.append(line)
                else:
                    out.append(line)
                out.append("")
            return "\n".join(out).strip()
        if len(text) > 180 and "\n\n" not in text:
            return text.replace(". ", ".\n\n")
        return text

    def _card(self, parent, title, text):
        """Карточка с заголовком в стиле GitHub."""
        border_wrap = tk.Frame(parent, bg=COLORS["border"], padx=1, pady=1)
        border_wrap.grid_columnconfigure(0, weight=1)
        card = tk.Frame(border_wrap, bg=COLORS["card_bg"], relief="flat", bd=0)
        card.grid(row=0, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)

        # Заголовок раздела — подчёркивание, как у GitHub
        header_frame = tk.Frame(card, bg=COLORS["card_bg"])
        header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
        header_frame.grid_columnconfigure(0, weight=1)

        card_title_label = tk.Label(
            header_frame,
            text=title,
            font=("Segoe UI", 15, "bold"),
            bg=COLORS["card_bg"],
            fg=COLORS["accent"],
            anchor="w",
        )
        card_title_label.grid(row=0, column=0, sticky="w")

        sep = tk.Frame(header_frame, bg=COLORS["border"], height=1)
        sep.grid(row=1, column=0, sticky="ew", pady=(8, 0))

        content = tk.Label(
            card,
            text=self._format_card_text(text),
            font=self._font_norm,
            bg=COLORS["card_bg"],
            fg=COLORS["text_secondary"],
            justify="left",
            anchor="nw",
            wraplength=600,
        )
        content.grid(row=2, column=0, sticky="nw", padx=20, pady=(0, 24))
        self._wraplength_labels.append(content)

        return border_wrap

    def show_page(self, section_name):
        self._wraplength_labels.clear()
        for w in self.inner_content.winfo_children():
            w.destroy()

        for name, nb in self.nav_buttons:
            nb.set_active(name == section_name)

        # Сброс прокрутки в начало при смене раздела
        self.canvas.yview_moveto(0)

        # Заголовок раздела внутри прокручиваемого контента
        title_frame = tk.Frame(self.inner_content, bg=COLORS["content_bg"])
        title_frame.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        title_frame.grid_columnconfigure(0, weight=1)

        title_label = tk.Label(
            title_frame,
            text=section_name,
            font=("Segoe UI", 20, "bold"),
            bg=COLORS["content_bg"],
            fg=COLORS["text_primary"],
            anchor="w",
        )
        title_label.grid(row=0, column=0, sticky="w")

        sep = tk.Frame(title_frame, bg=COLORS["border"], height=1)
        sep.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        # Контент: используем интегрированные калькуляторы или стандартные карточки
        if section_name == "Введение":
            hero = self._welcome_hero(self.inner_content)
            hero.grid(row=1, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
        elif section_name == "Материалы" and RF_GUI_AVAILABLE:
            labels = create_materials_content(self.inner_content, COLORS)
            self._wraplength_labels.extend(labels)
        elif section_name == "Линии передачи" and RF_GUI_AVAILABLE:
            labels = create_transmission_lines_content(self.inner_content, COLORS)
            self._wraplength_labels.extend(labels)
        elif section_name == "Визуализация" and RF_GUI_AVAILABLE:
            viz_card = create_visualization_card(self.inner_content, COLORS, materials_json_path())
            viz_card.grid(row=1, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))
        elif section_name == "Калькулятор" and RF_GUI_AVAILABLE:
            labels = create_calculator_content(self.inner_content, COLORS)
            self._wraplength_labels.extend(labels)
        else:
            content_pieces = self._get_content(section_name)
            for i, (card_title, card_text) in enumerate(content_pieces):
                card = self._card(self.inner_content, card_title, card_text)
                card.grid(row=i+1, column=0, sticky="ew", pady=(0, 16), padx=(0, 24))

        self.root.after_idle(self._update_wraplength)

    def _get_content(self, section_name):
        return _SECTIONS.get(section_name, [(section_name, f"Подробная информация по разделу «{section_name}» будет добавлена.")])


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(app_log_path(), encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    root = tk.Tk()
    app = App(root)
    root.mainloop()
