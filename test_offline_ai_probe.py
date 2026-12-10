import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from threading import Thread
import unittest

from PIL import Image

import offline_ai_probe as probe


class ProbeLoopbackTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.tags = {'models': [{'name': probe.MODEL}]}
        self.result = {
            'done': True, 'done_reason': 'stop', 'model': probe.MODEL,
            'message': {'content': json.dumps(probe.EXPECTED)},
            'eval_count': 24, 'load_duration': 1000000000,
        }
        self.status = 200
        test = self

        class LocalStub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_json(self, value, status=200):
                raw = json.dumps(value).encode()
                self.send_response(status)
                if status == 302:
                    self.send_header('Location', '/should-not-follow')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                test.calls.append((self.path, None))
                self.send_json(test.tags)

            def do_POST(self):
                size = int(self.headers['Content-Length'])
                test.calls.append((self.path, json.loads(self.rfile.read(size))))
                self.send_json(test.result, test.status)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), LocalStub)
        self.port = self.server.server_port
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02})
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def test_chat_reads_an_image_and_requires_generated_answer(self):
        result = probe.probe(self.port, timeout=3)
        self.assertEqual(result['cotas_mm'], probe.EXPECTED)
        self.assertEqual(result['tokens'], 24)
        self.assertEqual(result['carga_s'], 1)
        routes = [path for path, _ in self.calls]
        self.assertEqual(routes, ['/api/tags', '/api/chat'])
        payload = self.calls[1][1]
        self.assertIs(payload['think'], False)
        self.assertEqual(payload['keep_alive'], 0)
        message, = payload['messages']
        self.assertNotIn('1237', message['content'])
        self.assertNotIn('648', message['content'])
        data, = message['images']
        with Image.open(BytesIO(base64.b64decode(data, validate=True))) as image:
            self.assertEqual(image.format, 'PNG')
            self.assertEqual(image.size, (1040, 680))

    def test_model_not_present_never_calls_chat(self):
        self.tags = {'models': [{'name': 'other'}]}
        with self.assertRaisesRegex(RuntimeError, 'Modelo .* não encontrado'):
            probe.probe(self.port, timeout=3)
        self.assertEqual([path for path, _ in self.calls], ['/api/tags'])

    def test_does_not_pass_without_generated_tokens(self):
        self.result['eval_count'] = 0
        with self.assertRaisesRegex(RuntimeError, 'geração de tokens'):
            probe.probe(self.port, timeout=3)

    def test_rejects_wrong_or_truncated_dimensions(self):
        self.result['message']['content'] = json.dumps({'largura_mm': 1200, 'altura_mm': 600})
        with self.assertRaisesRegex(RuntimeError, 'não batem'):
            probe.probe(self.port, timeout=3)
        self.result['done_reason'] = 'length'
        with self.assertRaisesRegex(RuntimeError, 'não concluiu'):
            probe.probe(self.port, timeout=3)

    def test_rejects_redirect(self):
        self.status = 302
        with self.assertRaisesRegex(RuntimeError, 'HTTP 302'):
            probe.probe(self.port, timeout=3)
        self.assertEqual([path for path, _ in self.calls], ['/api/tags', '/api/chat'])
