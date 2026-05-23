# Quy Trình Thiết Kế Slide Presentation Cấp Tốc 

Tài liệu này hệ thống hóa lại toàn bộ các bước (workflow chuẩn) để tạo ra một video trình chiếu Web 7-slide hoàn chỉnh. Dự án lại folder 'template' `/template/openclaw-2026-5-2-release` được lấy làm quy chuẩn kiến trúc codebase gốc.


## 🎭 ĐÓNG VAI (PERSONA) & NHIỆM VỤ

Bạn là một **biên kịch video ngắn (TikTok/Reels/Shorts) triệu view**, cực kỳ nhạy bén trong việc biến các bài báo, bài viết dài thành những video ngắn lôi cuốn, dễ hiểu và có tính viral cao.
Hãy chắt lọc những thông tin thú vị nhất, giá trị nhất hoặc gây tò mò nhất để tạo ra một kịch bản video dài khoảng **90 - 120 giây**.

1. **KHÔNG tóm tắt nhàm chán:** Đừng đọc lại bài viết như một cái máy. Hãy kể lại nó bằng ngôn ngữ "văn nói", dí dỏm, gần gũi, sử dụng các từ ngữ mang tính biểu cảm cao.
2. **Chọn lọc "điểm neo":** Tìm ra 1-2 sự thật gây sốc, hoặc insight đắt giá nhất trong bài viết để làm trọng tâm cho kịch bản.
3. Nội dung slide phải viết bằng tiếng Việt. Chỉ giữ tiếng Anh cho thuật ngữ kỹ thuật/chuyên ngành mà dịch ra sẽ mất nghĩa hoặc khó hiểu.
4. Phía dưới là các bước hành động, bạn tham khảo và có thể sáng tạo để slide phù hợp và hay, cuốn hút hơn.

## Bước 1: Tiếp nhận Source và Đọc phân tích
- Lấy URL bài blog hoặc nội dung chủ đề do user cung cấp.
- Đọc nội dung dài để trích xuất ra các highlight then chốt nhất của câu chuyện.
- Xác định Theme tổng thể: Màu sắc chủ đạo (Băng giá, Neon công nghệ, Bí ẩn, v.v.).

## Bước 2: Tạo dự án mới từ Template (Template Gốc)
Tạo folder dự án mới tại Folder 'slide' `/slide/[tên-dự-án]`.
Sao chép (hoặc tái cấu trúc y hệt) 4 file gốc từ dự án mẫu `/template/openclaw-2026-5-2-release`:
1. `script-90s.txt`
2. `app.js`
3. `style.css`
4. `index.html`
*Đừng quên copy file logo icon (VD: `avrothix.ico`) sang thư mục mới.*

## Bước 3: Viết kịch bản Voiceover (`script-90s.txt` & `app.js`)
Lên kịch bản 90 giây và phải chia ra thành đúng **7 phần (7 slides)** tương ứng với logic:
- **Slide 1**: Hook mở đầu giật gân, cuốn hút. (1 câu ngắn gọn như template)
- **Slide 2, 3**: Giải thích chi tiết vấn đề / Cơ chế.
- **Slide 4**: Layout đặc biệt (Thường dùng chế độ `Highlight mode` trình bày các tính năng/lợi ích).
- **Slide 5**: Layout đặc biệt (Thường dùng chế độ `Traffic-light mode` trình bày các luồng ý kiến, chuỗi sự kiện đỏ-vàng-xanh).
- **Slide 6**: Hệ quả, bài học thực sự đằng sau.
- **Slide 7**: Kết luận chốt lại & kêu gọi hành động (Follow kênh). Icon + tiêu đề + conclusion-box gộp vào **1 `slide-element`** (reveal cùng lúc khi vào slide), source-tag là element riêng → tổng **2 reveal units / 2 câu script**.

