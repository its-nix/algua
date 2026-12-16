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
TIMEOUT, KILL = "15m", 20 * 60  # the script's own limit, and ours in seconds if that one fails
PASSING = (3, 124)  # the seam's exits that pass by themselves: a model at its limit, a timeout
ANSWER = re.compile(r"<<<ANSWER\s*\n(.*?)\n\s*ANSWER>>>", re.S)

Ask = Callable[[str], str]


class NoModel(RuntimeError):
    """No model of the list can answer now."""


class NoAgent(RuntimeError):
    """No model answered, and for one the agent script itself fails: a person has to look."""


class BadAnswer(ValueError):
    """The model answered, but not in the form asked for."""


def asker(models: Sequence[str], logs: Path, seam: Path = SEAM) -> Ask:
    """A function that puts a question to the first of ``models`` that works."""
    logs.mkdir(parents=True, exist_ok=True)

    def ask(question: str) -> str:
        codes = {}
        for model in models:
            with tempfile.TemporaryDirectory() as tmp:
                prompt = Path(tmp) / "question.md"
                prompt.write_text(question + HOW)
                log = logs / f"{re.sub('[^a-z0-9]+', '-', model.lower())}.log"
                try:
                    done = subprocess.run(
                        [str(seam), "--mode", "funnel", "--workdir", tmp, "--prompt-file",
                         str(prompt), "--model", model, "--timeout", TIMEOUT, "--log", str(log)],
                        capture_output=True, text=True, timeout=KILL)
                except subprocess.TimeoutExpired:
                    codes[model] = 124
                    continue
            if done.returncode:  # at its limit, a timeout or a crash: never the idea's fault
                codes[model] = done.returncode
                continue
            found = ANSWER.findall(done.stdout)
            if found and found[-1].strip() != BLANK:
                return found[-1].strip()
            raise BadAnswer(f"{model}: no answer between the marks")
        why = ", ".join(f"{model}: exit {code}" for model, code in codes.items())
        if not set(codes.values()) <= set(PASSING):
            raise NoAgent(f"the agent script fails ({why}); its logs are in {logs}")
        raise NoModel(f"no model can answer now ({why})")

    return ask


BLANK = "your answer"  # our own example, if a model repeats it
HOW = f"""

---
Give your final answer exactly once, between these two marks, each on its own line:

<<<ANSWER
{BLANK}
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
        except (ValueError, LookupError, TypeError, AttributeError) as exc:
            problem = f"\n\nYour last answer was refused: {type(exc).__name__}: {str(exc)[:300]}"
    raise BadAnswer(problem.strip())
