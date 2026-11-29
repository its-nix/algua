"""Dated MES market conventions shared by offline simulation and execution planning."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from itertools import pairwise
from zoneinfo import ZoneInfo

_CHICAGO = ZoneInfo("America/Chicago")
_MONTH_CODES = {3: "H", 6: "M", 9: "U", 12: "Z"}
_MINUTE = timedelta(minutes=1)
MES_TICK_SIZE = Decimal("0.25")
MES_MULTIPLIER = 5  # USD per index point
MES_TICK_VALUE_USD = MES_MULTIPLIER * MES_TICK_SIZE
MES_TICK_VALUE_CENTS = int(MES_TICK_VALUE_USD * 100)
_TICKS_PER_POINT = MES_TICK_SIZE.as_integer_ratio()[1]


def mes_price_ticks(price: Decimal) -> int:
    """Exact count of MES ticks in a Decimal price; off-tick and non-finite prices raise."""
    if not isinstance(price, Decimal) or not price.is_finite():
        raise ValueError("MES price must be a finite Decimal")
    # Integer ratios avoid Decimal context rounding of near-tick prices.
    numerator, denominator = price.as_integer_ratio()
    if (numerator * _TICKS_PER_POINT) % denominator:
        raise ValueError("MES price is not on a quarter-point tick")
    return numerator * _TICKS_PER_POINT // denominator


def mes_tick_price(ticks: int) -> Decimal:
    """Exact Decimal index-point price of an integer tick count."""
    if type(ticks) is not int:
        raise ValueError("MES ticks must be an integer")
    return ticks * MES_TICK_SIZE


def mes_wire_price(ticks: int) -> float:
    """IB API float price of an integer tick count (exact for every 32-bit tick count)."""
    if type(ticks) is not int:
        raise ValueError("MES ticks must be an integer")
    return ticks / _TICKS_PER_POINT


def _utc(stamp: datetime) -> datetime:
    if stamp.utcoffset() is None:
        raise ValueError("timestamp requires an explicit timezone")
    return stamp.astimezone(UTC)


def closed_minute_cutoff(decision_time: datetime) -> datetime:
    """Latest UTC minute end eligible for a decision on aligned MES bars."""
    return _utc(decision_time).replace(second=0, microsecond=0)


def _minute(stamp: datetime) -> datetime:
    stamp = _utc(stamp)
    if stamp.second or stamp.microsecond:
        raise ValueError("timestamp must lie on a UTC minute boundary")
    return stamp


@dataclass(frozen=True)
class MESContract:
    """Canonical outright with dated last trade and first ineligible trading date."""

    symbol: str
    expiry: date
    roll_date: date

    def __post_init__(self) -> None:
        code = _MONTH_CODES.get(self.expiry.month)
        if not code or self.symbol != f"MES{code}{self.expiry.year:04}":
            raise ValueError("expected canonical quarterly MES symbol matching expiry")
        if self.roll_date >= self.expiry:
            raise ValueError("roll date must precede last trade")

    @property
    def contract_month(self) -> str:
        """Delivery month as declared to the offline MES importer."""
        return self.expiry.isoformat()[:7]


@dataclass(frozen=True)
class MarketSession:
    """One exchange trade date with an explicit interval and selected outright."""

    trade_date: date
    opens_at: datetime
    closes_at: datetime
    contract: MESContract

    def __post_init__(self) -> None:
        object.__setattr__(self, "opens_at", _minute(self.opens_at))
        object.__setattr__(self, "closes_at", _minute(self.closes_at))
        if self.closes_at.astimezone(_CHICAGO).date() != self.trade_date:
            raise ValueError("close must fall on the exchange trade date")
        if self.closes_at - self.opens_at > timedelta(days=1):
            raise ValueError("MES session exceeds 24 hours")
        if self.opens_at >= self.entry_cutoff:
            raise ValueError("schedule must leave an entry window before closing")
        if self.trade_date >= self.contract.roll_date:
            raise ValueError("contract is ineligible on or after its roll date")

    @property
    def flat_check(self) -> datetime:
        regular = datetime.combine(self.trade_date, time(15), _CHICAGO)
        return min(self.closes_at, regular.astimezone(UTC))

    @property
    def timed_exit(self) -> datetime:
        return self.flat_check - 5 * _MINUTE

    @property
    def entry_expiry(self) -> datetime:
        return self.flat_check - 10 * _MINUTE

    @property
    def entry_cutoff(self) -> datetime:
        return self.flat_check - 15 * _MINUTE

    def allows_entry(self, stamp: datetime) -> bool:
        return self.opens_at <= _utc(stamp) < self.entry_cutoff


@dataclass(frozen=True)
class MarketSchedule:
    """Sparse, explicit schedule. An absent trade date or instant fails closed."""

    sessions: tuple[MarketSession, ...]

    def __init__(self, sessions: Iterable[MarketSession]) -> None:
        rows = tuple(sorted(sessions, key=lambda row: row.opens_at))
        if len({row.trade_date for row in rows}) != len(rows):
            raise ValueError("duplicate exchange trade date")
        contracts = {row.contract for row in rows}
        if len({contract.symbol for contract in contracts}) != len(contracts):
            raise ValueError("conflicting expiry or roll date for one MES symbol")
        if any(later.opens_at < earlier.closes_at for earlier, later in pairwise(rows)):
            raise ValueError("overlapping market sessions")
        object.__setattr__(self, "sessions", rows)

    def on(self, trade_date: date) -> MarketSession:
        for row in self.sessions:
            if row.trade_date == trade_date:
                return row
        raise ValueError(f"missing market schedule for {trade_date}")

    def at(self, stamp: datetime) -> MarketSession:
        instant = _utc(stamp)
        for row in self.sessions:
            if row.opens_at <= instant < row.closes_at:
                return row
        raise ValueError(f"no market session contains {instant}")

    def select_contract(
        self,
        as_of: datetime,
        previous: MESContract | None,
        positions: int,
        working_orders: int,
        unresolved_submissions: int,
    ) -> MESContract:
        """Resolve the session-start selection from whole-account reconciled counts."""
        instant = _utc(as_of)
        row = self.at(instant)
        selected = row.contract
        counts = (positions, working_orders, unresolved_submissions)
        if any(type(count) is not int or count < 0 for count in counts):
            raise ValueError("contract selection requires known nonnegative integer counts")
        if previous != selected:
            if instant != row.opens_at:
                raise ValueError("contract change is only eligible at session open")
            if any(counts):
                raise ValueError("contract change requires a quiescent account")
        return selected


@dataclass(frozen=True)
class MinuteBar:
    """Raw outright OHLC in index points over [start, end), labeled by exchange date."""

    session: MarketSession
    contract: MESContract
    start: datetime
    end: datetime
    source: str
    source_timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "start", _minute(self.start))
        object.__setattr__(self, "end", _minute(self.end))
        object.__setattr__(self, "source_timestamp", _utc(self.source_timestamp))
        if self.end - self.start != _MINUTE:
            raise ValueError("bar interval must be exactly one UTC minute")
        if self.start < self.session.opens_at or self.end > self.session.closes_at:
            raise ValueError("bar interval outside its exchange session")
        if (
            not isinstance(self.contract, MESContract)
            or self.session.trade_date > self.contract.expiry
        ):
            raise ValueError("bar must name a dated MES contract that has not expired")
        if (
            self.contract.symbol == self.session.contract.symbol
            and self.contract != self.session.contract
        ):
            raise ValueError("bar and session disagree on the same contract identity")
        if not self.source.strip():
            raise ValueError("bar source is required")
        for price in (self.open, self.high, self.low, self.close):
            if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
                raise ValueError("MES prices must be finite positive decimal index points")
            try:
                mes_price_ticks(price)
            except ValueError:
                raise ValueError("MES prices must be quarter-point ticks") from None
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("open and close must be within the low/high range")
        if type(self.volume) is not int or self.volume < 0:
            raise ValueError("volume must be a nonnegative integer contract count")


def _fixture_row(day: date, contract: MESContract, close: time = time(16)) -> MarketSession:
    opens_at = datetime.combine(day - timedelta(days=1), time(17), _CHICAGO)
    closes_at = datetime.combine(day, close, _CHICAGO)
    return MarketSession(day, opens_at, closes_at, contract)


def fixture_schedule() -> MarketSchedule:
    """Reviewed offline examples only. Dates outside these rows require a dated schedule."""
    march25 = MESContract("MESH2025", date(2025, 3, 21), date(2025, 3, 17))
    march26 = MESContract("MESH2026", date(2026, 3, 20), date(2026, 3, 16))
    june26 = MESContract("MESM2026", date(2026, 6, 18), date(2026, 6, 15))
    december26 = MESContract("MESZ2026", date(2026, 12, 18), date(2026, 12, 14))
    return MarketSchedule(
        (
            _fixture_row(date(2025, 1, 8), march25),
            _fixture_row(date(2025, 1, 9), march25, time(8, 30)),
            _fixture_row(date(2026, 3, 6), march26),
            _fixture_row(date(2026, 3, 9), march26),
            _fixture_row(date(2026, 3, 13), march26),
            _fixture_row(date(2026, 3, 16), june26),
            _fixture_row(date(2026, 11, 25), december26),
        )
    )
