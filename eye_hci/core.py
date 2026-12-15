"""Camera-independent calibration and temporal gesture recognition.

All timestamps are monotonic seconds, supplied by the caller for replay/testing.
"""
from dataclasses import dataclass, asdict
import math
import statistics

DIRECTIONS = {'PHAI': 'NEXT', 'TRAI': 'PREV', 'LEN': 'SCROLL UP', 'XUONG': 'SCROLL DOWN'}
MIN_GAZE_SPAN = .008
SCREEN_LOCK_GESTURES = frozenset((*DIRECTIONS.values(), 'HOLD BOTH'))
SCREEN_LOCK_DEFAULT = 3
SCREEN_LOCK_TIMES = (1, SCREEN_LOCK_DEFAULT, 5)
STEPS = [('center', 'Nhìn thẳng, mở mắt'), ('left', 'Liếc sang trái, giữ đầu thẳng'),
         ('right', 'Liếc sang phải, giữ đầu thẳng'), ('up', 'Liếc lên trên'),
         ('down', 'Liếc xuống dưới'), ('open', 'Nhìn thẳng, mở mắt tự nhiên'),
         ('closed', 'Nhắm cả hai mắt và giữ đến khi nghe tiếng báo')]

@dataclass
class Sample:
    x: float
    y: float
    left: float
    right: float
    face: tuple | None = None
    face_anchor: tuple | None = None
    blink_left: float | None = None
    blink_right: float | None = None
    face_embedding: tuple | None = None
    head_pose: tuple | None = None

@dataclass
class Profile:
    center_x: float
    center_y: float
    left: float
    right: float
    up: float
    down: float
    ear_left: float
    ear_right: float
    open_left: float
    open_right: float
    closed_left: float
    closed_right: float
    version: int = 1

    def validate(self):
        values = asdict(self)
        if self.version != 1 or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in values.values()):
            raise ValueError('Hồ sơ không hợp lệ.')
        if any(not 0.003 <= v <= 2 for v in (self.left, self.right, self.up, self.down)):
            raise ValueError('Ngưỡng hướng nhìn không hợp lệ.')
        for closed, threshold, opened in ((self.closed_left, self.ear_left, self.open_left),
                                           (self.closed_right, self.ear_right, self.open_right)):
            if not 0 <= closed < threshold < opened <= 2:
                raise ValueError('Ngưỡng mở/nhắm mắt không hợp lệ.')
        return self

    HYSTERESIS = 0.78

    def direction(self, x, y, threshold_scale=1, current='THANG'):
        dx, dy = x - self.center_x, y - self.center_y
        nx = dx / (self.right if dx > 0 else self.left)
        ny = dy / (self.down if dy > 0 else self.up)
        scale = threshold_scale * self.HYSTERESIS if current != 'THANG' else threshold_scale
        if abs(nx) < scale and abs(ny) < scale:
            return 'THANG'
        return ('PHAI' if nx > 0 else 'TRAI') if abs(nx) >= abs(ny) else ('XUONG' if ny > 0 else 'LEN')