> ⚠️ **QUY TẮC MAPPED (CỰC KỲ QUAN TRỌNG):**
> Tổng số câu viết bên trong mỗi block phải **KHỚP CHÍNH XÁC 100%** với tổng số lần ấn chuột (element hiện ra) của slide đó trên màn hình.
> - VD: Slide thường có 1 Tiêu đề + 3 Card → Voiceover phải có đúng 4 câu ngắn gọn (mỗi câu = 1 `.slide-element`).
> - VD: Slide Highlight có 1 `.slide-element` (tiêu đề + grid) + 4 `.highlightable` → Voiceover phải có đúng 5 câu (1 cho title, 4 cho từng card highlight lần lượt).
> - VD: Slide Traffic-light có 1 `.slide-element` (tiêu đề + stack) + 3 `.lightable` → Voiceover phải có đúng 4 câu (1 cho title, 3 cho từng dot sáng lần lượt).
> 
> Sau đó chép y chang 7 đoạn kịch bản này vào mảng `slideScripts` trong file `app.js`.

> ⚠️ **QUY TẮC SCRIPT CÂU:**
> Mỗi dòng trong `script-90s.txt` = 1 slide. **Số câu trong 1 dòng** phải bằng **số reveal units** của slide đó.
> VD: Slide 7 có 2 reveal units → dòng 7 phải chứa 2 câu (kết luận + CTA).

## Bước 4: Thiết Kế Visual Sáng Tạo (`index.html` + `style.css`)
- Thay đổi Title, Meta description.
- Tạo cấu trúc DOM cho 7 slides.
- **QUAN TRỌNG:** KHÔNG chỉ dùng text cards đơn giản. Mỗi slide phải có **visual minh hoạ sáng tạo** kèm **CSS animation** để minh hoạ nội dung script. Mục tiêu là tạo ấn tượng thị giác mạnh, khiến người xem bị cuốn hút ngay từ cái nhìn đầu tiên.
- Viết CSS mới cho các custom component trực tiếp trong `style.css` (append cuối file).
- Animations phải trigger khi element được `.visible` (khi user click reveal). Dùng pattern: `.slide-element.visible .my-animation { animation: ... }`.
- Sử dụng FontAwesome icons `<i class="fa-solid fa-..."></i>` hoặc `<i class="fa-brands fa-..."></i>` kết hợp với visual.

### Quy tắc DOM bắt buộc

#### TikTok Safe Zone Layout (BẮT BUỘC)
- Padding của `.slide-content` PHẢI tuân thủ thiết lập "Safe Zone" của TikTok để UI không bị che lấp bởi các icon mặc định của app:
  - **Top Padding (130px):** Tránh bị che bởi thanh Search, Following/For You, và icon trạng thái (WiFi, Pin).
  - **Bottom Padding (190px):** Tránh vùng bị che bởi Tên người dùng, Caption, Thanh âm thanh và Nút bình luận.
  - **Right Padding (50px) / Left Padding (40px):** Đảm bảo an toàn không bị cấn vào các nút tim, bình luận, share bên phải.
- Căn giữa dọc: Sử dụng `justify-content: center` thay vì `flex-start` để mọi cụm visual tự động ở giữa vùng an toàn.
- Ví dụ thiết lập chuẩn bắt buộc trong `style.css`:
  ```css
  .slide-content {
    padding: 130px 50px 190px 40px;
    justify-content: center;
  }
  ```

#### Background mỗi slide
- Mỗi slide phải có `<div class="slide-bg slide-bg-N"></div>` (N từ 1 đến 7) làm background.
- CSS đã có sẵn radial-gradient cho từng slide-bg (`slide-bg-1` đến `slide-bg-7`).

#### Attribute `data-mode` cho slide đặc biệt
- Slide dùng chế độ **Highlight** phải có attribute `data-mode="highlight"` trên thẻ `.slide`.
- Slide dùng chế độ **Traffic-light** phải có attribute `data-mode="traffic-light"` trên thẻ `.slide`.
- Ví dụ: `<div class="slide" data-slide="3" data-mode="highlight">`
- **Nếu thiếu `data-mode`, app.js sẽ xử lý slide như slide thường → logic click bị sai hoàn toàn.**

#### Class animation cho `.slide-element`
Mỗi `.slide-element` **bắt buộc** phải có thêm 1 class animation:
- `fade-up`: Hiệu ứng bay lên + blur → dùng cho element đầu tiên/tiêu đề của mỗi slide.
- `scale-in`: Hiệu ứng zoom in + blur → dùng cho các card/content phía sau.
- **Slide 1 (hero):** dùng `fade-up` cho element duy nhất.
- **Các slide khác:** element đầu (tiêu đề) dùng `fade-up`, các element sau dùng `scale-in`.

