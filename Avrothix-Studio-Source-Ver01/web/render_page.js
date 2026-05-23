(() => {
  const MAX_AUDIO_BYTES = 200 * 1024 * 1024;
  const MAX_LOGO_BYTES = 8 * 1024 * 1024;
  const fallbackProject = window.__RENDER_PROJECT__;
  const fallbackOutputUrl = window.__RENDER_OUTPUT_URL__;
  const projects = Array.isArray(window.__PROJECTS__) && window.__PROJECTS__.length
    ? window.__PROJECTS__
    : (fallbackProject ? [{ name: fallbackProject, url: `/slide/${fallbackProject}/`, output_url: fallbackOutputUrl, video_url: fallbackOutputUrl, script_count: 0 }] : []);
  const settings = window.__SETTINGS__ || {};
  const projectMap = new Map(projects.map((project) => [project.name, project]));
  const state = {
    engine: 'elevenlabs',
    jobId: null,
    pollTimer: null,
    project: null,
    outputUrl: null,
    busy: false,
    previewMode: 'slide',
    previewPaused: false,
  };
  const layoutDefaults = {
    library: 286,
    preview: 520,
  };
  const layoutStorageKey = 'avrothix.studio.layout.v1';
  let customizeLoadToken = 0;

  function $(selector) {
    return document.querySelector(selector);
  }

  function $all(selector) {
    return Array.from(document.querySelectorAll(selector));
  }

  function escapeHtml(value) {
    return String(value || '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[char]));
  }

  function splitCueSentences(text) {
    return String(text || '').trim().split(/(?<=[.!?])\s+/).map((item) => item.trim()).filter(Boolean);
  }

  function mediaCueKey(slide, cue) {
    return `${slide}:${cue}`;
  }

  function fileToMediaPayload(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || '');
        resolve({
          name: file.name,
          type: file.type || '',
          size: file.size,
          data: result.includes(',') ? result.split(',', 2)[1] : result,
        });
      };
      reader.onerror = () => reject(reader.error || new Error('Không đọc được file media.'));
      reader.readAsDataURL(file);
    });
  }

  function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
  }

  function readLayoutSizes() {
    try {
      const parsed = JSON.parse(window.localStorage.getItem(layoutStorageKey) || '{}');
      return {
        library: Number.isFinite(Number(parsed.library)) ? Number(parsed.library) : layoutDefaults.library,
        preview: Number.isFinite(Number(parsed.preview)) ? Number(parsed.preview) : layoutDefaults.preview,
      };
    } catch {
      return { ...layoutDefaults };
    }
  }

  function saveLayoutSizes(sizes) {
    try {
      window.localStorage.setItem(layoutStorageKey, JSON.stringify(sizes));
    } catch {
      // Local storage can be blocked in rare embedded contexts; resizing should still work for the session.
    }
  }

  function constrainLayoutSizes(sizes) {
    const shell = $('.dashboard-shell');
    const width = shell?.getBoundingClientRect().width || window.innerWidth || 1280;
    const gutter = 28;
    const libraryMin = 230;
    const previewMin = 360;
    const toolsMin = 330;
    const maxLibrary = Math.max(libraryMin, Math.min(430, width - previewMin - toolsMin - gutter));
    const library = clamp(Number(sizes.library) || layoutDefaults.library, libraryMin, maxLibrary);
    const maxPreview = Math.max(previewMin, width - library - toolsMin - gutter);
    const preview = clamp(Number(sizes.preview) || layoutDefaults.preview, previewMin, maxPreview);
    return { library: Math.round(library), preview: Math.round(preview) };
  }

  function applyLayoutSizes(sizes, persist = true) {
    const safeSizes = constrainLayoutSizes(sizes);
    document.documentElement.style.setProperty('--library-width', `${safeSizes.library}px`);
    document.documentElement.style.setProperty('--preview-width', `${safeSizes.preview}px`);
    if (persist) saveLayoutSizes(safeSizes);
    return safeSizes;
  }

  function resetLayoutSizes() {
    applyLayoutSizes({ ...layoutDefaults });
  }

  function initLayoutResizers() {
    const shell = $('.dashboard-shell');
    if (!shell) return;
    applyLayoutSizes(readLayoutSizes(), false);

    $all('[data-layout-resizer]').forEach((handle) => {
      let drag = null;

      const finishDrag = () => {
        if (!drag) return;
        handle.releasePointerCapture?.(drag.pointerId);
        handle.classList.remove('is-active');
        shell.classList.remove('is-resizing');
        drag = null;
      };

      handle.addEventListener('pointerdown', (event) => {
        if (event.button !== 0) return;
        const current = applyLayoutSizes(readLayoutSizes(), false);
        drag = {
          pointerId: event.pointerId,
          startX: event.clientX,
          library: current.library,
          preview: current.preview,
          type: handle.dataset.layoutResizer,
        };
        handle.setPointerCapture?.(event.pointerId);
        handle.classList.add('is-active');
        shell.classList.add('is-resizing');
        event.preventDefault();
      });

      handle.addEventListener('pointermove', (event) => {
        if (!drag) return;
        const delta = event.clientX - drag.startX;
        if (drag.type === 'library') {
          applyLayoutSizes({ library: drag.library + delta, preview: drag.preview });
        } else {
          applyLayoutSizes({ library: drag.library, preview: drag.preview + delta });
        }
      });

      handle.addEventListener('pointerup', finishDrag);
      handle.addEventListener('pointercancel', finishDrag);
      handle.addEventListener('dblclick', resetLayoutSizes);
      handle.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          resetLayoutSizes();
          return;
        }
        if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
        event.preventDefault();
        const step = event.shiftKey ? 40 : 16;
        const direction = event.key === 'ArrowRight' ? 1 : -1;
        const current = readLayoutSizes();
        if (handle.dataset.layoutResizer === 'library') {
          applyLayoutSizes({ ...current, library: current.library + step * direction });
        } else {
          applyLayoutSizes({ ...current, preview: current.preview + step * direction });
        }
      });
    });

    window.addEventListener('resize', () => applyLayoutSizes(readLayoutSizes(), false));
  }

  function currentProject() {
    return projectMap.get(state.project) || null;
  }

  function rowForProject(projectName) {
    return $all('.project-row[data-project]').find((element) => element.dataset.project === projectName) || null;
  }

  function setStatus(message, tone = 'warn') {
    const status = $('#renderStatus');
    if (!status) return;
    status.textContent = message;
    status.hidden = !message;
    status.className = `status ${tone}`;
  }

  function setCreateStatus(message, tone = 'warn') {
    const status = $('#createStatus');
    if (!status) return;
    status.textContent = message;
    status.hidden = !message;
    status.className = `status ${tone}`;
  }

  function setBrandStatus(message, tone = 'warn') {
    const status = $('#brandStatus');
    if (!status) return;
    status.textContent = message;
    status.hidden = !message;
    status.className = `status ${tone}`;
  }

  function setRenderState(title = '', steps = [], tone = 'running') {
    const panel = $('#renderState');
    const titleEl = $('#stateTitle');
    const list = $('#stateList');
    if (!panel || !titleEl || !list) return;
    panel.hidden = !title;
    panel.className = `render-state ${tone}`;
    titleEl.textContent = title;
    list.textContent = '';
    const lines = Array.isArray(steps) ? steps : [steps];
    lines.filter(Boolean).slice(-1).forEach((step) => {
      const item = document.createElement('li');
      item.textContent = step;
      list.appendChild(item);
    });
  }

  function scrollToRenderState() {
    const panel = $('#renderState');
    if (!panel || panel.hidden) return;
    window.requestAnimationFrame(() => {
      const top = Math.max(0, window.scrollY + panel.getBoundingClientRect().top - 120);
      window.scrollTo({ top, behavior: 'smooth' });
    });
  }

  function formatElapsed(seconds) {
    const totalSeconds = Math.max(0, Math.floor(seconds || 0));
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const remainingSeconds = totalSeconds % 60;
    if (hours) return `${hours}h${minutes}m${remainingSeconds}s`;
    if (minutes) return `${minutes}m${remainingSeconds}s`;
    return `${remainingSeconds}s`;
  }

  function elapsedForJob(job) {
    const startedAt = Number(job.started_at || job.created_at || 0);
    if (!startedAt) return '0s';
    const finishedAt = Number(job.finished_at || 0);
    const endedAt = ['done', 'failed'].includes(job.status) && finishedAt ? finishedAt : Date.now() / 1000;
    return formatElapsed(endedAt - startedAt);
  }

  function renderTitle(label, job) {
    return `${label} (đã chạy ${elapsedForJob(job)})`;
  }

  function latestRawLogLine(logs = '') {
    const lines = String(logs).split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
    return lines.length ? lines[lines.length - 1] : '';
  }

  function failureLogSummary(logs = '') {
    const lines = String(logs).split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
    const useful = lines.filter((line) => {
      if (line.startsWith('$ ')) return false;
      if (/^Render failed with exit code/i.test(line)) return false;
      return /Script\/UI mapping|LucyLab TTS failed|LucyLab API error|Edge TTS failed|HTTP\s+\d+|invalid_api_key|invalid_id_token|Invalid API key|Invalid idToken|quota|voice_not_found|Error during|Missing|Thiếu Python package|ModuleNotFoundError|RuntimeError|ValueError|FileNotFoundError|CalledProcessError/i.test(line);
    });
    const selected = (useful.length ? useful : lines).slice(-3);
    return selected.join(' · ') || latestRawLogLine(logs);
  }

  function renderProgressForJob(job) {
    const logs = job.logs || '';
    const rawLine = latestRawLogLine(logs);
    let progress = {
      title: 'Bắt đầu render...',
      log: rawLine,
    };

    [
      [/Speeding up audio|Saved sped-up audio/, 'Đang xử lý audio...'],
      [/Generating Edge TTS|Generating LucyLab TTS|Generating per-slide TTS|Slide \d+ TTS|LucyLab line \d+/, 'Đang tạo audio...'],
      [/Whisper transcription|Transcribing audio|Aligning transcript|Splitting audio/, 'Đang tách voiceover...'],
      [/Concatenating|voiceover_concat|Timing saved/, 'Đang ghép timing...'],
      [/Mapping check|Click timeline/, 'Đang kiểm tra slide...'],
      [/Recording slides|Recording\s+\d|Raw video/, 'Đang record slide...'],
      [/Merging voiceover|Final video|Video rendered successfully|All done|Done:/, 'Sắp hoàn thành...'],
    ].forEach(([pattern, title]) => {
      if (pattern.test(logs)) progress = { title, log: rawLine };
    });

    if (job.status === 'done') return { title: 'Hoàn tất render', log: rawLine };
    if (job.status === 'failed') return { title: 'Render thất bại', log: failureLogSummary(logs) };
    return progress;
  }

  function setEngine(engine) {
    state.engine = engine;
    $all('[data-engine]').forEach((button) => {
      button.classList.toggle('active', button.dataset.engine === engine);
    });
    $all('[data-pane]').forEach((pane) => {
      pane.hidden = pane.dataset.pane !== engine;
    });
  }

  function setWorkspacePane(name) {
    const target = ['create', 'brand', 'customize'].includes(name) ? name : 'render';
    $all('[data-workspace-pane]').forEach((button) => {
      button.classList.toggle('active', button.dataset.workspacePane === target);
    });
    $all('[data-pane-name]').forEach((pane) => {
      pane.hidden = pane.dataset.paneName !== target;
    });
    if (target === 'customize') {
      loadCustomizePane();
    }
  }

  function isCustomizePaneVisible() {
    const pane = $('[data-pane-name="customize"]');
    return Boolean(pane && !pane.hidden);
  }

  function setPreviewMode(mode) {
    state.previewMode = mode === 'video' ? 'video' : 'slide';
    $all('[data-preview-mode]').forEach((button) => {
      button.classList.toggle('active', button.dataset.previewMode === state.previewMode);
    });
    updatePreviewForProject(currentProject());
    syncPreviewPauseButton();
  }

  function updatePreviewForProject(project) {
    const slidePreview = $('#slidePreview');
    const videoPreview = $('#videoPreview');
    const empty = $('#previewEmpty');
    const title = $('#previewTitle');
    const meta = $('#previewMeta');
    const previewLink = $('#previewLink');
    const existingVideoLink = $('#existingVideoLink');

    if (!project) {
      if (title) title.textContent = 'Chưa chọn dự án';
      if (meta) meta.textContent = 'slide/...';
      if (slidePreview) slidePreview.removeAttribute('src');
      if (videoPreview) {
        videoPreview.pause();
        videoPreview.removeAttribute('src');
        videoPreview.load();
      }
      if (empty) empty.hidden = false;
      return;
    }

    const slideUrl = project.preview_url || project.url || `/slide/${encodeURIComponent(project.name)}/`;
    const fullSlideUrl = slideUrl;
    const videoUrl = project.video_url || '';

    if (title) title.textContent = project.name;
    if (meta) meta.textContent = `${shortPath(project.path || `slide/${project.name}`)} · ${project.script_count || '?'} slide`;
    if (previewLink) previewLink.href = fullSlideUrl;
    if (existingVideoLink) {
      existingVideoLink.href = videoUrl || state.outputUrl || '#';
      existingVideoLink.hidden = !videoUrl;
    }

    if (slidePreview && slidePreview.getAttribute('src') !== slideUrl) {
      slidePreview.src = slideUrl;
    }

    const showVideo = state.previewMode === 'video';
    if (videoPreview) {
      if (videoUrl && videoPreview.getAttribute('src') !== videoUrl) {
        videoPreview.src = videoUrl;
        videoPreview.load();
      }
      if (!videoUrl) {
        videoPreview.pause();
        videoPreview.removeAttribute('src');
        videoPreview.load();
      }
      videoPreview.hidden = !showVideo || !videoUrl;
    }
    if (slidePreview) slidePreview.hidden = showVideo;
    if (empty) empty.hidden = !(showVideo && !videoUrl);
  }

  function syncSpeedPresets() {
    const speedInput = $('#renderSpeed');
    const value = speedInput ? Number(speedInput.value || 0) : 0;
    $all('.speed-preset[data-speed]').forEach((button) => {
      button.classList.toggle('active', Number(button.dataset.speed) === value);
    });
  }

  function updateProjectUrl(projectName) {
    if (window.location.pathname !== '/') return;
    const url = new URL(window.location.href);
    url.searchParams.set('project', projectName);
    window.history.replaceState(null, '', url);
  }

  function shortPath(path = '') {
    const raw = String(path || '');
    if (raw.length <= 52) return raw;
    return `...${raw.slice(-49)}`;
  }

  async function setStorageRoot(path) {
    const storagePath = String(path || '').trim();
    if (!storagePath) return;
    setStatus('Đang đổi nơi lưu project...', 'warn');
    try {
      const response = await fetch('/api/settings/storage', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: storagePath }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      window.location.href = '/';
    } catch (error) {
      setStatus(error.message || String(error), 'bad');
    }
  }

  async function chooseStorageRoot() {
    let chosenPath = '';
    if (window.shortvietDesktop && typeof window.shortvietDesktop.chooseStorageFolder === 'function') {
      const result = await window.shortvietDesktop.chooseStorageFolder(settings.storage_root || '');
      chosenPath = result && !result.canceled ? result.path : '';
    } else {
      chosenPath = window.prompt('Nhập đường dẫn thư mục lưu project ShortViet:', settings.storage_root || '');
    }
    if (chosenPath) await setStorageRoot(chosenPath);
  }

  async function saveGeminiKey() {
    const input = $('#geminiKey');
    const apiKey = input ? input.value.trim() : '';
    if (!apiKey) {
      setCreateStatus('Hãy dán Gemini API key trước khi lưu.', 'bad');
      return;
    }
    setCreateStatus('Đang lưu Gemini API key...', 'warn');
    try {
      const response = await fetch('/api/ai/key', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ api_key: apiKey }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      if (input) {
        input.value = '';
        input.placeholder = 'Đã lưu key';
      }
      setCreateStatus('Đã lưu Gemini API key trong config local.', 'good');
    } catch (error) {
      setCreateStatus(error.message || String(error), 'bad');
    }
  }

  function updateBrandPreview(localLogoUrl = '') {
    const brand = settings.brand || {};
    const handle = ($('#brandHandleInput')?.value || brand.handle || '').trim();
    const name = ($('#brandNameInput')?.value || brand.name || '').trim();
    const previewHandle = $('#brandPreviewHandle');
    const previewName = $('#brandPreviewName');
    const logoPreview = $('#brandLogoPreview');
    const logoFallback = $('#brandLogoFallback');
    if (previewHandle) previewHandle.textContent = handle || '@brandcuaban';
    if (previewName) previewName.textContent = name || 'Brand khách hàng';
    const logoUrl = localLogoUrl || brand.logo_url || '';
    if (logoPreview) {
      logoPreview.src = logoUrl || '/web/avrothix.ico';
      logoPreview.hidden = !logoUrl;
    }
    if (logoFallback) logoFallback.hidden = Boolean(logoUrl);
  }

  function refreshSlidePreview() {
    const project = currentProject();
    const slidePreview = $('#slidePreview');
    if (!project || !slidePreview) return;
    const baseUrl = project.preview_url || project.url || `/preview/${encodeURIComponent(project.name)}/`;
    const separator = baseUrl.includes('?') ? '&' : '?';
    slidePreview.src = `${baseUrl}${separator}brandv=${Date.now()}`;
  }

  function syncPreviewPauseButton() {
    const button = $('#pausePreviewAudio');
    if (!button) return;
    button.hidden = state.previewMode !== 'slide';
    button.classList.toggle('active', state.previewPaused);
    button.innerHTML = state.previewPaused
      ? '<span class="btn-icon"><i class="fa-solid fa-play"></i></span><span>Chạy tiếp</span>'
      : '<span class="btn-icon"><i class="fa-solid fa-pause"></i></span><span>Dừng slide</span>';
  }

  function applyPreviewPauseState() {
    const frame = $('#slidePreview');
    if (!frame || state.previewMode !== 'slide') return;
    try {
      const frameWindow = frame.contentWindow;
      const frameDocument = frame.contentDocument || frameWindow?.document;
      if (!frameWindow || !frameDocument) return;
      const pauseButton = frameDocument.getElementById('pauseBtn');
      if (typeof frameWindow.togglePause === 'function') {
        const isFramePaused = Boolean(pauseButton?.classList.contains('is-active'));
        if (isFramePaused !== state.previewPaused) frameWindow.togglePause();
        return;
      }
      const muteButton = frameDocument.getElementById('muteBtn');
      if (typeof frameWindow.toggleMute === 'function' && muteButton) {
        const isMuted = muteButton.innerHTML.includes('volume-xmark');
        if (isMuted !== state.previewPaused) frameWindow.toggleMute();
      }
    } catch (error) {
      // Cross-frame access can fail during reload; the next iframe load will retry.
    }
  }

  function togglePreviewAudioPause() {
    state.previewPaused = !state.previewPaused;
    syncPreviewPauseButton();
    applyPreviewPauseState();
  }

  async function saveBrandKit() {
    const button = $('#saveBrandKit');
    const fileInput = $('#brandLogoFile');
    const logoFile = fileInput?.files?.[0] || null;
    const payload = {
      handle: ($('#brandHandleInput')?.value || '').trim(),
      name: ($('#brandNameInput')?.value || '').trim(),
    };
    if (!payload.handle && !payload.name) {
      setBrandStatus('Hãy nhập handle hoặc tên brand.', 'bad');
      return;
    }
    if (logoFile) {
      if (logoFile.size > MAX_LOGO_BYTES) {
        setBrandStatus('Logo lớn hơn 8 MB.', 'bad');
        return;
      }
      payload.logo = {
        name: logoFile.name,
        data: await fileToBase64(logoFile),
      };
    }

    if (button) button.disabled = true;
    setBrandStatus('Đang lưu Brand Kit...', 'warn');
    try {
      const response = await fetch('/api/brand', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      Object.assign(settings, data.settings || {});
      if (fileInput) fileInput.value = '';
      updateBrandPreview();
      refreshSlidePreview();
      setBrandStatus('Đã lưu Brand Kit. Preview và render mới sẽ dùng brand này.', 'good');
    } catch (error) {
      setBrandStatus(error.message || String(error), 'bad');
    } finally {
      if (button) button.disabled = false;
    }
  }

  function populateLucylabVoices(selectedId = '') {
    const select = $('#lucylabVoiceSelect');
    if (!select) return;
    const current = selectedId || select.value;
    const voices = Array.isArray(settings.lucylab_voices) ? settings.lucylab_voices : [];
    select.textContent = '';
    if (!voices.length) {
      const option = document.createElement('option');
      option.value = '';
      option.textContent = 'Chưa có voice ID';
      select.appendChild(option);
      return;
    }
    voices.forEach((voice) => {
      const option = document.createElement('option');
      option.value = voice.id || '';
      option.textContent = `${voice.name || voice.id} · ${voice.id}`;
      select.appendChild(option);
    });
    if (current && voices.some((voice) => voice.id === current)) {
      select.value = current;
    }
  }

  async function saveLucylabSettings() {
    const keyInput = $('#lucylabKey');
    const payload = {
      api_key: keyInput ? keyInput.value.trim() : '',
    };
    setStatus('Đang lưu cấu hình LucyLab...', 'warn');
    try {
      const response = await fetch('/api/tts/lucylab/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      Object.assign(settings, data.settings || {});
      if (keyInput) {
        keyInput.value = '';
        keyInput.placeholder = 'Đã lưu key';
      }
      populateLucylabVoices();
      setStatus('Đã lưu cấu hình LucyLab trong config local.', 'good');
    } catch (error) {
      setStatus(error.message || String(error), 'bad');
    }
  }

  async function addLucylabVoice() {
    const idInput = $('#lucylabVoiceId');
    const nameInput = $('#lucylabVoiceName');
    const voiceId = idInput ? idInput.value.trim() : '';
    const name = nameInput ? nameInput.value.trim() : '';
    if (!voiceId) {
      setStatus('Hãy nhập Voice ID LucyLab trước khi thêm.', 'bad');
      return;
    }
    setStatus('Đang thêm voice LucyLab...', 'warn');
    try {
      const response = await fetch('/api/tts/lucylab/voices', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: voiceId, name }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      Object.assign(settings, data.settings || {});
      populateLucylabVoices(voiceId);
      if (idInput) idInput.value = '';
      if (nameInput) nameInput.value = '';
      setStatus('Đã thêm voice LucyLab.', 'good');
    } catch (error) {
      setStatus(error.message || String(error), 'bad');
    }
  }

  async function deleteLucylabVoice() {
    const select = $('#lucylabVoiceSelect');
    const voiceId = select ? select.value : '';
    if (!voiceId) {
      setStatus('Chưa chọn voice LucyLab để xoá.', 'bad');
      return;
    }
    setStatus('Đang xoá voice LucyLab...', 'warn');
    try {
      const response = await fetch('/api/tts/lucylab/voices/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: voiceId }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      Object.assign(settings, data.settings || {});
      populateLucylabVoices();
      setStatus('Đã xoá voice LucyLab.', 'good');
    } catch (error) {
      setStatus(error.message || String(error), 'bad');
    }
  }

  async function generateProject() {
    const button = $('#generateProject');
    const idea = ($('#ideaInput')?.value || '').trim();
    const sourceUrl = ($('#sourceUrlInput')?.value || '').trim();
    const projectName = ($('#projectNameInput')?.value || '').trim();
    const workflowPack = ($('#workflowPackInput')?.value || 'auto').trim();
    const visualTemplate = ($('#visualTemplateInput')?.value || 'auto').trim();
    const templatePack = ($('#templatePackInput')?.value || 'auto').trim();
    const motionPack = ($('#motionPackInput')?.value || 'auto').trim();
    if (!idea && !sourceUrl) {
      setCreateStatus('Hãy nhập ý tưởng hoặc URL nguồn.', 'bad');
      return;
    }
    if (button) button.disabled = true;
    setCreateStatus('AI đang đọc workflow và dựng project 7 slide...', 'warn');
    try {
      const response = await fetch('/api/ai/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          idea,
          source_url: sourceUrl,
          project_name: projectName,
          workflow_pack: workflowPack,
          visual_template: visualTemplate,
          template_pack: templatePack,
          motion_pack: motionPack,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      const targetProject = data.project_name || data.project?.name;
      const workflowLabel = data.workflow_label ? ` • ${data.workflow_label}` : '';
      const visualLabel = data.visual_template_label ? ` • ${data.visual_template_label}` : '';
      setCreateStatus(data.validation_ok ? `Đã tạo project và validate PASS${workflowLabel}${visualLabel}.` : `Đã tạo project nhưng validate cần kiểm tra${workflowLabel}${visualLabel}.`, data.validation_ok ? 'good' : 'warn');
      if (targetProject) {
        window.location.href = `/?project=${encodeURIComponent(targetProject)}`;
      }
    } catch (error) {
      setCreateStatus(error.message || String(error), 'bad');
    } finally {
      if (button) button.disabled = false;
    }
  }

  function initVisualTemplateCards() {
    const input = $('#visualTemplateInput');
    const cards = $all('[data-visual-template]');
    if (!input || !cards.length) return;
    cards.forEach((card) => {
      card.addEventListener('click', () => {
        const value = card.dataset.visualTemplate || 'auto';
        input.value = value;
        cards.forEach((item) => item.classList.toggle('active', item === card));
      });
    });
  }

  function setSelectedProject(projectName, updateUrl = true) {
    const project = projectMap.get(projectName);
    if (!project) {
      setStatus('Chưa có dự án slide nào để render.', 'bad');
      return;
    }

    state.project = project.name;
    state.outputUrl = project.output_url || project.video_url || `/slide/${encodeURIComponent(project.name)}/output/final_video.mp4`;
    state.previewMode = 'slide';

    const select = $('#projectSelect');
    if (select) select.value = project.name;

    const selectedName = $('#selectedName');
    if (selectedName) selectedName.textContent = project.name;

    const selectedPath = $('#selectedPath');
    if (selectedPath) selectedPath.textContent = shortPath(project.path || `slide/${project.name}`);

    const selectedBadge = $('#selectedBadge');
    if (selectedBadge) selectedBadge.textContent = `${project.script_count || '?'} slide`;

    const previewLink = $('#previewLink');
    if (previewLink) previewLink.href = project.preview_url || project.url;

    const existingVideoLink = $('#existingVideoLink');
    if (existingVideoLink) {
      existingVideoLink.href = project.video_url || state.outputUrl;
      existingVideoLink.hidden = !project.video_url;
    }

    const videoLink = $('#videoLink');
    if (videoLink) {
      videoLink.href = project.video_url || state.outputUrl;
      videoLink.hidden = true;
    }

    $all('.project-row[data-project]').forEach((row) => row.classList.toggle('selected', row.dataset.project === project.name));
    $all('.select-btn').forEach((button) => button.classList.toggle('active', button.dataset.project === project.name));
    setPreviewMode(state.previewMode);
    if (isCustomizePaneVisible()) {
      loadCustomizePane();
    }

    if (!state.busy) {
      setStatus('', project.has_script ? 'warn' : 'bad');
      setRenderState('', []);
    }
    if (updateUrl) updateProjectUrl(project.name);
  }

  function markProjectHasOutput(projectName, videoUrl) {
    const project = projectMap.get(projectName);
    if (project) {
      project.video_url = videoUrl;
      project.has_output = true;
    }

    const row = rowForProject(projectName);
    const slot = row ? row.querySelector('.row-video-slot') : null;
    if (slot) {
      slot.textContent = '';
      slot.classList.remove('muted');
      const link = document.createElement('a');
      link.className = 'small-link icon-btn';
      link.href = videoUrl;
      link.target = '_blank';
      link.rel = 'noreferrer';
      link.innerHTML = '<span class="btn-icon">▶</span><span>Mở</span>';
      slot.appendChild(link);
    }

    const existingVideoLink = $('#existingVideoLink');
    if (existingVideoLink && state.project === projectName) {
      existingVideoLink.href = videoUrl;
      existingVideoLink.hidden = false;
    }
    if (state.project === projectName) {
      state.previewMode = 'video';
      setPreviewMode('video');
    }
  }

  function markProjectOutputDeleted(projectName) {
    const project = projectMap.get(projectName);
    if (project) {
      project.video_url = null;
      project.has_output = false;
    }

    const row = rowForProject(projectName);
    const slot = row ? row.querySelector('.row-video-slot') : null;
    if (slot) {
      slot.textContent = '';
      slot.classList.remove('muted');
      const disabled = document.createElement('span');
      disabled.className = 'icon-btn disabled';
      disabled.innerHTML = '<span class="btn-icon">▶</span><span>Mở</span>';
      slot.appendChild(disabled);
    }

    if (state.project === projectName) {
      const existingVideoLink = $('#existingVideoLink');
      if (existingVideoLink) existingVideoLink.hidden = true;
      const videoLink = $('#videoLink');
      if (videoLink) videoLink.hidden = true;
      state.previewMode = 'slide';
      setPreviewMode('slide');
    }
  }

  async function deleteOutput(projectName) {
    const project = projectMap.get(projectName);
    if (!project) {
      setStatus('Không tìm thấy dự án để xoá output.', 'bad');
      return;
    }

    const confirmed = window.confirm(
      `Xoá toàn bộ thư mục output của "${project.name}"?\n\nHành động này sẽ xoá final_video.mp4 và các file render cache trong slide/${project.name}/output.`
    );
    if (!confirmed) return;

    const buttons = [
      ...$all('.delete-output-btn[data-project]').filter((button) => button.dataset.project === project.name),
      $('#deleteSelectedOutput'),
    ].filter(Boolean);
    buttons.forEach((button) => { button.disabled = true; });
    setStatus(`Đang xoá output của ${project.name}...`, 'warn');

    try {
      const response = await fetch('/api/output/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project: project.name, confirm: true }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);

      markProjectOutputDeleted(project.name);
      setStatus(data.deleted ? `Đã xoá output của ${project.name}.` : `${project.name} chưa có output để xoá.`, 'good');
    } catch (error) {
      setStatus(error.message || String(error), 'bad');
      setRenderState('Không thể xoá output', [error.message || String(error)], 'failed');
    } finally {
      buttons.forEach((button) => { button.disabled = false; });
    }
  }

  async function loadCustomizePane() {
    if (!state.project) return;
    const projectName = state.project;
    const loadToken = ++customizeLoadToken;
    const status = $('#customizeStatus');
    const form = $('#customizeForm');
    
    if (status) { status.textContent = 'Đang tải cấu hình...'; status.hidden = false; }
    if (form) form.hidden = true;
    
    try {
      const response = await fetch('/api/project/config?project=' + encodeURIComponent(projectName));
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      if (loadToken !== customizeLoadToken || state.project !== projectName) return;
      
      const custBgm = $('#custBgm');
      if (custBgm) custBgm.value = data.bgm || 'ambient';
      
      const pColor = $('#custPrimary');
      const pText = $('#custPrimaryText');
      if (pColor) pColor.value = data.primary;
      if (pText) pText.value = data.primary;
      
      const aColor = $('#custAccent');
      const aText = $('#custAccentText');
      if (aColor) aColor.value = data.accent;
      if (aText) aText.value = data.accent;
      
      const dColor = $('#custBgDark');
      const dText = $('#custBgDarkText');
      if (dColor) dColor.value = data.bg_dark;
      if (dText) dText.value = data.bg_dark;
      
      const list = $('#custSlidesList');
      if (list) {
        list.innerHTML = '';
        const mediaMap = new Map((data.media_cues || []).map((cue) => [mediaCueKey(cue.slide, cue.cue), cue]));
        data.scripts.forEach((scriptText, i) => {
          const tValue = data.transitions[i] || 'minimal';
          const rValue = data.reveals[i] || 'ping';
          const sentences = splitCueSentences(scriptText);
          const mediaRows = (sentences.length ? sentences : [scriptText]).map((sentence, cueIndex) => {
            const cue = mediaMap.get(mediaCueKey(i, cueIndex));
            return `
              <div class="media-cue-row" data-slide-index="${i}" data-cue-index="${cueIndex}" data-has-media="${cue ? '1' : '0'}">
                <div class="media-cue-copy">
                  <strong>Câu ${cueIndex + 1}</strong>
                  <span>${escapeHtml(sentence)}</span>
                </div>
                <div class="media-cue-current ${cue ? 'has-media' : ''}">
                  <span>${cue ? escapeHtml(cue.type === 'video' ? 'Video đã gắn' : 'Ảnh đã gắn') : 'Chưa có media'}</span>
                  <small>${cue ? escapeHtml(cue.name || cue.src || '') : 'Hiện đúng lúc câu này được đọc'}</small>
                  ${cue ? '<button class="media-current-remove" type="button"><i class="fa-solid fa-xmark"></i> Gỡ ảnh đã gắn</button>' : ''}
                </div>
                <label class="media-file-btn">
                  <input class="cust-media-file" type="file" accept="image/*,video/*" />
                  <i class="fa-solid fa-image"></i>
                  <span>${cue ? 'Thay media' : 'Thêm media'}</span>
                </label>
                <div class="media-cue-controls">
                  <select class="cust-media-layout">
                    <option value="smart">Smart</option>
                    <option value="wide">Wide</option>
                    <option value="cinematic">Cinematic</option>
                    <option value="square">Square</option>
                    <option value="portrait">Portrait</option>
                  </select>
                  <select class="cust-media-fit">
                    <option value="cover">Khớp khung</option>
                    <option value="contain">Fit toàn ảnh</option>
                  </select>
                  <input class="cust-media-clear" type="hidden" value="0" />
                  <button class="media-clear-btn" type="button" ${cue ? '' : 'disabled'}><i class="fa-solid fa-trash"></i> Xoá</button>
                </div>
              </div>
            `;
          }).join('');
          
          const item = document.createElement('div');
          item.className = 'slide-config-item';
          
          item.innerHTML = `
            <div style="font-weight: bold; margin-bottom: 8px; color: var(--info);">Slide ${i + 1}</div>
            <label class="field" style="margin-bottom: 8px;">
              <span>Script / Kịch bản</span>
              <textarea class="cust-script" rows="2">${escapeHtml(scriptText)}</textarea>
            </label>
            <div style="display: flex; gap: 12px;">
              <label class="field" style="flex: 1;">
                <span>Transition</span>
                <select class="cust-transition">
                  <option value="gong">Gong</option><option value="rise">Rise</option><option value="bass">Bass</option><option value="chime">Chime</option><option value="sweep">Sweep</option><option value="boom">Boom</option><option value="alarm">Alarm</option><option value="chord">Chord</option><option value="ascending">Ascending</option><option value="retro">Retro</option><option value="minimal">Minimal</option><option value="dramatic">Dramatic</option>
                </select>
              </label>
              <label class="field" style="flex: 1;">
                <span>Reveal</span>
                <select class="cust-reveal">
                  <option value="ping">Ping</option><option value="pop">Pop</option><option value="chime">Chime</option><option value="click">Click</option><option value="bubble">Bubble</option><option value="woosh">Woosh</option><option value="sparkle">Sparkle</option><option value="drop">Drop</option><option value="tick">Tick</option><option value="bell">Bell</option><option value="blip">Blip</option><option value="snap">Snap</option>
                </select>
              </label>
            </div>
            <div class="media-cue-box">
              <div class="media-cue-head">
                <span>Media theo thoại</span>
                <small>Ảnh/video sẽ hiện theo từng câu voiceover</small>
              </div>
              ${mediaRows}
            </div>
          `;
          item.querySelector('.cust-transition').value = tValue;
          item.querySelector('.cust-reveal').value = rValue;
          item.querySelectorAll('.media-cue-row').forEach((row) => {
            const cue = mediaMap.get(mediaCueKey(i, Number(row.dataset.cueIndex)));
            if (cue) {
              const layout = row.querySelector('.cust-media-layout');
              const fit = row.querySelector('.cust-media-fit');
              if (layout) layout.value = cue.layout || 'smart';
              if (fit) fit.value = cue.fit || 'cover';
            }
            const fileInput = row.querySelector('.cust-media-file');
            const fileLabel = row.querySelector('.media-file-btn span');
            const current = row.querySelector('.media-cue-current');
            const currentTitle = current?.querySelector('span');
            const currentDetail = current?.querySelector('small');
            const clearInput = row.querySelector('.cust-media-clear');
            const clearBtn = row.querySelector('.media-clear-btn');
            const inlineRemoveBtn = row.querySelector('.media-current-remove');
            const markMediaForRemoval = () => {
              if (fileInput) fileInput.value = '';
              row.classList.remove('has-selected-file');
              row.classList.add('is-clearing');
              row.dataset.hasMedia = '1';
              if (clearInput) clearInput.value = '1';
              if (fileLabel) fileLabel.textContent = 'Thêm media';
              current?.classList.remove('has-media');
              if (currentTitle) currentTitle.textContent = 'Sẽ xoá media';
              if (currentDetail) currentDetail.textContent = 'Bấm Lưu cấu hình để áp dụng';
              if (clearBtn) clearBtn.disabled = true;
              if (inlineRemoveBtn) inlineRemoveBtn.hidden = true;
            };
            fileInput?.addEventListener('change', () => {
              const file = fileInput.files?.[0];
              if (!file) return;
              row.classList.remove('is-clearing');
              row.classList.add('has-selected-file');
              row.dataset.hasMedia = '1';
              if (clearInput) clearInput.value = '0';
              if (clearBtn) clearBtn.disabled = false;
              if (fileLabel) fileLabel.textContent = 'Đổi file khác';
              current?.classList.add('has-media');
              if (currentTitle) currentTitle.textContent = file.type.startsWith('video/') ? 'Video mới' : 'Ảnh mới';
              if (currentDetail) currentDetail.textContent = file.name;
              if (inlineRemoveBtn) inlineRemoveBtn.hidden = false;
            });
            clearBtn?.addEventListener('click', markMediaForRemoval);
            inlineRemoveBtn?.addEventListener('click', markMediaForRemoval);
          });
          list.appendChild(item);
        });
      }
      
      if (status) status.hidden = true;
      if (form) form.hidden = false;
      
    } catch (err) {
      if (loadToken !== customizeLoadToken || state.project !== projectName) return;
      if (status) { status.textContent = 'Lỗi tải: ' + err.message; status.className = 'status bad'; }
    }
  }

  async function saveCustomizePane(andRender = false) {
    if (!state.project) return;
    const btn1 = $('#saveCustomizeBtn');
    const btn2 = $('#renderAfterCustomizeBtn');
    if (btn1) btn1.disabled = true;
    if (btn2) btn2.disabled = true;
    
    const status = $('#customizeStatus');
    if (status) { status.textContent = 'Đang lưu...'; status.hidden = false; status.className = 'status warn'; }
    
    try {
      const payload = {
        project: state.project,
        bgm: $('#custBgm')?.value || 'ambient',
        primary: $('#custPrimaryText')?.value || '#00e676',
        accent: $('#custAccentText')?.value || '#ffab40',
        bg_dark: $('#custBgDarkText')?.value || '#030807',
        scripts: [],
        transitions: [],
        reveals: [],
        media_cues: [],
      };
      
      $all('.slide-config-item').forEach(item => {
        payload.scripts.push(item.querySelector('.cust-script').value);
        payload.transitions.push(item.querySelector('.cust-transition').value);
        payload.reveals.push(item.querySelector('.cust-reveal').value);
      });

      for (const row of $all('.media-cue-row')) {
        const file = row.querySelector('.cust-media-file')?.files?.[0];
        const clear = row.querySelector('.cust-media-clear')?.value === '1';
        const hasMedia = row.dataset.hasMedia === '1';
        if (!file && !clear && !hasMedia) continue;
        if (file && file.size > MAX_AUDIO_BYTES) throw new Error('File media lớn hơn 200 MB.');
        const cue = {
          slide: Number(row.dataset.slideIndex || 0),
          cue: Number(row.dataset.cueIndex || 0),
          layout: row.querySelector('.cust-media-layout')?.value || 'smart',
          fit: row.querySelector('.cust-media-fit')?.value || 'cover',
          clear,
        };
        if (file && !clear) cue.file = await fileToMediaPayload(file);
        payload.media_cues.push(cue);
      }
      
      const response = await fetch('/api/project/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      
      if (status) { status.textContent = 'Đã lưu cấu hình!'; status.className = 'status good'; }
      updatePreviewForProject(currentProject());
      refreshSlidePreview();
      
      if (andRender) {
        setWorkspacePane('render');
        startRender();
      }
    } catch (err) {
      if (status) { status.textContent = 'Lỗi lưu: ' + err.message; status.className = 'status bad'; }
    } finally {
      if (btn1) btn1.disabled = false;
      if (btn2) btn2.disabled = false;
    }
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || '');
        resolve(result.includes(',') ? result.split(',', 2)[1] : result);
      };
      reader.onerror = () => reject(reader.error || new Error('Không đọc được file audio.'));
      reader.readAsDataURL(file);
    });
  }

  async function startRender() {
    const startButton = $('#startRender');
    const videoLink = $('#videoLink');
    if (startButton) startButton.disabled = true;
    if (videoLink) videoLink.hidden = true;
    state.busy = true;
    setRenderState('Đang chuẩn bị render', ['Kiểm tra project và thông số render.']);
    scrollToRenderState();

    try {
      const project = currentProject();
      if (!project) throw new Error('Vui lòng chọn một dự án slide trước.');

      const payload = {
        project: project.name,
        engine: state.engine,
        speed: Number($('#renderSpeed').value || 1.1),
      };

      if (state.engine === 'elevenlabs') {
        const file = $('#elevenFile').files[0];
        if (!file) throw new Error('Vui lòng chọn file audio ElevenLabs trước.');
        if (file.size > MAX_AUDIO_BYTES) throw new Error('File audio lớn hơn 200 MB.');
        setRenderState('Đang chuẩn bị render', [`Đang nạp file audio: ${file.name}`]);
        payload.audio = {
          name: file.name,
          data: await fileToBase64(file),
        };
      } else if (state.engine === 'edgetts') {
        payload.voice = $('#edgeVoice').value.trim() || 'vi-VN-HoaiMyNeural';
        payload.force = $('#edgeForce').checked;
      } else if (state.engine === 'lucylab') {
        const voiceId = $('#lucylabVoiceSelect')?.value || '';
        if (!voiceId) throw new Error('Hãy thêm và chọn một LucyLab Voice ID trước.');
        payload.voice_id = voiceId;
        payload.force = $('#lucylabForce')?.checked || false;
      } else {
        throw new Error('Engine render không hợp lệ.');
      }

      const response = await fetch('/api/render', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);

      state.jobId = data.id;
      const progress = renderProgressForJob(data);
      setStatus(`Đã bắt đầu job render: ${data.id}`, 'good');
      setRenderState(renderTitle(progress.title, data), [progress.log]);
      await pollJob();
      if (state.pollTimer) window.clearInterval(state.pollTimer);
      state.pollTimer = window.setInterval(pollJob, 1500);
    } catch (error) {
      state.busy = false;
      setStatus(error.message || String(error), 'bad');
      setRenderState('Không thể bắt đầu render', [error.message || String(error)], 'failed');
      if (startButton) startButton.disabled = false;
    }
  }

  async function pollJob() {
    if (!state.jobId) return;
    const startButton = $('#startRender');
    const videoLink = $('#videoLink');

    try {
      const response = await fetch(`/api/jobs/${state.jobId}`, { cache: 'no-store' });
      const job = await response.json();
      if (!response.ok) throw new Error(job.error || `HTTP ${response.status}`);

      const progress = renderProgressForJob(job);
      if (job.status === 'done') {
        if (state.pollTimer) window.clearInterval(state.pollTimer);
        state.pollTimer = null;
        state.busy = false;
        if (startButton) startButton.disabled = false;
        const finalUrl = job.video_url || state.outputUrl;
        setStatus('Render hoàn tất. final_video.mp4 đã sẵn sàng.', 'good');
        setRenderState(renderTitle(progress.title, job), [progress.log], 'done');
        if (videoLink) {
          videoLink.href = finalUrl;
          videoLink.hidden = false;
        }
        markProjectHasOutput(job.project || state.project, finalUrl);
      } else if (job.status === 'failed') {
        if (state.pollTimer) window.clearInterval(state.pollTimer);
        state.pollTimer = null;
        state.busy = false;
        if (startButton) startButton.disabled = false;
        setStatus('Render thất bại.', 'bad');
        setRenderState(renderTitle(progress.title, job), [progress.log], 'failed');
      } else {
        setStatus(job.status === 'queued' ? 'Render đang chờ xử lý...' : 'Render đang chạy...', 'warn');
        setRenderState(renderTitle(progress.title, job), [progress.log]);
      }
    } catch (error) {
      if (state.pollTimer) window.clearInterval(state.pollTimer);
      state.pollTimer = null;
      state.busy = false;
      if (startButton) startButton.disabled = false;
      setStatus(error.message || String(error), 'bad');
      setRenderState('Lỗi khi đọc trạng thái render', [error.message || String(error)], 'failed');
    }
  }

  $all('[data-engine]').forEach((button) => {
    button.addEventListener('click', () => setEngine(button.dataset.engine));
  });

  $all('[data-workspace-pane]').forEach((button) => {
    button.addEventListener('click', () => setWorkspacePane(button.dataset.workspacePane));
  });

  $all('[data-preview-mode]').forEach((button) => {
    button.addEventListener('click', () => setPreviewMode(button.dataset.previewMode));
  });

  const pausePreviewAudioButton = $('#pausePreviewAudio');
  if (pausePreviewAudioButton) {
    pausePreviewAudioButton.addEventListener('click', togglePreviewAudioPause);
  }

  const slidePreviewFrame = $('#slidePreview');
  if (slidePreviewFrame) {
    slidePreviewFrame.addEventListener('load', () => {
      window.setTimeout(() => {
        if (state.previewPaused) applyPreviewPauseState();
      }, 80);
    });
  }

  $all('.speed-preset[data-speed]').forEach((button) => {
    button.addEventListener('click', () => {
      const speedInput = $('#renderSpeed');
      if (speedInput) speedInput.value = button.dataset.speed;
      syncSpeedPresets();
    });
  });

  const speedInput = $('#renderSpeed');
  if (speedInput) speedInput.addEventListener('input', syncSpeedPresets);

  const projectSelect = $('#projectSelect');
  if (projectSelect) {
    projectSelect.addEventListener('change', () => setSelectedProject(projectSelect.value));
  }

  $all('.select-btn').forEach((button) => {
    button.addEventListener('click', () => setSelectedProject(button.dataset.project));
  });

  $all('.delete-output-btn[data-project]').forEach((button) => {
    button.addEventListener('click', () => deleteOutput(button.dataset.project));
  });

  const deleteSelectedOutput = $('#deleteSelectedOutput');
  if (deleteSelectedOutput) {
    deleteSelectedOutput.addEventListener('click', () => deleteOutput(state.project));
  }

  const refreshProjects = $('#refreshProjects');
  if (refreshProjects) {
    refreshProjects.addEventListener('click', () => window.location.reload());
  }

  const chooseStorage = $('#chooseStorage');
  if (chooseStorage) {
    chooseStorage.addEventListener('click', chooseStorageRoot);
  }

  const defaultStorage = $('#defaultStorage');
  if (defaultStorage) {
    defaultStorage.addEventListener('click', () => setStorageRoot(defaultStorage.dataset.path || settings.default_storage_root));
  }

  const saveGeminiKeyButton = $('#saveGeminiKey');
  if (saveGeminiKeyButton) {
    saveGeminiKeyButton.addEventListener('click', saveGeminiKey);
  }

  const generateProjectButton = $('#generateProject');
  if (generateProjectButton) {
    generateProjectButton.addEventListener('click', generateProject);
  }

  const saveBrandButton = $('#saveBrandKit');
  if (saveBrandButton) {
    saveBrandButton.addEventListener('click', saveBrandKit);
  }

  ['#brandHandleInput', '#brandNameInput'].forEach((selector) => {
    const input = $(selector);
    if (input) input.addEventListener('input', () => updateBrandPreview());
  });

  const brandLogoFile = $('#brandLogoFile');
  if (brandLogoFile) {
    brandLogoFile.addEventListener('change', () => {
      const file = brandLogoFile.files?.[0];
      updateBrandPreview(file ? URL.createObjectURL(file) : '');
    });
  }

  const saveLucylabButton = $('#saveLucylabSettings');
  if (saveLucylabButton) {
    saveLucylabButton.addEventListener('click', saveLucylabSettings);
  }

  const addLucylabButton = $('#addLucylabVoice');
  if (addLucylabButton) {
    addLucylabButton.addEventListener('click', addLucylabVoice);
  }

  const deleteLucylabButton = $('#deleteLucylabVoice');
  if (deleteLucylabButton) {
    deleteLucylabButton.addEventListener('click', deleteLucylabVoice);
  }

  $all('.project-row[data-project]').forEach((row) => {
    row.addEventListener('click', (event) => {
      if (event.target.closest('a, button')) return;
      setSelectedProject(row.dataset.project);
    });
  });

  const startButton = $('#startRender');
  if (startButton) startButton.addEventListener('click', startRender);

  const saveCustomizeBtn = $('#saveCustomizeBtn');
  if (saveCustomizeBtn) saveCustomizeBtn.addEventListener('click', () => saveCustomizePane(false));

  const renderAfterCustomizeBtn = $('#renderAfterCustomizeBtn');
  if (renderAfterCustomizeBtn) {
    renderAfterCustomizeBtn.addEventListener('click', (e) => {
      e.preventDefault();
      saveCustomizePane(true);
    });
  }

  ['Primary', 'Accent', 'BgDark'].forEach(key => {
    const cColor = $('#cust' + key);
    const cText = $('#cust' + key + 'Text');
    if (cColor && cText) {
      cColor.addEventListener('input', () => { cText.value = cColor.value; });
      cText.addEventListener('input', () => { 
        if (/^#[0-9A-F]{6}$/i.test(cText.value)) cColor.value = cText.value; 
      });
    }
  });

  const urlParams = new URLSearchParams(window.location.search);
  const initialFromUrl = urlParams.get('project');
  const initialProject = window.__INITIAL_PROJECT__ || initialFromUrl || projects[0]?.name;
  initLayoutResizers();
  initVisualTemplateCards();
  if (initialProject) setSelectedProject(initialProject, false);
  setWorkspacePane(urlParams.get('pane') || 'render');
  if (['elevenlabs', 'edgetts', 'lucylab'].includes(urlParams.get('engine'))) {
    setEngine(urlParams.get('engine'));
  }
  populateLucylabVoices();
  updateBrandPreview();
  syncSpeedPresets();
  syncPreviewPauseButton();
})();
