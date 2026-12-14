"""Ước lượng theo thời gian lịch, không ghép Q3/26 với Q1/27 như hai quý liên tiếp."""

import numpy as np
import pandas as pd
from engine import MODELS, SEG, STOCK, cols

PRODUCTS = ["loan", "dep"]
AUTO = "Tự động"


def series(history, actual, cut, k):
    product = PRODUCTS[k]
    obs = history.loc[history[product + "_train"] == 1]
    x = np.array(
        [pd.Period(q, freq="Q").ordinal - pd.Period("2026Q4", freq="Q").ordinal for q in obs.quarter]
    )
    y = obs[cols(product)].to_numpy(float)
    if cut:
        recent = actual[actual.Quý <= cut].groupby(["Quý", "Phân khúc"])[STOCK[k]].sum().unstack()[SEG]
        x = np.r_[x, 1 : cut + 1]
        y = np.vstack([y, recent.to_numpy()])
    return x, y


def estimate(x, y, at, model):
    if model == "Giữ nguyên":
        return y[-1].copy()
    if model == "Tuyến tính":
        slope, intercept = np.polyfit(x, y, 1)
        return intercept + slope * at
    if model == "Cùng mùa":
        # Q4/26 chỉ là ước tính. Tìm cùng quý thực hiện gần nhất còn quan sát được.
        found = np.flatnonzero((at - x) % 4 == 0)
        if len(found):
            return y[found[-1]].copy()
    return y[-1] + (at - x[-1]) * (y[-1] - y[0]) / (x[-1] - x[0])


def label(t):
    return str(pd.Period("2026Q4", freq="Q") + int(t))


def validate_models(x, y, k, h):
    rows = []
    for n in range(6 if k == 0 else 5, len(x)):
        target = x[n - 1] + h
        pos = np.flatnonzero(x == target)
        if not len(pos):
            continue
        observed = y[pos[0]].sum()
        for model in MODELS:
            pred = estimate(x[:n], y[:n], target, model).clip(0).sum()
            rows.append(
                [STOCK[k], model, h, label(x[n - 1]), label(target), n, observed, pred, pred - observed]
            )
    detail = pd.DataFrame(
        rows,
        columns=[
            "KPI",
            "Mô hình",
            "Số quý dự báo",
            "Quý cuối mẫu",
            "Quý kiểm tra",
            "Số quý học",
            "Thực hiện",
            "Dự báo",
            "Sai số",
        ],
    )
    summary = []
    for model, g in detail.groupby("Mô hình", sort=False):
        err = g["Sai số"]
        total = g["Thực hiện"].abs().sum()
        summary.append(
            [
                STOCK[k],
                model,
                h,
                len(g),
                err.abs().mean(),
                err.abs().sum() / total if total else np.nan,
                err.mean(),
            ]
        )
    return pd.DataFrame(
        summary, columns=["KPI", "Mô hình", "Số quý dự báo", "Số lượt", "MAE", "WAPE", "Bias"]
    ).sort_values("WAPE", kind="stable"), detail


def run(cfg, act, cut):
    checks = []
    folds = []
    selected = []
    best = []
    future = []
    comparison = []
    for k in range(2):
        x, y = series(cfg["hist"], act, cut, k)
        h = cfg["back"] or max(1, 4 - x[-1])
        summary, detail = validate_models(x, y, k, h)
        checks.append(summary)
        folds.append(detail)
        ranked = summary.dropna(subset=["WAPE"])
        if ranked.empty:
            raise ValueError(f"Chưa tính được WAPE cho {STOCK[k].lower()}. Kiểm tra lịch sử và kỳ kiểm định")
        auto = ranked.iloc[0]["Mô hình"]
        chosen = cfg["models"][k]
        if chosen == AUTO:
            chosen = auto
        selected.append(chosen)
        best.append(auto)
        for t in range(x[-1] + 1, x[-1] + 1 + max(cfg["ahead"], 4 - x[-1])):
            vect = estimate(x, y, t, chosen).clip(0)
            comparison.append(
                [STOCK[k], label(t), auto, estimate(x, y, t, auto).clip(0).sum(), chosen, vect.sum(), *vect]
            )
        future.append([estimate(x, y, q, chosen).clip(0) for q in range(1, 5)])
    cmp = pd.DataFrame(comparison, columns=["KPI", "Kỳ", "Đề xuất", "Tự động", "Đang dùng", "Đã chọn", *SEG])
    return (
        np.array(future).transpose(1, 2, 0),
        selected,
        best,
        pd.concat(checks, ignore_index=True),
        pd.concat(folds, ignore_index=True),
        cmp,
    )
