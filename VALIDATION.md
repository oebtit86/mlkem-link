# Kiểm chứng hệ thống

## Môi trường và phương pháp

Kết quả gần nhất được ghi nhận ngày 23/11/2026 trên Windows x64. Mã C host được build bằng GCC/MinGW-w64; firmware được cross-compile cho Cortex-M4 bằng GCC 11.2.0. Vector kỳ vọng lấy từ bộ NIST ACVP đã ghim tại `tests/acvp/`, không được sinh bởi implementation đang kiểm tra.

| Kiểm tra | Kết quả | Phạm vi |
|---|---|---|
| KeyGen / Encaps / Decaps NIST | 25/25, 25/25, 10/10 PASS | DLL PC |
| Kiểm tra khóa NIST | 20/20 PASS | DLL PC |
| Bộ kiểm thử app | 11/11 PASS | TCP loopback, UART giả lập |
| Bộ kiểm thử firmware | 9/9 PASS | Handler C chạy trên PC |
| Encaps / kiểm tra ek qua handler C | 25/25, 10/10 PASS | Nằm trong bộ firmware |
| Probe qua handler C | 8/8 pipeline ngẫu nhiên PASS | UART giả, KeyGen/Decaps PC |
| Build F411 và F405 | PASS | Cross-compile, chưa chạy MCU |

Thử nghiệm âm gồm sửa tag AES-GCM, sửa khóa chung, sai session, JSON trùng trường, Base64 lỗi, cắt gói, vượt giới hạn, timeout và phục hồi. Kết quả được kiểm tra bằng giá trị đầu ra, không chỉ bằng chuỗi thông báo PASS từ backend.

## Bộ nhớ firmware

| Đại lượng | F411 / F405 |
|---|---|
| Text/rodata | 11076 byte |
| Data | 0 byte |
| BSS | 41268 byte |
| Arena cấp phát | 32768 byte |
| Arena peak trong test host | 15904 byte |
| Stack dự trù | 16384 byte; chưa đo trên MCU |

Arena backend PC dùng cho toàn bộ KeyGen/Encaps/Decaps có peak 19232 byte; đây là cấu hình khác arena firmware Encaps. Không so sánh hai giá trị như số đo stack hoặc tốc độ phần cứng.

## Dữ liệu kết quả

- [Kết quả NIST ACVP host](results/host/acvp.json).
- [Kết quả kiểm thử firmware host](results/host/firmware.json).
- [Tóm tắt build Cortex-M4](results/host/cortex_m4_build.json).

Log đầy đủ được sinh cục bộ trong `build_artifacts/`; không commit file nhị phân hoặc đường dẫn môi trường máy phát triển. Các lệnh tái lập tại thư mục gốc:

```powershell
python tests\host\verify_acvp.py
python apps\thai_bridge\test_bridge.py
python firmware\stm32_bridge\test_firmware.py
python firmware\stm32_bridge\build.py --board all
```

## Giới hạn kiểm chứng

Chưa nạp/chạy STM32 thật, chưa đo UART vật lý hoặc stack MCU, chưa tích hợp FPGA và chưa thử hai PC qua Internet. Test host không thực thi startup/thanh ghi MCU. Build thành công chỉ xác nhận việc biên dịch/liên kết. Kết quả không được xem là chứng nhận FIPS cho toàn bộ ứng dụng hoặc giao thức.
