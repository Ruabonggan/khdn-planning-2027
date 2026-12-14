from base64 import b64encode
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from engine import COMP, KPI, SEG, STOCK, cols, period, year
from planning import AVG, full_year, report
from workbooks import NAMES, pretty

BLUE = "#006fa2"
NAVY = "#003e65"
TEAL = "#008c94"
RED = "#c32345"
GREEN = "#00855b"
GRAY = "#748da2"
PALETTE = [BLUE, "#00a4ae", "#6954ad", "#eb9c2d", "#a34577", "#268953", "#467ac5", "#395268"]
NEG = ["CIR", "Dự phòng", "OPEX", "Rủi ro"]
NICK = dict(
    zip(
        KPI,
        [
            "Dư nợ cuối kỳ",
            "Tiền gửi cuối kỳ",
            "CASA cuối kỳ",
            "Lãi tín dụng sau FTP",
            "Thu nhập CASA sau FTP",
            "Thu nhập tiền gửi có kỳ hạn",
            "NOII",
            "TOI",
            "OPEX",
            "Dự phòng",
            "PBT",
        ],
    )
)
BASE = Path(__file__).parent


def html(s):
    st.markdown(s, unsafe_allow_html=True)


def section(s):
    html('<div class="section">' + s + "</div>")


def note(s):
    html('<div class="note">' + s + "</div>")


@st.cache_resource
def branding():
    css = (BASE / "components/style.css").read_text(encoding="utf8")
    enc = lambda name: b64encode((BASE / "assets" / name).read_bytes()).decode()
    for weight, file in [(400, "Regular"), (600, "SemiBold")]:
        css += (
            "@font-face{font-family:Viet;font-display:swap;font-weight:"
            + str(weight)
            + ";src:url(data:font/ttf;base64,"
            + enc("BeVietnamPro-" + file + ".ttf")
            + ') format("truetype")}'
        )
    return css, enc("logo.png")


def fmt(x, d=0, sign=False):
    if pd.isna(x) or not np.isfinite(x):
        return "—"
    x = round(float(x), d) or 0
    return ("+" if sign and x > 0 else "") + f"{x:,.{d}f}".translate(str.maketrans(",.", ".,"))


def pct(x, d=2):
    return fmt(x * 100, d) + "%" if pd.notna(x) and np.isfinite(x) else "—"


def div(a, b):
    return a / b if b and pd.notna(b) else np.nan


def color(v, k=""):
    if pd.isna(v) or abs(v) < 1e-8:
        return "same"
    return "good" if (v > 0) != (k in NEG) else "bad"


def delta(v, k="", d=1, suffix=""):
    if pd.isna(v) or not np.isfinite(v):
        return "—"
    v = round(float(v), d)
    return f'<span class="badge {color(v, k)}">{fmt(v, d, True)}{suffix}</span>'


def table(df, percent=(), signed=(), places=1, reverse=(), intcols=()):
    out = (
        '<div class="tbl"><table><thead><tr>'
        + "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
        + "</tr></thead><tbody>"
    )
    for row in df.itertuples(index=False, name=None):
        out += "<tr>"
        for col, x in zip(df.columns, row):
            if pd.isna(x):
                s = "—"
            elif isinstance(x, str):
                s = escape(x)
            elif col in signed:
                s = delta(
                    x,
                    "CIR" if col in reverse or row[0] in [*NEG, NAMES["OPEX"], NAMES["Dự phòng"]] else "",
                    places,
                )
            elif col in percent:
                s = pct(x, places)
            else:
                s = fmt(
                    x,
                    0
                    if col in intcols or col in ["Quý", "Số lượt", "Số quý học", "Số quý dự báo"]
                    else places,
                )
            out += "<td>" + s + "</td>"
        out += "</tr>"
    html(out + "</tbody></table></div>")


def hero(title, caption, items):
    content = "".join(f"<div><span>{a}</span><strong>{b}</strong><em>{c}</em></div>" for a, b, c in items)
    html(
        f'<div class="hero"><div class="top"><b>{title}</b><small>{caption}</small></div><div class="grid">{content}</div></div>'
    )


