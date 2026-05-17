# Changelog

## 0.2.0

- Слои: `core`, `services`, пакет `ui`, единый `resource_manager`.
- Материалы: `schema_version` в JSON, валидация по **JSON Schema** (`materials.schema.json`, пакет `jsonschema`), импорт/экспорт CSV, редактирование из UI; при первом запуске `.exe` — копия `materials.json` в `%LOCALAPPDATA%\SpravochnikRF\`.
- Калькуляторы: коаксиал и полосковая линия в разделе «Линии передачи»; четвертьволновый трансформатор в «Калькулятор»; общий модуль `services/input_helpers.py`; расширенная валидация LC.
- Документация: `docs/how-to-interpret.md`; версия и номер сборки в заголовке окна (`BUILD_NUMBER.txt`, CI).
- Иконка окна и `.exe`: `app.ico`; `.gitignore` для `build/` и `dist/`; релизы по тегам `v*` (GitHub Releases).
- Отчёты расчётов: TXT и HTML (с встраиванием графика при наличии).
- Кэш графиков и фоновое построение; логирование в файл в пользовательском каталоге для frozen-сборки.
- Метаданные Windows для `Справочник.exe` через `version_info.txt`; в бандл добавлен `VERSION.txt`.
- Тесты: `tests/test_rf_calculations.py`, `tests/test_material_service.py`.
- CI: GitHub Actions — тесты и сборка EXE (см. `.github/workflows/build-exe.yml`).
