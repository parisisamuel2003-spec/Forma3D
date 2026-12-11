"""A local vision suggestion is not a measurement or permission to export."""
from collections.abc import Mapping
import math
import re

from PIL import Image, ImageOps

from cabinet import input_fields
from part_recovery import box, data_for
from single_panel import COMPLEX, lines_for


FIELDS = ('largura_mm', 'altura_mm', 'espessura_mm')
QUESTIONS = {
    'largura_mm': 'Qual é a largura confirmada do painel, em mm?',
    'altura_mm': 'Qual é a altura confirmada do painel, em mm?',
    'espessura_mm': 'Qual é a espessura confirmada do painel, em mm?',
}
LABELS = {'largura_mm': 'largura', 'altura_mm': 'altura', 'espessura_mm': 'espessura'}
FORM_LABELS = {q: LABELS[key].capitalize() + ' (mm)' for key,q in QUESTIONS.items()}
PARSE_FIELDS = {'largura_mm': 'largura_mm', 'altura_mm': 'altura_mm', 'espessura_mm': 'chapa_mm'}
HEADER = re.compile(r'^(?:painel retangular\s*(?:\||[-:–])\s*chapa unica|painel\s*[-:–]\s*uma chapa retangular|chapa retangular unica)$')
UNSUPPORTED = re.compile(r'\b(?:arm[aá]rios?|estantes?|gaveteiros?|gavetas?|portas?|prateleiras?|ganchos?|dobradi[cç]as?|ferragens?|perfurad\w*|inclinad\w*)\b')
EXPLICIT = re.compile(r'^\s*(largura|altura|espessura)(?: total| da chapa| do painel)?\s*[:=–-]\s*(.+)$')
AMOUNT = re.compile(r'(?<![\d.,+-])(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b')
# The named object is required before a recovered cota can be proposed.
_THICKNESS_LABEL = r'espessura (?:da chapa|do painel)'
_THICKNESS_NUMBER = r'[0-9]{1,4}(?:[.,][0-9]{1,3})?\s*(?:mm|cm|m)'
_THICKNESS_EXACT = re.compile(rf'{_THICKNESS_LABEL}\s*(?::|=|–|-)?\s*({_THICKNESS_NUMBER})\.?')
_THICKNESS_HEADER_ONLY = re.compile(rf'{_THICKNESS_LABEL}\s*[:=–-]?')
_THICKNESS_POSITION = re.compile(r'^(\d{1,4}),(\d{1,4}):\s+espessura[:=–-]?$')
SCHEMA = {
    'type': 'object',
    'properties': {key: {'type': ['integer', 'null']} for key in FIELDS},
    'required': list(FIELDS),
    'additionalProperties': False,
}


def inspect_source(text):
    """Use only explicit source labels; an OCR miss is not proof of absence."""
    rows = lines_for(text)
    if (
        sum(bool(HEADER.fullmatch(line)) for line in rows) != 1
        or rows.count('vista frontal') != 1
        or rows.count('vista superior') != 1
        or any(COMPLEX.search(line) or UNSUPPORTED.search(line) for line in rows)
    ):
        return None
    axes = {key: set() for key in FIELDS}
    for line in rows:
        match = EXPLICIT.fullmatch(line)
        named = _THICKNESS_EXACT.fullmatch(line)
        if not (match or named):
            continue
        label, tail = ('espessura', named[1]) if named else match.groups()
        key = label + '_mm'
        for number, unit in AMOUNT.findall(tail):
            try:
                value = input_fields({PARSE_FIELDS[key]: f'{number} {unit}'})[PARSE_FIELDS[key]]
            except ValueError:
                continue
            if _valid(key, value):
                axes[key].add(value)
    return axes


def _valid(key, number):
    return (type(number) in (int, float) and 1 <= number <=
            (100 if key == 'espessura_mm' else 15000) and math.isfinite(number))


def suggested(axes, data):
    values = {}
    disagreements = []
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        return values, disagreements
    for key in FIELDS:
        n = data[key]
        if type(n) is not int or not _valid(key, n):
            continue
        if len(axes[key]) > 1 or any(abs(source - n) > .5 for source in axes[key]):
            disagreements.append(LABELS[key])
        else:
            values[key] = n
    return values, disagreements


def review(state, *, warning=None):
    suggestions = state.get('suggestions', {})
    warnings = []
    if suggestions:
        values = '; '.join(f'{LABELS[key]}: {suggestions[key]:g} mm' for key in FIELDS if key in suggestions)
        warnings.append('Sugestões da IA, ainda não confirmadas: ' + values + '.')
    if (cropped := state.get('printed_crop_mm')) is not None:
        value = f'{cropped:g}'.replace('.', ',')
        warnings.append(f'Espessura lida no recorte da inscrição do painel: {value} mm. Confira antes de digitar.')
    if state.get('disagreements'):
        warnings.append('Sugestão descartada por divergência com a leitura da referência: '
                        + ', '.join(state['disagreements']) + '.')
    if state.get('error'):
        warnings.append(state['error'])
    if warning:
        warnings.append(warning)
    warnings.append('Confira o desenho e digite as três cotas. Não escolha entre cotas conflitantes sem confirmar a correta.')
    return {
        'unit': 'mm', 'overall_mm': [], 'pieces': [],
        'questions': list(QUESTIONS.values()), 'warnings': warnings,
        'light_panel_review': True,
        'reference_focus': state.get('printed_crop_focus'),
    }


