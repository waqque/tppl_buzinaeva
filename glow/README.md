# Интерпретатор Glow

Интерпретатор языка Glow для управления линейкой RGB-светодиодов на Python (только стандартная библиотека).

## Файлы

- `main.py` - запуск из командной строки (симуляция и работа с устройством через `client.py`)
- `client.py` - отправка кадров на устройство/эмулятор
- `simulator.py` - эмулятор устройства (`READY`, проверка кадров `F` + `8*RRGGBB`, ответы `OK`/`ERR`)
- `glow_lang/` - лексер, парсер, семантика и интерпретатор
- `examples/` - примеры программ (`blink.glow`, `runner.glow`)
- `tests/test_glow.py` - тесты
- `Makefile` - команды для установки, запуска, тестов и очистки

## Ограничения

- Количество светодиодов: от 1 (для устройства и `--frames` - от 1 до 8)
- Яркость: 0..100%
- Максимальный `wait`: 3 600 000 ms (1 час)
- Максимальный `repeat` и общее число шагов: 1 000 000

## Запуск

Симуляция:

```bash
cd glow
python main.py examples/blink.glow
python main.py examples/blink.glow --frames
```

С эмулятором через `socat` (Linux / WSL):

```bash
socat -d -d PTY,raw,echo=0 PTY,raw,echo=0
python3 simulator.py /dev/pts/12
python3 client.py /dev/pts/13
python3 main.py examples/blink.glow --device /dev/pts/13
```

## Тесты

```bash
cd glow
pip install -r requirements.txt
python -m pytest --cov=. --cov-branch --cov-report=term-missing tests/
```

## Makefile

```bash
cd glow
make install   # установить pytest и pytest-cov
make run       # запустить examples/blink.glow
make frames    # вывести кадры для examples/blink.glow
make test      # запустить тесты
make coverage  # тесты с отчетом покрытия
make clean     # удалить кэши и .coverage
```
