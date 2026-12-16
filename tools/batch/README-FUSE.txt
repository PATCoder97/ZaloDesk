ZALO PC 26.12.10 — TẮT ASAR INTEGRITY ĐỂ PATCH ASAR CHẠY ĐƯỢC
================================================================

## 1. Vì sao lần trước chết

Lỗi ông gặp:

    ASAR Integrity Violation: got a hash mismatch (0e8120dc... vs b1f084b9...)

Đây là check của chính Electron, không phải của Zalo. Cơ chế:

- Zalo.exe bật fuse `EnableEmbeddedAsarIntegrityValidation`
- Trong exe có nhúng một khối dữ liệu integrity gồm: hash của header app.asar
  + hash SHA-256 của từng block nội dung 4 MB
- Sửa app.asar (dù chỉ 30 byte, dù độ dài file không đổi) → hash block lệch
  → Electron in dòng trên rồi thoát ngay.

Tool cũ báo "ASAR INTEGRITY BLOB IN EXE: not found" là vì nó đi tìm một chuỗi
JSON dạng `"algorithm":"SHA256"` trong exe. Electron không lưu như vậy — nó lưu
trong **resource section của file PE**, dạng nhị phân, nên tìm bằng mắt/chuỗi
không thấy. Không phải exe không có, chỉ là tìm sai chỗ.

Và quan trọng: kể cả có tìm ra rồi ghi đè hash mới vào exe thì **vẫn hỏng chữ ký
Authenticode** — vì đã sửa nội dung exe. Nên đường đó không lợi gì hơn.

## 2. Cách làm bây giờ: tắt fuse (2 byte, không cần node)

Fuse của Electron là một dãy ký tự `0`/`1` nằm trong exe, mỗi ký tự là một công
tắc. Tắt công tắc integrity = Electron bỏ hẳn bước so hash → asar đã patch chạy
bình thường, không cần tính lại hash gì cả.

Tool mới làm đúng 2 việc, sửa **2 byte**, độ dài file không đổi:

    EnableEmbeddedAsarIntegrityValidation : on  ->  off
    EnableNodeCliInspectArguments         : off ->  on   (để debug cả main process)

Sau đó nó đọc lại exe, in ra wire trước/sau để ông tự thấy nó đổi đúng.
Không cần node, không cần mạng, không cần npx.

## 3. Chạy

Trong thư mục chứa 4 file này (đường dẫn Zalo đã điền sẵn trong .bat):

    1-SCAN.bat        chỉ đọc, không ghi 1 byte — chạy cái này trước
    2-FLIP-FUSE.bat   flip fuse thật (tự backup Zalo.exe -> Zalo.exe.orig)
    3-RESTORE-EXE.bat trả exe về nguyên bản nếu có gì không ổn
    4-START-DEBUG.bat mở Zalo kèm cổng debug 8315 và kiểm tra luôn

Hoặc gõ tay:

    python ZaloFuse.py scan  -Dir "F:\Zalo\Zalo\Zalo-26.12.10\resources"
    python ZaloFuse.py apply -Dir "F:\Zalo\Zalo\Zalo-26.12.10\resources"
    python ZaloFuse.py restore -Dir "F:\Zalo\Zalo\Zalo-26.12.10\resources"

Trước khi chạy 2-FLIP-FUSE.bat: **thoát hẳn Zalo** (icon dưới khay → Quit).
Zalo đang chạy là file bị khoá, ghi sẽ báo lỗi.

## 4. Sau khi flip

    "F:\Zalo\Zalo\Zalo-26.12.10\Zalo.exe" --remote-debugging-port=8315

rồi:

    curl.exe -s http://127.0.0.1:8315/json/version

Ra JSON có `"Browser": "Chrome/..."` là được. Tiếp theo:

- Chrome → chrome://inspect → Configure → thêm `127.0.0.1:8315`
  → thấy các target renderer, bấm inspect là soi được DOM/CSS thật.
- Muốn debug main process (nơi có debug-guard, BrowserWindow, patch asar):
  thêm `--inspect=9229` vào dòng lệnh, rồi mở `chrome://inspect` — target
  "Node" sẽ hiện ra, vì fuse `EnableNodeCliInspectArguments` đã bật.

Có DevTools rồi thì mấy việc như "làm mờ preview tin nhắn" không phải đoán
selector nữa: chuột phải → Inspect → thấy đúng class đang dùng.

## 5. Những gì đánh đổi (nói thẳng)

- **Chữ ký Authenticode của Zalo.exe hỏng.** Không có cách nào tránh: mọi thay
  đổi trên exe đều làm hỏng chữ ký. Windows SmartScreen có thể kêu lần đầu.
- **ZaloAttest.exe** sẽ thấy file không còn chữ ký hợp lệ → báo `untrusted`.
  Đọc code trong main-dist/main.js thì kết quả attestation chỉ được ghi log và
  lưu lại (`recordTrust`, `hub.trust`), không phải điều kiện để app khởi động.
  Trạng thái nặng hơn (`COMPROMISED`) là khi chính daemon đó tự phát hiện bị
  can thiệp / exit code 86 — trường hợp đó nó ghi `compromised` và không khởi
  động lại daemon nữa, nhưng app vẫn chạy.
- Nên test bằng **tài khoản phụ** trước. Server có thể dùng thông tin attestation
  cho mục đích riêng của nó; tôi không thấy trong code phía client chỗ nào chặn
  đăng nhập, nhưng tôi không đọc được phía server.
- Zalo update sẽ ghi đè cả `app.asar` và `Zalo.exe` → chạy lại 2-FLIP-FUSE.bat
  (và patch asar lại). Muốn chặn: rename `ZaloUpdater.exe` (máy ông không có
  file này trong resources, updater nằm chỗ khác — kiểm tra thư mục cài).

## 6. Bảng lỗi

| Hiện tượng | Nghĩa | Xử lý |
|---|---|---|
| `Khong tim thay fuse wire` | Exe không phải Electron có fuse, hoặc bị pack lại | Gửi tôi output của 1-SCAN.bat |
| `Khong ghi duoc Zalo.exe` | Zalo còn chạy | Quit hẳn Zalo (khay hệ thống) |
| Vẫn `ASAR Integrity Violation` sau khi flip | Exe có bản sao thứ hai, hoặc Zalo tự kiểm tra riêng | Gửi tôi output 1-SCAN.bat, chỉnh tiếp |
| Zalo mở nhưng trắng trang | Asar patch hỏng (không phải integrity) | 3-RESTORE-EXE.bat + patch lại asar |
| Cổng 8315 không lên | Guard chưa patch hoặc thiếu switch | Chạy 1-SCAN.bat xem dòng `ASAR PATCH STATE` |

## 7. Đã test / chưa test

Đã test (trên máy build):
- Parse + flip + verify + idempotent + restore trên exe giả lập đúng định dạng
  fuse wire (sentinel + version + count + wire). Restore trả lại file
  byte-identical (so md5).
- Đọc fuse wire thật của máy ông qua output 1-SCAN.bat ông gửi: wire `010011011`
  khớp đúng 8/8 fuse known → parser chạy đúng trên exe thật của ông.

Chưa test:
- Chưa chạy được trên Windows thật (máy build không có Windows/Zalo), nên bước
  "flip xong Zalo có mở không" ông là người xác nhận.
- Chưa biết server Zalo có phản ứng gì với attestation untrusted.

Nếu sau khi flip mà Zalo vẫn thoát, gửi tôi nguyên khối output của 1-SCAN.bat
(dòng FUSE WIRE + FUSE STATES) — tôi chỉnh theo đúng dữ liệu máy ông.
