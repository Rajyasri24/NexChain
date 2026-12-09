from __future__ import annotations

import json
import math
import os
import zlib
from datetime import datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np

from app.core.config import settings


LEGACY_FEATURE_NAMES = [
    "scheduled_days",
    "order_quantity",
    "sales",
    "discount_rate",
    "shipping_mode_code",
    "order_region_code",
    "category_code",
]


def stable_code(value: str, modulo: int = 997) -> int:
    return zlib.crc32((value or "").encode("utf-8")) % modulo


class DelayModel:
    """
    Loads the final LightGBM ensemble when final_model_manifest.json exists.

    Backward compatible:
    before final training is run, it can still load the legacy delay_model.txt.
    """

    def __init__(self):
        self.models: list[lgb.Booster] = []
        self.manifest: dict | None = None
        self.legacy_model: lgb.Booster | None = None

        legacy_path = Path(settings.model_path)
        self.model_dir = legacy_path.parent
        self.manifest_path = self.model_dir / "final_model_manifest.json"

        if self.manifest_path.exists():
            try:
                self.manifest = json.loads(
                    self.manifest_path.read_text(encoding="utf-8")
                )
                for name in self.manifest["deployment"]["artifacts"]:
                    p = self.model_dir / name
                    self.models.append(lgb.Booster(model_file=str(p)))
            except Exception:
                self.manifest = None
                self.models = []

        if not self.models and legacy_path.exists():
            try:
                self.legacy_model = lgb.Booster(
                    model_file=str(legacy_path)
                )
            except Exception:
                self.legacy_model = None

    @staticmethod
    def _attr(record, name, default=None):
        value = getattr(record, name, default)
        return default if value is None else value

    @staticmethod
    def _clean_text(value, default="UNKNOWN"):
        s = str(value if value is not None else "").strip()
        return s if s else default

    def _raw_values(self, record) -> dict:
        scheduled = float(self._attr(record, "scheduled_days", 0.0))
        qty = max(float(self._attr(record, "order_quantity", 0.0)), 0.0)
        sales = float(self._attr(record, "sales", 0.0))
        discount_rate = float(self._attr(record, "discount_rate", 0.0))

        dt = (
            self._attr(record, "order_date", None)
            or self._attr(record, "created_at", None)
            or datetime.utcnow()
        )
        if not isinstance(dt, datetime):
            try:
                dt = datetime.fromisoformat(str(dt))
            except Exception:
                dt = datetime.utcnow()

        shipping_mode = self._clean_text(
            self._attr(record, "shipping_mode", "UNKNOWN")
        )
        region = self._clean_text(
            self._attr(record, "order_region", "UNKNOWN")
        )
        category = self._clean_text(
            self._attr(record, "category_name", "UNKNOWN")
        )

        market = self._clean_text(
            self._attr(record, "market", "UNKNOWN")
        )
        customer_segment = self._clean_text(
            self._attr(record, "customer_segment", "UNKNOWN")
        )
        transaction_type = self._clean_text(
            self._attr(
                record,
                "transaction_type",
                self._attr(record, "type", "UNKNOWN"),
            )
        )
        order_country = self._clean_text(
            self._attr(record, "order_country", "UNKNOWN")
        )
        order_state = self._clean_text(
            self._attr(record, "order_state", "UNKNOWN")
        )
        department_name = self._clean_text(
            self._attr(record, "department_name", "UNKNOWN")
        )

        product_price = float(
            self._attr(
                record,
                "product_price",
                sales / max(qty, 1.0),
            )
        )
        item_discount = float(
            self._attr(
                record,
                "item_discount",
                sales * max(discount_rate, 0.0),
            )
        )
        item_total = float(
            self._attr(record, "item_total", sales)
        )
        profit_ratio = float(
            self._attr(record, "profit_ratio", 0.0)
        )

        region_mode = f"{region}__{shipping_mode}"
        category_mode = f"{category}__{shipping_mode}"

        return {
            "scheduled_lead_days": scheduled,
            "shipping_mode": shipping_mode,
            "market": market,
            "customer_segment": customer_segment,
            "transaction_type": transaction_type,
            "order_region": region,
            "order_country": order_country,
            "order_state": order_state,
            "category_name": category,
            "department_name": department_name,
            "region_mode": region_mode,
            "category_mode": category_mode,
            "order_month": int(dt.month),
            "order_dayofweek": int(dt.weekday()),
            "order_hour": int(dt.hour),
            "is_weekend": int(dt.weekday() >= 5),
            "is_urgent": int(scheduled <= 2),
            "order_quantity": qty,
            "sales": sales,
            "item_discount": item_discount,
            "discount_rate": discount_rate,
            "product_price": product_price,
            "profit_ratio": profit_ratio,
            "item_total": item_total,
            "line_count": float(
                self._attr(record, "line_count", 1)
            ),
            "category_count": float(
                self._attr(record, "category_count", 1)
            ),
            "department_count": float(
                self._attr(record, "department_count", 1)
            ),
            "sales_per_item": sales / max(qty, 1.0),
        }

    def _final_vector(self, record) -> np.ndarray:
        assert self.manifest is not None
        raw = self._raw_values(record)
        deployment = self.manifest["deployment"]
        mappings = deployment["target_encoding_mappings"]
        vocab = deployment["category_vocab"]
        medians = deployment["numeric_medians"]

        # Target-encoded numeric features.
        for base, spec in mappings.items():
            key = raw.get(base, "UNKNOWN")
            val = spec["values"].get(
                str(key),
                spec["fallback"],
            )
            raw[f"te_{base}_signed_delay_hours"] = float(val)

        values = []
        low_cat = set(
            self.manifest["feature_policy"][
                "low_cardinality_categorical"
            ]
        )

        for feature in self.manifest["feature_policy"]["model_features"]:
            if feature in low_cat:
                cats = vocab.get(feature, [])
                text = str(raw.get(feature, "UNKNOWN"))
                try:
                    # Same categorical code used by pandas Categorical
                    # during training.
                    code = cats.index(text)
                except ValueError:
                    code = -1
                values.append(float(code))
            else:
                val = raw.get(feature, medians.get(feature, 0.0))
                try:
                    val = float(val)
                except Exception:
                    val = float(medians.get(feature, 0.0))
                if not math.isfinite(val):
                    val = float(medians.get(feature, 0.0))
                values.append(val)

        return np.asarray([values], dtype=float)

    def _predict_final_hours(self, record) -> float:
        assert self.manifest is not None
        X = self._final_vector(record)
        strategy = self.manifest["selected_strategy"]

        if strategy in {"signed_regression", "direct_regression"}:
            preds = [
                float(model.predict(X)[0])
                for model in self.models
            ]
            hours = float(np.mean(preds))
            return max(hours, 0.0)

        if strategy == "multiclass_delay":
            classes = np.asarray(
                self.manifest["strategies"]["multiclass_delay"][
                    "delay_day_classes"
                ],
                dtype=float,
            )
            positive_hours = np.maximum(classes, 0.0) * 24.0
            probs = []
            for model in self.models:
                p = np.asarray(model.predict(X)[0], dtype=float)
                probs.append(p)
            avg_p = np.mean(np.vstack(probs), axis=0)
            return max(float(avg_p @ positive_hours), 0.0)

        raise RuntimeError(
            f"Unsupported final model strategy: {strategy}"
        )

    def _legacy_vector(self, record) -> np.ndarray:
        return np.array([[
            float(record.scheduled_days),
            float(record.order_quantity),
            float(record.sales),
            float(record.discount_rate),
            float(stable_code(record.shipping_mode, 17)),
            float(stable_code(record.order_region, 101)),
            float(stable_code(record.category_name, 101)),
        ]], dtype=float)

    def predict_delay(self, record) -> float:
        """
        Return delay in DAYS to preserve the current NexChain database/API
        contract. The final model itself is trained/evaluated in HOURS.
        """
        if self.models and self.manifest is not None:
            hours = self._predict_final_hours(record)
            days = hours / 24.0
            return round(max(0.0, min(days, 10.0)), 3)

        if self.legacy_model is not None:
            value = float(
                self.legacy_model.predict(
                    self._legacy_vector(record)
                )[0]
            )
            return round(max(0.0, min(value, 10.0)), 3)

        # Demo fallback only if no trained model artifact is available.
        mode_factor = {
            "First Class": 0.1,
            "Second Class": 0.5,
            "Standard Class": 1.0,
        }.get(record.shipping_mode, 0.7)
        load_factor = min(record.order_quantity / 20.0, 1.5)
        value = (
            mode_factor
            + 0.45 * load_factor
            + max(record.scheduled_days - 2, 0) * 0.22
        )
        return round(max(0.0, value), 3)


delay_model = DelayModel()
