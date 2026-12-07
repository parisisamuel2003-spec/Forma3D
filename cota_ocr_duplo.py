"""Conservative OCR agreement for an isolated native-like furniture caption."""
from dataclasses import dataclass
import re

from PIL import ImageFilter
from cota_confirmada import AXES, _TITLE, read_item
from labelled_dimensions import normalized

_POSITION=re.compile(r'^\s*[0-9]{1,4}\s*,\s*[0-9]{1,4}\s*:')
_OTHER_HEADING=re.compile(r'^\s*(?:armario|mesa|bancada|cadeira|balcao|suporte|nicho)\b')
_FOOTER=re.compile(r'^(?:escala|revisao|folha|nota)\s*(?:[:=-]|$)')


@dataclass(frozen=True)
class Readings:
    kind: str | None
    values: dict
    missing: tuple
    stage: str


def caption_lines(text):
    rows=[]
    for line in text.splitlines():
        if _POSITION.match(line):
            break  # Keep only the OCR text and not its coordinate-word dump.
        if line.strip():
            rows.append(line.strip())
    norm=[normalized(line) for line in rows]
    starts=[i for i,x in enumerate(norm) if _TITLE.match(x)]
    if len(starts)!=1 or any(_OTHER_HEADING.match(v) for v in norm):
        return []
    begin=starts[0]
    end=next((i for i in range(begin+1,len(rows)) if _FOOTER.match(norm[i])),len(rows))
    return rows[begin:end]


def single(text):
    return read_item(caption_lines(text))


def verify(primary,other):
    a,b=single(primary),single(other)
    if not (a and b and a.kind==b.kind):
        return Readings(None,{},tuple(AXES),'recortar ou fotografar de novo')
    exact={key:value for key,value in a.fields.items() if key in b.fields and b.fields[key]==value}
    return Readings(a.kind,exact,tuple(x for x in AXES if x not in exact),'prévia, conferir na imagem')


def read_image(image,read_ocr):
    raw=read_ocr(image,language='por+eng')
    sharpened=image.convert('L').filter(ImageFilter.UnsharpMask(radius=1.4,percent=130,threshold=2))
    second=read_ocr(sharpened,language='por+eng')
    return single(raw),verify(raw,second)
