from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import streamlit as st
from engine import STOCK, year
from planning import RATES, calculate, risk, view
from visuals import delta, table
from workbooks import exports, workbook

S = st.session_state


def clock():
    return datetime.now(timezone(timedelta(hours=7))).strftime("%H:%M:%S")


@st.dialog("Chưa thể áp dụng thay đổi")
def problem(msg):
    st.error(msg)
    st.caption("Kết quả đã áp dụng vẫn được giữ nguyên. Đóng cửa sổ để sửa thông tin")
    if st.button("Quay lại chỉnh sửa"):
        st.rerun()


def submit(ctx, c, title, clear=False):
    def equal(a, b):
        if isinstance(a, pd.DataFrame):
            return a.equals(b)
        if isinstance(a, (list, np.ndarray)):
            return np.allclose(a, b, rtol=0, atol=1e-10) if np.asarray(a).dtype.kind in "fiu" else a == b
        return a == b

    if all(equal(c[k], ctx.c[k]) for k in c) and not clear:
        st.info("Không có thay đổi mới")
        return
    try:
        with st.spinner("Đang kiểm tra dữ liệu và tính lại các chỉ tiêu…"):
            new = calculate(ctx.d, c)
            prev = ctx.z
            changes = []
            for k, word in [("b", "Kế hoạch"), ("f", "Dự báo")]:
                diff = year(new[k]) - year(prev[k])
                for item in ["Dư nợ", "Tiền gửi", "CASA", "PBT"]:
                    if abs(diff[item]) > 0.005:
                        changes.append(
                            f"{word} {item.lower() if item in STOCK[:2] else item} "
                            + delta(diff[item], item, 1, " tỷ")
                        )
            r1 = risk(prev, ctx.q, ctx.model)
            r2 = risk(new, c["cut"], ctx.model)
            for key in STOCK:
                n = r2[r2.KPI == key]["Xác suất hụt"] - r1[r1.KPI == key]["Xác suất hụt"]
                if n.abs().max() > 0.0005:
                    idx = n.abs().idxmax()
                    changes.append(
                        f"Rủi ro hụt {key} tại {r2.loc[idx, 'Địa bàn']} "
                        + delta(100 * n[idx], "Rủi ro", 1, " điểm phần trăm")
                    )
                    break
    except (ValueError, ArithmeticError) as e:
        problem(str(e))
        return
    S.previous = (ctx.z, ctx.q)
    S.cfg = c
    S.result = new
    S.rev += 1
    S.last = clock()
    S.receipt = (title, changes, S.last)
    S.flash = True
    if clear:
        S.draft = c["act"].copy()
        S.edrev += 1
        S.pop("review_file", None)
    st.rerun()


def subnav(page, options):
    key = "last" + str(page)
    selected = st.pills(
        "Chức năng",
        options,
        default=S.get(key, options[0]),
        key="sub" + str(page),
        label_visibility="collapsed",
        required=True,
    )
    S[key] = selected
    return options.index(selected)


def read_rates(r, tag):
    hints = [
        "Chi phí hoạt động chia tổng thu nhập hoạt động",
        "Chi phí dự phòng trên dư nợ bình quân năm",
        "Chênh lệch thu nhập sau điều chuyển vốn của CASA",
        "Biên thu nhập sau điều chuyển vốn của tiền gửi có kỳ hạn",
        "Giả định thu ngoài lãi theo tiền gửi bình quân, không hàm ý quan hệ nhân quả",
        "Biên thu nhập từ tín dụng sau điều chuyển vốn nội bộ",
    ]
    out = []
    for j, name in enumerate(RATES):
        if j % 3 == 0:
            cc = st.columns(3)
        out.append(
            cc[j % 3].number_input(
                name + " (%)",
                0.0,
                100.0 if j == 0 else 15.0,
                float(r[j] * 100),
                0.05,
                format="%.4f",
                key=tag + str(j) + str(S.rev),
                help=hints[j],
            )
            / 100
        )
    return np.array(out)


def effects(ctx, nxt, prev, oldq, q, seg, codes=None):
    a, b = [view(r, seg, codes) for r in [prev, nxt]]
    left = risk(a, oldq, ctx.model)
    right = risk(b, q, ctx.model)
    k = st.radio("Đánh giá theo chỉ tiêu", STOCK + ["PBT"], horizontal=True, key="imp" + str(S.rev))
    one, two = [year(v["b"], "ĐVKD")[k] for v in (a, b)]
    ff = year(b["f"], "ĐVKD")[k]
    tab = pd.DataFrame(
        {
            "Đơn vị": ctx.cities,
            "KH trước": one,
            "KH mới": two,
            "Thay đổi": two - one,
            "Dự báo năm": ff,
            "Dự báo trừ KH mới": ff - two,
        }
    )
    if k in STOCK:
        for label, r in [("Rủi ro trước", left), ("Rủi ro mới", right)]:
            tab[label] = r[r.KPI == k].set_index("ĐVKD")["Xác suất hụt"]
    st.caption(f"{seg} / Năm 2027 / Tỷ đồng và xác suất hụt kế hoạch thử nghiệm")
    table(
        tab.loc[two.index], signed=["Thay đổi", "Dự báo trừ KH mới"], percent=["Rủi ro trước", "Rủi ro mới"]
    )


@st.dialog("Xuất báo cáo Excel")
def download(ctx, branch):
    codes = ctx.codes if branch else None
    st.write(ctx.seg + " / " + ("Tất cả đơn vị" if not codes else ", ".join(ctx.cities[i] for i in codes)))
    st.caption(
        "Báo cáo theo phạm vi đang xem. Tỷ trọng và kiểm định trong bản chi tiết luôn bao gồm toàn khối"
    )
    mg, dt = exports(ctx.d, ctx.c, ctx.z, ctx.base, ctx.seg, codes, ctx.model)
    for name, sheets, slug in [("Báo cáo quản trị", mg, "Quan_tri"), ("Dữ liệu chi tiết", dt, "Chi_tiet")]:
        st.download_button(
            name,
            workbook(sheets),
            file_name=f"KHDN_2027_{slug}.xlsx",
            icon=":material/download:",
            width="stretch",
            on_click="ignore",
        )
    st.caption(
        "Báo cáo chỉ bao gồm số liệu đã áp dụng. Để nhập lại, tải tệp thực hiện trong mục Cập nhật thực hiện"
    )


@st.dialog("Đặt lại toàn bộ phiên làm việc")
def reset():
    st.warning("Kế hoạch mô phỏng, dữ liệu nhập và thay đổi chưa tải về sẽ bị xóa khỏi phiên này")
    if st.button("Trở về bản minh họa quý II", type="primary"):
        S.clear()
        S.reset_done = True
        st.rerun()
