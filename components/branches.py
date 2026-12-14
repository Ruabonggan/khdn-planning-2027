import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from engine import STOCK, year
from planning import risk, view
from visuals import (
    BLUE,
    GRAY,
    GREEN,
    NICK,
    PALETTE,
    RED,
    area,
    cards,
    div,
    fmt,
    hero,
    html,
    note,
    pct,
    plot,
    pretty,
    progress_table,
    ratios,
    section,
    table,
    trend,
)
from workbooks import NAMES

from components import allocation, entry
from components.common import S, subnav


def ai(ctx, v, rr):
    q = ctx.q
    section("Nguy cơ không hoàn thành kế hoạch cuối năm 2027")
    st.caption(
        "Mô hình thử nghiệm trên dữ liệu chi nhánh mô phỏng. Xác suất và ngưỡng cảnh báo chỉ dùng để minh họa"
    )
    riskcolors = {
        "Rủi ro cao": "#ffd5db",
        "Cần theo dõi": "#ffedbb",
        "Rủi ro thấp": "#c9f2e6",
        "Chưa đủ dữ liệu đánh giá": "#e4ebf1",
        "Đạt": "#c9f2e6",
        "Hụt": "#ffd5db",
    }
    if q < 4:
        n = len(rr)
        html(
            '<div class="riskbox">'
            + "".join(
                f'<span style="background:{riskcolors[k]}">{l} &nbsp; <b>{(rr["Trạng thái"] == k).sum()}/{n}</b></span>'
                for k, l in zip(
                    ["Rủi ro thấp", "Cần theo dõi", "Rủi ro cao", "Chưa đủ dữ liệu đánh giá"],
                    ["Thấp dưới 40%", "Theo dõi từ 40% đến dưới 70%", "Cao từ 70%", "Chưa đủ dữ liệu"],
                )
            )
            + "</div>"
        )
    if q == 0:
        note(
            "Chưa có số thực hiện. Có thể so sánh dự báo với kế hoạch năm, xác suất sẽ hiển thị sau khi cập nhật đủ số dư"
        )
    elif q == 4:
        note("Đã kết thúc năm. Các ô thể hiện kết quả thực hiện so với kế hoạch")
    else:
        high = rr[rr["Trạng thái"] == "Rủi ro cao"]
        if len(high):
            msg = []
            for col in ["Địa bàn", "KPI"]:
                counts = high[col].value_counts()
                msg.append(", ".join(counts[counts == counts.max()].index) + f" ({counts.max()})")
            st.caption(
                "Nhiều chỉ tiêu rủi ro cao nhất — "
                + msg[0]
                + " / Chỉ tiêu có nhiều đơn vị rủi ro cao nhất — "
                + msg[1]
            )
    labels = list(rr["ĐVKD"].unique())
    scope = (tuple(labels), ctx.seg, ctx.q)
    if S.get("risk_scope") != scope:
        S.risk_scope = scope
        S.risk_unit = None
        S.risk_k = None
        S.trial_id = S.get("trial_id", 0) + 1

    def pick(code, k):
        S.trial_id = S.get("trial_id", 0) + 1
        S.risk_unit = code
        S.risk_k = k

    st.caption(ctx.seg + " / " + ctx.time + " / Chọn một ô để xem chi tiết bên dưới")
    css = ""
    heads = st.columns([1.05, 1, 1, 1])
    for col, txt in zip(heads, ["Đơn vị", *map(NAMES.get, STOCK)]):
        col.markdown("**" + txt + "**")
    for code in labels:
        cc = st.columns([1.05, 1, 1, 1])
        cc[0].write(ctx.cities[code])
        for j, k in enumerate(STOCK):
            r = rr[(rr["ĐVKD"] == code) & (rr.KPI == k)].iloc[0]
            val = r["Xác suất hụt"]
            status = r["Trạng thái"]
            key = "hm" + code + str(j)
            css += f".st-key-{key} button{{background:{riskcolors[status]}!important;border:1px solid transparent;color:#153953!important}}.st-key-{key} button:hover{{border-color:#006799!important}}"
            if S.risk_unit == code and S.risk_k == k:
                css += f".st-key-{key} button{{box-shadow:inset 0 0 0 3px #00679c!important}}"
            text = pct(val, 1) if pd.notna(val) else status
            if pd.notna(val) and (39.95 <= 100 * val < 40 or 69.95 <= 100 * val < 70):
                text = "Dưới " + str(40 if val < 0.4 else 70) + "%"
            cc[j + 1].button(
                text,
                key=key,
                on_click=pick,
                args=(code, k),
                width="stretch",
                help=ctx.cities[code] + " / " + NAMES[k] + " / " + status,
            )
    html("<style>" + css + "</style>")
    code = S.risk_unit
    k = S.risk_k
    if code:
        if st.button("Quay lại tổng hợp", icon=":material/arrow_back:"):
            S.risk_scope = None
            st.rerun()
        from components import simulator

        simulator.show(ctx, rr, code, k)
    else:
        section(
            "Tổng hợp cảnh báo — " + (ctx.cities[labels[0]] if len(labels) == 1 else f"{len(labels)} đơn vị")
        )
        if 0 < q < 4:
            hot = rr[rr["Trạng thái"] == "Rủi ro cao"].sort_values("Xác suất hụt", ascending=False)
            note(
                f"<b>{hot['ĐVKD'].nunique()}/{len(labels)} đơn vị</b> có rủi ro cao &nbsp; / &nbsp; {len(hot)}/{len(rr)} cặp đơn vị và chỉ tiêu ở mức cao"
            )
            if len(hot):
                table(
                    pretty(hot[["Địa bàn", "KPI", "Xác suất hụt", "GAP"]]),
                    percent=["Xác suất hụt kế hoạch"],
                    signed=["Dự báo trừ kế hoạch năm"],
                )
        st.caption("Chọn một ô trong ma trận để xem chi tiết và thử phương án riêng")
    if S.previous and code and 0 < q < 4:
        old, oq = S.previous
        pre = risk(view(old, ctx.seg, ctx.codes), oq, ctx.model)
        rr = rr.copy()
        rr["Xác suất trước"] = pre["Xác suất hụt"].values
        rr["Thay đổi (điểm phần trăm)"] = (rr["Xác suất hụt"] - rr["Xác suất trước"]) * 100
        section("Thay đổi từ lần cập nhật trước")
        if S.get("receipt"):
            st.caption(S.receipt[0])
        block = rr[rr.KPI == k].dropna(subset=["Xác suất trước", "Xác suất hụt"])
        if len(block):
            g = go.Figure()
            for _, r in block.iterrows():
                g.add_scatter(
                    x=[r["Xác suất trước"], r["Xác suất hụt"]],
                    y=[r["Địa bàn"]] * 2,
                    mode="lines",
                    line_color=RED if r["Thay đổi (điểm phần trăm)"] > 0 else GREEN,
                    showlegend=False,
                )
            for name, col in [("Xác suất trước", GRAY), ("Xác suất hụt", BLUE)]:
                g.add_scatter(
                    y=block["Địa bàn"],
                    x=block[name],
                    name="Trước" if col == GRAY else "Hiện tại",
                    mode="markers",
                    marker_color=col,
                    marker_size=12,
                )
            g.update_xaxes(range=[0, 1], tickformat=".0%")
            plot(
                "Xác suất hụt kế hoạch " + k + " cuối năm",
                ctx.seg + " / Theo đơn vị",
                g,
                190 + len(block) * 26,
            )
        else:
            st.caption("Chưa có hai mốc xác suất để so sánh")
    section("Chi tiết cảnh báo theo chỉ tiêu")
    st.caption(
        "Tỷ đồng / Chênh lệch năm bằng dự báo trừ kế hoạch. Số cần tăng net tính từ thực hiện cuối quý đến mục tiêu năm"
    )
    rr = rr.drop(columns=["Tác động lớn nhất", "Đầu năm"])
    table(
        pretty(rr),
        percent=["Xác suất hụt kế hoạch", "Xác suất trước"],
        signed=["Dự báo trừ kế hoạch năm", "Thay đổi (điểm phần trăm)"],
        reverse=["Thay đổi (điểm phần trăm)"],
    )
    st.caption(
        "Để sửa số thực hiện, mở Cập nhật thực hiện và chọn đúng quý. Các bảng cảnh báo dùng chung số đã áp dụng"
    )
    with st.expander("Phạm vi thử nghiệm của mô hình"):
        m = ctx.stats
        st.write(
            f"Hồi quy logistic học trên {fmt(m['hoc'])} dòng mô phỏng và kiểm tra trên {fmt(m['test'])} dòng khác cùng nền năm 2025. AUC {fmt(m['auc'], 3)}, Brier {fmt(m['brier'], 3)}"
        )
        st.caption(
            "Chưa kiểm định trên lịch sử thực tế của chi nhánh. Mô hình học ở cấp phân khúc, kết quả gộp chi nhánh chỉ mang tính minh họa"
        )


