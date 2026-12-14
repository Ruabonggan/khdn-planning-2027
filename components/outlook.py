from copy import deepcopy

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from engine import COMP, MODELS, SEG, STOCK, cols, year
from planning import RATES, calculate, defaults, forecast, subset
from rolling import AUTO, PRODUCTS
from visuals import (
    BLUE,
    GREEN,
    RED,
    TEAL,
    cards,
    delta,
    fmt,
    hero,
    note,
    pct,
    plot,
    pretty,
    section,
    table,
    trend,
)

from components.common import S, read_rates, submit, subnav


def drivers(ctx):
    if ctx.q == 4:
        st.info("Đã chốt quý IV, không còn quý để điều chỉnh dự báo năm 2027")
        return
    d, c = ctx.d, ctx.c
    section("Điều chỉnh triển vọng theo phân khúc")
    st.caption(
        "Nhập mức thay đổi tăng trưởng năm so với dự báo sau cập nhật thực hiện và tác động ngành. Mỗi điểm phần trăm tương ứng 1% số dư đầu năm"
    )
    cfg = deepcopy(c)
    base = forecast(d, dict(c, growth=np.zeros((3, 2))), ctx.z["raw"], ctx.q, ctx.z["a"])
    before = year(base, "Phân khúc")
    for j, g in enumerate(SEG):
        if ctx.seg in SEG and ctx.seg != g:
            continue
        cc = st.columns([1, 2, 2])
        cc[0].markdown("**" + g + "**")
        for k, key in enumerate(STOCK[:2]):
            cfg["growth"][j, k] = (
                cc[k + 1].number_input(
                    key + " (điểm phần trăm)",
                    -15.0,
                    15.0,
                    float(c["growth"][j, k] * 100),
                    0.1,
                    key=f"g{S.rev}{g}{k}",
                )
                / 100
            )
            op = ctx.z["op"].loc[ctx.z["op"]["Phân khúc"] == g, key].sum()
            cc[k + 1].caption(
                f"Dự báo cuối năm {fmt(before.at[g, key])} → {fmt(before.at[g, key] + op * cfg['growth'][j, k])} tỷ"
            )
    section("Các giả định tài chính cho toàn khối")
    st.caption(
        "Áp dụng cho các quý còn lại. Biên FTP là giả định quản trị. Thu ngoài lãi ước tính theo tiền gửi bình quân"
    )
    cfg["fr"] = read_rates(c["fr"], "fr")
    try:
        test = forecast(d, cfg, ctx.z["raw"], ctx.q, ctx.z["a"])
        y = year(subset(test, ctx.seg))
        x = year(ctx.v["f"])
        note(
            f"{ctx.seg} / Tác động dự kiến so với hiện tại &nbsp; TOI "
            + delta(y.TOI - x.TOI, "", 1, " tỷ")
            + " &nbsp; PBT "
            + delta(y.PBT - x.PBT, "", 1, " tỷ")
        )
        if st.button("Cập nhật dự báo và kết quả tài chính", type="primary", disabled=ctx.q == 4):
            submit(ctx, cfg, "Đã cập nhật dự báo và kết quả tài chính")
    except ValueError as e:
        st.error(str(e))
    if st.button(
        "Khôi phục giả định dự báo",
        help="Đặt lại điều chỉnh phân khúc, ngành, tỷ trọng, giả định tài chính và khoản bổ sung. Giữ nguyên số thực hiện và mô hình",
    ):
        init = defaults(d)
        submit(
            ctx,
            dict(c, **{k: init[k] for k in ["growth", "fr", "weights", "events", "climate", "macro"]}),
            "Đã khôi phục giả định dự báo",
        )
    st.caption(
        "Các khoản bổ sung riêng của chi nhánh được nhập ở mục Phân bổ danh mục trong tab Đơn vị kinh doanh"
    )