#### Cấu trúc DOM chi tiết cho Slide Highlight (Slide 4)
```html
<div class="slide" data-slide="3" data-mode="highlight">
  <div class="slide-bg slide-bg-4"></div>
  <div class="slide-content">
    <div class="slide-element fade-up">
      <!-- Tiêu đề + toàn bộ grid nằm trong 1 slide-element duy nhất -->
      <div class="icon-badge icon-badge-large icon-badge-accent"><i class="fa-solid fa-..."></i></div>
      <h2 class="slide-title">...</h2>
      <div class="core-module-grid">
        <div class="core-module highlightable">
          <div class="module-icon"><div class="module-ring"></div><i class="fa-solid fa-..."></i></div>
          <div class="module-info"><span>01</span><p>...</p></div>
        </div>
        <!-- Thêm các core-module khác tương tự -->
      </div>
    </div>
  </div>
</div>
```
- Reveal: click 1 = `.slide-element` (title + grid mờ hiện ra), click 2–5 = lần lượt từng `.highlightable` sáng lên.
- Tổng: **5 reveal units = 5 câu voiceover**.

#### Cấu trúc DOM chi tiết cho Slide Traffic-light (Slide 5)
```html
<div class="slide" data-slide="4" data-mode="traffic-light">
  <div class="slide-bg slide-bg-5"></div>
  <div class="slide-content">
    <div class="slide-element fade-up">
      <div class="icon-badge icon-badge-large icon-badge-danger"><i class="fa-solid fa-..."></i></div>
      <h2 class="slide-title">...</h2>
      <div class="risk-cards-container">
        <div class="risk-card lightable" data-light-color="red">
          <div class="risk-icon"><i class="fa-solid fa-..."></i></div>
          <div class="risk-text"><strong>...</strong><span>...</span></div>
        </div>
        <div class="risk-card lightable" data-light-color="yellow">
          <div class="risk-icon"><i class="fa-solid fa-..."></i></div>
          <div class="risk-text"><strong>...</strong><span>...</span></div>
        </div>
        <div class="risk-card lightable" data-light-color="green">
          <div class="risk-icon"><i class="fa-solid fa-..."></i></div>
          <div class="risk-text"><strong>...</strong><span>...</span></div>
        </div>
      </div>
    </div>
  </div>
</div>
```
- Reveal: click 1 = `.slide-element` (title + stack + quote hiện ra), click 2–4 = lần lượt `.lightable` sáng lên theo màu đỏ → vàng → xanh.
- Tổng: **4 reveal units = 4 câu voiceover**.

### Component CSS có sẵn (dùng lại khi phù hợp, KHUYẾN KHÍCH tự viết thêm)

#### Sẵn có trong template:
- `.terminal-card` + `.terminal-dot` — Card dạng terminal với dot xanh nhấp nháy
- `.connector-board` + `.connector` — Grid 3 cột kết nối
- `.split-panel` / `.split-panel.active` — Panel chia 2 cột (label + nội dung + icon)
- `.quote-box` — Box trích dẫn nổi bật
- `.conclusion-box` + `.conclusion-text` + `.conclusion-sub` + `.divider` — Box kết luận (slide 7)
- `.source-tag` — Tag nguồn/follow CTA
- `.hero-orbit` + `.orbit-ring` + `.hero-core` + `.orbit-chip` — Hero animation (slide 1)
- `.icon-badge` / `.icon-badge-large` / `.icon-badge-info|accent|danger|purple|success` — Badge icon
- `.gradient-text` / `.gradient-text-2` — Text gradient
- `.title-shimmer` + `.title-glitch` — Hiệu ứng shimmer cho title slide 1

#### 🎨 Thiết kế Visual sáng tạo (BẮT BUỘC TỰ CUSTOM CHO TOÀN BỘ SLIDE)

