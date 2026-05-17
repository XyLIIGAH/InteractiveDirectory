# -*- coding: utf-8 -*-
"""
Модуль визуализации для справочника
"""
import numpy as np
import matplotlib
matplotlib.use('Agg')  # Фон без GUI
import matplotlib.pyplot as plt
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import io
import logging
from functools import lru_cache
from threading import Thread

from core.rf_calculations import MicrostripLine
from services.material_service import load_material_database
from services.report_service import write_html_report
from resource_manager import materials_json_path

logger = logging.getLogger(__name__)


def plot_attenuation_vs_frequency(dielectric, conductor, width, height, f_start=1e9, f_end=10e9, points=100):
    """График зависимости затухания от частоты для микрополосковой линии."""
    frequencies = np.linspace(f_start, f_end, points)
    alpha_d = []
    alpha_c = []
    alpha_total = []
    
    for f in frequencies:
        line = MicrostripLine(dielectric, conductor, f, width, height)
        ad = line.attenuation_dielectric()
        ac = line.attenuation_conductor()
        alpha_d.append(ad)
        alpha_c.append(ac)
        alpha_total.append(ad + ac)
    
    fig, ax = plt.subplots(figsize=(8, 5), facecolor='#161b22')
    ax.set_facecolor('#0d1117')
    
    ax.plot(frequencies/1e9, alpha_d, label='Диэлектрик', 
           color='#58a6ff', linewidth=2)
    ax.plot(frequencies/1e9, alpha_c, label='Проводник', 
           color='#f85149', linewidth=2)
    ax.plot(frequencies/1e9, alpha_total, label='Суммарное', 
           color='#8b949e', linewidth=2, linestyle='--')
    
    ax.set_xlabel('Частота (ГГц)', color='#c9d1d9', fontsize=12)
    ax.set_ylabel('Затухание (дБ/м)', color='#c9d1d9', fontsize=12)
    ax.set_title(f'Затухание микрополосковой линии\n(w={width}мм, h={height}мм)', 
                color='#58a6ff', fontsize=14, fontweight='bold')
    ax.legend(facecolor='#161b22', edgecolor='#30363d', 
             labelcolor='#c9d1d9', fontsize=10)
    ax.grid(True, alpha=0.2, color='#30363d')
    ax.tick_params(colors='#c9d1d9', which='both')
    ax.spines['bottom'].set_color('#30363d')
    ax.spines['top'].set_color('#30363d')
    ax.spines['left'].set_color('#30363d')
    ax.spines['right'].set_color('#30363d')
    
    plt.tight_layout()
    
    # Сохраняем в байтовый поток
    buf = io.BytesIO()
    plt.savefig(buf, format='png', facecolor='#161b22', edgecolor='none', dpi=100)
    buf.seek(0)
    plt.close(fig)
    
    return buf


def plot_impedance_vs_width(dielectric, conductor, frequency, height, w_start=0.5, w_end=10, points=100):
    """График зависимости волнового сопротивления от ширины проводника."""
    widths = np.linspace(w_start, w_end, points)
    impedances = []
    
    for w in widths:
        line = MicrostripLine(dielectric, conductor, frequency, w, height)
        impedances.append(line.characteristic_impedance())
    
    fig, ax = plt.subplots(figsize=(8, 5), facecolor='#161b22')
    ax.set_facecolor('#0d1117')
    
    ax.plot(widths, impedances, color='#58a6ff', linewidth=2)
    
    ax.axhline(50, color='#f85149', linestyle='--', linewidth=1.5, 
              label='50 Ом', alpha=0.7)
    ax.axhline(75, color='#a371f7', linestyle='--', linewidth=1.5, 
              label='75 Ом', alpha=0.7)
    
    ax.set_xlabel('Ширина проводника (мм)', color='#c9d1d9', fontsize=12)
    ax.set_ylabel('Волновое сопротивление (Ом)', color='#c9d1d9', fontsize=12)
    ax.set_title(f'Z₀ от ширины проводника (h={height}мм, f={frequency/1e9:.1f}ГГц)', 
                color='#58a6ff', fontsize=14, fontweight='bold')
    ax.legend(facecolor='#161b22', edgecolor='#30363d', 
             labelcolor='#c9d1d9', fontsize=10)
    ax.grid(True, alpha=0.2, color='#30363d')
    ax.tick_params(colors='#c9d1d9', which='both')
    ax.spines['bottom'].set_color('#30363d')
    ax.spines['top'].set_color('#30363d')
    ax.spines['left'].set_color('#30363d')
    ax.spines['right'].set_color('#30363d')
    
    plt.tight_layout()
    
    buf = io.BytesIO()
    plt.savefig(buf, format='png', facecolor='#161b22', edgecolor='none', dpi=100)
    buf.seek(0)
    plt.close(fig)
    
    return buf