def confirmed(replies):
    if not isinstance(replies, Mapping):
        return None
    values = {}
    for key, question in QUESTIONS.items():
        raw = replies.get(question)
        if not isinstance(raw, str) or not raw.strip():
            return None
        try:
            values[key] = input_fields({PARSE_FIELDS[key]: raw})[PARSE_FIELDS[key]]
        except (ValueError, KeyError):
            return None
        if not _valid(key, values[key]):
            return None
    w, h, t = (values[key] for key in FIELDS)
    if min(w, h) <= 2*t:
        return None
    geometry = data_for([box('Painel retangular para revisão', (0,0,0), (w,t,h))],
                        ['Cotas digitadas e conferidas pelo usuário. Chapa de referência, sem furos, '
                         'ferragens ou usinagem. Não usar para fabricação.'])
    return {**geometry, 'visual_draft': {'kind':'measured_parts','model':geometry}}


ANCHOR_WORD = re.compile(r'^(\d{1,4}),(\d{1,4}):\s+(vista|frontal|superior)$')
STANDALONE = re.compile(r'^(\d+(?:[.,]\d+)?)\s*(mm|cm|m)$')


def ambiguous_margin(im, ocr_text, read_crop):
    """A second OCR read may veto a suggestion, never certify a measurement."""
    word_positions = {word: [] for word in ('vista','frontal','superior')}
    for line in ocr_text.casefold().splitlines():
        if match := ANCHOR_WORD.fullmatch(line.strip()):
            x, y, word = match.groups()
            word_positions[word].append((int(x)/1000, int(y)/1000))

    def heading(word):
        return sorted({(x,y) for x,y in word_positions['vista'] for a,b in word_positions[word]
                       if .02 <= a-x <= .32 and abs(b-y) <= .012})

    front, top = heading('frontal'), heading('superior')
    if len(front) != 1 or len(top) != 1:
        return set()
    x, y = top[0]
    if not (.1 < x < .75 and .45 < y < .85 and y-front[0][1] > .22):
        return set()  # Not the narrowly supported stacked two-view layout.
    w, h = im.size
    if min(w, h) < 240:
        return set()
    try:
        text = read_crop(im.crop((round(.80*w),round(y*h),w,h)))
    except (OSError, RuntimeError, TypeError, ValueError):
        return set()  # Failure to read does not certify the crop.
    amounts = set()
    for line in lines_for(text):
        if match := STANDALONE.fullmatch(line):
            number, unit = match.groups()
            try:
                amount = input_fields({'chapa_mm':f'{number} {unit}'})['chapa_mm']
            except ValueError:
                continue
            if _valid('espessura_mm', amount):
                amounts.add(amount)
    return amounts if len(amounts)>1 else set()


def supported_thickness_crop(im, full_ocr, axes, read_crop):
    """Read one named thickness from a local crop; no model or confirmation."""
    rows = lines_for(full_ocr)
    thickness = [row for row in rows if re.search(r'\bespessura\b', row)]
    if len(thickness) != 1 or not (
            _THICKNESS_EXACT.fullmatch(thickness[0]) or _THICKNESS_HEADER_ONLY.fullmatch(thickness[0])):
        return None  # competing label, different object, unitless or absent
    anchors = []
    for row in full_ocr.casefold().splitlines():
        if m := _THICKNESS_POSITION.fullmatch(row.strip()):
            anchors.append((int(m[1])/1000, int(m[2])/1000))
    if len(anchors) != 1:
        return None
    x, y = anchors[0]
    w, h = im.size
    if min(w, h) < 240 or not (.055 < x < .81 and .035 < y < .965):
        return None
    left, top = max(0, round((x-.125)*w)), max(0, round((y-.027)*h))
    right, bottom = min(w, round((x+.59)*w)), min(h, round((y+.026)*h))
    crop = im.crop((left, top, right, bottom))
    if min(crop.size) < 13:
        return None
    enlarged = ImageOps.autocontrast(crop.convert('L'))
    if enlarged.width < 1800:
        ratio = min(2.4, 1800/enlarged.width)
        enlarged = enlarged.resize((round(enlarged.width*ratio), round(enlarged.height*ratio)),
                                   Image.Resampling.LANCZOS)
    reads = []
    try:
        for patch in (crop, enlarged):
            lines = lines_for(read_crop(patch))
            # Both renderings must read the entire label/value/unit on
            # one line. A bare nearby number cannot become a thickness.
            match = _THICKNESS_EXACT.fullmatch(lines[0]) if len(lines) == 1 else None
            if not match:
                return None
            n = input_fields({'chapa_mm': match[1]})['chapa_mm']
            if not _valid('espessura_mm', n):
                return None
            reads.append(n)
    except (OSError, RuntimeError, TypeError, ValueError, AttributeError):
        return None
    known = axes.get('espessura_mm', set())
    if reads[0] != reads[1] or any(n != reads[0] for n in known):
        return None
    return reads[0], [left/w, top/h, right/w, bottom/h]