def spark(data, cut):
    lo = min(data)
    den = max(data) - lo or 1
    p = [(3 + i * 24, 28 - 23 * (x - lo) / den) for i, x in enumerate(data)]
    s = '<svg width="80" height="32" viewBox="0 0 80 32">'
    for i in range(1, 4):
        a, b = p[i - 1]
        x, y = p[i]
        s += f'<path d="M {a} {b} L {x} {y}" fill="none" stroke="{GREEN if i < cut else BLUE}" stroke-width="2" stroke-dasharray="{0 if i < cut else 4}"/>'
    return s + f'<circle cx="75" cy="{p[-1][1]}" r="3" fill="{BLUE}"/></svg>'


def rings(a, b):
    s = '<svg width="54" height="54" viewBox="0 0 56 56">'
    for r, v, col in [(24, a, BLUE), (16, b, RED)]:
        for fill, n in [("#e4edf4", 100), (col, min(100, max(0, v * 100)))]:
            s += f'<circle cx="28" cy="28" r="{r}" transform="rotate(-90 28 28)" stroke="{fill}" pathLength="100" stroke-dasharray="{n} 100" fill="none" stroke-width="6"/>'
    return s + "</svg>"


def cards(v, cut, ks, ref=None, old=None, orig=None):
    f = year(v["f"])
    b = year(v["b"]) if ref is None else year(ref)
    a = period(v["a"], cut)
    qf = v["f"].groupby("Quý")[KPI].sum()
    s = '<div class="grid">'
    for k in ks:
        change = "y" if old is not None and abs(f[k] - old[k]) > 0.01 else "n"
        title = NICK[k]
        ratio = div(f[k], b[k])
        fig = spark(qf[k].values, cut) if k in STOCK else ""
        s += f'<div class="tile" data-change="{change}" title="{NAMES[k]}"><div class="name">{title}<small>{pct(ratio, 1)}</small></div><div class="num">{fmt(f[k])}{fig}</div>'
        if k not in STOCK and np.isfinite(ratio):
            x = min(100, max(0, ratio * 80))
            s += f'<div style="height:5px;background:#e1edf5;border-radius:5px;position:relative"><div style="background:{BLUE};width:{x}%;height:100%"></div><div style="position:absolute;left:80%;background:{RED};height:11px;top:-3px;width:2px"></div></div>'
        s += (
            '<div class="row"><span>'
            + ("Kế hoạch" if ref is None else "Dự báo gốc")
            + " "
            + fmt(b[k])
            + "</span>"
            + delta(f[k] - b[k], k)
            + "</div>"
        )
        if orig is not None and abs(orig[k] - b[k]) > 0.01:
            s += f'<div class="row">Kế hoạch gốc {fmt(orig[k])}</div>'
        if cut:
            s += (
                '<div class="row"><span>'
                + ("Cuối" if k in STOCK else "Lũy kế đến")
                + f" Q{cut}</span><b>{fmt(a[k])}</b></div>"
            )
        s += "</div>"
    html(s + "</div>")


def ratios(v):
    f = year(v["f"])
    b = year(v["b"])
    s = '<div class="grid">'
    for name, n, d in [
        ("Tỷ lệ CASA cuối kỳ", "CASA", "Tiền gửi"),
        ("CIR", "OPEX", "TOI"),
        ("NOII / TOI", "NOII", "TOI"),
        ("Tiền gửi / Dư nợ cuối kỳ", "Tiền gửi", "Dư nợ"),
    ]:
        a, t = [div(x[n], x[d]) for x in (f, b)]
        fig = rings(a, t) if name in ["Tỷ lệ CASA cuối kỳ", "NOII / TOI"] and 0 <= a <= 1 else ""
        s += f'<div class="tile"><div class="name">{name}</div><div class="num">{pct(a)}{fig}</div><div class="row">KH {pct(t)} {delta((a - t) * 100, name, 2, " điểm %")}</div></div>'
    html(s + "</div>")


