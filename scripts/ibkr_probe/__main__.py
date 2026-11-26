"""Run synthetic B1 cards from the repo root with python -m scripts.ibkr_probe."""

import argparse
import json
from collections import Counter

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
        results = []
        for trace in scenarios():
            if any(
                getattr(args, k) and getattr(args, k) != trace[k]
                for k in ("case", "side", "variant")
            ):
                continue
            result = replay(trace)
            result["expected_verdict"] = trace["expected_verdict"]
            result["matched_expectation"] = (
                result["verdict"] == trace["expected_verdict"] and result["response"] != "fail"
            )
            if args.include_trace:
                result["trace"] = trace
            results.append(result)
        if not results:
            raise ValueError("no matching synthetic variant")
    except (ValueError, argparse.ArgumentError) as exc:
        print(json.dumps({"source": "simulated", "error": str(exc)}))
        return 2
    passed = all(r["matched_expectation"] for r in results)
    print(
        json.dumps(
            {
                "source": "simulated",
                "paper_capture": "unrun",
                "harness": "pass" if passed else "fail",
                "simulated_verdicts": dict(Counter(r["verdict"] for r in results)),
                "results": results,
            }
        )
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
