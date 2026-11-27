# Firmware Encaps STM32F411/F405

Firmware C bare-metal thực hiện ML-KEM-768 Encaps theo yêu cầu UART từ ứng dụng PC. Mã nguồn dùng chung cho F411 và F405, với profile build riêng. Thuật toán được tích hợp từ mlkem-native v2.0.0 portable C; lớp UART, parser JSON/Base64, startup và cấu hình bộ nhớ thuộc phần triển khai của dự án.

## Thiết kế

```text
USART2 -> ghep dong JSON -> kiem tra ek/m -> Encaps -> ct/ss -> JSON -> USART2
```

Đầu vào gồm ek 1184 byte, m 32 byte và session 32 ký tự hex. Đầu ra gồm ct 1088 byte, ss 32 byte và session tương ứng. Backend kiểm tra khóa công khai trước khi thực hiện Encaps. Vùng nhớ tạm được xóa sau mỗi yêu cầu.

F411 không có RNG phần cứng; F405 có RNG nhưng chưa được sử dụng trong cấu hình hiện tại. Cả hai profile nhận m mới từ `os.urandom` trên PC. Thiếu m bị từ chối bằng `ENTROPY_REQUIRED`. Seed cố định chỉ được dùng trong kiểm thử vector NIST.

## Cấu hình phần cứng

| Thông số | F411 | F405 |
|---|---|---|
| Profile | `f411` | `f405` |
| Clock | HSI 16 MHz | HSI 16 MHz |
| UART | USART2, PA2 TX / PA3 RX | USART2, PA2 TX / PA3 RX |
| Định dạng | 115200, 8N1, không flow control | Như F411 |
| Bộ nhớ linker | 256 KiB Flash, 128 KiB SRAM | 256 KiB Flash, 128 KiB SRAM |
| Arena / stack dự trù | 32 KiB / 16 KiB | 32 KiB / 16 KiB |

HSI không phụ thuộc tần số thạch anh ngoài trên board. Firmware chưa tối ưu xung nhịp. Vùng CCM bổ sung của F405 không được sử dụng. Trường board trong phản hồi `pong` là nhãn build, không phải nhận dạng silicon tự động.

### Kết nối UART và SWD

| Thiết bị ngoài | Chân STM32 |
|---|---|
| USB–UART TXD | PA3 / RX |
| USB–UART RXD | PA2 / TX |
| USB–UART GND | GND |
| ST-LINK SWDIO | PA13 |
| ST-LINK SWCLK | PA14 |
| ST-LINK GND | GND |
| ST-LINK NRST, nếu có | NRST |

UART sử dụng mức logic 3,3 V và chung GND. Khi board được cấp nguồn qua USB, VCC nguồn ra của adapter UART không nối vào board. Chân VTref/VAPP đầu vào tham chiếu của ST-LINK được nối theo tài liệu bộ nạp; chân này khác chân cấp nguồn ra trên một số bản clone. BOOT0 bằng 0 khi chạy chương trình trong Flash. Firmware chưa có USB CDC; COM dữ liệu đến từ adapter USB–UART. Vị trí chân F405 phụ thuộc board, kết nối dựa trên nhãn PA2/PA3.

## Build và nạp

Compiler: Arm GNU GCC hỗ trợ Cortex-M4. Các lệnh thực thi tại thư mục gốc repository:

```powershell
python firmware\stm32_bridge\build.py --board all
```

Compiler được chọn qua `--compiler`, biến `ARM_GCC` hoặc PATH. Cờ build: `-mcpu=cortex-m4 -mthumb -mfloat-abi=soft -Os`. Không sử dụng HAL, RTOS hoặc heap.

Sản phẩm build nằm tại `build_artifacts/stm32_bridge/f411/` và `f405/`: `mlkem_bridge.hex`, `.bin`, `.elf`, `.map`, log, metadata và báo cáo stack từng hàm `.su`. Các file này không thuộc source Git.

Quy trình nạp bằng STM32CubeProgrammer:

1. Kết nối ST-LINK qua SWD và kiểm tra mã chip nhận được.
2. Chọn file HEX của đúng profile. Địa chỉ Flash đã có trong HEX, bắt đầu tại `0x08000000`.
3. Download với Verify, sau đó Run hoặc reset board với BOOT0 = 0.