def plot(title, caption, g, height=300, legend=True, key=None):
    with st.container(border=True, key="graph" + str(abs(hash((title, caption, key))))):
        html(f'<div class="chart">{title}<small>{caption}</small></div>')
        g.update_layout(
            height=height,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=20, r=30, t=34, b=16),
            showlegend=legend,
            separators=",.",
            hoverlabel=dict(font_size=13),
            legend=dict(orientation="h", x=0.5, xanchor="center", y=-0.17, yanchor="top", font_size=12),
            font=dict(family="Viet, Segoe UI, sans-serif", size=13, color="#37566e"),
        )
        g.update_xaxes(
            gridcolor="#eef3f7",
            automargin=True,
            ticklabelstandoff=9,
            title_standoff=13,
            zerolinecolor="#d6e4ed",
        )
        g.update_yaxes(
            gridcolor="#e3edf3",
            automargin=True,
            ticklabelstandoff=9,
            title_standoff=13,
            zerolinecolor="#d6e4ed",
        )
        st.plotly_chart(
            g,
            theme=None,
            width="stretch",
            config={"displayModeBar": False, "responsive": True},
            key=key or "plt" + str(abs(hash((title, caption)))),
        )


def line(g, x, y, name, col, dash="solid", width=2.5):
    g.add_scatter(
        x=x,
        y=y,
        name=name,
        line=dict(color=col, width=width, dash=dash),
        mode="lines+markers",
        marker_size=6,
        connectgaps=False,
        hovertemplate="%{x}<br>%{y:,.1f}<extra>" + name + "</extra>",
    )


def trend(v, q, k, scope, hist=None, seg=None, refs=None):
    g = go.Figure()
    xt = [f"Q{i}/27" for i in range(1, 5)]
    if hist is not None and k in STOCK[:2]:
        p = "loan" if k == "Dư nợ" else "dep"
        hh = hist[hist[p + "_train"] == 1].tail(6)
        xx = [s[-2:] + "/" + s[2:4] for s in hh.quarter] + ["Q4/26E"]
        yy = hh[cols(p) if seg not in SEG else [cols(p)[SEG.index(seg)]]].sum(axis=1).tolist()
        line(g, xx, yy + [v["op"][k].sum()], "Lịch sử và ước Q4/26", GRAY)
    values = lambda df: df.groupby("Quý")[k].sum(min_count=len(df) // 4).to_list()
    if refs:
        for key, t, col in [("b", "Kế hoạch gốc", "#9c8691"), ("f", "Dự báo đầu năm", "#70b5df")]:
            line(g, xt, values(refs[key]), t, col, "dot", 1.7)
    line(g, xt, values(v["b"]), "Kế hoạch", RED)
    if q < 4:
        line(g, xt[max(q - 1, 0) :], values(v["f"])[max(q - 1, 0) :], "Dự báo", BLUE, "dash")
    if q:
        line(g, xt[:q], values(v["a"])[:q], "Thực hiện", GREEN)
    g.update_layout(hovermode="x unified")
    g.update_yaxes(tickformat=",.0f")
    plot(NICK[k] + " theo quý", scope + " / Tỷ đồng", g, 320)


def waterfall(v, scope):
    f, b = year(v["f"]), year(v["b"])
    y = [f[k] for k in COMP] + [f.TOI, b.TOI]
    gap = f.TOI - b.TOI
    g = go.Figure(
        go.Bar(
            x=["Tín dụng", "CASA", "Có kỳ hạn", "Ngoài lãi", "TOI dự báo", "Kế hoạch"],
            y=y,
            base=[0, *np.cumsum(y[:3]), 0, 0],
            marker_color=[TEAL] * 4 + [NAVY, RED],
            text=[fmt(n) for n in y],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}  %{y:,.1f}<extra></extra>",
        )
    )
    g.update_yaxes(tickformat=",.0f", range=[min(0, min(np.cumsum(y[:4]))), max(y) * 1.18])
    for i, lev in enumerate(np.cumsum(y[:4])):
        g.add_shape(type="line", x0=i + 0.4, x1=i + 0.6, y0=lev, y1=lev, line=dict(color=GRAY, dash="dot"))
    plot(
        "Từ thu nhập sau FTP và ngoài lãi đến TOI",
        scope + " / Cả năm 2027 / Tỷ đồng &nbsp; " + delta(gap, "", 1, " so với kế hoạch"),
        g,
        320,
        False,
    )


