import io
import json
import os
from pathlib import Path, PureWindowsPath
import tempfile
import unittest
from unittest.mock import patch

import runtime


class LocalAIBundleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.app = self.base / 'candidate'
        self.app.mkdir()
        self.engine = self.base / 'installed AI bundle'
        self.models = self.engine / 'models'
        self.exe = self.engine / 'ai' / 'ollama.exe'
        self.exe.parent.mkdir(parents=True)
        self.exe.touch()
        self.models.mkdir()
        self._patch(patch.object(runtime, 'app_root', return_value=self.app))
        self._patch(patch.object(runtime, '_process', None))
        self._patch(patch.object(runtime, '_url', None))
        self._patch(patch.dict(os.environ, {
            runtime.LOCAL_AI_ROOT: str(self.engine),
            'OLLAMA_HOST': '192.0.2.1:1111',
            'FORMA3D_LIGHT_PANEL': '',
            'OLLAMA_NO_CLOUD': '0',
            'OLLAMA_NOPRUNE': '0',
            'OLLAMA_DEBUG_LOG_REQUESTS': '1',
            'LOCALAPPDATA': str(self.base / 'cache'),
        }))
        self.install = self._patch(patch.object(runtime, 'prepare_runtime'))
        self.pull = self._patch(patch.object(runtime.subprocess, 'run'))
        self.spawn = self._patch(patch.object(runtime.subprocess, 'Popen'))
        self.spawn.return_value.poll.return_value = None
        self.connect = self._patch(patch.object(runtime.urllib.request, 'build_opener'))

    def _patch(self, changer):
        value = changer.start()
        self.addCleanup(changer.stop)
        return value

    def tags(self, entries):
        self.connect.return_value.open.return_value = io.StringIO(json.dumps({'models': entries}))

    def test_explicit_bundle_used_with_portable_marker_and_no_download(self):
        (self.app / 'bootstrap.flag').touch()
        self.tags([{'name': runtime.MODEL}])
        self.assertFalse(runtime.needs_setup())
        self.assertEqual(runtime.paths(), (self.exe, self.models))
        result = runtime.endpoint()
        self.assertRegex(result, r'^http://127\.0\.0\.1:[0-9]+$')
        args, kwargs = self.spawn.call_args
        self.assertEqual(args[0], [str(self.exe), 'serve'])
        self.assertEqual(kwargs['cwd'], str(self.exe.parent))
        self.assertEqual(kwargs['env']['OLLAMA_MODELS'], str(self.models))
        self.assertEqual(kwargs['env']['OLLAMA_NO_CLOUD'], '1')
        self.assertEqual(kwargs['env']['OLLAMA_NOPRUNE'], '1')
        self.assertEqual(kwargs['env']['OLLAMA_DEBUG_LOG_REQUESTS'], '0')
        self.assertEqual(kwargs['env']['OLLAMA_HOST'], result.removeprefix('http://'))
        self.connect.return_value.open.assert_called_once_with(result + '/api/tags', timeout=1)
        self.assertFalse((self.models / 'forma3d-model-9b-ready').exists())
        self.install.assert_not_called()
        self.pull.assert_not_called()

    def test_home_isolated_only_for_child_inside_explicit_bundle(self):
        private=self.engine/'ollama-local'
        private.mkdir()
        self.tags([{'name': runtime.MODEL}])
        with patch.dict(os.environ,{'USERPROFILE':'parent-profile','HOME':'parent-home'}):
            runtime.endpoint()
            env=self.spawn.call_args.kwargs['env']
            self.assertEqual(env['USERPROFILE'],str(private.resolve()))
            self.assertEqual(env['HOME'],str(private.resolve()))
            self.assertEqual(os.environ['USERPROFILE'],'parent-profile')
            self.assertEqual(os.environ['HOME'],'parent-home')

    def test_missing_tag_shuts_down_without_download(self):
        (self.app / 'bootstrap.flag').touch()
        self.tags([{'name': 'alternate'}])
        with self.assertRaisesRegex(RuntimeError, 'Modelo .* não encontrado'):
            runtime.endpoint()
        self.spawn.return_value.terminate.assert_called_once()
        self.install.assert_not_called()
        self.pull.assert_not_called()

    def test_invalid_tag_document_does_not_leave_process_alive(self):
        self.tags(None)
        with self.assertRaisesRegex(RuntimeError, 'Modelo .* não encontrado'):
            runtime.endpoint()
        self.spawn.return_value.terminate.assert_called_once()
        self.pull.assert_not_called()

    def test_missing_executable_does_not_fall_back_to_network_or_bootstrap(self):
        self.exe.unlink()
        (self.app / 'bootstrap.flag').touch()
        self.assertFalse(runtime.needs_setup())
        with self.assertRaisesRegex(RuntimeError, 'Ollama ausente'):
            runtime.endpoint()
        self.install.assert_not_called()
        self.connect.assert_not_called()
        self.spawn.assert_not_called()

    def test_missing_models_dir_is_not_created(self):
        self.models.rmdir()
        with self.assertRaisesRegex(RuntimeError, 'Pasta models ausente'):
            runtime.endpoint()
        self.assertFalse(self.models.exists())
        self.spawn.assert_not_called()

    def test_relative_and_remote_paths_rejected(self):
        for path in ('ai-package', '//host/share'):
            with self.subTest(path=path), patch.dict(os.environ, {runtime.LOCAL_AI_ROOT: path}):
                with self.assertRaisesRegex(RuntimeError, 'pasta local absoluta'):
                    runtime.endpoint()
        self.spawn.assert_not_called()

    def test_windows_unc_and_extended_paths_rejected_before_any_lookup(self):
        for path in (r'\server\share', r'\?\C:\directory'):
            with self.subTest(path=path), patch.object(runtime, 'Path', PureWindowsPath):
                with patch.dict(os.environ, {runtime.LOCAL_AI_ROOT: '\\' + path}):
                    with self.assertRaisesRegex(RuntimeError, 'pasta local absoluta'):
                        runtime._configured_root()

    def test_light_profile_accepts_only_preinstalled_light_model_without_download(self):
        (self.app/'bootstrap.flag').touch()
        self.tags([{'name': runtime.LIGHT_PANEL_MODEL}])
        with patch.dict(os.environ, {'FORMA3D_LIGHT_PANEL':'1'}):
            self.assertFalse(runtime.needs_setup())
            runtime.endpoint()
        env=self.spawn.call_args.kwargs['env']
        self.assertEqual(env['OLLAMA_CONTEXT_LENGTH'],'2048')
        self.assertEqual(env['OLLAMA_NO_CLOUD'],'1')
        self.install.assert_not_called()
        self.pull.assert_not_called()

    def test_light_profile_never_falls_back_to_default_or_downloads(self):
        (self.app/'bootstrap.flag').touch()
        self.tags([{'name': runtime.MODEL}])
        with patch.dict(os.environ, {'FORMA3D_LIGHT_PANEL':'1'}):
            with self.assertRaisesRegex(RuntimeError,'0\.8b.*Nada foi baixado'):
                runtime.endpoint()
        self.spawn.return_value.terminate.assert_called_once()
        self.install.assert_not_called()
        self.pull.assert_not_called()

    def test_unconfigured_modes_retain_their_existing_paths(self):
        with patch.dict(os.environ, {runtime.LOCAL_AI_ROOT: ''}):
            self.assertFalse(runtime.needs_setup())
            self.assertEqual(runtime.paths(), (self.app/'ai'/'ollama.exe', self.app/'models'))
            (self.app / 'bootstrap.flag').touch()
            self.assertTrue(runtime.needs_setup())
            cache = self.base/'cache'/'Forma3D'/'local-ai-05'
            self.assertEqual(runtime.paths(), (cache/'ai'/'ollama.exe', cache/'models'))