class FaceScan:
    """Strict multi-angle iPhone-style Face ID enrollment (center + 4 free-order head turns)."""
    CENTER_FRAMES = 14
    POSE_FRAMES = 10
    MIN_POSE_EMBEDDINGS = 3
    YAW_THRESHOLD = 0.095
    PITCH_THRESHOLD = 0.052
    DIRECTIONS = ('top', 'right', 'bottom', 'left')

    def __init__(self, mode, name, profile_id=None, stop_camera_after=False, require_embeddings=False):
        self.mode = mode  # 'add' or 'rescan'
        self.name = name
        self.profile_id = profile_id
        self.stop_camera_after = stop_camera_after
        self.require_embeddings = require_embeddings
        self.error = ''
        self.base_pose = None
        self.center_embedding = None
        self.active_pose = None
        self.buckets = {k: [] for k in ('center', *self.DIRECTIONS)}
        self.emb_buckets = {k: [] for k in ('center', *self.DIRECTIONS)}
        self.face_samples = []
        self.center_poses = []
        self.interrupt()

    def interrupt(self):
        self.active_pose = None

    def _bucket_done(self, key):
        target_frames = self.CENTER_FRAMES if key == 'center' else self.POSE_FRAMES
        if len(self.buckets[key]) < target_frames:
            return False
        if self.require_embeddings and len(self.emb_buckets[key]) < self.MIN_POSE_EMBEDDINGS:
            return False
        return True

    def _bucket_ratio(self, key):
        target_frames = self.CENTER_FRAMES if key == 'center' else self.POSE_FRAMES
        frame_r = min(1.0, len(self.buckets[key]) / target_frames)
        if not self.require_embeddings:
            return frame_r
        emb_r = min(1.0, len(self.emb_buckets[key]) / self.MIN_POSE_EMBEDDINGS)
        return min(frame_r, emb_r)

    def pose_progress(self):
        return {k: self._bucket_ratio(k) for k in ('center', *self.DIRECTIONS)}

    def progress(self, now=None):
        p = self.pose_progress()
        return (p['center'] + sum(p[d] for d in self.DIRECTIONS)) / 5.0

    @property
    def phase(self):
        return 'center' if self.base_pose is None else 'rotate'

    def _classify_direction(self, pose):
        if pose is None or self.base_pose is None:
            return None
        dyaw = pose[0] - self.base_pose[0]
        dpitch = pose[1] - self.base_pose[1]
        ny = abs(dyaw) / self.YAW_THRESHOLD
        np_ = abs(dpitch) / self.PITCH_THRESHOLD
        if ny < 1.0 and np_ < 1.0:
            return 'center'
        # Require a clear dominant axis so diagonal half-turns don't falsely satisfy a pose.
        if ny >= np_ * 1.15 and ny >= 1.0:
            return 'left' if dyaw < 0 else 'right'
        if np_ >= ny * 1.15 and np_ >= 1.0:
            return 'top' if dpitch < 0 else 'bottom'
        return None

    def feed(self, sample, now):
        from .face_id import SAME_PERSON_SCAN_THRESHOLD, average_embedding, cosine_similarity

        if sample is None or sample.face is None:
            self.interrupt()
            return None
        pose = sample.head_pose
        # Phase 1: capture frontal baseline & center embedding
        if self.base_pose is None:
            if pose is not None and abs(pose[0]) > 0.14:
                self.error = 'Nhìn thẳng vào giữa khung tròn để bắt đầu.'
                self.active_pose = None
                return None
            self.error = ''
            self.active_pose = 'center'
            self.buckets['center'].append(sample)
            self.face_samples.append(sample.face)
            if sample.face_embedding is not None:
                self.emb_buckets['center'].append(sample.face_embedding)
            if pose is not None:
                self.center_poses.append(pose)
            if self._bucket_done('center'):
                if self.center_poses:
                    self.base_pose = (
                        statistics.median(p[0] for p in self.center_poses),
                        statistics.median(p[1] for p in self.center_poses),
                    )
                else:
                    self.base_pose = (0.0, 0.0)
                if self.emb_buckets['center']:
                    self.center_embedding = average_embedding(self.emb_buckets['center'])
            return None

        # Phase 2: capture 4 head-turn angles (top, right, bottom, left) in any order
        direction = self._classify_direction(pose)
        self.active_pose = direction
        if direction in self.DIRECTIONS and not self._bucket_done(direction):
            if (sample.face_embedding is not None and self.center_embedding is not None
                    and cosine_similarity(self.center_embedding, sample.face_embedding) < SAME_PERSON_SCAN_THRESHOLD):
                self.error = 'Ảnh bị mờ hoặc không khớp khuôn mặt ban đầu. Xoay chậm và rõ hơn.'
                return None
            self.error = ''
            self.buckets[direction].append(sample)
            if sample.face_embedding is not None:
                self.emb_buckets[direction].append(sample.face_embedding)
        elif direction == 'center':
            self.error = ''

        if all(self._bucket_done(d) for d in self.DIRECTIONS):
            face_med = (tuple(statistics.median(vals) for vals in zip(*self.face_samples))
                        if self.face_samples else None)
            pose_embs = []
            for key in ('center', *self.DIRECTIONS):
                avg = average_embedding(self.emb_buckets[key])
                if avg is not None:
                    pose_embs.append(avg)
            return face_med, (tuple(pose_embs) if pose_embs else None)
        return None


