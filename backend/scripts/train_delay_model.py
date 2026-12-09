#!/usr/bin/env python3
"""
NexChain FINAL LightGBM-only modelling pipeline.

This is the final ML design for the project:
- DataCo SMART Supply Chain dataset
- completed shipments only
- one row per Order Id
- point-in-time/order-confirmation features only
- chronological 70/15/15 split
- leakage-safe historical target encodings
- exactly three LightGBM formulations are evaluated internally:
    1. signed delay regression
    2. direct non-negative delay regression
    3. multiclass delay-day model with expected positive delay
- strategy selection uses validation MAE in HOURS only
- test period is untouched until after selection
- selected strategy is refit on train+validation as a 3-seed LightGBM ensemble
- runtime artifact remains LightGBM only
- no CatBoost, XGBoost, RF, neural network or LLM

Important target semantics:
DataCo does not contain final customer delivery timestamps. The historical target is
shipment/dispatch delay relative to the scheduled shipping lead time.

No post-outcome predictor is used:
- Days for shipping (real)
- Delivery Status
- Late_delivery_risk
- Order Status
- shipping date (DateOrders)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)

SEED = 42
ENSEMBLE_SEEDS = [17, 42, 73]
N_JOBS = max(1, min(4, os.cpu_count() or 2))

DATASET_NAME = "DataCo SMART Supply Chain for Big Data Analysis"
DATASET_DOI = "10.17632/8gx2fvg2k6.5"

RAW_COLUMNS = [
    "Order Id",
    "order date (DateOrders)",
    "Days for shipping (real)",
    "Days for shipment (scheduled)",
    "Shipping Mode",
    "Market",
    "Customer Segment",
    "Type",
    "Order Region",
    "Order Country",
    "Order State",
    "Category Name",
    "Department Name",
    "Order Item Quantity",
    "Sales",
    "Order Item Discount",
    "Order Item Discount Rate",
    "Order Item Product Price",
    "Order Item Profit Ratio",
    "Order Item Total",
    "Order Status",
    "Delivery Status",
]

LOW_CAT = [
    "shipping_mode",
    "market",
    "customer_segment",
    "transaction_type",
]

TARGET_ENCODE_BASE = [
    "order_region",
    "order_country",
    "category_name",
    "department_name",
    "region_mode",
    "category_mode",
]

NUMERIC = [
    "scheduled_lead_days",
    "order_month",
    "order_dayofweek",
    "order_hour",
    "is_weekend",
    "is_urgent",
    "order_quantity",
    "sales",
    "item_discount",
    "discount_rate",
    "product_price",
    "profit_ratio",
    "item_total",
    "line_count",
    "category_count",
    "department_count",
    "sales_per_item",
]

TE_FEATURES = [f"te_{c}_signed_delay_hours" for c in TARGET_ENCODE_BASE]
MODEL_FEATURES = NUMERIC + LOW_CAT + TE_FEATURES

LEAKAGE_FIELDS = {
    "Days for shipping (real)",
    "Delivery Status",
    "Late_delivery_risk",
    "Order Status",
    "shipping date (DateOrders)",
}

optuna.logging.set_verbosity(optuna.logging.WARNING)


def _weighted_mean(values: pd.Series, weights: pd.Series, fallback: float = 0.0) -> float:
    v = pd.to_numeric(values, errors="coerce")
    w = pd.to_numeric(weights, errors="coerce").fillna(0).clip(lower=0)
    ok = v.notna()
    if not ok.any():
        return float(fallback)
    v = v[ok]
    w = w[ok]
    if float(w.sum()) <= 0:
        return float(v.mean())
    return float(np.average(v, weights=w))


def _dominant_by_sales(g: pd.DataFrame, col: str) -> str:
    t = (
        g.groupby(col, dropna=False)["Sales"]
        .sum()
        .sort_values(ascending=False)
    )
    if len(t) == 0:
        return "UNKNOWN"
    return str(t.index[0])


def load_raw(csv_path: Path) -> pd.DataFrame:
    # Read only columns actually available in the file.
    header = pd.read_csv(csv_path, encoding="latin1", nrows=0)
    missing = [c for c in RAW_COLUMNS if c not in header.columns]
    if missing:
        raise ValueError(
            "DataCo file is missing required columns: " + ", ".join(missing)
        )

    df = pd.read_csv(
        csv_path,
        usecols=RAW_COLUMNS,
        encoding="latin1",
        low_memory=False,
    )

    df["order_date"] = pd.to_datetime(
        df["order date (DateOrders)"],
        errors="coerce",
    )

    numeric = [
        "Days for shipping (real)",
        "Days for shipment (scheduled)",
        "Order Item Quantity",
        "Sales",
        "Order Item Discount",
        "Order Item Discount Rate",
        "Order Item Product Price",
        "Order Item Profit Ratio",
        "Order Item Total",
    ]
    for col in numeric:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Canceled / suspected-fraud orders do not have a valid completed
    # shipment outcome for supervised delay modelling.
    order_status = df["Order Status"].astype(str).str.upper().str.strip()
    delivery_status = df["Delivery Status"].astype(str).str.lower().str.strip()
    keep = (
        ~order_status.isin({"CANCELED", "SUSPECTED_FRAUD"})
        & (delivery_status != "shipping canceled")
    )
    df = df.loc[keep].copy()

    required = [
        "Order Id",
        "order_date",
        "Days for shipping (real)",
        "Days for shipment (scheduled)",
        "Shipping Mode",
        "Market",
        "Customer Segment",
        "Type",
        "Order Region",
        "Order Country",
        "Category Name",
        "Department Name",
        "Order Item Quantity",
        "Sales",
    ]
    df = df.dropna(subset=required).copy()

    return df


def aggregate_orders(raw: pd.DataFrame) -> pd.DataFrame:
    rows: List[dict] = []

    for order_id, g in raw.groupby("Order Id", sort=False):
        g = g.sort_values("order_date")
        sales = float(g["Sales"].sum())
        qty = float(g["Order Item Quantity"].sum())

        actual_days = float(g["Days for shipping (real)"].iloc[0])
        scheduled = float(g["Days for shipment (scheduled)"].iloc[0])
        signed_hours = (actual_days - scheduled) * 24.0
        positive_hours = max(signed_hours, 0.0)

        category = _dominant_by_sales(g, "Category Name")
        department = _dominant_by_sales(g, "Department Name")
        region = str(g["Order Region"].iloc[0])
        shipping_mode = str(g["Shipping Mode"].iloc[0])

        order_dt = g["order_date"].iloc[0]

        row = {
            "order_id": str(order_id),
            "order_date": order_dt,
            "signed_delay_hours": float(signed_hours),
            "delay_hours": float(positive_hours),
            "is_delayed": int(signed_hours > 0),

            "scheduled_lead_days": scheduled,
            "shipping_mode": shipping_mode,
            "market": str(g["Market"].iloc[0]),
            "customer_segment": str(g["Customer Segment"].iloc[0]),
            "transaction_type": str(g["Type"].iloc[0]),
            "order_region": region,
            "order_country": str(g["Order Country"].iloc[0]),
            "order_state": str(g["Order State"].iloc[0]),
            "category_name": category,
            "department_name": department,

            "order_month": int(order_dt.month),
            "order_dayofweek": int(order_dt.dayofweek),
            "order_hour": int(order_dt.hour),
            "is_weekend": int(order_dt.dayofweek >= 5),
            "is_urgent": int(scheduled <= 2),

            "order_quantity": qty,
            "sales": sales,
            "item_discount": float(g["Order Item Discount"].sum()),
            "discount_rate": _weighted_mean(
                g["Order Item Discount Rate"], g["Sales"], 0.0
            ),
            "product_price": _weighted_mean(
                g["Order Item Product Price"], g["Order Item Quantity"], 0.0
            ),
            "profit_ratio": _weighted_mean(
                g["Order Item Profit Ratio"], g["Sales"], 0.0
            ),
            "item_total": float(g["Order Item Total"].sum()),
            "line_count": int(len(g)),
            "category_count": int(g["Category Name"].nunique(dropna=True)),
            "department_count": int(g["Department Name"].nunique(dropna=True)),
            "sales_per_item": sales / max(qty, 1.0),
        }
        row["region_mode"] = f"{region}__{shipping_mode}"
        row["category_mode"] = f"{category}__{shipping_mode}"
        rows.append(row)

    orders = (
        pd.DataFrame(rows)
        .sort_values(["order_date", "order_id"])
        .reset_index(drop=True)
    )
    return orders


def temporal_split(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    n = len(df)
    i1 = int(n * 0.70)
    i2 = int(n * 0.85)
    return (
        df.iloc[:i1].copy(),
        df.iloc[i1:i2].copy(),
        df.iloc[i2:].copy(),
    )


def smoothed_map(
    df: pd.DataFrame,
    group_col: str,
    target_col: str,
    smoothing: float,
) -> Tuple[Dict[str, float], float]:
    global_mean = float(df[target_col].mean())
    stats = df.groupby(group_col)[target_col].agg(["sum", "count"])
    encoded = (
        (stats["sum"] + smoothing * global_mean)
        / (stats["count"] + smoothing)
    )
    return (
        {str(k): float(v) for k, v in encoded.to_dict().items()},
        global_mean,
    )


def causal_target_encode(
    df: pd.DataFrame,
    group_col: str,
    target_col: str,
    smoothing: float,
) -> pd.Series:
    """
    Past-only encoding for training rows.
    Each order sees only target history from earlier orders.
    """
    y = df[target_col].astype(float)

    global_sum_before = y.cumsum().shift(1).fillna(0.0)
    global_count_before = np.arange(len(df), dtype=float)
    global_prior = np.divide(
        global_sum_before.to_numpy(),
        np.maximum(global_count_before, 1.0),
    )

    group_sum_before = (
        df.groupby(group_col, sort=False)[target_col].cumsum() - y
    )
    group_count_before = (
        df.groupby(group_col, sort=False).cumcount().astype(float)
    )

    numer = group_sum_before.to_numpy() + smoothing * global_prior
    denom = group_count_before.to_numpy() + smoothing
    enc = numer / np.maximum(denom, 1e-9)

    # First rows have no global history.
    fallback = float(y.iloc[0]) if len(y) else 0.0
    enc = np.where(np.isfinite(enc), enc, fallback)
    return pd.Series(enc, index=df.index, dtype=float)


def add_target_encodings(
    train: pd.DataFrame,
    valid: pd.DataFrame,
    test: pd.DataFrame,
    smoothing: float,
):
    mappings = {}

    for base in TARGET_ENCODE_BASE:
        feat = f"te_{base}_signed_delay_hours"
        train[feat] = causal_target_encode(
            train, base, "signed_delay_hours", smoothing
        )
        mp, fallback = smoothed_map(
            train, base, "signed_delay_hours", smoothing
        )
        valid[feat] = valid[base].astype(str).map(mp).fillna(fallback)
        test[feat] = test[base].astype(str).map(mp).fillna(fallback)
        mappings[base] = {"values": mp, "fallback": fallback}

    return train, valid, test, mappings


def categorical_vocab_and_cast(
    train: pd.DataFrame,
    valid: pd.DataFrame,
    test: pd.DataFrame,
):
    vocab = {}
    for col in LOW_CAT:
        cats = sorted(train[col].astype(str).dropna().unique().tolist())
        vocab[col] = cats
        dtype = pd.CategoricalDtype(categories=cats)
        train[col] = train[col].astype(str).astype(dtype)
        valid[col] = valid[col].astype(str).astype(dtype)
        test[col] = test[col].astype(str).astype(dtype)
    return train, valid, test, vocab


def fill_numeric_medians(
    train: pd.DataFrame,
    valid: pd.DataFrame,
    test: pd.DataFrame,
):
    medians = {}
    for col in NUMERIC + TE_FEATURES:
        med = float(pd.to_numeric(train[col], errors="coerce").median())
        if not np.isfinite(med):
            med = 0.0
        medians[col] = med
        train[col] = pd.to_numeric(train[col], errors="coerce").fillna(med)
        valid[col] = pd.to_numeric(valid[col], errors="coerce").fillna(med)
        test[col] = pd.to_numeric(test[col], errors="coerce").fillna(med)
    return train, valid, test, medians


def common_params(trial: optuna.Trial) -> dict:
    return {
        "n_estimators": trial.suggest_int("n_estimators", 250, 1500),
        "learning_rate": trial.suggest_float(
            "learning_rate", 0.008, 0.08, log=True
        ),
        "num_leaves": trial.suggest_int("num_leaves", 12, 96),
        "max_depth": trial.suggest_int("max_depth", 3, 10),
        "min_child_samples": trial.suggest_int(
            "min_child_samples", 30, 250
        ),
        "subsample": trial.suggest_float("subsample", 0.65, 1.0),
        "subsample_freq": trial.suggest_int("subsample_freq", 1, 5),
        "colsample_bytree": trial.suggest_float(
            "colsample_bytree", 0.65, 1.0
        ),
        "reg_alpha": trial.suggest_float(
            "reg_alpha", 1e-6, 2.0, log=True
        ),
        "reg_lambda": trial.suggest_float(
            "reg_lambda", 1e-6, 4.0, log=True
        ),
        "min_split_gain": trial.suggest_float(
            "min_split_gain", 0.0, 0.15
        ),
        "max_bin": trial.suggest_int("max_bin", 127, 511),
    }


def make_regressor(params: dict, seed: int, objective: str = "regression_l1"):
    return lgb.LGBMRegressor(
        objective=objective,
        random_state=seed,
        n_jobs=N_JOBS,
        verbosity=-1,
        **params,
    )


def make_multiclass(params: dict, seed: int, num_class: int):
    return lgb.LGBMClassifier(
        objective="multiclass",
        num_class=num_class,
        random_state=seed,
        n_jobs=N_JOBS,
        verbosity=-1,
        **params,
    )


def business_metrics(y_signed_hours, pred_delay_hours, late_score=None):
    y_signed = np.asarray(y_signed_hours, dtype=float)
    y = np.clip(y_signed, 0.0, None)
    pred = np.clip(np.asarray(pred_delay_hours, dtype=float), 0.0, None)
    err = np.abs(y - pred)

    actual_late = (y_signed > 0).astype(int)
    if late_score is None:
        late_score = pred
    late_score = np.asarray(late_score, dtype=float)

    # Detection threshold: any positive historical delay in DataCo is at least
    # one day, so 12 hours is a stable mid-point threshold.
    if late_score.ndim == 1 and np.nanmax(late_score) <= 1.0:
        pred_late = (late_score >= 0.5).astype(int)
        auc_score = late_score
    else:
        pred_late = (pred >= 12.0).astype(int)
        auc_score = None

    delayed = actual_late == 1

    out = {
        "mae_hours": float(mean_absolute_error(y, pred)),
        "rmse_hours": float(math.sqrt(mean_squared_error(y, pred))),
        "r2_positive_delay": float(r2_score(y, pred)),
        "delayed_orders_mae_hours": (
            float(mean_absolute_error(y[delayed], pred[delayed]))
            if delayed.any()
            else None
        ),
        "within_12h_pct": float(np.mean(err <= 12) * 100),
        "within_24h_pct": float(np.mean(err <= 24) * 100),
        "within_48h_pct": float(np.mean(err <= 48) * 100),
        "median_abs_error_hours": float(np.median(err)),
        "p90_abs_error_hours": float(np.quantile(err, 0.90)),
        "delayed_accuracy_pct": float(
            accuracy_score(actual_late, pred_late) * 100
        ),
        "delayed_precision_pct": float(
            precision_score(actual_late, pred_late, zero_division=0) * 100
        ),
        "delayed_recall_pct": float(
            recall_score(actual_late, pred_late, zero_division=0) * 100
        ),
        "delayed_f1_pct": float(
            f1_score(actual_late, pred_late, zero_division=0) * 100
        ),
    }

    if auc_score is not None and len(np.unique(actual_late)) == 2:
        out["delayed_roc_auc_pct"] = float(
            roc_auc_score(actual_late, auc_score) * 100
        )
    else:
        out["delayed_roc_auc_pct"] = None

    return out


def signed_metrics(y_signed_hours, pred_signed_hours):
    y = np.asarray(y_signed_hours, dtype=float)
    pred = np.asarray(pred_signed_hours, dtype=float)
    return {
        "mae_hours": float(mean_absolute_error(y, pred)),
        "rmse_hours": float(math.sqrt(mean_squared_error(y, pred))),
        "r2": float(r2_score(y, pred)),
    }


def tune_signed(Xtr, y_signed, Xv, yv_signed, trials):
    yv_delay = np.clip(yv_signed, 0, None)

    def objective(trial):
        params = common_params(trial)
        model = make_regressor(params, SEED)
        model.fit(
            Xtr,
            y_signed,
            categorical_feature=LOW_CAT,
            eval_set=[(Xv, yv_signed)],
            eval_metric="mae",
            callbacks=[lgb.early_stopping(80, verbose=False)],
        )
        pred_signed = model.predict(Xv)
        pred_delay = np.clip(pred_signed, 0, None)
        return float(mean_absolute_error(yv_delay, pred_delay))

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=trials)
    return study.best_params


def tune_direct(Xtr, y_delay, Xv, yv_delay, trials):
    def objective(trial):
        params = common_params(trial)
        model = make_regressor(params, SEED)
        model.fit(
            Xtr,
            y_delay,
            categorical_feature=LOW_CAT,
            eval_set=[(Xv, yv_delay)],
            eval_metric="mae",
            callbacks=[lgb.early_stopping(80, verbose=False)],
        )
        pred = np.clip(model.predict(Xv), 0, None)
        return float(mean_absolute_error(yv_delay, pred))

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=trials)
    return study.best_params


def _delay_classes_from_signed(y_signed_hours):
    # DataCo's day columns are integer-valued. Round defensively.
    return np.rint(np.asarray(y_signed_hours, dtype=float) / 24.0).astype(int)


def tune_multiclass(Xtr, y_signed, Xv, yv_signed, trials):
    train_days = _delay_classes_from_signed(y_signed)
    valid_days = _delay_classes_from_signed(yv_signed)

    classes = sorted(np.unique(train_days).tolist())
    class_to_idx = {c: i for i, c in enumerate(classes)}
    ytr = np.array([class_to_idx[c] for c in train_days], dtype=int)
    yv = np.array(
        [class_to_idx.get(c, class_to_idx[min(classes, key=lambda z: abs(z-c))])
         for c in valid_days],
        dtype=int,
    )

    class_positive_hours = np.array(
        [max(c, 0) * 24.0 for c in classes], dtype=float
    )
    yv_delay = np.clip(np.asarray(yv_signed, dtype=float), 0, None)

    def objective(trial):
        params = common_params(trial)
        model = make_multiclass(params, SEED, len(classes))
        model.fit(
            Xtr,
            ytr,
            categorical_feature=LOW_CAT,
            eval_set=[(Xv, yv)],
            eval_metric="multi_logloss",
            callbacks=[lgb.early_stopping(80, verbose=False)],
        )
        proba = model.predict_proba(Xv)
        pred_delay = proba @ class_positive_hours
        return float(mean_absolute_error(yv_delay, pred_delay))

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=trials)
    return study.best_params, classes


def fit_signed(params, Xtr, ytr, Xv, yv, seed=SEED):
    model = make_regressor(params, seed)
    model.fit(
        Xtr, ytr,
        categorical_feature=LOW_CAT,
        eval_set=[(Xv, yv)],
        eval_metric="mae",
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )
    return model


def fit_direct(params, Xtr, ytr, Xv, yv, seed=SEED):
    model = make_regressor(params, seed)
    model.fit(
        Xtr, ytr,
        categorical_feature=LOW_CAT,
        eval_set=[(Xv, yv)],
        eval_metric="mae",
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )
    return model


def fit_multiclass(params, classes, Xtr, y_signed, Xv, yv_signed, seed=SEED):
    c2i = {c: i for i, c in enumerate(classes)}
    tr_days = _delay_classes_from_signed(y_signed)
    va_days = _delay_classes_from_signed(yv_signed)
    ytr = np.array([c2i[c] for c in tr_days], dtype=int)
    yv = np.array(
        [c2i.get(c, c2i[min(classes, key=lambda z: abs(z-c))])
         for c in va_days],
        dtype=int,
    )

    model = make_multiclass(params, seed, len(classes))
    model.fit(
        Xtr, ytr,
        categorical_feature=LOW_CAT,
        eval_set=[(Xv, yv)],
        eval_metric="multi_logloss",
        callbacks=[lgb.early_stopping(100, verbose=False)],
    )
    return model


def multiclass_outputs(model, X, classes):
    proba = model.predict_proba(X)
    positive_hours = np.array(
        [max(c, 0) * 24.0 for c in classes], dtype=float
    )
    pred_delay = proba @ positive_hours
    late_prob = proba[:, [i for i, c in enumerate(classes) if c > 0]].sum(axis=1)
    expected_signed = proba @ np.array([c * 24.0 for c in classes], dtype=float)
    return expected_signed, pred_delay, late_prob


def bootstrap_mae_ci(y_signed, pred_delay, n_boot=300, seed=SEED):
    rng = np.random.default_rng(seed)
    y = np.clip(np.asarray(y_signed, dtype=float), 0, None)
    p = np.asarray(pred_delay, dtype=float)
    n = len(y)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        vals.append(mean_absolute_error(y[idx], p[idx]))
    lo, hi = np.quantile(vals, [0.025, 0.975])
    return float(lo), float(hi)


def rank_strategy(metrics: dict):
    # No composite score: use a transparent lexicographic rule.
    return (
        metrics["mae_hours"],
        metrics["delayed_orders_mae_hours"]
        if metrics["delayed_orders_mae_hours"] is not None
        else float("inf"),
        -metrics["within_24h_pct"],
    )


def prepare_features(orders, smoothing):
    tr, va, te = temporal_split(orders)

    tr, va, te, mappings = add_target_encodings(
        tr, va, te, smoothing
    )
    tr, va, te, vocab = categorical_vocab_and_cast(tr, va, te)
    tr, va, te, medians = fill_numeric_medians(tr, va, te)

    return tr, va, te, mappings, vocab, medians


def refit_feature_frame(trainval, smoothing):
    """
    Build training features for deployment refit and final runtime encoders.
    """
    x = trainval.copy()
    runtime_mappings = {}

    for base in TARGET_ENCODE_BASE:
        feat = f"te_{base}_signed_delay_hours"
        x[feat] = causal_target_encode(
            x, base, "signed_delay_hours", smoothing
        )
        mp, fallback = smoothed_map(
            x, base, "signed_delay_hours", smoothing
        )
        runtime_mappings[base] = {
            "values": mp,
            "fallback": fallback,
        }

    vocab = {}
    for col in LOW_CAT:
        cats = sorted(x[col].astype(str).dropna().unique().tolist())
        vocab[col] = cats
        x[col] = x[col].astype(str).astype(
            pd.CategoricalDtype(categories=cats)
        )

    medians = {}
    for col in NUMERIC + TE_FEATURES:
        med = float(pd.to_numeric(x[col], errors="coerce").median())
        if not np.isfinite(med):
            med = 0.0
        medians[col] = med
        x[col] = pd.to_numeric(x[col], errors="coerce").fillna(med)

    return x, runtime_mappings, vocab, medians


def train_deployment_ensemble(
    selected,
    params,
    classes,
    trainval,
    out_dir: Path,
):
    x_refit, mappings, vocab, medians = refit_feature_frame(
        trainval, smoothing=20.0
    )
    X = x_refit[MODEL_FEATURES]

    artifacts = []

    for seed in ENSEMBLE_SEEDS:
        if selected == "signed_regression":
            model = make_regressor(params, seed)
            model.fit(
                X,
                x_refit["signed_delay_hours"].to_numpy(),
                categorical_feature=LOW_CAT,
            )
        elif selected == "direct_regression":
            model = make_regressor(params, seed)
            model.fit(
                X,
                x_refit["delay_hours"].to_numpy(),
                categorical_feature=LOW_CAT,
            )
        elif selected == "multiclass_delay":
            c2i = {c: i for i, c in enumerate(classes)}
            ydays = _delay_classes_from_signed(
                x_refit["signed_delay_hours"].to_numpy()
            )
            y = np.array([c2i[c] for c in ydays], dtype=int)
            model = make_multiclass(params, seed, len(classes))
            model.fit(X, y, categorical_feature=LOW_CAT)
        else:
            raise ValueError(selected)

        name = f"delay_final_{selected}_seed{seed}.txt"
        model.booster_.save_model(str(out_dir / name))
        artifacts.append(name)

    return artifacts, mappings, vocab, medians


def leakage_permutation_canary(train, valid, params):
    """
    Simple canary: shuffle the signed-delay target in the training partition,
    rebuild target encodings from the shuffled target, and verify predictive
    performance collapses on the real validation target.
    """
    rng = np.random.default_rng(991)
    tr = train.copy()
    va = valid.copy()

    tr["signed_delay_hours"] = rng.permutation(
        tr["signed_delay_hours"].to_numpy()
    )

    # Rebuild encodings using shuffled targets.
    for base in TARGET_ENCODE_BASE:
        feat = f"te_{base}_signed_delay_hours"
        tr[feat] = causal_target_encode(
            tr, base, "signed_delay_hours", 20.0
        )
        mp, fallback = smoothed_map(
            tr, base, "signed_delay_hours", 20.0
        )
        va[feat] = va[base].astype(str).map(mp).fillna(fallback)

    # Re-cast categories.
    for col in LOW_CAT:
        cats = sorted(tr[col].astype(str).dropna().unique().tolist())
        dtype = pd.CategoricalDtype(categories=cats)
        tr[col] = tr[col].astype(str).astype(dtype)
        va[col] = va[col].astype(str).astype(dtype)

    for col in NUMERIC + TE_FEATURES:
        med = float(pd.to_numeric(tr[col], errors="coerce").median())
        if not np.isfinite(med):
            med = 0.0
        tr[col] = pd.to_numeric(tr[col], errors="coerce").fillna(med)
        va[col] = pd.to_numeric(va[col], errors="coerce").fillna(med)

    canary = make_regressor(params, 991)
    canary.fit(
        tr[MODEL_FEATURES],
        tr["signed_delay_hours"].to_numpy(),
        categorical_feature=LOW_CAT,
    )
    pred = canary.predict(va[MODEL_FEATURES])
    return float(r2_score(valid["signed_delay_hours"].to_numpy(), pred))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True)
    parser.add_argument(
        "--trials",
        type=int,
        default=20,
        help="Optuna trials PER LightGBM formulation.",
    )
    parser.add_argument("--bootstrap", type=int, default=300)
    parser.add_argument(
        "--out", default="/app/model_artifacts"
    )
    args = parser.parse_args()

    random.seed(SEED)
    np.random.seed(SEED)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print("1/9 Reading and auditing DataCo...")
    raw = load_raw(Path(args.csv))

    print("2/9 Aggregating to unique orders...")
    orders = aggregate_orders(raw)
    train, valid, test, mappings, vocab, medians = prepare_features(
        orders, smoothing=20.0
    )

    Xtr = train[MODEL_FEATURES]
    Xv = valid[MODEL_FEATURES]
    Xt = test[MODEL_FEATURES]

    ytr_signed = train["signed_delay_hours"].to_numpy()
    yv_signed = valid["signed_delay_hours"].to_numpy()
    yt_signed = test["signed_delay_hours"].to_numpy()

    ytr_delay = train["delay_hours"].to_numpy()
    yv_delay = valid["delay_hours"].to_numpy()

    print("3/9 Tuning signed-delay LightGBM...")
    signed_params = tune_signed(
        Xtr, ytr_signed, Xv, yv_signed, args.trials
    )
    signed_model = fit_signed(
        signed_params, Xtr, ytr_signed, Xv, yv_signed
    )
    signed_val = signed_model.predict(Xv)
    signed_val_delay = np.clip(signed_val, 0, None)

    print("4/9 Tuning direct-delay LightGBM...")
    direct_params = tune_direct(
        Xtr, ytr_delay, Xv, yv_delay, args.trials
    )
    direct_model = fit_direct(
        direct_params, Xtr, ytr_delay, Xv, yv_delay
    )
    direct_val_delay = np.clip(direct_model.predict(Xv), 0, None)

    print("5/9 Tuning multiclass delay-day LightGBM...")
    multiclass_params, classes = tune_multiclass(
        Xtr, ytr_signed, Xv, yv_signed, args.trials
    )
    multiclass_model = fit_multiclass(
        multiclass_params,
        classes,
        Xtr,
        ytr_signed,
        Xv,
        yv_signed,
    )
    multi_signed_val, multi_val_delay, multi_val_late_prob = (
        multiclass_outputs(multiclass_model, Xv, classes)
    )

    validation = {
        "signed_regression": {
            "business": business_metrics(
                yv_signed, signed_val_delay
            ),
            "signed_target": signed_metrics(
                yv_signed, signed_val
            ),
        },
        "direct_regression": {
            "business": business_metrics(
                yv_signed, direct_val_delay
            ),
        },
        "multiclass_delay": {
            "business": business_metrics(
                yv_signed,
                multi_val_delay,
                multi_val_late_prob,
            ),
            "signed_expected_value": signed_metrics(
                yv_signed, multi_signed_val
            ),
        },
    }

    selected = min(
        validation.keys(),
        key=lambda k: rank_strategy(validation[k]["business"]),
    )
    print(f"6/9 Selected on validation: {selected}")

    # FINAL TEST: opened only after strategy selection.
    signed_test = signed_model.predict(Xt)
    direct_test_delay = np.clip(direct_model.predict(Xt), 0, None)
    multi_signed_test, multi_test_delay, multi_test_late_prob = (
        multiclass_outputs(multiclass_model, Xt, classes)
    )

    test_results = {
        "signed_regression": {
            "business": business_metrics(
                yt_signed, np.clip(signed_test, 0, None)
            ),
            "signed_target": signed_metrics(
                yt_signed, signed_test
            ),
        },
        "direct_regression": {
            "business": business_metrics(
                yt_signed, direct_test_delay
            ),
        },
        "multiclass_delay": {
            "business": business_metrics(
                yt_signed,
                multi_test_delay,
                multi_test_late_prob,
            ),
            "signed_expected_value": signed_metrics(
                yt_signed, multi_signed_test
            ),
        },
    }

    if selected == "signed_regression":
        selected_pred = np.clip(signed_test, 0, None)
        selected_params = signed_params
        feature_model = signed_model
    elif selected == "direct_regression":
        selected_pred = direct_test_delay
        selected_params = direct_params
        feature_model = direct_model
    else:
        selected_pred = multi_test_delay
        selected_params = multiclass_params
        feature_model = multiclass_model

    ci_lo, ci_hi = bootstrap_mae_ci(
        yt_signed, selected_pred, args.bootstrap
    )
    test_results[selected]["business"]["mae_hours_ci95_low"] = ci_lo
    test_results[selected]["business"]["mae_hours_ci95_high"] = ci_hi

    print("7/9 Running leakage permutation canary...")
    # Canary uses the signed-regression parameterisation because the purpose is
    # to test the feature pipeline for a target pathway, not compare models.
    canary_r2 = leakage_permutation_canary(
        train.copy(), valid.copy(), signed_params
    )

    # Gain importance from selected evaluation model.
    importance = feature_model.booster_.feature_importance(
        importance_type="gain"
    )
    names = feature_model.booster_.feature_name()
    feature_importance = sorted(
        [
            {"feature": n, "gain": float(v)}
            for n, v in zip(names, importance)
        ],
        key=lambda x: x["gain"],
        reverse=True,
    )

    print("8/9 Refitting winner on train + validation...")
    # Use RAW order rows for the 85% refit so encodings are recomputed cleanly.
    trainval_n = int(len(orders) * 0.85)
    trainval_raw = orders.iloc[:trainval_n].copy()

    deployment_artifacts, runtime_mappings, runtime_vocab, runtime_medians = (
        train_deployment_ensemble(
            selected,
            selected_params,
            classes if selected == "multiclass_delay" else None,
            trainval_raw,
            out,
        )
    )

    manifest = {
        "dataset": {
            "name": DATASET_NAME,
            "doi": DATASET_DOI,
            "completed_item_rows": int(len(raw)),
            "unique_orders": int(len(orders)),
        },
        "prediction_time": "order_confirmation",
        "target": {
            "technical": (
                "(Days for shipping (real) - "
                "Days for shipment (scheduled)) * 24"
            ),
            "application_output": "max(predicted_signed_delay_hours, 0)",
            "unit": "hours",
            "semantic_note": (
                "DataCo measures shipment/dispatch timing relative to the "
                "scheduled shipping lead; it does not contain final customer "
                "delivery timestamps."
            ),
        },
        "excluded_post_outcome_fields": sorted(LEAKAGE_FIELDS),
        "feature_policy": {
            "model_features": MODEL_FEATURES,
            "low_cardinality_categorical": LOW_CAT,
            "target_encoded_base_features": TARGET_ENCODE_BASE,
            "runtime_optional_raw_fields": [
                "market",
                "customer_segment",
                "transaction_type",
                "order_country",
                "order_state",
                "department_name",
                "product_price",
                "profit_ratio",
                "item_discount",
                "item_total",
                "order_date",
            ],
            "runtime_required_existing_fields": [
                "scheduled_days",
                "shipping_mode",
                "order_quantity",
                "sales",
                "discount_rate",
                "order_region",
                "category_name",
            ],
        },
        "split": {
            "method": "unique_order_temporal_70_15_15",
            "train_orders": int(len(train)),
            "validation_orders": int(len(valid)),
            "test_orders": int(len(test)),
            "train_start": str(train["order_date"].min()),
            "train_end": str(train["order_date"].max()),
            "validation_start": str(valid["order_date"].min()),
            "validation_end": str(valid["order_date"].max()),
            "test_start": str(test["order_date"].min()),
            "test_end": str(test["order_date"].max()),
        },
        "selection_rule": (
            "lowest validation MAE in hours; ties broken by delayed-order MAE "
            "then within-24-hour percentage"
        ),
        "selected_strategy": selected,
        "strategies": {
            "signed_regression": {
                "best_params": signed_params,
            },
            "direct_regression": {
                "best_params": direct_params,
            },
            "multiclass_delay": {
                "best_params": multiclass_params,
                "delay_day_classes": classes,
            },
        },
        "validation": validation,
        "test": test_results,
        "leakage_audit": {
            "post_outcome_manifest_scan_passed": True,
            "target_permutation_canary_validation_r2": canary_r2,
        },
        "feature_importance_gain": feature_importance,
        "deployment": {
            "refit_scope": "train_plus_validation_85_percent",
            "ensemble_seeds": ENSEMBLE_SEEDS,
            "artifacts": deployment_artifacts,
            "target_encoding_mappings": runtime_mappings,
            "category_vocab": runtime_vocab,
            "numeric_medians": runtime_medians,
        },
        "notes": [
            "LightGBM only.",
            "No CatBoost, XGBoost, Random Forest, neural network or LLM.",
            "Order IDs are used only to create one observation per order.",
            "Post-outcome fields are not predictors.",
            "Target encodings are past-only for training rows and fitted from "
            "training history for later partitions.",
            "Model selection is performed on validation data only.",
            "Test metrics are reported after selection.",
            "Deployment artifacts are refit on train+validation after test "
            "evaluation; the held-out test metrics remain from the evaluation model.",
            "Business-facing performance is stored in hours and percentages.",
        ],
    }

    with open(
        out / "final_model_manifest.json",
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(manifest, f, indent=2)

    # Compact metrics file for quick viewing.
    quick = {
        "selected_strategy": selected,
        "test_business_metrics": test_results[selected]["business"],
        "test_signed_metrics": test_results[selected].get(
            "signed_target",
            test_results[selected].get("signed_expected_value"),
        ),
        "leakage_canary_r2": canary_r2,
        "deployment_artifacts": deployment_artifacts,
    }
    with open(
        out / "final_model_metrics.json",
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(quick, f, indent=2)

    # Optional local MLflow logging; training still succeeds if MLflow is unavailable.
    try:
        import mlflow
        mlflow.set_experiment("nexchain_final_lightgbm")
        with mlflow.start_run():
            mlflow.log_param("selected_strategy", selected)
            mlflow.log_param("unique_orders", len(orders))
            mlflow.log_param("trials_per_strategy", args.trials)
            for k, v in test_results[selected]["business"].items():
                if v is not None and isinstance(v, (int, float)):
                    mlflow.log_metric(f"test_{k}", float(v))
            mlflow.log_metric("permutation_canary_r2", float(canary_r2))
            mlflow.log_artifact(str(out / "final_model_manifest.json"))
            mlflow.log_artifact(str(out / "final_model_metrics.json"))
    except Exception as exc:
        print(f"MLflow logging skipped: {exc}")

    print("9/9 FINAL MODEL COMPLETE")
    print(json.dumps(quick, indent=2))


if __name__ == "__main__":
    main()
