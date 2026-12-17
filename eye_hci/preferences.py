"""Local profiles, gesture bindings, and recent activity."""
from copy import deepcopy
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
PRESET_IDS = ('default', 'youtube', 'tiktok', 'browser', 'reading')
DEFAULT_PRESETS = {
    'default': {
        'PREV': {'kind': 'keys', 'keys': ['left']},
        'NEXT': {'kind': 'keys', 'keys': ['right']},
        'SCROLL UP': {'kind': 'scroll_up', 'amount': 3},
        'SCROLL DOWN': {'kind': 'scroll_down', 'amount': 3},
        'SELECT': {'kind': 'click'},
        'HOLD BOTH': {'kind': 'off'},
        'WINK LEFT': {'kind': 'off'},
        'WINK RIGHT': {'kind': 'off'},
    },
    'youtube': {
        'PREV': {'kind': 'seek_backward', 'seconds': 10},
        'NEXT': {'kind': 'seek_forward', 'seconds': 10},
        'SCROLL UP': {'kind': 'volume_up', 'percent': 10},
        'SCROLL DOWN': {'kind': 'volume_down', 'percent': 10},
        'SELECT': {'kind': 'video_play_pause'},
        'HOLD BOTH': {'kind': 'video_fullscreen'},
        'WINK LEFT': {'kind': 'youtube_prev', 'mode': 'history'},
        'WINK RIGHT': {'kind': 'youtube_next'},
    },
    'tiktok': {
        'PREV': {'kind': 'volume_down', 'percent': 10},
        'NEXT': {'kind': 'volume_up', 'percent': 10},
        'SCROLL UP': {'kind': 'short_prev'},
        'SCROLL DOWN': {'kind': 'short_next'},
        'SELECT': {'kind': 'click'},
        'HOLD BOTH': {'kind': 'video_mute'},
        'WINK LEFT': {'kind': 'tiktok_like'},
        'WINK RIGHT': {'kind': 'short_next'},
    },
    'browser': {
        'PREV': {'kind': 'browser_back'},
        'NEXT': {'kind': 'browser_forward'},
        'SCROLL UP': {'kind': 'scroll_up', 'amount': 4},
        'SCROLL DOWN': {'kind': 'scroll_down', 'amount': 4},
        'SELECT': {'kind': 'click'},
        'HOLD BOTH': {'kind': 'browser_reload'},
        'WINK LEFT': {'kind': 'tab_prev'},
        'WINK RIGHT': {'kind': 'tab_next'},
    },
    'reading': {
        'PREV': {'kind': 'page_up'},
        'NEXT': {'kind': 'page_down'},
        'SCROLL UP': {'kind': 'scroll_up', 'amount': 3},
        'SCROLL DOWN': {'kind': 'scroll_down', 'amount': 3},
        'SELECT': {'kind': 'click'},
        'HOLD BOTH': {'kind': 'off'},
        'WINK LEFT': {'kind': 'browser_back'},
        'WINK RIGHT': {'kind': 'browser_forward'},
    },
}
DEFAULT_BINDINGS = DEFAULT_PRESETS['default']
DEFAULT_TUNING = {'sensitivity': 100, 'dwell_ms': 400}
SEEK_MIN_SECONDS = 5
SEEK_MAX_SECONDS = 120
SEEK_STEP_SECONDS = 5
SEEK_DEFAULT_SECONDS = 10
VOLUME_MIN_STEP = 1
VOLUME_MAX_STEP = 50
VOLUME_DEFAULT_STEP = 10
YOUTUBE_PREV_MODES = ('history', 'playlist')
YOUTUBE_PREV_DEFAULT = 'history'
SIMPLE_KINDS = frozenset({
    'click', 'double_click', 'right_click',
    'volume_mute',
    'media_play_pause',
    'youtube_next',
    'short_next', 'short_prev', 'tiktok_like',
    'video_play_pause', 'video_fullscreen', 'video_mute',
    'browser_back', 'browser_forward', 'browser_reload',
    'tab_next', 'tab_prev', 'tab_close', 'tab_reopen',
    'page_up', 'page_down',
    'app_switch',
    'off',
})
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
        elif kind in ('seek_forward', 'seek_backward'):
            seconds = binding.get('seconds', SEEK_DEFAULT_SECONDS)
            if (type(seconds) is not int or not SEEK_MIN_SECONDS <= seconds <= SEEK_MAX_SECONDS
                    or seconds % SEEK_STEP_SECONDS != 0):
                raise ValueError(
                    f'Số giây tua phải là bội số của {SEEK_STEP_SECONDS}, từ {SEEK_MIN_SECONDS} đến {SEEK_MAX_SECONDS} giây.'
                )
            result[gesture] = {'kind': kind, 'seconds': seconds}
        elif kind in ('volume_up', 'volume_down'):
            percent = binding.get('percent', VOLUME_DEFAULT_STEP)
            if type(percent) is not int or not VOLUME_MIN_STEP <= percent <= VOLUME_MAX_STEP:
                raise ValueError(
                    f'Mức thay đổi âm lượng phải là số nguyên từ {VOLUME_MIN_STEP} đến {VOLUME_MAX_STEP}%.'
                )
            result[gesture] = {'kind': kind, 'percent': percent}
        elif kind == 'youtube_prev':
            mode = binding.get('mode', YOUTUBE_PREV_DEFAULT)
            if mode not in YOUTUBE_PREV_MODES:
                raise ValueError('Chế độ quay lại video trước không hợp lệ.')
            result[gesture] = {'kind': kind, 'mode': mode}
        elif kind == 'screen_lock':
            if gesture not in SCREEN_LOCK_GESTURES or sys.platform != 'darwin':
                raise ValueError('Khóa màn hình macOS chỉ dùng được với một hướng liếc hoặc nhắm giữ hai mắt.')
            hold_seconds = binding.get('hold_seconds', SCREEN_LOCK_DEFAULT)
            if type(hold_seconds) is not int or hold_seconds not in SCREEN_LOCK_TIMES:
                raise ValueError('Chọn thời gian khóa màn hình là 1, 3 hoặc 5 giây.')
            result[gesture] = {'kind': kind, 'hold_seconds': hold_seconds}
        elif kind in SIMPLE_KINDS:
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


