 'use strict';
let wallpaperUrl;
async function loadWallpaper(){
  try{
    const response=await fetch('/api/wallpaper');
    if(!response.ok){const data=await response.json();throw new Error(data.error||'Không đọc được hình nền.');}
    const url=URL.createObjectURL(await response.blob());
    document.documentElement.style.setProperty('--desktop-wallpaper',`url("${url}")`);
    document.documentElement.dataset.wallpaper='ready';
    if(wallpaperUrl)URL.revokeObjectURL(wallpaperUrl);
    wallpaperUrl=url;
  }catch(error){
    document.documentElement.dataset.wallpaper='unavailable';
    document.getElementById('notice').textContent=error.message+' Đang dùng nền dự phòng.';
  }
}
// Theme changes are independent of camera state and persist on this browser.
(function setupTheme(){
  const systemTheme=matchMedia('(prefers-color-scheme: dark)');
  const buttons=[...document.querySelectorAll('[data-theme-choice]')];
  function apply(choice){
    document.documentElement.dataset.preference=choice;
    if(choice==='system' && !window.irisNativeGlass)loadWallpaper();
    if(window.irisNativeGlass){
      document.documentElement.dataset.nativeGlass='true';
      window.pywebview?.api?.glass?.(choice==='system');
    }
    document.documentElement.dataset.theme=choice==='system'?(systemTheme.matches?'dark':'light'):choice;
    buttons.forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.themeChoice===choice)));
  }
  buttons.forEach(button=>button.addEventListener('click',()=>{
    const choice=button.dataset.themeChoice;
    try{localStorage.setItem('iris-theme',choice);}catch(_){}
    apply(choice);
  }));
  systemTheme.addEventListener('change',()=>{
    if(document.documentElement.dataset.preference==='system')apply('system');
  });
  apply(document.documentElement.dataset.preference||'dark');
})();
const $ = id => document.getElementById(id);
const directionNames = {THANG:'Nhìn thẳng',TRAI:'Liếc trái',PHAI:'Liếc phải',LEN:'Liếc lên',XUONG:'Liếc xuống'};
const eyeActionNames = {OPEN:'Mở hai mắt',LEFT:'Nháy mắt trái',RIGHT:'Nháy mắt phải',BOTH:'Nhắm cả hai mắt'};
const eyeGestures = {SELECT:'Nháy hai mắt','HOLD BOTH':'Nhắm giữ hai mắt','WINK LEFT':'Nháy mắt trái','WINK RIGHT':'Nháy mắt phải'};
const statusNames = {
  STOPPED:'Camera đang tắt', STARTING:'Đang kết nối…', PAUSED:'Đang tạm dừng',
  ACTIVE:'Đang nhận lệnh', CALIBRATING:'Đang hiệu chuẩn', FACE_SCAN:'Đang quét Face ID',
  NO_FACE:'Không thấy khuôn mặt', MULTIPLE_FACES:'Có ít nhất 2 người',
  WRONG_FACE:'Khuôn mặt chưa khớp', LEGACY_PROFILE:'Cần hiệu chuẩn lại', ERROR:'Cần kiểm tra'
};
const gestures = {PREV:'Liếc trái', NEXT:'Liếc phải', 'SCROLL UP':'Liếc lên',
  'SCROLL DOWN':'Liếc xuống', SELECT:'Nháy hai mắt', 'HOLD BOTH':'Nhắm giữ hai mắt',
  'WINK LEFT':'Nháy mắt trái', 'WINK RIGHT':'Nháy mắt phải'};
const kindGroups = [
  {
    label: 'Video, YouTube & TikTok',
    items: [
      ['youtube_next', 'Video tiếp theo (YouTube)'],
      ['youtube_prev', 'Video trước đó (YouTube)'],
      ['short_next', 'Video tiếp theo (TikTok / Shorts)'],
      ['short_prev', 'Video trước đó (TikTok / Shorts)'],
      ['tiktok_like', 'Thả tim video (TikTok)'],
      ['seek_forward', 'Tua tới video'],
      ['seek_backward', 'Tua lùi video'],
      ['video_play_pause', 'Phát / Tạm dừng (YouTube)'],
      ['video_fullscreen', 'Toàn màn hình video'],
      ['video_mute', 'Tắt / Bật tiếng video'],
    ],
  },
  {
    label: 'Trình duyệt & Trang web',
    items: [
      ['browser_back', 'Quay lại trang trước'],
      ['browser_forward', 'Đi tới trang sau'],
      ['tab_prev', 'Quay lại tab trước'],
      ['tab_next', 'Chuyển tab tiếp theo'],
      ['browser_reload', 'Tải lại trang'],
      ['tab_close', 'Đóng tab hiện tại'],
      ['tab_reopen', 'Mở lại tab vừa đóng'],
    ],
  },
  {
    label: 'Cuộn & Chuột',
    items: [
      ['scroll_up', 'Cuộn lên'],
      ['scroll_down', 'Cuộn xuống'],
      ['page_up', 'Lên một trang (Page Up)'],
      ['page_down', 'Xuống một trang (Page Down)'],
      ['click', 'Bấm chuột trái'],
      ['double_click', 'Bấm đúp chuột'],
      ['right_click', 'Bấm chuột phải'],
    ],
  },
  {
    label: 'Âm thanh & Hệ thống',
    items: [
      ['volume_up', 'Tăng âm lượng'],
      ['volume_down', 'Giảm âm lượng'],
      ['volume_mute', 'Tắt / Bật tiếng hệ thống'],
      ['media_play_pause', 'Phát / Tạm dừng Media'],
      ['app_switch', 'Chuyển ứng dụng'],
      ['screen_lock', 'Khóa màn hình'],
    ],
  },
  {
    label: 'Phím tắt & Khác',
    items: [
      ['keys', 'Phím tắt tùy chỉnh'],
      ['off', 'Tắt cử chỉ'],
    ],
  },
];
const kinds = Object.fromEntries(kindGroups.flatMap(group => group.items));
const PRESET_NAMES = {
  default: 'Mặc định',
  youtube: 'Xem YouTube',
  tiktok: 'Lướt TikTok',
  browser: 'Lướt web',
  reading: 'Đọc tài liệu',
};
const PRESET_IDS = ['default', 'youtube', 'tiktok', 'browser', 'reading'];
const BINDING_PRESETS = {
  default: {
    PREV: { kind: 'keys', keys: ['left'] },
    NEXT: { kind: 'keys', keys: ['right'] },
    'SCROLL UP': { kind: 'scroll_up', amount: 3 },
    'SCROLL DOWN': { kind: 'scroll_down', amount: 3 },
    SELECT: { kind: 'click' },
    'HOLD BOTH': { kind: 'off' },
    'WINK LEFT': { kind: 'off' },
    'WINK RIGHT': { kind: 'off' },
  },
  youtube: {
    PREV: { kind: 'seek_backward', seconds: 10 },
    NEXT: { kind: 'seek_forward', seconds: 10 },
    'SCROLL UP': { kind: 'volume_up', percent: 10 },
    'SCROLL DOWN': { kind: 'volume_down', percent: 10 },
    SELECT: { kind: 'video_play_pause' },
    'HOLD BOTH': { kind: 'video_fullscreen' },
    'WINK LEFT': { kind: 'youtube_prev', mode: 'history' },
    'WINK RIGHT': { kind: 'youtube_next' },
  },
  tiktok: {
    PREV: { kind: 'volume_down', percent: 10 },
    NEXT: { kind: 'volume_up', percent: 10 },
    'SCROLL UP': { kind: 'short_prev' },
    'SCROLL DOWN': { kind: 'short_next' },
    SELECT: { kind: 'click' },
    'HOLD BOTH': { kind: 'video_mute' },
    'WINK LEFT': { kind: 'tiktok_like' },
    'WINK RIGHT': { kind: 'short_next' },
  },
  browser: {
    PREV: { kind: 'browser_back' },
    NEXT: { kind: 'browser_forward' },
    'SCROLL UP': { kind: 'scroll_up', amount: 4 },
    'SCROLL DOWN': { kind: 'scroll_down', amount: 4 },
    SELECT: { kind: 'click' },
    'HOLD BOTH': { kind: 'browser_reload' },
    'WINK LEFT': { kind: 'tab_prev' },
    'WINK RIGHT': { kind: 'tab_next' },
  },
  reading: {
    PREV: { kind: 'page_up' },
    NEXT: { kind: 'page_down' },
    'SCROLL UP': { kind: 'scroll_up', amount: 3 },
    'SCROLL DOWN': { kind: 'scroll_down', amount: 3 },
    SELECT: { kind: 'click' },
    'HOLD BOTH': { kind: 'off' },
    'WINK LEFT': { kind: 'browser_back' },
    'WINK RIGHT': { kind: 'browser_forward' },
  },
};
function actionHint(kind, isMac) {
  const mod = isMac ? '⌘' : 'Ctrl';
  const nav = isMac ? '⌘' : 'Alt';
  const map = {
    youtube_next: 'Shift + N',
    short_next: 'Phím ↓',
    short_prev: 'Phím ↑',
    tiktok_like: 'Phím L',
    video_play_pause: 'Phím K',
    video_fullscreen: 'Phím F',
    video_mute: 'Phím M',
    browser_back: isMac ? '⌘ + [' : 'Alt + ←',
    browser_forward: isMac ? '⌘ + ]' : 'Alt + →',
    tab_prev: 'Ctrl + Shift + Tab',
    tab_next: 'Ctrl + Tab',
    browser_reload: `${mod} + R`,
    tab_close: `${mod} + W`,
    tab_reopen: `${mod} + Shift + T`,
    page_up: 'Page Up',
    page_down: 'Page Down',
    click: 'Chuột trái',
    double_click: 'Nhấp đúp',
    right_click: 'Chuột phải',
    volume_mute: 'Tắt / bật loa',
    media_play_pause: 'Phím Media',
    app_switch: `${nav} + Tab`,
    off: 'Không thao tác',
  };
  return map[kind] || '';
}
let state = null, lastStep = -1, lastCal = false, busy = false;
let lastGestureSeq = null, eyeFlashText = '', eyeFlashUntil = 0;
let renderedProfiles = '', renderedEvents = '';
let draftPresets = null, editingPreset = 'default';
const settings = $('settings');
const profilesDialog = $('profiles-dialog');

