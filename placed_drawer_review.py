"""Review-only envelopes of an inset drawer using explicit opening datums.

The four walls are envelopes, not routed parts. The floating bottom is not
positioned at a guessed midpoint, and the cabinet/fittings are not modeled.
"""
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from shelf_chain_assembly_review import inches


def assemble(*, opening, side, ends, floor, groove, slide_gap, box_y,
             trim_y, relative_box_y, box_z, box_headroom, face, reveal,
             joints, face_datum, groove_run):
    """All dimensions are literal inch labels; origin at lower-left opening.

    Y=0 is the front of the legs, not the front trim. Z=0 is bottom of opening.
    side/ends: thickness, length, height. floor/face: width, depth, height.
    groove: depth into each wall, vertical slot height, base above wall base.
    """
    if (joints, face_datum, groove_run) != (
            "ends_between_sides", "flush_with_front_trim", "all_four_inside"):
        raise ValueError("Confirme os topos, a frente rente à moldura e os quatro rasgos.")

    w, h = map(inches, opening)
    st, depth, sh = map(inches, side)
    et, inner_w, eh = map(inches, ends)
    fw, fd, ft = map(inches, floor)
    gd, gh, gz = map(inches, groove)
    gap, by, ty, rby, bz, head, v = map(
        inches, (slide_gap, box_y, trim_y, relative_box_y, box_z, box_headroom, reveal))
    face_w, face_d, face_h = map(inches, face)
    bw = inner_w + 2 * st
    inner_d = depth - 2 * et
    if not (sh == eh and bw + 2 * gap == w and bz + sh + head == h
            and face_w + 2 * v == w and face_h + 2 * v == h
            and ty + rby == by == ty + face_d
            and face_w >= bw and v <= bz and v + face_h >= bz + sh):
        raise ValueError("Cotas do vão, da caixa e da frente não fecham.")
    if not (0 < gd < min(st, et) and 0 < inner_d and gz + gh < sh and ft <= gh
            and inner_w + gd < fw <= inner_w + 2 * gd
            and inner_d + gd < fd <= inner_d + 2 * gd):
        raise ValueError("Fundo ou rasgo não fecha com as paredes da caixa.")

    def mm(*vals):
        return [float(n * 127 / 5) for n in vals]

    items = [
        ("Volume lateral esquerda", (gap, by, bz), (st, depth, sh)),
        ("Volume lateral direita", (gap + bw - st, by, bz), (st, depth, sh)),
        ("Volume travessa frontal", (gap + st, by, bz), (inner_w, et, eh)),
        ("Volume traseira", (gap + st, by + depth - et, bz), (inner_w, et, eh)),
        ("Frente decorativa", (v, ty, v), (face_w, face_d, face_h)),
    ]
    return {
        "unit": "mm", "overall_mm": mm(face_w, by + depth - ty, face_h),
        "questions": [], "warnings": ["Prévia sem fundo, rasgos ou ferragens."],
        "floor_origin_range_mm": {
            "x": mm(gap + st - gd, gap + bw - st + gd - fw),
            "y": mm(by + et - gd, by + depth - et + gd - fd),
            "z": mm(bz + gz, bz + gz + gh - ft),
        },
        "technical_export_allowed": False,
        "pieces": [
            {"name": "REVISAO NAO FABRICAR - " + label, "shape": "box",
             "origin_mm": mm(*origin), "size_mm": mm(*size)}
            for label, origin, size in items
        ],
    }


def save(folder, **evidence):
    model = assemble(**evidence)
    spec, parts, _, _ = parse_geometry(model)
    for part, entry in zip(parts, model["pieces"]):
        part.xyz = tuple(entry["origin_mm"])
    folder = Path(folder)
    base = "Forma3D_REVISAO_NAO_FABRICAR_Envelopes_gaveta_posicionada"
    dest = folder / (free_stem(folder, base, [".skp"]) + ".skp")
    write_new_file(dest, lambda p: skp(spec, parts, p, show_dimensions=False,
                                      camera_origin_mm=parts[-1].xyz))
    return dest
