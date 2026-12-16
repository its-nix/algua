"""One question to a model, through the agent seam, with every tool switched off.

The model gets text and gives text back: it never sees a file, the ledger, a price or a sign-in.
"""

import json
import re
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

SEAM = Path(__file__).resolve().parents[2] / ".opencode" / "scripts" / "run_agent.sh"
DOWN = 3  # the seam's exit code for a model that cannot answer now
TIMEOUT = "15m"
ANSWER = re.compile(r"<<<ANSWER\s*\n(.*?)\n\s*ANSWER>>>", re.S)

Ask = Callable[[str], str]


class NoModel(RuntimeError):
    """No model of the list can answer now."""


class BadAnswer(ValueError):
    """The model answered, but not in the form asked for."""


def asker(models: Sequence[str], logs: Path, seam: Path = SEAM) -> Ask:
    """A function that puts a question to the first of ``models`` that works."""
    logs.mkdir(parents=True, exist_ok=True)

    def ask(question: str) -> str:
        for model in models:
            with tempfile.TemporaryDirectory() as tmp:
                prompt = Path(tmp) / "question.md"
                prompt.write_text(question + HOW)
                log = logs / f"{re.sub('[^a-z0-9]+', '-', model.lower())}.log"
                done = subprocess.run(
                    [str(seam), "--mode", "funnel", "--workdir", tmp, "--prompt-file", str(prompt),
                     "--model", model, "--timeout", TIMEOUT, "--log", str(log)],
                    capture_output=True, text=True)
            if done.returncode == DOWN:
                continue
            found = ANSWER.findall(done.stdout)
            if done.returncode == 0 and found:
                return found[-1].strip()
            raise BadAnswer(f"{model}: exit {done.returncode}, no answer between the marks")
        raise NoModel(f"none of {list(models)} can answer now")

    return ask


HOW = """

---
Give your final answer exactly once, between these two marks, each on its own line:

<<<ANSWER
your answer
ANSWER>>>
"""


def ask_json(ask: Ask, question: str, check: Callable[[Any], None], tries: int = 3) -> Any:
    """An answer that is JSON and passes ``check``; a wrong one is sent back with the reason."""
    problem = ""
    for _ in range(tries):
        try:
            text = ask(question + problem)
            answer = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text))
            check(answer)
            return answer
        except (ValueError, KeyError, TypeError) as exc:  # BadAnswer and bad JSON are ValueErrors
            problem = f"\n\nYour last answer was refused: {type(exc).__name__}: {str(exc)[:300]}"
    raise BadAnswer(problem.strip())
