# -*- coding: utf-8 -*-
"""Тесты сервиса материалов и схемы JSON."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.material_service import (
    CURRENT_MATERIALS_SCHEMA_VERSION,
    load_materials_json,
    save_materials_json,
    validate_materials_schema,
)


class TestMaterialService(unittest.TestCase):
    def test_schema_version_roundtrip(self):
        data = {
            "schema_version": CURRENT_MATERIALS_SCHEMA_VERSION,
            "dielectrics": [{"name": "T", "epsilon_r": 2.0, "tan_delta": 0.001}],
            "conductors": [],
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.json"
            save_materials_json(p, data)
            loaded = load_materials_json(p)
        self.assertEqual(loaded.get("schema_version"), CURRENT_MATERIALS_SCHEMA_VERSION)
        self.assertEqual(len(loaded["dielectrics"]), 1)

    def test_default_schema_when_missing(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.json"
            p.write_text(
                json.dumps(
                    {"dielectrics": [], "conductors": []},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            loaded = load_materials_json(p)
        self.assertEqual(loaded.get("schema_version"), CURRENT_MATERIALS_SCHEMA_VERSION)

    def test_json_schema_rejects_extra_root_key(self):
        data = {
            "schema_version": CURRENT_MATERIALS_SCHEMA_VERSION,
            "dielectrics": [],
            "conductors": [],
            "unknown": 1,
        }
        with self.assertRaises(ValueError) as ctx:
            validate_materials_schema(data)
        self.assertIn("схеме", str(ctx.exception))

    def test_json_schema_rejects_bad_dielectric(self):
        data = {
            "schema_version": CURRENT_MATERIALS_SCHEMA_VERSION,
            "dielectrics": [{"name": "X", "epsilon_r": 0, "tan_delta": 0}],
            "conductors": [],
        }
        with self.assertRaises(ValueError):
            validate_materials_schema(data)


if __name__ == "__main__":
    unittest.main()
