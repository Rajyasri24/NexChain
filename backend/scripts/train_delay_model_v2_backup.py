from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from typing import Any

import lightgbm as lgb
import mlflow
import numpy as np
import optuna
import pandas as pd
import polars as pl
from catboost import CatBoostRegressor
from sklearn.metrics import (
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)

SOURCE_DOI = "10.17632/8gx2fvg2k6.5"
ORDER_DATE = "order date (DateOrders)"
ORDER_ID = "Order Id"
TARGET_SOURCE = "Days for shipping (real)"
SCHEDULED = "Days for shipment (scheduled)"
CANCEL_STATUS = "Delivery Status"

# Leakage-safe order-time features only. These are all known at order confirmation.
RAW_NUMERIC = [
    SCHEDULED,
    "Order Item Quantity",
    "Sales",
    "Order Item Discount",
    "Order Item Discount Rate",
    "Order Item Product Price",
    "Order Item Total",
    "Product Price",
]
RAW_CATEGORICAL = [
    "Shipping Mode",
    "Market",
    "Customer Segment",
    "Type",
    "Order Region",
    "Order Country",
    "Order State",
    "Category Name",
    "Department Name",
]

DERIVED_NUMERIC = [
    "order_month_sin",
    "order_month_cos",
    "order_dow_sin",
    "order_dow_cos",
    "order_hour_sin",
    "order_hour_cos",
    "is_weekend",
]
DERIVED_CATEGORICAL = [
    "order_month",
    "order_quarter",
    "order_dow",
    "order_hour_bucket",
    "region_mode",
    "country_mode",
    "category_mode",
    "department_mode",
    "market_mode",
]

FEATURES = RAW_NUMERIC + RAW_CATEGORICAL + DERIVED_NUMERIC + DERIVED_CATEGORICAL
CATEGORICAL_FEATURES = RAW_CATEGORICAL + DERIVED_CATEGORICAL
NUMERIC_FEATURES = RAW_NUMERIC + DERIVED_NUMERIC

# Explicitly forbidden as predictors. Some are outcome variables; others become known only later.
FORBIDDEN_PREDICTORS = [
    "Days for shipping (real)",
    "Delivery Status",
    "Late_delivery_risk",
    "shipping date (DateOrders)",
    "Order Status",
]


def _metric_bundle(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0.0, 4.0)
    err = np.abs(y_true - y_pred)
    actual_late = y_true > 0.0
    predicted_late = y_pred >= 0.5
    rounded_true = np.rint(y_true).astype(int)
    rounded_pred = np.rint(y_pred).astype(int)
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(mean_squared_error(y_true, y_pred) ** 0.5),
        "r2": float(r2_score(y_true, y_pred)),
        "within_6h_pct": float((err <= 0.25).mean() * 100.0),
        "within_12h_pct": float((err <= 0.5).mean() * 100.0),
        "within_24h_pct": float((err <= 1.0).mean() * 100.0),
        "rounded_exact_day_pct": float((rounded_true == rounded_pred).mean() * 100.0),
        "late_precision": float(precision_score(actual_late, predicted_late, zero_division=0)),
        "late_recall": float(recall_score(actual_late, predicted_late, zero_division=0)),
        "late_f1": float(f1_score(actual_late, predicted_late, zero_division=0)),
        "mean_error_days": float(np.mean(y_pred - y_true)),
    }


def _bootstrap_mae_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    order_ids: np.ndarray,
    n_boot: int = 300,
    seed: int = 42,
) -> dict[str, float]:
    # Cluster bootstrap by order ID so repeated order-item rows move together.
    rng = np.random.default_rng(seed)
    unique_orders = np.unique(order_ids)
    grouped: dict[Any, np.ndarray] = {
        oid: np.flatnonzero(order_ids == oid) for oid in unique_orders
    }
    maes: list[float] = []
    for _ in range(n_boot):
        sampled_orders = rng.choice(unique_orders, size=len(unique_orders), replace=True)
        idx = np.concatenate([grouped[oid] for oid in sampled_orders])
        maes.append(float(mean_absolute_error(y_true[idx], y_pred[idx])))
    lo, hi = np.percentile(maes, [2.5, 97.5])
    return {"mae_ci95_low": float(lo), "mae_ci95_high": float(hi)}


