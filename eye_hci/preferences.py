"""Local profiles, gesture bindings, and recent activity."""
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import math
import os
import string
import sys
from tempfile import NamedTemporaryFile

from .core import Profile, SCREEN_LOCK_DEFAULT, SCREEN_LOCK_GESTURES, SCREEN_LOCK_TIMES
from .face_id import matches_embedding, valid_embedding

MAX_PROFILES = 3
MAX_EVENTS = 100
FACE_POINTS = (1, 4, 6, 10, 33, 133, 168, 234, 263, 362, 454)
FACE_PAIRS = tuple((i, j) for index, i in enumerate(FACE_POINTS) for j in FACE_POINTS[index + 1:])
SIGNATURE_SIZE = len(FACE_PAIRS)
# Nose, forehead and cheeks move less than the eye area when the eyelids close.
CLOSED_FACE_POINTS = {1, 4, 6, 10, 234, 454}
CLOSED_FACE_PAIRS = tuple(index for index, pair in enumerate(FACE_PAIRS)
                          if set(pair) <= CLOSED_FACE_POINTS)
CHEEK_SPAN = FACE_PAIRS.index((234, 454))
DEFAULT_BINDINGS = {
    'PREV': {'kind': 'keys', 'keys': ['left']},
    'NEXT': {'kind': 'keys', 'keys': ['right']},
    'SCROLL UP': {'kind': 'scroll_up', 'amount': 3},
    'SCROLL DOWN': {'kind': 'scroll_down', 'amount': 3},
    'SELECT': {'kind': 'click'},
    'HOLD BOTH': {'kind': 'off'},
    'WINK LEFT': {'kind': 'off'},
    'WINK RIGHT': {'kind': 'off'},
}
DEFAULT_TUNING = {'sensitivity': 100, 'dwell_ms': 400}
KEYS = set(string.ascii_lowercase + string.digits) | {
    'alt', 'ctrl', 'shift', 'command', 'win', 'option', 'enter', 'esc', 'tab', 'space',
    'backspace', 'delete', 'insert', 'home', 'end', 'pageup', 'pagedown',
    'up', 'down', 'left', 'right', *(f'f{n}' for n in range(1, 13)),
}
KEY_ALIASES = {'cmd': 'command', 'control': 'ctrl', 'escape': 'esc',
               'return': 'enter', 'pgup': 'pageup', 'pgdn': 'pagedown'}
MODIFIERS = {'alt', 'ctrl', 'shift', 'command', 'option', 'win'}
KEY_OPTIONS = sorted(KEYS - ({'win', 'insert'} if sys.platform == 'darwin' else {'command', 'option'}))


def valid_signature(values):
    return (isinstance(values, (list, tuple)) and len(values) == SIGNATURE_SIZE
            and all(type(v) in (int, float) and 0 < v < 5 for v in values))


def face_signature(landmarks, width, height):
    # Normalize 3D distances by the outer eye-corner span. Eyelids and lips are excluded.
    points = {i: (landmarks[i].x * width, landmarks[i].y * height, landmarks[i].z * width)
              for i in FACE_POINTS}
    scale = math.dist(points[33], points[263])
    if not math.isfinite(scale) or scale < 1:
        return None
    values = tuple(math.dist(points[i], points[j]) / scale for i, j in FACE_PAIRS)
    return values if valid_signature(values) else None


def matches_face(reference, observed):
    if observed is None:
        return False
    delta = [abs(a - b) for a, b in zip(reference, observed)]
    return max(delta) <= 0.125 and math.sqrt(sum(d * d for d in delta) / len(delta)) <= 0.052


def matches_closed_face(reference, observed):
    if not valid_signature(observed):
        return False
    # The usual scale uses eye corners, so scale the stable distances by cheek width here.
    delta = [abs(reference[i] / reference[CHEEK_SPAN] - observed[i] / observed[CHEEK_SPAN])
             for i in CLOSED_FACE_PAIRS]
    return max(delta) <= .105 and math.sqrt(sum(d * d for d in delta) / len(delta)) <= .045


