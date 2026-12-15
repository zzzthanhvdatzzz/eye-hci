# Eye HCI · Iris Studio

**Điều khiển bằng ánh mắt qua webcam.** Gán phím tắt, cuộn hoặc bấm chuột cho các cử chỉ mắt trong **Cấu hình**.

Iris Studio hiển thị hướng nhìn và độ mở mắt qua một đôi mắt 3D. Bạn có thể thử cử chỉ ở chế độ mô phỏng trước khi bật điều khiển ứng dụng. Camera và nhận diện được xử lý trên máy, không cần dịch vụ đám mây khi chạy.

![Bảng điều khiển Iris Studio với khung camera, mắt 3D và khu vực hiệu chuẩn](docs/interface.png)

*Bảng điều khiển khi camera chưa bật.*

## Cài đặt và chạy

Chuẩn bị **Git, Python 3.11** (phiên bản đã dùng để kiểm thử) và một webcam. Bản desktop trên macOS cần thêm **Xcode Command Line Tools** để biên dịch cửa sổ native ở lần chạy đầu.

```bash
git clone https://github.com/zzzthanhvdatzzz/eye-hci.git
cd eye-hci
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Model MediaPipe đã có sẵn trong thư mục [models](models/). Chọn cách mở phù hợp:

| Cách mở | Lệnh | Khi nào dùng |
| --- | --- | --- |
| Trình duyệt | `python step6_hci.py` | Chạy thử nhanh. Trình duyệt tự mở [bảng điều khiển trên máy](http://127.0.0.1:8765/). |
| Desktop trên macOS | `python step6_hci.py --desktop` | Dùng cửa sổ nổi thu gọn và hiệu ứng kính mờ phía sau cửa sổ. |

Sau khi cài đặt, trên macOS bạn cũng có thể nhấp đúp [Iris Studio.command](Iris%20Studio.command) trong Finder để mở bản desktop.

## Thử cử chỉ đầu tiên

1. Nhấn **Bật camera** và ngồi sao cho webcam thấy rõ cả hai mắt.
2. Camera tự bắt đầu hiệu chuẩn nếu hồ sơ đang chọn chưa có ngưỡng. Làm theo bảy bước trên màn hình, lần lượt nhìn giữa, trái, phải, lên, xuống, mở mắt rồi nhắm cả hai mắt. Giữ đầu thẳng và di chuyển mắt theo hướng được yêu cầu.
3. Nhấn **Tiếp tục**. Nhìn thẳng với mắt mở, sau đó liếc phải khoảng nửa giây. Bạn sẽ thấy thao tác xuất hiện trong **Lịch sử điều khiển**.
4. Khi đã quen, bật **Điều khiển thật**, nhấn **Tiếp tục** lần nữa rồi chuyển sang ứng dụng bạn muốn điều khiển. Trên macOS, cấp quyền **Accessibility** cho ứng dụng chạy Python để gửi phím, cuộn và bấm chuột.

## Hồ sơ, cấu hình và lịch sử

- Iris Studio tự tải ngưỡng của hồ sơ được chọn gần nhất khi khởi động. Bật camera, nhìn thẳng và nhấn **Tiếp tục** để nhận lệnh. Hồ sơ cũ từ `profiles/default.json` cần hiệu chuẩn lại một lần để bổ sung dữ liệu đối chiếu khuôn mặt cho chế độ điều khiển thật.
- Để đổi người, mở **Cấu hình**, chọn hồ sơ rồi bấm **Sử dụng**. Bạn có thể thêm tối đa **3 hồ sơ** hoặc nhấn **Hiệu chuẩn** để đo lại hồ sơ hiện tại. Hồ sơ mới tự bắt đầu hiệu chuẩn khi camera sẵn sàng.
- Khi camera phát hiện ít nhất hai người, ứng dụng cảnh báo, bỏ mẫu của bước đang hiệu chuẩn và chặn lệnh. Khi chạy với hồ sơ đã hiệu chuẩn, ứng dụng so sánh hình học khuôn mặt với hồ sơ đang dùng trước khi chấp nhận cử chỉ. Phép so sánh này có thể nhầm với người có khuôn mặt tương tự hoặc từ chối khi góc đầu thay đổi nhiều.
- Trong **Cấu hình**, bạn có thể chọn phím đơn, tổ hợp phím, cuộn lên/xuống, bấm chuột, bấm đúp hoặc tắt từng cử chỉ. Nhấn **Lưu cấu hình**, bật **Điều khiển thật**, nhấn **Tiếp tục** rồi chuyển sang cửa sổ ứng dụng bạn muốn điều khiển. Các thao tác này dùng chung cho mọi hồ sơ.
- Chọn từng phím bằng **Thêm phím** để tạo tổ hợp mà không bấm tổ hợp trên bàn phím. Có thể gán riêng nháy mắt trái, nháy mắt phải, nháy hai mắt và nhắm giữ hai mắt. Nháy một mắt và nhắm giữ hai mắt mặc định tắt. Bạn có thể gán **Khóa màn hình** cho một hướng liếc hoặc nhắm giữ hai mắt. Mỗi cử chỉ có thể chọn giữ 1, 3 hoặc 5 giây, mặc định 3 giây. Giữ đủ thời gian liên tục trong chế độ điều khiển thật sẽ khóa màn hình macOS. Mỗi lần ngắt cử chỉ, bộ đếm bắt đầu lại. Iris Studio tạm dừng điều khiển sau khi gửi lệnh.
- Khi hiệu chuẩn bước cuối, nhắm cả hai mắt và giữ đến tiếng báo. Bước này thu mẫu khi cả hai mắt giảm độ mở so với bước trước.
- Nếu liếc nhẹ khó nhận, thử tăng **Độ nhạy** từ 100% lên 120%. Nếu cần nhận nhanh hơn, giảm **Giữ hướng** từ 400 ms xuống 300 ms rồi kiểm tra bằng mô phỏng. Để liếc xuống chuyển về video kế tiếp, gán cử chỉ đó cho phím mũi tên xuống hoặc cuộn xuống.
- **Lịch sử điều khiển** lưu tối đa 100 thao tác gần nhất, kèm hồ sơ, thời gian và chế độ thật hoặc mô phỏng. Hồ sơ, cấu hình, đặc trưng hình học và lịch sử được lưu trên máy trong `profiles/settings.json`.

Các thao tác mặc định khi điều khiển thật

| Cử chỉ | Kết quả khi bật điều khiển thật |
| --- | --- |
| Giữ liếc phải ít nhất 0,40 giây | Gửi phím mũi tên phải |
| Giữ liếc trái ít nhất 0,40 giây | Gửi phím mũi tên trái |
| Giữ liếc lên hoặc xuống ít nhất 0,40 giây | Cuộn lên hoặc xuống |
| Nhắm cả hai mắt trong 0,23–0,50 giây rồi mở | Bấm tại vị trí con trỏ hiện tại |
| Nhắm riêng một mắt trong 0,11–0,75 giây rồi mở | Chạy thao tác đã gán cho mắt đó |
| Giữ cả hai mắt nhắm liên tục 1 giây | Chạy thao tác nhắm giữ một lần, ngay khi vẫn đang nhắm |

Nhìn về giữa sau mỗi lệnh hướng để chuẩn bị cho lần tiếp theo. Để ngừng phát lệnh, nhấn **Tạm dừng** hoặc **Esc** khi giao diện đang được chọn. **Dừng camera** giải phóng webcam. Dùng **Ctrl+C** trong Terminal để thoát máy chủ.

## Giao diện và cửa sổ nổi

Bộ chọn **Sáng / Tối / Hệ thống** nằm ở góc trên bên phải. Trên bản desktop macOS, **Hệ thống** dùng hiệu ứng kính của macOS để làm mờ nội dung nằm ngay sau cửa sổ. Trong trình duyệt, chế độ này dùng ảnh nền mờ dự phòng khi lấy được hình nền desktop.

| Chế độ tối | Cửa sổ thu gọn trên macOS |
| --- | --- |
| ![Giao diện tối với bộ chọn Sáng, Tối và Hệ thống](docs/theme-dark.png) | ![Cửa sổ Iris Studio thu gọn với đôi mắt 3D và các nút điều khiển](docs/live-glass.png) |

Trong bản desktop, nhấn **Thu gọn** để giữ cửa sổ nhỏ nổi trên các ứng dụng khác và kéo bằng thanh tiêu đề. Nhấn **Mở rộng** để quay lại giao diện đầy đủ, chẳng hạn khi cần hiệu chuẩn. Nút **—** đưa cửa sổ xuống Dock. Nếu muốn ngừng điều khiển, nhấn **Tạm dừng** trước khi thu cửa sổ.

## Xử lý lỗi thường gặp

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| Webcam không mở | Cấp quyền **Camera** cho Terminal hoặc ứng dụng chạy Python. Nếu máy có nhiều camera, thử `python step6_hci.py --camera 1`. |
| Có lệnh trong **Lịch sử điều khiển** nhưng ứng dụng không phản hồi | Bật **Điều khiển thật**, nhấn **Tiếp tục**, kiểm tra quyền **Accessibility** trên macOS rồi chọn đúng cửa sổ cần điều khiển. |
| Không thấy kính mờ xuyên qua cửa sổ phía sau | Mở bản desktop trên macOS và chọn **Hệ thống**. Tùy chọn **Reduce Transparency** của macOS có thể làm giảm hiệu ứng. |
| Cổng 8765 đang được dùng | Thử `python step6_hci.py --port 8766` và mở [bảng điều khiển ở cổng 8766](http://127.0.0.1:8766/). |

Nếu thiếu `models/face_landmarker.task`, chạy từ thư mục dự án:

```bash
mkdir -p models
curl -fL -o models/face_landmarker.task https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
```

## Mã nguồn và kiểm thử

Webcam → MediaPipe nhận diện các điểm trên khuôn mặt → hiệu chuẩn và nhận dạng cử chỉ → hiển thị lệnh mô phỏng hoặc gửi lệnh qua PyAutoGUI.

| Thành phần | Vai trò |
| --- | --- |
| [eye_hci/](eye_hci/) | Đọc camera, hiệu chuẩn, nhận diện cử chỉ và gửi lệnh |
| [step6_hci.py](step6_hci.py) | Khởi chạy máy chủ cục bộ và giao diện |
| [web/](web/) | Bảng điều khiển và đôi mắt 3D bằng WebGL |
| [native/](native/) | Cửa sổ desktop và hiệu ứng kính trên macOS |
| [tests/](tests/) | Kiểm thử logic cử chỉ, cửa sổ và API cục bộ |

```bash
python -m unittest discover -s tests -v
```

Dự án nhận diện **hướng nhìn tương đối** theo các ngưỡng đã hiệu chuẩn. Độ chính xác phụ thuộc vào ánh sáng, vị trí camera và tư thế. Phiên bản hiện tại phát các lệnh theo cử chỉ và chưa ánh xạ ánh nhìn sang tọa độ màn hình. Xem thêm [báo cáo cải tiến và phạm vi kiểm chứng](BAO_CAO_CAI_TIEN.md).
