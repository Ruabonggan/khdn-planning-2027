"""VietinBank KHDN 2027 — V2, bộ nhớ độc lập cho mỗi phiên trình duyệt."""

from types import SimpleNamespace

import numpy as np
import streamlit as st
from components import branches, outlook, overview
from components.common import S, clock, download, reset
from engine import ROOT, SEG, STOCK, year
from planning import PLAN, blank, calculate, defaults, inputs, view
from visuals import branding, fmt, html, note
from warning import fit

st.set_page_config(
    page_title="KHDN 2027 | VietinBank", page_icon="📊", layout="wide", initial_sidebar_state="collapsed"
)


@st.cache_data(show_spinner=False)
def load(stamps):
    d = inputs()
    return d, calculate(d, dict(defaults(d), act=blank(d), cut=0))


@st.cache_resource(show_spinner=False)
def train(stamp):
    return fit()


def main():
    css, logo = branding()
    html("<style>" + css + "</style>")
    with st.spinner("Đang chuẩn bị kế hoạch 2027 và mô hình cảnh báo…"):
        d, base = load(tuple(p.stat().st_mtime_ns for p in sorted(ROOT.glob("*.json"))))
        model, stats = train((ROOT / "demo.json").stat().st_mtime_ns)
    if "cfg" not in S:
        S.cfg = defaults(d)
        S.result = calculate(d, S.cfg)
        S.rev = 0
        S.edrev = 0
        S.draft = S.cfg["act"].copy()
        S.previous = None
        S.last = clock()
    if S.pop("reset_done", False):
        st.toast("Đã khôi phục bản minh họa", icon="✅")
    c = S.cfg
    z = S.result
    q = c["cut"]
    cities = dict(zip(d["m"]["ĐVKD"], d["m"]["Địa bàn"]))
    sim = (
        c["plan"] != PLAN
        or not np.allclose(c["override"], 0, atol=1e-9)
        or not np.allclose(c["br"], d["r"], atol=1e-10, rtol=0)
    )
    stamp = "Kế hoạch mô phỏng" if sim else "Kế hoạch gốc"
    origin = c["act"].loc[c["act"].Quý <= q, "Nguồn"]
    source = (
        "Chưa nhập"
        if not q
        else "Có số mô phỏng"
        if origin.str.contains("mô phỏng", case=False).any()
        else "Người dùng nhập"
    )
    with st.container(key="mast"):
        a, b = st.columns([5, 1], vertical_alignment="center")
        with a:
            html(
                f'<div class="mast"><img src="data:image/png;base64,{logo}" alt="VietinBank"><span><b>Kế hoạch và hiệu quả kinh doanh</b><small>Khách hàng doanh nghiệp &nbsp; / &nbsp; Năm 2027</small></span></div>'
            )
        export = b.button("Xuất Excel", type="primary", icon=":material/download:", width="stretch")
    options = ["Tổng quan và kế hoạch", "Dự báo kinh doanh", "Đơn vị kinh doanh"]
    page = options.index(
        st.segmented_control(
            "Trang",
            options,
            key="mainnav",
            default=options[0],
            required=True,
            width="stretch",
            label_visibility="collapsed",
        )
    )
    cc = st.columns([2, 2, 2, 1.25], vertical_alignment="bottom")
    seg = cc[0].selectbox("Phân khúc", ["Tất cả phân khúc", *SEG], key="scope")
    avail = max([0] + [j for j in range(1, 5) if c["act"].loc[c["act"].Quý <= j, STOCK].notna().all().all()])
    showq = q
    with cc[1].popover(f"Kỳ báo cáo — Q{q}/2027" if q else "Kỳ báo cáo — Đầu năm", width="stretch"):
        for n in range(5):
            if st.button(
                f"Cuối quý {n}/2027" if n else "Đầu năm 2027",
                key=f"qpick{n}",
                disabled=n > avail,
                width="stretch",
                type="primary" if n == q else "secondary",
            ):
                showq = n
        if avail < 4:
            st.caption(
                f"Kỳ tô xám chưa đủ 24 dòng số dư mỗi quý. Mở Đơn vị kinh doanh → Cập nhật thực hiện để bổ sung quý {avail + 1}"
            )
    time = f"Thực hiện đến Q{q}/2027" if q else "Đầu năm 2027"
    cc[2].markdown(f"**{stamp}**  \n{source} / {c['climate']}")
    if cc[3].button("Đặt lại", icon=":material/restart_alt:", width="stretch"):
        reset()
    codes = []
    if page == 2:
        codes = st.multiselect(
            "Chi nhánh so sánh",
            list(cities),
            format_func=lambda k: k + " — " + cities[k],
            placeholder="Tất cả 8 đơn vị",
            default=S.get("compare", []),
            key="units",
        )
        S.compare = codes
    if S.get("last_scope") != (tuple(codes), seg, q):
        S.risk_scope = None
        S.last_scope = (tuple(codes), seg, q)
    v = view(z, seg)
    flash = S.pop("flash", False)
    ctx = SimpleNamespace(
        d=d,
        c=c,
        z=z,
        q=q,
        model=model,
        stats=stats,
        base=base,
        seg=seg,
        codes=codes or list(cities),
        cities=cities,
        sim=sim,
        v=v,
        orig=view(base, seg),
        time=time,
        old=year(view(S.previous[0], seg)["f"]) if S.previous and flash else None,
    )
    if showq != q:
        # Đổi mốc báo cáo không tạo sự kiện điều chỉnh tham số
        try:
            cfg = dict(c, cut=showq)
            S.result = calculate(d, cfg)
            S.cfg = cfg
            S.rev += 1
            S.last = clock()
            S.previous = None
            S.pop("receipt", None)
            st.rerun()
        except ValueError as e:
            st.error(str(e))
    if export:
        download(ctx, page == 2)
    if flash:
        st.toast(S.receipt[0], icon="✅", duration=5000)
    if S.get("receipt"):
        title, changes, at = S.receipt
        note(
            f"<b>✓ {title}</b> &nbsp; {at}"
            + (
                " &nbsp; / &nbsp; Toàn khối &nbsp; " + " &nbsp; / &nbsp; ".join(changes[:4])
                if changes
                else ""
            )
        )
    if q:
        absent = sorted(c["act"].loc[(c["act"].Quý <= q) & c["act"].OPEX.isna(), "Quý"].unique())
        if absent:
            st.warning(
                "Chưa có thực hiện tài chính quý "
                + ", ".join(map(str, absent))
                + ". Dự báo năm dùng ước tính cho các quý này"
            )
    if sim:
        diff = year(z["b"]) - year(base["b"])
        from visuals import delta

        note(
            "Toàn khối so với kế hoạch gốc &nbsp; Dư nợ cuối năm "
            + delta(diff["Dư nợ"], "", 1, " tỷ")
            + " &nbsp; Tiền gửi cuối năm "
            + delta(diff["Tiền gửi"], "", 1, " tỷ")
            + " &nbsp; PBT "
            + delta(diff.PBT, "", 1, " tỷ")
        )
    if q < 4:
        df = z["f"].groupby(["ĐVKD", "Quý"])[STOCK].sum()
        moves = df.groupby(level=0).pct_change(fill_method=None)
        out = moves.loc[moves.index.get_level_values("Quý") > q].abs().max(axis=1)
        if out.max() > 0.15:
            code, t = out.idxmax()
            st.warning(
                f"Số dư tại {cities[code]} biến động {fmt(out.max() * 100, 1)}% trong quý {t}. Kiểm tra mô hình, tỷ trọng và khoản bổ sung (ngưỡng minh họa 15%)"
            )
    [overview, outlook, branches][page].show(ctx)
    html(
        f'<div class="footer"><span>Phạm Minh Đức &nbsp; / &nbsp; Demo V2.1 &nbsp; / &nbsp; Đơn vị giả định</span><span>{source} &nbsp; / &nbsp; {24 if q else 0}/24 dòng số dư &nbsp; / &nbsp; Cập nhật lúc {S.last} (VN)</span></div>'
    )


if __name__ == "__main__":
    main()