async function control(action,value) {
  if (busy) return false;
  busy = true;
  $('control-error').hidden = $('settings-error').hidden = $('profiles-error').hidden = true;
  try {
    const r = await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json','X-Eye-HCI':'1'},body:JSON.stringify({action,value})});
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || 'Không thực hiện được thao tác.');
    await refresh();
    return true;
  } catch(e) {
    const error = profilesDialog.open ? $('profiles-error') : settings.open ? $('settings-error') : $('control-error');
    error.textContent = e.message;
    error.hidden = false;
    if (profilesDialog.open || settings.open) error.scrollIntoView({block:'nearest'});
    if (state) $('real').checked = state.real;
    return false;
  } finally {
    busy = false;
  }
}

for (const action of ['start','stop','pause','resume','calibrate']) $(action).onclick=()=>control(action);
$('retry-eyes').onclick=()=>control('retry_eye_calibration');
$('real').onchange=e=>control('real',e.target.checked);
document.addEventListener('keydown',e=>{if(e.key==='Escape' && !settings.open && !profilesDialog.open)control('pause');});

function mapKeyboardEventToKey(e, allowed) {
  const code = e.code || '';
  let mapped = '';
  if (/^Key[A-Z]$/.test(code)) mapped = code.slice(3).toLowerCase();
  else if (/^Digit[0-9]$/.test(code)) mapped = code.slice(5);
  else if (/^F([1-9]|1[0-2])$/.test(code)) mapped = code.toLowerCase();
  else {
    const table = {
      ArrowLeft:'left', ArrowRight:'right', ArrowUp:'up', ArrowDown:'down',
      Space:'space', Enter:'enter', NumpadEnter:'enter', Escape:'esc', Tab:'tab',
      Backspace:'backspace', Delete:'delete', Insert:'insert', Home:'home', End:'end',
      PageUp:'pageup', PageDown:'pagedown',
      ShiftLeft:'shift', ShiftRight:'shift', ControlLeft:'ctrl', ControlRight:'ctrl',
      AltLeft: allowed.includes('option') ? 'option' : 'alt',
      AltRight: allowed.includes('option') ? 'option' : 'alt',
      MetaLeft: allowed.includes('command') ? 'command' : 'win',
      MetaRight: allowed.includes('command') ? 'command' : 'win',
    };
    mapped = table[code] || table[e.key] || (e.key && e.key.length === 1 ? e.key.toLowerCase() : '');
  }
  return allowed.includes(mapped) ? mapped : '';
}

function cloneData(obj) {
  return JSON.parse(JSON.stringify(obj));
}

function sameBinding(a, b) {
  if (!a || !b || a.kind !== b.kind) return false;
  const keysA = Object.keys(a), keysB = Object.keys(b);
  if (keysA.length !== keysB.length) return false;
  return keysA.every(k => Array.isArray(a[k])
    ? Array.isArray(b[k]) && a[k].length === b[k].length && a[k].every((v, i) => v === b[k][i])
    : a[k] === b[k]);
}

function updateAutoPresetUI() {
  const autoOn = $('auto-preset').checked;
  $('auto-preset-desc').textContent = autoOn
    ? 'Đang bật: tự chuyển sang Xem YouTube khi mở YouTube, Lướt TikTok khi mở TikTok/Shorts/Reels, Lướt web khi duyệt web, Đọc tài liệu khi mở PDF/văn bản và Mặc định cho ứng dụng khác.'
    : 'Đang tắt: luôn dùng cố định mẫu đang chọn ở tab bên dưới cho mọi ứng dụng. Bật công tắc để tự động đổi mẫu.';
  const isMac = (state?.platform || '') === 'darwin';
  const axTrusted = state?.detected_context ? state.detected_context.ax_trusted !== false : true;
  $('auto-preset-ax-hint').hidden = !(autoOn && isMac && !axTrusted);
}

function syncPresetHighlight() {
  if (draftPresets && editingPreset) {
    draftPresets[editingPreset] = draftBindings();
  }
  const savedPresets = state?.presets || BINDING_PRESETS;
  document.querySelectorAll('.preset-tab[data-preset]').forEach(btn => {
    const id = btn.dataset.preset;
    const isSelected = id === editingPreset;
    btn.setAttribute('aria-selected', String(isSelected));
    const dirty = Boolean(draftPresets && savedPresets[id] && !Object.keys(gestures).every(
      g => sameBinding(draftPresets[id][g], savedPresets[id][g])
    ));
    btn.classList.toggle('dirty', dirty);
    const liveActive = Boolean(state?.auto_preset && state?.effective_preset === id);
    btn.classList.toggle('live', liveActive);
    btn.title = liveActive ? `${PRESET_NAMES[id]} (đang tự nhận diện)` : PRESET_NAMES[id];
  });
}

