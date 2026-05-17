"""UI layer: виджеты разделов приложения (тонкая обёртка над модулями экрана)."""

from rf_gui import (
    create_calculator_content,
    create_materials_content,
    create_transmission_lines_content,
)
from visualization import create_visualization_card

__all__ = [
    "create_calculator_content",
    "create_materials_content",
    "create_transmission_lines_content",
    "create_visualization_card",
]
