import numpy as np
import pandas as pd
import streamlit as st
from engine import INPUT, KEYS, SEG, STOCK, period, year
from planning import (
    blank,
    validate_actual,
    view,
)
from visuals import note, pretty, section, table
from workbooks import NAMES, actual_bytes, import_bytes

from components.common import S, problem, submit


def replace_draft(df, msg):
    S.draft = df.copy()
    S.edrev += 1
    S.draft_msg = msg
    st.rerun()


def show(ctx):
    section("Cập nhật số thực hiện năm 2027")
    d, c = ctx.d, ctx.c
    if "draft_msg" in S:
        st.success(S.pop("draft_msg"))
    note(
        "Nhập đủ 8 đơn vị và 3 phân khúc trong mỗi quý. Để trống nếu chưa có báo cáo, chỉ nhập 0 khi số thực hiện bằng 0. Bản nháp chưa ảnh hưởng đến báo cáo"
    )
    if S.previous:
        st.caption("So sánh trước và sau điều chỉnh ở cuối mục này")
    a, b, e = st.columns([1, 1, 2])
    q = a.selectbox(
        "Quý nhập liệu",
        [1, 2, 3, 4],
        index=max(ctx.q - 1, 0),
        format_func=lambda n: f"Quý {n}/2027",
        key="eq" + str(S.rev),
    )
    detail = b.selectbox("Cấp dữ liệu", ["Chi tiết phân khúc", "Tổng chi nhánh"])
    z = e.toggle("Chỉ hiện đơn vị và phân khúc đang xem", False)
    if S.get("review_file"):
        st.info(
            f"Tệp đang ở bản nháp. Khi áp dụng, số thực hiện đến hết quý {q} sẽ thay thế dữ liệu đang dùng. Chọn quý cuối cùng đã có đủ số liệu trong tệp"
        )
    elif q != ctx.q:
        st.caption(
            f"Kỳ đang xem là {ctx.time}. Khi áp dụng, hệ thống kiểm tra đủ số dư từ quý I đến quý {max(ctx.q, q)} và tự chạy lại dự báo"
        )
    mask = S.draft.Quý == q
    if z:
        mask &= S.draft["ĐVKD"].isin(ctx.codes)
        if ctx.seg in SEG and detail == "Chi tiết phân khúc":
            mask &= S.draft["Phân khúc"] == ctx.seg
    frame = S.draft.loc[mask]
    new = S.draft.copy()
    if detail == "Tổng chi nhánh":
        st.caption("Tổng ba phân khúc từng đơn vị, chỉ xem. Chỉ tiêu thiếu phân khúc được để trống")
        table(pretty(frame.groupby("Địa bàn")[INPUT].sum(min_count=3).reset_index()))
    else:
        for idx, keys in enumerate([STOCK, INPUT[3:]]):
            box = st.expander("Thu nhập và chi phí trong quý") if idx else st.container()
            with box:
                st.caption(
                    "Nhập phát sinh riêng trong quý, đơn vị tỷ đồng. Có thể để trống toàn bộ phần này cho cả quý. Chi phí phát sinh ghi dương"
                    if idx
                    else "Đơn vị tỷ đồng / Nhập số dư tại ngày cuối quý. CASA nằm trong tổng tiền gửi"
                )
                titles = {
                    k: st.column_config.NumberColumn(
                        NAMES[k], format="%.2f", help=NAMES[k] + " (tỷ đồng)", width="medium"
                    )
                    for k in keys
                }
                edited = st.data_editor(
                    frame[KEYS[:3] + keys],
                    column_config=titles,
                    hide_index=True,
                    disabled=KEYS[:3],
                    key=f"edit{idx}{S.edrev}{q}{list(frame.index)}",
                    width="stretch",
                    height=min(len(frame) * 35 + 39, 405),
                )
                new.loc[mask, keys] = edited[keys].to_numpy()
        changed = ~np.isclose(new[INPUT], S.draft[INPUT], rtol=0, atol=1e-10, equal_nan=True).all(axis=1)
        new.loc[changed, "Nguồn"] = np.where(
            new.loc[changed, "Nguồn"].str.contains("mô phỏng", case=False),
            "Có sửa mô phỏng",
            "Người dùng nhập",
        )
    from scenario import demo_quarter

    block = new[new.Quý == q]
    if st.button(
        f"Nạp minh họa quý {q} vào ô trống",
        icon=":material/auto_awesome:",
        disabled=not block[INPUT].isna().any().any(),
    ):
        replace_draft(
            demo_quarter(d, ctx.base, new, q),
            f"Đã bổ sung số mô phỏng quý {q} vào bản nháp. Kiểm tra rồi bấm cập nhật để áp dụng",
        )
    st.caption(
        "Nạp minh họa giữ nguyên ô đã nhập. Quý III và IV mô phỏng từ dự báo đầu năm với biến động tối đa 2,5%"
    )

    ok = block[STOCK].notna().all(axis=1)
    units = ok.groupby(block["ĐVKD"]).all().sum()
    st.progress(float(ok.mean()), text=f"Quý {q} đã đủ số dư ở {units}/8 đơn vị và {ok.sum()}/24 dòng")
    if not ok.all():
        st.warning("Còn thiếu " + ", ".join(block.loc[~ok, "Địa bàn"].unique()))
    prior = ctx.z["op"][STOCK] if q == 1 else new[new.Quý == q - 1][STOCK]
    a0 = prior.to_numpy()
    unusual = np.any((a0 > 0) & (np.abs(block[STOCK].to_numpy() - a0) > a0 * 0.5), axis=1)
    confirmed = True
    if unusual.any():
        st.warning(
            "Số dư biến động trên 50% so với quý trước tại "
            + ", ".join(block.loc[unusual, "Địa bàn"].unique())
            + " — Ngưỡng kiểm tra minh họa, vui lòng kiểm tra đơn vị tỷ đồng"
        )
        confirmed = st.checkbox(
            "Tôi đã kiểm tra và xác nhận số liệu bất thường",
            key="confirm" + str(hash(new[INPUT].to_numpy().tobytes())),
        )
    l, r = st.columns([1, 2])
    if l.button("Giữ bản nháp", icon=":material/edit_note:", width="stretch"):
        replace_draft(new, "Đã giữ bản nháp trong phiên này")
    if r.button(
        "Cập nhật kết quả và chạy lại dự báo", type="primary", icon=":material/check:", width="stretch"
    ):
        cut = q if S.get("review_file") else max(ctx.q, q)
        try:
            if S.get("review_file") and new.loc[new.Quý > cut, INPUT].notna().any().any():
                raise ValueError(
                    "Có số liệu sau quý đã chọn. Chọn quý cuối của tệp hoặc xóa phần chưa chốt trong bản nháp"
                )
            later = new.Quý > cut
            if not S.get("review_file") and not new.loc[later, INPUT].equals(c["act"].loc[later, INPUT]):
                raise ValueError(
                    "Có thay đổi ở quý sau kỳ chốt. Hãy giữ bản nháp rồi chọn quý cuối đã nhập để kiểm tra và cập nhật"
                )
            validate_actual(new, d, cut)
            for ix in range(1, cut + 1):
                prior_full = ctx.z["op"][STOCK] if ix == 1 else new[new.Quý == ix - 1][STOCK]
                prev = prior_full.to_numpy()
                if (
                    ix != q
                    and not new[new.Quý == ix][INPUT].equals(c["act"][c["act"].Quý == ix][INPUT])
                    and np.any(
                        (prev > 0) & (np.abs(new[new.Quý == ix][STOCK].to_numpy() - prev) > prev * 0.5)
                    )
                ):
                    if not S.get("bulk_confirm", False):
                        raise ValueError(
                            f"Quý {ix} có biến động trên 50%. Kiểm tra và xác nhận biến động trong phần tệp Excel"
                        )
            if not confirmed:
                raise ValueError("Cần xác nhận số liệu bất thường")
            if (
                np.allclose(new[INPUT].values, c["act"][INPUT].values, equal_nan=True, atol=1e-9, rtol=0)
                and cut == ctx.q
                and new["Nguồn"].equals(c["act"]["Nguồn"])
            ):
                st.info("Không có thay đổi mới")
            else:
                submit(
                    ctx,
                    dict(c, act=new, cut=cut),
                    f"Đã cập nhật số thực hiện đến quý {cut} và tính lại kết quả",
                    True,
                )
        except ValueError as ex:
            problem(str(ex))
    st.caption(
        "Giữ bản nháp trước khi đổi quý hoặc bộ lọc. Để xem hết các đơn vị, tắt tùy chọn giới hạn phạm vi"
    )
    with st.expander("Tệp Excel và dữ liệu minh họa"):
        st.caption(
            "Dữ liệu chỉ tồn tại trong phiên làm việc. Tải về máy trước khi tải lại trang. Chỉ dùng dữ liệu đã ẩn danh cho bản demo"
        )
        a, b = st.columns(2)
        a.download_button(
            "Tải biểu mẫu nhập liệu",
            actual_bytes(blank(d)),
            "Mau_thuc_hien.xlsx",
            on_click="ignore",
            icon=":material/download:",
        )
        b.download_button(
            "Tải số thực hiện đang nhập",
            actual_bytes(new),
            "Thuc_hien_2027.xlsx",
            on_click="ignore",
            icon=":material/download:",
        )
        st.checkbox("Đã xác nhận các biến động trên 50% ở những quý khác trong tệp", key="bulk_confirm")
        upload = st.file_uploader("Nhập dữ liệu từ Excel theo mẫu", type=["xlsx"], key="file" + str(S.edrev))
        if upload and st.button("Đưa tệp vào bản nháp"):
            try:
                data = import_bytes(upload.getvalue(), d)
                S.review_file = True
                replace_draft(data, "Đã đọc tệp. Chọn quý cuối cần chốt rồi cập nhật")
            except ValueError as ex:
                problem(str(ex))
        a, b, e = st.columns(3)
        if a.button("Bỏ bản nháp"):
            S.pop("review_file", None)
            replace_draft(c["act"], "Đã trở về dữ liệu đang áp dụng")
        if b.button("Bổ sung ô trống quý I và II"):
            data = demo_quarter(d, ctx.base, new, 1)
            replace_draft(
                demo_quarter(d, ctx.base, data, 2),
                "Đã bổ sung ô trống quý I và II. Chọn quý II và cập nhật để áp dụng",
            )
        if e.button("Bắt đầu kỳ mới từ sổ trống"):
            submit(ctx, dict(c, cut=0, act=blank(d)), "Đã chuyển về đầu năm và sổ thực hiện trống", True)
    if S.previous:
        prev, pq = S.previous
        before = view(prev, ctx.seg, ctx.codes)
        now = view(ctx.z, ctx.seg, ctx.codes)
        title = ctx.seg + " / " + str(len(ctx.codes)) + " đơn vị / Tỷ đồng"
        section("So với lần cập nhật trước")
        st.caption(title)
        rows = []
        for k in STOCK:
            rows.append(
                [
                    NAMES[k],
                    period(before["a"], pq)[k],
                    period(now["a"], ctx.q)[k],
                    year(before["f"])[k],
                    year(now["f"])[k],
                    year(now["f"])[k] - year(before["f"])[k],
                ]
            )
        table(
            pd.DataFrame(
                rows,
                columns=[
                    "Chỉ tiêu",
                    f"Thực hiện Q{pq}" if pq else "Chưa có thực hiện",
                    f"Hiện tại Q{ctx.q}",
                    "Dự báo trước",
                    "Dự báo mới",
                    "Chênh lệch",
                ],
            ),
            signed=["Chênh lệch"],
        )
