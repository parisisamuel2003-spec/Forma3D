import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import app
import offline_diagnostic as check
import runtime


def fake_bundle(root, model):
    # The CLI must use metadata only. These files are deliberately not executable/model data.
    engine = root / 'ai' / 'ollama.exe'
    engine.parent.mkdir(parents=True, exist_ok=True)
    engine.write_bytes(b'not an executable')
    models = root / 'models'
    repo, tag = model.split(':')
    manifest = models / 'manifests' / 'registry.ollama.ai' / 'library' / repo / tag
    manifest.parent.mkdir(parents=True, exist_ok=True)
    blobs = models / 'blobs'
    blobs.mkdir(exist_ok=True)
    descriptors = [{'digest': 'sha256:' + char * 64, 'size': n}
                   for char, n in [('a', 5), ('b', 11), ('c', 7)]]
    for desc in descriptors:
        (blobs / desc['digest'].replace(':', '-')).write_bytes(b'x' * desc['size'])
    manifest.write_text(json.dumps({'schemaVersion': 2, 'config': descriptors[0],
                                    'layers': descriptors[1:]}), encoding='utf-8')
    return manifest


class OfflineDiagnostic(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix='diagnóstico offline ')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.start = self.root / 'assets'
        self.ocr = self.root / 'ocr'
        self.ocr.mkdir()
        for lang in ('por', 'eng'):
            (self.ocr / f'{lang}.traineddata').write_bytes(b'not OCR data')
        environment = patch.dict(os.environ, {runtime.LOCAL_AI_ROOT: str(self.start),
                                              'FORMA3D_TESSDATA': str(self.ocr),
                                              'FORMA3D_LIGHT_PANEL': '1'})
        self.addCleanup(environment.stop)
        environment.start()
        mock_ocr = patch('vision.offline_ocr',
                         side_effect=lambda im, folder, language: check._LANGUAGES[language])
        self.addCleanup(mock_ocr.stop)
        self.reader = mock_ocr.start()

    def test_modes_verify_only_selected_model(self):
        fake_bundle(self.start, runtime.LIGHT_PANEL_MODEL)
        with patch('runtime.endpoint', side_effect=AssertionError('IA iniciou')), patch(
                'subprocess.Popen', side_effect=AssertionError('processo iniciado')), patch(
                'socket.socket', side_effect=AssertionError('rede acionada')):
            info = check.diagnose()
            self.assertTrue(info['pronto_para_ensaio'])
            self.assertEqual((info['modo'], info['modelo']), ('leve', runtime.LIGHT_PANEL_MODEL))
            self.assertEqual(info['arquivos_modelo']['conferidos'], 3)
            self.assertEqual(self.reader.call_count, 2)
            self.assertFalse(info['inferencia_testada'])
            self.assertFalse(info['hash_dos_pesos_verificado'])
            with patch.dict(os.environ, {'FORMA3D_LIGHT_PANEL': '0'}):
                wrong = check.diagnose()
                self.assertEqual((wrong['modo'], wrong['modelo']), ('geral', runtime.MODEL))
                self.assertEqual(wrong['arquivos_modelo']['estado'], 'manifesto_ausente')
                fake_bundle(self.start, runtime.MODEL)
                self.assertTrue(check.diagnose()['pronto_para_ensaio'])

    def test_manifest_invalid_and_oversized(self):
        file = fake_bundle(self.start, runtime.LIGHT_PANEL_MODEL)
        original = json.loads(file.read_text(encoding='utf-8'))
        for corrupt in (b'[', b' ' * (check._MAX_MANIFEST + 1), json.dumps({
                **original, 'layers': [{'digest': '../../../../foreign', 'size': 2}]}).encode(),
                json.dumps({**original, 'layers': [{'digest': 'sha256:' + 'b' * 64, 'size': True}]}).encode(),
                json.dumps({**original, 'layers': [original['config'] | {'size': 9}]}).encode()):
            with self.subTest(payload=corrupt[:40]):
                file.write_bytes(corrupt)
                info = check.diagnose()
                self.assertFalse(info['pronto_para_ensaio'])
                self.assertEqual(info['arquivos_modelo']['estado'], 'manifesto_invalido')

    def test_blobs_are_only_statted_and_bad_sizes_identified(self):
        manifest = fake_bundle(self.start, runtime.LIGHT_PANEL_MODEL)
        blobs = self.start / 'models' / 'blobs'
        (blobs / ('sha256-' + 'b' * 64)).write_bytes(b'truncated')
        (blobs / ('sha256-' + 'c' * 64)).unlink()
        real_open = Path.open

        def safe_open(path, *args, **kwargs):
            self.assertEqual(path, manifest)
            return real_open(path, *args, **kwargs)
        with patch.object(Path, 'open', safe_open):
            report = check.diagnose()['arquivos_modelo']
        self.assertEqual(report['conferidos'], 1)
        self.assertEqual([p['estado'] for p in report['problemas']], ['tamanho_divergente', 'arquivo_ausente'])

    def test_ocr_missing_and_wrong_text(self):
        fake_bundle(self.start, runtime.LIGHT_PANEL_MODEL)
        (self.ocr / 'eng.traineddata').unlink()
        self.reader.return_value = 'wrong text 123'
        self.reader.side_effect = None
        info = check.diagnose()
        self.assertFalse(info['pronto_para_ensaio'])
        self.assertEqual(info['ocr'], {'por': {'estado': 'texto_divergente'},
                                       'eng': {'estado': 'dados_ausentes'}})
        class NativeOcrError(Exception):
            pass
        self.reader.side_effect = NativeOcrError('OCR falhou')
        self.assertEqual(check.diagnose()['ocr']['por']['estado'], 'falha_leitura')

    def test_invalid_runtime_root(self):
        with patch.dict(os.environ, {runtime.LOCAL_AI_ROOT: 'relative/root'}):
            info = check.diagnose()
        self.assertEqual(info['ollama'], 'pasta_local_invalida')
        self.assertFalse(info['pronto_para_ensaio'])

    def test_cli_does_not_open_tk_or_overwrite(self):
        report = self.root / 'diagnóstico novo.json'
        with patch('app.App', side_effect=AssertionError('janela aberta')), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(app.main([check.OPTION, str(report)]), 1)
            old = report.read_bytes()
            self.assertEqual(app.main([check.OPTION, str(report)]), 2)
            self.assertEqual(report.read_bytes(), old)
            self.assertEqual(app.main([check.OPTION]), 2)
            self.assertEqual(app.main([check.OPTION, str(report.with_suffix('.txt'))]), 2)
            self.assertEqual(app.main([check.OPTION, str(self.root / 'missing' / 'out.json')]), 2)
        with patch('app.App') as interface:
            self.assertEqual(app.main([]), 0)
            interface.return_value.mainloop.assert_called_once()


