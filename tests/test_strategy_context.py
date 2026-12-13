from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

import algua.models as models
from algua.backtest.context import target_weights
from algua.contracts.model_types import (
    ModelHandle,
    ModelRef,
    ModelVersion,
    compute_provenance_digest,
)
from algua.contracts.strategy_context import AsOfContext, AsOfView, validate_score_output
from algua.contracts.types import CapacityLimit, ExecutionContract
from algua.models import get_version_with_bytes, register
from algua.portfolio.construction import equal_weight_positive
from algua.portfolio.overlays import OverlaySpec, get_overlay_policy
from algua.strategies.base import LoadedStrategy, StrategyConfig
from algua.strategies.context_inputs import build_context
from algua.strategies.loader import StrategyNotFound, _resolve_model_handle


def _bars() -> pd.DataFrame:
    index = pd.DatetimeIndex(
        [
            "2025-01-02T00:00:00Z",
            "2025-01-02T00:00:00Z",
            "2025-01-03T00:00:00Z",
            "2025-01-03T00:00:00Z",
        ],
        name="timestamp",
    )
    frame = pd.DataFrame(
        {
            "symbol": ["A", "B", "A", "B"],
            "open": [10.0, 20.0, 1000.0, 2000.0],
            "high": [11.0, 21.0, 1001.0, 2001.0],
            "low": [9.0, 19.0, 999.0, 1999.0],
            "close": [10.0, 20.0, 1000.0, 2000.0],
            "adj_close": [10.0, 20.0, 1000.0, 2000.0],
            "volume": [100.0, 100.0, 100.0, 100.0],
        },
        index=index,
    )
    return frame.sort_values(["timestamp", "symbol"])


def _news() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "source": ["fixture", "fixture"],
            "article_id": ["visible", "future"],
            "symbol": ["A", "B"],
            "published_at": pd.to_datetime(
                ["2025-01-01T12:00:00Z", "2025-01-02T12:00:00Z"], utc=True
            ),
            "knowable_at": pd.to_datetime(
                ["2025-01-01T12:00:00Z", "2025-01-02T12:00:00Z"], utc=True
            ),
            "headline": ["visible", "FUTURE_SENTINEL"],
            "url": [None, None],
            "body": [None, None],
            "retracted": [False, False],
        }
    ).sort_values(["symbol", "source", "article_id", "knowable_at"]).reset_index(drop=True)


def _model_ref(tmp_path) -> ModelRef:
    version = register(
        "fixture-ranker",
        json.dumps({"A": 0.25, "B": -0.25}).encode(),
        training_snapshot_id="synthetic-training-fixture",
        training_as_of="2025-01-01T00:00:00Z",
        code_hash="fixture-code",
        hyperparameters={"nested": {"depth": 1}},
        seed=7,
        eval_report={"fixture": {"verified": True}},
        root=tmp_path / "models",
    )
    return version.as_ref()


@pytest.mark.parametrize(
    "scores, message",
    [
        (pd.Series([1.0, 2.0], index=["A", "A"]), "duplicate"),
        (pd.Series({"A": float("nan")}), "finite"),
        (pd.Series({"OUTSIDE": 1.0}), "outside"),
        (pd.Series({"A": 1.0 + 2.0j}), "real numeric"),
        (pd.Series({"A": True}), "real numeric"),
        (pd.Series({"A": "1.0"}), "real numeric"),
    ],
)
def test_invalid_scores_fail_closed(scores, message):
    with pytest.raises(ValueError, match=message):
        validate_score_output(scores, ("A", "B"))


