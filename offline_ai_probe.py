"""Require a real vision response from a running local Ollama, without the OCR path."""
import argparse
import base64
from http.client import HTTPConnection
from io import BytesIO
import json
import time

from PIL import Image, ImageDraw, ImageFont

from runtime import MODEL


EXPECTED = {'largura_mm': 1237, 'altura_mm': 648}
SCHEMA = {
    'type': 'object',
    'properties': {name: {'type': 'integer'} for name in EXPECTED},
    'required': list(EXPECTED),
    'additionalProperties': False,
}


def _diagram():
    image = Image.new('RGB', (1040, 680), 'white')
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.load_default(size=46)
    except TypeError:  # Pillow 10.0
        font = None

    def label(x, y, text):
        if font is not None:
            draw.text((x, y), text, fill='black', font=font)
        else:
            mark = Image.new('RGB', (250, 20), 'white')
            ImageDraw.Draw(mark).text((0, 0), text, fill='black')
            image.paste(mark.resize((750, 60), Image.Resampling.NEAREST), (x, y))

    draw.rectangle((105, 190, 570, 550), outline='black', width=5)
    draw.line((105, 120, 570, 120), fill='black', width=3)
    draw.line((105, 100, 105, 145), fill='black', width=3)
    draw.line((570, 100, 570, 145), fill='black', width=3)
    draw.line((610, 190, 610, 550), fill='black', width=3)
    draw.line((596, 190, 626, 190), fill='black', width=3)
    draw.line((596, 550, 626, 550), fill='black', width=3)
    label(238, 55, f"{EXPECTED['largura_mm']} mm")
    label(650, 340, f"{EXPECTED['altura_mm']} mm")
    stream = BytesIO()
    image.save(stream, 'PNG')
    return base64.b64encode(stream.getvalue()).decode('ascii')


def _request(port, path, payload=None, *, timeout):
    conn = HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        data = None if payload is None else json.dumps(payload).encode()
        conn.request('GET' if data is None else 'POST', path, body=data,
                     headers={'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:  # No redirect or fallback to the internet.
            raise RuntimeError(f'Ollama retornou HTTP {response.status} para {path}.')
        raw = response.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise RuntimeError('Resposta do Ollama excedeu o limite de teste.')
        return json.loads(raw)
    finally:
        conn.close()


def probe(port, *, timeout=180):
    if not 1 <= port <= 65535 or not 1 <= timeout <= 300:
        raise ValueError('Porta ou tempo limite inválido.')
    tags = _request(port, '/api/tags', timeout=min(timeout, 10))
    entries = tags.get('models', []) if isinstance(tags, dict) else []
    if not isinstance(entries, list) or not any(
        isinstance(item, dict) and str(item.get('name', '')).casefold() == MODEL.casefold()
        for item in entries
    ):
        raise RuntimeError(f'Modelo {MODEL} não encontrado no Ollama local.')
    start = time.monotonic()
    result = _request(port, '/api/chat', {
        'model': MODEL, 'stream': False, 'think': False, 'format': SCHEMA,
        'keep_alive': 0,
        'options': {'temperature': 0, 'num_ctx': 2048, 'num_predict': 96, 'num_gpu': 0},
        'messages': [{
            'role': 'user',
            'content': 'Leia as duas cotas em milímetros no desenho. A horizontal é largura_mm, '
                       'a vertical é altura_mm. Copie os números impressos; não meça o desenho.',
            'images': [_diagram()],
        }],
    }, timeout=timeout)
    if (not isinstance(result, dict) or result.get('done') is not True
            or result.get('done_reason') != 'stop'
            or str(result.get('model', '')).casefold() != MODEL.casefold()):
        raise RuntimeError('Ollama não concluiu a resposta do modelo solicitado.')
    count = result.get('eval_count')
    if type(count) is not int or count < 1:
        raise RuntimeError('Ollama não registrou geração de tokens.')
    try:
        dimensions = json.loads(result['message']['content'])
    except (KeyError, TypeError, ValueError) as exc:
        raise RuntimeError('O motor não retornou as cotas em JSON.') from exc
    if (dimensions != EXPECTED or any(type(v) is not int for v in dimensions.values())):
        raise RuntimeError('As cotas lidas pelo modelo não batem com o gabarito.')
    duration = result.get('load_duration')
    return {
        'modelo': MODEL, 'cotas_mm': dimensions, 'tokens': count,
        'tempo_s': round(time.monotonic() - start, 2),
        'carga_s': round(duration / 1e9, 3) if type(duration) in (int, float) else None,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True, type=int)
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.port, timeout=args.timeout), ensure_ascii=False))
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f'Falha no teste de IA local: {exc}\n')