def _prepare_frame(frame: pd.DataFrame) -> pd.DataFrame:
    for col in RAW_NUMERIC + [TARGET_SOURCE]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame[ORDER_ID] = pd.to_numeric(frame[ORDER_ID], errors="coerce")
    frame[ORDER_DATE] = pd.to_datetime(frame[ORDER_DATE], errors="coerce")

    for col in RAW_CATEGORICAL:
        frame[col] = frame[col].astype("string").str.strip().replace({"": pd.NA})

    # Remove canceled records because they do not represent completed shipment outcomes.
    frame[CANCEL_STATUS] = frame[CANCEL_STATUS].astype("string").str.strip()
    frame = frame[~frame[CANCEL_STATUS].str.lower().eq("shipping canceled")].copy()

    required_non_null = RAW_NUMERIC + RAW_CATEGORICAL + [TARGET_SOURCE, ORDER_DATE, ORDER_ID]
    frame = frame.dropna(subset=required_non_null).copy()

    # Basic plausibility checks. These are data-quality filters, not model rules.
    frame = frame[
        (frame[TARGET_SOURCE] >= 0)
        & (frame[SCHEDULED] >= 0)
        & (frame["Order Item Quantity"] > 0)
        & (frame["Sales"] >= 0)
        & (frame["Order Item Discount Rate"].between(0, 1, inclusive="both"))
    ].copy()

    if frame.empty:
        raise ValueError("No valid rows remain after DataCo cleaning.")

    dt = frame[ORDER_DATE]
    frame["order_month"] = dt.dt.month.astype("Int64").astype("string")
    frame["order_quarter"] = dt.dt.quarter.astype("Int64").astype("string")
    frame["order_dow"] = dt.dt.dayofweek.astype("Int64").astype("string")
    frame["order_hour_bucket"] = (dt.dt.hour // 4).astype("Int64").astype("string")
    frame["is_weekend"] = (dt.dt.dayofweek >= 5).astype(float)

    frame["order_month_sin"] = np.sin(2 * np.pi * dt.dt.month / 12.0)
    frame["order_month_cos"] = np.cos(2 * np.pi * dt.dt.month / 12.0)
    frame["order_dow_sin"] = np.sin(2 * np.pi * dt.dt.dayofweek / 7.0)
    frame["order_dow_cos"] = np.cos(2 * np.pi * dt.dt.dayofweek / 7.0)
    frame["order_hour_sin"] = np.sin(2 * np.pi * dt.dt.hour / 24.0)
    frame["order_hour_cos"] = np.cos(2 * np.pi * dt.dt.hour / 24.0)

    def combine(a: str, b: str) -> pd.Series:
        return frame[a].astype("string") + "__" + frame[b].astype("string")

    frame["region_mode"] = combine("Order Region", "Shipping Mode")
    frame["country_mode"] = combine("Order Country", "Shipping Mode")
    frame["category_mode"] = combine("Category Name", "Shipping Mode")
    frame["department_mode"] = combine("Department Name", "Shipping Mode")
    frame["market_mode"] = combine("Market", "Shipping Mode")

    # LightGBM gets true categorical dtypes rather than arbitrary hash/integer codes.
    for col in CATEGORICAL_FEATURES:
        frame[col] = frame[col].astype("category")

    return frame


def load_dataset(csv_path: str) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, pd.Series, np.ndarray, dict]:
    read_cols = list(dict.fromkeys(
        RAW_NUMERIC
        + RAW_CATEGORICAL
        + [TARGET_SOURCE, ORDER_DATE, ORDER_ID, CANCEL_STATUS]
    ))
    frame = (
        pl.scan_csv(
            csv_path,
            infer_schema_length=10000,
            ignore_errors=True,
            encoding="utf8-lossy",
        )
        .select(read_cols)
        .collect()
        .to_pandas()
    )
    raw_rows = len(frame)
    canceled_rows = int(frame[CANCEL_STATUS].astype("string").str.lower().eq("shipping canceled").sum())
    frame = _prepare_frame(frame)

    signed_delay = (
        frame[TARGET_SOURCE].to_numpy(dtype=float)
        - frame[SCHEDULED].to_numpy(dtype=float)
    )
    clipped_delay = np.maximum(signed_delay, 0.0)

    # DataCo delay-day values are discrete; retain float representation for regression.
    clipped_delay = np.clip(clipped_delay, 0.0, 4.0)
    signed_delay = np.clip(signed_delay, -2.0, 4.0)

    audit = {
        "raw_rows": int(raw_rows),
        "canceled_rows_removed": int(canceled_rows),
        "rows_after_cleaning": int(len(frame)),
        "clipped_target_zero_pct": float((clipped_delay == 0).mean() * 100.0),
        "clipped_target_mean": float(clipped_delay.mean()),
        "signed_target_mean": float(signed_delay.mean()),
        "target_min": float(clipped_delay.min()),
        "target_max": float(clipped_delay.max()),
    }
    return (
        frame[FEATURES].copy(),
        clipped_delay,
        signed_delay,
        frame[ORDER_DATE].copy(),
        frame[ORDER_ID].to_numpy(),
        audit,
    )