function fillBindings(bindings) {
  const allowedKeys = state.key_options || [];
  const isMac = (state.platform || '') === 'darwin';
  const seekLimits = state.seek_limits || { min: 5, max: 120, step: 5, default: 10 };
  const volumeLimits = state.volume_limits || { min: 1, max: 50, default: 10 };
  $('binding-rows').replaceChildren(...Object.entries(gestures).map(([gesture, name], index)=>{
    const binding = bindings[gesture] || { kind: 'off' };
    const row = document.createElement('div');
    row.className = 'binding-row';
    row.dataset.gesture = gesture;
    const action = document.createElement('select');
    action.id = `binding-${index}`;
    const label = document.createElement('label');
    label.htmlFor = action.id;
    label.textContent = name;
    action.replaceChildren(...kindGroups.map(group => {
      const items = group.items.filter(([kind]) => kind !== 'screen_lock' || state.screen_lock_gestures.includes(gesture));
      const optgroup = document.createElement('optgroup');
      optgroup.label = group.label;
      optgroup.append(...items.map(([kind, text]) => new Option(text, kind)));
      return optgroup;
    }));
    action.value = binding.kind;

    const detail = document.createElement('input');
    detail.autocomplete = 'off';
    const stepDownBtn = document.createElement('button');
    stepDownBtn.type = 'button';
    stepDownBtn.className = 'binding-step';
    stepDownBtn.textContent = '−';
    const stepUpBtn = document.createElement('button');
    stepUpBtn.type = 'button';
    stepUpBtn.className = 'binding-step';
    stepUpBtn.textContent = '+';
    const unitEl = document.createElement('span');
    unitEl.className = 'binding-unit';
    const clearKeyBtn = document.createElement('button');
    clearKeyBtn.type = 'button';
    clearKeyBtn.className = 'quiet binding-clear';
    clearKeyBtn.textContent = 'Xóa';
    clearKeyBtn.title = 'Xóa tổ hợp phím để nhập lại';
    clearKeyBtn.onclick = () => {
      detail.value = '';
      detail.setCustomValidity('');
      detail.focus();
      syncPresetHighlight();
    };
    const keyWrap = document.createElement('div');
    keyWrap.className = 'binding-key-wrap';
    keyWrap.append(stepDownBtn, detail, stepUpBtn, unitEl, clearKeyBtn);

    const fields = document.createElement('div');
    fields.className = 'binding-detail';

    const lockTime = document.createElement('select');
    lockTime.dataset.lockTime = '';
    lockTime.setAttribute('aria-label',`${name} · Thời gian giữ để khóa màn hình`);
    lockTime.replaceChildren(...state.screen_lock_times.map(seconds=>new Option(`Giữ ${seconds} giây`,seconds)));
    lockTime.value = binding.hold_seconds ?? state.screen_lock_default;

    const ytPrevMode = document.createElement('select');
    ytPrevMode.dataset.youtubePrevMode = '';
    ytPrevMode.setAttribute('aria-label', `${name} · Chế độ quay lại video trước`);
    ytPrevMode.replaceChildren(
      new Option(isMac ? 'Video vừa xem (⌘+[)' : 'Video vừa xem (Alt+←)', 'history'),
      new Option('Trong playlist (Shift+P)', 'playlist'),
    );
    ytPrevMode.value = binding.mode ?? 'history';

    const badge = document.createElement('span');
    badge.className = 'binding-badge';

    function stepNumber(delta) {
      const min = Number(detail.min) || 1;
      const max = Number(detail.max) || 30;
      const isVol = action.value === 'volume_up' || action.value === 'volume_down';
      const step = isVol ? 5 : (Number(detail.step) || 1);
      const base = Number.isFinite(detail.valueAsNumber) ? detail.valueAsNumber : min;
      let next;
      if (isVol) {
        if (delta > 0) next = base < step ? step : Math.floor(base / step + 1) * step;
        else next = base <= step ? min : Math.ceil(base / step - 1) * step;
      } else {
        next = Math.round((base + delta * step) / step) * step;
      }
      next = Math.max(min, Math.min(max, next));
      detail.value = String(next);
      detail.setCustomValidity('');
      syncPresetHighlight();
    }
    stepDownBtn.onclick = () => stepNumber(-1);
    stepUpBtn.onclick = () => stepNumber(1);

    detail.addEventListener('keydown', e => {
      if (action.value !== 'keys') return;
      e.preventDefault();
      e.stopPropagation();
      if (e.repeat) return;
      const captured = mapKeyboardEventToKey(e, allowedKeys);
      if (!captured) {
        detail.setCustomValidity('Phím này chưa được hỗ trợ. Hãy nhấn Command, Shift, Ctrl, Option, chữ, số, mũi tên, Space, Enter, Esc hoặc F1–F12.');
        detail.reportValidity();
        return;
      }
      const existing = detail.value.split('+').map(k => k.trim()).filter(Boolean);
      detail.setCustomValidity('');
      if (existing.includes(captured)) return;
      if (existing.length >= 4) {
        detail.setCustomValidity('Tổ hợp có tối đa 4 phím. Bấm Xóa để nhập lại.');
        detail.reportValidity();
        return;
      }
      detail.value = [...existing, captured].join('+');
      syncPresetHighlight();
    });
    detail.oninput = () => {
      detail.setCustomValidity('');
      syncPresetHighlight();
    };
    detail.addEventListener('invalid', () => {
      if (action.value.startsWith('seek_')) {
        detail.setCustomValidity(`Số giây tua phải là bội số của ${seekLimits.step}, từ ${seekLimits.min} đến ${seekLimits.max} giây.`);
      } else if (action.value === 'volume_up' || action.value === 'volume_down') {
        detail.setCustomValidity(`Mức thay đổi âm lượng phải là số nguyên từ ${volumeLimits.min} đến ${volumeLimits.max}%.`);
      } else if (action.value.startsWith('scroll_')) {
        detail.setCustomValidity('Mức cuộn phải là số nguyên từ 1 đến 30.');
      }
    });
    lockTime.onchange = syncPresetHighlight;
    ytPrevMode.onchange = syncPresetHighlight;
    fields.append(keyWrap, lockTime, ytPrevMode, badge);

    function showDetail(value) {
      const kind = action.value;
      const isKeys = kind === 'keys';
      const isScroll = kind.startsWith('scroll_');
      const isSeek = kind.startsWith('seek_');
      const isVolume = kind === 'volume_up' || kind === 'volume_down';
      const isLock = kind === 'screen_lock';
      const isYtPrev = kind === 'youtube_prev';
      const isNumeric = isScroll || isSeek || isVolume;
      const hasControl = isKeys || isNumeric || isLock || isYtPrev;

      fields.hidden = false;
      lockTime.hidden = !isLock;
      ytPrevMode.hidden = !isYtPrev;
      keyWrap.hidden = !isKeys && !isNumeric;
      clearKeyBtn.hidden = !isKeys;
      stepDownBtn.hidden = !isNumeric;
      stepUpBtn.hidden = !isNumeric;
      unitEl.hidden = !isNumeric;
      badge.hidden = hasControl;
      badge.textContent = hasControl ? '' : actionHint(kind, isMac);

      detail.required = !keyWrap.hidden;
      detail.readOnly = isKeys;
      detail.setCustomValidity('');
      detail.type = isNumeric ? 'number' : 'text';
      if (isSeek) {
        detail.min = String(seekLimits.min);
        detail.max = String(seekLimits.max);
        detail.step = String(seekLimits.step);
        unitEl.textContent = 'giây';
        stepDownBtn.title = `Giảm ${seekLimits.step} giây`;
        stepUpBtn.title = `Tăng ${seekLimits.step} giây`;
        stepDownBtn.setAttribute('aria-label', `${name} · Giảm ${seekLimits.step} giây`);
        stepUpBtn.setAttribute('aria-label', `${name} · Tăng ${seekLimits.step} giây`);
        detail.setAttribute('aria-label', `${name} · Số giây tua`);
        detail.value = value ?? String(seekLimits.default);
      } else if (isVolume) {
        detail.min = String(volumeLimits.min);
        detail.max = String(volumeLimits.max);
        detail.step = '1';
        unitEl.textContent = '%';
        stepDownBtn.title = 'Giảm 5%';
        stepUpBtn.title = 'Tăng 5%';
        stepDownBtn.setAttribute('aria-label', `${name} · Giảm 5%`);
        stepUpBtn.setAttribute('aria-label', `${name} · Tăng 5%`);
        detail.setAttribute('aria-label', `${name} · Mức thay đổi âm lượng (%)`);
        detail.value = value ?? String(volumeLimits.default);
      } else if (isScroll) {
        detail.min = '1';
        detail.max = '30';
        detail.step = '1';
        unitEl.textContent = 'nấc';
        stepDownBtn.title = 'Giảm 1 nấc cuộn';
        stepUpBtn.title = 'Tăng 1 nấc cuộn';
        stepDownBtn.setAttribute('aria-label', `${name} · Giảm 1 nấc cuộn`);
        stepUpBtn.setAttribute('aria-label', `${name} · Tăng 1 nấc cuộn`);
        detail.setAttribute('aria-label', `${name} · Mức cuộn`);
        detail.value = value ?? '3';
      } else {
        detail.min = '';
        detail.max = '';
        detail.step = '';
        detail.maxLength = 60;
        detail.placeholder = isKeys ? 'Nhấn lần lượt từng phím…' : '';
        detail.setAttribute('aria-label', `${name} · Tổ hợp phím tắt`);
        detail.value = value ?? '';
      }
    }
    action.onchange = () => {
      showDetail();
      syncPresetHighlight();
    };
    showDetail(binding.keys?.join('+') ?? binding.seconds ?? binding.percent ?? binding.amount);
    row.append(label, action, fields);
    return row;
  }));
  syncPresetHighlight();
}

