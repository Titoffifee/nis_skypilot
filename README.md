# SkyPilot: выбор ресурсов с ограничением числа машин

[Задание P17](https://distsys.ru/osukhoroslov/nis2/src/branch/main/project-tasks/p17-skypilot.md). Участники: Фёдор Александрович Титов, Дмитрий Витальевич Пугачев, Дмитрий Александрович Лубсанов.

[Описание проекта](nis/project.md) · [План эксперимента](nis/experiment-plan.md) · [Отчёт КТ-1](nis/checkpoints/01.md) · [Отчёт КТ-2](nis/checkpoints/02.md)

## Структура

- [src/skypilot_bench](src/skypilot_bench) — код оптимизатора и экспериментов.
- [checks](src/skypilot_bench/checks) — примеры и проверочные запуски.
- [tests](tests) — модульные тесты.
- [nis/data](nis/data) — ручные входные примеры.
- [nis/evidence](nis/evidence) — результаты проверок, пробной серии КТ-2 и запись демонстрации.

В [оптимизатор SkyPilot](src/skypilot_bench/patches/capacity.patch) добавлены ограничения на количество машин и частичное размещение. Сначала ILP максимизирует число размещённых задач, затем минимизирует стоимость. Greedy также допускает частичное размещение. В этой версии поддерживаются независимые CPU-задачи и одна машина на задачу.

## Установка

Команды выполняются из корня репозитория. Нужны Git, Make и Python 3.12.

```bash
git init nis/skypilot
git -C nis/skypilot remote add origin https://github.com/skypilot-org/skypilot.git
git -C nis/skypilot fetch --depth 1 origin fff7b16adc0cad0626afbbcfa469d4704978d4e8
git -C nis/skypilot checkout --detach FETCH_HEAD
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-skypilot.txt
```

## Запуск примера

Пример с шестью задачами. Известный ответ: все шесть размещены за 9,90.

```bash
make demo
```

Команда читает сохранённый вход, строит план и сравнивает его с полным перебором. В [результатах](nis/evidence) сохраняются вход, назначения, статус решателя, проверка ограничений и метрики.

## Пробная серия

50 задач, два набора, дефицит 0/50%. Для каждого набора — три входа с seed 100, 101 и 102. Всего 12 запусков Joint с лимитом 30 секунд на каждый.

```bash
make pilot
```

Команда сохраняет входы и планы, а затем строит сводную таблицу.

Посмотреть запись запуска можно через `asciinema`:

```bash
asciinema play nis/evidence/kt2-demo.cast
```

Есть и [текстовая версия записи](nis/evidence/kt2-demo.txt).

## Проверки

```bash
make test
```

Команда запускает модульные тесты и сравнивает адаптированный ILP с полным перебором: 14 примеров и 30 случайных входов. Проверяем число размещённых задач и стоимость. Все проверки выполняются локально, без облачных машин.

## Дополнительные параметры

Для другого окружения можно задать `PYTHON` и `SKYPILOT_BENCH_SOURCE`, для другой папки результатов — `OUTPUT_DIR`:

```bash
make demo PYTHON=python3.12 SKYPILOT_BENCH_SOURCE=../skypilot OUTPUT_DIR=results
```

Свой вход и лимит времени можно передать напрямую после активации окружения:

```bash
source .venv/bin/activate
python -m skypilot_bench.run \
  --input nis/data/capacity-six-jobs.json \
  --output results/run.json --time-limit 30
```

Для малого входа добавьте `--check-oracle`, чтобы сравнить результат с перебором.

Построение сводной таблицы из уже сохранённого журнала:

```bash
python -m skypilot_bench.summarize \
  --input nis/evidence/kt2-pilot-raw.json \
  --output-json nis/evidence/kt2-pilot-summary.json \
  --output-md nis/evidence/kt2-pilot-summary.md
```

Замер времени и памяти на Linux или macOS:

```bash
python -m skypilot_bench.checks.profile --repeats 3 --output results/profile.json
```

## Проверка кода

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
```
