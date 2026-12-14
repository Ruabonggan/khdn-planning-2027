import numpy as np
import plotly.graph_objects as go
import streamlit as st
from scenario import minimum, probability
from visuals import BLUE, GRAY, GREEN, RED, delta, fmt, note, pct, plot, section
from warning import FEATURES
from workbooks import NAMES

from components.common import S


def show(ctx, rr, code, k):
    row = rr[(rr["ĐVKD"] == code) & (rr.KPI == k)].iloc[0]
    section(ctx.cities[code] + " — " + NAMES[k])
    if ctx.q == 4:
        st.info(
            f"Kết quả cuối năm / {row['Trạng thái']} / Thực hiện {fmt(row.Actual, 1)} tỷ so với kế hoạch {fmt(row.Budget, 1)} tỷ"
        )
        return
    if not np.isfinite(row["Xác suất hụt"]):
        st.info("Chưa đủ dữ liệu để mô phỏng. Hãy cập nhật số dư của kỳ báo cáo")
        return
    remaining = row["Cần tăng thêm"]
    note(
        f"Thực hiện cuối quý {ctx.q} <b>{fmt(row.Actual, 1)} tỷ</b> &nbsp; / &nbsp; "
        + (
            f"Cần tăng net {fmt(remaining, 1)} tỷ để đạt kế hoạch đang giao, bình quân {fmt(remaining / (4 - ctx.q), 1)} tỷ mỗi quý"
            if remaining
            else "Số dư đã đạt mức kế hoạch năm"
        )
        + f"<br>Dự báo so với kế hoạch đang giao {fmt(row.GAP, 1, True)} tỷ đồng"
    )
    orig = float(row.Forecast)
    target = float(row.Budget)
    end = ctx.v["f"].query("Quý==4 and ĐVKD==@code")
    low = float(end.CASA.sum()) if k == "Tiền gửi" else 0.0
    high = float(end["Tiền gửi"].sum()) if k == "CASA" else max(2 * target, orig * 1.5, low + 1)
    high = max(high, orig)
    low = min(low, orig)
    plan = ctx.v["b"].query("Quý==4 and ĐVKD==@code")
    left = max(0.9 * target, float(plan.CASA.sum()) if k == "Tiền gửi" else 0.0)
    right = min(1.1 * target, float(plan["Tiền gửi"].sum()) if k == "CASA" else np.inf)
    uid = f"trial_{S.rev}_{ctx.seg}_{code}_{k}_{S.get('trial_id', 0)}"
    st.caption(
        "Chỉ thử trên ô đang chọn. Các số thực hiện, kế hoạch giao và dự báo trên ba tab vẫn giữ nguyên"
    )
    a, b = st.columns([0.94, 1.6], gap="large")
    with a:
        st.markdown("**Thử phương án cuối năm**")
        st.caption(f"Dự báo {fmt(orig, 1)} tỷ  /  Kế hoạch {fmt(target, 1)} tỷ")
        start = max(low, orig - 0.2 * target)
        stop = min(high, orig + 0.2 * target)
        fc = (
            st.slider(
                "Dự báo thử (tỷ đồng)",
                float(start),
                float(stop),
                orig,
                step=max(0.01, round(target / 1000, 2)),
                format="%.2f",
                key=uid + "f",
            )
            if stop - start > 0.01
            else orig
        )
        bud = (
            st.slider(
                "Kế hoạch thử (tỷ đồng)",
                float(left),
                float(right),
                target,
                step=max(0.01, round(target / 1000, 2)),
                format="%.2f",
                key=uid + "b",
            )
            if right - left > 0.01
            else target
        )
        goal = (
            st.select_slider(
                "Muốn đưa xác suất xuống dưới",
                options=[10, 20, 30, 40, 50, 60, 70],
                value=40,
                format_func=lambda n: f"{n}%",
                key=uid + "t",
            )
            / 100
        )
        if st.button("Đặt lại mô phỏng", key=uid + "reset", icon=":material/restart_alt:"):
            S.trial_id = S.get("trial_id", 0) + 1
            st.rerun()
    now = row["Xác suất hụt"]
    pred, scores = probability(ctx.model, row, [fc], bud)
    prob = pred[0]
    threshold = minimum(ctx.model, row, bud, goal, low, high)
    with b:
        g = go.Figure()
        for budget, name, color, dash in [
            (target, "KH đang giao", GRAY, "dot"),
            (bud, "KH thử", BLUE, "solid"),
        ]:
            if budget == target and name == "KH đang giao" and abs(bud - target) < 1e-7:
                continue
            xs = np.linspace(low, high, 220)
            curve = probability(ctx.model, row, xs, budget)[0]
            g.add_scatter(
                x=xs,
                y=curve,
                name=name,
                mode="lines",
                line=dict(color=color, dash=dash, width=3),
                hovertemplate="%{x:,.1f} tỷ / %{y:.2%}<extra></extra>",
            )
        for val, col in [(0.4, GREEN), (0.7, RED)]:
            g.add_hline(y=val, line_dash="dot", line_color=col, annotation_text=pct(val, 0))
        g.add_vline(x=bud, line_dash="dash", line_color=GRAY)
        if threshold is not None:
            g.add_scatter(
                x=[threshold],
                y=[goal],
                name="Ngưỡng chọn",
                mode="markers",
                marker=dict(symbol="diamond", color=GREEN, size=10),
                hovertemplate="Dự báo tối thiểu %{x:,.2f} tỷ<extra></extra>",
            )
        for x, y, name, col, symbol, size in [
            (orig, now, "Hiện tại", GRAY, "circle-open", 16),
            (fc, prob, "Mô phỏng", BLUE, "circle", 10),
        ]:
            g.add_scatter(
                x=[x],
                y=[y],
                mode="markers",
                marker=dict(size=size, symbol=symbol, color=col, line_width=2),
                name=name,
                hovertemplate="%{x:,.1f} tỷ / %{y:.2%}",
            )
        g.update_yaxes(range=[-0.04, 1.05], tickformat=".0%")
        g.update_xaxes(tickformat=",.0f", nticks=5)
        plot(
            "Xác suất hụt theo số dư dự báo cuối năm",
            "Trục ngang theo tỷ đồng / Vạch đứng là kế hoạch thử",
            g,
            336,
            True,
            key="curve_" + uid,
        )
    note(
        f"Xác suất hụt hiện tại <b>{pct(now)}</b> &nbsp; → &nbsp; Sau mô phỏng <b>{pct(prob)}</b> &nbsp; "
        + delta((prob - now) * 100, "Rủi ro", 2, " điểm phần trăm")
        + f"<br>Dự báo trừ kế hoạch thử {fmt(fc - bud, 1, True)} tỷ đồng"
    )
    section("Mức dự báo cần đạt theo ngưỡng đã chọn")
    if threshold is None:
        st.warning(
            f"Chưa xuống dưới {pct(goal, 0)} trong khoảng thử {fmt(low, 2)} đến {fmt(high, 2)} tỷ đồng"
        )
    else:
        need = max(0.0, threshold - fc)
        net = max(0.0, threshold - row.Actual)
        note(
            f"Với kế hoạch thử {fmt(bud, 1)} tỷ, mức dự báo tối thiểu để xác suất dưới {pct(goal, 0)} là <b>{fmt(threshold, 2)} tỷ đồng</b><br>"
            + (
                f"Cần nâng dự báo thử thêm {fmt(need, 2)} tỷ"
                if prob >= goal
                else "Phương án thử đã đạt ngưỡng"
            )
            + f" / Từ số dư thực hiện cuối quý {ctx.q}, cần tăng net bình quân {fmt(net / (4 - ctx.q), 2)} tỷ mỗi quý để đạt mức này"
        )
    st.caption(
        "Tìm theo bước 0,01 tỷ đồng, giữ nguyên thực hiện và kế hoạch thử. CASA tối đa bằng tiền gửi. Thay đổi con số dự báo chưa chứng minh kết quả kinh doanh sẽ cải thiện"
    )
    section("Yếu tố ảnh hưởng đến cảnh báo mô phỏng")
    impact = scores[0]
    ids = np.argsort(abs(impact))
    g = go.Figure(
        go.Bar(
            x=impact[ids],
            y=[FEATURES[i] for i in ids],
            orientation="h",
            marker_color=[RED if v > 0 else GREEN for v in impact[ids]],
            hovertemplate="%{y}<br>Đóng góp %{x:+.3f}<extra></extra>",
        )
    )
    g.add_vline(x=0, line_color=GRAY)
    lim = max(0.01, max(abs(impact)))
    g.update_xaxes(range=[-1.1 * lim, 1.1 * lim])
    plot(
        "Đóng góp vào điểm mô hình so với trung bình mẫu học",
        "Đơn vị logit / Đỏ làm tăng rủi ro, xanh lá làm giảm rủi ro",
        g,
        218,
        False,
        key="explain_" + uid,
    )
    pace = row.Actual - row["Đầu năm"] - (bud - row["Đầu năm"]) * ctx.q / 4
    dominant = ids[-1]
    effect = "làm tăng" if impact[dominant] > 0 else "làm giảm"
    st.caption(
        f"{FEATURES[dominant]} {effect} rủi ro mạnh nhất so với trung bình mẫu. Số dư thực hiện lệch {fmt(pace, 1, True)} tỷ so với tiến độ tăng đều theo kế hoạch thử. Đây là quan hệ thống kê từ mẫu mô phỏng"
    )