def temporal_group_split(
    X: pd.DataFrame,
    y_clip: np.ndarray,
    y_signed: np.ndarray,
    dates: pd.Series,
    order_ids: np.ndarray,
) -> dict[str, Any]:
    order_frame = pd.DataFrame({"order_id": order_ids, "date": dates})
    order_frame = order_frame.groupby("order_id", as_index=False)["date"].min().sort_values("date", kind="stable")
    unique_orders = order_frame["order_id"].to_numpy()
    n_orders = len(unique_orders)
    train_end = int(n_orders * 0.70)
    val_end = int(n_orders * 0.85)
    if train_end < 100 or val_end <= train_end or n_orders - val_end < 50:
        raise ValueError("Dataset is too small for grouped temporal 70/15/15 split.")

    train_orders = set(unique_orders[:train_end].tolist())
    val_orders = set(unique_orders[train_end:val_end].tolist())
    test_orders = set(unique_orders[val_end:].tolist())

    train_idx = np.flatnonzero(np.isin(order_ids, list(train_orders)))
    val_idx = np.flatnonzero(np.isin(order_ids, list(val_orders)))
    test_idx = np.flatnonzero(np.isin(order_ids, list(test_orders)))

    def info(idx: np.ndarray) -> tuple[str, str]:
        d = dates.iloc[idx]
        return str(d.min()), str(d.max())

    tr0, tr1 = info(train_idx)
    va0, va1 = info(val_idx)
    te0, te1 = info(test_idx)

    split_info = {
        "method": "order_grouped_temporal_70_15_15",
        "train_rows": int(len(train_idx)),
        "validation_rows": int(len(val_idx)),
        "test_rows": int(len(test_idx)),
        "train_orders": int(len(train_orders)),
        "validation_orders": int(len(val_orders)),
        "test_orders": int(len(test_orders)),
        "train_start": tr0,
        "train_end": tr1,
        "validation_start": va0,
        "validation_end": va1,
        "test_start": te0,
        "test_end": te1,
    }

    def pack(idx: np.ndarray) -> dict[str, Any]:
        return {
            "X": X.iloc[idx].reset_index(drop=True),
            "y_clip": y_clip[idx],
            "y_signed": y_signed[idx],
            "order_ids": order_ids[idx],
        }

    return {"train": pack(train_idx), "val": pack(val_idx), "test": pack(test_idx), "info": split_info}


def _lgb_model(params: dict[str, Any], seed: int = 42) -> lgb.LGBMRegressor:
    return lgb.LGBMRegressor(
        **params,
        random_state=seed,
        n_jobs=2,
        verbosity=-1,
    )


