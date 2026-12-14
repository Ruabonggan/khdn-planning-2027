"""Kế hoạch giao cố định theo Mapping, dự báo phân bổ riêng theo từng phân khúc."""

import numpy as np
import pandas as pd
import rolling
from engine import (
    INPUT,
    KEYS,
    KPI,
    SEG,
    STOCK,
    branch_open,
    budget_inputs,
    paths,
    period,
    read_actual,
    snapshot,
    year,
)
from warning import evaluate

AVG = ["Dư nợ bình quân", "Tiền gửi bình quân", "CASA bình quân"]
RATES = [
    "CIR",
    "Dự phòng / dư nợ bình quân",
    "Biên CASA sau FTP",
    "Biên tiền gửi có kỳ hạn sau FTP",
    "NOII / tiền gửi bình quân",
    "Biên tín dụng sau FTP",
]
WEIGHTS = [k + " " + s for k in STOCK[:2] for s in SEG]
EVENTS = ["Dư nợ bổ sung", "Tiền gửi bổ sung", "Tỷ lệ CASA mục tiêu"]
PLAN = "Trung tâm"


def inputs():
    data = snapshot()
    h, m, s, market, peers, demo = (pd.DataFrame(**data[k]) for k in ("hist", "m", "sc", "market", "peers", "demo"))
    r, t = np.array(data["r"]), np.array(data["t"])
    demo[INPUT] = demo[INPUT].astype(float)
    return dict(
        hist=h,
        m=m,
        r=r,
        t=t,
        sc=s,
        market=market,
        peers=peers,
        demo=demo,
        base=paths(h, ["Drift", "Tuyến tính"]),
    )


def defaults(d):
    ev = d["demo"].query("Quý==1")[KEYS[:3]].reset_index(drop=True)
    ev[EVENTS] = np.tile([0.0, 0.0, np.nan], (len(ev), 1))
    return dict(
        hist=d["hist"].copy(),
        plan=PLAN,
        override=[0.0, 0.0, 0.0],
        br=d["r"].copy(),
        fr=d["r"].copy(),
        macro=[0.0, 0.0],
        climate="Cơ sở",
        models=["Tự động"] * 2,
        back=0,
        ahead=5,
        weights=d["m"].iloc[:, 4:].to_numpy(float).copy(),
        events=ev,
        growth=np.zeros((3, 2)),
        act=d["demo"].copy(),
        cut=2,
    )


def blank(d):
    a = d["demo"].copy()
    a[INPUT] = np.nan
    a["Nguồn"] = "Chưa nhập"
    return a


def validate_actual(df, d, cut):
    if (
        len(df) != 96
        or df.duplicated(KEYS).any()
        or not df[KEYS].reset_index(drop=True).equals(d["demo"][KEYS])
    ):
        raise ValueError("Cần đúng 8 đơn vị, mỗi đơn vị đủ 3 phân khúc và 4 quý theo mẫu")
    active = df.Quý <= cut
    if np.isinf(df[INPUT].to_numpy(float)).any():
        raise ValueError("Giá trị nhập phải là số hữu hạn")
    for q in range(1, cut + 1):
        block = df[df.Quý == q]
        for keys in (STOCK, INPUT[3:]):
            if keys != STOCK and block[keys].isna().all().all():
                continue
            bad = block[keys].isna().any(axis=1)
            if bad.any():
                cities = ", ".join(block.loc[bad, "Địa bàn"].unique())
                raise ValueError(
                    f"Quý {q} mới đủ {24 - bad.sum()}/24 dòng "
                    + ("số dư" if keys == STOCK else "tài chính")
                    + f" — Bổ sung số liệu tại {cities}"
                )
    bad = df.loc[active & ((df[STOCK] < 0).any(axis=1) | (df.CASA > df["Tiền gửi"]))]
    if len(bad):
        raise ValueError(
            "Số dư phải không âm và CASA không vượt tổng tiền gửi — " + ", ".join(bad["Địa bàn"].unique())
        )


