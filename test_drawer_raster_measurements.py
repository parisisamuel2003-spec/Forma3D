from copy import deepcopy
import os
import shutil
import unittest
from unittest.mock import patch

import fitz

from drawer_raster_measurements import _label_lines, check_cut_geometry, inspect, read_view
from grouped_metric_cut_list import read as cut_list

_TSV_HEADER = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
_FIXED_VIEW = [(288,(.04,.30,.10,.33)),(120,(.09,.64,.16,.66)),
               (359,(.62,.72,.69,.74)),(377,(.59,.82,.66,.84))]


class DrawerRasterTokens(unittest.TestCase):
    def test_unit_is_not_imputed_from_cut_list_or_other_ocr_lines(self):
        def line(block,word,x,conf,label):
            return f"5\t1\t{block}\t1\t1\t{word}\t{x}\t10\t40\t20\t{conf}\t{label}\n"
        good = line(1,1,20,96,"288")+line(1,2,65,95,"mm")
        separate = line(2,1,20,95,"377")+line(3,1,65,97,"mm")
        wrong_unit = line(4,1,20,94,"350 cm")
        uncertain = line(5,1,20,63,"380 mm")
        self.assertEqual([v for v,_ in _label_lines(_TSV_HEADER+good+separate+wrong_unit+uncertain,(200,100))],[288])


@unittest.skipUnless(os.environ.get("FORMA3D_QA_STUDIO"),"requires public Studio 1202 PDF")
class DrawerRasterReview(unittest.TestCase):
    @unittest.skipUnless(shutil.which("tesseract"),"requires local Tesseract")
    def test_original_pdf_cut_list_crosschecks_raster_drawer(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            result = inspect(doc,os.environ.get("FORMA3D_TESSDATA"))
        self.assertEqual(result["source_view"]["page"],3)
        self.assertEqual(result["cut_list_page"],1)
        self.assertEqual(result["source_view"]["labels_mm"],(288,120,359,377))
        self.assertGreaterEqual(result["source_view"]["agreeing_passes"],2)
        self.assertEqual(result["box_mm"],(288,359,120))
        self.assertEqual(result["depth_with_front_mm"],377)
        self.assertEqual(result["front_mm"],(309,146,18))
        self.assertNotIn("pieces",result)

    def test_refuses_conflicting_labels_shifted_positions_and_unrelated_views(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            wrong = [(280,b) if v==288 else (v,b) for v,b in _FIXED_VIEW]
            drift = [(v,tuple(q+.06 for q in b)) if v==288 else (v,b) for v,b in _FIXED_VIEW]
            for variants in ((_FIXED_VIEW,wrong,_FIXED_VIEW,_FIXED_VIEW),
                             (_FIXED_VIEW,drift,_FIXED_VIEW,_FIXED_VIEW),
                             (_FIXED_VIEW,[],[],[])):
                with patch("drawer_raster_measurements._scan",side_effect=variants):
                    self.assertIsNone(read_view(doc[2]))
            with patch("drawer_raster_measurements._scan",return_value=_FIXED_VIEW) as scan:
                for i in (0,1,3):
                    self.assertIsNone(read_view(doc[i]))
                scan.assert_not_called()

    def test_refuses_bad_quantity_and_disagreed_dimensions(self):
        with fitz.open(os.environ["FORMA3D_QA_STUDIO"]) as doc:
            rows = cut_list(doc[0])
        check = {"labels_mm":(288,120,359,377)}
        self.assertIsNotNone(check_cut_geometry(rows,check))
        self.assertIsNone(check_cut_geometry(rows,{"labels_mm":(288,146,359,377)}))
        changed = deepcopy(rows)
        changed[4]["size_mm"][0]=350
        self.assertIsNone(check_cut_geometry(changed,check))
        changed = deepcopy(rows)
        changed[4]["quantity"]=1
        self.assertIsNone(check_cut_geometry(changed,check))
