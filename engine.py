"""Financial planning calculations. Monetary values are VND billion."""

from pathlib import Path

import numpy as np
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent / "data"
SEG = ["DN lớn", "SME", "FDI"]
MODELS = ["Drift", "Tuyến tính", "Giữ nguyên", "Cùng mùa"]
STOCK = ["Dư nợ", "Tiền gửi", "CASA"]
COMP = ["Lãi vay", "Lãi CASA", "Lãi kỳ hạn", "NOII"]
FLOW = COMP + ["TOI", "OPEX", "Dự phòng", "PBT"]


def snapshot():
    return json.loads((ROOT / "demo.json").read_text(encoding="utf8"))


def predict(y, h, model):
    y = np.asarray(y, float)
    if model == "Drift":
        return y[-1] + h * (y[-1] - y[0]) / (len(y) - 1)
    if model == "Tuyến tính":
        slope, intercept = np.polyfit(np.arange(len(y)), y, 1)
        return intercept + slope * (len(y) + h - 1)
    if model == "Cùng mùa":
        return y[-4 + (h - 1) % 4]
    return y[-1]


def cols(product):
    return [product + "_" + seg for seg in ["large", "sme", "fdi"]]


def paths(history, models):
    out = np.zeros((3, 5, 2))
    for k, product in enumerate(["loan", "dep"]):
        obs = history[history[product + "_train"] == 1]
        for j, c in enumerate(cols(product)):
            out[j, :, k] = [max(0, predict(obs[c], h, models[k])) for h in range(1, 6)]
    return out


def year(df, group=None):
    if group is None:
        return pd.concat([df[df.Quý == 4][STOCK].sum(), df[FLOW].sum()])
    return df[df.Quý == 4].groupby(group)[STOCK].sum().join(df.groupby(group)[FLOW].sum())


KEYS = ["ĐVKD", "Địa bàn", "Phân khúc", "Quý"]
INPUT = STOCK + COMP + ["OPEX", "Dự phòng"]
KPI = STOCK + FLOW


def read_actual(df):
    df = df.copy()
    df["TOI"] = df[COMP].sum(axis=1, min_count=len(COMP))
    df["PBT"] = df.TOI - df.OPEX - df["Dự phòng"]
    return df


def budget_inputs(scenarios, scenario, base, ratio, overrides):
    dl, dd, dc = overrides
    dr = {}
    target = scenarios[(scenarios["Kịch bản"] == scenario) & (scenarios["Quý"] == "Q4")]
    for _, r in target.iterrows():
        j = SEG.index(r["Phân khúc"])
        loan = (r["Dư nợ cuối"] - base[j, 4, 0]) / base[j, 0, 0] + dl / 100
        dep = (r["TG cuối"] - base[j, 4, 1]) / base[j, 0, 1] + dd / 100
        change = (r["CASA cuối"] / r["TG cuối"] - ratio[j, 0] + dc / 100) / (ratio[j, 1] - ratio[j, 0])
        dr[SEG[j]] = (loan, dep, change)
    return dr


def annual_detail(df):
    return year(df, KEYS[:3]).reset_index()


def period(df, q, mode="YTD"):
    if q == 0:
        return pd.Series(np.nan, index=KPI)
    this = df[df.Quý == q]
    flow = df[df.Quý <= q] if mode == "YTD" else this

    def complete(rows, keys):
        return rows[keys].sum(min_count=max(1, len(rows)))

    return pd.concat([complete(this, STOCK), complete(flow, FLOW)])


def branch_open(mapping, base, ratio):
    out = []
    for row in mapping.itertuples(index=False, name=None):
        for j, g in enumerate(SEG):
            l = base[j, 0, 0] * row[4 + j]
            d = base[j, 0, 1] * row[7 + j]
            out.append([row[0], row[1], g, l, d, d * ratio[j, 0]])
    return pd.DataFrame(out, columns=KEYS[:3] + STOCK)