def default_presets_copy(fallback_default=None):
    presets = deepcopy(DEFAULT_PRESETS)
    if fallback_default is not None:
        presets['default'] = deepcopy(fallback_default)
    return presets


def validate_preset_id(value):
    if not isinstance(value, str) or value not in PRESET_IDS:
        raise ValueError('Mẫu cấu hình không hợp lệ.')
    return value


def validate_presets(value):
    if not isinstance(value, dict) or set(value.keys()) != set(PRESET_IDS):
        raise ValueError('Cần cấu hình đầy đủ tất cả các mẫu.')
    return {preset_id: validate_bindings(value[preset_id]) for preset_id in PRESET_IDS}


def _normalize_bindings(saved_bindings):
    if not isinstance(saved_bindings, dict):
        raise ValueError('Cấu hình thao tác không hợp lệ.')
    migrated = dict(saved_bindings)
    for gesture, binding in saved_bindings.items():
        if isinstance(binding, dict) and binding.get('kind') in ('shutdown', 'screen_lock'):
            available = gesture in SCREEN_LOCK_GESTURES and sys.platform == 'darwin'
            migrated[gesture] = ({**binding, 'kind': 'screen_lock'} if available else {'kind': 'off'})
    return validate_bindings({**DEFAULT_BINDINGS, **migrated})


def _normalize_presets(saved_presets, fallback_default=None):
    base = default_presets_copy(fallback_default)
    if saved_presets is None:
        return base
    if not isinstance(saved_presets, dict):
        raise ValueError('Danh sách mẫu cấu hình không hợp lệ.')
    return {
        preset_id: (_normalize_bindings(saved_presets[preset_id])
                    if preset_id in saved_presets else base[preset_id])
        for preset_id in PRESET_IDS
    }