def summary(ctx, v, rr):
    q = ctx.q
    n = len(ctx.codes)
    b, f = year(v["b"], "ĐVKD"), year(v["f"], "ĐVKD")
    top = STOCK + ["PBT"]
    ratio = f[top] / b[top].replace(0, np.nan)
    scope = ctx.seg + " / " + ctx.time
    if n == 8:
        from scenario import levels

        totals = levels(rr)
        count = lambda tag: str((totals == tag).sum()) + "/8" if 0 < q < 4 else "—"
        hero(
            "Hiệu quả mạng lưới",
            scope,
            [
                ("Đơn vị kinh doanh", "8", "Ba vùng kinh doanh"),
                ("Đạt kế hoạch PBT", str((f.PBT >= b.PBT).sum()) + "/8", "Dự kiến cả năm"),
                ("Rủi ro thấp", count("Rủi ro thấp"), "Dưới 40%"),
                ("Cần theo dõi", count("Cần theo dõi"), "Từ 40% đến dưới 70%"),
                ("Rủi ro cao", count("Rủi ro cao"), "Từ 70% trở lên"),
            ],
        )
        st.caption(
            "Mỗi đơn vị được xếp theo mức rủi ro cao nhất của ba chỉ tiêu"
            if 0 < q < 4
            else "Đã chốt năm, xem kết quả đạt hoặc hụt tại Cảnh báo AI"
            if q == 4
            else "Chưa có số thực hiện để đánh giá rủi ro"
        )
    elif n == 1:
        hero(
            "Chi nhánh " + ctx.cities[ctx.codes[0]],
            scope,
            [(NICK[k], pct(ratio.iloc[0][k]), "Dự kiến đạt so với KH năm") for k in top],
        )
    if 1 < n < 8:
        hero(
            f"So sánh {n} chi nhánh",
            scope,
            [(NICK[k], pct(div(f[k].sum(), b[k].sum())), "Dự kiến đạt của cả nhóm") for k in top],
        )
    if n > 1:
        section("Tỷ lệ hoàn thành kế hoạch năm 2027 theo dự báo")
        tab = ratio.rename(index=ctx.cities, columns=NICK)
        if n <= 4:
            tab = tab.T.rename_axis("Chỉ tiêu").reset_index()
        else:
            tab = tab.sort_values("PBT", ascending=False).rename_axis("Đơn vị").reset_index()
        table(tab, percent=tab.columns[1:])
        g = go.Figure()
        for j, k in enumerate(top):
            g.add_bar(name=NICK[k], x=ratio.index.map(ctx.cities), y=ratio[k], marker_color=PALETTE[j])
        g.add_hline(y=1, line_color=RED, line_dash="dash")
        g.update_yaxes(tickformat=".0%")
        bubble = go.Figure()
        growth = f["Dư nợ"] / v["op"].groupby("ĐVKD")["Dư nợ"].sum() - 1
        riskmap = rr[rr.KPI == "Dư nợ"].set_index("ĐVKD")["Trạng thái"]
        bubble.add_scatter(
            x=growth,
            y=ratio.PBT,
            mode="markers+text",
            text=f.index.map(ctx.cities),
            textposition="top center",
            cliponaxis=False,
            marker=dict(
                size=12 + 28 * np.sqrt(f["Dư nợ"] / max(1, f["Dư nợ"].max())),
                color=[
                    {"Rủi ro cao": RED, "Cần theo dõi": "#e7a832", "Rủi ro thấp": GREEN}.get(riskmap[x], GRAY)
                    for x in f.index
                ],
            ),
            hovertemplate="%{text}<br>Tăng trưởng %{x:.2%}<br>Hoàn thành PBT %{y:.2%}<extra></extra>",
        )
        bubble.update_xaxes(tickformat=".0%", title="Tăng trưởng dư nợ")
        bubble.update_yaxes(tickformat=".0%", title="Hoàn thành PBT")
        bubble.add_hline(y=1, line_dash="dot", line_color=GRAY)
        a, bx = st.columns(2)
        with a:
            plot("Dự báo so với kế hoạch năm", scope + " / Vạch đỏ tại 100%", g, 335)
        with bx:
            plot(
                "Tăng trưởng dư nợ và hoàn thành PBT",
                ctx.seg + " / Cỡ hình theo dư nợ, màu theo cảnh báo dư nợ",
                bubble,
                335,
                False,
            )
    section("Dự báo năm 2027 của " + (ctx.cities[ctx.codes[0]] if n == 1 else f"nhóm {n} đơn vị"))
    st.caption("Đơn vị tỷ đồng / Các tỷ lệ trên thẻ so với kế hoạch năm của đúng phạm vi đang chọn")
    cards(v, q, top, orig=year(view(ctx.base, ctx.seg, ctx.codes)["b"]) if ctx.sim else None)
    ratios(v)
    st.caption("Vành ngoài xanh là dự báo, vành trong đỏ là kế hoạch")
    if n == 1:
        a, bx = st.columns(2)
        with a:
            trend(v, q, "Dư nợ", scope)
        with bx:
            group = "Phân khúc"
            g = go.Figure()
            for attr, col, txt in [("b", RED, "Kế hoạch"), ("f", BLUE, "Dự báo")]:
                x = year(v[attr], group)["Dư nợ"]
                g.add_bar(y=x.index, x=x.values, name=txt, marker_color=col, orientation="h")
            g.update_xaxes(tickformat=",.0f")
            plot("Dư nợ cuối năm 2027 theo phân khúc", ctx.cities[ctx.codes[0]] + " / Tỷ đồng", g, 320)
    with st.expander("Xu hướng và cơ cấu danh mục"):
        if n > 1:
            for cc, k in zip(st.columns(2), STOCK):
                with cc:
                    p = v["f"][v["f"].Quý == 4].pivot_table(
                        index="Địa bàn", columns="Phân khúc", values=k, aggfunc="sum"
                    )
                    r = p.div(p.sum(axis=1).replace(0, np.nan), axis=0)
                    g = go.Figure()
                    for j, col in enumerate(r):
                        g.add_bar(
                            x=r[col],
                            y=r.index,
                            orientation="h",
                            name=col,
                            marker_color=PALETTE[j],
                            hovertemplate="%{y} %{x:.1%}<extra>" + col + "</extra>",
                        )
                    g.update_layout(barmode="stack")
                    g.update_xaxes(tickformat=".0%")
                    plot(
                        "Cơ cấu " + k.lower() + " cuối năm 2027", ctx.seg + " / Dự báo theo chi nhánh", g, 315
                    )
        for cc, k in zip(st.columns(2), STOCK[:2]):
            with cc:
                if n > 1:
                    g = go.Figure()
                    for j, (code, data) in enumerate(v["f"].groupby("ĐVKD")):
                        g.add_scatter(
                            x=["Q1", "Q2", "Q3", "Q4"],
                            y=data.groupby("Quý")[k].sum(),
                            name=ctx.cities[code],
                            line_color=PALETTE[j],
                        )
                    g.update_yaxes(tickformat=",.0f")
                    plot(NICK[k] + " theo đơn vị", ctx.time + " / Tỷ đồng", g)
                elif k != "Dư nợ":
                    trend(v, q, k, ctx.cities[ctx.codes[0]] + " / " + ctx.seg)
                area(v["f"], k, "Phân khúc", ctx.time, True)
    with st.expander("Báo cáo quý, lũy kế từ đầu năm và dự báo cả năm"):
        progress_table(v, q)


def show(ctx):
    i = subnav(3, ["Hiệu quả chi nhánh", "Phân bổ danh mục", "Cập nhật thực hiện", "Cảnh báo AI"])
    if i == 1:
        return allocation.show(ctx)
    if i == 2:
        return entry.show(ctx)
    v = view(ctx.z, ctx.seg, ctx.codes)
    rr = risk(v, ctx.q, ctx.model)
    if i == 3:
        ai(ctx, v, rr)
    else:
        summary(ctx, v, rr)
