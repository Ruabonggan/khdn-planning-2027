import numpy as np
import pandas as pd
from engine import snapshot, STOCK, year
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler



FEATURES = [
    "Chênh lệch dự báo so với kế hoạch",
    "Tiến độ so với mức tăng phân đều theo quý",
    "Tăng trưởng lũy kế từ đầu năm",
    "Thời gian còn lại",
]


def features(d):
    progress = d["Quý"] / 4
    gap = d.Forecast / d.Budget - 1
    pace = (d.Actual - d["Đầu năm"] - (d.Budget - d["Đầu năm"]) * progress) / d.Budget
    return pd.DataFrame(dict(zip(FEATURES, [gap, pace, d.Actual / d["Đầu năm"] - 1, 1 - progress])))


def fit():
    df = pd.DataFrame(**snapshot()["training"])
    train = df[df["Tập"] == "Học"]
    test = df[df["Tập"] == "Kiểm tra"]
    classifier = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))
    classifier.fit(features(train), train["Hụt"])
    pred = classifier.predict_proba(features(test))[:, 1]
    return classifier, dict(
        hoc=len(train),
        test=len(test),
        brier=brier_score_loss(test["Hụt"], pred),
        auc=roc_auc_score(test["Hụt"], pred),
    )


def evaluate(budget, forecast, actual, opening, cut, model):
    targets = year(budget, "ĐVKD")
    outlook = year(forecast, "ĐVKD")
    starts = opening.groupby("ĐVKD")[STOCK].sum()
    rows = []
    for code, t in targets.iterrows():
        data = actual[(actual["ĐVKD"] == code) & (actual.Quý == cut)]
        for k in STOCK:
            v = data[k].sum(min_count=max(1, len(data)))
            name = budget.loc[budget["ĐVKD"] == code, "Địa bàn"].iloc[0]
            rows.append([code, name, k, cut, starts.at[code, k], t[k], v, outlook.at[code, k]])
    table = pd.DataFrame(
        rows, columns=["ĐVKD", "Địa bàn", "KPI", "Quý", "Đầu năm", "Budget", "Actual", "Forecast"]
    )
    table["GAP"] = table.Forecast - table.Budget
    table["Cần tăng thêm"] = (table.Budget - table.Actual).clip(lower=0)
    table["Xác suất hụt"] = np.nan
    table["Trạng thái"] = "Chưa đủ dữ liệu đánh giá"
    table["Tác động lớn nhất"] = "—"
    valid = table.Actual.notna() & (table.Budget > 0) & (table["Đầu năm"] > 0)
    if cut == 4:
        table.loc[valid, "Trạng thái"] = np.where(table.loc[valid, "Cần tăng thêm"] > 0, "Hụt", "Đạt")
    elif valid.any():
        x = features(table[valid])
        proba = model.predict_proba(x)[:, 1]
        contributions = model[0].transform(x) * model[1].coef_[0]
        table.loc[valid, "Xác suất hụt"] = proba
        table.loc[valid, "Trạng thái"] = np.select(
            [proba >= 0.7, proba >= 0.4], ["Rủi ro cao", "Cần theo dõi"], default="Rủi ro thấp"
        )
        table.loc[valid, "Tác động lớn nhất"] = [
            FEATURES[np.argmax(abs(row))]
            + (" làm tăng rủi ro" if row[np.argmax(abs(row))] > 0 else " làm giảm rủi ro")
            for row in contributions
        ]
    return table