def test_context_defensively_copies_frames_and_nested_model_metadata(tmp_path):
    bars = _bars()
    news = _news()
    ref = _model_ref(tmp_path)
    decision = datetime.fromisoformat("2025-01-02T00:00:00+00:00")
    bars = bars.loc[[pd.Timestamp(decision)]]
    news = news.loc[news["knowable_at"] <= decision]
    version, raw = get_version_with_bytes(ref.name, ref.version, root=tmp_path / "models")
    context = AsOfContext(
        decision_ts=decision,
        first_decision_ts=decision,
        universe=("A", "B"),
        features={
            "bars": AsOfView(kind="bars", as_of=decision, snapshot_id="bars-fixture", frame=bars),
            "news": AsOfView(kind="news", as_of=decision, snapshot_id="news-fixture", frame=news),
        },
        models={"ranker": ModelHandle(version, raw)},
    )
    bars.loc[:, "adj_close"] = -1.0
    news.loc[:, "headline"] = "mutated source"
    read_bars = context.features["bars"].frame
    read_bars.loc[:, "adj_close"] = -2.0
    read_news = context.features["news"].frame
    read_news.loc[:, "headline"] = "mutated read"
    read_model = context.models["ranker"]
    read_model.version.hyperparameters["nested"]["depth"] = 999
    read_model.version.eval_report["fixture"]["verified"] = False

    assert set(context.features["news"].frame["headline"]) == {"visible"}
    assert context.features["bars"].frame["adj_close"].tolist() == [10.0, 20.0]
    assert context.models["ranker"].version.hyperparameters["nested"]["depth"] == 1
    assert context.models["ranker"].version.eval_report["fixture"]["verified"] is True


def test_context_defensively_copies_nested_frame_object_cells():
    decision = datetime.fromisoformat("2025-01-02T00:00:00+00:00")
    nested = {"sentences": ["original"]}
    news = _news().iloc[[0]].copy()
    news["body"] = pd.Series([nested], dtype="object")
    view = AsOfView(
        kind="news",
        as_of=decision,
        snapshot_id="news-fixture",
        frame=news,
    )
    context = AsOfContext(
        decision_ts=decision,
        first_decision_ts=decision,
        universe=("A",),
        features={"news": view},
        models={},
    )

    nested["sentences"].append("source mutation")
    first_read = context.features["news"].frame
    first_read.iloc[0]["body"]["sentences"].append("read mutation")

    assert context.features["news"].frame.iloc[0]["body"] == {"sentences": ["original"]}


@pytest.mark.parametrize("tamper", ["bytes", "provenance"])
def test_direct_context_construction_rejects_unverified_model_handle(tamper):
    import hashlib

    artifact = b"verified"
    digest = hashlib.sha256(artifact).hexdigest()[:16]
    hyperparameters = {"nested": {"depth": 1}}
    provenance = compute_provenance_digest(
        digest=digest,
        training_snapshot_id="fixture",
        training_as_of="2025-01-01T00:00:00Z",
        code_hash="fixture-code",
        hyperparameters=hyperparameters,
        seed=1,
        eval_report={"ok": True},
    )
    version = ModelVersion(
        name="direct",
        version=1,
        digest=digest,
        created_at="",
        training_snapshot_id="fixture",
        training_as_of="2025-01-01T00:00:00Z",
        code_hash="fixture-code",
        hyperparameters=hyperparameters,
        seed=1,
        eval_report={"ok": True},
        provenance_digest=provenance,
    )
    if tamper == "bytes":
        handle = ModelHandle(version=version, artifact_bytes=b"forged")
    else:
        handle = ModelHandle(
            version=replace(version, hyperparameters={"nested": {"depth": 99}}),
            artifact_bytes=artifact,
        )
    bars = _bars().loc[[pd.Timestamp("2025-01-02T00:00:00Z")]]
    view = AsOfView(
        kind="bars",
        as_of=datetime.fromisoformat("2025-01-02T00:00:00+00:00"),
        snapshot_id="bars-fixture",
        frame=bars,
    )
    with pytest.raises(ValueError, match="model (artifact|provenance)"):
        AsOfContext(
            decision_ts=datetime.fromisoformat("2025-01-02T00:00:00+00:00"),
            first_decision_ts=datetime.fromisoformat("2025-01-02T00:00:00+00:00"),
            universe=("A", "B"),
            features={"bars": view},
            models={"direct": handle},
        )