class Calibration:
    SETTLE = 1.3
    COLLECT = 1.5
    CLOSED_COLLECT = .85
    CLOSED_GAP = .25

    def __init__(self):
        self.index = 0
        self.results = {}
        self.error = ''
        self.face = None
        self.face_embedding = None
        self.open_spread = (0.0, 0.0)
        self.closure = None
        self.interrupt()

    @property
    def step(self):
        return STEPS[self.index]

    def interrupt(self):
        self.started = None
        self.samples = []
        self.last_closed = None
        self.closed_frames = 0
        self.closure = None

    def retry_eyes(self):
        if self.step[0] != 'closed':
            raise ValueError('Chỉ có thể đo lại khi đang ở bước nhắm mắt.')
        self.index -= 1
        self.results.pop('open', None)
        self.open_spread = (0.0, 0.0)
        self.error = ''
        self.interrupt()

    def required_drops(self):
        opened = self.results['open']
        return tuple(max(.015, .10 * eye, 3 * spread)
                     for eye, spread in zip((opened.left, opened.right), self.open_spread))

    def closed_eyes(self, sample):
        opened = self.results['open']
        left, right = self.required_drops()
        return opened.left - sample.left >= left, opened.right - sample.right >= right

    def check_closure(self, sample, now):
        closure = self.closed_eyes(sample)
        if self.last_closed is not None and now - self.last_closed > self.CLOSED_GAP:
            self.interrupt()
        self.closure = closure
        if self.started is not None or all(closure):
            self.closed_frames += 1
        if all(closure):
            self.last_closed = now
            self.error = ''
            return True
        self.error = ('Chưa nhận rõ mắt phải đang nhắm.' if closure[0] else
                      'Chưa nhận rõ mắt trái đang nhắm.' if closure[1] else
                      'Chưa nhận rõ cả hai mắt đang nhắm.')
        return False

    def timing(self):
        return (0, self.CLOSED_COLLECT) if self.step[0] == 'closed' else (self.SETTLE, self.COLLECT)

    def progress(self, now):
        if self.started is None:
            return 0
        elapsed = (now - self.started) / sum(self.timing())
        if self.step[0] == 'closed':
            return min(.99, elapsed, len(self.samples) / 8)
        return min(1, elapsed)

    def feed(self, sample, now):
        closed_step = self.step[0] == 'closed'
        if closed_step and not self.check_closure(sample, now):
            return None
        settle, collect = self.timing()
        if self.started is None:
            self.started = now
        elapsed = now - self.started
        if elapsed >= settle:
            self.samples.append(sample)
        if elapsed < settle + collect:
            return None
        too_few = len(self.samples) < 8 or (closed_step and len(self.samples) < .75 * self.closed_frames)
        if too_few:
            if closed_step and elapsed < 2 * collect:
                self.error = 'Đang chờ đủ mẫu. Tiếp tục giữ hai mắt nhắm.'
                return None
            self.error = 'Quá ít mẫu. Giữ tư thế để thử lại bước này.'
            self.interrupt()
            return None
        fields = ('x', 'y', 'left', 'right')
        med = Sample(*(statistics.median(getattr(s, f) for s in self.samples) for f in fields))
        # Reject shaky gaze; closed eyes need only stable EAR, not stable iris.
        checked = ('left', 'right') if closed_step else fields
        if any(statistics.median(abs(getattr(s,f)-getattr(med,f)) for s in self.samples) >
               (0.035 if f in ('x', 'y') else 0.04) for f in checked):
            self.error = 'Mẫu chưa ổn định. Giữ đầu yên và thử lại bước này.'
            self.interrupt()
            return None
        step = self.step[0]
        if step in ('left', 'right', 'up', 'down'):
            center = self.results['center']
            span = {'left': center.x - med.x, 'right': med.x - center.x,
                    'up': center.y - med.y, 'down': med.y - center.y}[step]
            if span < MIN_GAZE_SPAN:
                self.error = 'Hướng này chưa khác đủ so với nhìn thẳng. Giữ đầu yên và liếc rõ hơn.'
                self.interrupt()
                return None
        if step == 'open':
            self.open_spread = tuple(
                statistics.median(abs(getattr(s, eye) - getattr(med, eye)) for s in self.samples)
                for eye in ('left', 'right'))
        if step == 'center':
            faces = [s.face for s in self.samples if s.face is not None]
            if faces:
                self.face = tuple(statistics.median(values) for values in zip(*faces))
        self.results[step] = med
        self.error = ''
        if self.index < len(STEPS)-1:
            self.index += 1
            self.interrupt()
            return None
        return self.build()

    def build(self):
        r = self.results
        c, o, closed = r['center'], r['open'], r['closed']
        spans = (c.x-r['left'].x, r['right'].x-c.x, c.y-r['up'].y, r['down'].y-c.y)
        if any(v < MIN_GAZE_SPAN for v in spans):
            raise ValueError('Chưa phân biệt được các hướng. Hiệu chuẩn lại, liếc rõ hơn và giữ đầu thẳng.')
        left, right = self.required_drops()
        if o.left - closed.left < left or o.right - closed.right < right:
            raise ValueError('Chưa phân biệt rõ mở/nhắm cả hai mắt. Hãy hiệu chuẩn lại.')
        return Profile(c.x, c.y, *(max(0.003, v*0.5) for v in spans),
                       (o.left+closed.left)/2, (o.right+closed.right)/2,
                       o.left, o.right, closed.left, closed.right).validate()

