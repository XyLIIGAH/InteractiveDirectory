"""
Сервис материалов: загрузка/сохранение базы, валидация по JSON Schema, импорт/экспорт.

Зачем отдельный сервис, а не “всё в GUI”:
- правила формата `materials.json` централизованы (schema + проверка);
- импорты/экспорты (CSV/JSON) не размазываются по UI-коду;
- сообщения об ошибках получаются стабильные и понятные.
"""

from __future__ import annotations

import json
import csv
from pathlib import Path
from typing import Dict, Any

import jsonschema

from core.rf_calculations import MaterialDatabase
from resource_manager import materials_schema_path

CURRENT_MATERIALS_SCHEMA_VERSION = 1

_SCHEMA_CACHE: dict | None = None


def _materials_json_schema() -> dict:
    """
    Ленивая загрузка JSON Schema.

    Схема читается один раз и кэшируется в памяти — это ускоряет повторные проверки
    при редактировании базы материалов из UI.
    """
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is None:
        path = materials_schema_path()
        if not path.is_file():
            raise FileNotFoundError(f"Не найден materials.schema.json: {path}")
        _SCHEMA_CACHE = json.loads(path.read_text(encoding="utf-8"))
    return _SCHEMA_CACHE


def validate_materials_schema(data: Dict[str, Any]) -> None:
    """Проверяет `materials.json` на соответствие схеме и выдаёт читаемую ошибку."""
    if not isinstance(data, dict):
        raise ValueError("materials.json должен быть JSON-объектом")
    try:
        jsonschema.validate(instance=data, schema=_materials_json_schema())
    except jsonschema.ValidationError as exc:
        loc = " → ".join(str(p) for p in (exc.path or ()))
        msg = exc.message
        raise ValueError(f"Файл не соответствует схеме ({loc}): {msg}") from exc


def load_material_database(path: Path) -> MaterialDatabase:
    """Загружает `materials.json` и возвращает объект `MaterialDatabase`."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    validate_materials_schema(data)
    return MaterialDatabase(path)


def load_materials_json(path: Path) -> Dict[str, Any]:
    """
    Загружает JSON как “сырую” структуру dict и добавляет `schema_version`, если его нет.

    Это удобно для старых файлов: UI сможет их открыть, а при сохранении версия схемы
    будет проставлена явно.
    """
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    data = dict(raw)
    data.setdefault("schema_version", CURRENT_MATERIALS_SCHEMA_VERSION)
    validate_materials_schema(data)
    return data


def save_materials_json(path: Path, data: Dict[str, Any]) -> None:
    """
    Сохраняет базу материалов в JSON.

    `ensure_ascii=False` нужен для кириллицы в названиях (например “Медь (Cu)”).
    """
    out = dict(data)
    out["schema_version"] = CURRENT_MATERIALS_SCHEMA_VERSION
    validate_materials_schema(out)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


def export_materials_csv(path: Path, data: Dict[str, Any]) -> None:
    """
    Экспортирует материалы в CSV (разделитель `;`, кодировка UTF-8 с BOM).

    BOM (`utf-8-sig`) выбран, чтобы Excel на Windows корректно открывал кириллицу.
    """
    validate_materials_schema(data)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["type", "name", "epsilon_r", "tan_delta", "mu_r", "conductivity", "resistivity", "description"])
        for d in data["dielectrics"]:
            writer.writerow([
                "dielectric",
                d.get("name", ""),
                d.get("epsilon_r", ""),
                d.get("tan_delta", ""),
                d.get("mu_r", 1.0),
                "",
                "",
                d.get("description", ""),
            ])
        for c in data["conductors"]:
            writer.writerow([
                "conductor",
                c.get("name", ""),
                "",
                "",
                "",
                c.get("conductivity", ""),
                c.get("resistivity", ""),
                c.get("description", ""),
            ])


def import_materials_csv(path: Path) -> Dict[str, Any]:
    """
    Импортирует CSV в структуру `materials.json`.

    Ожидается тот же формат, что генерирует `export_materials_csv`.
    Неизвестные строки/типы пропускаются (чтобы файл можно было руками править).
    """
    result: Dict[str, Any] = {"schema_version": CURRENT_MATERIALS_SCHEMA_VERSION, "dielectrics": [], "conductors": []}
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            row_type = (row.get("type") or "").strip().lower()
            if row_type == "dielectric":
                result["dielectrics"].append(
                    {
                        "name": row.get("name", "").strip(),
                        "epsilon_r": float(row.get("epsilon_r") or 0),
                        "tan_delta": float(row.get("tan_delta") or 0),
                        "mu_r": float(row.get("mu_r") or 1.0),
                        "description": row.get("description", "").strip(),
                    }
                )
            elif row_type == "conductor":
                conductivity = float(row.get("conductivity") or 0)
                item = {
                    "name": row.get("name", "").strip(),
                    "conductivity": conductivity,
                    "description": row.get("description", "").strip(),
                }
                resistivity_raw = row.get("resistivity")
                if resistivity_raw not in (None, ""):
                    item["resistivity"] = float(resistivity_raw)
                result["conductors"].append(item)
    validate_materials_schema(result)
    return result

