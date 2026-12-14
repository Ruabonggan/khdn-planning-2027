# Kế hoạch và dự báo kinh doanh KHDN 2027

Bản demo độc lập phục vụ phỏng vấn, không phải sản phẩm chính thức của VietinBank. Dữ liệu đơn vị kinh doanh, số thực hiện năm 2027 và mẫu huấn luyện cảnh báo đều là mô phỏng. Chỉ sử dụng tệp thử nghiệm đã ẩn danh.

Ứng dụng gồm tổng quan kế hoạch, dự báo kinh doanh và theo dõi chi nhánh. Các thay đổi chỉ có hiệu lực trong phiên trình duyệt. Tải báo cáo Excel trước khi đóng phiên.

## Triển khai trên Streamlit Community Cloud

Chọn nhánh `main`, tệp `app.py` và Python 3.13. Ứng dụng đọc dữ liệu mẫu từ `data/demo.json`, không cần khóa API.

## Chạy trên máy

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
