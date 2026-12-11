"""A read-only check of bundled OCR and local AI assets, apart from its new JSON."""
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

import runtime

OPTION = '--diagnostico-offline'
_MAX_MANIFEST = 256 * 1024
_DIGEST = re.compile(r'sha256:[a-f0-9]{64}')
_LANGUAGES = {'por': 'MEDIDA CONFIRMADA 1237 MM', 'eng': 'VERIFIED WIDTH 648 MM'}


def _normalized(text):
    plain = unicodedata.normalize('NFKD', text)
    return ' '.join(re.findall(r'[A-Z0-9]+', plain.upper()))


def _ocr(folder, lang, sample):
    try:
        if not (folder / (lang + '.traineddata')).is_file():
            return {'estado': 'dados_ausentes'}
        from PIL import Image, ImageDraw, ImageFont
        from vision import offline_ocr

        image = Image.new('RGB', (1000, 250), 'white')
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.load_default(size=44)
        except TypeError:  # Pillow 10.0 still uses a fixed-size bitmap default.
            strip = Image.new('L', (250, 22), 'white')
            ImageDraw.Draw(strip).text((2, 3), sample, fill='black')
            image.paste(strip.resize((750, 66), Image.Resampling.NEAREST), (55, 80))
        else:
            draw.text((55, 80), sample, font=font, fill='black')
        text = offline_ocr(image, folder, language=lang)
        first_line = next((line for line in text.splitlines() if line.strip()), '')
        return {'estado': 'ok' if _normalized(first_line) == sample else 'texto_divergente'}
    except Exception:
        # The OCR library raises native-binding exceptions on malformed language data.
        # Report the failed probe without exposing filesystem paths or stopping the checks.
        return {'estado': 'falha_leitura'}


def _manifest(models, model):
    repository, tag = model.split(':', 1)
    path = models / 'manifests' / 'registry.ollama.ai' / 'library' / repository / tag
    empty = {'total': 0, 'conferidos': 0}
    try:
        if not path.is_file():
            return dict(empty, estado='manifesto_ausente')
        with path.open('rb') as stream:
            raw = stream.read(_MAX_MANIFEST + 1)
        if len(raw) > _MAX_MANIFEST:
            raise ValueError('manifesto extenso')
        obj = json.loads(raw)
        if not isinstance(obj, dict) or type(obj.get('schemaVersion')) is not int or obj['schemaVersion'] != 2:
            raise ValueError('schema')
        layers = obj['layers']
        if not isinstance(layers, list) or not 1 <= len(layers) <= 128:
            raise ValueError('camadas')
        expected = {}
        for row in [obj['config'], *layers]:
            digest, size = row['digest'], row['size']
            if not isinstance(digest, str) or not _DIGEST.fullmatch(digest) or type(size) is not int or size <= 0:
                raise ValueError('descritor')
            if expected.setdefault(digest, size) != size:
                raise ValueError('descritores contraditórios')
    except OSError:
        return dict(empty, estado='manifesto_inacessivel')
    except (ValueError, KeyError, TypeError, RecursionError):
        return dict(empty, estado='manifesto_invalido')

    problems = []
    for digest, size in expected.items():
        blob = models / 'blobs' / digest.replace(':', '-', 1)
        try:
            meta = blob.stat()
            if not stat.S_ISREG(meta.st_mode):
                reason = 'nao_e_arquivo'
            elif meta.st_size != size:
                reason = 'tamanho_divergente'
            else:
                continue
        except FileNotFoundError:
            reason = 'arquivo_ausente'
        except OSError:
            reason = 'arquivo_inacessivel'
        problems.append({'digest': digest, 'estado': reason})
    return {'estado': 'arquivos_presentes' if not problems else 'arquivos_incompletos',
            'total': len(expected), 'conferidos': len(expected) - len(problems),
            'problemas': problems}


def diagnose():
    light = runtime.light_panel_enabled()
    model = runtime.LIGHT_PANEL_MODEL if light else runtime.MODEL
    tess = Path(os.environ.get('FORMA3D_TESSDATA') or runtime.app_root() / 'tessdata')
    ocr = {lang: _ocr(tess, lang, sample) for lang, sample in _LANGUAGES.items()}
    try:
        exe, models = runtime.paths()
        try:
            meta = exe.stat()
            engine = 'arquivo_presente' if stat.S_ISREG(meta.st_mode) and meta.st_size > 0 else 'arquivo_invalido'
        except FileNotFoundError:
            engine = 'arquivo_ausente'
        except OSError:
            engine = 'arquivo_inacessivel'
        manifest = _manifest(models, model)
    except RuntimeError:
        engine = 'pasta_local_invalida'
        manifest = {'estado': 'nao_verificado', 'total': 0, 'conferidos': 0}
    ok = (all(row['estado'] == 'ok' for row in ocr.values()) and engine == 'arquivo_presente'
          and manifest['estado'] == 'arquivos_presentes')
    return {'schema': 1, 'pronto_para_ensaio': ok, 'modo': 'leve' if light else 'geral',
            'ocr': ocr, 'ollama': engine, 'modelo': model, 'arquivos_modelo': manifest,
            'inferencia_testada': False, 'hash_dos_pesos_verificado': False}


def run(args):
    if len(args) != 1 or Path(args[0]).suffix.lower() != '.json':
        if sys.stderr is not None:
            print(f'Uso: {OPTION} caminho-para-um-JSON-novo.json', file=sys.stderr)
        return 2
    try:
        with Path(args[0]).open('x', encoding='utf-8', newline='\n') as output:
            report = diagnose()
            output.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    except (OSError, ValueError):
        if sys.stderr is not None:
            print('Não foi possível criar um novo JSON nesse caminho.', file=sys.stderr)
        return 2
    return 0 if report['pronto_para_ensaio'] else 1
