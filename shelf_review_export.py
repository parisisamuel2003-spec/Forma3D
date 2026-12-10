"""Shared review-only safeguards for user-supplied shelf heights."""
from fractions import Fraction
from pathlib import Path
import re

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file


def ordered_heights(raw, *, count, height, thickness):
    fields = [field.strip() for field in raw.split(";")]
    if len(fields) != count or not all(re.fullmatch(r"[0-9]{1,4}(?:[.,][0-9]{1,3})?", v)
                                      for v in fields):
        raise ValueError(f"Informe {count} alturas em mm, da menor para a maior, separadas por ponto e vírgula.")
    levels = [Fraction(v.replace(",", ".")) for v in fields]
    if levels[0]<=0 or levels[-1]+thickness>=height or any(b-a<thickness for a,b in zip(levels,levels[1:])):
        raise ValueError("As prateleiras se sobrepõem, estão fora da caixa ou fora de ordem.")
    return levels


def save_placed_shelves(folder, model, stem):
    spec, parts, _, _ = parse_geometry(model)
    for part,piece in zip(parts,model["pieces"],strict=True):
        part.xyz=tuple(piece["origin_mm"])
    folder=Path(folder)
    base=free_stem(folder,stem,[".skp"])
    path=folder/(base+".skp")
    write_new_file(path,lambda target: skp(spec,parts,target,camera_origin_mm=(0,0,0),show_dimensions=False))
    return path