def profile_name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 40 or not value.strip().isprintable():
        raise ValueError('Tên hồ sơ phải có từ 1 đến 40 ký tự.')
    return value.strip()


def validate_bindings(value):
    if not isinstance(value, dict) or value.keys() != DEFAULT_BINDINGS.keys():
        raise ValueError('Cần cấu hình đầy đủ các cử chỉ.')
    result = {}
    for gesture, binding in value.items():
        if not isinstance(binding, dict):
            raise ValueError('Thao tác không hợp lệ.')
        kind = binding.get('kind')
        if kind == 'keys':
            keys = binding.get('keys')
            if not isinstance(keys, list) or not 1 <= len(keys) <= 4 or not all(isinstance(k, str) for k in keys):
                raise ValueError('Nhập từ 1 đến 4 phím, ví dụ command+shift+t.')
            keys = [key.strip().lower() for key in keys]
            keys = [KEY_ALIASES.get(key, key) for key in keys]
            if len(set(keys)) != len(keys) or any(key not in KEYS for key in keys):
                raise ValueError(f'Phím tắt không hợp lệ cho cử chỉ {gesture}.')
            result[gesture] = {'kind': kind, 'keys': sorted(keys, key=lambda key: key not in MODIFIERS)}
        elif kind in ('scroll_up', 'scroll_down'):
            amount = binding.get('amount')
            if type(amount) is not int or not 1 <= amount <= 30:
                raise ValueError('Mức cuộn phải là số nguyên từ 1 đến 30.')
            result[gesture] = {'kind': kind, 'amount': amount}
        elif kind == 'screen_lock':
            if gesture not in SCREEN_LOCK_GESTURES or sys.platform != 'darwin':
                raise ValueError('Khóa màn hình macOS chỉ dùng được với một hướng liếc hoặc nhắm giữ hai mắt.')
            hold_seconds = binding.get('hold_seconds', SCREEN_LOCK_DEFAULT)
            if type(hold_seconds) is not int or hold_seconds not in SCREEN_LOCK_TIMES:
                raise ValueError('Chọn thời gian khóa màn hình là 1, 3 hoặc 5 giây.')
            result[gesture] = {'kind': kind, 'hold_seconds': hold_seconds}
        elif kind in ('click', 'double_click', 'volume_up', 'volume_down', 'off'):
            result[gesture] = {'kind': kind}
        else:
            raise ValueError('Thao tác không hợp lệ.')
    return result


def validate_tuning(value):
    if not isinstance(value, dict):
        raise ValueError('Cài đặt độ nhạy không hợp lệ.')
    sensitivity = value.get('sensitivity')
    dwell_ms = value.get('dwell_ms')
    if type(sensitivity) is not int or not 75 <= sensitivity <= 150:
        raise ValueError('Độ nhạy phải nằm trong khoảng 75–150%.')
    if type(dwell_ms) is not int or not 200 <= dwell_ms <= 1200:
        raise ValueError('Thời gian giữ hướng phải nằm trong khoảng 200–1.200 ms.')
    return {'sensitivity': sensitivity, 'dwell_ms': dwell_ms}


def _normalize_bindings(saved_bindings):
    if not isinstance(saved_bindings, dict):
        raise ValueError('Cấu hình thao tác không hợp lệ.')
    migrated = dict(saved_bindings)
    for gesture, binding in saved_bindings.items():
        if isinstance(binding, dict) and binding.get('kind') in ('shutdown', 'screen_lock'):
            available = gesture in SCREEN_LOCK_GESTURES and sys.platform == 'darwin'
            migrated[gesture] = ({**binding, 'kind': 'screen_lock'} if available else {'kind': 'off'})
    return validate_bindings({**DEFAULT_BINDINGS, **migrated})


@dataclass(frozen=True)
class SavedProfile:
    name: str
    threshold: Profile | None = None
    face: tuple | None = None
    face_embedding: tuple | None = None
    bindings: dict | None = None
    tuning: dict | None = None


