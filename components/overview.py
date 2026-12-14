from copy import deepcopy

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from engine import SEG, STOCK, year
from planning import (
    PLAN,
    forecast,
    full_year,
    risk,
    sensitivity_bounds,
    subset,
)
from visuals import (
    BLUE,
    RED,
    TEAL,
    area,
    cards,
    delta,
    div,
    fmt,
    hero,
    note,
    pct,
    plot,
    pretty,
    progress_table,
    ratios,
    section,
    table,
    trend,
    waterfall,
)
from workbooks import NAMES

from components.common import S, effects, read_rates, submit, subnav


def macro(ctx):
    d, c = ctx.d, ctx.c
    section("Tác động của ngành đến dự báo năm 2027")
    st.caption("Chỉ thay đổi dự báo các quý còn lại. Kế hoạch đã giao và số thực hiện được giữ nguyên")
    bumps = sensitivity_bounds(d) * 100
    kinds = ["Cơ sở", "Bất lợi", "Thuận lợi", "Tùy chỉnh"]
    pick = st.radio(
        "Kịch bản tín dụng và huy động toàn ngành",
        kinds,
        index=kinds.index(c["climate"]),
        horizontal=True,
        key="climate" + str(S.rev),
    )
    if pick == "Tùy chỉnh":
        vals = [
            cc.number_input(
                name + " so với cơ sở (điểm phần trăm)",
                -5.0,
                5.0,
                float(c["macro"][j] * 100),
                0.1,
                key=f"custom{S.rev}{j}",
            )
            for j, (cc, name) in enumerate(
                zip(st.columns(2), ["Tăng trưởng tín dụng", "Tăng trưởng huy động"])
            )
        ]
    else:
        vals = bumps * 0 if pick == "Cơ sở" else bumps * (-1 if pick == "Bất lợi" else 1)
    st.caption(
        f"Điều chỉnh tăng trưởng dư nợ {fmt(vals[0], 2, True)} và tiền gửi {fmt(vals[1], 2, True)} điểm phần trăm theo năm. Mô phỏng tỷ lệ thuận với số quý còn lại"
    )
    st.caption(
        "Biên độ có sẵn lấy từ kịch bản Financial Plan, giới hạn theo sai số lịch sử. Tùy chỉnh giả định mức truyền dẫn 1:1, chưa ước lượng quan hệ nhân quả"
    )
    nextc = deepcopy(c)
    nextc.update(climate=pick, macro=list(np.array(vals) / 100))
    try:
        test = forecast(d, nextc, ctx.z["raw"], ctx.q, ctx.z["a"])
        no = forecast(d, dict(nextc, macro=[0, 0]), ctx.z["raw"], ctx.q, ctx.z["a"])
        y, x = [year(subset(t, ctx.seg)) for t in (test, no)]
        p = year(ctx.v["b"]).PBT
        note(
            "So với kịch bản cơ sở, lợi nhuận trước thuế "
            + delta(y.PBT - x.PBT, "", 1, " tỷ")
            + f" &nbsp; Tỷ lệ hoàn thành dự kiến từ {pct(div(x.PBT, p))} lên {pct(div(y.PBT, p))}".replace(
                " lên ", " đến "
            )
        )
        if st.button("Áp dụng kịch bản ngành", type="primary", disabled=ctx.q == 4):
            submit(ctx, nextc, "Đã áp dụng kịch bản ngành " + pick.lower())
    except ValueError as e:
        st.error(str(e))
    with st.expander("Bối cảnh vĩ mô và so sánh với các ngân hàng"):
        st.caption("Các mốc lúc lập kế hoạch. GDP, FDI và số doanh nghiệp dùng để tham khảo")
        table(d["market"].iloc[[0, 1, 2, 3, 6, 7], :4].astype({"Kỳ": str}), percent=["Số liệu"], places=2)
        table(d["peers"], percent=["CASA", "NIM", "COF", "CIR"], places=2)
        st.caption("Số liệu hợp nhất năm 2025, phạm vi toàn ngân hàng")


