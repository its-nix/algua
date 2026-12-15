"""Turn daily portfolio weights into returns and costs, moved here from the lab.

Convention: weights row t is decided with data up to session t's close and earns session t's
close to session t+1's close. Rows are labelled by the decision session (``Book``); ``Book.daily``
relabels them by the session the return is earned in, for ``score.summary``.

Missing or untradable weights are zero, and gross exposure is capped at 1 so results compare
across studies. Costs are basis points per side on every change of position, and a position held
into a roll session pays a round trip. Pure arithmetic: no data access, no ledger writes.
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd

from algua.scoring import checks
from algua.scoring.score import Daily


def forward(close: pd.DataFrame) -> pd.DataFrame:
    return close.shift(-1) / close - 1


def tradable(close: pd.DataFrame, traded: pd.DataFrame, min_dollar_volume: float = 0.0
             ) -> pd.DataFrame:
    """A 20-session median ``traded`` value (USD) of at least ``min_dollar_volume`` (5 sessions
    minimum), and a price."""
    liquid = traded.rolling(20, min_periods=5).median() >= min_dollar_volume
    return liquid & close.notna()


def clean(weights: pd.DataFrame, close: pd.DataFrame, traded: pd.DataFrame,
          min_dollar_volume: float = 0.0) -> pd.DataFrame:
    """Missing or illiquid weights are zero; gross exposure is capped at 1."""
    w = weights.reindex(index=close.index, columns=close.columns)
    w = w.astype(float).fillna(0.0).where(tradable(close, traded, min_dollar_volume), 0.0)
    gross = w.abs().sum(axis=1)
    return w.div(gross.where(gross > 1, 1.0), axis=0)


@dataclass(frozen=True, eq=False)
class Book:
    """Per decision session: gross return, cost at 1x, and the session the return is earned."""

    gross: pd.Series
    cost: pd.Series
    exposure: pd.Series
    earned: pd.Series

    def net(self, cost_mult: float = 1.0) -> pd.Series:
        return self.gross - self.cost * cost_mult

    def train(self, validation_start: date) -> pd.Series:
        """Rows whose return is earned before validation starts (no boundary bleed). Keyed on the
        earned session, so it equals the lab's ``train_mask`` (next session < start)."""
        return self.earned.dt.date < validation_start

    def validation(self, validation_start: date) -> pd.Series:
        """Rows decided on or after validation start. The row decided on the last train session
        and earned in validation is in neither window."""
        return pd.Series(self.gross.index.date >= validation_start, index=self.gross.index)

    def daily(self) -> Daily:
        return Daily.of(self.earned.dt.date, self.gross, self.cost, self.exposure > 0)


def book(w: pd.DataFrame, close: pd.DataFrame, cost_bps: float,
         roll: pd.DataFrame | None = None) -> Book:
    fwd = forward(close)
    live = fwd.notna().any(axis=1)  # the last session has no forward return
    gross = (w * fwd.fillna(0.0)).sum(axis=1)
    turnover = w.diff().abs().sum(axis=1)
    turnover.iloc[0] = w.iloc[0].abs().sum()
    cost = turnover * cost_bps / 1e4
    if roll is not None:
        into = roll.shift(-1, fill_value=False).reindex_like(w).fillna(False)
        cost = cost + (w.abs() * into).sum(axis=1) * 2 * cost_bps / 1e4
    earned = pd.Series(w.index, index=w.index).shift(-1)
    return Book(gross[live], cost[live], w.abs().sum(axis=1)[live], earned[live])


def placebo(w: pd.DataFrame, close: pd.DataFrame, rows: pd.Series, seed: int) -> float:
    """``checks.placebo_p`` on the ``rows`` (``Book.train``) of the gross book. Every train row
    is live, so these are the lab's ``train_mask`` rows of ``w``."""
    keep = rows.reindex(w.index, fill_value=False).to_numpy()
    positions = w[keep].to_numpy()
    fwd = forward(close)[keep].fillna(0.0).to_numpy()
    observed = checks.sharpe((positions * fwd).sum(axis=1))
    return checks.placebo_p(positions, fwd, observed, seed)
