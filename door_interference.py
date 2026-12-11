"""Confirm physical intersections only for named door leaves made of actual boxes."""
from dataclasses import dataclass
from itertools import combinations
import math
import re
import unicodedata

# Tolerance in millimetres for arithmetic noise, not a fitting clearance.
_COORD_NOISE_MM = 1e-6
_REVIEW_PREFIX = re.compile(r"^revisao nao fabricar\s*[-–—]\s*")
_DOOR_NAME = re.compile(
    r"porta(?: (?:do fundo|fundo|de frente|frente|frontal|esquerda|direita|central|"
    r"lateral(?: esquerda| direita)?|retorno(?: esquerdo| direito)?))?(?: [1-9][0-9]{0,3})?"
)


@dataclass(frozen=True)
class DoorInterference:
    first: str
    second: str
    overlap_mm: tuple[float, float, float]


def _door_box(part):
    if part.shape != "box" or not isinstance(part.name, str):
        return None
    label = unicodedata.normalize("NFD", part.name.casefold())
    label = " ".join("".join(c for c in label if not unicodedata.combining(c)).split())
    if not _DOOR_NAME.fullmatch(_REVIEW_PREFIX.sub("", label)):
        return None
    if (len(part.xyz) != 3 or len(part.size) != 3
            or any(not math.isfinite(n) for n in (*part.xyz, *part.size))
            or any(length <= 0 for length in part.size)):
        return None
    # A box Part is the actual geometry, not a bounding box of a profile.
    return part.name, tuple(zip(part.xyz, (v + d for v, d in zip(part.xyz, part.size))))


def door_interferences(parts):
    """Return confirmed intersections in a single positioned arrangement.

    Unsupported shapes and labels provide no clearance evidence. This is
    neither a check of fitting clearances nor a swing-path simulation.
    """
    boxes = [box for part in parts if (box := _door_box(part)) is not None]
    out = []
    for (first, a), (second, b) in combinations(boxes, 2):
        overlap = tuple(min(end_a, end_b) - max(start_a, start_b)
                        for (start_a, end_a), (start_b, end_b) in zip(a, b))
        if all(n > _COORD_NOISE_MM for n in overlap):
            out.append(DoorInterference(first, second, overlap))
    return out


def door_interference_message(parts):
    hits = door_interferences(parts)
    if not hits:
        return None

    def fmt(n):
        return f"{n:.6f}".rstrip("0").rstrip(".").replace(".", ",")

    examples = [
        f"• {i.first} × {i.second}: {' × '.join(map(fmt, i.overlap_mm))} mm"
        for i in hits[:3]
    ]
    if len(hits) > len(examples):
        examples.append(f"Mais {len(hits) - len(examples)} par(es) sobreposto(s).")
    return ("Há portas sobrepostas na posição modelada. Interseção em largura × profundidade × altura:\n"
            + "\n".join(examples)
            + "\nRevise as posições. Você ainda pode salvar o projeto editável (.json).")
