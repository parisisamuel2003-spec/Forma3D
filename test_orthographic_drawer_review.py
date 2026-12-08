from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase, mock
import fitz

from orthographic_drawer_review import drawer_views_present
from vision import analyze,load_reference
from app import caption_route


class DrawerReviewTests(TestCase):
    def test_only_an_explicitly_named_pair_matches_a_shared_sheet(self):
        self.assertTrue(drawer_views_present('Gaveteiro - Frente\nArmário - Frente\nGaveteiro - Corte A2'))
        self.assertFalse(drawer_views_present('Gaveteiro - Frente\nArmário - Corte A2'))
        self.assertFalse(drawer_views_present('gaveteiro (GAV)\narmário (MAR)\nVISTA FRONTAL\nCORTE A'))

    def test_native_views_remain_actionable_without_inventing_parts(self):
        with TemporaryDirectory() as temp:
            p=Path(temp)/'example.pdf'
            with fitz.open() as doc:
                page=doc.new_page()
                page.insert_text((30,50),'GAVETEIRO (GX-01)\nVISTA FRONTAL\nCORTE A')
                doc.save(p)
            im,text,_=load_reference(p)
            self.assertTrue(caption_route(im))
            self.assertFalse(caption_route(im,extra=[object()]))
            with mock.patch('vision.read_view',side_effect=AssertionError('Não deve carregar a IA')) as model:
                result=analyze(im,text,'')
                model.assert_not_called()
            self.assertTrue(result['caption_refinement'])
            self.assertIn('recorte',result['questions'][0])
            self.assertEqual(result['pieces'],[])
            self.assertEqual(result['overall_mm'],[])

