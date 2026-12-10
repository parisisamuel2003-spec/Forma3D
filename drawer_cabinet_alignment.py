"""Validate nominal drawer/face positions against independent opening evidence.

X is measured from the inside of the left cabinet leg; Y from its front face.
Inputs are reviewed literal labels, not OCR or dimensions sampled from images.
Missing exact Z or a slide-to-box datum must not turn into an installed SKP.
"""
from fractions import Fraction

from shelf_chain_assembly_review import inches


def review(*, opening_width, box_width, side_clearance, face_width,
           face_centered, face_inset, face_thickness, recess_datum):
    opening, box, slide, face, inset, thickness = map(
        inches, (opening_width, box_width, side_clearance, face_width,
                 face_inset, face_thickness))
    if opening != box + 2 * slide:
        raise ValueError("O vão não fecha com a largura da caixa e o par de folgas.")
    if face_centered is not True or face <= box or face >= opening:
        raise ValueError("Confirme a frente centralizada, maior que a caixa e menor que o vão.")
    if recess_datum != "front_of_legs_to_decorative_face":
        raise ValueError("O recuo precisa referenciar os pés e a frente decorativa.")

    def mm(n):
        return float(n * Fraction(127, 5))

    edge = (opening - face) / 2
    return {
        "unit": "mm",
        "nominal": {
            "box_left_x_mm": mm(slide),
            "box_right_x_mm": mm(opening - slide),
            "decorative_face_left_x_mm": mm(edge),
            "decorative_face_right_x_mm": mm(opening - edge),
            "decorative_face_front_y_mm": mm(inset),
            "decorative_face_back_y_mm": mm(inset + thickness),
        },
        "box_front_y_mm": None,
        "box_bottom_z_mm": None,
        "decorative_face_bottom_z_mm": None,
        "assembly_export_allowed": False,
    }