Nạp firmware thay chương trình trong vùng Flash tương ứng. Không cần thay đổi option bytes hoặc khóa đọc cho cấu hình này.

## Giao tiếp và kiểm thử thiết bị

Lệnh `ping` trả thông tin profile/clock/arena. Lệnh `encaps_request` thực hiện Encaps. Firmware không phát banner hoặc log debug trên UART dữ liệu. Đặc tả đầy đủ tại [PROTOCOL.md](../../apps/thai_bridge/PROTOCOL.md).

```powershell
python firmware\stm32_bridge\probe.py --list
python firmware\stm32_bridge\probe.py --port COMx
python firmware\stm32_bridge\probe.py --port COMx --self-test --pipeline
```

`COMx` là cổng adapter nối STM32. `--self-test` đối chiếu đủ ct và ss của 25 vector NIST. `--pipeline` thực hiện 8 lượt KeyGen PC → Encaps UART → Decaps PC với đầu vào mới; chế độ này cần DLL host được tạo bởi `tests/host/verify_acvp.py`.

Tiêu chí đạt dự kiến trên thiết bị: `UART PING PASS`, `ACVP Encaps 25/25 PASS` và `PIPELINE ... 8/8 PASS`. Đây là tiêu chí kiểm thử, chưa phải kết quả đo trên MCU.

Mỗi yêu cầu phải chờ phản hồi trước khi gửi tiếp. Gói UART giới hạn 4096 byte gồm LF. Lỗi UART, tràn buffer hoặc khoảng cách giữa hai byte vượt 500 ms làm bỏ dòng đến LF. Khi mất nửa gói, reset khôi phục trạng thái nhận.

Probe ghi báo cáo có thời điểm UTC, thông tin cổng và số lượt đạt trong `build_artifacts/stm32_bridge/`. Lượt lỗi không tạo báo cáo PASS mới. Cổng giả lập cũng có thể trả lời nên báo cáo giao thức không tự chứng minh phần cứng vật lý.

Sau khi xác nhận UART, app chạy ở chế độ **STM32 qua UART** và demo peer cung cấp KeyGen/Decaps trên PC:

```powershell
python apps\thai_bridge\app.py
python apps\thai_bridge\demo_peer.py --host 127.0.0.1 --port 8765 --text "Thu nghiem STM32"
```

Hai lệnh chạy ở hai terminal riêng, app mở server trước khi peer kết nối.

## Kiểm chứng trên PC

```powershell
python tests\host\verify_acvp.py
python firmware\stm32_bridge\test_firmware.py
```

Test host biên dịch cùng handler C và backend bằng GCC trên PC, kiểm tra vector NIST, parser, tràn buffer, timeout/phục hồi, pipeline và từ chối dữ liệu sai. Các test không mô phỏng thanh ghi/startup hay tốc độ CPU STM32. Kết quả và số liệu bộ nhớ được tổng hợp trong [VALIDATION.md](../../VALIDATION.md).

## Cấu trúc source

| File | Chức năng |
|---|---|
| `main.c` | Clock, UART, vòng nhận/gửi |
| `bridge.c`, `bridge.h` | JSON/Base64, framing, ping và Encaps |
| `kem_backend.c`, `stm32_mlkem_config.h` | Tích hợp mlkem-native và cấu hình MCU |
| `arena.c` | Bộ nhớ tạm và xóa dữ liệu |
| `startup.c`, `stm32.ld` | Vector, khởi tạo và bố trí bộ nhớ |
| `build.py`, `test_firmware.py`, `probe.py` | Build, test host và test qua UART |

Tài liệu tham chiếu: [ST F411](https://www.st.com/resource/en/datasheet/stm32f411ce.pdf), [ST F405](https://www.st.com/resource/en/datasheet/stm32f405rg.pdf), [CMSIS F411](https://github.com/STMicroelectronics/cmsis-device-f4/blob/master/Include/stm32f411xe.h), [CMSIS F405](https://github.com/STMicroelectronics/cmsis-device-f4/blob/master/Include/stm32f405xx.h).
