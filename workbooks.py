"""Xuất Excel trong bộ nhớ từng phiên. Không ghi dữ liệu người dùng lên máy chủ."""

from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd
from engine import INPUT, KEYS, KPI, SEG, STOCK, cols, year
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from planning import RATES, WEIGHTS, report, risk, view

NAMES = dict(
    zip(
        KPI,
        [
            "Dư nợ cuối kỳ",
            "Tiền gửi cuối kỳ",
            "CASA cuối kỳ",
            "Thu nhập tín dụng sau FTP",
            "Thu nhập từ CASA sau FTP",
            "Thu nhập từ tiền gửi có kỳ hạn sau FTP",
            "Thu ngoài lãi thuần",
            "Tổng thu nhập hoạt động",
            "Chi phí hoạt động",
            "Chi phí dự phòng",
            "Lợi nhuận trước thuế",
        ],
    )
)
LABEL = {
    **NAMES,
    "GAP": "Dự báo trừ kế hoạch năm",
    "Budget": "Kế hoạch năm",
    "Forecast": "Dự báo năm",
    "Actual": "Thực hiện cuối quý",
    "Đầu năm": "Số dư đầu năm",
    "Cần tăng thêm": "Cần tăng net để đạt kế hoạch",
    "Xác suất hụt": "Xác suất hụt kế hoạch",
    "KPI": "Chỉ tiêu",
    "Bias": "Sai lệch bình quân (tỷ đồng)",
    "MAE": "Sai số tuyệt đối bình quân (tỷ đồng)",
    "Nguồn": "Loại dữ liệu",
}
HIST = {
    "quarter": "Kỳ",
    **{a: k + " cuối kỳ " + s for p, k in zip(["loan", "dep"], STOCK) for a, s in zip(cols(p), SEG)},
}


def pretty(df):
    a = df.copy()
    if "KPI" in a:
        a["KPI"] = a.KPI.replace(NAMES)
    return a.rename(columns=LABEL)


def workbook(tables):
    book = Workbook()
    book.remove(book.active)
    for name, df in tables.items():
        sh = book.create_sheet(name)
        sh.sheet_view.showGridLines = False
        sh.append(list(df.columns))
        sh.freeze_panes = "B2"
        for row in df.itertuples(index=False, name=None):
            sh.append([None if pd.isna(x) else x.item() if isinstance(x, np.generic) else x for x in row])
        sh.auto_filter.ref = sh.dimensions
        sh.row_dimensions[1].height = 36
        for j, col in enumerate(sh.columns, 1):
            head = str(col[0].value)
            sh.column_dimensions[get_column_letter(j)].width = min(
                52,
                max(
                    16, len(head) + 3, max([len(c.value) + 2 for c in col if isinstance(c.value, str)] + [0])
                ),
            )
            edit = name == "Actual" and head in NAMES.values()
            for i, cell in enumerate(col):
                if cell.data_type == "f":
                    cell.data_type = "s"
                cell.font = Font(
                    name="Calibri",
                    size=11,
                    bold=not i,
                    color="FFFFFF" if not i else "0056AA" if edit else "153850",
                )
                cell.fill = PatternFill(
                    "solid",
                    fgColor="004F79" if not i else "FFF5D8" if edit else "F0F6FA" if i % 2 else "FFFFFF",
                )
                if not i:
                    cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
                elif head in [
                    "Xác suất hụt kế hoạch",
                    "WAPE",
                    "Giá trị tỷ lệ",
                    "Kế hoạch gốc (%)",
                    "Kế hoạch áp dụng (%)",
                    "Dự báo (%)",
                ]:
                    cell.number_format = "0.00%"
                elif isinstance(cell.value, float):
                    cell.number_format = "#,##0.00"
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def actual_bytes(df):
    return workbook(
        {
            "Actual": pretty(df[KEYS + INPUT + ["Nguồn"]]),
            "Hướng dẫn": pd.DataFrame(
                {
                    "Nhập theo quý, đơn vị tỷ đồng": [
                        "Giữ đủ 96 dòng và các cột định danh",
                        "Mỗi quý báo cáo đủ 8 đơn vị và 3 phân khúc",
                        "Nhập dư nợ, tiền gửi và CASA tại cuối quý",
                        "Có thể để trống toàn bộ phần tài chính của quý",
                        "Nếu nhập, dùng phát sinh riêng trong quý",
                        "Nhập chi phí theo số dương khi phát sinh",
                        "Ô trống khác số 0, không dùng công thức",
                    ]
                }
            ),
        }
    )