def area(df, k, by, scope, share=False):
    g = go.Figure()
    p = df.groupby(["Quý", by])[k].sum().unstack()
    if share:
        p = p.div(p.sum(axis=1).replace(0, np.nan), axis=0)
    for i, c in enumerate(p):
        g.add_scatter(
            x=["Q1", "Q2", "Q3", "Q4"],
            y=p[c],
            name=c,
            stackgroup="one",
            line=dict(color=PALETTE[i]),
            hovertemplate="%{y:" + (".1%" if share else ",.1f") + "}<extra>" + c + "</extra>",
        )
    g.update_yaxes(tickformat=".0%" if share else ",.0f")
    plot(NICK[k] + " theo " + by.lower(), scope + (" / %" if share else " / Tỷ đồng"), g)


def progress_table(v, q):
    if q:
        a = v["a"]
        now = period(a, q)[STOCK]
        op = v["op"][STOCK].sum()
        last = period(a, q - 1)[STOCK] if q > 1 else op
        section(f"Số dư thực hiện cuối quý {q}/2027")
        diff = [
            "Tăng net trong quý (tỷ đồng)",
            "Tăng trưởng trong quý (%)",
            "Tăng net lũy kế từ đầu năm (tỷ đồng)",
            "Tăng trưởng lũy kế từ đầu năm (%)",
        ]
        tab = pd.DataFrame(
            {
                "Chỉ tiêu": STOCK,
                "Cuối kỳ (tỷ đồng)": now.values,
                **dict(
                    zip(
                        diff,
                        [
                            list(now - last),
                            list(100 * (now / last.replace(0, np.nan) - 1)),
                            list(now - op),
                            list(100 * (now / op.replace(0, np.nan) - 1)),
                        ],
                    )
                ),
            }
        )
        table(tab, signed=diff, places=2)
        st.caption("Trong quý so với cuối quý trước. Lũy kế từ đầu năm so với số dư ước tính cuối năm 2026")
    section("Kết quả kinh doanh năm 2027")
    st.caption(
        "Đơn vị tỷ đồng, trừ cột tỷ lệ. Số dư tại cuối kỳ, thu nhập và chi phí theo phát sinh. Dấu — cho biết chưa có số liệu hoặc chưa xác định được tỷ lệ"
    )
    df = pretty(report(v, q))
    for block in [df.iloc[:3], df.iloc[3:]]:
        block = block.copy()
        if len(block) == 3:
            block = block.drop(columns=["Thực hiện trong quý", "Kế hoạch quý"])
        else:
            block = block.rename(
                columns={
                    "Thực hiện đến kỳ": "Thực hiện lũy kế từ đầu năm",
                    "Kế hoạch đến kỳ": "Kế hoạch lũy kế từ đầu năm",
                }
            )
        section("Số dư cuối kỳ và kế hoạch năm" if len(block) == 3 else "Thu nhập, chi phí và lợi nhuận")
        table(block, signed=["Thực hiện trừ kế hoạch đến kỳ", "Dự báo trừ kế hoạch năm"])
    with st.expander("Số dư bình quân ước tính"):
        st.caption(
            "Bình quân quý bằng trung bình số đầu và cuối quý. Bình quân năm lấy trung bình bốn quý, đơn vị tỷ đồng"
        )
        estimates = {"Chỉ tiêu": AVG}
        if q:
            op = v["op"][STOCK].sum().values
            arr = np.vstack([op, v["a"][v["a"].Quý <= q].groupby("Quý")[STOCK].sum().values])
            averages = (arr[1:] + arr[:-1]) / 2
            estimates["Thực hiện quý " + str(q)] = averages[-1]
            estimates["Lũy kế từ đầu năm"] = averages.mean(axis=0)
        estimates["Dự báo năm"] = full_year(v["f"])[AVG].values
        estimates["Kế hoạch năm"] = full_year(v["b"])[AVG].values
        table(pd.DataFrame(estimates))
