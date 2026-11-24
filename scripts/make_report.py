"""Зведений звіт пайплайна: metrics/*.json + artifacts/metrics.json → summary.json і report.md.

    python scripts/make_report.py --metrics metrics/ --model-metrics artifacts/metrics.json \
        --min-accuracy 90 --out metrics/report.md

Відсутні файли (наприклад, якщо job упав раніше) не є помилкою: у звіті буде «—».
Контекст запуску береться зі стандартних змінних GitHub Actions (GITHUB_SHA, GITHUB_EVENT_NAME, ...).
"""
from __future__ import annotations

import argparse
import json
import os


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def fmt(v, suffix: str = "", digits: int = 2) -> str:
    if v is None or v == "":
        return "—"
    if isinstance(v, float):
        return f"{v:.{digits}f}{suffix}"
    return f"{v}{suffix}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--metrics", default="metrics")
    p.add_argument("--model-metrics", default="artifacts/metrics.json")
    p.add_argument("--min-accuracy", type=float, default=None)
    p.add_argument("--out", default="metrics/report.md")
    args = p.parse_args()

    model = load(args.model_metrics)
    verify = load(os.path.join(args.metrics, "verify.json"))
    latency = load(os.path.join(args.metrics, "latency.json"))
    image = load(os.path.join(args.metrics, "image.json"))

    server = latency.get("server_ms", {})
    client = latency.get("client_ms", {})
    acc = model.get("accuracy")
    gate = None
    if acc is not None and args.min_accuracy is not None:
        gate = acc >= args.min_accuracy

    summary = {
        "commit": os.getenv("GITHUB_SHA", "local")[:7],
        "event": os.getenv("GITHUB_EVENT_NAME", "local"),
        "run_id": os.getenv("GITHUB_RUN_ID"),
        "epochs": model.get("epochs"),
        "accuracy": acc,
        "min_accuracy": args.min_accuracy,
        "quality_gate_passed": gate,
        "val_accuracy": model.get("val_accuracy"),
        "model_size_kb": model.get("model_size_kb"),
        "train_time_s": model.get("train_time_s"),
        "latency_ms": {k: server.get(k) for k in ("mean", "p50", "p95")} if server else None,
        "client_latency_ms": {k: client.get(k) for k in ("mean", "p50", "p95")} if client else None,
        "golden_samples": {"passed": verify.get("passed"), "total": verify.get("total")} if verify else None,
        "image_size_mb": image.get("size_mb"),
    }
    os.makedirs(args.metrics, exist_ok=True)
    with open(os.path.join(args.metrics, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    def ok(flag) -> str:
        return "—" if flag is None else ("✅" if flag else "❌")

    golden_ok = None if not verify else verify.get("passed") == verify.get("total")
    run_url = ""
    if os.getenv("GITHUB_RUN_ID"):
        run_url = (f"{os.getenv('GITHUB_SERVER_URL', 'https://github.com')}/"
                   f"{os.getenv('GITHUB_REPOSITORY')}/actions/runs/{os.getenv('GITHUB_RUN_ID')}")

    md = [
        "## KWS ml-pipeline — звіт перевірки моделі",
        "",
        f"Коміт `{summary['commit']}` · подія `{summary['event']}`"
        + (f" · [запуск]({run_url})" if run_url else ""),
        "",
        "| Метрика | Значення | Статус |",
        "|---|---|---|",
        f"| Епох навчання | {fmt(summary['epochs'])} | |",
        f"| Accuracy (test), % | {fmt(acc)} | {ok(gate)} поріг {fmt(args.min_accuracy)} |",
        f"| Accuracy (val), % | {fmt(summary['val_accuracy'])} | |",
        f"| Розмір моделі, КБ | {fmt(summary['model_size_kb'])} | |",
        f"| Час навчання, с | {fmt(summary['train_time_s'])} | |",
        f"| Latency сервер mean / p50 / p95, мс | {fmt(server.get('mean'))} / {fmt(server.get('p50'))} "
        f"/ {fmt(server.get('p95'))} | |",
        f"| Latency клієнт mean / p95, мс | {fmt(client.get('mean'))} / {fmt(client.get('p95'))} | |",
        f"| Golden samples | {fmt(verify.get('passed'))} / {fmt(verify.get('total'))} | {ok(golden_ok)} |",
        f"| Розмір runtime-образу, МБ | {fmt(summary['image_size_mb'])} | |",
    ]
    if verify.get("results"):
        md += ["", "### Еталонні зразки", "", "| Файл | Очікувано | Передбачено | Confidence | |",
               "|---|---|---|---|---|"]
        for r in verify["results"]:
            md.append(f"| {r['file']} | {r['expected']} | {fmt(r.get('predicted'))} | "
                      f"{fmt(r.get('confidence'), digits=4)} | {ok(r['ok'])} |")
    if model.get("per_class_f1"):
        classes = list(model["per_class_f1"])
        md += ["", "### F1 за класами (test)", "", "| " + " | ".join(classes) + " |",
               "|" + "---|" * len(classes),
               "| " + " | ".join(f"{model['per_class_f1'][c]:.3f}" for c in classes) + " |"]
        if model.get("confusion_matrix"):
            md += ["", "### Матриця помилок (рядки — істинний клас)", "",
                   "| | " + " | ".join(classes) + " |", "|---" * (len(classes) + 1) + "|"]
            for c, row in zip(classes, model["confusion_matrix"], strict=False):
                md.append(f"| **{c}** | " + " | ".join(str(x) for x in row) + " |")
    if model.get("history"):
        md += ["", "<details><summary>Історія навчання</summary>", "", "| Епоха | Loss | Val acc, % |",
               "|---|---|---|"]
        md += [f"| {h['epoch']} | {h['loss']} | {h['val_acc']} |" for h in model["history"]]
        md += ["", "</details>"]
    md.append("")

    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
