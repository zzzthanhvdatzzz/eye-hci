import json
import math
from dataclasses import asdict
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import Mock, patch

from eye_hci.core import Profile, Sample
from eye_hci.preferences import FACE_PAIRS, SIGNATURE_SIZE
from eye_hci.runtime import Runtime, eye_blinks, head_roll_axes, ratio


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.legacy = Path(temp) / 'default.json'
        self.enterContext(patch('eye_hci.runtime.PROFILE', self.legacy))
        self.runtime = Runtime()
        self.threshold = Profile(.5, 0, .06, .06, .025, .025, .16, .17, .30, .32, .02, .02)
        self.face = (.7,) * SIGNATURE_SIZE
        self.other_face = (.85,) * SIGNATURE_SIZE

    def frame(self, now, face_count=1, face=None, x=.5, y=0, ear=.30):
        sample = Sample(x, y, ear, ear, self.face if face is None else face) if face_count == 1 else None
        self.runtime.process_frame(face_count, sample, now, .05)

    def add_calibrated(self, name, face, threshold=None):
        self.runtime.command('add_profile', name)
        self.runtime.begin_calibration()
        self.runtime.calibration.face = face
        self.runtime.save_calibration(threshold or self.threshold)
        return self.runtime.preferences.active

    def test_load_legacy_threshold_and_require_recalibration_for_real_control(self):
        self.legacy.write_text(json.dumps(asdict(self.threshold)))
        runtime = self.runtime = Runtime()
        self.assertEqual(runtime.controller.profile, self.threshold)
        self.assertTrue(runtime.controller.paused)
        runtime.state['running'] = True
        runtime.real = True
        self.frame(0)
        self.assertEqual(runtime.snapshot()['status'], 'LEGACY_PROFILE')
        with self.assertRaises(ValueError):
            runtime.command('resume')

    def test_calibration_uses_a_single_person_and_restarts_interrupted_step(self):
        runtime = self.runtime
        runtime.state['running'] = True
        runtime.command('calibrate')
        directions = [(0.5, 0, .30), (.36, 0, .30), (.64, 0, .30), (.5, -.06, .30),
                      (.5, .06, .30), (.5, 0, .30), (.5, 0, .04)]
        now = 0
        for index, (x, y, ear) in enumerate(directions):
            for _ in range(12 if index == 6 else 40):
                self.frame(now, x=x, y=y, ear=ear)
                now += .05
            self.frame(now, face_count=2)
            self.assertEqual(runtime.snapshot()['status'], 'MULTIPLE_FACES')
            self.assertEqual(runtime.calibration.index, index)
            self.assertEqual(runtime.calibration.samples, [])
            self.frame(now + .05, face=self.other_face, x=x, y=y, ear=ear)
            self.assertEqual(runtime.snapshot()['status'], 'WRONG_FACE')
            self.assertIsNone(runtime.calibration.started)
            now += .10
            for _ in range(59):
                self.frame(now, x=x, y=y, ear=ear)
                now += .05
        self.assertIsNone(runtime.calibration)
        self.assertTrue(runtime.snapshot()['profile'])
        self.assertEqual(Runtime().preferences.current.face, self.face)

    def test_selected_profile_blocks_other_faces_and_dispatches_only_its_thresholds(self):
        runtime = self.runtime
        lan = self.add_calibrated('Lan', self.face)
        other_threshold = Profile(.36, 0, .04, .04, .02, .02, .16, .17, .30, .32, .02, .02)
        self.add_calibrated('Minh', self.other_face, other_threshold)
        self.assertEqual(Runtime().controller.profile, other_threshold)

        runtime.state['running'] = True
        runtime.py = Mock()
        runtime.command('real', True)
        runtime.command('select_profile', lan)
        self.assertEqual(Runtime().controller.profile, self.threshold)
        self.assertFalse(runtime.snapshot()['can_resume'])
        self.frame(0)
        runtime.command('resume')
        for n in range(1, 7):
            self.frame(n * .05, x=.65)
        self.frame(.35, face_count=2)
        self.assertEqual(runtime.snapshot()['status'], 'MULTIPLE_FACES')
        for n in range(8, 20):
            self.frame(n * .05, face=self.other_face, x=.65)
        runtime.py.press.assert_not_called()
        self.assertEqual(runtime.snapshot()['status'], 'WRONG_FACE')

        for n in range(20, 32):
            self.frame(n * .05, x=.65)
        runtime.py.press.assert_not_called()
        for n in range(32, 36):
            self.frame(n * .05)
        for n in range(36, 50):
            self.frame(n * .05, x=.65)
        runtime.py.press.assert_called_once_with('right')
        self.assertEqual(Runtime().snapshot()['events'][0]['profile'], 'Lan')

    def test_closed_eye_landmark_shift_does_not_reset_continuous_calibration(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        runtime.state['running'] = True
        runtime.command('calibrate')
        cal = runtime.calibration
        cal.index = 6
        cal.face = self.face
        opened = Sample(.5, 0, .30, .32, self.face, (200, 160, 180))
        cal.results = {'center': opened, 'left': Sample(.36, 0, .30, .32),
                       'right': Sample(.64, 0, .30, .32), 'up': Sample(.5, -.06, .30, .32),
                       'down': Sample(.5, .06, .30, .32), 'open': opened}
        shifted = tuple(.85 if 33 in pair else value for pair, value in zip(FACE_PAIRS, self.face))
        closed = Sample(.5, 0, .05, .05, shifted, (201, 162, 181))
        runtime.process_frame(1, opened, 0, .05)
        runtime.process_frame(1, closed, .05, .05)
        self.assertEqual(runtime.state['status'], 'CALIBRATING')
        runtime.process_frame(2, None, .10, .05)
        runtime.process_frame(1, closed, .15, .05)
        self.assertEqual(runtime.state['status'], 'WRONG_FACE')
        self.assertEqual(cal.samples, [])
        runtime.process_frame(1, opened, .20, .05)
        for frame in range(5, 25):
            runtime.process_frame(1, closed, frame * .05, .05)
        self.assertIsNone(runtime.calibration)
        self.assertEqual(runtime.state['calibration_outcome'], 'saved')
        self.assertAlmostEqual(Runtime().controller.profile.closed_left, .05)

    def test_face_embedding_blocks_stranger_even_with_identical_geometry(self):
        from eye_hci.face_id import EMBEDDING_SIZE
        from eye_hci.preferences import SavedProfile
        owner_emb = tuple(1.0 if i == 0 else 0.0 for i in range(EMBEDDING_SIZE))
        stranger_emb = tuple(1.0 if i == 1 else 0.0 for i in range(EMBEDDING_SIZE))
        runtime = self.runtime
        runtime.preferences.save(
            profiles={'owner': SavedProfile('Chủ máy', self.threshold, self.face, owner_emb)},
            active='owner',
        )
        runtime.load_selected()
        runtime.state['running'] = True
        runtime.py = Mock()
        runtime.command('real', True)

        # Owner requires 2 consecutive verified 128-D SFace hits to unlock from unverified state
        owner_sample = Sample(.5, 0, .30, .32, self.face, (200, 160, 180), face_embedding=owner_emb)
        runtime.process_frame(1, owner_sample, 0.0, .05)
        self.assertFalse(runtime.snapshot()['can_resume'])
        runtime.process_frame(1, owner_sample, 0.15, .05)
        self.assertTrue(runtime.snapshot()['can_resume'])
        runtime.command('resume')
        self.assertEqual(runtime.snapshot()['status'], 'ACTIVE')

        # Stranger has identical 55D geometry but different 128-D embedding -> blocked immediately
        stranger_sample = Sample(.65, 0, .30, .32, self.face, (200, 160, 180), face_embedding=stranger_emb)
        runtime.process_frame(1, stranger_sample, 0.5, .05)
        self.assertEqual(runtime.snapshot()['status'], 'WRONG_FACE')
        runtime.py.press.assert_not_called()

    def test_scan_face_updates_embedding_without_losing_thresholds(self):
        from eye_hci.face_id import EMBEDDING_SIZE, matches_embedding, normalize_embedding
        # 5 realistic pose embeddings of the same person (high cosine with center, slight angle shift)
        base = [1.0 if i == 0 else 0.0 for i in range(EMBEDDING_SIZE)]
        pose_embs = [normalize_embedding(base)]
        for idx in range(1, 5):
            v = list(base)
            v[idx] = 0.45
            pose_embs.append(normalize_embedding(v))
        pose_seq = [
            ((0.0, 0.0), 14, pose_embs[0]),
            ((0.0, -0.065), 10, pose_embs[1]),
            ((0.115, 0.0), 10, pose_embs[2]),
            ((0.0, 0.065), 10, pose_embs[3]),
            ((-0.115, 0.0), 10, pose_embs[4]),
        ]
        runtime = self.runtime
        lan = self.add_calibrated('Lan', self.face)
        runtime.state['running'] = True
        runtime.command('begin_face_scan', {'mode': 'rescan', 'profile_id': lan})
        self.assertIsNotNone(runtime.snapshot()['face_scan'])
        self.assertIsNone(runtime.snapshot()['calibration'])

        # Phase 1: center baseline (14 frames)
        t = 0.0
        for _ in range(14):
            s = Sample(.5, 0, .30, .32, self.face, (200, 160, 180), face_embedding=pose_embs[0], head_pose=(0.0, 0.0))
            runtime.process_frame(1, s, t, .05)
            t += .05
        self.assertEqual(runtime.snapshot()['face_scan']['phase'], 'rotate')

        # Shallow head turn (below strict YAW_THRESHOLD=0.095) does not advance right pose
        for _ in range(12):
            s = Sample(.5, 0, .30, .32, self.face, (200, 160, 180), face_embedding=pose_embs[2], head_pose=(0.05, 0.0))
            runtime.process_frame(1, s, t, .05)
            t += .05
        self.assertEqual(runtime.snapshot()['face_scan']['poses']['right'], 0.0)

        # Turning clearly through all 4 directions completes enrollment with 5 pose embeddings
        for pose, count, emb in pose_seq[1:]:
            for _ in range(count):
                s = Sample(.5, 0, .30, .32, self.face, (200, 160, 180), face_embedding=emb, head_pose=pose)
                runtime.process_frame(1, s, t, .05)
                t += .05
        self.assertIsNone(runtime.face_scan)
        self.assertEqual(runtime.snapshot()['face_scan_outcome'], 'saved')
        reloaded = Runtime()
        self.assertEqual(reloaded.preferences.current.threshold, self.threshold)
        saved_embs = reloaded.preferences.current.face_embedding
        self.assertEqual(len(saved_embs), 5)
        for emb in pose_embs:
            self.assertTrue(matches_embedding(saved_embs, emb))
        stranger = tuple(1.0 if i == 99 else 0.0 for i in range(EMBEDDING_SIZE))
        self.assertFalse(matches_embedding(saved_embs, stranger))
        self.assertTrue(reloaded.snapshot()['profiles'][0]['has_face_id'])

    def test_add_profile_via_face_id_creates_profile_with_embedding(self):
        from eye_hci.face_id import EMBEDDING_SIZE
        owner_emb = tuple(1.0 if i == 7 else 0.0 for i in range(EMBEDDING_SIZE))
        runtime = self.runtime
        runtime.state['running'] = True
        runtime.command('begin_face_scan', {'mode': 'add', 'name': 'An'})
        self.assertEqual(runtime.snapshot()['face_scan']['mode'], 'add')
        pose_seq = [((0.0, 0.0), 14), ((0.0, -0.065), 10), ((0.115, 0.0), 10), ((0.0, 0.065), 10), ((-0.115, 0.0), 10)]
        t = 0.0
        for pose, count in pose_seq:
            for _ in range(count):
                s = Sample(.5, 0, .30, .32, self.face, (200, 160, 180), face_embedding=owner_emb, head_pose=pose)
                runtime.process_frame(1, s, t, .05)
                t += .05
        self.assertIsNone(runtime.face_scan)
        reloaded = Runtime()
        self.assertEqual(reloaded.preferences.current.name, 'An')
        self.assertIsNone(reloaded.preferences.current.threshold)
        self.assertEqual(len(reloaded.preferences.current.face_embedding), 5)

    def test_volume_up_and_down_bindings_dispatch_custom_and_default_percent(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        base = runtime.snapshot()['bindings']
        # Omitting percent defaults to 10% for backwards compatibility
        runtime.command('save_bindings', base | {
            'SCROLL UP': {'kind': 'volume_up'},
            'SCROLL DOWN': {'kind': 'volume_down'},
        })
        self.assertEqual(runtime.snapshot()['bindings']['SCROLL UP'], {'kind': 'volume_up', 'percent': 10})
        self.assertEqual(runtime.snapshot()['bindings']['SCROLL DOWN'], {'kind': 'volume_down', 'percent': 10})
        runtime.py = Mock()
        runtime.command('real', True)
        with patch('eye_hci.runtime.adjust_volume') as adjust:
            runtime.emit('SCROLL UP')
            runtime.emit('SCROLL DOWN')
            self.assertEqual(adjust.call_args_list, [((10, runtime.py),), ((-10, runtime.py),)])

        # Custom percentages persist across reload and dispatch exact deltas
        runtime.command('save_bindings', base | {
            'SCROLL UP': {'kind': 'volume_up', 'percent': 5},
            'SCROLL DOWN': {'kind': 'volume_down', 'percent': 25},
        })
        reloaded = Runtime()
        self.assertEqual(reloaded.snapshot()['bindings']['SCROLL UP'], {'kind': 'volume_up', 'percent': 5})
        self.assertEqual(reloaded.snapshot()['bindings']['SCROLL DOWN'], {'kind': 'volume_down', 'percent': 25})
        reloaded.py = Mock()
        reloaded.command('real', True)
        with patch('eye_hci.runtime.adjust_volume') as adjust:
            reloaded.emit('SCROLL UP')
            reloaded.emit('SCROLL DOWN')
            self.assertEqual(adjust.call_args_list, [((5, reloaded.py),), ((-25, reloaded.py),)])

        for bad in (0, -5, 51, 10.5, True, '10'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    runtime.command('save_bindings', base | {'SCROLL UP': {'kind': 'volume_up', 'percent': bad}})

    def test_each_profile_keeps_its_own_bindings_and_tuning(self):
        runtime = self.runtime
        lan = self.add_calibrated('Lan', self.face)
        lan_bindings = runtime.snapshot()['bindings'] | {'NEXT': {'kind': 'volume_up'}}
        runtime.command('save_configuration', {'bindings': lan_bindings, 'tuning': {'sensitivity': 125, 'dwell_ms': 300}})

        minh = self.add_calibrated('Minh', self.other_face)
        # New profile Minh starts with default config, not Lan's
        self.assertEqual(runtime.snapshot()['bindings']['NEXT'], {'kind': 'keys', 'keys': ['right']})
        self.assertEqual(runtime.snapshot()['tuning'], {'sensitivity': 100, 'dwell_ms': 400})
        minh_bindings = runtime.snapshot()['bindings'] | {'NEXT': {'kind': 'double_click'}}
        runtime.command('save_configuration', {'bindings': minh_bindings, 'tuning': {'sensitivity': 85, 'dwell_ms': 600}})

        # Switching back to Lan restores Lan's own bindings & tuning
        runtime.command('select_profile', lan)
        self.assertEqual(runtime.snapshot()['bindings']['NEXT'], {'kind': 'volume_up', 'percent': 10})
        self.assertEqual(runtime.snapshot()['tuning'], {'sensitivity': 125, 'dwell_ms': 300})
        self.assertAlmostEqual(runtime.controller.dwell, 0.3)

        # Switching to Minh restores Minh's own bindings & tuning (persisted across reload)
        reloaded = Runtime()
        reloaded.command('select_profile', minh)
        self.assertEqual(reloaded.snapshot()['bindings']['NEXT'], {'kind': 'double_click'})
        self.assertEqual(reloaded.snapshot()['tuning'], {'sensitivity': 85, 'dwell_ms': 600})
        self.assertAlmostEqual(reloaded.controller.dwell, 0.6)

    def test_custom_hotkey_scroll_click_and_disabled_gesture(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        bindings = runtime.snapshot()['bindings'] | {
            'NEXT': {'kind': 'keys', 'keys': ['command', 'shift', 't']},
            'SCROLL UP': {'kind': 'scroll_down', 'amount': 8},
            'PREV': {'kind': 'off'},
            'WINK RIGHT': {'kind': 'double_click'},
        }
        runtime.command('save_bindings', bindings)
        runtime.py = Mock()
        runtime.command('real', True)
        for gesture in ('NEXT', 'SCROLL UP', 'SELECT', 'PREV', 'WINK RIGHT'):
            runtime.emit(gesture)
        runtime.py.hotkey.assert_called_once_with('command', 'shift', 't')
        runtime.py.scroll.assert_called_once_with(-8)
        runtime.py.click.assert_called_once_with()
        runtime.py.doubleClick.assert_called_once_with(interval=.12)
        self.assertEqual(len(Runtime().snapshot()['events']), 4)

    def test_previous_configuration_loads_with_new_defaults(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        path = runtime.preferences.path
        data = json.loads(path.read_text())
        del data['tuning']
        del data['bindings']['WINK LEFT']
        del data['bindings']['WINK RIGHT']
        path.write_text(json.dumps(data))
        snapshot = Runtime().snapshot()
        self.assertTrue(snapshot['profile'])
        self.assertEqual(snapshot['tuning'], {'sensitivity': 100, 'dwell_ms': 400})
        self.assertEqual(snapshot['bindings']['WINK RIGHT']['kind'], 'off')

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS screen lock action')
    def test_screen_lock_dispatches_only_after_three_seconds_and_only_in_real_mode(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        runtime.state['running'] = True
        bindings = runtime.snapshot()['bindings'] | {'HOLD BOTH': {'kind': 'screen_lock'}}
        runtime.py = Mock()
        runtime.command('save_configuration', {
            'bindings': bindings, 'tuning': {'sensitivity': 125, 'dwell_ms': 300}})
        self.assertEqual(Runtime().controller.dwell, .30)
        self.assertEqual(Runtime().controller.threshold_scale, .8)
        self.frame(0)
        runtime.command('resume')
        self.frame(.01)
        for frame in range(1, 65):
            self.frame(frame / 20, ear=.025)
        runtime.py.hotkey.assert_not_called()
        self.assertEqual(runtime.snapshot()['events'][0]['command'], 'HOLD BOTH')
        self.assertFalse(runtime.snapshot()['events'][0]['real'])

        runtime.command('real', True)
        self.frame(3.25)
        runtime.command('resume')
        self.frame(3.30)
        for frame in range(67, 127):
            self.frame(frame / 20, ear=.025)
        runtime.py.hotkey.assert_not_called()
        self.frame(6.36, ear=.025)
        runtime.py.hotkey.assert_called_once_with('ctrl', 'command', 'q')
        self.assertTrue(runtime.controller.paused)


    @unittest.skipUnless(sys.platform == 'darwin', 'macOS screen lock action')
    def test_short_gesture_cannot_be_assigned_screen_lock(self):
        bindings = self.runtime.snapshot()['bindings'] | {'SELECT': {'kind': 'screen_lock'}}
        with self.assertRaises(ValueError):
            self.runtime.command('save_bindings', bindings)


    @unittest.skipUnless(sys.platform == 'darwin', 'macOS screen lock action')
    def test_saved_shutdown_binding_migrates_to_screen_lock(self):
        self.add_calibrated('Lan', self.face)
        path = self.runtime.preferences.path
        data = json.loads(path.read_text())
        data.pop('presets', None)
        for rec in data['profiles'].values():
            rec.pop('bindings', None)
            rec.pop('presets', None)
        data['bindings']['HOLD BOTH'] = {'kind': 'shutdown'}
        data['bindings']['SELECT'] = {'kind': 'shutdown'}
        path.write_text(json.dumps(data))
        snapshot = Runtime().snapshot()
        self.assertEqual(snapshot['bindings']['HOLD BOTH'], {'kind': 'screen_lock', 'hold_seconds': 3})
        self.assertEqual(snapshot['bindings']['SELECT']['kind'], 'off')

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS screen lock action')
    def test_screen_lock_duration_persists_and_rejects_unsupported_values(self):
        runtime = self.runtime
        bindings = runtime.snapshot()['bindings'] | {
            'HOLD BOTH': {'kind': 'screen_lock', 'hold_seconds': 5},
            'PREV': {'kind': 'screen_lock', 'hold_seconds': 1},
        }
        runtime.command('save_bindings', bindings)
        restored = Runtime()
        self.assertEqual(restored.controller.screen_lock_holds, {'HOLD BOTH': 5, 'PREV': 1})
        self.assertEqual(restored.snapshot()['screen_lock_default'], 3)
        with self.assertRaises(ValueError):
            runtime.command('save_bindings', bindings | {'PREV': {'kind': 'screen_lock', 'hold_seconds': 2}})

    def test_ratio_compensates_for_head_roll(self):
        # Straight face: symmetric outer corners 33 & 263 horizontal; eye corners with natural canthal tilt.
        base = {33: (80.0, 200.0), 133: (180.0, 208.0), 263: (380.0, 200.0),
                2: (150.0, 192.0), 3: (150.0, 192.0), 4: (150.0, 192.0), 5: (150.0, 192.0), 6: (150.0, 192.0)}
        rx0, ry0 = ratio(base, range(2, 7), (33, 133), head_roll_axes(base))
        # When head is straight (axes=(1, 0)), ratio matches the legacy unrotated formula exactly.
        rx_legacy, ry_legacy = ratio(base, range(2, 7), (33, 133))
        self.assertAlmostEqual(rx0, rx_legacy, places=6)
        self.assertAlmostEqual(ry0, ry_legacy, places=6)
        # Rotating the whole face by 25 deg (head roll) preserves rx and ry.
        angle = math.radians(25)
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        rotated = {k: (x * cos_a - y * sin_a, x * sin_a + y * cos_a) for k, (x, y) in base.items()}
        rx1, ry1 = ratio(rotated, range(2, 7), (33, 133), head_roll_axes(rotated))
        self.assertAlmostEqual(rx0, rx1, places=6)
        self.assertAlmostEqual(ry0, ry1, places=6)

    def test_process_frame_deferred_dispatch_runs_outside_lock(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        runtime.state['running'] = True
        runtime.py = Mock()
        runtime.command('real', True)
        self.frame(0)
        runtime.command('resume')
        self.frame(.05)
        pending = None
        for n in range(2, 16):
            sample = Sample(.65, 0, .30, .30, self.face)
            with runtime.lock:
                action = runtime.process_frame(1, sample, n * .05, .05, dispatch=False)
                if action is not None:
                    pending = action
                    break
        self.assertIsNotNone(pending)
        runtime.py.press.assert_not_called()
        runtime.dispatch_action(pending)
        runtime.py.press.assert_called_once_with('right')
        self.assertEqual(runtime.snapshot()['events'][0]['command'], 'NEXT')

    def test_get_jpeg_records_request_timestamp(self):
        runtime = self.runtime
        self.assertEqual(runtime.frame_requested_at, 0.0)
        runtime.jpeg = b'jpeg-bytes'
        self.assertEqual(runtime.get_jpeg(), b'jpeg-bytes')
        self.assertGreater(runtime.frame_requested_at, 0.0)

    def test_eye_blinks_maps_mirrored_frame_blendshapes(self):
        from types import SimpleNamespace
        empty = SimpleNamespace(face_blendshapes=[])
        self.assertEqual(eye_blinks(empty), (None, None))
        result = SimpleNamespace(face_blendshapes=[[
            SimpleNamespace(category_name='eyeBlinkRight', score=0.72),
            SimpleNamespace(category_name='eyeBlinkLeft', score=0.14),
        ]])
        self.assertEqual(eye_blinks(result), (0.72, 0.14))

    def test_eye_action_reports_open_winks_and_both_closed(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        runtime.state['running'] = True
        for sample, expected in (
            (Sample(.5, 0, .30, .32, self.face), 'OPEN'),
            (Sample(.5, 0, .03, .32, self.face), 'LEFT'),
            (Sample(.5, 0, .30, .03, self.face), 'RIGHT'),
            (Sample(.5, 0, .03, .03, self.face), 'BOTH'),
        ):
            runtime.process_frame(1, sample, 0.1, .05)
            self.assertEqual(runtime.snapshot()['eye_action'], expected)
        before_seq = runtime.snapshot()['gesture_seq']
        runtime.emit('SELECT')
        self.assertEqual(runtime.snapshot()['gesture_seq'], before_seq + 1)

    def test_youtube_and_seek_bindings_dispatch_and_persist(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        bindings = runtime.snapshot()['bindings'] | {
            'NEXT': {'kind': 'youtube_next'},
            'PREV': {'kind': 'youtube_prev', 'mode': 'playlist'},
            'SCROLL UP': {'kind': 'seek_forward', 'seconds': 25},
            'SCROLL DOWN': {'kind': 'seek_backward', 'seconds': 15},
            'SELECT': {'kind': 'video_play_pause'},
            'HOLD BOTH': {'kind': 'video_fullscreen'},
            'WINK LEFT': {'kind': 'video_mute'},
            'WINK RIGHT': {'kind': 'youtube_prev', 'mode': 'history'},
        }
        runtime.command('save_bindings', bindings)
        reloaded = Runtime()
        self.assertEqual(reloaded.snapshot()['bindings']['SCROLL UP'], {'kind': 'seek_forward', 'seconds': 25})
        self.assertEqual(reloaded.snapshot()['bindings']['SCROLL DOWN'], {'kind': 'seek_backward', 'seconds': 15})
        self.assertEqual(reloaded.snapshot()['bindings']['PREV'], {'kind': 'youtube_prev', 'mode': 'playlist'})
        self.assertEqual(reloaded.snapshot()['bindings']['WINK RIGHT'], {'kind': 'youtube_prev', 'mode': 'history'})

        reloaded.py = Mock()
        reloaded.command('real', True)
        for gesture in ('NEXT', 'PREV', 'SCROLL UP', 'SCROLL DOWN', 'SELECT', 'HOLD BOTH', 'WINK LEFT', 'WINK RIGHT'):
            reloaded.emit(gesture)
        expected_back = ('command', '[') if sys.platform == 'darwin' else ('alt', 'left')
        self.assertEqual(reloaded.py.hotkey.call_args_list, [
            (('shift', 'n'),),
            (('shift', 'p'),),
            (expected_back,),
        ])
        self.assertEqual(reloaded.py.press.call_args_list, [
            (('right',), {'presses': 5, 'interval': 0.03}),
            (('left',), {'presses': 3, 'interval': 0.03}),
            (('k',),),
            (('f',),),
            (('m',),),
        ])

    def test_seek_validation_and_defaults(self):
        runtime = self.runtime
        base = runtime.snapshot()['bindings']
        # Default seconds (10) and default youtube_prev mode ('history')
        runtime.command('save_bindings', base | {
            'NEXT': {'kind': 'seek_forward'},
            'PREV': {'kind': 'youtube_prev'},
        })
        saved = runtime.snapshot()['bindings']
        self.assertEqual(saved['NEXT'], {'kind': 'seek_forward', 'seconds': 10})
        self.assertEqual(saved['PREV'], {'kind': 'youtube_prev', 'mode': 'history'})
        for bad_seconds in (0, 3, 7, 125, -10, 10.0, True, '10'):
            with self.subTest(bad_seconds=bad_seconds):
                with self.assertRaises(ValueError):
                    runtime.command('save_bindings', base | {'NEXT': {'kind': 'seek_forward', 'seconds': bad_seconds}})
        with self.assertRaises(ValueError):
            runtime.command('save_bindings', base | {'PREV': {'kind': 'youtube_prev', 'mode': 'unknown'}})

    def test_browser_tab_mouse_and_media_bindings_dispatch(self):
        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        bindings = runtime.snapshot()['bindings'] | {
            'PREV': {'kind': 'browser_back'},
            'NEXT': {'kind': 'browser_forward'},
            'SCROLL UP': {'kind': 'page_up'},
            'SCROLL DOWN': {'kind': 'page_down'},
            'SELECT': {'kind': 'right_click'},
            'HOLD BOTH': {'kind': 'browser_reload'},
            'WINK LEFT': {'kind': 'tab_prev'},
            'WINK RIGHT': {'kind': 'tab_next'},
        }
        runtime.command('save_bindings', bindings)
        runtime.py = Mock()
        runtime.command('real', True)
        for gesture in ('PREV', 'NEXT', 'SCROLL UP', 'SCROLL DOWN', 'SELECT', 'HOLD BOTH', 'WINK LEFT', 'WINK RIGHT'):
            runtime.emit(gesture)
        if sys.platform == 'darwin':
            expected_hotkeys = [
                (('command', '['),),
                (('command', ']'),),
                (('command', 'r'),),
                (('ctrl', 'shift', 'tab'),),
                (('ctrl', 'tab'),),
            ]
        else:
            expected_hotkeys = [
                (('alt', 'left'),),
                (('alt', 'right'),),
                (('ctrl', 'r'),),
                (('ctrl', 'shift', 'tab'),),
                (('ctrl', 'tab'),),
            ]
        self.assertEqual(runtime.py.hotkey.call_args_list, expected_hotkeys)
        self.assertEqual(runtime.py.press.call_args_list, [(('pageup',),), (('pagedown',),)])
        runtime.py.rightClick.assert_called_once_with()

        # Verify tab_close, tab_reopen, app_switch, volume_mute, and media_play_pause
        more = runtime.snapshot()['bindings'] | {
            'PREV': {'kind': 'tab_close'},
            'NEXT': {'kind': 'tab_reopen'},
            'SCROLL UP': {'kind': 'app_switch'},
            'SCROLL DOWN': {'kind': 'volume_mute'},
            'SELECT': {'kind': 'media_play_pause'},
        }
        runtime.command('save_bindings', more)
        runtime.py.reset_mock()
        with patch('eye_hci.runtime.toggle_mute') as mute_mock, patch('eye_hci.runtime.send_media_play_pause') as media_mock:
            for gesture in ('PREV', 'NEXT', 'SCROLL UP', 'SCROLL DOWN', 'SELECT'):
                runtime.emit(gesture)
            mute_mock.assert_called_once_with(runtime.py)
            media_mock.assert_called_once_with(runtime.py)
        if sys.platform == 'darwin':
            self.assertEqual(runtime.py.hotkey.call_args_list, [
                (('command', 'w'),),
                (('command', 'shift', 't'),),
                (('command', 'tab'),),
            ])
        else:
            self.assertEqual(runtime.py.hotkey.call_args_list, [
                (('ctrl', 'w'),),
                (('ctrl', 'shift', 't'),),
                (('alt', 'tab'),),
            ])

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS Quartz hotkey flags')
    def test_macos_hotkey_sets_explicit_modifier_flags(self):
        import Quartz
        from eye_hci.runtime import _send_macos_hotkey

        posted = []

        def fake_create(_source, code, is_down):
            return {'code': code, 'down': is_down, 'flags': 0}

        def fake_set_flags(ev, flags):
            ev['flags'] = flags

        def fake_post(_tap, ev):
            posted.append(dict(ev))

        with patch('Quartz.CGEventCreateKeyboardEvent', side_effect=fake_create), \
             patch('Quartz.CGEventSetFlags', side_effect=fake_set_flags), \
             patch('Quartz.CGEventPost', side_effect=fake_post), \
             patch('eye_hci.runtime.time.sleep'):
            ok = _send_macos_hotkey('shift', 'n')
        self.assertTrue(ok)
        # Shift down -> N down (with Shift flag) -> N up (with Shift flag) -> Shift up (flags=0)
        self.assertEqual(len(posted), 4)
        self.assertEqual(posted[0], {'code': 0x38, 'down': True, 'flags': Quartz.kCGEventFlagMaskShift})
        self.assertEqual(posted[1], {'code': 0x2d, 'down': True, 'flags': Quartz.kCGEventFlagMaskShift})
        self.assertEqual(posted[2], {'code': 0x2d, 'down': False, 'flags': Quartz.kCGEventFlagMaskShift})
        self.assertEqual(posted[3], {'code': 0x38, 'down': False, 'flags': 0})

    def test_classify_context_distinguishes_youtube_browser_reading_default_and_self(self):
        from eye_hci.context import classify_context

        # YouTube inside browsers & PWAs
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'Lo-fi Beats - YouTube - Google Chrome'), 'youtube')
        self.assertEqual(classify_context('Safari', 'com.apple.Safari', 'Video', 'https://www.youtube.com/watch?v=abc'), 'youtube')
        self.assertEqual(classify_context('YouTube', 'com.google.Chrome.app.agimnkijcaahngcdmfeangaknmldooml', 'YouTube'), 'youtube')
        # TikTok, YouTube Shorts, Instagram/Facebook Reels -> 'tiktok'
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'TikTok - Make Your Day - Google Chrome'), 'tiktok')
        self.assertEqual(classify_context('Safari', 'com.apple.Safari', 'For You', 'https://www.tiktok.com/@user/video/123'), 'tiktok')
        self.assertEqual(classify_context('TikTok', 'com.tiktok.desktop', 'TikTok'), 'tiktok')
        self.assertEqual(classify_context('Firefox', 'org.mozilla.firefox', '(2) Shorts - YouTube — Mozilla Firefox'), 'tiktok')
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'Funny clip - YouTube', 'https://www.youtube.com/shorts/xyz'), 'tiktok')
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'Instagram', 'https://www.instagram.com/reels/abc/'), 'tiktok')
        # Generic web browsing
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'Wikipedia - Google Chrome'), 'browser')
        self.assertEqual(classify_context('Arc', 'company.thebrowser.Browser', 'GitHub'), 'browser')
        self.assertEqual(classify_context('Cốc Cốc', 'com.coccoc.Coccoc', 'VnExpress'), 'browser')
        # Reading apps & PDFs/Docs in browser
        self.assertEqual(classify_context('Preview', 'com.apple.Preview', 'Bao_Cao.pdf'), 'reading')
        self.assertEqual(classify_context('Microsoft Word', 'com.microsoft.Word', 'Report.docx'), 'reading')
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'Slides.pdf - Google Chrome'), 'reading')
        self.assertEqual(classify_context('Google Chrome', 'com.google.Chrome', 'Notes - Google Docs'), 'reading')
        # Non-browser apps (even if title mentions youtube or tiktok!) fall back to default
        self.assertEqual(classify_context('Code', 'com.microsoft.VSCode', 'youtube_test.py — eye-hci'), 'default')
        self.assertEqual(classify_context('Code', 'com.microsoft.VSCode', 'tiktok_notes.md — eye-hci'), 'default')
        self.assertEqual(classify_context('Finder', 'com.apple.finder', 'Documents'), 'default')
        # Iris Studio itself returns None so previous context is preserved
        self.assertIsNone(classify_context('Iris Studio', 'local.eye-hci.iris-studio', 'Iris Studio · Eye HCI'))
        self.assertIsNone(classify_context('Google Chrome', 'com.google.Chrome', 'Eye HCI · Iris Studio - Google Chrome'))

    def test_save_all_presets_once_and_auto_switch_by_context(self):
        from eye_hci.context import ActiveContext

        runtime = self.runtime
        self.add_calibrated('Lan', self.face)
        presets = runtime.snapshot()['presets']
        presets['youtube']['NEXT'] = {'kind': 'seek_forward', 'seconds': 15}
        presets['youtube']['SCROLL UP'] = {'kind': 'volume_up', 'percent': 5}
        presets['browser']['NEXT'] = {'kind': 'browser_forward'}
        presets['browser']['SCROLL UP'] = {'kind': 'scroll_up', 'amount': 7}
        presets['reading']['NEXT'] = {'kind': 'page_down'}
        presets['default']['NEXT'] = {'kind': 'keys', 'keys': ['right']}
        if sys.platform == 'darwin':
            presets['default']['HOLD BOTH'] = {'kind': 'screen_lock', 'hold_seconds': 5}
            presets['youtube']['HOLD BOTH'] = {'kind': 'video_fullscreen'}

        runtime.command('save_configuration', {
            'presets': presets,
            'active_preset': 'default',
            'auto_preset': True,
            'tuning': {'sensitivity': 110, 'dwell_ms': 350},
        })

        reloaded = Runtime()
        reloaded.py = Mock()
        reloaded.command('real', True)
        self.assertTrue(reloaded.preferences.effective_auto_preset)
        self.assertEqual(reloaded.preferences.effective_presets['youtube']['NEXT'], {'kind': 'seek_forward', 'seconds': 15})
        self.assertEqual(reloaded.preferences.effective_presets['browser']['SCROLL UP'], {'kind': 'scroll_up', 'amount': 7})

        # 1) Regular browser tab -> uses customized 'browser' preset
        with patch('eye_hci.runtime.detect_context', return_value=ActiveContext('browser', 'Google Chrome', 'Google')):
            reloaded.last_context_check = 0.0
            snap = reloaded.snapshot()
            self.assertEqual(snap['effective_preset'], 'browser')
            reloaded.emit('NEXT')
            reloaded.emit('SCROLL UP')
        expected_fwd = ('command', ']') if sys.platform == 'darwin' else ('alt', 'right')
        reloaded.py.hotkey.assert_called_once_with(*expected_fwd)
        reloaded.py.scroll.assert_called_once_with(7)
        self.assertEqual(reloaded.preferences.events[0]['preset'], 'browser')

        # 2) Switch to YouTube tab -> automatically switches to customized 'youtube' preset
        reloaded.py.reset_mock()
        with patch('eye_hci.runtime.detect_context', return_value=ActiveContext('youtube', 'Google Chrome', 'Song - YouTube')):
            reloaded.last_context_check = 0.0
            snap = reloaded.snapshot()
            self.assertEqual(snap['effective_preset'], 'youtube')
            if sys.platform == 'darwin':
                self.assertEqual(reloaded.controller.screen_lock_holds, {})
            with patch('eye_hci.runtime.adjust_volume') as adj:
                reloaded.emit('NEXT')
                reloaded.emit('SCROLL UP')
                adj.assert_called_once_with(5, reloaded.py)
        reloaded.py.press.assert_called_once_with('right', presses=3, interval=0.03)
        self.assertEqual(reloaded.preferences.events[0]['preset'], 'youtube')

        # 3) Briefly focusing Iris Studio (preset=None) preserves the last 'youtube' context
        reloaded.py.reset_mock()
        with patch('eye_hci.runtime.detect_context', return_value=ActiveContext(None, 'Iris Studio', 'Iris Studio')):
            reloaded.last_context_check = 0.0
            self.assertEqual(reloaded.snapshot()['effective_preset'], 'youtube')

        # 4) Switching to TikTok/Shorts uses the 'tiktok' preset and dispatches down/up/l
        reloaded.py.reset_mock()
        with patch('eye_hci.runtime.detect_context', return_value=ActiveContext('tiktok', 'Google Chrome', 'TikTok - Make Your Day')):
            reloaded.last_context_check = 0.0
            self.assertEqual(reloaded.snapshot()['effective_preset'], 'tiktok')
            reloaded.emit('SCROLL DOWN')
            reloaded.emit('SCROLL UP')
            reloaded.emit('WINK LEFT')
        self.assertEqual(reloaded.py.press.call_args_list, [(('down',),), (('up',),), (('l',),)])
        self.assertEqual(reloaded.preferences.events[0]['preset'], 'tiktok')

        # 5) Switching to Finder (default) restores default preset & its screen_lock_holds
        with patch('eye_hci.runtime.detect_context', return_value=ActiveContext('default', 'Finder', 'Desktop')):
            reloaded.last_context_check = 0.0
            self.assertEqual(reloaded.snapshot()['effective_preset'], 'default')
            if sys.platform == 'darwin':
                self.assertEqual(reloaded.controller.screen_lock_holds, {'HOLD BOTH': 5})

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS live window detection')
    def test_macos_detect_skips_floating_iris_studio_and_reads_chrome_youtube(self):
        from eye_hci import context as ctx_mod

        fake_ax = Mock()
        fake_ax.is_trusted.return_value = True
        # Simulate Iris Studio temporarily focused while Chrome YouTube sits at layer 0 behind it
        fake_ax.focused_pid.return_value = 9999
        fake_ax.window_info.return_value = ('PUBG Mobile - YouTube - Google Chrome', '')

        def fake_identity(pid, fallback=''):
            if pid == 9999:
                return ('Iris Studio', 'local.eye-hci.iris-studio')
            return ('Google Chrome', 'com.google.Chrome')

        with patch.object(ctx_mod, '_get_mac_ax', return_value=fake_ax), \
             patch.object(ctx_mod, '_pid_app_identity', side_effect=fake_identity), \
             patch.object(ctx_mod, '_cg_front_app', return_value=(667, 'Google Chrome', 'com.google.Chrome', '')):
            detected = ctx_mod._detect_macos()
        self.assertEqual(detected.preset, 'youtube')
        self.assertEqual(detected.app, 'Google Chrome')
        self.assertTrue(detected.ax_trusted)
        fake_ax.window_info.assert_called_once_with(667)

    def test_legacy_four_preset_settings_migrates_with_tiktok_default(self):
        runtime = self.runtime
        self.add_calibrated('Minh', self.face)
        presets = runtime.snapshot()['presets']
        presets['youtube']['NEXT'] = {'kind': 'seek_forward', 'seconds': 25}
        runtime.command('save_configuration', {
            'presets': presets,
            'active_preset': 'youtube',
            'auto_preset': True,
            'tuning': {'sensitivity': 100, 'dwell_ms': 400},
        })
        # Simulate an older 4-preset settings.json lacking 'tiktok'
        settings_path = self.legacy.with_name('settings.json')
        data = json.loads(settings_path.read_text(encoding='utf-8'))
        data['presets'].pop('tiktok', None)
        for rec in data['profiles'].values():
            if rec.get('presets'):
                rec['presets'].pop('tiktok', None)
        settings_path.write_text(json.dumps(data), encoding='utf-8')

        migrated = Runtime()
        snap = migrated.snapshot()
        self.assertEqual(snap['presets']['youtube']['NEXT'], {'kind': 'seek_forward', 'seconds': 25})
        self.assertEqual(snap['presets']['tiktok']['SCROLL DOWN'], {'kind': 'short_next'})
        self.assertEqual(snap['presets']['tiktok']['SCROLL UP'], {'kind': 'short_prev'})
        self.assertEqual(snap['presets']['tiktok']['WINK LEFT'], {'kind': 'tiktok_like'})
