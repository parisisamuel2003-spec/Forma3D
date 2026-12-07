import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from advanced_panel import trap_model,trap_evidence,u_plan
from complex_reference_suite import BASE_U,TRAPEZOID,CURVE,ASSEMBLY,SHELVES,W,D,T,R,run
from engine import parse_geometry
from geometry_evidence import identify,check_footprint
from vision import analyze

class AdvancedPanel(unittest.TestCase):
    def test_progressive_pdf_ladder_and_exports(self):
        with tempfile.TemporaryDirectory() as d:
            rows=run(Path(d))
        self.assertEqual(len(rows),9)
        self.assertTrue(all(row['passed'] for row in rows),rows)
        self.assertTrue(all(row['model_calls_requested_but_not_run']==0 for row in rows[:7]))
        self.assertTrue(all(not row['exportable_as_preview'] for row in rows[7:]))

    def test_u_invalid_answer_or_double_arm_conflict_is_never_applied(self):
        axes=dict(largura_mm=W,profundidade_mm=D,altura_mm=T)
        with_missing=BASE_U+['Largura do braco direito nao cotada']
        fp=identify(with_missing)
        parts,qs,_=u_plan(fp,with_missing,axes)
        self.assertFalse(parts)
        self.assertEqual(len(qs),1)
        parts,qs,_=u_plan(fp,with_missing,axes,qs[0]+': 1600 mm')
        self.assertFalse(parts)
        self.assertEqual(len(qs),1)
        conflict=BASE_U+[f'Largura do braco direito: {R} mm','Largura do braco esquerdo: 552 mm']
        self.assertIsNone(u_plan(identify(conflict),conflict,axes))

    def test_offset_is_requested_and_not_guessed_symmetric(self):
        text='\n'.join(r for r in TRAPEZOID if not r.startswith('Deslocamento'))
        im=Image.new('RGB',(600,480),'white')
        session={}
        with patch('vision._chat',side_effect=AssertionError('Qwen called')):
            r=analyze(im,text,'',session=session)
            self.assertEqual(len(r['questions']),1)
            q=r['questions'][0]
            self.assertIn('borda esquerda',q)
            self.assertFalse(r['pieces'])
            bad=analyze(im.copy(),text,q+': 350 mm',session=session)
            self.assertEqual(bad['questions'],[q])
            r=analyze(im.copy(),text,q+': 15,2 cm',session=session)
        _,parts,q,_=parse_geometry(r)
        self.assertFalse(q)
        self.assertEqual(parts[0].profile.points_mm,((0.,0.),(980.,0.),(852.,606.),(152.,606.)))

    def test_shelves_without_positions_or_with_overlapping_positions_are_not_invented(self):
        from advanced_panel import shelf_model
        self.assertIsNone(shelf_model('\n'.join(SHELVES[:-1]+['Prateleira 4 sem cota'])))
        self.assertIsNone(shelf_model('\n'.join(SHELVES[:-1]+['Altura da face inferior da prateleira 4: 930 mm'])))
        self.assertIsNone(shelf_model('\n'.join(SHELVES+['Duas portas'])))

    def test_general_curves_and_multiple_units_do_not_pass_with_a_fake_box(self):
        for rows,kind in [(CURVE,'curve'),(ASSEMBLY,'assembly'),(TRAPEZOID+['Deslocamento da base superior: 10 mm'],'trapezoid')]:
            with self.subTest(kind=kind):
                f=identify(rows)
                self.assertEqual(f.kind,kind)
                self.assertFalse(check_footprint(f,[],{}))
                r={'unit':'mm','questions':[],'warnings':[],'overall_mm':[1000,600,30],
                   'pieces':[{'name':'Chapa sem recorte','shape':'box','origin_mm':[0,0,0],'size_mm':[1000,600,30]}]}
                _,p,_,_=parse_geometry(r)
                self.assertFalse(check_footprint(f,p,{}))
        self.assertIsNone(trap_evidence('\n'.join(TRAPEZOID+['Furo: 40 mm'])))

if __name__=='__main__':unittest.main()