def tornado(ctx):
    section("Độ nhạy của lợi nhuận trước thuế")
    if ctx.q == 4:
        st.info("Đã chốt quý IV, không còn quý dự báo")
        return
    y = year(ctx.v["f"]).PBT
    rows = []
    for j, name in enumerate(RATES):
        values = []
        r = ctx.c["fr"][j]
        for sign in [-1, 1]:
            rates = ctx.c["fr"].copy()
            rates[j] = np.clip(r + sign * (0.01 if j == 0 else 0.001), 0, 1 if j == 0 else 0.15)
            f = forecast(ctx.d, dict(ctx.c, fr=rates), ctx.z["raw"], ctx.q, ctx.z["a"])
            values.append((year(subset(f, ctx.seg)).PBT - y, pct(r) + " → " + pct(rates[j])))
        rows.append((name, values))
    from scenario import volume

    try:
        rows.extend(volume(ctx))
    except ValueError as error:
        st.warning("Không tính được đầy đủ biến quy mô cho phương án này. " + str(error))
    rows.sort(key=lambda a: max(abs(x[0]) for x in a[1]))
    best, trial = max(((name, pair) for name, pairs in rows for pair in pairs), key=lambda a: abs(a[1][0]))
    note(
        f"Tác động lớn nhất trong các mức thử &nbsp; <b>{best}</b> {trial[1]} &nbsp; / &nbsp; PBT "
        + delta(trial[0], "", 1, " tỷ đồng")
    )

    g = go.Figure()
    for idx in [0, 1]:
        vals = [v[idx][0] for k, v in rows]
        g.add_bar(
            y=[k for k, v in rows],
            x=vals,
            orientation="h",
            marker_color=[GREEN if v >= 0 else RED for v in vals],
            text=[fmt(v, 1, True) for v in vals],
            textposition="outside",
            cliponaxis=False,
            customdata=[v[idx][1] for k, v in rows],
            hovertemplate="%{y}<br>%{customdata}<br>PBT %{x:+,.1f} tỷ<extra></extra>",
        )
    lim = max(abs(t[0]) for _, row in rows for t in row) or 1
    g.update_layout(barmode="relative")
    g.update_xaxes(range=[-lim * 1.28, lim * 1.28])
    plot(
        "Thay đổi PBT năm 2027 so với dự báo đang áp dụng",
        ctx.seg + " / Tỷ đồng / Xanh lá tăng lợi nhuận, đỏ giảm lợi nhuận",
        g,
        505,
        False,
    )
    st.caption(
        "Mỗi lần chỉ thay đổi một biến. Tăng trưởng dư nợ, tiền gửi, tỷ lệ CASA và CIR thay đổi 1 điểm phần trăm, các biên và tỷ lệ còn lại thay đổi 0,10 điểm phần trăm. Chỉ tính cho các quý chưa chốt"
    )
    with st.expander("Xem tác động theo từng mức giả định"):
        table(
            pd.DataFrame(
                [[k, v[0][1], v[0][0], v[1][1], v[1][0]] for k, v in rows[::-1]],
                columns=[
                    "Giả định",
                    "Mức giảm",
                    "Chênh lệch PBT khi giảm",
                    "Mức tăng",
                    "Chênh lệch PBT khi tăng",
                ],
            ),
            signed=["Chênh lệch PBT khi giảm", "Chênh lệch PBT khi tăng"],
        )


