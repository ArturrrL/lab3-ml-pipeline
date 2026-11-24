"""Перевірка моделі на стабільних еталонних зразках (golden samples).

Кожен файл з expected.json надсилається на /predict, отриманий клас порівнюється з очікуваним.
Код виходу 1, якщо хоча б один зразок розпізнано неправильно або сервіс повернув помилку.

    python scripts/verify_model.py --url http://localhost:8000 \
        --expected samples/expected.json --out metrics/verify.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import requests


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--expected", default="samples/expected.json")
    p.add_argument("--samples-dir", default="", help="за замовчуванням — каталог expected.json")
    p.add_argument("--out", default="")
    p.add_argument("--timeout", type=float, default=10.0)
    args = p.parse_args()

    with open(args.expected, encoding="utf-8") as f:
        expected: dict[str, str] = json.load(f)
    samples_dir = args.samples_dir or os.path.dirname(os.path.abspath(args.expected))
    url = args.url.rstrip("/") + "/predict"

    results = []
    for name, want in expected.items():
        row = {"file": name, "expected": want, "predicted": None, "confidence": None, "ok": False}
        try:
            with open(os.path.join(samples_dir, name), "rb") as f:
                r = requests.post(url, files={"file": (name, f, "audio/wav")}, timeout=args.timeout)
            r.raise_for_status()
            body = r.json()
            row.update(predicted=body["label"], confidence=body["confidence"],
                       ok=body["label"] == want)
        except (OSError, requests.RequestException, KeyError, ValueError) as e:
            row["error"] = str(e)
        results.append(row)
        mark = "OK  " if row["ok"] else "FAIL"
        print(f"{mark} {name:<12} expected={want:<6} predicted={row['predicted']!s:<6} "
              f"confidence={row['confidence']}" + (f" error={row['error']}" if "error" in row else ""))

    passed = sum(r["ok"] for r in results)
    summary = {"passed": passed, "total": len(results), "results": results}
    print(f"golden samples: {passed}/{len(results)} passed")
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
    return 0 if passed == len(results) and results else 1


if __name__ == "__main__":
    sys.exit(main())
