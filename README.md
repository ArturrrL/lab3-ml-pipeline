# ЛР №3 — CI/CD-пайплайн ML-сервісу в GitHub Actions

Аудіокласифікатор ключових слів `yes / no / up / down` (CNN на log-Mel, Google Speech Commands) з ЛР №1–2.
Пайплайн `.github/workflows/ml-pipeline.yml` навчає модель у Docker-контейнері, перевіряє її на еталонних
зразках і quality gate, проганяє інтеграційні тести та публікує образ сервісу в GHCR.

```
pull_request / push / workflow_dispatch
        │
        ▼
      lint ──► train ──┬──► verify ─────────────┬──► build-push ──► ghcr.io/<owner>/lab3-ml-pipeline/kws-api
                       │                        │    (лише push у main або ручний запуск з push_image)
                       └──► integration-tests ──┘
        артефакти:  model (train) · report (verify) · test-results (integration-tests)
```

| Подія | Епох | Поріг accuracy | Публікація образу |
|---|---|---|---|
| `pull_request` у `main` | 2 | 85 % | ні |
| `push` у `main` | 10 | 90 % | так (`sha-<commit>`, `latest`) |
| `workflow_dispatch` | з форми (`epochs`) | з форми (`min_accuracy`, 90) | якщо `push_image = true` |

## Структура

```
lab3/
├── .github/workflows/ml-pipeline.yml   # пайплайн
├── src/                                # data, model, train, evaluate, api (з ЛР №2)
├── scripts/
│   ├── benchmark.py                    # latency mean/p50/p95 → JSON
│   ├── verify_model.py                 # перевірка на еталонних зразках
│   ├── make_report.py                  # звіт Markdown + summary.json з метрик
│   └── junit_summary.py                # JUnit XML → Job Summary
├── samples/                            # yes/no/up/down.wav (з тестового набору), expected.json, bad.txt
├── tests/test_api.py                   # інтеграційні тести pytest + requests
├── Dockerfile                          # targets: trainer (навчання в docker run) і runtime
├── requirements-{train,api,dev}.txt
└── Makefile                            # ті самі кроки локально
```

## Локально

```bash
make trainer && make train EPOCHS=2 DATA=/path/to/data   # навчання в контейнері → artifacts/
make runtime && make run                                 # runtime-образ з artifacts/model.pt
make verify bench report test                            # golden samples, latency, звіт, pytest
```

## Образ

```bash
docker pull ghcr.io/arturrrl/lab3-ml-pipeline/kws-api:latest
docker run -d -p 8000:8000 ghcr.io/arturrrl/lab3-ml-pipeline/kws-api:latest
curl -X POST -F "file=@samples/yes.wav" http://localhost:8000/predict
```
