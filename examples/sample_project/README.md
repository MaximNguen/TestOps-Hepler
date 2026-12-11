# Sample project with autotests

Небольшой учебный проект для демонстрации воркфлоу TestOps: прогон автотестов → разбор → отчёт.

## Что внутри

- `app/calculator.py` — арифметика (`add`, `subtract`, `multiply`, `divide`, `is_even`, `clamp`).
- `app/strings.py` — строки (`slugify`, `is_palindrome`, `word_count`).
- `tests/` — реальные pytest-автотесты (параметризованные, с проверкой ошибок).
- `conftest.py` — добавляет корень проекта в `sys.path`.
- `pytest.ini` — `testpaths = tests`.

## Запуск тестов вручную

Из корня этого проекта:

```powershell
python -m pytest -q
```

Ожидаемо: все тесты зелёные.

## Воркфлоу

В соседнем файле `examples/sample_project_tests.workflow.json` — готовый workflow TestOps:

`Manual trigger -> Run autotests -> Summarize test results -> Build QA report -> Publish report`

Импортируйте его в TestOps, проверьте `projectRoot` у ноды `Run autotests` и нажмите Run.
Отчёт сохранится в `data/reports/sample-project-report.md`.
