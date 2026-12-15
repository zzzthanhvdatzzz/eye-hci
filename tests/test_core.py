import unittest
from eye_hci.core import Controller, Sample, Profile, Calibration

def profile():
    return Profile(.5,0,.06,.06,.02,.03,.16,.17,.3,.32,.02,.02)
def sample(x=.5,y=0,closed=False):
    return Sample(x,y,.02 if closed else .3,.02 if closed else .32)

class Gestures(unittest.TestCase):
    def active(self):
        c=Controller(); c.set_profile(profile()); c.paused=False; c.feed(sample(),0); return c
    def test_no_commands_without_profile_or_while_paused(self):
        c=Controller()
        for i in range(100): self.assertIsNone(c.feed(sample(.8),i/30))
        c.set_profile(profile())
        for i in range(100): self.assertIsNone(c.feed(sample(.8),i/30))
    def test_fps_independence(self):
        for fps in (15,30,60):
            c=self.active(); events=[]
            for i in range(1,fps+1):
                cmd=c.feed(sample(.8),i/fps)
                if cmd: events.append((i/fps,cmd))
            self.assertEqual(len(events),1)
            self.assertEqual(events[0][1],'NEXT')
            self.assertLessEqual(abs(events[0][0]-.4),2/fps)
    def test_cooldown_eventually_fires_after_dwell(self):
        c=self.active(); c.last_fire=.2
        result=[]
        for i in range(1,31):
            cmd=c.feed(sample(.8),i/30)
            if cmd: result.append(cmd)
        self.assertEqual(result,['NEXT'])
    def test_face_loss_cancels_hold_and_requires_neutral(self):
        c=self.active()
        for i in range(1,10): c.feed(sample(.8),i/30)
        c.feed(None,.31)
        for i in range(10,40): self.assertIsNone(c.feed(sample(.8),i/30))
        c.feed(sample(),1.34)
        result=[c.feed(sample(.8),1.34+i/30) for i in range(1,21)]
        self.assertEqual([v for v in result if v],['NEXT'])
    def test_blink_duration_and_no_gaze_while_closed(self):
        c=self.active()
        for i in range(1,11): self.assertIsNone(c.feed(sample(.8,closed=True),i/30))
        self.assertEqual(c.feed(sample(),.37),'SELECT')
    def test_short_and_long_blinks_do_not_click(self):
        for duration in (.1,.7):
            c=self.active()
            for i in range(1,round(duration*60)+1): c.feed(sample(closed=True),i/60)
            self.assertIsNone(c.feed(sample(),duration+1/60))
    def test_each_wink_uses_its_own_command(self):
        for closed, expected in ((Sample(.5, 0, .02, .32), 'WINK LEFT'),
                                 (Sample(.5, 0, .30, .02), 'WINK RIGHT')):
            controller = self.active()
            for frame in range(1, 13):
                self.assertIsNone(controller.feed(closed, frame / 40))
            self.assertEqual(controller.feed(sample(), .33), expected)
            self.assertIsNone(controller.feed(sample(), .36))

    def test_holding_both_eyes_fires_once_while_closed(self):
        controller = self.active()
        self.assertIsNone(controller.feed(sample(closed=True), .05))
        for frame in range(2, 21):
            self.assertIsNone(controller.feed(sample(closed=True), frame / 20))
        self.assertEqual(controller.feed(sample(closed=True), 1.05), 'HOLD BOTH')
        for frame in range(22, 41):
            self.assertIsNone(controller.feed(sample(closed=True), frame / 20))
        self.assertIsNone(controller.feed(sample(), 2.05))

    def test_break_in_closure_restarts_two_eye_hold(self):
        controller = self.active()
        for frame in range(1, 21):
            controller.feed(sample(closed=True), frame / 20)
        self.assertIsNone(controller.feed(Sample(.5, 0, .02, .32), 1.05))
        for frame in range(22, 42):
            self.assertIsNone(controller.feed(sample(closed=True), frame / 20))
        self.assertEqual(controller.feed(sample(closed=True), 2.11), 'HOLD BOTH')

    def test_too_short_overlap_cannot_become_two_eye_blink(self):
        controller = self.active()
        for frame in range(1, 13):
            controller.feed(Sample(.5, 0, .02, .32), frame / 40)
        controller.feed(sample(closed=True), .33)
        self.assertEqual(controller.feed(sample(), .36), 'WINK LEFT')

    def test_quick_asymmetric_wink_works_without_looking_at_center(self):
        controller = Controller()
        controller.set_profile(profile())
        controller.paused = False
        self.assertIsNone(controller.feed(sample(x=.65), 0))
        for frame in range(1, 6):
            self.assertIsNone(controller.feed(Sample(.65, 0, .165, .28), frame * .025))
        self.assertEqual(controller.feed(sample(x=.65), .15), 'WINK LEFT')
        self.assertIsNone(controller.feed(sample(x=.65), .20))
        for frame in range(10, 16):
            self.assertIsNone(controller.feed(Sample(.65, 0, .26, .15), frame * .025))
        self.assertEqual(controller.feed(sample(x=.65), .425), 'WINK RIGHT')

    def test_screen_lock_bindings_wait_three_seconds_and_restart_on_lost_input(self):
        for gesture, held in [('HOLD BOTH', sample(closed=True)), ('NEXT', sample(x=.75)),
                              ('PREV', sample(x=.25)), ('SCROLL UP', sample(y=-.08)),
                              ('SCROLL DOWN', sample(y=.09))]:
            with self.subTest(gesture=gesture):
                controller = self.active()
                controller.screen_lock_holds = {gesture: 3}
                for frame in range(1, 60):
                    self.assertIsNone(controller.feed(held, frame / 20))
                controller.feed(None, 3.0)
                controller.feed(sample(), 3.05)
                for frame in range(62, 122):
                    self.assertIsNone(controller.feed(held, frame / 20))
                self.assertEqual(controller.feed(held, 6.11), gesture)
                self.assertIsNone(controller.feed(held, 6.15))

    def test_screen_lock_direction_restarts_if_raw_gaze_leaves_before_smoothed_gaze(self):
        controller = self.active()
        controller.screen_lock_holds = {'NEXT': 3}
        held = sample(x=.75)
        for frame in range(1, 61):
            self.assertIsNone(controller.feed(held, frame / 20, raw_sample=held))
        self.assertIsNone(controller.feed(held, 3.05, raw_sample=sample()))
        self.assertEqual(controller.progress, 0)
        self.assertIsNone(controller.feed(held, 3.1, raw_sample=held))

    def test_screen_lock_uses_selected_duration_for_gaze_and_eye_hold(self):
        for gesture, held in [('HOLD BOTH', sample(closed=True)), ('NEXT', sample(x=.75))]:
            for seconds in (1, 3, 5):
                with self.subTest(gesture=gesture, seconds=seconds):
                    controller = self.active()
                    controller.screen_lock_holds = {gesture: seconds}
                    for frame in range(1, 1 + seconds * 20):
                        self.assertIsNone(controller.feed(held, frame / 20))
                    self.assertEqual(controller.pending_screen_lock, seconds)
                    self.assertEqual(controller.feed(held, seconds + .06), gesture)

    def test_tuning_can_recognize_a_smaller_faster_downward_glance(self):
        controller = self.active()
        for frame in range(1, 11):
            self.assertIsNone(controller.feed(sample(y=.023), frame / 20))
        controller.threshold_scale = 100 / 150
        controller.dwell = .25
        events = [controller.feed(sample(y=.023), frame / 20) for frame in range(11, 20)]
        self.assertEqual([event for event in events if event], ['SCROLL DOWN'])

    def test_direction_hysteresis_prevents_boundary_jitter(self):
        p = profile()  # center_x=.5, right=.06
        self.assertEqual(p.direction(.55, 0), 'THANG')
        self.assertEqual(p.direction(.57, 0), 'PHAI')
        # Slight dip to ~0.83x threshold stays PHAI when already looking PHAI.
        self.assertEqual(p.direction(.55, 0, current='PHAI'), 'PHAI')
        # Dropping well below hysteresis exits back to THANG.
        self.assertEqual(p.direction(.53, 0, current='PHAI'), 'THANG')

        controller = self.active()
        events = []
        for frame in range(1, 15):
            x = .57 if frame % 2 else .55  # Jitters slightly below 1.0x threshold
            cmd = controller.feed(sample(x=x), frame * .05)
            if cmd:
                events.append(cmd)
        self.assertEqual(events, ['NEXT'])

    def test_blendshapes_prevent_downward_gaze_false_blink(self):
        controller = self.active()
        # Downward gaze lowers upper eyelids (EAR dips below midpoint), but blink scores stay low.
        looking_down = Sample(.5, .06, .14, .15, blink_left=.12, blink_right=.12)
        events = [controller.feed(looking_down, frame * .05) for frame in range(1, 12)]
        self.assertEqual([e for e in events if e], ['SCROLL DOWN'])

    def test_blendshapes_reinforce_true_blink_when_ear_is_borderline(self):
        controller = self.active()
        # Glasses/lighting keep EAR slightly above midpoint, while blendshapes confirm closure.
        closed = Sample(.5, 0, .18, .19, blink_left=.85, blink_right=.85)
        opened = Sample(.5, 0, .30, .32, blink_left=.05, blink_right=.05)
        for frame in range(1, 11):
            self.assertIsNone(controller.feed(closed, frame / 30))
        self.assertEqual(controller.feed(opened, .37), 'SELECT')

    def test_low_blendshape_never_cancels_firm_ear_two_eye_hold(self):
        controller = self.active()
        controller.screen_lock_holds = {'HOLD BOTH': 3}
        # Firm EAR closure (~0.75) with moderate MediaPipe blink score (0.42) must still hold 3s.
        closed = Sample(.5, 0, .09, .09, blink_left=.42, blink_right=.42)
        for frame in range(1, 61):
            self.assertIsNone(controller.feed(closed, frame / 20))
        self.assertEqual(controller.feed(closed, 3.06), 'HOLD BOTH')

    def test_face_loss_cancels_blink(self):
        c=self.active();c.feed(sample(closed=True),.03);c.feed(None,.2)
        self.assertIsNone(c.feed(sample(),.35))
    def test_stall_does_not_complete_dwell(self):
        c=self.active();c.feed(sample(.8),.03)
        self.assertIsNone(c.feed(sample(.8),1.0))
    def test_paused_reset(self):
        c=self.active();c.feed(sample(.8),.03);c.paused=True;c.feed(sample(.8),.2)
        c.paused=False
        for i in range(7,30): self.assertIsNone(c.feed(sample(.8),i/30))