@unittest.skipUnless(os.environ.get('FORMA3D_DIAGNOSTIC_EXE'), 'exige o executável congelado')
class PackagedDiagnostic(unittest.TestCase):
    def test_real_engine_for_ocr_and_local_manifest(self):
        exe = Path(os.environ['FORMA3D_DIAGNOSTIC_EXE']).resolve()
        with TemporaryDirectory(prefix='diagnóstico offline ') as folder:
            root = Path(folder)
            bundle = root / 'kit fake'
            manifest = fake_bundle(bundle, runtime.LIGHT_PANEL_MODEL)
            env = dict(os.environ, FORMA3D_LOCAL_AI_ROOT=str(bundle), FORMA3D_LIGHT_PANEL='1')
            env.pop('FORMA3D_TESSDATA', None)  # OCR must work from the frozen bundle.
            self.assertTrue((exe.parent / 'tessdata' / 'por.traineddata').is_file())

            def invoke(*args, **changes):
                p = subprocess.run([str(exe), check.OPTION, *map(str, args)], timeout=35,
                                   cwd=root, env=dict(env, **changes),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
                return p.returncode

            def read(file):
                return json.loads(file.read_text(encoding='utf-8'))

            good = root / 'resultado bom.json'
            self.assertEqual(invoke(good), 0)
            contents = good.read_bytes()
            info = read(good)
            self.assertEqual(info['ocr'], {'por': {'estado': 'ok'}, 'eng': {'estado': 'ok'}})
            self.assertEqual(info['arquivos_modelo']['conferidos'], 3)
            self.assertEqual(info['modelo'], runtime.LIGHT_PANEL_MODEL)
            self.assertFalse(info['inferencia_testada'])
            self.assertEqual(invoke(good), 2)
            self.assertEqual(good.read_bytes(), contents)
            self.assertEqual(invoke(), 2)
            general = root / 'geral.json'
            self.assertEqual(invoke(general, FORMA3D_LIGHT_PANEL='0'), 1)
            self.assertEqual(read(general)['arquivos_modelo']['estado'], 'manifesto_ausente')
            self.assertEqual(read(general)['modelo'], runtime.MODEL)
            manifest.write_text('invalid', encoding='utf-8')
            damaged = root / 'faltando.json'
            self.assertEqual(invoke(damaged, FORMA3D_TESSDATA=str(root / 'sem tessdata')), 1)
            self.assertEqual(read(damaged)['ocr'], {'por': {'estado': 'dados_ausentes'},
                                                    'eng': {'estado': 'dados_ausentes'}})
            self.assertEqual(read(damaged)['arquivos_modelo']['estado'], 'manifesto_invalido')
            corrupt = root / 'ocr quebrado'
            corrupt.mkdir()
            (corrupt / 'eng.traineddata').write_bytes(b'not an OCR model')
            corrupt_report = root / 'ocr-corrompido.json'
            self.assertEqual(invoke(corrupt_report, FORMA3D_TESSDATA=str(corrupt)), 1)
            self.assertEqual(read(corrupt_report)['ocr'], {'por': {'estado': 'dados_ausentes'},
                                                           'eng': {'estado': 'falha_leitura'}})
            self.assertEqual({p.name for p in root.iterdir()},
                             {'kit fake', good.name, general.name, damaged.name,
                              corrupt.name, corrupt_report.name})


if __name__ == '__main__':
    unittest.main()