function draftBindings() {
  return Object.fromEntries([...$('binding-rows').children].map(row=>{
    const action = row.querySelector(':scope > select');
    const detail = row.querySelector('input');
    const kind = action.value;
    const binding = {kind};
    if (kind === 'keys') binding.keys = detail.value.split('+').map(k=>k.trim()).filter(Boolean);
    if (kind.startsWith('scroll_')) binding.amount = Number(detail.value);
    if (kind.startsWith('seek_')) binding.seconds = Number(detail.value);
    if (kind === 'volume_up' || kind === 'volume_down') binding.percent = Number(detail.value);
    if (kind === 'youtube_prev') binding.mode = row.querySelector('[data-youtube-prev-mode]').value;
    if (kind === 'screen_lock') binding.hold_seconds = Number(row.querySelector('[data-lock-time]').value);
    return [row.dataset.gesture,binding];
  }));
}

function switchPresetTab(nextPreset) {
  if (!PRESET_IDS.includes(nextPreset) || !draftPresets) return;
  if (editingPreset && $('binding-rows').children.length) {
    draftPresets[editingPreset] = draftBindings();
  }
  editingPreset = nextPreset;
  fillBindings(draftPresets[editingPreset]);
  $('settings-error').hidden = true;
}

document.querySelectorAll('.preset-tab[data-preset]').forEach(btn => {
  btn.addEventListener('click', () => {
    if (!state) return;
    switchPresetTab(btn.dataset.preset);
  });
});
$('auto-preset').onchange = updateAutoPresetUI;
$('reset-preset').onclick = () => {
  if (!state || !draftPresets) return;
  const defaults = state.default_presets || BINDING_PRESETS;
  draftPresets[editingPreset] = cloneData(defaults[editingPreset]);
  fillBindings(draftPresets[editingPreset]);
  $('settings-error').hidden = true;
};

let confirmDeleteId = null;
let confirmDeleteTimer = null;
function resetDeleteConfirm() {
  confirmDeleteId = null;
  if (confirmDeleteTimer) { clearTimeout(confirmDeleteTimer); confirmDeleteTimer = null; }
  if ($('delete-profile')) $('delete-profile').textContent = 'Xóa hồ sơ';
}

function showProfiles(s) {
  const select = $('profile-select');
  const signature = JSON.stringify([s.profiles,s.active_profile]);
  if (signature !== renderedProfiles) {
    const options = s.profiles.map(profile=>new Option(
      profile.name + (profile.id === s.active_profile ? ' · đang dùng' : '') +
        (profile.calibrated ? '' : ' · chưa hiệu chuẩn') +
        (profile.has_face_id ? ' · đã quét mặt' : ' · chưa quét mặt'), profile.id));
    select.replaceChildren(...(options.length ? options : [new Option('Chưa có hồ sơ','')]));
    select.value = s.active_profile || '';
    renderedProfiles = signature;
    if (confirmDeleteId && confirmDeleteId !== select.value) resetDeleteConfirm();
  }
  const full = s.profiles.length >= s.max_profiles;
  $('profile-count').textContent = `${s.profiles.length} / ${s.max_profiles}`;
  $('profile-name').disabled = $('add-profile').disabled = full;
  select.disabled = !s.profiles.length;
  $('select-profile').disabled = !select.value || select.value === s.active_profile;
  $('scan-face').disabled = !select.value;
  $('delete-profile').disabled = !select.value;
}

// Build 60 radial ticks around the Face ID circle (iPhone-style)
const FACEID_TICKS = 60;
const faceIdTickEls = [];
(function buildFaceIdRing() {
  const svg = $('faceid-ring');
  const ns = 'http://www.w3.org/2000/svg';
  const cx = 130, cy = 130;
  for (let i = 0; i < FACEID_TICKS; i++) {
    const angle = ((i / FACEID_TICKS) * 360 - 90) * Math.PI / 180;
    const line = document.createElementNS(ns, 'line');
    line.dataset.cos = Math.cos(angle);
    line.dataset.sin = Math.sin(angle);
    line.setAttribute('x1', (cx + 106 * Math.cos(angle)).toFixed(2));
    line.setAttribute('y1', (cy + 106 * Math.sin(angle)).toFixed(2));
    line.setAttribute('x2', (cx + 118 * Math.cos(angle)).toFixed(2));
    line.setAttribute('y2', (cy + 118 * Math.sin(angle)).toFixed(2));
    line.setAttribute('class', 'faceid-tick');
    svg.appendChild(line);
    faceIdTickEls.push(line);
  }
})();

let faceIdOpen = false;
let faceIdWasActive = false;
let faceIdDoneTimer = null;
let faceIdCompletedCount = 0;

// 60 ticks split into 4 directional arcs centered at 12h (top), 3h (right), 6h (bottom), 9h (left)
// Ordered outward from the center of each arc so ticks fan out symmetrically like iPhone Face ID.
const FACEID_ARCS = {
  top:    [0, 59, 1, 58, 2, 57, 3, 56, 4, 55, 5, 54, 6, 53, 7],
  right:  [15, 14, 16, 13, 17, 12, 18, 11, 19, 10, 20, 9, 21, 8, 22],
  bottom: [30, 29, 31, 28, 32, 27, 33, 26, 34, 25, 35, 24, 36, 23, 37],
  left:   [45, 44, 46, 43, 47, 42, 48, 41, 49, 40, 50, 39, 51, 38, 52],
};
const POSE_LABELS = { center: 'Giữa', top: '↑ Lên', right: '→ Phải', bottom: '↓ Xuống', left: '← Trái' };

