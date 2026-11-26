"""Run synthetic B1 cards from the repo root with python -m scripts.ibkr_probe."""

import argparse
import json
from collections import Counter

from .coverage import discrepancies, required, selected
from .expectations import assess
from .replay import replay
from .scenarios import scenarios


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, exit_on_error=False)
    parser.add_argument("--case", choices=[f"P{i:02d}" for i in range(1, 14)])
    parser.add_argument("--side", choices=["long", "short"])
    parser.add_argument("--variant")
    parser.add_argument("--include-trace", action="store_true")
    try:
        args, unknown = parser.parse_known_args()
        if unknown:
            raise ValueError("unrecognized arguments")
        filters = (args.case, args.variant, args.side)
        expected = required(filters)
        if not expected:
            raise ValueError("no matching synthetic variant")
        results = []
        observed = []
        for trace in scenarios():
            key = (trace["case"], trace["variant"], trace["side"])
            if not selected(key, filters):
                continue
            observed.append(key)
            if key not in expected:
                continue
            result = replay(trace)
            verdict, errors = assess(trace, result)
            result.update(
                expected_verdict=verdict, expectation_errors=errors, matched_expectation=not errors
            )
            if args.include_trace:
                result["trace"] = trace
            results.append(result)
        coverage = discrepancies(expected, observed)
    except (ValueError, argparse.ArgumentError) as exc:
        print(json.dumps({"source": "simulated", "error": str(exc)}))
        return 2
    passed = not any(coverage.values()) and all(r["matched_expectation"] for r in results)
    print(
        json.dumps(
            {
                "source": "simulated",
                "paper_capture": "unrun",
                "harness": "pass" if passed else "fail",
                "simulated_verdicts": dict(Counter(r["verdict"] for r in results)),
                "coverage_errors": coverage,
                "results": results,
            }
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
