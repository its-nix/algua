"""Contract specs, research windows and the sealed start: the one place these numbers live.

Every study, scorer and loader takes its tick sizes, point values, commissions and window dates
from here. ``SEALED`` is the first futures date only the blind judge may read (rule 3); the
reader in ``algua.markets.minutes`` refuses any later cutoff.
"""

from dataclasses import dataclass
from datetime import date

TRAIN_START = date(2010, 6, 6)
VALIDATION_START = date(2023, 11, 26)
SEALED = date(2024, 11, 26)
MES_START = date(2019, 5, 6)  # the first MES session; S&P history before it is ES
CT, ET = "America/Chicago", "America/New_York"


@dataclass(frozen=True)
class Window:
    """Half-open research windows: train [train_start, validation_start), validation to sealed."""

    train_start: date = TRAIN_START
    validation_start: date = VALIDATION_START
    sealed: date = SEALED

    def __post_init__(self) -> None:
        if not self.train_start < self.validation_start <= self.sealed <= SEALED:
            raise ValueError("windows must be increasing and end by the sealed start")

    def part(self, day: date) -> str | None:
        if self.train_start <= day < self.validation_start:
            return "train"
        return "validation" if self.validation_start <= day < self.sealed else None


RESEARCH = Window()


@dataclass(frozen=True)
class Spec:
    """One tradable contract. ``data`` names the price files it is priced from."""

    root: str
    data: str
    point_usd: float  # USD per 1.0 of price
    tick: float  # price units
    fee: float  # USD commission and fees per contract per side

    def side_cost(self, price: float, ticks: float = 1.0) -> float:
        """Cost of one side as a fraction of one contract's notional at ``price``."""
        return (self.fee / self.point_usd + ticks * self.tick) / price


# Commission: $0.60 a side for micros, $1.50 for full-size contracts (IBKR tiered, with exchange
# fees), as in the 2026-12-13 tests. Slippage is charged in ticks by the caller (one by default).
SPECS = {s.root: s for s in (
    Spec("MES", "MES", 5.0, 0.25, 0.60),
    Spec("MNQ", "NQ", 2.0, 0.25, 0.60),
    Spec("ES", "ES", 50.0, 0.25, 1.50),
    Spec("NQ", "NQ", 20.0, 0.25, 1.50),
    Spec("ZN", "ZN", 1000.0, 1 / 64, 1.50),
    Spec("CL", "CL", 1000.0, 0.01, 1.50),
    Spec("NG", "NG", 10000.0, 0.001, 1.50),
    Spec("GC", "GC", 100.0, 0.10, 1.50),
    Spec("HG", "HG", 25000.0, 0.0005, 1.50),
    Spec("6E", "6E", 125000.0, 0.00005, 1.50),
    Spec("6J", "6J", 12_500_000.0, 0.0000005, 1.50),
)}

# Where each data root's Databento OHLCV-1m CSVs live under the raw root; the first folder that
# exists is used (the Mac and the VPS grew different layouts).
FOLDERS = {
    "MES": ("markets-raw/MES", "mes-raw"),
    "ES": ("markets-raw/ES", "es-raw"),
    "GC": ("markets-raw/GC", "gold-raw"),
}


# File names: Databento's continuous OHLCV-1m exports, except MES, exported one file per contract.
# MES names carry a one-digit year (MESH0 = March 2020); the file's start date disambiguates.
PATTERNS = {"MES": "MES[HMUZ][0-9]_*.csv"}


def folders(data: str) -> tuple[str, ...]:
    return FOLDERS.get(data, (f"markets-raw/{data}",))


def pattern(data: str) -> str:
    return PATTERNS.get(data, f"{data}.v.0_ohlcv-1m_*.csv")