@unittest.skipUnless(os.name == 'posix', 'O executável simulado usa shebang POSIX')
class LocalProcessIntegrationTest(unittest.TestCase):
    def test_launches_bundle_and_runs_visual_probe_on_same_loopback(self):
        from textwrap import dedent
        from urllib.parse import urlparse

        from offline_ai_probe import EXPECTED, probe

        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / 'runtime with spaces'
            executable = bundle / 'ai' / 'ollama.exe'
            executable.parent.mkdir(parents=True)
            (bundle / 'models').mkdir()
            executable.write_text(dedent(f"""\
                #!/usr/bin/env python3
                import json
                import os
                import sys
                from http.server import BaseHTTPRequestHandler, HTTPServer
                assert sys.argv[1:] == ['serve']
                assert os.environ['OLLAMA_NO_CLOUD'] == '1'
                host, port = os.environ['OLLAMA_HOST'].split(':')
                assert host == '127.0.0.1'
                class Handler(BaseHTTPRequestHandler):
                    def answer(self, x):
                        data = json.dumps(x).encode()
                        self.send_response(200)
                        self.send_header('Content-Length', str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                    def do_GET(self):
                        assert self.path == '/api/tags'
                        self.answer({{'models': [{{'name': {runtime.MODEL!r}}}]}})
                    def do_POST(self):
                        assert self.path == '/api/chat'
                        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                        assert data['model'] == {runtime.MODEL!r}
                        assert data['messages'][0]['images']
                        self.answer({{'model': {runtime.MODEL!r}, 'done': True, 'done_reason': 'stop',
                                     'eval_count': 12, 'message': {{'content': json.dumps({EXPECTED!r})}}}})
                HTTPServer((host, int(port)), Handler).serve_forever()
                """), encoding='utf-8')
            executable.chmod(0o755)
            with patch.dict(os.environ, {runtime.LOCAL_AI_ROOT: str(bundle)}), \
                    patch.object(runtime, '_process', None), patch.object(runtime, '_url', None):
                try:
                    url = runtime.endpoint()
                    proc = runtime._process
                    self.assertEqual(probe(urlparse(url).port, timeout=3)['cotas_mm'], EXPECTED)
                    self.assertEqual(runtime.endpoint(), url)
                    self.assertIs(runtime._process, proc)
                finally:
                    runtime.stop()
                self.assertIsNotNone(proc.poll())
