"""Kịch bản cục bộ, không thay đổi cấu hình đã áp dụng."""

import numpy as np
import pandas as pd
from engine import INPUT, SEG, STOCK, year
from planning import forecast, subset
from warning import features


def probability(model, row, amounts, budget):
    amounts = np.atleast_1d(amounts)
    frame = pd.DataFrame({k: float(row[k]) for k in ("Actual", "Đầu năm", "Quý")}, index=range(len(amounts)))
    frame["Forecast"] = amounts
    frame["Budget"] = float(budget)
    x = features(frame)
    scores = model[0].transform(x) * model[1].coef_[0]
    return model.predict_proba(x)[:, 1], scores


def minimum(model, row, budget, goal, lo, hi):
    # Với mục tiêu cố định, logit tuyến tính theo dự báo. Tìm theo bước 0,01 tỷ.
    a, b = int(np.ceil(lo * 100)), int(np.floor(hi * 100))
    if a > b:
        return None
    p = probability(model, row, [a / 100, b / 100], budget)[0]
    if p[0] < goal:
        return a / 100
    if p[1] >= goal:
        return None
    while a < b:
        mid = (a + b) // 2
        if probability(model, row, [mid / 100], budget)[0][0] < goal:
            b = mid
        else:
            a = mid + 1
    return a / 100


def levels(rr):
    top = rr.groupby("ĐVKD")["Xác suất hụt"].agg(["max", "count"])
    return pd.Series(
        np.select(
            [top["count"] < 3, top["max"] >= 0.7, top["max"] >= 0.4],
            ["Chưa đủ dữ liệu", "Rủi ro cao", "Cần theo dõi"],
            default="Rủi ro thấp",
        ),
        index=top.index,
    )


def demo_quarter(d, base, df, q):
    out = df.copy()
    mask = out.Quý == q
    block = out.loc[mask, INPUT].copy()
    ref = d["demo"] if q <= 2 else base["f"]
    values = ref.loc[mask, INPUT].copy()
    if q > 2:
        # Cố định theo quý, độc lập với kịch bản người dùng.
        rng = np.random.default_rng(202700 + q)
        values *= rng.uniform(0.975, 1.025, values.shape)
        values["CASA"] = np.minimum(values["CASA"], values["Tiền gửi"])
    changed = block.isna().any(axis=1)
    block = block.fillna(values)
    missing = df.loc[mask, STOCK].isna()
    cap = missing.CASA & ~missing["Tiền gửi"]
    block.loc[cap, "CASA"] = np.minimum(block.loc[cap, "CASA"], block.loc[cap, "Tiền gửi"])
    floor = missing["Tiền gửi"] & ~missing.CASA
    block.loc[floor, "Tiền gửi"] = np.maximum(block.loc[floor, "CASA"], block.loc[floor, "Tiền gửi"])
    out.loc[mask, INPUT] = block
    out.loc[changed.index[changed], "Nguồn"] = "Có số mô phỏng"
    return out


def volume(ctx):
    y = year(ctx.v["f"])
    op = ctx.v["op"][STOCK].sum()
    for j, title in enumerate(["Tăng trưởng dư nợ", "Tăng trưởng tiền gửi", "Tỷ lệ CASA cuối năm"]):
        vals = []
        for sign in (-1, 1):
            cfg = ctx.c.copy()
            if j < 2:
                cfg["growth"] = cfg["growth"].copy()
                ix = SEG.index(ctx.seg) if ctx.seg in SEG else slice(None)
                cfg["growth"][ix, j] += sign * 0.01
                initial = y[STOCK[j]] / op[STOCK[j]] - 1
            else:
                # Dịch cơ cấu tại từng đơn vị, giữ nguyên tiền gửi.
                ev = cfg["events"].copy()
                end = ctx.z["f"].query("Quý==4").reset_index(drop=True)
                use = end["Tiền gửi"] > 0
                if ctx.seg in SEG:
                    use &= end["Phân khúc"] == ctx.seg
                if not use.any():
                    raise ValueError("Không đủ tiền gửi để thử thay đổi tỷ lệ CASA")
                ratio = end.loc[use, "CASA"] / end.loc[use, "Tiền gửi"]
                new = (ratio + sign * 0.01).clip(0, 1)
                ev.loc[use, "Tỷ lệ CASA mục tiêu"] = new * 100
                cfg["events"] = ev
                initial = y.CASA / y["Tiền gửi"]
            result = year(subset(forecast(ctx.d, cfg, ctx.z["raw"], ctx.q, ctx.z["a"]), ctx.seg))
            after = result.CASA / result["Tiền gửi"] if j == 2 else result[STOCK[j]] / op[STOCK[j]] - 1
            vals.append((result.PBT - y.PBT, (f"{initial:.2%} → {after:.2%}").replace(".", ",")))
        yield title, vals