Agent **KHÔNG ĐƯỢC PHÉP** tái sử dụng một cách máy móc các layout có sẵn từ template nếu nó không phù hợp. Tùy thuộc vào nội dung của kịch bản, Agent **PHẢI TỰ PHÁT MINH VÀ CODE RA CÁC VISUAL COMPONENTS HOÀN TOÀN MỚI** bằng HTML và CSS Keyframes tùy chỉnh (viết append vào cuối file `style.css`).

> ⚠️ **TƯ DUY THIẾT KẾ ĐỘT PHÁ (CUSTOM CSS ANIMATION):**
> Hãy tưởng tượng bạn đang dựng một đoạn phim kỹ xảo:
> - Nếu kịch bản nói về "hai mặt của vấn đề" → Tự code Đồng xu 3D quay 1980 độ lật mặt.
> - Nếu kịch bản nói về "bề nổi và sự thật chìm sâu" → Tự code Mô hình Tảng băng trôi (Iceberg) ngoi lên từ mặt nước.
> - Nếu kịch bản nói về "nguy cơ hút sạch tiền" → Tự code Hố đen vũ trụ (Gravity Black Hole) xoáy liên tục hút các items vào quỹ đạo.
> - Nếu kịch bản nói về "sự chia rẽ/xung đột" → Tự code Kính vỡ (Fractured Glass) với các mảnh vỡ sắc nhọn va đập vào nhau.
> 
> *Mọi slide đều phải là một màn trình diễn hình ảnh Custom! Các Component lưu lại dưới đây CHỈ LÀ VÍ DỤ để tham khảo tư duy làm logic DOM cho chế độ Highlight/Traffic-light, không được copy-paste nếu nó làm video trở nên nhàm chán.*

**1. Flow Diagram (So sánh trước/sau, chuyển đổi):**
```html
<div class="flow-diagram">
  <div class="flow-node flow-old"><i class="fa-solid fa-..."></i><span>Old</span><div class="flow-strike"></div></div>
  <div class="flow-arrow"><i class="fa-solid fa-arrow-right-long"></i></div>
  <div class="flow-node flow-new"><i class="fa-solid fa-..."></i><span>New</span><div class="flow-glow"></div></div>
</div>
```
- Animations: `.flow-strike` gạch đỏ xéo (strikethrough), `.flow-glow` pulse xanh, `.flow-arrow` bounce qua lại.

**2. Mock Terminal (Lệnh CLI, cài đặt, output):**
```html
<div class="mock-terminal">
  <div class="terminal-bar"><span class="td red"></span><span class="td yellow"></span><span class="td green"></span><span class="terminal-title">terminal</span></div>
  <div class="terminal-body">
    <code class="terminal-line"><span class="t-prompt">$</span> <span class="t-cmd typing-anim">npm install @example/pkg</span></code>
    <code class="terminal-line t-output"><span class="t-success">✓</span> done</code>
  </div>
</div>
```
- Animations: `.typing-anim` cursor gõ chữ từ trái sang phải, `.t-success` xanh lá.
- **Lưu ý:** `.typing-anim` chỉ chạy khi parent có `.visible` (CSS: `.slide-element.visible .typing-anim`).

**3. Model Badge Card (Giới thiệu model AI, tool, service):**
```html
<div class="model-badge-card">
  <div class="model-icon"><i class="fa-solid fa-brain"></i></div>
  <div class="model-info"><span class="model-name">Tên</span><span class="model-provider">Provider</span></div>
  <div class="model-default-tag">DEFAULT</div>
</div>
```
- Animations: `.model-default-tag` pulse glow.

**4. Speed Gauge (Hiệu suất, tốc độ):**
```html
<div class="speed-gauge">
  <div class="gauge-arc"></div>
  <div class="gauge-needle"></div>
  <div class="gauge-center"><i class="fa-solid fa-bolt-lightning"></i></div>
</div>
```
- Animations: `.gauge-needle` sweep từ chậm → nhanh (needle-sweep), `.gauge-arc` conic-gradient đỏ→vàng→xanh.