class Preferences:
    def __init__(self, legacy_path):
        self.path = legacy_path.with_name('settings.json')
        self.profiles = {}
        self.active = None
        self.bindings = DEFAULT_BINDINGS
        self.tuning = DEFAULT_TUNING
        self.events = []
        self.warning = ''
        try:
            if self.path.exists():
                self.load(json.loads(self.path.read_text(encoding='utf-8')))
            elif legacy_path.exists():
                threshold = Profile(**json.loads(legacy_path.read_text(encoding='utf-8'))).validate()
                self.profiles = {'legacy': SavedProfile('Hồ sơ mặc định', threshold)}
                self.active = 'legacy'
        except (ValueError, TypeError, KeyError, OSError):
            self.warning = 'Không đọc được hồ sơ hoặc cấu hình đã lưu. Hãy kiểm tra thư mục profiles.'

    def load(self, data):
        if not isinstance(data, dict) or data.get('version') != 1:
            raise ValueError('Phiên bản cấu hình không hợp lệ.')
        records = data['profiles']
        if not isinstance(records, dict) or len(records) > MAX_PROFILES:
            raise ValueError('Danh sách hồ sơ không hợp lệ.')
        bindings = _normalize_bindings(data['bindings'])
        tuning = validate_tuning(data.get('tuning', DEFAULT_TUNING))
        profiles = {}
        for identifier, record in records.items():
            threshold = record['threshold']
            face = record['face']
            face_embedding = record.get('face_embedding')
            if face is not None and not valid_signature(face):
                raise ValueError('Dữ liệu khuôn mặt không hợp lệ.')
            if face_embedding is not None and not valid_embedding(face_embedding):
                raise ValueError('Dữ liệu nhận diện khuôn mặt không hợp lệ.')
            if face_embedding is not None and isinstance(face_embedding[0], (list, tuple)):
                loaded_emb = tuple(tuple(v) for v in face_embedding)
            elif face_embedding is not None:
                loaded_emb = tuple(face_embedding)
            else:
                loaded_emb = None
            p_bindings = _normalize_bindings(record['bindings']) if record.get('bindings') is not None else dict(bindings)
            p_tuning = validate_tuning(record['tuning']) if record.get('tuning') is not None else dict(tuning)
            profiles[identifier] = SavedProfile(profile_name(record['name']),
                Profile(**threshold).validate() if threshold is not None else None,
                tuple(face) if face is not None else None,
                loaded_emb,
                p_bindings,
                p_tuning)
        active = data['active']
        if (profiles and (not isinstance(active, str) or active not in profiles)
                or not profiles and active is not None):
            raise ValueError('Hồ sơ đang dùng không hợp lệ.')
        events = data['events']
        if not isinstance(events, list):
            raise ValueError('Lịch sử không hợp lệ.')
        self.profiles, self.active, self.bindings = profiles, active, bindings
        self.tuning = tuning
        self.events = [event for event in events[:MAX_EVENTS] if isinstance(event, dict)]

    def save(self, **changes):
        fields = {key: changes.get(key, getattr(self, key))
                  for key in ('profiles', 'active', 'bindings', 'tuning', 'events')}
        data = dict(fields, version=1, profiles={key: asdict(value) for key, value in fields['profiles'].items()})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as stream:
                temporary = stream.name
                json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            os.replace(temporary, self.path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        for key, value in fields.items():
            setattr(self, key, value)

    @property
    def current(self):
        return self.profiles.get(self.active)

    @property
    def effective_bindings(self):
        cur = self.current
        if cur is not None and cur.bindings is not None:
            return cur.bindings
        return self.bindings

    @property
    def effective_tuning(self):
        cur = self.current
        if cur is not None and cur.tuning is not None:
            return cur.tuning
        return self.tuning

    def log(self, gesture, binding, real):
        entry = dict(command=gesture, binding=binding, real=real,
                     profile=self.current.name, time=datetime.now().astimezone().isoformat(timespec='seconds'))
        self.save(events=[entry, *self.events[:MAX_EVENTS - 1]])