def import_bytes(data, d):
    if len(data) > 3000000:
        raise ValueError("Tệp vượt giới hạn 3 MB")
    try:
        with ZipFile(BytesIO(data)) as z:
            if sum(x.file_size for x in z.infolist()) > 12000000:
                raise ValueError("Tệp quá lớn")
        b = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        ws = b["Actual"]
        rows = list(ws.iter_rows(max_row=97, max_col=14, values_only=True))
        if ws.max_row != 97 or ws.max_column != 14:
            raise ValueError()
        df = pd.DataFrame(rows[1:97], columns=rows[0]).rename(columns={v: k for k, v in LABEL.items()})
        df = df[KEYS + INPUT + ["Nguồn"]]
        if not df.columns.is_unique or df.duplicated(KEYS).any():
            raise ValueError()
        tmp = d["demo"][KEYS].merge(df, on=KEYS, validate="one_to_one")
        if len(tmp) != 96:
            raise ValueError()
        tmp[INPUT] = tmp[INPUT].astype(float)
        tmp["Nguồn"] = np.where(
            tmp[INPUT].isna().all(axis=1),
            "Chưa nhập",
            np.where(
                tmp["Nguồn"].astype(str).str.contains("mô phỏng", case=False),
                "Excel có mô phỏng",
                "Excel người dùng",
            ),
        )
        return tmp
    except Exception as e:
        raise ValueError(
            "Tệp chưa đúng mẫu Actual. Giữ đủ 96 dòng, dùng giá trị số và mã đơn vị có trong mẫu"
        ) from e


def exports(d, c, res, base, seg, codes, model):
    v = view(res, seg, codes)
    a = risk(v, c["cut"], model)
    summary = report(v, c["cut"])
    src = view(base, seg, codes)
    summary["Kế hoạch gốc"] = summary.KPI.map(year(src["b"]))
    summary["Dự báo đầu kỳ"] = summary.KPI.map(year(src["f"]))
    info = pd.DataFrame(
        {
            "Nội dung": [
                "Phạm vi",
                "Phân khúc",
                "Thực hiện đến",
                "Kế hoạch",
                "Kịch bản ngành",
                "Đơn vị",
                "Dữ liệu",
                "Cảnh báo",
                "Dự báo dư nợ",
                "Dự báo tiền gửi",
            ],
            "Giá trị": [
                ", ".join(codes) if codes else "8 đơn vị",
                seg,
                "Q" + str(c["cut"]) + "/2027" if c["cut"] else "Đầu năm",
                c["plan"]
                + (" có điều chỉnh" if any(c["override"]) or not np.array_equal(c["br"], d["r"]) else ""),
                c["climate"],
                "Tỷ đồng, trừ tỷ lệ và số đếm",
                ", ".join(c["act"].loc[c["act"].Quý <= c["cut"], "Nguồn"].unique()) or "Chưa nhập",
                "Xác suất từ mô hình thử nghiệm trên dữ liệu mô phỏng",
                *res["models"],
            ],
        }
    )
    mg = {
        "Phạm vi": info,
        "Hiệu quả kinh doanh": pretty(summary),
        "Chỉ tiêu theo đơn vị": pretty(a.drop(columns="Tác động lớn nhất")),
    }
    dt = {"Phạm vi": info}
    for title, block in [
        ("Kế hoạch gốc", src["b"]),
        ("Kế hoạch áp dụng", v["b"]),
        ("Dự báo ban đầu", src["f"]),
        ("Dự báo cập nhật", v["f"]),
        ("Thực hiện", v["a"]),
    ]:
        dt[title] = pretty(block)
    dt["Cảnh báo"] = pretty(a)
    dt["Tỷ lệ tài chính"] = pd.DataFrame(
        {
            "Chỉ tiêu": RATES,
            "Kế hoạch gốc (%)": d["r"],
            "Kế hoạch áp dụng (%)": c["br"],
            "Dự báo (%)": c["fr"],
        }
    )
    dt["Tỷ trọng 8 đơn vị"] = pd.concat(
        [d["m"].iloc[:, :2], pd.DataFrame(c["weights"] * 100, columns=[s + " (%)" for s in WEIGHTS])], axis=1
    )
    dt["Điều chỉnh đơn vị"] = c["events"].rename(columns={"Tỷ lệ CASA mục tiêu": "CASA cuối năm (%)"})
    dt["Điều chỉnh tăng trưởng"] = pd.DataFrame(
        {
            "Phạm vi": ["Ngành", *SEG],
            "Dư nợ (điểm phần trăm)": np.r_[c["macro"][0], c["growth"][:, 0]] * 100,
            "Tiền gửi (điểm phần trăm)": np.r_[c["macro"][1], c["growth"][:, 1]] * 100,
        }
    )
    dt["Kiểm định toàn khối"] = pretty(res["score"])
    dt["Các lượt kiểm định"] = pretty(res["folds"])
    dt["Mô hình toàn khối"] = pretty(res["ext"])
    return mg, dt
