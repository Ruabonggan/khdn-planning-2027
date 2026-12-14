import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from engine import SEG, STOCK, year
from planning import (
    EVENTS,
    WEIGHTS,
    check_weights,
    defaults,
    forecast,
    subset,
)
from visuals import (
    BLUE,
    GRAY,
    PALETTE,
    RED,
    fmt,
    html,
    note,
    plot,
    pretty,
    section,
    table,
)

from components.common import S, problem, submit


def show(ctx):
    c, d, q = ctx.c, ctx.d, ctx.q
    section("Tỷ trọng phân bổ dự báo của 8 đơn vị")
    if q == 4:
        st.info("Đã chốt quý IV, không còn kỳ để phân bổ")
        return
    note(
        (
            "Đã có thực hiện, tỷ trọng phân bổ phần tăng net còn lại của từng phân khúc. Nếu toàn khối dự báo giảm, tỷ trọng cao hơn sẽ chịu phần giảm lớn hơn"
            if q
            else "Chưa có thực hiện, tỷ trọng phân bổ toàn bộ số dư dự báo từng phân khúc"
        )
        + "<br>Kế hoạch giao vẫn dùng tỷ trọng ban đầu"
    )
    if S.pop("weights_reset", False):
        st.success("Đã khôi phục bảng nhập theo tỷ trọng mặc định")
    w = d["m"].iloc[:, :2].copy()
    w[WEIGHTS] = np.round(c["weights"] * 100, 2)
    st.caption("Đơn vị % / Mỗi cột phải bằng 100% trước khi áp dụng, kể cả khi đang xem một nhóm chi nhánh")
    edit = st.data_editor(
        w,
        hide_index=True,
        disabled=["ĐVKD", "Địa bàn"],
        width="stretch",
        key="weight" + str(S.rev) + "_" + str(S.get("wrev", 0)),
        column_config={
            k: st.column_config.NumberColumn(k, min_value=0.0, max_value=100.0, step=0.01, format="%.2f")
            for k in WEIGHTS
        },
    )
    a = edit[WEIGHTS].to_numpy(float)
    rev = S.get("wrev", 0)
    totals = a.sum(axis=0)
    html(
        '<div class="riskbox">'
        + "".join(
            f'<span class="{("good" if abs(v - 100) < 1e-7 else "bad")}">{s} &nbsp; {fmt(v, 2)}%</span>'
            for s, v in zip(WEIGHTS, totals)
        )
        + "</div>"
    )
    g = go.Figure()
    for j, city in enumerate(w["Địa bàn"]):
        g.add_bar(
            name=city,
            x=a[j],
            y=WEIGHTS,
            orientation="h",
            marker_color=PALETTE[j],
            text=[fmt(v, 1) + "%" if v >= 7 else "" for v in a[j]],
            textposition="inside",
            hovertemplate=city + " %{x:.2f}%<extra></extra>",
        )
    g.add_vline(x=100, line_width=1, line_dash="dash", line_color=RED)
    g.update_layout(barmode="stack")
    g.update_yaxes(autorange="reversed")
    plot("Phân bổ theo từng phân khúc", "Vạch đỏ đánh dấu tổng tỷ trọng 100%", g, 355)
    problem_text = ""
    try:
        nextc = dict(c, weights=check_weights(a))
        new = forecast(d, nextc, ctx.z["raw"], q, ctx.z["a"])
    except ValueError as error:
        problem_text = str(error)
    l, m, r = st.columns(3)
    if l.button("Áp dụng tỷ trọng mới", type="primary", width="stretch"):
        if problem_text:
            problem(problem_text)
        elif np.allclose(nextc["weights"], c["weights"]):
            st.info("Không có thay đổi mới")
        else:
            submit(ctx, nextc, "Đã phân bổ lại dự báo cho 8 đơn vị")
    if m.button("Hủy chỉnh sửa", width="stretch"):
        S.wrev = rev + 1
        st.rerun()
    if r.button("Khôi phục tỷ trọng gốc", width="stretch"):
        S.wrev = rev + 1
        if np.array_equal(c["weights"], defaults(d)["weights"]):
            S.weights_reset = True
            st.rerun()
        submit(ctx, dict(c, weights=defaults(d)["weights"]), "Đã khôi phục tỷ trọng ban đầu")
    if problem_text:
        st.error(problem_text)
    else:
        section("Tác động đến số dư dự báo cuối năm")
        choice = st.selectbox("Danh mục cần xem", WEIGHTS)
        j = WEIGHTS.index(choice)
        seg = SEG[j % 3]
        k = STOCK[j // 3]
        before = ctx.z["f"]
        if np.allclose(nextc["weights"], c["weights"]) and S.previous:
            before = S.previous[0]["f"]
            st.caption("So với lần cập nhật trước")
        else:
            st.caption("Xem trước so với dự báo đang áp dụng")
        x, y = [year(subset(f, seg), "ĐVKD")[k].reindex(list(ctx.cities)) for f in [before, new]]
        g = go.Figure()
        for n, start, end in zip(ctx.cities.values(), x, y):
            g.add_scatter(
                x=[start, end],
                y=[n, n],
                mode="lines",
                line_color="#a4c7d7",
                showlegend=False,
                hoverinfo="skip",
            )
        for name, vals, col in [("Trước", x, GRAY), ("Sau", y, BLUE)]:
            g.add_scatter(
                x=vals,
                y=list(ctx.cities.values()),
                mode="markers",
                marker_size=11,
                marker_color=col,
                name=name,
            )
        g.update_xaxes(tickformat=",.0f")
        plot(choice + " cuối năm 2027", "8 đơn vị / Tỷ đồng", g, 340)
        table(
            pd.DataFrame(
                {
                    "Địa bàn": list(ctx.cities.values()),
                    "Tỷ trọng gốc": d["m"].iloc[:, 4 + j].values,
                    "Trong phân khúc": a[:, j] / 100,
                    "Số dư trên toàn khối": y.values / year(new)[k] if year(new)[k] else np.nan,
                    "Trước (tỷ)": x.values,
                    "Sau (tỷ)": y.values,
                    "Thay đổi": (y - x).values,
                }
            ),
            percent=["Tỷ trọng gốc", "Trong phân khúc", "Số dư trên toàn khối"],
            signed=["Thay đổi"],
            places=2,
        )
    section("Triển vọng kinh doanh riêng của chi nhánh")
    st.caption(
        "Tỷ đồng / Nhập chênh lệch số dư cuối năm ngoài dự báo, có thể âm. Hệ thống phân đều phần tăng net qua các quý còn lại. Để trống tỷ lệ CASA nếu muốn dùng tỷ lệ gần nhất cộng phần thay đổi theo kịch bản trung tâm cho các quý còn lại"
    )
    ev = c["events"].copy()
    base = forecast(d, dict(c, events=defaults(d)["events"]), ctx.z["raw"], q, ctx.z["a"])
    grid = subset(ev, ctx.seg, ctx.codes)
    tmp = grid.iloc[:, :3].copy()
    for k in STOCK[:2]:
        tmp[k + " đầu năm"] = ctx.z["op"].loc[tmp.index, k]
        tmp[k + " thực hiện"] = (
            ctx.z["a"].loc[ctx.z["a"].Quý == q, k].reset_index(drop=True).reindex(tmp.index)
        )
        tmp[k + " dự báo"] = base[base.Quý == 4][k].reset_index(drop=True).loc[tmp.index]
    tmp[EVENTS] = grid[EVENTS]
    edited = st.data_editor(
        tmp,
        hide_index=True,
        width="stretch",
        disabled=list(tmp.columns[:-3]),
        key=f"ev{S.rev}{list(tmp.index)}",
        column_config={
            k: st.column_config.NumberColumn(
                k + " (%)" if k == EVENTS[2] else k + " (tỷ)",
                format="%.2f",
                min_value=0.0 if k == EVENTS[2] else None,
                max_value=100.0 if k == EVENTS[2] else None,
            )
            for k in EVENTS
        },
    )
    ev.loc[grid.index, EVENTS] = edited[EVENTS].to_numpy()
    ev[EVENTS[:2]] = ev[EVENTS[:2]].fillna(0)
    proposed = dict(c, events=ev)
    try:
        fut = forecast(d, proposed, ctx.z["raw"], q, ctx.z["a"])
        val = subset(fut[fut.Quý == 4], ctx.seg, ctx.codes)
        table(pretty(val[["Địa bàn", "Phân khúc", *STOCK]]))
        if st.button("Cập nhật triển vọng chi nhánh", type="primary"):
            submit(ctx, proposed, "Đã cập nhật triển vọng kinh doanh của đơn vị")
    except ValueError as ex:
        st.error(str(ex))