def test_direct_context_construction_rejects_model_trained_after_first_decision(tmp_path):
    root = tmp_path / "models"
    late = register(
        "late-ranker",
        json.dumps({"A": 1.0}).encode(),
        training_snapshot_id="synthetic-training-fixture",
        training_as_of="2025-01-05T00:00:00Z",
        code_hash="fixture-code",
        root=root,
    )
    version, raw = get_version_with_bytes(late.name, late.version, root=root)
    decision = datetime.fromisoformat("2025-01-02T00:00:00+00:00")
    bars = _bars().loc[[pd.Timestamp(decision)]]
    view = AsOfView(kind="bars", as_of=decision, snapshot_id="bars-fixture", frame=bars)
    with pytest.raises(ValueError, match="after the first decision"):
        AsOfContext(
            decision_ts=decision,
            first_decision_ts=decision,
            universe=("A", "B"),
            features={"bars": view},
            models={"late": ModelHandle(version, raw)},
        )


def test_build_context_refuses_missing_required_news():
    # A missing pinned model cannot reach build_context: LoadedStrategy refuses needs_model
    # without a resolved handle at construction (algua/strategies/base.py).
    config = StrategyConfig(
        name="needs",
        universe=["A", "B"],
        execution=ExecutionContract(rebalance_frequency="1d"),
        construction="equal_weight_positive",
        needs_news=True,
    )
    strategy = LoadedStrategy(
        config=config,
        strategy_interface="context_v1",
        score_fn=lambda context: pd.Series({"A": 1.0}),
        construct_fn=equal_weight_positive,
    )
    decision = pd.Timestamp("2025-01-02T00:00:00Z")
    with pytest.raises(ValueError, match=r"missing required feature modalities: \['news'\]"):
        build_context(
            strategy,
            decision_ts=decision,
            first_decision_ts=decision,
            universe=("A", "B"),
            bars=_bars().loc[[decision]],
            bars_snapshot_id="bars-fixture",
            fundamentals=None,
            fundamentals_snapshot_id=None,
            news=None,
            news_snapshot_id=None,
        )


@pytest.mark.parametrize(
    "kind, frame",
    [
        ("bars", _bars()),
        ("news", _news()),
    ],
)
def test_direct_context_construction_rejects_future_bearing_view(kind, frame):
    decision = datetime.fromisoformat("2025-01-02T00:00:00+00:00")
    view = AsOfView(
        kind=kind,
        as_of=decision,
        snapshot_id=f"{kind}-fixture",
        frame=frame,
    )
    with pytest.raises(ValueError, match="future"):
        AsOfContext(
            decision_ts=decision,
            first_decision_ts=decision,
            universe=("A", "B"),
            features={kind: view},
            models={},
        )


@pytest.mark.parametrize(
    "kind, frame, message",
    [
        ("news", _news().drop(columns="knowable_at"), "requires knowable_at"),
        (
            "news",
            _news().iloc[[0]].assign(knowable_at=pd.to_datetime(["NaT"], utc=True)),
            "must not be null",
        ),
        (
            "bars",
            _bars().iloc[[0]].set_axis(
                pd.DatetimeIndex([pd.NaT], tz="UTC", name="timestamp"), axis="index"
            ),
            "must not contain NaT",
        ),
    ],
)
def test_direct_context_construction_rejects_unknown_temporal_values(kind, frame, message):
    decision = datetime.fromisoformat("2025-01-02T00:00:00+00:00")
    view = AsOfView(
        kind=kind,
        as_of=decision,
        snapshot_id=f"{kind}-fixture",
        frame=frame,
    )

    with pytest.raises(ValueError, match=message):
        AsOfContext(
            decision_ts=decision,
            first_decision_ts=decision,
            universe=("A", "B"),
            features={kind: view},
            models={},
        )


