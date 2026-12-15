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
const kinds = {keys:'Phím tắt', scroll_up:'Cuộn lên', scroll_down:'Cuộn xuống',
  click:'Bấm chuột', double_click:'Bấm đúp', volume_up:'Tăng âm lượng (+10%)',
  volume_down:'Giảm âm lượng (-10%)', screen_lock:'Khóa màn hình', off:'Tắt cử chỉ'};
let state = null, lastStep = -1, lastCal = false, busy = false;
let lastGestureSeq = null, eyeFlashText = '', eyeFlashUntil = 0;
let renderedProfiles = '', renderedEvents = '';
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

function fillBindings(bindings) {
  const allowedKeys = state.key_options || [];
  $('binding-rows').replaceChildren(...Object.entries(gestures).map(([gesture, name], index)=>{
    const binding = bindings[gesture];
    const row = document.createElement('div');
    row.className = 'binding-row';
    row.dataset.gesture = gesture;
    const action = document.createElement('select');
    action.id = `binding-${index}`;
    const label = document.createElement('label');
    label.htmlFor = action.id;
    label.textContent = name;
    const available = Object.entries(kinds).filter(([kind])=>kind !== 'screen_lock' || state.screen_lock_gestures.includes(gesture));
    action.replaceChildren(...available.map(([kind, text])=>new Option(text,kind)));
    action.value = binding.kind;
    const detail = document.createElement('input');
    detail.autocomplete = 'off';
    const clearKeyBtn = document.createElement('button');
    clearKeyBtn.type = 'button';
    clearKeyBtn.className = 'quiet binding-clear';
    clearKeyBtn.textContent = 'Xóa';
    clearKeyBtn.title = 'Xóa tổ hợp phím để nhập lại';
    clearKeyBtn.onclick = () => {
      detail.value = '';
      detail.setCustomValidity('');
      detail.focus();
    };
    const keyWrap = document.createElement('div');
    keyWrap.className = 'binding-key-wrap';
    keyWrap.append(detail, clearKeyBtn);
    const fields = document.createElement('div');
    fields.className = 'binding-detail';
    const lockTime = document.createElement('select');
    lockTime.dataset.lockTime = '';
    lockTime.setAttribute('aria-label',`${name} · Thời gian giữ để khóa màn hình`);
    lockTime.replaceChildren(...state.screen_lock_times.map(seconds=>new Option(`Giữ ${seconds} giây`,seconds)));
    lockTime.value = binding.hold_seconds ?? state.screen_lock_default;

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
    });
    detail.oninput = ()=>detail.setCustomValidity('');
    fields.append(keyWrap, lockTime);
    function showDetail(value) {
      const keys = action.value === 'keys';
      const scroll = action.value.startsWith('scroll_');
      const lock = action.value === 'screen_lock';
      fields.hidden = !keys && !scroll && !lock;
      lockTime.hidden = !lock;
      keyWrap.hidden = !keys && !scroll;
      clearKeyBtn.hidden = !keys;
      detail.required = !keyWrap.hidden;
      detail.readOnly = keys;
      detail.setCustomValidity('');
      detail.type = keys ? 'text' : 'number';
      detail.min = '1';
      detail.max = '30';
      detail.maxLength = 60;
      detail.placeholder = keys ? 'Nhấn lần lượt từng phím…' : '';
      detail.setAttribute('aria-label',`${name} · ${keys?'Tổ hợp phím tắt':'Mức cuộn'}`);
      detail.value = value ?? (scroll ? '3' : '');
    }
    action.onchange = ()=>showDetail();
    showDetail(binding.keys?.join('+') ?? binding.amount);
    row.append(label,action,fields);
    return row;
  }));
}

function draftBindings() {
  return Object.fromEntries([...$('binding-rows').children].map(row=>{
    const action = row.querySelector(':scope > select');
    const detail = row.querySelector('input');
    const kind = action.value;
    const binding = {kind};
    if (kind === 'keys') binding.keys = detail.value.split('+').map(k=>k.trim()).filter(Boolean);
    if (kind.startsWith('scroll_')) binding.amount = Number(detail.value);
    if (kind === 'screen_lock') binding.hold_seconds = Number(row.querySelector('[data-lock-time]').value);
    return [row.dataset.gesture,binding];
  }));
}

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
  fillBindings(state.bindings);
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
$('bindings-form').onsubmit = async event=>{
  event.preventDefault();
  const tuning = {sensitivity:$('sensitivity').valueAsNumber, dwell_ms:$('dwell-ms').valueAsNumber};
  if (await control('save_configuration',{bindings:draftBindings(),tuning})) settings.close();
};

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
    const binding = entry.binding;
    const detail = binding.kind === 'keys' ? binding.keys.join(' + ')
      : binding.kind === 'shutdown' ? 'Tắt máy Mac'
      : binding.kind === 'screen_lock' ? `${kinds[binding.kind]} (giữ ${binding.hold_seconds ?? state.screen_lock_default} giây)`
      : binding.kind.startsWith('scroll_') ? `${kinds[binding.kind]} (${binding.amount})` : kinds[binding.kind];
    name.textContent = `${gestures[entry.command]} → ${detail}`;
    const info = document.createElement('span');
    info.textContent = `${entry.profile} · ${entry.real?'Điều khiển thật':'Mô phỏng'} · ${new Date(entry.time).toLocaleString('vi-VN')}`;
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
