"""Single camera worker and OS action adapter."""
from pathlib import Path
import math
import subprocess
import sys
import threading
import time
from uuid import uuid4

from .core import Calibration, Controller, FaceScan, Sample, SCREEN_LOCK_DEFAULT, SCREEN_LOCK_GESTURES, SCREEN_LOCK_TIMES
from .face_id import FaceRecognizer, SFACE_MODEL_NAME, head_pose, matches_embedding
from .preferences import (DEFAULT_BINDINGS, DEFAULT_TUNING, KEY_OPTIONS, MAX_PROFILES, Preferences, SavedProfile,
                          face_signature, matches_closed_face, matches_face, profile_name, validate_bindings, validate_tuning)

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / 'profiles' / 'default.json'
EL = [33, 160, 158, 133, 153, 144]
ER = [362, 385, 387, 263, 373, 380]
BLOCKED = {
    'NO_FACE': 'Không thấy khuôn mặt. Đưa một người vào khung hình.',
    'MULTIPLE_FACES': 'Có ít nhất 2 người trong khung hình. Chỉ một người được ở trước camera.',
    'LEGACY_PROFILE': 'Hiệu chuẩn lại hồ sơ cũ một lần để dùng điều khiển thật.',
    'WRONG_FACE': 'Khuôn mặt chưa khớp. Nhìn thẳng vào camera hoặc kiểm tra hồ sơ đang dùng.',
}


def ear(p, indices):
    a, b, c, d, e, f = (p[k] for k in indices)
    return (math.dist(b, f) + math.dist(c, e)) / (2 * math.dist(a, d) + 1e-9)


def head_roll_axes(p):
    """Unit axes aligned with the symmetric outer eye corners (33 and 263)."""
    a, b = p[33], p[263]
    left_c, right_c = (a, b) if a[0] <= b[0] else (b, a)
    ux, uy = right_c[0] - left_c[0], right_c[1] - left_c[1]
    span = math.hypot(ux, uy) + 1e-9
    return ux / span, uy / span


def ratio(p, iris, corners, axes=None):
    x = sum(p[k][0] for k in iris) / 5
    y = sum(p[k][1] for k in iris) / 5
    a, b = (p[k] for k in corners)
    left_c, right_c = (a, b) if a[0] <= b[0] else (b, a)
    if axes is None:
        width = abs(right_c[0] - left_c[0]) + 1e-9
        return (x - left_c[0]) / width, (y - (a[1] + b[1]) / 2) / width
    ex, ey = axes
    span = abs((right_c[0] - left_c[0]) * ex + (right_c[1] - left_c[1]) * ey) + 1e-9
    mx, my = (left_c[0] + right_c[0]) / 2, (left_c[1] + right_c[1]) / 2
    rx = ((x - left_c[0]) * ex + (y - left_c[1]) * ey) / span
    ry = ((x - mx) * -ey + (y - my) * ex) / span
    return rx, ry


def eye_blinks(result):
    """Extract user's left/right blink scores on a horizontally mirrored frame."""
    shapes = getattr(result, 'face_blendshapes', None)
    if not shapes:
        return None, None
    scores = {item.category_name: item.score for item in shapes[0]}
    # Frame is mirrored (cv2.flip(frame, 1)), so anatomical right in the mirrored
    # image corresponds to the user's real left eye (same side as EL).
    left = scores.get('eyeBlinkRight')
    right = scores.get('eyeBlinkLeft')
    if left is None or right is None:
        return None, None
    return float(left), float(right)


