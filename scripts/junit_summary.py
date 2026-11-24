"""JUnit XML (pytest --junitxml) → Markdown-таблиця для Job Summary.

    python scripts/junit_summary.py test-results/junit.xml >> "$GITHUB_STEP_SUMMARY"
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "test-results/junit.xml"
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        print(f"## Інтеграційні тести\n\nЗвіт `{path}` не знайдено або пошкоджено: {e}\n")
        return
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = sum(int(s.get("tests", 0)) for s in suites)
    failed = sum(int(s.get("failures", 0)) + int(s.get("errors", 0)) for s in suites)
    skipped = sum(int(s.get("skipped", 0)) for s in suites)
    duration = sum(float(s.get("time", 0)) for s in suites)
    status = "✅" if failed == 0 else "❌"
    lines = [f"## Інтеграційні тести {status}", "",
             f"**{total - failed - skipped} passed**, {failed} failed, {skipped} skipped "
             f"· {duration:.2f} с", "",
             "| Тест | Час, с | Результат |", "|---|---|---|"]
    for case in root.iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            res = "❌ fail"
        elif case.find("skipped") is not None:
            res = "⏭ skip"
        else:
            res = "✅ pass"
        lines.append(f"| `{case.get('name')}` | {float(case.get('time', 0)):.3f} | {res} |")
    print("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
