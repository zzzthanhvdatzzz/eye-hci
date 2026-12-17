import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from eye_hci.runtime import Runtime
from step6_hci import make_handler

class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch('eye_hci.runtime.PROFILE',Path(self.temp.name)/'default.json')
        self.patch.start()
        self.runtime=Runtime()
        self.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(self.runtime))
        self.worker=threading.Thread(target=self.server.serve_forever,daemon=True);self.worker.start()
        self.port=self.server.server_port
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.worker.join();self.patch.stop();self.temp.cleanup()
    def request(self,method,path,body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.port)
        conn.request(method,path,body,headers or {})
        res=conn.getresponse();data=res.read();conn.close();return res.status,data
    def test_static_and_state(self):
        for path in ('/','/app.js','/style.css','/api/state'):
            status,data=self.request('GET',path);self.assertEqual(status,200);self.assertTrue(data)
        status,data=self.request('GET','/api/state');state=json.loads(data)
        self.assertFalse(state['real']);self.assertFalse(state['running'])
    def test_profiles_and_bindings_over_http(self):
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'X-Eye-HCI': '1'}

        def post(action, value):
            body = json.dumps({'action': action, 'value': value})
            return self.request('POST', '/api/control', body, headers)[0]

        self.assertEqual(post('add_profile', 'Lan'), 200)
        first = json.loads(self.request('GET', '/api/state')[1])
        lan = first['active_profile']
        self.assertEqual(first['profiles'][0]['name'], 'Lan')
        self.assertEqual(post('add_profile', 'Minh'), 200)
        self.assertEqual(post('add_profile', 'An'), 200)
        self.assertEqual(post('add_profile', 'Hoa'), 400)
        self.assertEqual(post('select_profile', lan), 200)
        self.assertEqual(post('save_bindings', {}), 400)
        bindings = first['bindings']
        bindings['SCROLL UP'] = {'kind': 'keys', 'keys': ['Ctrl', 'Shift', 'T']}
        bindings['NEXT'] = {'kind': 'seek_forward', 'seconds': 20}
        bindings['PREV'] = {'kind': 'youtube_prev', 'mode': 'playlist'}
        bindings['WINK RIGHT'] = {'kind': 'youtube_next'}
        bindings['WINK LEFT'] = {'kind': 'browser_back'}
        bindings['SCROLL DOWN'] = {'kind': 'volume_down', 'percent': 15}
        self.assertEqual(post('save_bindings', bindings), 200)
        saved = Runtime().snapshot()
        self.assertEqual(saved['active_profile'], lan)
        self.assertEqual(saved['bindings']['SCROLL UP']['keys'], ['ctrl', 'shift', 't'])
        self.assertEqual(saved['bindings']['NEXT'], {'kind': 'seek_forward', 'seconds': 20})
        self.assertEqual(saved['bindings']['PREV'], {'kind': 'youtube_prev', 'mode': 'playlist'})
        self.assertEqual(saved['bindings']['WINK RIGHT'], {'kind': 'youtube_next'})
        self.assertEqual(saved['bindings']['WINK LEFT'], {'kind': 'browser_back'})
        self.assertEqual(saved['bindings']['SCROLL DOWN'], {'kind': 'volume_down', 'percent': 15})
        self.assertEqual(post('save_bindings', bindings | {'NEXT': {'kind': 'seek_forward', 'seconds': 7}}), 400)
        self.assertEqual(post('save_bindings', bindings | {'SCROLL DOWN': {'kind': 'volume_down', 'percent': 60}}), 400)
        # Save all 5 presets + auto_preset in one single configuration request
        all_presets = first['presets']
        all_presets['youtube']['NEXT'] = {'kind': 'seek_forward', 'seconds': 30}
        all_presets['tiktok']['WINK LEFT'] = {'kind': 'tiktok_like'}
        all_presets['tiktok']['SCROLL DOWN'] = {'kind': 'short_next'}
        all_presets['browser']['PREV'] = {'kind': 'browser_back'}
        self.assertEqual(post('save_configuration', {
            'presets': all_presets,
            'active_preset': 'tiktok',
            'auto_preset': True,
            'tuning': {'sensitivity': 105, 'dwell_ms': 350},
        }), 200)
        with patch('eye_hci.runtime.detect_context') as det:
            from eye_hci.context import ActiveContext
            det.return_value = ActiveContext('tiktok', 'Google Chrome', 'TikTok - Make Your Day')
            reloaded = Runtime().snapshot()
        self.assertTrue(reloaded['auto_preset'])
        self.assertEqual(reloaded['effective_preset'], 'tiktok')
        self.assertEqual(reloaded['presets']['youtube']['NEXT'], {'kind': 'seek_forward', 'seconds': 30})
        self.assertEqual(reloaded['presets']['tiktok']['WINK LEFT'], {'kind': 'tiktok_like'})
        self.assertEqual(reloaded['presets']['browser']['PREV'], {'kind': 'browser_back'})
        self.assertEqual(post('delete_profile', lan), 200)
        self.assertNotEqual(self.runtime.snapshot()['active_profile'], lan)

    def test_cross_origin_control_rejected(self):
        self.assertEqual(self.request('POST','/api/control','{"action":"pause"}')[0],403)
    def test_resume_blocked_until_ready(self):
        headers={'Origin':f'http://127.0.0.1:{self.port}','X-Eye-HCI':'1'}
        status,data=self.request('POST','/api/control','{"action":"resume"}',headers)
        self.assertEqual(status,400)
    def test_pause_and_stop(self):
        headers={'Origin':f'http://127.0.0.1:{self.port}','X-Eye-HCI':'1'}
        for action in ('pause','stop'):
            self.assertEqual(self.request('POST','/api/control',json.dumps({'action':action}),headers)[0],200)
    def test_wallpaper_success_and_fallback(self):
        with patch('eye_hci.desktop.wallpaper_image',return_value=b'fake-png'):
            self.assertEqual(self.request('GET','/api/wallpaper'),(200,b'fake-png'))
        with patch('eye_hci.desktop.wallpaper_image',side_effect=ValueError('Unavailable')):
            self.assertEqual(self.request('GET','/api/wallpaper')[0],404)
    def test_missing_camera_frame(self):
        self.assertEqual(self.request('GET','/api/frame')[0],204)

if __name__=='__main__':unittest.main()