def models(ctx):
    c, d = ctx.c, ctx.d
    section("Lựa chọn mô hình dự báo toàn khối")
    st.caption(
        "Ước lượng theo từng phân khúc. Chọn phương pháp theo sai số tổng khối trên các quý có kết quả quan sát. Khi có số thực hiện, mô hình tự chạy lại"
    )
    nextc = deepcopy(c)
    cc = st.columns(2)
    for j, k in enumerate(STOCK[:2]):
        auto = cc[j].radio(
            k,
            ["Tự động", "Tự chọn"],
            index=int(c["models"][j] != AUTO),
            horizontal=True,
            key="mo" + str(j) + str(S.rev),
        )
        nextc["models"][j] = (
            AUTO
            if auto == AUTO
            else cc[j].selectbox(
                "Phương pháp cho " + k.lower(),
                MODELS,
                index=MODELS.index(ctx.z["models"][j]),
                key="manual" + str(j) + str(S.rev),
            )
        )
    a, b = st.columns(2)
    nextc["ahead"] = a.number_input(
        "Số quý muốn xem dự báo",
        1,
        12,
        int(c["ahead"]),
        key="ahead" + str(S.rev),
        help="Từ quý sau quan sát gần nhất. Kế hoạch năm 2027 vẫn tính trọn năm",
    )
    nextc["back"] = b.selectbox(
        "Kiểm định khả năng dự báo trước bao nhiêu quý?",
        range(6),
        index=int(c["back"]),
        format_func=lambda h: f"{h} quý" if h else "Tự động theo kỳ còn lại",
        key="back" + str(S.rev),
    )
    hcols = [x for p in PRODUCTS for x in cols(p)]
    with st.expander("Xem và hiệu chỉnh dữ liệu lịch sử dùng để dự báo"):
        from workbooks import HIST

        st.caption(
            "Đơn vị tỷ đồng. Chỉ chỉnh các quý đủ điều kiện. Lịch sử gốc và Budget được giữ nguyên, có thể bổ sung quý IV/2026 nếu có đủ số thực hiện"
        )
        mask = c["hist"].loan_train.eq(1)
        grid = c["hist"].loc[mask, ["quarter", *hcols]].copy()
        if "2026Q4" not in grid.quarter.values:
            grid.loc[20] = ["2026Q4", *([np.nan] * 6)]
        edit = st.data_editor(
            grid.rename(columns=HIST),
            disabled=["Kỳ"],
            hide_index=True,
            key="hist" + str(S.rev),
            width="stretch",
        ).rename(columns={v: k for k, v in HIST.items()})
        for idx, row in edit.iterrows():
            if row.quarter == "2026Q4" and row[hcols].isna().all():
                nextc["hist"] = nextc["hist"].query("quarter!='2026Q4'")
                continue
            if row.quarter == "2026Q4":
                nextc["hist"].loc[idx, ["quarter", "loan_train", "dep_train"]] = ["2026Q4", 1, 1]
            for p in PRODUCTS:
                if nextc["hist"].at[idx, p + "_train"] == 1:
                    vals = row[cols(p)].to_numpy(float)
                    if not np.isfinite(vals).all() or min(vals) < 0 or sum(vals) == 0:
                        st.error("Kiểm tra lại số dư tại " + row.quarter)
                        return
                    nextc["hist"][cols(p)] = nextc["hist"][cols(p)].astype(float)
                    nextc["hist"].loc[idx, cols(p)] = vals
                elif row[cols(p)].notna().any():
                    st.error("Tiền gửi trước Q2/2024 không cùng chuỗi dữ liệu")
                    return
    if st.button("Khôi phục lịch sử và lựa chọn tự động"):
        submit(
            ctx,
            dict(c, hist=d["hist"].copy(), models=[AUTO, AUTO], back=0, ahead=5),
            "Đã khôi phục lịch sử và mô hình",
        )
    try:
        res = calculate(d, nextc)
    except ValueError as e:
        st.error(str(e))
        return
    summary = res["score"]
    if "Cùng mùa" in res["models"] and ctx.q < 4:
        st.warning(
            "Cùng mùa dùng số dư cùng quý có thực hiện gần nhất. Khi thiếu quý IV/2026, mốc cho cuối năm 2027 là quý IV/2025 nếu chưa bổ sung lịch sử"
        )
    st.caption(
        "Lịch sử bổ sung chỉ dùng để huấn luyện. Số dư đầu năm tham chiếu kế hoạch giữ theo ước tính quý IV/2026"
    )
    horizon = int(summary["Số quý dự báo"].iloc[0])
    st.caption("Xem trước phương án đang chọn. Bấm áp dụng để cập nhật toàn bộ ứng dụng")
    if nextc["models"] != [AUTO, AUTO]:
        auto = calculate(d, dict(nextc, models=[AUTO, AUTO]))
        av, sv = [year(z["f"]) for z in [auto, res]]
        ix = STOCK + ["TOI", "PBT"]
        table(
            pd.DataFrame(
                {
                    "Chỉ tiêu": ix,
                    "Tự động": av[ix].values,
                    "Đang chọn": sv[ix].values,
                    "Chênh lệch": (sv - av)[ix].values,
                }
            ),
            signed=["Chênh lệch"],
        )
    note(
        "Đề xuất theo WAPE thấp nhất &nbsp; <b>Dư nợ "
        + res["auto"][0]
        + " &nbsp; / &nbsp; Tiền gửi "
        + res["auto"][1]
        + "</b> &nbsp; &nbsp; PBT theo lựa chọn "
        + fmt(year(res["f"]).PBT)
        + " tỷ đồng"
    )
    if st.button("Huấn luyện, kiểm định và áp dụng", type="primary"):
        submit(ctx, nextc, "Đã kiểm định và áp dụng mô hình dự báo")
    if summary["Số lượt"].min() < 3:
        st.warning("Có chỉ tiêu dưới 3 lượt kiểm định. Thứ hạng mô hình có thể thay đổi khi có thêm dữ liệu")
    for j, cc in enumerate(st.columns(2)):
        k = STOCK[j]
        rows = summary[summary.KPI == k]
        g = go.Figure(
            go.Bar(
                x=rows["Mô hình"],
                y=rows.WAPE,
                marker_color=[TEAL if m == res["models"][j] else BLUE for m in rows["Mô hình"]],
                text=[pct(x) for x in rows.WAPE],
                textposition="outside",
                cliponaxis=False,
            )
        )
        g.update_yaxes(tickformat=".1%", range=[0, max(0.001, rows.WAPE.max() * 1.25)])
        with cc:
            plot(
                "Sai số dự báo " + k.lower() + " cuối kỳ",
                f"WAPE càng thấp càng tốt / Dự báo trước {horizon} quý / {rows.iloc[0]['Số lượt']} lượt",
                g,
                260,
                False,
            )
    with st.expander("So sánh dự báo theo số quý đã chọn"):
        st.caption(
            "Tỷ đồng / Số dư cuối kỳ từ mô hình trước phân bổ, kịch bản ngành và điều chỉnh kinh doanh"
        )
        ext = res["ext"].groupby("KPI").head(nextc["ahead"])
        table(pretty(ext))
    with st.expander("Kết quả kiểm định và từng lần dự báo"):
        st.caption(
            "MAE là sai số tuyệt đối bình quân. WAPE bằng tổng sai số tuyệt đối chia tổng thực hiện. Bias dương khi mô hình dự báo cao hơn thực hiện bình quân"
        )
        table(pretty(summary), percent=["WAPE"], places=2)
        st.caption(
            "Drift cộng mức tăng net bình quân mỗi quý. Tuyến tính khớp đường xu hướng. Giữ nguyên dùng số gần nhất. Cùng mùa dùng cùng quý gần nhất có dữ liệu"
        )
        st.caption(
            "Đơn vị tỷ đồng / Các quý minh họa 2027 chỉ dùng để trải nghiệm, không phải kết quả kiểm định độc lập"
        )
        table(pretty(res["folds"]), signed=["Sai số"], places=2)