function paintFaceIdMask(litMask) {
  const cx = 130, cy = 130;
  faceIdTickEls.forEach((line, i) => {
    const lit = Boolean(litMask[i]);
    if (lit !== line.classList.contains('lit')) {
      line.classList.toggle('lit', lit);
      const r1 = lit ? 104 : 106;
      const r2 = lit ? 123 : 118;
      const c = Number(line.dataset.cos), s = Number(line.dataset.sin);
      line.setAttribute('x1', (cx + r1 * c).toFixed(2));
      line.setAttribute('y1', (cy + r1 * s).toFixed(2));
      line.setAttribute('x2', (cx + r2 * c).toFixed(2));
      line.setAttribute('y2', (cy + r2 * s).toFixed(2));
    }
  });
}

function setFaceIdTicks(progress, poses = null) {
  const mask = new Array(FACEID_TICKS).fill(false);
  if (poses) {
    for (const [dir, indices] of Object.entries(FACEID_ARCS)) {
      const count = Math.round(Math.max(0, Math.min(1, poses[dir] || 0)) * indices.length);
      for (let k = 0; k < count; k++) mask[indices[k]] = true;
    }
  } else {
    const litCount = Math.round(Math.max(0, Math.min(1, progress)) * FACEID_TICKS);
    for (let i = 0; i < litCount; i++) mask[i] = true;
  }
  paintFaceIdMask(mask);
}

function updatePoseChips(poses, activePose) {
  [...$('faceid-poses').children].forEach(chip => {
    const key = chip.dataset.pose;
    const done = poses ? (poses[key] || 0) >= 1 : false;
    chip.classList.toggle('done', done);
    chip.classList.toggle('active', !done && activePose === key);
    chip.textContent = done ? `✓ ${POSE_LABELS[key]}` : POSE_LABELS[key];
  });
}

function openFaceIdStage(title, profileName) {
  if (faceIdDoneTimer) { clearTimeout(faceIdDoneTimer); faceIdDoneTimer = null; }
  faceIdOpen = true;
  faceIdWasActive = true;
  faceIdCompletedCount = 0;
  $('profiles-main').hidden = true;
  $('faceid-stage').hidden = false;
  $('profiles-error').hidden = true;
  $('faceid-title').textContent = title;
  $('faceid-profile-name').textContent = `Hồ sơ: ${profileName}`;
  $('faceid-done-badge').hidden = true;
  $('faceid-camera').hidden = true;
  $('faceid-cam-loading').hidden = false;
  $('faceid-status').textContent = 'Đang khởi động camera…';
  $('faceid-status').classList.remove('error');
  setFaceIdTicks(0);
  updatePoseChips(null, null);
}

function closeFaceIdStage() {
  if (faceIdDoneTimer) { clearTimeout(faceIdDoneTimer); faceIdDoneTimer = null; }
  faceIdOpen = false;
  faceIdWasActive = false;
  faceIdCompletedCount = 0;
  $('faceid-stage').hidden = true;
  $('profiles-main').hidden = false;
  $('faceid-camera').hidden = true;
  $('faceid-done-badge').hidden = true;
  setFaceIdTicks(0);
}

function updateFaceIdUI(s) {
  if (!faceIdOpen) return;
  const fs = s.face_scan;
  if (fs) {
    faceIdWasActive = true;
    const poses = fs.poses || null;
    updatePoseChips(poses, fs.active_pose);
    if (poses) {
      const doneNow = ['center', 'top', 'right', 'bottom', 'left'].filter(k => (poses[k] || 0) >= 1).length;
      if (doneNow > faceIdCompletedCount) {
        tone();
        faceIdCompletedCount = doneNow;
      }
    }
    if (fs.phase === 'center') {
      setFaceIdTicks(0);
    } else {
      setFaceIdTicks(fs.progress, poses);
    }
    const statusEl = $('faceid-status');
    if (!fs.camera_ready) {
      statusEl.textContent = 'Đang mở camera…';
      statusEl.classList.remove('error');
    } else if (fs.error) {
      statusEl.textContent = fs.error;
      statusEl.classList.add('error');
    } else if (fs.phase === 'center') {
      const pct = Math.round(((poses?.center) || 0) * 100);
      statusEl.textContent = pct > 0 ? `Nhìn thẳng vào giữa khung tròn… ${pct}%` : 'Đưa khuôn mặt vào giữa khung tròn';
      statusEl.classList.remove('error');
    } else {
      const missing = ['top', 'right', 'bottom', 'left']
        .filter(k => ((poses?.[k]) || 0) < 1)
        .map(k => ({ top: 'Lên', right: 'Phải', bottom: 'Xuống', left: 'Trái' }[k]));
      statusEl.textContent = missing.length
        ? `Xoay nhẹ đầu theo vòng tròn (còn: ${missing.join(', ')})`
        : 'Đang hoàn tất lưu Face ID…';
      statusEl.classList.remove('error');
    }
  } else if (faceIdWasActive) {
    faceIdWasActive = false;
    if (s.face_scan_outcome === 'saved') {
      setFaceIdTicks(1);
      updatePoseChips({ center: 1, top: 1, right: 1, bottom: 1, left: 1 }, null);
      tone();
      $('faceid-done-badge').hidden = false;
      $('faceid-status').textContent = 'Đã thiết lập Face ID đa góc thành công!';
      $('faceid-status').classList.remove('error');
      faceIdDoneTimer = setTimeout(() => {
        closeFaceIdStage();
        if (state) showProfiles(state);
      }, 1200);
    } else {
      closeFaceIdStage();
    }
  }
}

$('profiles-btn').onclick = async ()=>{
  if (!state || busy) return;
  if (state.controlling && !await control('pause')) return;
  closeFaceIdStage();
  resetDeleteConfirm();
  showProfiles(state);
  $('profiles-error').hidden = true;
  profilesDialog.showModal();
};
$('close-profiles').onclick = ()=>{ resetDeleteConfirm(); profilesDialog.close(); };
$('configure').onclick = async ()=>{
  if (!state || busy) return;
  if (state.controlling && !await control('pause')) return;
  const activeProf = state.profiles.find(item => item.id === state.active_profile);
  $('settings-title').textContent = activeProf ? `Cấu hình · ${activeProf.name}` : 'Cấu hình điều khiển';
  draftPresets = cloneData({ ...BINDING_PRESETS, ...(state.presets || {}) });
  if (!state.presets) draftPresets.default = cloneData(state.bindings);
  editingPreset = PRESET_IDS.includes(state.effective_preset) ? state.effective_preset
    : PRESET_IDS.includes(state.active_preset) ? state.active_preset : 'default';
  $('auto-preset').checked = Boolean(state.auto_preset);
  updateAutoPresetUI();
  fillBindings(draftPresets[editingPreset]);
  $('sensitivity').value = state.tuning.sensitivity;
  $('dwell-ms').value = state.tuning.dwell_ms;
  $('settings-error').hidden = true;
  settings.showModal();
};
$('close-settings').onclick = ()=>settings.close();
$('cancel-faceid').onclick = async ()=>{
  await control('cancel_face_scan');
  closeFaceIdStage();
};
profilesDialog.addEventListener('cancel', ()=>{
  resetDeleteConfirm();
  if (faceIdOpen) {
    control('cancel_face_scan');
    closeFaceIdStage();
  }
});
$('profile-select').onchange = ()=>{ resetDeleteConfirm(); if (state) showProfiles(state); };
$('add-profile-form').onsubmit = async event=>{
  event.preventDefault();
  const name = $('profile-name').value.trim();
  if (!name) return;
  if (await control('begin_face_scan', {mode: 'add', name})) {
    $('profile-name').value = '';
    openFaceIdStage('Thiết lập Face ID', name);
  }
};
$('select-profile').onclick = async ()=>{
  if (await control('select_profile',$('profile-select').value)) profilesDialog.close();
};
$('scan-face').onclick = async ()=>{
  const id = $('profile-select').value;
  const profile = state?.profiles.find(item=>item.id === id);
  if (!profile) return;
  if (await control('begin_face_scan', {mode: 'rescan', profile_id: id})) {
    openFaceIdStage('Quét lại Face ID', profile.name);
  }
};
$('delete-profile').onclick = async ()=>{
  const id = $('profile-select').value;
  const profile = state?.profiles.find(item=>item.id === id);
  if (!profile) return;
  if (confirmDeleteId !== id) {
    confirmDeleteId = id;
    $('delete-profile').textContent = 'Xác nhận xóa?';
    if (confirmDeleteTimer) clearTimeout(confirmDeleteTimer);
    confirmDeleteTimer = setTimeout(resetDeleteConfirm, 4000);
    return;
  }
  resetDeleteConfirm();
  await control('delete_profile', id);
};
function validateDraftPreset(presetId, bindings) {
  const seekLimits = state?.seek_limits || { min: 5, max: 120, step: 5 };
  const volumeLimits = state?.volume_limits || { min: 1, max: 50 };
  for (const [gesture, binding] of Object.entries(bindings)) {
    const label = `${PRESET_NAMES[presetId]} · ${gestures[gesture] || gesture}`;
    if (binding.kind === 'keys' && (!Array.isArray(binding.keys) || !binding.keys.length)) {
      return `${label}: cần nhập ít nhất 1 phím tắt.`;
    }
    if (binding.kind.startsWith('scroll_') && (!Number.isInteger(binding.amount) || binding.amount < 1 || binding.amount > 30)) {
      return `${label}: mức cuộn phải từ 1 đến 30.`;
    }
    if (binding.kind.startsWith('seek_') && (!Number.isInteger(binding.seconds) || binding.seconds < seekLimits.min || binding.seconds > seekLimits.max || binding.seconds % seekLimits.step !== 0)) {
      return `${label}: số giây tua phải là bội số của ${seekLimits.step} (${seekLimits.min}–${seekLimits.max} giây).`;
    }
    if ((binding.kind === 'volume_up' || binding.kind === 'volume_down') && (!Number.isInteger(binding.percent) || binding.percent < volumeLimits.min || binding.percent > volumeLimits.max)) {
      return `${label}: mức âm lượng phải từ ${volumeLimits.min} đến ${volumeLimits.max}%.`;
    }
  }
  return '';
}

