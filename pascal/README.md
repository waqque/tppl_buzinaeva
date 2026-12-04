# Интерпретатор Pascal

Интерпретатор упрощенной версии языка Pascal на Python.

## Файлы

- `main.py` - запуск из командной строки
- `interpreter/errors.py` - класс ошибок `PascalError`
- `interpreter/lexer.py` - лексический анализ
- `interpreter/parser.py` - синтаксический анализ 
- `interpreter/interpreter.py` - вычисление выражений и области видимости
- `tests/test_main.py` - тесты

## Запуск

```bash
cd pascal
python main.py path/to/program.pas
```

Пример на готовом файле:

```bash
python main.py example.pas
```

Вывод:

```json
{"x": 11, "y": 2}
```

При ошибке сообщение выводится в `stderr` в формате `<файл>:<строка>:<столбец>: <категория>: <сообщение>`, код возврата `1`.

## Тесты

```bash
pip install -r requirements.txt
python -m pytest tests/
python -m pytest --cov=. --cov-branch --cov-report=term-missing tests/
```