def tune_lightgbm(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    trials: int,
) -> tuple[dict[str, Any], optuna.Study]:
    def objective(trial: optuna.Trial) -> float:
        params = {
            "objective": trial.suggest_categorical("objective", ["regression_l1", "huber"]),
            "n_estimators": trial.suggest_int("n_estimators", 250, 800),
            "learning_rate": trial.suggest_float("learning_rate", 0.015, 0.08, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 15, 80),
            "max_depth": trial.suggest_int("max_depth", 4, 10),
            "min_child_samples": trial.suggest_int("min_child_samples", 30, 220),
            "subsample": trial.suggest_float("subsample", 0.75, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.70, 1.0),
            "reg_alpha": trial.suggest_float("reg_alpha", 0.0, 1.5),
            "reg_lambda": trial.suggest_float("reg_lambda", 0.0, 3.0),
        }
        model = _lgb_model(params)
        model.fit(
            X_train,
            y_train,
            categorical_feature=CATEGORICAL_FEATURES,
            eval_set=[(X_val, y_val)],
            eval_metric="l1",
            callbacks=[lgb.early_stopping(50, verbose=False)],
        )
        pred = np.clip(model.predict(X_val), 0.0, 4.0)
        return float(mean_absolute_error(y_val, pred))

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=42))
    study.optimize(objective, n_trials=trials, show_progress_bar=False)
    return study.best_params, study


def _cat_frame(X: pd.DataFrame) -> pd.DataFrame:
    out = X.copy()
    for col in CATEGORICAL_FEATURES:
        out[col] = out[col].astype("string").fillna("UNKNOWN").astype(str)
    return out


def tune_catboost(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_val: pd.DataFrame,
    y_val: np.ndarray,
    trials: int,
) -> tuple[dict[str, Any], optuna.Study]:
    Xtr = _cat_frame(X_train)
    Xva = _cat_frame(X_val)
    cat_idx = [Xtr.columns.get_loc(c) for c in CATEGORICAL_FEATURES]

    def objective(trial: optuna.Trial) -> float:
        params = {
            "iterations": trial.suggest_int("iterations", 350, 900),
            "depth": trial.suggest_int("depth", 5, 9),
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.10, log=True),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1.0, 12.0, log=True),
            "random_strength": trial.suggest_float("random_strength", 0.0, 1.5),
            "subsample": trial.suggest_float("subsample", 0.75, 1.0),
        }
        model = CatBoostRegressor(
            **params,
            loss_function="MAE",
            eval_metric="MAE",
            random_seed=42,
            thread_count=2,
            bootstrap_type="Bernoulli",
            allow_writing_files=False,
            verbose=False,
        )
        model.fit(
            Xtr,
            y_train,
            cat_features=cat_idx,
            eval_set=(Xva, y_val),
            early_stopping_rounds=50,
            verbose=False,
        )
        pred = np.clip(model.predict(Xva), 0.0, 4.0)
        return float(mean_absolute_error(y_val, pred))

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=43))
    study.optimize(objective, n_trials=trials, show_progress_bar=False)
    return study.best_params, study


def fit_catboost(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    params: dict[str, Any],
    X_eval: pd.DataFrame | None = None,
    y_eval: np.ndarray | None = None,
) -> CatBoostRegressor:
    Xtr = _cat_frame(X_train)
    cat_idx = [Xtr.columns.get_loc(c) for c in CATEGORICAL_FEATURES]
    model = CatBoostRegressor(
        **params,
        loss_function="MAE",
        eval_metric="MAE",
        random_seed=42,
        thread_count=2,
        bootstrap_type="Bernoulli",
        allow_writing_files=False,
        verbose=False,
    )
    kwargs: dict[str, Any] = {}
    if X_eval is not None and y_eval is not None:
        kwargs["eval_set"] = (_cat_frame(X_eval), y_eval)
        kwargs["early_stopping_rounds"] = 50
    model.fit(Xtr, y_train, cat_features=cat_idx, verbose=False, **kwargs)
    return model


def mode_mean_baseline(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_eval: pd.DataFrame,
) -> np.ndarray:
    # A much stronger honest baseline than a single global median.
    global_mean = float(np.mean(y_train))
    temp = pd.DataFrame({"Shipping Mode": X_train["Shipping Mode"].astype("string"), "y": y_train})
    mode_mean = temp.groupby("Shipping Mode", observed=False)["y"].mean().to_dict()
    return X_eval["Shipping Mode"].astype("string").map(mode_mean).fillna(global_mean).to_numpy(dtype=float)


