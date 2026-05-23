# video_template_gpt5-5

Command cheat sheet cho repo tạo video slide 9:16 bằng HTML/CSS/JS thuần.

## Cài đặt

Chạy nhanh một lệnh để tự tạo `.venv`, cài dependencies, cài Playwright Chromium rồi mở Web UI:

macOS / Linux:

```bash
./setup_and_run.sh
```

Windows:

```bat
setup_and_run.bat
```

Hoặc cài thủ công:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

Project sẽ nằm ở `slide/ten-du-an`.

## Nơi lưu project và output

Trong Avrothix Studio, bấm **Chọn** ở khung **Nơi lưu project** để đổi thư mục lưu trữ trên máy. Mỗi video là một folder riêng trong thư mục đó:

```text
thu-muc-luu-tru/
  ten-du-an/
    script-90s.txt
    app.js
    index.html
    style.css
    input_audio/
    output/
      final_video.mp4
```

Nếu chưa chọn thư mục riêng, app dùng mặc định `slide/` trong repo hiện tại. Nút **Mặc định** sẽ đưa app về thư mục này.

## Desktop App Mac/Windows

Dashboard render đã được bọc bằng Electron để chạy như app desktop. Workflow render vẫn giữ nguyên: Electron chỉ mở cửa sổ app, tự khởi động `web_server.py`, rồi server Python tiếp tục gọi `render_elevenlabs.py`, `render_edgetts.py`, `generate_tts.py`, `split_voiceover.py`, `auto_render.py`.

Chạy desktop khi phát triển:

```bash
npm install
npm run desktop
```

Build app theo nền tảng đang dùng:

```bash
npm run dist:mac
npm run dist:win
```

> Để đóng gói thương mại, build Mac trên máy Mac và build Windows trên máy Windows. Máy build cần Python 3, dependencies trong `requirements.txt`, Playwright Chromium và ffmpeg giống workflow render hiện tại.

## Web UI để preview và render

Chạy local server:

```bash
python3 web_server.py
```

Nếu chưa cài môi trường, dùng:

```bash
./setup_and_run.sh
```

Trên Windows, dùng:

```bat
setup_and_run.bat
```

Sau đó mở:

- Dashboard kiêm bộ máy render: `http://localhost:8765`
- Preview slide thuần: `http://localhost:8765/slide/ten-du-an/`

Trên dashboard, chọn project trong dropdown rồi render:

- **Brand Kit:** nhập handle/tên brand và upload logo của khách hàng. Preview và render mới sẽ thay logo/handle trong video bằng brand đó, không cần sửa kịch bản thoại.
- **ElevenLabs:** chọn file audio đầy đủ (`mp3`, `wav`, `m4a`, `aac`, `ogg`) rồi bấm render. Server sẽ upload vào `slide/ten-du-an/input_audio/`, chạy `render_elevenlabs.py`, tách audio và xuất `output/final_video.mp4`.
- **Edge TTS:** chọn voice, speed, tuỳ chọn `Tạo lại audio cache`, rồi bấm render. Server sẽ chạy `render_edgetts.py`.
- **LucyLab:** lưu API key trong app, thêm một hoặc nhiều Voice ID, chọn voice rồi render. Server gọi JSON-RPC chính thức của LucyLab (`ttsLongText` -> `getExportStatus`), tải audio về từng slide giống workflow Edge TTS rồi xuất `output/final_video.mp4`.
- **Refresh danh sách:** tải lại dashboard để thấy slide mới vừa được agent tạo.
- **Xoá output:** xoá `slide/ten-du-an/output/` sau khi xác nhận popup, dùng khi muốn render lại sạch.

> `slide/ten-du-an/index.html` không cần nhúng thêm script render nào; giữ file slide sạch để agent dựng xong là preview được ngay. Link **Xem slide** và **Mở video** trên dashboard sẽ mở tab mới.

## 1. Render tự động với ElevenLabs (Khuyên dùng)

Script gộp sẽ tự động tăng tốc độ audio gốc, chia nhỏ để khớp với slide, rồi xuất thẳng ra video `final_video.mp4` cuối cùng.

```bash
# Chạy mặc định (tốc độ audio 1.1x)
python3 render_elevenlabs.py slide/ten-du-an /path/to/elevenlabs.mp3

# Hoặc tuỳ chỉnh tốc độ qua tham số --speed
python3 render_elevenlabs.py slide/ten-du-an /path/to/elevenlabs.mp3 --speed 1.15
```

## 2. Render tự động với Edge TTS (Draft)

Script gộp sẽ tự sinh AI voiceover bằng Edge TTS theo tốc độ được chỉ định, sau đó render thành video `final_video.mp4`.

```bash
# Chạy mặc định (tốc độ audio 1.1x)
python3 render_edgetts.py slide/ten-du-an

# Hoặc tuỳ chỉnh tốc độ
python3 render_edgetts.py slide/ten-du-an --speed 1.2

# Thêm --force nếu bạn vừa sửa kịch bản và muốn bắt buộc sinh lại audio mới
python3 render_edgetts.py slide/ten-du-an --speed 1.1 --force
```

> **⚠️ LƯU Ý VỀ GHI ĐÈ AUDIO CACHE:**
> - Nếu chạy **Edge TTS trước ➔ ElevenLabs sau**: Các file sẽ tự động được ghi đè an toàn.
> - Nếu chạy **ElevenLabs trước ➔ Edge TTS sau**: Bắt buộc phải thêm cờ `--force` cho lệnh `render_edgetts.py`. Nếu không có cờ này, script Edge sẽ tái sử dụng nhầm các file âm thanh cũ của ElevenLabs đã sinh ra trước đó thay vì tải audio mới.

## 3. Render tự động với LucyLab

LucyLab được cấu hình trong app desktop/web UI. Key được lưu ở config local của app, không ghi vào source code. Có thể thêm nhiều Voice ID để đổi giọng đọc theo từng project. Connector dùng endpoint chính thức `https://api.lucylab.io/json-rpc`.

```bash
LUCYLAB_API_KEY="..." python3 render_lucylab.py slide/ten-du-an --voice-id "VOICE_ID" --speed 1.1

# Thêm --force nếu vừa đổi script hoặc muốn bỏ cache audio cũ
LUCYLAB_API_KEY="..." python3 render_lucylab.py slide/ten-du-an --voice-id "VOICE_ID" --speed 1.15 --force
```

## Validate slide-only

Chạy sau khi chỉnh `script-90s.txt`, `app.js`, `index.html`, `style.css`:

```bash
python3 validate_slide.py slide/ten-du-an
```

Lệnh này không tạo TTS và không render video.

## Tạo Edge TTS draft

```bash
python3 generate_tts.py slide/ten-du-an
```

Nếu muốn tạo lại từ đầu:

```bash
python3 generate_tts.py slide/ten-du-an --force
```

## Render video

```bash
python3 auto_render.py slide/ten-du-an
```

Output: `slide/ten-du-an/output/final_video.mp4`

## Dùng ElevenLabs production

```bash
python3 split_voiceover.py slide/ten-du-an /path/to/elevenlabs.mp3
python3 auto_render.py slide/ten-du-an
```

## Chuyển MOV sang MP4

```bash
ffmpeg -i slide/ten-du-an/a.mov -c:v libx264 -crf 23 -preset medium -c:a aac -b:a 128k -movflags +faststart slide/ten-du-an/demo.mp4 -y
```

## Lấy nội dung thread X

```bash
bird thread "https://x.com/user/status/id"
```