class Controller:
    DWELL = 0.4
    BLINK_MIN = 0.23
    BLINK_MAX = 0.5
    EYE_HOLD = 1.0
    WINK_MIN = .11
    WINK_MAX = .75
    WINK_COOLDOWN = .25
    COOLDOWN = 0.5

    def __init__(self):
        self.profile = None
        self.paused = True
        self.last_fire = -math.inf
        self.last_sample = None
        self.dwell = self.DWELL
        self.threshold_scale = 1
        self.screen_lock_holds = {}
        self.reset()

    def reset(self):
        self.hold = ''
        self.hold_since = None
        self.clear_blink()
        self.armed = False  # Requires neutral, open eyes after any interruption.
        self.eye_armed = False
        self.progress = 0
        self.pending_screen_lock = None
        self.direction = 'THANG'

    def set_profile(self, profile):
        self.profile = profile.validate()
        self.paused = True
        self.reset()

    def clear_blink(self):
        self.closed_since = None
        self.eye_mask = 0
        self.eye_since = None
        self.eye_durations = [0.0] * 4
        self.both_since = None

    @staticmethod
    def _fuse_closure(ear_closure, blend):
        if blend is None:
            return ear_closure
        b = max(0.0, min(1.0, blend))
        e = max(0.0, min(1.2, ear_closure))
        if ear_closure >= .68:
            return max(ear_closure, b)
        if b >= .65:
            return max(ear_closure, .45 * e + .55 * b)
        return .55 * e + .45 * b

    def eye_state(self, sample):
        p = self.profile
        left_ear = (p.open_left - sample.left) / (p.open_left - p.closed_left)
        right_ear = (p.open_right - sample.right) / (p.open_right - p.closed_right)
        has_blend = sample.blink_left is not None and sample.blink_right is not None
        if has_blend:
            left = self._fuse_closure(left_ear, sample.blink_left)
            right = self._fuse_closure(right_ear, sample.blink_right)
        else:
            left, right = left_ear, right_ear
        if left >= .42 and right <= .56 and left - right >= .23:
            return 1, False
        if right >= .42 and left <= .56 and right - left >= .23:
            return 2, False
        if has_blend:
            mask = int(left >= .50) | (2 * int(right >= .50))
        else:
            mask = int(sample.left < p.ear_left) | (2 * int(sample.right < p.ear_right))
        return mask, mask == 3 and min(left, right) >= .63

    def update_blink(self, mask, firm_close, now):
        if mask != self.eye_mask:
            if self.eye_mask:
                self.eye_durations[self.eye_mask] += now - self.eye_since
            self.eye_mask, self.eye_since = mask, now

        lock_seconds = self.screen_lock_holds.get('HOLD BOTH')
        if mask == 3 and (firm_close or lock_seconds is None):
            if self.both_since is None:
                self.both_since = now
            duration = lock_seconds if lock_seconds is not None else self.EYE_HOLD
            elapsed = now - self.both_since
            self.progress = min(1, elapsed / duration)
            self.pending_screen_lock = lock_seconds
            if elapsed >= duration and now - self.last_fire >= self.COOLDOWN:
                self.clear_blink()
                return 'HOLD BOTH'
        else:
            self.both_since = None
        if mask:
            if self.closed_since is None:
                self.closed_since = now
            return None
        if self.closed_since is None:
            return None
        duration = now - self.closed_since
        _, left, right, both = self.eye_durations
        self.clear_blink()
        if self.BLINK_MIN <= duration <= self.BLINK_MAX and both >= self.BLINK_MIN and both >= .65 * duration:
            return 'SELECT'
        if duration <= self.WINK_MAX and both < .12:
            dominant = max(left, right)
            if dominant >= self.WINK_MIN and dominant >= .65 * duration:
                return 'WINK LEFT' if left > right else 'WINK RIGHT'
        return None

    def emit_gesture(self, gesture, now):
        self.last_fire = now
        self.armed = False
        return gesture

    def feed(self, sample, now, raw_sample=None):
        gap = self.last_sample is not None and now - self.last_sample > .25
        self.last_sample = now
        if gap:
            self.reset()
        if sample is None or self.paused or self.profile is None:
            self.reset()
            return None

        self.progress = 0
        self.pending_screen_lock = None
        mask, firm_close = self.eye_state(sample)
        eye_gesture = self.update_blink(mask, firm_close, now) if self.eye_armed else None
        if mask:
            self.hold, self.hold_since = '', None
        else:
            self.eye_armed = True
        if eye_gesture:
            cooldown = self.WINK_COOLDOWN if eye_gesture in ('WINK LEFT', 'WINK RIGHT') else self.COOLDOWN
            if now - self.last_fire >= cooldown:
                self.eye_armed = False
                return self.emit_gesture(eye_gesture, now)
        if mask:
            return None

        profile = self.profile
        self.direction = profile.direction(sample.x, sample.y, self.threshold_scale, current=self.direction)
        if self.direction == 'THANG':
            self.armed = True
            self.hold, self.hold_since = '', None
            return None
        gesture = DIRECTIONS[self.direction]
        lock_seconds = self.screen_lock_holds.get(gesture)
        if lock_seconds is not None and raw_sample is not None:
            raw_direction = profile.direction(raw_sample.x, raw_sample.y, self.threshold_scale)
            if raw_direction != self.direction:
                self.hold, self.hold_since = '', None
                return None
        if self.direction != self.hold:
            self.hold, self.hold_since = self.direction, now
        duration = lock_seconds if lock_seconds is not None else self.dwell
        elapsed = now - self.hold_since
        if self.armed:
            self.progress = min(1, elapsed / duration)
            self.pending_screen_lock = lock_seconds
            if elapsed >= duration and now - self.last_fire >= self.COOLDOWN:
                return self.emit_gesture(gesture, now)
        return None