def adjust_volume(delta, py=None):
    """Adjust system output volume by delta percent (e.g. +10 or -10)."""
    if sys.platform == 'darwin':
        if delta > 0:
            script = f'set volume output volume ((output volume of (get volume settings)) + {int(delta)}) without output muted'
        else:
            script = f'set volume output volume ((output volume of (get volume settings)) - {int(abs(delta))})'
        subprocess.run(['osascript', '-e', script], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif py is not None:
        key = 'volumeup' if delta > 0 else 'volumedown'
        for _ in range(max(1, abs(int(delta)) // 2)):
            py.press(key)


def draw_face_boxes(preview, faces, status, has_face_id=False):
    """Draw tracking bounding boxes with corner brackets on the 640x360 preview frame."""
    import cv2

    if not faces or status == 'FACE_SCAN':
        return
    ph, pw = preview.shape[:2]
    if status == 'WRONG_FACE':
        color, label = (68, 68, 239), 'WRONG FACE'
    elif status == 'MULTIPLE_FACES':
        color, label = (68, 68, 239), '2+ FACES'
    elif status == 'CALIBRATING':
        color, label = (11, 158, 245), 'CALIBRATING'
    else:
        color = (129, 185, 16)
        label = 'FACE ID OK' if has_face_id else 'TRACKING'

    for idx, landmarks in enumerate(faces):
        xs = [q.x * pw for q in landmarks]
        ys = [q.y * ph for q in landmarks]
        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
        bw, bh = x2 - x1, y2 - y1
        if bw < 12 or bh < 12:
            continue
        pad_x, pad_y = bw * 0.08, bh * 0.10
        x1 = max(2, int(x1 - pad_x))
        y1 = max(2, int(y1 - pad_y))
        x2 = min(pw - 3, int(x2 + pad_x))
        y2 = min(ph - 3, int(y2 + pad_y))
        # Subtle full outline + crisp corner brackets
        cv2.rectangle(preview, (x1, y1), (x2, y2), color, 1, cv2.LINE_AA)
        arm = max(10, min(24, int(min(x2 - x1, y2 - y1) * 0.22)))
        for (px, py, dx, dy) in (
            (x1, y1, arm, arm),
            (x2, y1, -arm, arm),
            (x1, y2, arm, -arm),
            (x2, y2, -arm, -arm),
        ):
            cv2.line(preview, (px, py), (px + dx, py), color, 3, cv2.LINE_AA)
            cv2.line(preview, (px, py), (px, py + dy), color, 3, cv2.LINE_AA)
        tag = f'{label} #{idx + 1}' if len(faces) > 1 else label
        (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.44, 1)
        ty = y1 - 8 if y1 - th - 12 >= 2 else y2 + th + 10
        cv2.rectangle(preview, (x1, ty - th - 5), (x1 + tw + 10, ty + 4), color, -1, cv2.LINE_AA)
        cv2.putText(preview, tag, (x1 + 5, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (255, 255, 255), 1, cv2.LINE_AA)


class Runtime:
    def __init__(self, camera=0):
        self.lock = threading.RLock()
        self.controller = Controller()
        self.preferences = Preferences(PROFILE)
        self.apply_tuning()
        self.calibration = None
        self.face_scan = None
        self.face_scan_outcome = None
        self.thread = None
        self.stop_event = threading.Event()
        self.camera = camera
        self.real = False
        self.py = None
        self.jpeg = None
        self.frame_requested_at = 0.0
        self.last_jpeg_at = 0.0
        self.smooth = None
        self.last_face = None
        self.face_verified_at = None
        self.embedding_verified_at = None
        self.embedding_hits = 0
        self.last_embedding_check = 0.0
        self.last_face_anchor_embed = None
        self.has_sface = (ROOT / 'models' / SFACE_MODEL_NAME).exists()
        self.frame_epoch = 0
        current = self.preferences.current
        if current and current.threshold:
            self.controller.set_profile(current.threshold)
        self.state = dict(running=False, status='STOPPED', face=False, face_count=0, x=0, y=0,
                          left=1, right=1, fps=0, direction='THANG', eye_action='OPEN', progress=0,
                          pending_screen_lock=None, last_gesture=None, gesture_seq=0,
                          calibration_outcome=None, calibration_error='',
                          message=self.preferences.warning or (
                              f'Đã tải hồ sơ {current.name}. Bật camera để bắt đầu.'
                              if current and current.threshold else 'Bật camera để bắt đầu.'))

    def snapshot(self):
        with self.lock:
            prefs = self.preferences
            current = prefs.current
            s = dict(self.state, events=list(prefs.events), real=self.real,
                     profile=self.controller.profile is not None,
                     active_profile=prefs.active, max_profiles=MAX_PROFILES,
                     profiles=[dict(id=identifier, name=record.name, calibrated=record.threshold is not None,
                                    verified=record.face is not None,
                                    has_face_id=record.face_embedding is not None)
                               for identifier, record in prefs.profiles.items()],
                     bindings=prefs.effective_bindings, tuning=prefs.effective_tuning, key_options=KEY_OPTIONS,
                     screen_lock_gestures=sorted(SCREEN_LOCK_GESTURES) if sys.platform == 'darwin' else [],
                     screen_lock_times=SCREEN_LOCK_TIMES, screen_lock_default=SCREEN_LOCK_DEFAULT,
                     controlling=not self.controller.paused)
            s['can_resume'] = bool(s['running'] and s['face'] and s['profile'] and not self.calibration
                                   and not self.face_scan and self.controller.paused
                                   and (not self.real or current and (current.face or current.face_embedding)))
            if self.calibration:
                cal = self.calibration
                s['calibration'] = dict(index=cal.index, total=7, instruction=cal.step[1],
                                        progress=cal.progress(time.monotonic()), error=cal.error,
                                        closure=cal.closure, can_retry_eyes=cal.step[0] == 'closed')
            else:
                s['calibration'] = None
            if self.face_scan:
                fs = self.face_scan
                s['face_scan'] = dict(
                    mode=fs.mode, name=fs.name, profile_id=fs.profile_id,
                    phase=fs.phase, poses=fs.pose_progress(), active_pose=fs.active_pose,
                    progress=fs.progress(time.monotonic()), error=fs.error,
                    camera_ready=bool(self.state['running'] and self.state['status'] != 'STARTING'),
                    face_count=self.state['face_count'],
                )
            else:
                s['face_scan'] = None
            s['face_scan_outcome'] = self.face_scan_outcome
            return s

    def apply_tuning(self):
        tuning = self.preferences.effective_tuning
        self.controller.dwell = tuning['dwell_ms'] / 1000
        self.controller.threshold_scale = 100 / tuning['sensitivity']
        self.controller.screen_lock_holds = {
            gesture: binding['hold_seconds'] for gesture, binding in self.preferences.effective_bindings.items()
            if binding['kind'] == 'screen_lock'}

    def reset_input(self, require_frame=False):
        self.controller.paused = True
        self.controller.reset()
        self.smooth = None
        self.state.update(direction='THANG', eye_action='OPEN', progress=0, pending_screen_lock=None, x=0, y=0)
        if require_frame:
            self.frame_epoch += 1
            self.state.update(face=False, last_gesture=None)
            self.last_face = self.face_verified_at = self.embedding_verified_at = None
            self.embedding_hits = 0
            self.last_embedding_check = 0.0
            self.last_face_anchor_embed = None

    def begin_calibration(self):
        self.face_scan = None
        self.reset_input(require_frame=True)
        self.calibration = Calibration()
        self.state.update(status='CALIBRATING', calibration_outcome=None, calibration_error='',
                          message='Chỉ một người trong khung hình. Làm theo hướng dẫn.')

    def load_selected(self):
        self.calibration = None
        self.reset_input(require_frame=True)
        self.state.update(calibration_outcome=None, calibration_error='')
        current = self.preferences.current
        self.controller.profile = current.threshold if current else None
        self.apply_tuning()
        if self.state['running'] and self.state['status'] == 'STARTING':
            return
        if self.state['running'] and not self.stop_event.is_set():
            if current and not current.threshold:
                self.begin_calibration()
            else:
                self.state.update(status='PAUSED', message='Đã đổi hồ sơ. Nhìn vào camera rồi nhấn Tiếp tục.')
        else:
            self.state.update(status='STOPPED', message='Bật camera để sử dụng hồ sơ đang chọn.')

    def command(self, action, value=None):
        with self.lock:
            c = self.controller
            prefs = self.preferences
            if action == 'start':
                if self.thread and self.thread.is_alive():
                    return
                self.stop_event.clear()
                self.reset_input(require_frame=True)
                self.state.update(running=True, status='STARTING', message='Đang mở camera…')
                self.thread = threading.Thread(target=self.run, daemon=True)
                self.thread.start()
            elif action == 'stop':
                self.stop_event.set()
                self.reset_input(require_frame=True)
                self.calibration = None
                self.face_scan = None
                self.state.update(status='STOPPED', message='Đã dừng điều khiển.')
            elif action == 'pause':
                self.reset_input(require_frame=self.calibration is not None or self.face_scan is not None)
                self.calibration = None
                self.face_scan = None
                if self.state['status'] != 'STARTING':
                    self.state.update(status='PAUSED' if self.state['running'] and not self.stop_event.is_set()
                                      else 'STOPPED', message='Đã tạm dừng.')
            elif action == 'resume':
                current = prefs.current
                if self.real and current and current.threshold and not current.face:
                    raise ValueError('Hiệu chuẩn lại hồ sơ cũ một lần để kiểm tra khuôn mặt khi điều khiển thật.')
                if not self.state['running'] or not self.state['face'] or not c.profile or self.calibration:
                    raise ValueError('Cần camera, đúng một khuôn mặt khớp hồ sơ và hiệu chuẩn hoàn tất.')
                c.paused = False
                c.reset()
                self.state.update(status='ACTIVE', message='Nhìn thẳng để sẵn sàng nhận lệnh.')
            elif action == 'calibrate':
                if not self.state['running'] or self.stop_event.is_set() or self.state['status'] == 'STARTING':
                    raise ValueError('Đợi camera sẵn sàng trước khi hiệu chuẩn.')
                self.begin_calibration()
            elif action == 'begin_face_scan':
                if not isinstance(value, dict):
                    raise ValueError('Thông tin quét khuôn mặt không hợp lệ.')
                mode = value.get('mode')
                if mode == 'add':
                    if len(prefs.profiles) >= MAX_PROFILES:
                        raise ValueError('Chỉ lưu tối đa 3 hồ sơ.')
                    name = profile_name(value.get('name', ''))
                    if any(record.name.casefold() == name.casefold() for record in prefs.profiles.values()):
                        raise ValueError('Tên hồ sơ đã được sử dụng.')
                    target_id = None
                elif mode == 'rescan':
                    target_id = value.get('profile_id') or prefs.active
                    if not isinstance(target_id, str) or target_id not in prefs.profiles:
                        raise ValueError('Hồ sơ không tồn tại.')
                    name = prefs.profiles[target_id].name
                else:
                    raise ValueError('Chế độ quét khuôn mặt không hợp lệ.')
                self.calibration = None
                self.face_scan_outcome = None
                was_running = bool(self.state['running'] and not self.stop_event.is_set())
                self.face_scan = FaceScan(mode, name, profile_id=target_id,
                                          stop_camera_after=not was_running,
                                          require_embeddings=self.has_sface)
                if not was_running:
                    self.stop_event.clear()
                    self.reset_input(require_frame=True)
                    self.state.update(running=True, status='STARTING', message='Đang mở camera để quét Face ID…')
                    if not (self.thread and self.thread.is_alive()):
                        self.thread = threading.Thread(target=self.run, daemon=True)
                        self.thread.start()
                else:
                    self.reset_input(require_frame=True)
                    self.state.update(status='FACE_SCAN', message=f'Đang quét Face ID cho {name}…')
            elif action == 'cancel_face_scan':
                fs = self.face_scan
                self.face_scan = None
                self.face_scan_outcome = 'cancelled'
                if fs and fs.stop_camera_after:
                    self.stop_event.set()
                    self.reset_input(require_frame=True)
                    self.state.update(running=False, status='STOPPED', message='Đã hủy quét Face ID.')
                else:
                    self.reset_input(require_frame=True)
                    self.state.update(status='PAUSED' if self.state['running'] and not self.stop_event.is_set()
                                      else 'STOPPED', message='Đã hủy quét Face ID.')
            elif action == 'scan_face':
                target_id = value if isinstance(value, str) and value in prefs.profiles else prefs.active
                if not target_id or target_id not in prefs.profiles:
                    raise ValueError('Chưa có hồ sơ để lưu khuôn mặt.')
                self.calibration = None
                self.face_scan_outcome = None
                was_running = bool(self.state['running'] and not self.stop_event.is_set())
                self.face_scan = FaceScan('rescan', prefs.profiles[target_id].name,
                                          profile_id=target_id, stop_camera_after=not was_running,
                                          require_embeddings=self.has_sface)
                if not was_running:
                    self.stop_event.clear()
                    self.reset_input(require_frame=True)
                    self.state.update(running=True, status='STARTING', message='Đang mở camera để quét Face ID…')
                    if not (self.thread and self.thread.is_alive()):
                        self.thread = threading.Thread(target=self.run, daemon=True)
                        self.thread.start()
                else:
                    self.reset_input(require_frame=True)
                    self.state.update(status='FACE_SCAN', message=f'Đang quét Face ID cho {prefs.profiles[target_id].name}…')
            elif action == 'retry_eye_calibration':
                if not self.calibration:
                    raise ValueError('Chưa có phiên hiệu chuẩn.')
                self.calibration.retry_eyes()
                self.reset_input(require_frame=True)
                self.state.update(status='CALIBRATING', message=self.calibration.step[1])
            elif action == 'add_profile':
                if len(prefs.profiles) >= MAX_PROFILES:
                    raise ValueError('Chỉ lưu tối đa 3 hồ sơ.')
                name = profile_name(value)
                if any(record.name.casefold() == name.casefold() for record in prefs.profiles.values()):
                    raise ValueError('Tên hồ sơ đã được sử dụng.')
                identifier = uuid4().hex
                prefs.save(profiles={**prefs.profiles, identifier: SavedProfile(
                    name, bindings=dict(DEFAULT_BINDINGS), tuning=dict(DEFAULT_TUNING))}, active=identifier)
                self.load_selected()
            elif action in ('select_profile', 'delete_profile'):
                if not isinstance(value, str) or value not in prefs.profiles:
                    raise ValueError('Hồ sơ không tồn tại.')
                if action == 'select_profile':
                    if value != prefs.active:
                        prefs.save(active=value)
                        self.load_selected()
                else:
                    profiles = {key: profile for key, profile in prefs.profiles.items() if key != value}
                    deleting_active = value == prefs.active
                    active = next(iter(profiles), None) if deleting_active else prefs.active
                    prefs.save(profiles=profiles, active=active)
                    if deleting_active:
                        self.load_selected()
            elif action in ('save_bindings', 'save_configuration'):
                if action == 'save_configuration':
                    if not isinstance(value, dict):
                        raise ValueError('Cấu hình không hợp lệ.')
                    tuning = validate_tuning(value.get('tuning'))
                    bindings = validate_bindings(value.get('bindings'))
                else:
                    tuning = prefs.effective_tuning
                    bindings = validate_bindings(value)
                if self.real:
                    self.validate_platform_keys(bindings)
                current = prefs.current
                if current is not None:
                    updated = SavedProfile(current.name, current.threshold, current.face,
                                           current.face_embedding, bindings, tuning)
                    prefs.save(profiles={**prefs.profiles, prefs.active: updated},
                               bindings=bindings, tuning=tuning)
                else:
                    prefs.save(bindings=bindings, tuning=tuning)
                self.apply_tuning()
                self.reset_input()
                if self.state['status'] in ('PAUSED', 'ACTIVE', 'STOPPED'):
                    self.state.update(status='STOPPED' if not self.state['running'] or self.stop_event.is_set()
                                      else 'PAUSED', message='Đã lưu cấu hình. Nhấn Tiếp tục khi sẵn sàng.')
            elif action == 'real':
                if not isinstance(value, bool):
                    raise ValueError('Chế độ không hợp lệ.')
                if value and self.py is None:
                    import pyautogui
                    pyautogui.FAILSAFE = True
                    self.py = pyautogui
                if value:
                    self.validate_platform_keys(prefs.effective_bindings)
                self.real = value
                self.reset_input(require_frame=True)
                if self.state['status'] in ('PAUSED', 'ACTIVE', 'STOPPED'):
                    current = prefs.current
                    message = ('Hiệu chuẩn lại hồ sơ cũ một lần để bật kiểm tra khuôn mặt.'
                               if value and current and current.threshold and not current.face
                               else 'Đã đổi chế độ. Nhấn Tiếp tục khi sẵn sàng.')
                    self.state.update(status='STOPPED' if not self.state['running'] or self.stop_event.is_set()
                                      else 'PAUSED', message=message)
            else:
                raise ValueError('Lệnh không hợp lệ.')

    def validate_platform_keys(self, bindings):
        for binding in bindings.values():
            for key in binding.get('keys', ()):
                if not self.py.isValidKey(key):
                    raise ValueError(f'Phím “{key}” không được hệ điều hành hỗ trợ. Hãy chỉnh lại cấu hình.')

    def get_jpeg(self):
        with self.lock:
            self.frame_requested_at = time.monotonic()
            return self.jpeg

    def prepare_emit(self, cmd):
        binding = dict(self.preferences.effective_bindings[cmd])
        kind = binding['kind']
        self.state['last_gesture'] = cmd
        self.state['gesture_seq'] = self.state.get('gesture_seq', 0) + 1
        if kind == 'off':
            return None
        if self.real and kind == 'screen_lock':
            self.reset_input()
            self.state.update(status='PAUSED', message='Đã gửi phím tắt khóa màn hình.')
        return (cmd, binding, self.real, self.py)

    def dispatch_action(self, action):
        if action is None:
            return
        cmd, binding, real, py = action
        kind = binding['kind']
        if real and py is not None:
            if kind == 'keys':
                keys = binding['keys']
                if len(keys) == 1:
                    py.press(keys[0])
                else:
                    py.hotkey(*keys)
            elif kind == 'click':
                py.click()
            elif kind == 'double_click':
                py.doubleClick(interval=.12)
            elif kind == 'volume_up':
                adjust_volume(10, py)
            elif kind == 'volume_down':
                adjust_volume(-10, py)
            elif kind == 'screen_lock':
                py.hotkey('ctrl', 'command', 'q')
            else:
                py.scroll(binding['amount'] * (1 if kind == 'scroll_up' else -1))
        with self.lock:
            if self.preferences.current is not None:
                self.preferences.log(cmd, binding, real)

    def emit(self, cmd):
        with self.lock:
            action = self.prepare_emit(cmd)
        self.dispatch_action(action)

    def complete_face_scan(self, face_med, emb_avg):
        prefs = self.preferences
        fs = self.face_scan
        if fs is None:
            return
        if fs.mode == 'add':
            if self.has_sface and emb_avg is None:
                fs.error = 'Không thu được dữ liệu Face ID. Hãy thử quét lại.'
                return
            identifier = uuid4().hex
            new_profile = SavedProfile(fs.name, None, face_med, emb_avg,
                                       dict(DEFAULT_BINDINGS), dict(DEFAULT_TUNING))
            prefs.save(profiles={**prefs.profiles, identifier: new_profile}, active=identifier)
            self.controller.profile = None
            self.apply_tuning()
            saved_name = fs.name
        else:
            target = prefs.profiles.get(fs.profile_id)
            if target is None:
                self.face_scan = None
                return
            updated = SavedProfile(target.name, target.threshold,
                                   face_med or target.face, emb_avg or target.face_embedding,
                                   target.bindings, target.tuning)
            prefs.save(profiles={**prefs.profiles, fs.profile_id: updated}, active=prefs.active)
            saved_name = target.name
        stop_after = fs.stop_camera_after
        self.face_scan = None
        self.face_scan_outcome = 'saved'
        if stop_after:
            self.stop_event.set()
            self.reset_input(require_frame=True)
            self.state.update(running=False, status='STOPPED',
                              message=f'Đã lưu Face ID cho {saved_name}. Bật camera để sử dụng.')
        else:
            self.reset_input(require_frame=True)
            self.state.update(status='PAUSED',
                              message=f'Đã lưu Face ID cho {saved_name}. Nhấn Tiếp tục khi sẵn sàng.')

    def save_calibration(self, threshold):
        prefs = self.preferences
        cal = self.calibration
        identifier = prefs.active or uuid4().hex
        current = prefs.current
        name = current.name if current else 'Hồ sơ mặc định'
        face_emb = current.face_embedding if current and current.face_embedding is not None else cal.face_embedding
        face_sig = cal.face or (current.face if current else None)
        p_bindings = current.bindings if current and current.bindings is not None else dict(prefs.effective_bindings)
        p_tuning = current.tuning if current and current.tuning is not None else dict(prefs.effective_tuning)
        prefs.save(profiles={**prefs.profiles, identifier: SavedProfile(
            name, threshold, face_sig, face_emb, p_bindings, p_tuning)}, active=identifier)
        self.controller.set_profile(threshold)
        self.calibration = None
        self.smooth = None
        self.state.update(status='PAUSED', calibration_outcome='saved', calibration_error='',
                          message=f'Đã lưu hiệu chuẩn cho {name}. Mở mắt rồi nhấn Tiếp tục.')

    def accepts_face(self, reference, sample, now, ref_embedding=None):
        cal = self.calibration
        profile = self.controller.profile
        eyes_closed = (any(cal.closed_eyes(sample)) if cal and cal.step[0] == 'closed'
                       else not cal and profile and bool(self.controller.eye_state(sample)[0]))
        face_match_window = self.controller.screen_lock_holds.get('HOLD BOTH', SCREEN_LOCK_DEFAULT) + .75

        if ref_embedding is not None:
            if sample.face_embedding is not None:
                if matches_embedding(ref_embedding, sample.face_embedding):
                    self.embedding_hits = min(self.embedding_hits + 1, 2)
                    if self.embedding_verified_at is None and self.embedding_hits < 2:
                        # Require 2 consecutive verified SFace hits to unlock from unverified state.
                        self.last_face = (now, sample.face_anchor) if sample.face_anchor else None
                        return False
                    self.embedding_verified_at = now
                    self.face_verified_at = now
                    self.last_face = (now, sample.face_anchor) if sample.face_anchor else None
                    return True
                self.embedding_verified_at = None
                self.embedding_hits = 0
                return False
            # Between periodic SFace checks, require a recent verified embedding and continuous face position.
            max_age = face_match_window if eyes_closed else 1.25
            if (self.embedding_verified_at is None or now - self.embedding_verified_at > max_age
                    or not self.last_face or not sample.face_anchor):
                return False
            last_time, (x, y, span) = self.last_face
            cx, cy, width = sample.face_anchor
            if (now - last_time > .25 or math.hypot(cx - x, cy - y) > .18 * span
                    or abs(width - span) > .18 * span):
                return False
            self.last_face = (now, sample.face_anchor)
            return True

        if reference is None:
            return self.calibration is None or sample.face is not None
        if matches_face(reference, sample.face):
            self.face_verified_at = now
        else:
            if not (eyes_closed and self.face_verified_at is not None
                    and now - self.face_verified_at <= face_match_window
                    and self.last_face and sample.face_anchor):
                return False
            last_time, (x, y, span) = self.last_face
            cx, cy, width = sample.face_anchor
            if (now - last_time > .25 or math.hypot(cx - x, cy - y) > .18 * span
                    or abs(width - span) > .18 * span or not matches_closed_face(reference, sample.face)):
                return False
        self.last_face = (now, sample.face_anchor) if sample.face_anchor else None
        return True

    def process_frame(self, face_count, sample, now, dt, dispatch=True):
        """Consume one frame under the runtime lock; optionally return pending OS action."""
        c = self.controller
        current = self.preferences.current
        if self.face_scan is not None:
            fs = self.face_scan
            self.state.update(face_count=face_count, face=face_count == 1 and sample is not None,
                              fps=round(1 / max(dt, .001)))
            if face_count >= 2:
                fs.interrupt()
                fs.error = 'Phát hiện từ 2 người trở lên. Chỉ một người đứng trước camera.'
                self.state.update(status='FACE_SCAN', message=fs.error)
                return None
            if sample is None:
                fs.interrupt()
                fs.error = 'Đưa khuôn mặt vào giữa khung tròn.'
                self.state.update(status='FACE_SCAN', message=fs.error)
                return None
            if dt > .25:
                fs.interrupt()
            fs.error = ''
            result = fs.feed(sample, now)
            if result is not None:
                face_med, emb_avg = result
                self.complete_face_scan(face_med, emb_avg)
            else:
                self.state.update(status='FACE_SCAN', message=f'Đang quét Face ID cho {fs.name}…')
            return None
        cal = self.calibration
        reference = cal.face if cal else current.face if current else None
        ref_embedding = cal.face_embedding if cal else current.face_embedding if current else None
        blocked = None
        if face_count >= 2:
            blocked = 'MULTIPLE_FACES'
        elif sample is None:
            blocked = 'NO_FACE'
        elif not self.accepts_face(reference, sample, now, ref_embedding=ref_embedding):
            blocked = 'WRONG_FACE'
        elif self.real and not cal and reference is None and ref_embedding is None and c.profile:
            blocked = 'LEGACY_PROFILE'
        previous_status = self.state['status']
        self.state.update(face_count=face_count, face=blocked is None, fps=round(1 / max(dt, .001)))
        if blocked:
            self.last_face = self.face_verified_at = self.embedding_verified_at = None
            if blocked != 'WRONG_FACE':
                self.embedding_hits = 0
            self.last_face_anchor_embed = None
            c.feed(None, now)
            self.smooth = None
            if cal:
                cal.interrupt()
            self.state.update(status=blocked, progress=0, pending_screen_lock=None, direction='THANG',
                              eye_action='OPEN', x=0, y=0, left=1, right=1,
                              message=BLOCKED[blocked])
            return

        if cal:
            if dt > .25:
                cal.interrupt()
            if cal.face is None:
                cal.face = sample.face
            try:
                threshold = cal.feed(sample, now)
                if threshold:
                    self.save_calibration(threshold)
                else:
                    self.state.update(status='CALIBRATING', message=cal.step[1])
            except ValueError as exc:
                self.calibration = None
                self.state.update(status='PAUSED', face=False, message=str(exc),
                                  calibration_outcome='failed', calibration_error=str(exc))
                return
        else:
            self.state['status'] = 'PAUSED' if c.paused else 'ACTIVE'
            if previous_status in BLOCKED:
                self.state['message'] = (
                    self.state['calibration_error']
                    or ('Đã thấy khuôn mặt phù hợp. Nhấn Tiếp tục để nhận lệnh.'
                        if c.paused else 'Đã thấy một khuôn mặt phù hợp. Nhìn thẳng để nhận lệnh mới.')
                )

        profile = c.profile
        opened_l, opened_r = (profile.open_left, profile.open_right) if profile else (.30, .30)
        closed_l, closed_r = (profile.closed_left, profile.closed_right) if profile else (.03, .03)
        self.state.update(left=max(0, min(1, (sample.left - closed_l) / max(.01, opened_l - closed_l))),
                          right=max(0, min(1, (sample.right - closed_r) / max(.01, opened_r - closed_r))))
        if self.smooth is None or dt > .25:
            self.smooth = (sample.x, sample.y)
        alpha = 1 - math.exp(-dt / .08)
        self.smooth = tuple(old + alpha * (new - old) for old, new in zip(self.smooth, (sample.x, sample.y)))
        filtered = Sample(*self.smooth, sample.left, sample.right,
                          blink_left=sample.blink_left, blink_right=sample.blink_right)
        if profile:
            dx, dy = filtered.x - profile.center_x, filtered.y - profile.center_y
            self.state.update(x=max(-1, min(1, dx / (profile.right if dx > 0 else profile.left) / 2)),
                              y=max(-1, min(1, dy / (profile.down if dy > 0 else profile.up) / 2)))
        else:
            self.state.update(x=max(-1, min(1, (sample.x - .5) * 6)), y=max(-1, min(1, sample.y * 8)))
        cmd = c.feed(filtered, now, raw_sample=sample)
        pending = self.prepare_emit(cmd) if cmd else None
        direction = c.direction
        if c.paused and profile and not self.calibration:
            direction = profile.direction(filtered.x, filtered.y, c.threshold_scale, current=self.state['direction'])
        if profile:
            eye_mask, _ = c.eye_state(filtered)
        else:
            eye_mask = int(self.state['left'] < .5) | (2 * int(self.state['right'] < .5))
        eye_action = ('OPEN', 'LEFT', 'RIGHT', 'BOTH')[eye_mask]
        self.state.update(direction=direction, eye_action=eye_action, progress=c.progress,
                          pending_screen_lock=c.pending_screen_lock)
        if dispatch and pending is not None:
            self.dispatch_action(pending)
        return pending

    def run(self):
        cap = landmarker = None
        try:
            import cv2
            import mediapipe as mp
            from mediapipe.tasks import python as P
            from mediapipe.tasks.python import vision
            model = ROOT / 'models' / 'face_landmarker.task'
            if not model.exists():
                raise ValueError('Thiếu models/face_landmarker.task. Xem hướng dẫn README.')
            landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=P.BaseOptions(model_asset_path=str(model)),
                running_mode=vision.RunningMode.VIDEO,
                output_face_blendshapes=True, num_faces=2))
            sface_model = ROOT / 'models' / SFACE_MODEL_NAME
            recognizer = FaceRecognizer(sface_model) if sface_model.exists() else None
            cap = cv2.VideoCapture(self.camera)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            if not cap.isOpened():
                raise ValueError('Không mở được camera. Kiểm tra quyền Camera và chỉ số --camera.')
            last_ts = -1
            previous = time.monotonic()
            with self.lock:
                if not self.stop_event.is_set():
                    if self.face_scan is not None:
                        self.state.update(status='FACE_SCAN', message=f'Đang quét Face ID cho {self.face_scan.name}…')
                    elif self.controller.profile:
                        self.state.update(status='PAUSED', message='Đã tải ngưỡng. Nhìn vào camera rồi nhấn Tiếp tục.')
                    else:
                        self.begin_calibration()
            while not self.stop_event.is_set():
                with self.lock:
                    frame_epoch = self.frame_epoch
                ok, frame = cap.read()
                if not ok:
                    raise ValueError('Không đọc được camera. Hãy dừng và bật lại.')
                frame = cv2.flip(frame, 1)
                h, w = frame.shape[:2]
                now = time.monotonic()
                dt, previous = now - previous, now
                ts = max(last_ts + 1, int(now * 1000))
                last_ts = ts
                result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                    data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), ts)
                faces = result.face_landmarks
                sample = None
                if len(faces) == 1:
                    landmarks = faces[0]
                    p = [(q.x * w, q.y * h) for q in landmarks]
                    axes = head_roll_axes(p)
                    ax, ay = ratio(p, range(468, 473), (33, 133), axes)
                    bx, by = ratio(p, range(473, 478), (362, 263), axes)
                    face_anchor = (*p[1], math.dist(p[234], p[454]))
                    blink_l, blink_r = eye_blinks(result)
                    face_emb = None
                    if recognizer is not None:
                        with self.lock:
                            cal_now = self.calibration
                            cur_now = self.preferences.current
                            scanning_face = self.face_scan is not None
                            has_ref_emb = bool(not scanning_face and not cal_now
                                               and cur_now and cur_now.face_embedding is not None)
                            unverified = self.embedding_verified_at is None
                            since_check = now - self.last_embedding_check
                            prev_anchor = self.last_face_anchor_embed
                        moved = False
                        if prev_anchor is not None:
                            px, py, pspan = prev_anchor
                            cx, cy, cspan = face_anchor
                            if pspan > 1 and (math.hypot(cx - px, cy - py) > .15 * pspan or abs(cspan - pspan) > .15 * pspan):
                                moved = True
                        need_emb = ((scanning_face and since_check >= 0.10)
                                    or (has_ref_emb and ((unverified and since_check >= 0.14)
                                                         or moved or since_check >= 0.50)))
                        if need_emb:
                            face_emb = recognizer.extract(frame, landmarks)
                            with self.lock:
                                self.last_embedding_check = now
                                self.last_face_anchor_embed = face_anchor
                    pose = head_pose(landmarks, w, h)
                    sample = Sample((ax + bx) / 2, (ay + by) / 2, ear(p, EL), ear(p, ER),
                                    face_signature(landmarks, w, h), face_anchor, blink_l, blink_r, face_emb, pose)
                pending = None
                with self.lock:
                    if self.stop_event.is_set():
                        break
                    if frame_epoch == self.frame_epoch:
                        pending = self.process_frame(len(faces), sample, now, dt, dispatch=False)
                    need_jpeg = (self.jpeg is None
                                 or (now - self.frame_requested_at <= 2.0 and now - self.last_jpeg_at >= 1 / 12))
                    preview_status = self.state['status']
                    cur_prof = self.preferences.current
                    preview_face_id = bool(cur_prof and cur_prof.face_embedding is not None)
                if need_jpeg:
                    small = cv2.resize(frame, (640, 360))
                    draw_face_boxes(small, faces, preview_status, has_face_id=preview_face_id)
                    encoded_ok, encoded = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    if encoded_ok:
                        with self.lock:
                            if not self.stop_event.is_set():
                                self.jpeg = encoded.tobytes()
                                self.last_jpeg_at = now
                if pending is not None:
                    self.dispatch_action(pending)
        except Exception as exc:
            with self.lock:
                self.reset_input(require_frame=True)
                self.calibration = None
                self.state.update(status='ERROR', message=f'{type(exc).__name__}: {exc}')
        finally:
            if cap is not None:
                cap.release()
            if landmarker is not None:
                landmarker.close()
            with self.lock:
                self.jpeg = None
                self.state.update(running=False, face=False, face_count=0, progress=0)