@dataclass(frozen=True)
class SavedProfile:
    name: str
    threshold: Profile | None = None
    face: tuple | None = None
    face_embedding: tuple | None = None
    bindings: dict | None = None
    tuning: dict | None = None
    presets: dict | None = None
    active_preset: str = 'default'
    auto_preset: bool = False


class Preferences:
    def __init__(self, legacy_path):
        self.path = legacy_path.with_name('settings.json')
        self.profiles = {}
        self.active = None
        self.bindings = deepcopy(DEFAULT_BINDINGS)
        self.presets = default_presets_copy()
        self.active_preset = 'default'
        self.auto_preset = False
        self.tuning = dict(DEFAULT_TUNING)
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
        active_preset = validate_preset_id(data.get('active_preset', 'default'))
        auto_preset = bool(data.get('auto_preset', False))
        presets = _normalize_presets(data.get('presets'), fallback_default=bindings)
        if data.get('presets') is not None:
            bindings = deepcopy(presets[active_preset])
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
            p_bindings = _normalize_bindings(record['bindings']) if record.get('bindings') is not None else deepcopy(bindings)
            p_active_preset = validate_preset_id(record.get('active_preset', active_preset if record.get('presets') is None else 'default'))
            if record.get('presets') is not None:
                p_presets = _normalize_presets(record['presets'], fallback_default=p_bindings)
                p_bindings = deepcopy(p_presets[p_active_preset])
                p_auto_preset = bool(record.get('auto_preset', False))
            elif record.get('bindings') is not None:
                p_presets = default_presets_copy(p_bindings)
                p_active_preset = 'default'
                p_auto_preset = bool(record.get('auto_preset', False))
            else:
                p_presets = deepcopy(presets)
                p_auto_preset = bool(record.get('auto_preset', auto_preset))
            p_tuning = validate_tuning(record['tuning']) if record.get('tuning') is not None else dict(tuning)
            profiles[identifier] = SavedProfile(profile_name(record['name']),
                Profile(**threshold).validate() if threshold is not None else None,
                tuple(face) if face is not None else None,
                loaded_emb,
                p_bindings,
                p_tuning,
                p_presets,
                p_active_preset,
                p_auto_preset)
        active = data['active']
        if (profiles and (not isinstance(active, str) or active not in profiles)
                or not profiles and active is not None):
            raise ValueError('Hồ sơ đang dùng không hợp lệ.')
        events = data['events']
        if not isinstance(events, list):
            raise ValueError('Lịch sử không hợp lệ.')
        self.profiles, self.active, self.bindings = profiles, active, bindings
        self.presets, self.active_preset, self.auto_preset = presets, active_preset, auto_preset
        self.tuning = tuning
        self.events = [event for event in events[:MAX_EVENTS] if isinstance(event, dict)]

    def save(self, **changes):
        fields = {key: changes.get(key, getattr(self, key))
                  for key in ('profiles', 'active', 'bindings', 'presets', 'active_preset', 'auto_preset', 'tuning', 'events')}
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
    def effective_presets(self):
        cur = self.current
        if cur is not None and cur.presets is not None:
            return cur.presets
        if cur is not None and cur.bindings is not None:
            return default_presets_copy(cur.bindings)
        return self.presets

    @property
    def effective_active_preset(self):
        cur = self.current
        if cur is not None:
            return cur.active_preset
        return self.active_preset

    @property
    def effective_auto_preset(self):
        cur = self.current
        if cur is not None:
            return cur.auto_preset
        return self.auto_preset

    @property
    def effective_bindings(self):
        return self.effective_presets[self.effective_active_preset]

    @property
    def effective_tuning(self):
        cur = self.current
        if cur is not None and cur.tuning is not None:
            return cur.tuning
        return self.tuning

    def log(self, gesture, binding, real, preset=None):
        entry = dict(command=gesture, binding=binding, real=real,
                     profile=self.current.name, time=datetime.now().astimezone().isoformat(timespec='seconds'))
        if preset:
            entry['preset'] = preset
        self.save(events=[entry, *self.events[:MAX_EVENTS - 1]])