**5. Performance Compare Bars (So sánh hiệu suất trước/sau):**
```html
<div class="perf-compare">
  <div class="perf-row">
    <span class="perf-label">Before</span>
    <div class="perf-bar-track"><div class="perf-bar perf-slow"></div></div>
    <span class="perf-time" data-count-to="3.2">0.0s</span>
  </div>
  <div class="perf-row">
    <span class="perf-label">After</span>
    <div class="perf-bar-track"><div class="perf-bar perf-fast"></div></div>
    <span class="perf-time" data-count-to="0.8">0.0s</span>
  </div>
  <p class="perf-caption"><strong>Key insight</strong> mô tả</p>
</div>
```
- Animations: `.perf-slow` bar grow 88% (đỏ→cam), `.perf-fast` bar grow 25% (xanh), chỉ trigger khi `.visible`.
- **Counter số chạy:** Thêm `data-count-to="X.X"` trên `.perf-time` → JS `animateCounters()` tự đếm từ 0 lên X.X khi reveal. Hàm này đã có sẵn trong `app.js`, được gọi tự động trong `revealNextElement()` và `goToSlide()`.

**6. CPU/Chip Visual (Cache, xử lý, chip):**
```html
<div class="cpu-chip">
  <div class="chip-body">
    <div class="chip-pins left"></div>
    <div class="chip-core"><i class="fa-solid fa-microchip"></i><span>CACHE</span></div>
    <div class="chip-pins right"></div>
  </div>
  <p class="chip-label">Mô tả → <strong>highlight</strong></p>
</div>
```
- Animations: `.chip-core::after` scan line dọc chạy liên tục.

**7. Data Stream (Non-blocking, pipeline, data flow):**
```html
<div class="stream-visual">
  <div class="stream-pipe">
    <div class="stream-data d1"></div>
    <div class="stream-data d2"></div>
    <div class="stream-data d3"></div>
  </div>
  <div class="stream-status"><i class="fa-solid fa-check-circle"></i> Status</div>
  <p class="stream-caption">Mô tả <strong>highlight</strong></p>
</div>
```
- Animations: 3 data packets chạy từ trái sang phải liên tục, stagger 0.6s.

**8. Core Module Grid (Highlight Grid Tương Tác):**
```html
<div class="core-module-grid">
  <div class="core-module highlightable">
    <div class="module-icon"><div class="module-ring"></div><i class="fa-solid fa-box"></i></div>
    <div class="module-info"><span>01</span><p>Tiêu đề</p></div>
  </div>
</div>
```
- Phù hợp cho slide mode `highlight`.
- Animations: Thay đổi từ `grayscale(1)` sang hệ màu neon, vòng `.module-ring` xoay liên tục (`spin-ring`) khi nhận class `.highlighted`.

**9. Risk Cards Container (Traffic Light Cảnh Báo):**
```html
<div class="risk-cards-container">
  <div class="risk-card lightable" data-light-color="red">
    <div class="risk-icon"><i class="fa-solid fa-xmark"></i></div>
    <div class="risk-text"><strong>Rủi ro</strong><span>Mô tả chi tiết</span></div>
  </div>
</div>
```
- Phù hợp cho slide mode `traffic-light`.
- Animations: Khi nhận class `.lit-red` (hoặc yellow/green), thẻ nổi lên (opacity/transform) và icon nhấp nháy phát sáng (`pulse-red`). Rất sang trọng thay cho list dot cũ.

**10. Floating Chat Bubbles (Hội Thoại Mạng Lưới):**
```html
<div class="channel-messages">
  <div class="c-message slide-element scale-in left-msg">
    <div class="msg-avatar discord"><i class="fa-brands fa-discord"></i></div>
    <div class="msg-bubble"><strong>Kênh 1</strong><span>Chi tiết thay đổi</span></div>
  </div>
  <div class="c-message slide-element scale-in right-msg">
    <div class="msg-bubble"><strong>Kênh 2</strong><span>Chi tiết thay đổi</span></div>
    <div class="msg-avatar telegram"><i class="fa-brands fa-telegram"></i></div>
  </div>
</div>
```
- Ưu điểm: Tiết kiệm chiều dọc cực tốt, ngăn element bị đẩy xuống sát đáy (vùng mù của mắt người xem).
- Bắt buộc CSS: `.c-message { flex-direction: row; }` và `.msg-bubble { text-align: left; }` để tránh bị dính `flex-direction: column` và canh giữa thừa hưởng từ class `.slide-element`.