$('bindings-form').onsubmit = async event=>{
  event.preventDefault();
  if (state && (!state.seek_limits || !state.volume_limits || !state.presets || !state.presets.tiktok)) {
    $('settings-error').textContent = 'Tiến trình Python đang chạy là bản cũ nên chưa hỗ trợ mẫu Lướt TikTok mới. Hãy tắt hẳn Iris Studio (đóng toàn bộ cửa sổ / nhấn Ctrl+C trong Terminal) rồi mở lại.';
    $('settings-error').hidden = false;
    $('settings-error').scrollIntoView({block:'nearest'});
    return;
  }
  draftPresets[editingPreset] = draftBindings();
  for (const presetId of PRESET_IDS) {
    const err = validateDraftPreset(presetId, draftPresets[presetId]);
    if (err) {
      if (presetId !== editingPreset) switchPresetTab(presetId);
      $('settings-error').textContent = err;
      $('settings-error').hidden = false;
      $('settings-error').scrollIntoView({block:'nearest'});
      return;
    }
  }
  const tuning = {sensitivity:$('sensitivity').valueAsNumber, dwell_ms:$('dwell-ms').valueAsNumber};
  const payload = {
    presets: draftPresets,
    active_preset: editingPreset,
    auto_preset: $('auto-preset').checked,
    tuning,
  };
  if (await control('save_configuration', payload)) settings.close();
};

function formatBindingDetail(binding) {
  if (!binding) return '';
  if (binding.kind === 'keys') return binding.keys.join(' + ');
  if (binding.kind === 'shutdown') return 'Tắt máy Mac';
  if (binding.kind === 'screen_lock') {
    return `${kinds[binding.kind]} (giữ ${binding.hold_seconds ?? state.screen_lock_default} giây)`;
  }
  if (binding.kind.startsWith('scroll_')) return `${kinds[binding.kind]} (${binding.amount})`;
  if (binding.kind === 'volume_up') return `${kinds[binding.kind]} (+${binding.percent ?? 10}%)`;
  if (binding.kind === 'volume_down') return `${kinds[binding.kind]} (-${binding.percent ?? 10}%)`;
  if (binding.kind === 'seek_forward') return `${kinds[binding.kind]} (+${binding.seconds} giây)`;
  if (binding.kind === 'seek_backward') return `${kinds[binding.kind]} (-${binding.seconds} giây)`;
  if (binding.kind === 'youtube_prev') {
    return `${kinds[binding.kind]} (${binding.mode === 'playlist' ? 'Playlist' : 'Video vừa xem'})`;
  }
  return kinds[binding.kind] || binding.kind;
}

