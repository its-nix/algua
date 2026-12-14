"""Suite-wide isolation: one BLAS thread per worker and no developer ``.env``."""

from __future__ import annotations

import os

# Under ``pytest -n auto`` every worker would otherwise start its own BLAS/Arrow/OpenMP thread pool,
# which made the parallel suite slower than serial. Set before numpy/pyarrow import.
for _var in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "ARROW_DEFAULT_CPU_THREAD_COUNT",
):
    os.environ.setdefault(_var, "1")

import pytest  # noqa: E402

from algua.config.settings import Settings  # noqa: E402


@pytest.fixture(autouse=True)
def _no_repo_dotenv(monkeypatch):
    """pydantic-settings would otherwise read the developer's real ``.env`` from the CWD, which
    silently defeats ``monkeypatch.delenv``."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Pin every ``serial``-marked test to one xdist worker (needs ``--dist loadgroup``)."""
    for item in items:
        if item.get_closest_marker("serial") is not None:
            item.add_marker(pytest.mark.xdist_group("serial"))