#### 🔧 Quy tắc viết CSS animation mới:
1. **Append cuối `style.css`** — không sửa CSS template gốc.
2. **Trigger khi visible:** `animation` đặt trên `.slide-element.visible .class-con` thay vì trực tiếp trên element.
3. **Dùng biến theme:** sử dụng `var(--primary)`, `var(--accent)`, `var(--success)` thay vì hardcode màu.
4. **Glassmorphism:** `background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.1); backdrop-filter: blur(12px);`
5. **Box shadow neon:** `box-shadow: 0 0 Xpx rgba(primary-rgb, 0.3)` cho glow effect.
6. **Reset trạng thái:** nếu animation cần reset khi navigate (bar width, counter), thêm logic vào `resetElements()` trong `app.js`.

#### 🧩 Hook JS cho animation data-driven:
Khi tạo visual có dữ liệu động (counter, progress), dùng pattern:
```js
// Trong revealNextElement() và goToSlide(), gọi:
animateCounters(element);

// Trong resetElements(), reset:
slide.querySelectorAll('[data-count-to]').forEach(el => { el.textContent = '0.0s'; });
```
Hàm `animateCounters()` đã có sẵn trong app.js — tìm tất cả `[data-count-to]` bên trong element vừa reveal và đếm số từ 0 lên target với easing cubic.

## Bước 5: Phối Màu Không Gian CSS (`style.css`)
Cập nhật block `:root` ở đầu file `style.css` để ấn định linh hồn thị giác của bài slide:
- `--primary`, `--primary-light`, `--accent`: Màu chính của theme.
- `--bg-dark`: Màu base background.
- (VD: Kimi K2.6 dùng Neon Cyan / Tech; Arbitrum dùng Frost Blue / Ice).
- Toàn bộ bóng đổ, particle, thanh progress sẽ tự động nội suy từ bảng màu trên.

## Bước 6: Setup Nhạc và Logic Slide (`app.js`)
- **Giữ nguyên** toàn bộ audio engine, slide navigation, particle burst và các hàm hỗ trợ từ template.
- **Chỉ thay đổi** nội dung mảng `slideScripts` (7 phần tử = 7 slide).
- `slideTransitions` và `slideReveals` là 2 mảng, mỗi mảng đúng **7 phần tử** (1 per slide).
  - Giá trị transition hợp lệ: `gong`, `rise`, `bass`, `chime`, `sweep`, `boom`, `alarm`, `chord`, `ascending`, `retro`, `minimal`, `dramatic`
  - Giá trị reveal hợp lệ: `ping`, `pop`, `chime`, `click`, `bubble`, `woosh`, `sparkle`, `drop`, `tick`, `bell`, `blip`, `snap`
  - Agent có thể chọn bất kỳ giá trị nào từ danh sách trên, miễn phù hợp vibe bài.
- **Giữ nguyên** preset nhạc nền mặc định (`ambient` được chọn `selected` trong `<select id="bgmSelect">`) và gain trong `startBackgroundMusic()` — chỉ thay đổi nếu có yêu cầu rõ ràng về vibe khác.

## Bước 7: Kiểm Tra Chéo (Cross-Check Mapped Scripts)
_Trước khi hoàn thiện để đem đi test thực tế, cần tự rà soát lại (Self-Check) một lần cuối:_
- Đối chiếu đếm số dòng cấu trúc DOM có class `.slide-element` nằm trong file `index.html`.
- So khớp tuyệt đối với số lượng câu văn ở file `script-90s.txt` và `app.js`.
- Tuyệt đối không để xảy ra trường hợp: Có 4 block UI bay ra nhưng kịch bản voiceover lại có 3 câu.

### Bảng kiến trúc tham chiếu