function showHistory(events) {
  const signature = JSON.stringify(events);
  if (signature === renderedEvents) return;
  renderedEvents = signature;
  $('event-count').textContent = `${events.length} LỆNH`;
  if (!events.length) {
    const empty = document.createElement('p');
    empty.className = 'empty';
    empty.textContent = 'Chưa có thao tác. Các lệnh đã thực hiện sẽ xuất hiện tại đây.';
    $('events').replaceChildren(empty);
    return;
  }
  $('events').replaceChildren(...events.map(entry=>{
    const row = document.createElement('div');
    row.className = 'event';
    const name = document.createElement('strong');
    const detail = formatBindingDetail(entry.binding);
    name.textContent = `${gestures[entry.command] || entry.command} → ${detail}`;
    const info = document.createElement('span');
    const presetTag = entry.preset && PRESET_NAMES[entry.preset] ? ` · ${PRESET_NAMES[entry.preset]}` : '';
    info.textContent = `${entry.profile}${presetTag} · ${entry.real?'Điều khiển thật':'Mô phỏng'} · ${new Date(entry.time).toLocaleString('vi-VN')}`;
    row.append(name,info);
    return row;
  }));
}
// A short local tone announces each calibration step, including eyes-closed completion.
let audio;
document.addEventListener('pointerdown',()=>{try{audio ||= new (window.AudioContext||window.webkitAudioContext)();audio.resume();}catch(_){}},{once:true});
function tone(){try{const o=audio.createOscillator(),g=audio.createGain();o.connect(g);g.connect(audio.destination);o.frequency.value=660;g.gain.setValueAtTime(.045,audio.currentTime);g.gain.exponentialRampToValueAtTime(.001,audio.currentTime+.16);o.start();o.stop(audio.currentTime+.17);}catch(_){}}
async function refresh(){
  const r=await fetch('/api/state'); if(!r.ok)throw new Error('Không đọc được trạng thái.');
  const s=await r.json(); state=s;
  $('status').textContent=statusNames[s.status]||s.status;
  const liveTag=$('live-status');
  liveTag.textContent=s.status==='ACTIVE'?'● ĐANG NHẬN LỆNH':s.status==='PAUSED'?'❚❚ TẠM DỪNG':(statusNames[s.status]||'LIVE · 3D').toUpperCase();
  liveTag.classList.toggle('active',s.status==='ACTIVE');
  liveTag.classList.toggle('paused',s.status==='PAUSED');
  const profile=s.profiles.find(item=>item.id===s.active_profile);
  $('profile').textContent=profile?`${profile.name}${profile.calibrated?'':' · Chưa hiệu chuẩn'}`:'Chưa có hồ sơ hiệu chuẩn';
  const activePresetName = PRESET_NAMES[s.effective_preset || s.active_preset || 'default'] || 'Mặc định';
  const presetEl = $('preset-status');
  const needsAx = Boolean(s.auto_preset && s.platform === 'darwin' && s.detected_context?.ax_trusted === false);
  if (s.auto_preset) {
    const appLabel = s.detected_context?.app ? ` · ${s.detected_context.app}` : '';
    presetEl.textContent = needsAx
      ? `✦ Tự động: ${activePresetName}${appLabel} (cần quyền Trợ năng để nhận tab YouTube)`
      : `✦ Tự động: ${activePresetName}${appLabel}`;
    presetEl.classList.add('auto');
  } else {
    presetEl.textContent = `Mẫu cố định: ${activePresetName}`;
    presetEl.classList.remove('auto');
  }
  const compactPresetEl = $('compact-preset');
  const compactPresetBox = $('compact-preset-box');
  if (compactPresetEl && compactPresetBox) {
    compactPresetEl.textContent = s.auto_preset
      ? (needsAx ? `✦ ${activePresetName} (thiếu Trợ năng)` : `✦ ${activePresetName}`)
      : activePresetName;
    compactPresetBox.classList.toggle('auto', Boolean(s.auto_preset));
  }
  if (settings.open) {
    updateAutoPresetUI();
    syncPresetHighlight();
  }
  $('configure').disabled=false;
  $('profiles-btn').disabled=false;
  if (profilesDialog.open) {
    showProfiles(s);
    updateFaceIdUI(s);
  }
  if ($('notice').textContent !== s.message) $('notice').textContent=s.message;
  $('notice').classList.toggle('error',['ERROR','MULTIPLE_FACES','WRONG_FACE','LEGACY_PROFILE'].includes(s.status));
  $('fps').textContent=s.running?`${s.fps} FPS`:'— FPS';
  $('face-dot').classList.toggle('active',s.face);
  $('video-label').textContent=s.face_count>=2?'ÍT NHẤT 2 NGƯỜI':s.face_count===1?'● 1 KHUÔN MẶT':s.running?'ĐANG TÌM KHUÔN MẶT':'CAMERA ĐANG TẮT';
  $('start').disabled=s.running; $('stop').disabled=!s.running;
  $('calibrate').disabled=!s.running||s.status==='STARTING';
  $('resume').disabled=!s.can_resume;
  $('resume').classList.toggle('primary',!!s.can_resume);
  $('pause').disabled=!s.running;
  $('real').checked=s.real;
  $('mode-label').textContent=s.real?'Phát lệnh vào ứng dụng đang mở':'Đang mô phỏng lệnh';
  $('direction').textContent=s.face?(directionNames[s.direction]||'Nhìn thẳng'):'Chờ khuôn mặt';
  const seq = s.gesture_seq || 0;
  if (lastGestureSeq === null) {
    lastGestureSeq = seq;
  } else if (seq > lastGestureSeq) {
    lastGestureSeq = seq;
    if (eyeGestures[s.last_gesture]) {
      eyeFlashText = `✓ ${eyeGestures[s.last_gesture]}`;
      eyeFlashUntil = Date.now() + 1600;
    }
  }
  const eyeBox = $('compact-eye-box');
  const eyeActionEl = $('compact-eye-action');
  if (!s.face) {
    eyeActionEl.textContent = 'Chờ khuôn mặt';
    eyeBox.classList.remove('active');
  } else if (s.eye_action && s.eye_action !== 'OPEN') {
    eyeActionEl.textContent = eyeActionNames[s.eye_action] || 'Mở hai mắt';
    eyeBox.classList.add('active');
  } else if (Date.now() < eyeFlashUntil && eyeFlashText) {
    eyeActionEl.textContent = eyeFlashText;
    eyeBox.classList.add('active');
  } else {
    eyeActionEl.textContent = 'Mở hai mắt';
    eyeBox.classList.remove('active');
  }
  $('left-eye').value=s.left; $('right-eye').value=s.right;
  const dwellText=s.pending_screen_lock
    ?(s.real?`Giữ đủ ${s.pending_screen_lock} giây để khóa màn hình`:`Mô phỏng giữ ${s.pending_screen_lock} giây`)
    :s.status==='PAUSED'?'Đang tạm dừng — nhấn Tiếp tục'
    :`Giữ ánh nhìn ${s.tuning.dwell_ms} ms để xác nhận`;
  $('dwell-setting').textContent=dwellText;
  $('compact-dwell-text').textContent=dwellText;
  $('last-gesture').textContent=s.last_gesture?`Vừa nhận cử chỉ ${gestures[s.last_gesture]||s.last_gesture}`:'';
  $('last-gesture').hidden=!s.last_gesture;
  const pct=`${s.progress*100}%`, pctLabel=`${Math.round(s.progress*100)}%`;
  $('dwell-progress').style.width=pct; $('dwell-label').textContent=pctLabel;
  $('compact-dwell-progress').style.width=pct; $('compact-dwell-label').textContent=pctLabel;
  const cal=s.calibration;
  document.documentElement.classList.toggle('calibrating',!!cal);
  $('cal-retry').hidden=!cal?.can_retry_eyes;
  if(cal){
    if(cal.index!==lastStep)tone();
    const blocked=['MULTIPLE_FACES','WRONG_FACE','NO_FACE'].includes(s.status);
    $('instruction').textContent=blocked?s.message:cal.instruction;
    $('cal-count').textContent=`BƯỚC ${cal.index+1} / ${cal.total}`;
    $('cal-help').textContent=cal.index===cal.total-1
      ? 'Tiến độ bắt đầu khi cả hai mắt nhắm. Giữ nhắm đến khi nghe tiếng báo.'
      : 'Giữ tư thế ổn định. Chờ tiếng báo trước khi chuyển bước.';
    $('cal-progress').style.width=`${cal.progress*100}%`;
    const eyeStatus=cal.closure?.every(Boolean)?'Đã nhận cả hai mắt đang nhắm. Tiếp tục giữ.':'';
    $('cal-error').textContent=blocked?'Bước hiện tại sẽ bắt đầu lại khi nhận đúng một khuôn mặt.'
      :cal.error||eyeStatus||'Nếu khung hình bị gián đoạn, bước hiện tại sẽ bắt đầu lại.';
    $('target').textContent=['◎','←','→','↑','↓','◉','—'][cal.index];
    lastStep=cal.index;
  }else{
    const failed=s.calibration_outcome==='failed';
    if(lastCal && s.calibration_outcome==='saved')tone();
    lastStep=-1;
    $('instruction').textContent=failed?'Lần hiệu chuẩn này chưa được lưu'
      :s.profile?'Hồ sơ đã hiệu chuẩn':'Làm quen với ánh nhìn của bạn';
    $('cal-count').textContent=failed?'CHƯA LƯU':s.profile?'ĐÃ HIỆU CHUẨN':'7 BƯỚC';
    $('cal-help').textContent='Nhìn giữa, trái, phải, lên, xuống; sau đó mở và nhắm mắt. Giữ đầu thẳng trong suốt quá trình.';
    $('cal-progress').style.width=s.profile&&!failed?'100%':'0%';
    $('cal-error').textContent=s.calibration_error||'Hiệu chuẩn lại nếu thay đổi người dùng, vị trí ngồi hoặc camera.';
    $('target').textContent=s.profile?'✓':'✧';
  }
  lastCal=!!cal;
  [...$('steps').children].forEach((el,i)=>{el.classList.toggle('active',!!cal&&i===cal.index);el.classList.toggle('done',cal?i<cal.index:s.profile);});
  showHistory(s.events);
}
async function poll(){
  try {
    await refresh();
  } catch(e) {
    $('notice').textContent='Mất kết nối Python. Kiểm tra cửa sổ Terminal.';
    $('notice').classList.add('error');
    $('configure').disabled=true;
    $('profiles-btn').disabled=true;
    state=null;
  }
  setTimeout(poll,100);
}
let frameUrl;
async function cameraLoop(){
  const visible = !document.hidden && (!document.documentElement.classList.contains('compact') || faceIdOpen);
  try{
    if(state?.running && visible){
      const r=await fetch('/api/frame');
      if(r.status===200){
        const blob=await r.blob();
        const url=URL.createObjectURL(blob);
        if (faceIdOpen) {
          $('faceid-camera').src=url;
          $('faceid-camera').hidden=false;
          $('faceid-cam-loading').hidden=true;
        } else {
          $('camera').src=url;$('camera').hidden=false;$('camera-placeholder').hidden=true;
        }
        if(frameUrl)URL.revokeObjectURL(frameUrl);
        frameUrl=url;
      }
    }else if(!state?.running){
      $('camera').hidden=true;$('camera-placeholder').hidden=false;
    }
  }catch(_){}
  setTimeout(cameraLoop, visible ? 100 : 300);
}
poll();
cameraLoop();

