# Semantic CLI: luồng chạy lần đầu và kiểm thử QA

[English](../06a-semantic-cli.md) | Tiếng Việt

Để dùng `python -m akaine_cli`, hãy build APK QA với cờ `--with-cli --debuggable` ([Chương 6](06-build-android-client.md)). Lệnh `adb shell run-as` yêu cầu `android:debuggable="true"` trên điện thoại và emulator chưa root. Nếu bạn build APK bằng `--package` tùy chỉnh thay cho mặc định `akai.arc.lmao`, truyền thêm `--package <your.package.id>` ngay sau `--serial $serial`.

Bridge 7.3.1 xuất các thao tác UI native dưới dạng context token ngắn hạn thay vì bấm tọa độ mù. Luôn đọc trạng thái trước khi kích hoạt—mỗi token chỉ có hiệu lực cho đúng scene hiện tại, đúng UI object và đúng callback đã đăng ký.

```powershell
& $python -m akaine_cli --serial $serial ui list
& $python -m akaine_cli --serial $serial ui activate <token-from-ui-list>
```

## Thiết lập lần đầu và các bước hướng dẫn

| Trạng thái native | Thao tác CLI | Dấu hiệu xác nhận |
|---|---|---|
| Màn Welcome | Token `onboarding_setup` | Hộp thoại Offset Setup mở lên |
| Offset Setup | Token `onboarding_cancel` | Cảnh báo chưa hoàn tất cân chỉnh xuất hiện |
| Cảnh báo chưa hoàn tất | Token `onboarding_skip` | Đóng hộp thoại cân chỉnh; giữ mở Settings |
| Settings | `settings close` | Đóng Settings qua callback Done native |
| Hướng dẫn nút Music (Main Menu) | Token `main_hint_continue` | Xong một bước guide native |
| Hướng dẫn thông báo | Token `notification_hint_continue` | Đóng guide và Android hiện hộp thoại xin quyền thông báo |
| Hướng dẫn Pack/category | Token `pack_hint_continue` | Xong một bước guide ở Pack Select |
| Hướng dẫn Partner | Token `partner_hint_continue` | Xong một bước guide chọn nhân vật |

Luôn gọi lại `ui list` sau từng bước. Bước thông báo chỉ kích hoạt hộp thoại xin quyền của Android; bấm cho phép hay từ chối trên OS là thao tác riêng. Các guide chưa nhận diện sẽ chủ động bị chặn.

Đường hủy Offset Setup yêu cầu phiên cân chỉnh chưa xong và chưa ghi mẫu nào, giữ nguyên giá trị offset hiện tại. Lưu ý game có thể đánh dấu cờ first-run ngay lúc dựng hộp thoại, nên tắt nóng app giữa chừng có thể tiêu mất fixture trước khi bạn kịp test callback.

## Kiểm tra hoặc đi từng bước guide

```powershell
& $python -m akaine_cli --serial $serial guide status
& $python -m akaine_cli --serial $serial guide next
```

`guide status` trả về `action`, `wait`, `blocked` hoặc `none` kèm đúng một thao tác native hợp lệ. `guide next` kiểm tra lại ngữ cảnh rồi thực thi tối đa một callback đã biết, trả về trạng thái còn lại cùng trường `performed`—lệnh không bao giờ tự lặp qua nhiều bước liên tiếp.

Trên 7.3.1, `ui.overlays` phủ 4 loại overlay (`progression_guide`, `note_speed_setup`, `category_tutorial`, `partner_tutorial`), trả đầy đủ số bước, độ sẵn sàng, chủ sở hữu và cờ listener nuốt input. Các listener ẩn đang chặn chạm vẫn sẽ khóa hành động nền.

Khi hộp thoại Advanced Tutorial xuất hiện, `advanced_guide` báo bài đang chọn, quyền Skip và độ ưu tiên. Cờ `may_continue_play` cho biết việc bỏ qua tutorial hoặc xác nhận Note Speed có tự đi tiếp luồng Play đang chờ hay không. `guide next` không tự bấm Play mới, không tự đồng ý tải bài, không tự đồng ý điều khoản và không tự bấm hộp thoại quyền Android (`effect="requests_android_notification_permission"` chỉ yêu cầu hệ điều hành hiện popup).

Nếu gợi ý Pack Select chồng lên Advanced Tutorial, bridge báo `pack_hint_priority_unproven` và giữ trạng thái chặn thay vì đoán độ ưu tiên lớp. Mọi modal lạ hoặc xung đột đều bị chặn an toàn.

## Bấm Play lần đầu, tải bài và Note Speed

Chọn bài và độ khó trước rồi gọi Play:

```powershell
& $python -m akaine_cli --serial $serial song select <song-id>
& $python -m akaine_cli --serial $serial song difficulty ftr
& $python -m akaine_cli --serial $serial song play <song-id>
```

Trên máy cài mới, bấm Play sẽ dừng ở popup Note Speed lần đầu (`NOTE_SPEED_SETUP_REQUIRED`, `ui.overlays` có `note_speed_setup`). Kiểm tra đúng bài rồi xác nhận tốc độ hiện tại:

```powershell
& $python -m akaine_cli --serial $serial ui list
& $python -m akaine_cli --serial $serial song confirm-speed <song-id>
```

`song confirm-speed` gọi đúng callback Set native (`play_set_speed`) mà không đổi giá trị tốc độ đang hiện, đánh dấu hoàn tất thiết lập lần đầu và chạy tiếp luồng Play đang chờ (có thể vào gameplay, popup tải bài hoặc tutorial). Luôn kiểm tra trạng thái trả về trước bước kế tiếp.

Với popup tải bài native, dùng `song confirm-download <song-id>`. Với popup Advanced Tutorial, dùng `song skip-advanced-guide <song-id>`. Các lệnh gameplay (`pause`, `resume`, `retry`, `quit`) không bao giờ tự đánh nốt hay tạo điểm. Trên 7.3.1 bạn cũng có thể xem và đổi title, BGM, scenery qua `customize status`, `customize list --all`, `customize tab <tab>` và `customize select <id>`.

## Xử lý an toàn khi bị timeout

Timeout nghĩa là kết quả chưa xác định—đừng tự lặp lại `play` hay `confirm-speed`. Gọi mới `status` / `ui list` và chụp màn hình (`screenshot --output ...`) trước. Nhiều popup chồng nhau sẽ bị chặn, còn token cũ luôn cần gọi `ui list` mới.

## Báo lỗi đăng nhập native

`account status` chỉ trả mã `error_code` và `error_text` nằm trong allowlist công khai cố định; nhãn lạ trả `unrecognized` mà không cào nội dung tùy ý, và các ô mật khẩu không bao giờ bị đọc ngược.

`ACCOUNT_LOGIN_FAILED` chỉ kích hoạt khi form login tắt nút gửi sau khi dispatch rồi bật lại kèm một lỗi đã nhận diện—banner lỗi cũ không thể đánh nhầm lượt gửi mới. Khi đó phản hồi đặt rõ `outcome_unknown=false` và `automatic_retry=false`.