def show(ctx):
    i = subnav(2, ["Tổng quan dự báo", "Điều chỉnh dự báo", "Kịch bản và độ nhạy", "Mô hình dự báo"])
    if i == 1:
        return drivers(ctx)
    if i == 2:
        from components.overview import macro

        macro(ctx)
        st.divider()
        return tornado(ctx)
    if i == 3:
        return models(ctx)
    v, q = ctx.v, ctx.q
    f, base = year(v["f"]), year(ctx.orig["f"])
    hero(
        "Dự báo cập nhật so với đầu năm",
        ctx.seg + " / Tỷ đồng / " + ctx.time,
        [
            (
                k + (" cuối năm" if k in STOCK else " cả năm"),
                fmt(f[k]),
                delta(f[k] - base[k], k, 1) + " &nbsp; so với dự báo gốc",
            )
            for k in ["Dư nợ", "Tiền gửi", "TOI", "PBT"]
        ],
    )
    note(
        "Mô hình dư nợ <b>"
        + ctx.z["models"][0]
        + "</b> &nbsp; / &nbsp; Tiền gửi <b>"
        + ctx.z["models"][1]
        + "</b> &nbsp; / &nbsp; "
        + ("Đã chốt cả năm" if q == 4 else "Dự báo từ cấp phân khúc, sau đó phân bổ đến 8 đơn vị")
    )
    section("Dự báo thu nhập năm 2027 so với kế hoạch")
    st.caption(
        "Đơn vị tỷ đồng / Thu nhập từ dư nợ và tiền gửi sau điều chuyển vốn nội bộ. Vạch đỏ là kế hoạch"
    )
    cards(v, q, COMP, old=ctx.old)
    refs = ctx.orig if st.toggle("Hiện thêm kế hoạch gốc và dự báo đầu năm") else None
    for cc, k in zip(st.columns(2), STOCK):
        with cc:
            trend(v, q, k, ctx.seg, refs=refs)
    section("Các bước cập nhật dự báo cuối năm")
    cases = []
    for name, cfg in [
        ("Ban đầu", None),
        (
            "Sau thực hiện và chọn mô hình",
            dict(
                ctx.c, macro=[0, 0], growth=np.zeros((3, 2)), fr=ctx.d["r"], events=defaults(ctx.d)["events"]
            ),
        ),
        (
            "Sau kịch bản ngành",
            dict(ctx.c, growth=np.zeros((3, 2)), fr=ctx.d["r"], events=defaults(ctx.d)["events"]),
        ),
        ("Sau điều chỉnh kinh doanh", ctx.c),
    ]:
        try:
            val = (
                base
                if cfg is None
                else year(subset(forecast(ctx.d, cfg, ctx.z["raw"], q, ctx.z["a"]), ctx.seg))
            )
            cases.append([name, *val[STOCK + ["TOI", "PBT"]]])
        except ValueError:
            cases.append([name, *[np.nan] * 5])
    table(pd.DataFrame(cases, columns=["Giai đoạn", *[s + " cuối kỳ" for s in STOCK], "TOI", "PBT"]))