def test_legacy_backtest_preserves_signal_construction_overlay_and_capacity():
    overlay = OverlaySpec(
        policy="trailing_stop",
        params={"lookback": 2, "stop_pct": 0.1, "cooldown_bars": 0},
    )
    config = StrategyConfig(
        name="legacy",
        universe=["A", "B"],
        execution=ExecutionContract(
            rebalance_frequency="1d",
            capacity=CapacityLimit(
                reference_aum=1000.0,
                max_participation_rate=0.01,
                adv_window_bars=1,
            ),
        ),
        construction="equal_weight_positive",
        overlays=[overlay],
        feature_lookback=2,
    )
    loaded = LoadedStrategy(
        config=config,
        signal_fn=lambda view, params: pd.Series({"A": 1.0, "B": 1.0}),
        construct_fn=equal_weight_positive,
        overlay_fns=(get_overlay_policy("trailing_stop"),),
    )
    bars = _bars()
    bars.loc[(bars.index == pd.Timestamp("2025-01-03T00:00:00Z")) & (bars["symbol"] == "A"),
             ["open", "high", "low", "close", "adj_close"]] = [8.0, 8.0, 8.0, 8.0, 8.0]
    bars.loc[(bars.index == pd.Timestamp("2025-01-03T00:00:00Z")) & (bars["symbol"] == "B"),
             ["open", "high", "low", "close", "adj_close"]] = [20.0, 20.0, 20.0, 20.0, 20.0]
    weights = target_weights(
        loaded,
        decision_ts=bars.index.max(),
        universe=config.universe,
        bars=bars,
        fundamentals=None,
        news=None,
        inputs=None,
    )
    pd.testing.assert_series_equal(weights, loaded.construct(loaded.signal(bars), bars))
    assert weights.to_dict() == {"A": 0.0, "B": 0.02}


def _model_config(ref: ModelRef) -> StrategyConfig:
    return StrategyConfig(
        name="fixture", universe=["A", "B"],
        execution=ExecutionContract(rebalance_frequency="1d"),
        construction="equal_weight_positive", needs_model=True, model_ref=ref,
    )


@pytest.mark.parametrize(("fault", "message"), [
    ("bytes", "artifact was modified"),
    ("reference", "pinned model_ref does not match"),
    ("provenance", "provenance digest mismatch"),
])
def test_loader_rejects_tampered_model_bytes_pin_or_provenance(
    tmp_path, monkeypatch, fault, message,
):
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    ref = _model_ref(tmp_path)
    root = tmp_path / "models"
    if fault == "bytes":
        version, _ = get_version_with_bytes(ref.name, ref.version, root=root)
        assert version.artifact_path is not None
        Path(version.artifact_path).write_bytes(b"tampered")
    elif fault == "reference":
        ref = replace(ref, digest="0" * 16)
    else:
        manifest = root / ref.name / "manifest.jsonl"
        row = json.loads(manifest.read_text())
        row["hyperparameters"]["nested"]["depth"] = 99
        manifest.write_text(json.dumps(row) + "\n")
    with pytest.raises(StrategyNotFound, match=message):
        _resolve_model_handle("fixture", _model_config(ref))


def test_loader_resolves_declared_model_pin_with_one_verified_read(tmp_path, monkeypatch):
    monkeypatch.setenv("ALGUA_DATA_DIR", str(tmp_path))
    ref = _model_ref(tmp_path)

    calls = []

    def read(name, version):
        calls.append((name, version))
        return get_version_with_bytes(name, version)

    monkeypatch.setattr(models, "get_version_with_bytes", read)
    handle = _resolve_model_handle("fixture", _model_config(ref))

    assert calls == [(ref.name, ref.version)]
    assert handle.version.as_ref() == ref
    assert json.loads(handle.artifact_bytes) == {"A": 0.25, "B": -0.25}