def check_weights(w):
    if w.shape != (8, 6) or not np.isfinite(w).all() or (w < 0).any() or (w > 100).any():
        raise ValueError("Nhập đủ 48 tỷ trọng trong khoảng 0% đến 100%")
    if not np.allclose(w, np.round(w, 2), rtol=0, atol=1e-8):
        raise ValueError("Tỷ trọng chỉ dùng tối đa hai chữ số thập phân")
    totals = np.rint(100 * w).astype(int).sum(axis=0)
    issues = [
        f"{k} đang là {v / 100:g}%, cần "
        + ("giảm" if v > 10000 else "tăng")
        + f" {abs(v - 10000) / 100:g} điểm phần trăm"
        for k, v in zip(WEIGHTS, totals)
        if v != 10000
    ]
    if issues:
        raise ValueError("\n\n".join(issues).replace(".", ","))
    return w / 100


def finance(stocks, op, rates, act=None, cut=0, old_rates=None):
    # Trục dữ liệu là quý, đơn vị × phân khúc, chỉ tiêu
    if (
        np.any(stocks < -1e-7)
        or not np.isfinite(stocks).all()
        or np.any(stocks[:, :, 2] > stocks[:, :, 1] + 1e-7)
    ):
        raise ValueError(
            "Phương án tạo số dư âm hoặc CASA vượt tiền gửi. Kiểm tra tỷ trọng, mô hình và khoản bổ sung"
        )
    avg = (np.concatenate([op[None, :, :], stocks[:-1]]) + stocks) / 2
    l, d, c = avg.transpose(2, 0, 1)
    r = np.tile(rates, (4, 1))
    if cut:
        r[:cut] = old_rates
    cir, risk, mc, mt, fee, ml = r.T[:, :, None]
    components = np.stack([l * ml, c * mc, (d - c) * mt, d * fee], axis=-1) / 4
    cost = components.sum(axis=-1) * cir
    prov = l * risk / 4
    if cut:
        data = act[INPUT[3:]].to_numpy(float).reshape(24, 4, 6).transpose(1, 0, 2)
        full = np.isfinite(data).all(axis=(1, 2)) & (np.arange(4) < cut)
        components[full] = data[full, :, :4]
        cost[full] = data[full, :, 4]
        prov[full] = data[full, :, 5]
    toi = components.sum(axis=-1)
    return np.concatenate(
        [stocks, components, np.stack([toi, cost, prov, toi - cost - prov], axis=-1), avg], axis=-1
    )


def frame(arr, d):
    df = d["demo"][KEYS].copy()
    df[KPI + AVG] = arr.transpose(1, 0, 2).reshape(96, -1)
    return df


def budget(d, c):
    base, t = d["base"], d["t"]
    drivers = budget_inputs(d["sc"], c["plan"], base, t, c["override"])
    a = np.array([drivers[g] for g in SEG])
    w = d["m"].iloc[:, 4:].to_numpy().reshape(8, 2, 3).transpose(0, 2, 1)
    data = []
    for q in range(5):
        val = (base[:, q] + base[:, 0] * a[:, :2] * q / 4) * w
        casa = val[:, :, 1] * (t[:, 0] + (t[:, 1] - t[:, 0]) * a[:, 2] * q / 4)
        data.append(np.dstack([val, casa]).reshape(24, 3))
    return frame(finance(np.array(data[1:]), data[0], c["br"]), d)


def full_year(df):
    return pd.concat([year(df), df.groupby("Quý")[AVG].sum().mean()])


def sensitivity_bounds(d):
    sc = d["sc"]
    v = sc.loc[(sc.Quý == "Q4") & (sc["Kịch bản"] == "Thuận lợi"), ["Dư nợ cuối", "TG cuối"]].sum().values
    return (v - d["base"][:, 4].sum(axis=0)) / d["base"][:, 0].sum(axis=0)