// Actual 3D ray/sphere intersections in WebGL. No downloaded model, library or CDN.
const canvas=$('eyes'),gl=canvas.getContext('webgl',{alpha:true,antialias:true,premultipliedAlpha:false});
if(!gl){$('webgl-fallback').hidden=false;}else{
const vs=`attribute vec2 pos;void main(){gl_Position=vec4(pos,0.,1.);}`;
const fs=`precision highp float;
uniform vec2 resolution;uniform vec2 gaze;uniform vec2 openness;
vec3 shadeEye(vec3 n,vec3 local,float opening){
  float yaw=gaze.x*.50;float pitch=gaze.y*.38;
  vec3 r=vec3(cos(yaw)*n.x-sin(yaw)*n.z,n.y,sin(yaw)*n.x+cos(yaw)*n.z);
  r=vec3(r.x,cos(pitch)*r.y+sin(pitch)*r.z,-sin(pitch)*r.y+cos(pitch)*r.z);
  float rad=length(r.xy);float angle=atan(r.y,r.x);
  vec3 col=vec3(.91,.95,.93);
  float fiber=sin(angle*73.+rad*50.)*.5+sin(angle*131.-rad*30.)*.3;
  vec3 iris=mix(vec3(.10,.26,.24),vec3(.36,.61,.49),smoothstep(.07,.32,rad));
  iris+=fiber*.055;
  iris*=1.-.5*smoothstep(.29,.35,rad);
  if(r.z>0.){
    col=mix(col,iris,1.-smoothstep(.338,.353,rad));
    col=mix(col,vec3(.012,.033,.034),1.-smoothstep(.105,.12,rad));
  }
  float light=.56+.44*max(0.,dot(n,normalize(vec3(-.5,.8,1.4))));
  col*=light;
  col+=vec3(1.)*pow(max(0.,dot(n,normalize(vec3(-.3,.48,1.)))),95.)*.9;
  col+=vec3(.65,.85,.78)*pow(max(0.,dot(n,normalize(vec3(.5,-.3,1.)))),50.)*.15;
  float lid=abs(local.y+.015)-opening*.64;
  float skin=smoothstep(-.025,.025,lid);
  vec3 lidColor=vec3(.64,.76,.70)*(.67+.33*max(0.,dot(n,normalize(vec3(-.4,.9,1.)))));
  lidColor+=vec3(.08)*pow(max(0.,n.z),12.);
  col=mix(col,lidColor,skin);
  float seam=(1.-smoothstep(.006,.021,abs(local.y+.015)))*(1.-smoothstep(.01,.14,opening));
  col=mix(col,vec3(.30,.45,.39),seam*.6);
  return col;
}
void main(){
 vec2 uv=(gl_FragCoord.xy*2.-resolution)/resolution.y;
 uv*=1.9;
 vec3 ro=vec3(uv,4.);vec3 rd=vec3(0.,0.,-1.);
 vec3 color=vec3(0.);float alpha=0.;
 for(int i=0;i<2;i++){
   float cx=i==0?-.94:.94;
   vec3 center=vec3(cx,.16,0.);vec3 oc=ro-center;
   float radius=.77;float b=dot(oc,rd);float c=dot(oc,oc)-radius*radius;float disc=b*b-c;
   if(disc>0.){float t=-b-sqrt(disc);vec3 local=ro+t*rd-center;vec3 n=local/radius;
     color=shadeEye(n,local,i==0?openness.x:openness.y);alpha=smoothstep(0.,.015,disc);
   }else if(alpha==0.){
     vec2 shadow=(uv-vec2(cx,-.74))/vec2(.8,.13);
     float a=exp(-dot(shadow,shadow)*2.)*.10;
     if(a>alpha){color=vec3(.19,.35,.29);alpha=a;}
   }
 }
 gl_FragColor=vec4(color,alpha);
}`;
function shader(type,source){const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s;}
try{
const program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,vs));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,fs));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error('WebGL link failed');gl.useProgram(program);
const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]),gl.STATIC_DRAW);
const loc=gl.getAttribLocation(program,'pos');gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,2,gl.FLOAT,false,0,0);
const res=gl.getUniformLocation(program,'resolution'),gazeLoc=gl.getUniformLocation(program,'gaze'),openLoc=gl.getUniformLocation(program,'openness');
let x=0,y=0,leftOpening=1,rightOpening=1,prev=performance.now();
function draw(now){
 if(document.hidden){prev=now;requestAnimationFrame(draw);return;}
 const rect=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio,2);const w=Math.round(rect.width*dpr),h=Math.round(rect.height*dpr);
 if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;gl.viewport(0,0,w,h);}
 const a=1-Math.exp(-(now-prev)/45);prev=now;
 const live=state?.face; x+=((live?state.x:0)-x)*a;y+=((live?state.y:0)-y)*a;
 // Mirrored camera: anatomical right eye appears on the viewer's left.
 // Camera coordinates are already mirrored. Use the same eye order as the meters.
 leftOpening+=((live?state.left:1)-leftOpening)*a;
 rightOpening+=((live?state.right:1)-rightOpening)*a;
 gl.uniform2f(res,w,h);gl.uniform2f(gazeLoc,x,y);gl.uniform2f(openLoc,leftOpening,rightOpening);gl.drawArrays(gl.TRIANGLES,0,6);requestAnimationFrame(draw);
}requestAnimationFrame(draw);
}catch(e){$('webgl-fallback').hidden=false;console.error(e);}
}


// Native window functions are available only in the desktop launcher.
(function setupWindow(){
  let compact=false;
  const button=document.getElementById('compact-window');
  const minimize=document.getElementById('minimize-window');
  function ready(){
    document.documentElement.dataset.native='true';
    minimize.hidden=false;
    if(window.irisNativeGlass){
      document.documentElement.dataset.nativeGlass='true';
      window.pywebview.api.glass(document.documentElement.dataset.preference==='system');
    }
  }
  window.addEventListener('pywebviewready',ready);
  if(window.pywebview?.api)ready();
  button.addEventListener('click',async()=>{
    if(!window.pywebview?.api){
      document.getElementById('notice').textContent='Để dùng cửa sổ nổi, chạy: python step6_hci.py --desktop. Kéo cửa sổ bằng thanh tiêu đề.';
      return;
    }
    try{
      const next=!compact;
      await window.pywebview.api.compact(next);
      compact=next;
      document.documentElement.classList.toggle('compact',compact);
      button.textContent=compact?'⤢ Mở rộng':'▣ Thu gọn';
      button.setAttribute('aria-pressed',String(compact));
    }catch(error){document.getElementById('notice').textContent=String(error);}
  });
  minimize.addEventListener('click',()=>window.pywebview?.api.minimize());
})();
