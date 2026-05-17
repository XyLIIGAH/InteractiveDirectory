"""
Ядро расчётов: модели линий передачи, LC-контур и согласующий трансформатор.

Этот модуль специально держит “математику” отдельно от GUI:
- UI читает ввод, переводит единицы и показывает результат;
- здесь остаются формулы, физические допущения и минимальная валидация.

Примечание по единицам (важно для согласованности):
- частота во всех моделях ожидается в Гц;
- геометрия в текущих моделях в основном задаётся в мм (см. использование в `rf_gui.py`);
- методы, возвращающие длины волн, возвращают метры (как и скорость света c0).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def _require_positive(name: str, value: float) -> None:
    """Единая проверка для параметров, которые по смыслу должны быть строго > 0."""
    if value <= 0:
        raise ValueError(f"{name} must be > 0, got {value}")


class Material:
    """Базовый тип материала (общие поля + удобное представление для отладки)."""
    def __init__(self, name, **params):
        self.name = name
        self.params = params

    def __repr__(self):
        return f"{self.__class__.__name__}('{self.name}')"


class Dielectric(Material):
    """
    Диэлектрик (подложка/изоляция) с макропараметрами.

    - epsilon_r: относительная диэлектрическая проницаемость (безразмерная)
    - tan_delta: тангенс угла диэлектрических потерь (>= 0)
    - mu_r: относительная магнитная проницаемость (обычно ~1)
    """
    def __init__(self, name, epsilon_r, tan_delta, mu_r=1.0, description=""):
        _require_positive("epsilon_r", epsilon_r)
        if tan_delta < 0:
            raise ValueError(f"tan_delta must be >= 0, got {tan_delta}")
        _require_positive("mu_r", mu_r)
        super().__init__(name, epsilon_r=epsilon_r, tan_delta=tan_delta, mu_r=mu_r, description=description)
        self.epsilon_r = epsilon_r
        self.tan_delta = tan_delta
        self.mu_r = mu_r
        self.description = description


class Conductor(Material):
    """
    Проводник (металл) для оценки скин-эффекта и потерь.

    В базе хранится проводимость (См/м). Удельное сопротивление (Ом·м) опционально:
    если оно не задано, вычисляем как 1/σ.
    """
    def __init__(self, name, conductivity, resistivity=None, description=""):
        _require_positive("conductivity", conductivity)
        super().__init__(name, conductivity=conductivity, description=description)
        self.conductivity = conductivity
        self.resistivity = resistivity if resistivity else 1 / conductivity
        self.description = description


class MaterialDatabase:
    """
    Простейшая “в памяти” база материалов, загружаемая из `materials.json`.

    В GUI используется, чтобы:
    - перечислить доступные материалы;
    - подставить диэлектрик/проводник в модели.
    """
    def __init__(self, json_path=None):
        self.dielectrics = {}
        self.conductors = {}
        if json_path:
            self.load_from_json(json_path)

    def load_from_json(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        for d in data.get("dielectrics", []):
            diel = Dielectric(
                d["name"],
                d["epsilon_r"],
                d["tan_delta"],
                d.get("mu_r", 1.0),
                d.get("description", ""),
            )
            self.dielectrics[d["name"]] = diel

        for c in data.get("conductors", []):
            cond = Conductor(
                c["name"],
                c["conductivity"],
                c.get("resistivity"),
                c.get("description", ""),
            )
            self.conductors[c["name"]] = cond

    def get_dielectric(self, name):
        return self.dielectrics.get(name)

    def get_conductor(self, name):
        return self.conductors.get(name)

    def list_dielectrics(self):
        return list(self.dielectrics.keys())

    def list_conductors(self):
        return list(self.conductors.keys())


class TransmissionLine:
    """
    Базовый класс линии передачи.

    Содержит общие константы и “общие” методы:
    - длина волны/фазовая скорость (в простых моделях);
    - потери в диэлектрике по tanδ (инженерная оценка);
    - глубина скин-слоя (для оценки поверхностного сопротивления).
    """
    def __init__(self, dielectric, conductor, frequency):
        _require_positive("frequency", frequency)
        self.dielectric = dielectric
        self.conductor = conductor
        self.frequency = frequency
        # Константы в СИ (округлённые значения достаточно точны для учебных расчётов).
        self.c0 = 3e8
        self.mu0 = 4 * np.pi * 1e-7
        self.eps0 = 8.854e-12

    def wavelength(self):
        return self.c0 / (self.frequency * np.sqrt(self.dielectric.epsilon_r))

    def phase_velocity(self):
        return self.c0 / np.sqrt(self.dielectric.epsilon_r)

    def characteristic_impedance(self):
        raise NotImplementedError

    def attenuation_dielectric(self):
        """
        Оценка диэлектрических потерь (дБ/м) через tanδ.

        Это приближение, полезное как “порядок величины” для сравнения материалов.
        """
        lam = self.wavelength()
        alpha_d = (np.pi * self.dielectric.tan_delta / lam) * np.sqrt(self.dielectric.epsilon_r) * 8.686
        return alpha_d

    def skin_depth(self):
        """Глубина скин-слоя δ (м) для проводника при частоте f."""
        omega = 2 * np.pi * self.frequency
        return np.sqrt(2 / (omega * self.mu0 * self.conductor.conductivity))


class MicrostripLine(TransmissionLine):
    """
    Микрополосковая линия (упрощённая квазистатическая модель).

    Параметры:
    - width, height: геометрия (в GUI используются мм);
    - dielectric: задаёт εr и tanδ;
    - conductor: используется для оценки потерь в металле.
    """
    def __init__(self, dielectric, conductor, frequency, width, height):
        _require_positive("width", width)
        _require_positive("height", height)
        super().__init__(dielectric, conductor, frequency)
        self.width = width
        self.height = height

    def effective_epsilon(self):
        """
        Эффективная εeff для микрополоска.

        Используется классическая аппроксимация через отношение w/h:
        при узкой полоске (w/h <= 1) добавляется эмпирическая поправка.
        """
        w_h = self.width / self.height
        er = self.dielectric.epsilon_r
        if w_h <= 1:
            return (er + 1) / 2 + (er - 1) / 2 * (1 / np.sqrt(1 + 12 / w_h) + 0.04 * (1 - w_h) ** 2)
        return (er + 1) / 2 + (er - 1) / 2 * (1 / np.sqrt(1 + 12 / w_h))

    def characteristic_impedance(self):
        """
        Характеристическое сопротивление Z0 (Ом) по εeff и w/h.

        Формулы кусочные: для w/h<=1 и w/h>1 используются разные аппроксимации.
        """
        w_h = self.width / self.height
        er_eff = self.effective_epsilon()
        if w_h <= 1:
            return (60 / np.sqrt(er_eff)) * np.log(8 / w_h + w_h / 4)
        return (120 * np.pi) / (np.sqrt(er_eff) * (w_h + 1.393 + 0.667 * np.log(w_h + 1.444)))

    def attenuation_conductor(self):
        """
        Оценка потерь в проводнике (дБ/м).

        Здесь используется поверхностное сопротивление Rs ~ sqrt(pi*f*mu0/sigma).
        Важно: ширина в этой формуле переводится из мм в метры (×1e-3).
        """
        rs = np.sqrt(np.pi * self.frequency * self.mu0 / self.conductor.conductivity)
        z0 = self.characteristic_impedance()
        return rs / (z0 * self.width * 1e-3) * 8.686


class CoaxialLine(TransmissionLine):
    """Коаксиальная линия (Z0 через ln(b/a) в логарифме по основанию 10)."""
    def __init__(self, dielectric, conductor, frequency, inner_d, outer_d):
        _require_positive("inner_d", inner_d)
        _require_positive("outer_d", outer_d)
        if outer_d <= inner_d:
            raise ValueError("outer_d must be greater than inner_d")
        super().__init__(dielectric, conductor, frequency)
        self.inner_d = inner_d
        self.outer_d = outer_d

    def characteristic_impedance(self):
        # Классическая формула для коаксиала (приближение через log10(b/a)).
        er = self.dielectric.epsilon_r
        b_a = self.outer_d / self.inner_d
        return (138 / np.sqrt(er)) * np.log10(b_a)

    def attenuation_conductor(self):
        # Потери в металле: перевод диаметров из мм в метры (×1e-3) обязателен.
        rs = np.sqrt(np.pi * self.frequency * self.mu0 / self.conductor.conductivity)
        a = self.inner_d / 2 * 1e-3
        b = self.outer_d / 2 * 1e-3
        z0 = self.characteristic_impedance()
        return rs / (2 * np.pi * z0) * (1 / a + 1 / b) * 8.686


class StripLine(TransmissionLine):
    """
    Симметричная полосковая линия (stripline) в приближённой модели.

    Параметр spacing в UI трактуется как расстояние от полоски до ОДНОЙ земли
    (т.е. половина толщины диэлектрика в симметричной конструкции).
    """
    def __init__(self, dielectric, conductor, frequency, width, spacing):
        _require_positive("width", width)
        _require_positive("spacing", spacing)
        super().__init__(dielectric, conductor, frequency)
        self.width = width
        self.spacing = spacing

    def characteristic_impedance(self):
        # В формуле есть ограничение по диапазону w/b: при больших значениях выражение под корнем
        # становится отрицательным. UI валидирует диапазон w/s, чтобы не попасть в эту область.
        w_b = self.width / self.spacing
        er = self.dielectric.epsilon_r
        if w_b < 0.35:
            return (60 / np.sqrt(er)) * np.log(4 / (np.pi * w_b))
        return (94.15 / np.sqrt(er)) / (w_b + 0.441 * np.sqrt(1 - (w_b - 0.441) ** 2))


class LCCalculator:
    """Статические функции для идеализированного последовательного LC-контура."""
    @staticmethod
    def resonant_frequency(L, C):
        # Идеальная формула: f0 = 1/(2*pi*sqrt(L*C)).
        _require_positive("L", L)
        _require_positive("C", C)
        return 1 / (2 * np.pi * np.sqrt(L * C))

    @staticmethod
    def quality_factor(L, C, R):
        # Для последовательного RLC: Q = ω0*L/R. В этой модели R влияет на Q, но не на f0.
        _require_positive("R", R)
        omega0 = 2 * np.pi * LCCalculator.resonant_frequency(L, C)
        return omega0 * L / R

    @staticmethod
    def bandwidth(f0, Q):
        _require_positive("f0", f0)
        _require_positive("Q", Q)
        return f0 / Q

    @staticmethod
    def inductance_from_f_and_C(f, C):
        _require_positive("f", f)
        _require_positive("C", C)
        return 1 / ((2 * np.pi * f) ** 2 * C)

    @staticmethod
    def capacitance_from_f_and_L(f, L):
        _require_positive("f", f)
        _require_positive("L", L)
        return 1 / ((2 * np.pi * f) ** 2 * L)


class QuarterWaveTransformer:
    """
    Четвертьволновый трансформатор импеданса.

    Модель предполагает согласование на одной частоте: Zt = sqrt(Z1*Z2),
    а длина берётся как λ/4 в среде с εr диэлектрика.
    """
    def __init__(self, Z1, Z2, frequency, dielectric):
        _require_positive("Z1", Z1)
        _require_positive("Z2", Z2)
        _require_positive("frequency", frequency)
        self.Z1 = Z1
        self.Z2 = Z2
        self.frequency = frequency
        self.dielectric = dielectric

    def impedance(self):
        return np.sqrt(self.Z1 * self.Z2)

    def length(self):
        # Возвращаем длину в мм (удобно для PCB), хотя расчёт идёт в метрах.
        c0 = 3e8
        lam = c0 / (self.frequency * np.sqrt(self.dielectric.epsilon_r))
        return (lam / 4) * 1000