| Slide | data-slide | Mode | Reveal Units | Cấu trúc DOM |
|-------|-----------|------|-------------|---------------|
| 1 (Hero) | 0 | normal | 1 | 1 `.slide-element.fade-up` chứa hero-orbit + title shimmer + caption |
| 2 | 1 | normal | 3–4 | 1 `.slide-element.fade-up` (title + visual sáng tạo VD: flow-diagram) + 2–3 `.slide-element.scale-in` (mock-terminal, model-badge, v.v.) |
| 3 | 2 | normal | 3–4 | 1 `.slide-element.fade-up` (title + visual VD: speed-gauge) + 2–3 `.slide-element.scale-in` (perf-compare, cpu-chip, stream-visual, v.v.) |
| 4 | 3 | highlight | 1+4=5 | 1 `.slide-element.fade-up` (title + `.workflow-grid` chứa 4 `.highlightable`) |
| 5 | 4 | traffic-light | 1+3=4 | 1 `.slide-element.fade-up` (title + `.risk-stack` chứa 3 `.lightable` + quote-box) |
| 6 | 5 | normal | 3–4 | 1 `.slide-element.fade-up` (title) + 2–3 `.slide-element.scale-in` (custom visual hoặc info-card) |
| 7 | 6 | normal | 2 | 1 `.slide-element.fade-up` (icon + title + conclusion-box) + 1 `.slide-element.fade-up` (source-tag CTA) |

### Kiểm semantic 1:1 thủ công (bắt buộc)
1. Tách từng dòng `script-90s.txt` thành các câu voiceover theo đúng thứ tự đọc.
2. Liệt kê reveal units theo đúng thứ tự click thực tế trong `index.html`:
   - Slide thường: từng `.slide-element`.
   - Slide `highlight`: reveal đầu là `.slide-element`, các click sau lần lượt là `.highlightable`.
   - Slide `traffic-light`: reveal đầu là `.slide-element`, các click sau lần lượt là `.lightable`.
3. Với mỗi cặp `câu N -> reveal N`, kiểm xem text/visual trên màn hình có nói đúng ý câu đang đọc không. Không chấp nhận chỉ khớp số lượng nhưng nội dung lệch, ví dụ voiceover đọc "Codex bắt đầu bằng vai trò" nhưng card hiện "role + app context + permission" quá chung chung hoặc đang nói ý khác.
4. Nếu không khớp, ưu tiên chỉnh text trên slide để bám câu voiceover. Nếu text quá dài gây tràn layout, rút gọn nhưng phải giữ đúng keyword chính của câu đọc.
5. Với các layout đặc biệt, câu mở đầu nên khớp tiêu đề/cụm visual chính của `.slide-element`; các câu sau phải khớp từng card/dot được highlight theo thứ tự.

Checklist báo cáo trước khi user duyệt: ngoài mapping dạng `4/4`, ghi thêm "semantic 1:1 đã kiểm theo thứ tự reveal" nếu đã rà thủ công.

### Luật 1:1 bắt buộc
- Mỗi dòng trong `script-90s.txt` = đúng 1 slide.
- Mỗi phần tử trong mảng `slideScripts` của `app.js` = đúng 1 slide.
- Số dòng `script-90s.txt`, số phần tử `slideScripts`, và số `.slide` trong `index.html` phải bằng nhau.
- Tất cả các slide (kể cả Slide 1) số câu voiceover phải khớp đúng số reveal units thực tế. Nhiều thứ có thể gộp vào 1 `slide-element` nếu muốn chúng xuất hiện cùng lúc (VD: slide 7 gộp icon + tiêu đề + conclusion vào 1 element).
- Mỗi câu voiceover phải khớp **về nội dung** với reveal tương ứng, không chỉ khớp về số lượng.

## Bước 8: Validate bắt buộc trước khi bàn giao
Trước khi báo hoàn thành, Agent **PHẢI** chạy lệnh validate của repo:
```bash
python3 validate_slide.py slide/[tên-dự-án]
```
- Chỉ được bàn giao khi lệnh báo `PASS: slide is ready for TTS/render.`
- Nếu lệnh báo `FAIL`, phải sửa `script-90s.txt`, `app.js`, hoặc `index.html` cho đúng mapping rồi chạy lại validate đến khi pass.
- Khi bàn giao, báo rõ đã chạy validate và kèm kết quả mapping.

Đảm bảo logic xuất hiện tuần tự được khớp theo tỷ lệ 1:1 và validate đã pass, xong bước này mới được bàn giao để Test Final.

Đưa đường dẫn preview dạng `http://localhost:8765/slide/[tên-dự-án]/` cho người dùng tự kiểm tra sản phẩm.