@lru_cache(maxsize=32)
def _cached_attenuation_png(width: float, height: float) -> bytes:
    db = load_material_database(materials_json_path())
    fr4 = db.get_dielectric("FR-4")
    cu = db.get_conductor("Медь (Cu)")
    return plot_attenuation_vs_frequency(fr4, cu, width, height).getvalue()


@lru_cache(maxsize=32)
def _cached_impedance_png(height: float) -> bytes:
    db = load_material_database(materials_json_path())
    fr4 = db.get_dielectric("FR-4")
    cu = db.get_conductor("Медь (Cu)")
    return plot_impedance_vs_width(fr4, cu, 2.4e9, height).getvalue()


def clear_plot_cache() -> None:
    _cached_attenuation_png.cache_clear()
    _cached_impedance_png.cache_clear()


def create_visualization_card(parent, colors, db_path):
    """Создаёт карточку с визуализацией."""
    # Получаем ссылку на canvas для прокрутки
    # Ищем canvas в иерархии родителей
    canvas_widget = None
    widget = parent
    while widget:
        if isinstance(widget, tk.Canvas):
            canvas_widget = widget
            break
        widget = widget.master if hasattr(widget, 'master') else None
    
    border_wrap = tk.Frame(parent, bg=colors["border"], padx=1, pady=1)
    border_wrap.grid_columnconfigure(0, weight=1)
    card = tk.Frame(border_wrap, bg=colors["card_bg"])
    card.grid(row=0, column=0, sticky="ew")
    card.grid_columnconfigure(0, weight=1)
    
    # Функция прокрутки с ограничением
    def _scroll_handler(e):
        if canvas_widget:
            canvas_widget.yview_scroll(int(-1*(e.delta/120)), "units")
            current_pos = canvas_widget.yview()
            if current_pos[0] <= 0.001:
                canvas_widget.yview_moveto(0)
    
    # Заголовок
    header_frame = tk.Frame(card, bg=colors["card_bg"])
    header_frame.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 12))
    header_frame.grid_columnconfigure(0, weight=1)
    
    title_label = tk.Label(header_frame, text="Визуализация зависимостей",
        font=("Segoe UI", 15, "bold"), bg=colors["card_bg"], 
        fg=colors["accent"], anchor="w")
    title_label.grid(row=0, column=0, sticky="w")
    
    sep = tk.Frame(header_frame, bg=colors["border"], height=1)
    sep.grid(row=1, column=0, sticky="ew", pady=(8, 0))
    
    # Параметры
    input_frame = tk.Frame(card, bg=colors["card_bg"])
    input_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
    
    w_label = tk.Label(input_frame, text="Ширина проводника (мм):", 
            bg=colors["card_bg"], fg=colors["text_secondary"],
            font=("Segoe UI", 10))
    w_label.grid(row=0, column=0, sticky="w", pady=4)
    
    w_entry = tk.Entry(input_frame, bg=colors["content_bg"], 
        fg=colors["text_primary"], insertbackground=colors["text_primary"],
        relief="flat", font=("Segoe UI", 10), width=15)
    w_entry.insert(0, "3.0")
    w_entry.grid(row=0, column=1, sticky="w", padx=10, pady=4)
    
    h_label = tk.Label(input_frame, text="Толщина диэлектрика (мм):", 
            bg=colors["card_bg"], fg=colors["text_secondary"],
            font=("Segoe UI", 10))
    h_label.grid(row=1, column=0, sticky="w", pady=4)
    
    h_entry = tk.Entry(input_frame, bg=colors["content_bg"], 
        fg=colors["text_primary"], insertbackground=colors["text_primary"],
        relief="flat", font=("Segoe UI", 10), width=15)
    h_entry.insert(0, "1.6")
    h_entry.grid(row=1, column=1, sticky="w", padx=10, pady=4)
    
    # Canvas для изображения
    img_canvas = tk.Canvas(card, bg=colors["card_bg"], width=800, height=500,
                          highlightthickness=0)
    img_canvas.grid(row=2, column=0, padx=20, pady=(10, 20))
    
    # Храним ссылку на PhotoImage, чтобы не было удалено GC
    img_canvas._photo = None
    
    status_label = tk.Label(card, text="", bg=colors["card_bg"], fg=colors["text_secondary"],
        font=("Segoe UI", 10), anchor="w")
    status_label.grid(row=3, column=0, sticky="w", padx=20, pady=(0, 16))
    
    # Кнопки
    btn_frame = tk.Frame(input_frame, bg=colors["card_bg"])
    btn_frame.grid(row=2, column=0, columnspan=2, pady=10)
    
    def _render_async(worker):
        status_label.configure(text="Построение графика...")
        
        def _run():
            try:
                png_bytes = worker()
                def _apply():
                    img = Image.open(io.BytesIO(png_bytes))
                    photo = ImageTk.PhotoImage(img)
                    img_canvas.delete("all")
                    img_canvas.create_image(400, 250, image=photo)
                    img_canvas._photo = photo
                    img_canvas._last_png_bytes = png_bytes
                    status_label.configure(text="Готово")
                card.after(0, _apply)
            except Exception:
                logger.exception("Ошибка визуализации")
                card.after(0, lambda: status_label.configure(text="Ошибка построения. Проверьте параметры."))
        
        Thread(target=_run, daemon=True).start()
    
    def show_attenuation():
        try:
            w = float(w_entry.get())
            h = float(h_entry.get())
            _render_async(lambda: _cached_attenuation_png(round(w, 6), round(h, 6)))
        except Exception as e:
            status_label.configure(text=f"Ошибка: {e}")
    
    def show_impedance():
        try:
            h = float(h_entry.get())
            _render_async(lambda: _cached_impedance_png(round(h, 6)))
        except Exception as e:
            status_label.configure(text=f"Ошибка: {e}")
    
    btn1 = tk.Button(btn_frame, text="Затухание vs Частота", 
        bg=colors["accent"], fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2",
        padx=15, pady=6, command=show_attenuation)
    btn1.grid(row=0, column=0, padx=5)
    
    btn2 = tk.Button(btn_frame, text="Z₀ vs Ширина", 
        bg=colors["accent"], fg=colors["text_primary"],
        font=("Segoe UI", 10, "bold"), relief="flat", cursor="hand2",
        padx=15, pady=6, command=show_impedance)
    btn2.grid(row=0, column=1, padx=5)

    def _export_plot_html():
        png = getattr(img_canvas, "_last_png_bytes", None)
        if not png:
            messagebox.showwarning("Отчёт", "Сначала постройте график кнопкой выше.")
            return
        path = filedialog.asksaveasfilename(
            title="Сохранить отчёт с графиком (HTML)",
            defaultextension=".html",
            filetypes=[("HTML", "*.html")],
        )
        if not path:
            return
        inputs = [
            f"Ширина проводника (мм): {w_entry.get()}",
            f"Толщина диэлектрика (мм): {h_entry.get()}",
        ]
        outputs = ["График встроен ниже (PNG внутри HTML)."]
        write_html_report(Path(path), "Отчёт: визуализация", inputs, outputs, png)
        messagebox.showinfo("Отчёт", f"HTML сохранён:\n{path}")

    btn3 = tk.Button(btn_frame, text="Отчёт HTML",
        bg=colors["btn_hover"], fg=colors["text_primary"],
        font=("Segoe UI", 10), relief="flat", cursor="hand2",
        padx=12, pady=6, command=_export_plot_html)
    btn3.grid(row=0, column=2, padx=5)

    # Привязываем прокрутку ко всем элементам карточки
    for widget in (border_wrap, card, header_frame, title_label, sep,
                   input_frame, w_label, h_label, img_canvas, status_label, btn_frame, btn1, btn2, btn3):
        widget.bind("<MouseWheel>", _scroll_handler)
    
    return border_wrap