class CalibrationTests(unittest.TestCase):
    def test_calibration_and_interruption(self):
        cal=Calibration();cal.feed(sample(),0);cal.feed(sample(),1.5);cal.interrupt()
        self.assertEqual(cal.samples,[]);self.assertIsNone(cal.started)
        values=[sample(),sample(.36),sample(.64),sample(y=-.06),sample(y=.08),sample(),sample(closed=True)]
        now=2.;p=None
        for s in values:
            for i in range(90):
                result=cal.feed(s,now+i/30)
                if result: p=result;break
                if cal.started is None: break
            now+=3.1
        self.assertIsNotNone(p)
        self.assertAlmostEqual(p.left,.07)
        self.assertAlmostEqual(p.up,.03)
        self.assertEqual(p.direction(.64,0),'PHAI')
    def test_closed_calibration_accepts_only_both_closed_and_finishes_without_reopening(self):
        cal = Calibration()
        cal.index = 6
        cal.results = dict(center=sample(), left=sample(.36), right=sample(.64),
                           up=sample(y=-.06), down=sample(y=.08), open=sample())
        for frame in range(120):
            self.assertIsNone(cal.feed(sample(), frame / 30))
        self.assertEqual(cal.progress(4), 0)
        self.assertIsNone(cal.feed(Sample(.5, 0, .02, .32), 4.01))
        self.assertEqual(cal.samples, [])
        threshold = None
        for frame in range(31):
            threshold = cal.feed(sample(closed=True), 4.05 + frame / 30)
            if threshold:
                break
        self.assertIsNotNone(threshold)
        self.assertAlmostEqual(threshold.closed_left, .02)
        self.assertAlmostEqual(threshold.closed_right, .02)

    def test_closed_calibration_accepts_small_relative_drops_and_skips_a_noisy_frame(self):
        cal = Calibration()
        cal.index = 6
        cal.results = dict(center=sample(), left=sample(.36), right=sample(.64),
                           up=sample(y=-.06), down=sample(y=.08),
                           open=Sample(.5, 0, .19, .21))
        cal.open_spread = (.004, .005)
        closed = Sample(.5, 0, .165, .18)
        for frame in range(9):
            self.assertIsNone(cal.feed(closed, frame * .05))
        self.assertIsNone(cal.feed(Sample(.5, 0, .165, .21), .45))
        self.assertEqual(cal.closure, (True, False))
        self.assertIn('phải', cal.error)
        self.assertEqual(len(cal.samples), 9)
        threshold = None
        for frame in range(10, 19):
            threshold = cal.feed(closed, frame * .05)
            if threshold:
                break
        self.assertIsNotNone(threshold)
        self.assertAlmostEqual(threshold.closed_right, .18)

    def test_retry_eyes_keeps_gaze_measurements_and_discards_open_baseline(self):
        cal = Calibration()
        cal.index = 6
        cal.results = {'center': sample(), 'down': sample(y=.08), 'open': sample()}
        cal.retry_eyes()
        self.assertEqual(cal.step[0], 'open')
        self.assertEqual(set(cal.results), {'center', 'down'})
        self.assertIsNone(cal.started)

    def test_wrong_gaze_direction_retries_step_before_eye_calibration(self):
        cal = Calibration()
        cal.index = 1
        cal.results['center'] = sample()
        for frame in range(87):
            cal.feed(sample(.65), frame / 30)
        self.assertEqual(cal.step[0], 'left')
        self.assertNotIn('left', cal.results)
        self.assertIn('liếc rõ hơn', cal.error)

    def test_invalid_profiles(self):
        p=profile();p.up=float('nan')
        with self.assertRaises(ValueError):p.validate()
    def test_insufficient_range_rejected(self):
        cal=Calibration();cal.results={k:sample() for k in ('center','left','right','up','down','open','closed')}
        with self.assertRaises(ValueError):cal.build()

if __name__=='__main__':unittest.main()