def plan(ctx):
    d, c = ctx.d, ctx.c
    section("Điều chỉnh kế hoạch toàn khối năm 2027")
    opts = list(d["sc"]["Kịch bản"].unique())
    rev = str(S.rev)
    pick = st.radio("Kịch bản kế hoạch", opts, index=opts.index(c["plan"]), horizontal=True, key="plan" + rev)
    end = (
        d["sc"]
        .loc[(d["sc"]["Kịch bản"] == pick) & (d["sc"].Quý == "Q4"), ["Dư nợ cuối", "TG cuối"]]
        .sum()
        .values
    )
    op = d["base"][:, 0].sum(axis=0)
    mode = st.radio(
        "Cách giao chỉ tiêu", ["Số dư cuối năm", "Tăng trưởng năm"], horizontal=True, key="method" + rev
    )
    override = []
    cc = st.columns(3)
    for j, k in enumerate(STOCK[:2]):
        val = end[j] + (op[j] * c["override"][j] / 100 if c["plan"] == pick else 0)
        key = "bd" + str(j) + pick + mode + rev
        if mode == "Số dư cuối năm":
            goal = cc[j].number_input(
                k + " cuối năm (tỷ đồng)",
                float(op[j] * 0.8),
                float(op[j] * 1.6),
                float(np.clip(val, op[j] * 0.8, op[j] * 1.6)),
                1000.0,
                format="%.2f",
                key=key,
            )
            cc[j].caption("Tăng trưởng năm " + pct(goal / op[j] - 1))
        else:
            rate = cc[j].number_input(
                "Tăng trưởng " + k.lower() + " (%)",
                -20.0,
                60.0,
                float(np.clip((val / op[j] - 1) * 100, -20, 60)),
                0.5,
                format="%.3f",
                key=key,
            )
            goal = op[j] * (1 + rate / 100)
            cc[j].caption("Số dư cuối năm " + fmt(goal) + " tỷ đồng")
        override.append((goal - end[j]) / op[j] * 100)
    override.append(
        cc[2].number_input(
            "Điều chỉnh tỷ lệ CASA (điểm phần trăm)",
            -10.0,
            10.0,
            float(c["override"][2]),
            0.1,
            key="bdc" + rev,
            help="Cộng vào tỷ lệ CASA cuối năm của từng phân khúc trong kịch bản đã chọn",
        )
    )
    cc[2].caption("Áp dụng cho cả ba phân khúc")
    with st.expander("Giả định thu nhập, chi phí và dự phòng của kế hoạch"):
        br = read_rates(c["br"], "br")
    trial = deepcopy(c)
    trial.update(plan=pick, override=override, br=br)
    section("Xem trước tác động đến toàn khối")
    from planning import budget

    try:
        nxt = dict(ctx.z, b=budget(d, trial))
    except ValueError as ex:
        st.error(str(ex))
        return
    orig, old, new = [full_year(z["b"]) for z in (ctx.base, ctx.z, nxt)]
    idx = STOCK + ["TOI", "OPEX", "Dự phòng", "PBT"]
    tab = pd.DataFrame(
        {
            "KPI": idx,
            "Kế hoạch gốc": orig[idx],
            "Đang áp dụng": old[idx],
            "Mô phỏng": new[idx],
            "So với gốc": new[idx] - orig[idx],
            "Thay đổi (%)": 100 * (new[idx] / orig[idx] - 1),
        }
    )
    table(pretty(tab), signed=["So với gốc", "Thay đổi (%)"], places=2)
    x, y = st.columns([1, 1])
    if x.button("Áp dụng kế hoạch mô phỏng", type="primary", icon=":material/check:", width="stretch"):
        submit(ctx, trial, "Đã cập nhật kế hoạch và phân bổ cho 8 đơn vị")
    if y.button("Khôi phục kế hoạch gốc", width="stretch", icon=":material/restart_alt:"):
        submit(
            ctx, dict(c, plan=PLAN, br=d["r"].copy(), override=[0.0, 0.0, 0.0]), "Đã khôi phục kế hoạch gốc"
        )
    section("Phân bổ chỉ tiêu và rủi ro tại 8 đơn vị")
    prior = ctx.z
    if np.allclose(new, old, atol=1e-7, rtol=0):
        prior = (
            S.previous[0]
            if S.previous and not np.allclose(year(S.previous[0]["b"]), year(ctx.z["b"]), atol=1e-7, rtol=0)
            else ctx.base
        )
        st.caption("So với lần giao trước hoặc kế hoạch gốc khi chưa có thay đổi trong phiên")
    else:
        st.caption("Xem trước so với kế hoạch đang áp dụng")
    effects(ctx, nxt, dict(ctx.z, b=prior["b"]), ctx.q, ctx.q, ctx.seg)


