import unittest

from drawer_cabinet_alignment import review

# Hertoolbelt/Kreg Classic 3 Drawer Nightstand, pp. 4, 13-17.
# 18 1/2 inch box width is a closed chain: 17 + 2 x 3/4.
# Publisher's companion article independently specifies 1/2 on each side.
QA = dict(opening_width='19 1/2"', box_width='18 1/2"', side_clearance='1/2"',
          face_width='19 3/8"', face_centered=True, face_inset='1/4"',
          face_thickness='3/4"', recess_datum="front_of_legs_to_decorative_face")


class DrawerCabinetAlignmentTests(unittest.TestCase):
    def test_reference_faces_close_in_xy_but_do_not_prove_assembly(self):
        out = review(**QA)
        self.assertEqual(out["nominal"], {
            "box_left_x_mm": 12.7, "box_right_x_mm": 482.6,
            "decorative_face_left_x_mm": 1.5875,
            "decorative_face_right_x_mm": 493.7125,
            "decorative_face_front_y_mm": 6.35,
            "decorative_face_back_y_mm": 25.4,
        })
        for key in ("box_front_y_mm", "box_bottom_z_mm", "decorative_face_bottom_z_mm"):
            self.assertIsNone(out[key])
        self.assertFalse(out["assembly_export_allowed"])

    def test_missing_or_wrong_reference_never_reuses_panel_recess(self):
        for change in (dict(recess_datum="panel_in_frame"),
                       dict(recess_datum="approximate_slide_start"), dict(face_inset=None),
                       dict(face_centered=False)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(**(QA | change))

    def test_width_chain_and_units_fail_closed(self):
        for change in (dict(side_clearance='3/8"'), dict(box_width='470 mm'),
                       dict(face_width='19 1/2"'), dict(face_width='18"')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(**(QA | change))