def main() -> None:
    parser = argparse.ArgumentParser(description="Leakage-aware NexChain DataCo delay-model benchmark v3.")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--lgb-trials", type=int, default=18)
    parser.add_argument("--cat-trials", type=int, default=12)
    parser.add_argument("--bootstrap", type=int, default=300)
    args = parser.parse_args()

    X, y_clip, y_signed, dates, order_ids, audit = load_dataset(args.csv)
    split = temporal_group_split(X, y_clip, y_signed, dates, order_ids)
    tr, va, te = split["train"], split["val"], split["test"]

    baseline_val_pred = mode_mean_baseline(tr["X"], tr["y_clip"], va["X"])
    baseline_val = _metric_bundle(va["y_clip"], baseline_val_pred)

    # Tune both tree-boosting families only on the training/validation periods.
    lgb_params, _ = tune_lightgbm(tr["X"], tr["y_clip"], va["X"], va["y_clip"], args.lgb_trials)
    cat_params, _ = tune_catboost(tr["X"], tr["y_clip"], va["X"], va["y_clip"], args.cat_trials)

    candidates: dict[str, dict[str, Any]] = {}

    lgb_clip = _lgb_model(lgb_params)
    lgb_clip.fit(tr["X"], tr["y_clip"], categorical_feature=CATEGORICAL_FEATURES)
    pred = np.clip(lgb_clip.predict(va["X"]), 0.0, 4.0)
    candidates["lightgbm_clipped"] = {"metrics": _metric_bundle(va["y_clip"], pred)}

    lgb_signed = _lgb_model(lgb_params)
    lgb_signed.fit(tr["X"], tr["y_signed"], categorical_feature=CATEGORICAL_FEATURES)
    pred = np.clip(lgb_signed.predict(va["X"]), 0.0, 4.0)
    candidates["lightgbm_signed_then_clipped"] = {"metrics": _metric_bundle(va["y_clip"], pred)}

    cat_clip = fit_catboost(tr["X"], tr["y_clip"], cat_params)
    pred = np.clip(cat_clip.predict(_cat_frame(va["X"])), 0.0, 4.0)
    candidates["catboost_clipped"] = {"metrics": _metric_bundle(va["y_clip"], pred)}

    cat_signed = fit_catboost(tr["X"], tr["y_signed"], cat_params)
    pred = np.clip(cat_signed.predict(_cat_frame(va["X"])), 0.0, 4.0)
    candidates["catboost_signed_then_clipped"] = {"metrics": _metric_bundle(va["y_clip"], pred)}

    # Select only from validation data. Tie-breaker rewards tighter 12-hour performance.
    selected = min(
        candidates,
        key=lambda name: (
            candidates[name]["metrics"]["mae"],
            -candidates[name]["metrics"]["within_12h_pct"],
        ),
    )

    X_dev = pd.concat([tr["X"], va["X"]], ignore_index=True)
    y_dev_clip = np.concatenate([tr["y_clip"], va["y_clip"]])
    y_dev_signed = np.concatenate([tr["y_signed"], va["y_signed"]])

    baseline_test_pred = mode_mean_baseline(X_dev, y_dev_clip, te["X"])
    baseline_test = _metric_bundle(te["y_clip"], baseline_test_pred)

    root = Path(__file__).resolve().parents[1]
    artifact_dir = root / "model_artifacts"
    artifact_dir.mkdir(exist_ok=True)

    if selected.startswith("lightgbm"):
        train_target = y_dev_signed if "signed" in selected else y_dev_clip
        final_model = _lgb_model(lgb_params)
        final_model.fit(X_dev, train_target, categorical_feature=CATEGORICAL_FEATURES)
        test_pred = np.clip(final_model.predict(te["X"]), 0.0, 4.0)
        final_model.booster_.save_model(str(artifact_dir / "delay_model_v3.txt"))
        shutil.copyfile(artifact_dir / "delay_model_v3.txt", artifact_dir / "delay_model.txt")
        artifact_name = "delay_model_v3.txt"
        model_family = "lightgbm"
    else:
        train_target = y_dev_signed if "signed" in selected else y_dev_clip
        final_model = fit_catboost(X_dev, train_target, cat_params)
        test_pred = np.clip(final_model.predict(_cat_frame(te["X"])), 0.0, 4.0)
        final_model.save_model(str(artifact_dir / "delay_model_v3.cbm"))
        artifact_name = "delay_model_v3.cbm"
        model_family = "catboost"

    test_metrics = _metric_bundle(te["y_clip"], test_pred)
    test_metrics.update(_bootstrap_mae_ci(te["y_clip"], test_pred, te["order_ids"], n_boot=args.bootstrap))

    rel_vs_mode = (
        (baseline_test["mae"] - test_metrics["mae"]) / baseline_test["mae"] * 100.0
        if baseline_test["mae"] > 0 else 0.0
    )

    by_mode: dict[str, dict[str, float]] = {}
    test_mode = te["X"]["Shipping Mode"].astype("string").to_numpy()
    for mode in sorted(pd.unique(test_mode).tolist()):
        idx = np.flatnonzero(test_mode == mode)
        if len(idx):
            by_mode[str(mode)] = {
                "rows": int(len(idx)),
                "mae": float(mean_absolute_error(te["y_clip"][idx], test_pred[idx])),
            }

    manifest = {
        "dataset": {
            "name": "DataCo SMART Supply Chain for Big Data Analysis",
            "doi": SOURCE_DOI,
            **audit,
        },
        "prediction_time": "order_confirmation",
        "business_target": "positive shipment fulfilment delay duration in days",
        "target_formula": "max(Days for shipping (real) - Days for shipment (scheduled), 0)",
        "important_semantics": "DataCo does not provide final delivery timestamp; this predicts shipment/fulfilment delay, not last-mile GPS arrival delay.",
        "forbidden_predictors": FORBIDDEN_PREDICTORS,
        "features": FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "split": split["info"],
        "validation": {
            "shipping_mode_mean_baseline": baseline_val,
            **{name: item["metrics"] for name, item in candidates.items()},
        },
        "selected_model": selected,
        "selected_family": model_family,
        "artifact": artifact_name,
        "lightgbm_params": lgb_params,
        "catboost_params": cat_params,
        "test": {
            "shipping_mode_mean_baseline": baseline_test,
            "selected": test_metrics,
            "relative_mae_improvement_vs_mode_baseline_pct": float(rel_vs_mode),
            "by_shipping_mode": by_mode,
        },
        "notes": [
            "Canceled shipments are excluded because they do not represent completed shipment outcomes.",
            "Order ID is used only to keep repeated order-item rows in the same temporal partition; it is never a predictor.",
            "Model selection uses validation MAE only. The future test period is evaluated once after selection.",
            "No Late_delivery_risk, Delivery Status, actual shipping duration, shipping date, or Order Status is used as a predictor.",
            "Internal model outputs are converted to duration only; no probability or arbitrary risk score is exposed to the user.",
        ],
    }

    (artifact_dir / "model_manifest_v3.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (artifact_dir / "model_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (artifact_dir / "model_metrics.json").write_text(json.dumps(manifest["test"], indent=2), encoding="utf-8")

    mlflow.set_tracking_uri(f"file://{root / 'mlruns'}")
    mlflow.set_experiment("nexchain-delay-duration-v3")
    with mlflow.start_run():
        mlflow.log_param("selected_model", selected)
        mlflow.log_param("selected_family", model_family)
        mlflow.log_param("split", split["info"]["method"])
        mlflow.log_param("rows_after_cleaning", audit["rows_after_cleaning"])
        mlflow.log_metric("test_mae", test_metrics["mae"])
        mlflow.log_metric("test_rmse", test_metrics["rmse"])
        mlflow.log_metric("test_r2", test_metrics["r2"])
        mlflow.log_metric("test_within_12h_pct", test_metrics["within_12h_pct"])
        mlflow.log_metric("test_within_24h_pct", test_metrics["within_24h_pct"])
        mlflow.log_metric("test_late_f1", test_metrics["late_f1"])
        mlflow.log_metric("mode_baseline_mae", baseline_test["mae"])
        mlflow.log_metric("mae_improvement_vs_mode_baseline_pct", rel_vs_mode)
        for name in ["model_manifest_v3.json", "model_metrics.json", artifact_name]:
            mlflow.log_artifact(str(artifact_dir / name))

    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