def show(ctx):
    v, q = ctx.v, ctx.q
    i = subnav(1, ["Tổng quan", "Hiệu quả kinh doanh", "Điều chỉnh kế hoạch"])
    if i == 2:
        return plan(ctx)
    if i == 1:
        section("Cơ cấu danh mục qua các quý năm 2027")
        share = st.toggle("Xem tỷ trọng trong danh mục")
        by = "Phân khúc" if ctx.seg not in SEG else "Địa bàn"
        for cc, k in zip(st.columns(2), STOCK[:2]):
            with cc:
                area(v["f"], k, by, ctx.time, share)
        l, r = st.columns(2)
        with l:
            cf = v["f"].copy()
            cf["Có kỳ hạn"] = cf["Tiền gửi"] - cf.CASA
            split = cf.groupby("Quý")[["CASA", "Có kỳ hạn"]].sum()
            if share:
                split = split.div(split.sum(axis=1).replace(0, np.nan), axis=0)
            g = go.Figure()
            for k, col in zip(split, [BLUE, TEAL]):
                g.add_scatter(
                    x=["Q1", "Q2", "Q3", "Q4"], y=split[k], name=k, stackgroup="one", line_color=col
                )
            g.update_yaxes(tickformat=".0%" if share else ",.0f")
            plot("Tiền gửi cuối kỳ theo kỳ hạn", ctx.time + (" / %" if share else " / Tỷ đồng"), g)
        with r:
            g = go.Figure()
            for block, col, name in [("b", RED, "Kế hoạch"), ("f", BLUE, "Dự báo")]:
                y = year(v[block], by).PBT
                g.add_bar(x=y.index, y=y.values, marker_color=col, name=name)
            plot("Đóng góp lợi nhuận trước thuế", ctx.seg + " / Cả năm 2027 / Tỷ đồng", g)
        progress_table(v, q)
        return
    f, b = year(v["f"]), year(v["b"])
    main = ["Dư nợ", "Tiền gửi", "TOI", "PBT"]
    hero(
        "Dự kiến hoàn thành kế hoạch 2027",
        ctx.seg + " / " + ctx.time,
        [
            (t, pct(div(f[k], b[k])), delta(f[k] - b[k], k, 1, " tỷ") + " &nbsp; so với KH")
            for t, k in zip(
                ["Dư nợ cuối năm", "Tiền gửi cuối năm", "Tổng thu nhập", "Lợi nhuận trước thuế"], main
            )
        ],
    )
    r = risk(v, q, ctx.model)
    high = r.loc[r["Trạng thái"] == "Rủi ro cao", "ĐVKD"].nunique()
    insight = (
        f"<b>{high}/8 đơn vị</b> có ít nhất một chỉ tiêu rủi ro cao"
        if 0 < q < 4
        else ("Đã kết thúc năm" if q == 4 else "Chưa có số thực hiện để đánh giá rủi ro")
    )
    if any(ctx.c["macro"]):
        try:
            no = forecast(ctx.d, dict(ctx.c, macro=[0, 0]), ctx.z["raw"], q, ctx.z["a"])
            orig = year(subset(no, ctx.seg)).PBT
        except ValueError:
            orig = np.nan
            st.warning("Không thể so với kịch bản cơ sở do một đơn vị có số dư âm khi bỏ tác động ngành")
        insight += (
            " &nbsp; Kịch bản "
            + ctx.c["climate"].lower()
            + " làm PBT "
            + delta(f.PBT - orig, "", 1, " tỷ")
            + f" so với cơ sở, tỷ lệ hoàn thành từ {pct(div(orig, b.PBT))} đến {pct(div(f.PBT, b.PBT))}"
        )
    else:
        gap = min(main, key=lambda k: div(f[k], b[k]))
        insight += " &nbsp; " + (
            NAMES[gap] + " có tỷ lệ hoàn thành dự kiến thấp nhất"
            if f[gap] < b[gap]
            else "Bốn chỉ tiêu chính đều dự kiến đạt kế hoạch"
        )
    note(insight)

    def go_macro():
        S.mainnav = "Dự báo kinh doanh"
        S.last2 = "Kịch bản và độ nhạy"
        S.sub2 = S.last2

    st.button(
        "Xem và điều chỉnh kịch bản ngành",
        on_click=go_macro,
        icon=":material/arrow_forward:",
        type="tertiary",
    )
    section("Dự báo năm 2027 so với kế hoạch")
    st.caption(
        "Đơn vị tỷ đồng / Phần trăm trên thẻ là tỷ lệ dự báo so với kế hoạch. Đường xanh lá là số thực hiện, nét đứt là dự báo"
    )
    cards(
        v,
        q,
        STOCK + ["PBT", "TOI", "NOII", "OPEX", "Dự phòng"],
        orig=year(ctx.orig["b"]) if ctx.sim else None,
        old=ctx.old,
    )
    l, r = st.columns(2)
    with l:
        trend(v, q, "Dư nợ", ctx.seg, ctx.d["hist"], ctx.seg)
    with r:
        waterfall(v, ctx.seg)
    with st.expander("Tỷ lệ tài chính và tiến độ thực hiện"):
        ratios(v)
        st.caption("Vòng ngoài xanh là dự báo, vòng trong đỏ là kế hoạch")
        progress_table(v, q)