def forecast(d, c, raw, cut, act):
    op = branch_open(d["m"], d["base"], d["t"])[STOCK].to_numpy(float)
    actual = act[STOCK].to_numpy(float).reshape(8, 3, 4, 3).transpose(2, 0, 1, 3)
    w = c["weights"].reshape(8, 2, 3).transpose(0, 2, 1)
    check_weights(c["weights"] * 100)
    if cut:
        anchor = actual[cut - 1]
        group = anchor.sum(axis=0)
        start = np.divide(
            anchor[:, :, 2], anchor[:, :, 1], out=np.tile(d["t"][:, 0], (8, 1)), where=anchor[:, :, 1] > 0
        )
    else:
        start = np.tile(d["t"][:, 0], (8, 1))
    # Tiếp tục phần biến động tỷ lệ còn lại theo kịch bản trung tâm từ tỷ lệ thực hiện.
    # Đầu năm, phép tính này trùng tỷ lệ trung tâm trong Financial Plan.
    change = (d["t"][:, 1] - d["t"][:, 0]) * 0.5 * (4 - cut) / 4
    target = np.clip(start + change, 0.0, 1.0)
    event = c["events"][EVENTS].to_numpy(float).reshape(8, 3, 3)
    goal = np.where(np.isnan(event[:, :, 2]), target, event[:, :, 2] / 100)
    stacks = []
    for q in range(1, 5):
        if q <= cut:
            stacks.append(actual[q - 1])
            continue
        step = (q - cut) / (4 - cut)
        end = raw[q - 1] + d["base"][:, 0] * (np.array(c["macro"]) * (q - cut) / 4 + c["growth"] * step)
        # Phân bổ phần tăng net từ mốc chốt. Khoản bổ sung là số dư tăng net cuối năm.
        v = anchor[:, :, :2] + (end - group[:, :2]) * w if cut else end * w
        v = v + event[:, :, :2] * step
        casa = v[:, :, 1] * (start + (goal - start) * step)
        stacks.append(np.dstack([v, casa]))
    return frame(finance(np.array(stacks).reshape(4, 24, 3), op, c["fr"], act, cut, d["r"]), d)


def calculate(d, c):
    cut = c["cut"]
    validate_actual(c["act"], d, cut)
    act = read_actual(c["act"])
    act.loc[act.Quý > cut, KPI] = np.nan
    raw, models, auto, score, folds, ext = rolling.run(c, act, cut)
    fc = forecast(d, c, raw, cut, act)
    op = branch_open(d["m"], d["base"], d["t"])
    return dict(
        b=budget(d, c),
        f=fc,
        a=act,
        op=op,
        raw=raw,
        models=models,
        auto=auto,
        score=score,
        folds=folds,
        ext=ext,
    )


def subset(df, seg=None, codes=None):
    if seg in SEG:
        df = df[df["Phân khúc"] == seg]
    if codes:
        df = df[df["ĐVKD"].isin(codes)]
    return df


def view(res, seg=None, codes=None):
    return {k: subset(res[k], seg, codes) for k in ["b", "f", "a", "op"]}


def risk(v, cut, model):
    return evaluate(v["b"], v["f"], v["a"], v["op"], cut, model)


def report(v, q):
    a, b, f = v["a"], v["b"], v["f"]
    y, z = year(f), year(b)
    u, w = period(a, q), period(b, q)
    return (
        pd.DataFrame(
            {
                "Thực hiện trong quý": period(a, q, "Q"),
                "Kế hoạch quý": period(b, q, "Q"),
                "Thực hiện đến kỳ": u,
                "Kế hoạch đến kỳ": w,
                "Thực hiện trừ kế hoạch đến kỳ": u - w,
                "Dự báo năm": y,
                "Kế hoạch năm": z,
                "Dự báo trừ kế hoạch năm": y - z,
                "Dự kiến hoàn thành (%)": 100 * y / z.replace(0, np.nan),
            }
        )
        .rename_axis("KPI")
        .reset_index()
    )
