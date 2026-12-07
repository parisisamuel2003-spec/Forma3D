import unittest
from unittest.mock import MagicMock, patch

from app import App
from caption_drawer import preview
from engine import parse_geometry
import test_pdf_caption_items
from vision import analyze


LEGEND = 'Gaveteiro: 930 x 610 x 480 mm (LAP) com 2 gavetas'
ORIGIN = 'Origem: canto inferior esquerdo frontal'
FRONT = (
    'Vista frontal cotada',
    'Frente 1: X=25 mm; Z=40 mm; L=410 mm; A=185 mm',
    'Frente 2: X=500 mm; Z=50 mm; L=38 cm; A=215 mm',
    'Divisória 1: X=458 mm; Z=33 mm; L=19 mm; A=535 mm',
)
CUT = (
    'Corte lateral cotado',
    'Frente 2: Y=2 mm; P=21 mm',
    'Divisória 1: Y=27 mm; P=420 mm',
    'Frente 1: Y=0 mm; P=18 mm',
)
CAPTION = '\n'.join((LEGEND,ORIGIN,*FRONT,*CUT))


class DrawerDetailTests(unittest.TestCase):
    load = test_pdf_caption_items.SeparatePdfCaptions.load

    def test_pdf_views_produce_three_distinct_parts_without_model_or_estimates(self):
        im,txt=self.load(CAPTION)
        with patch('vision._chat',side_effect=AssertionError),patch('vision.cached_reference_ocr',side_effect=AssertionError):
            data=analyze(im,txt,'')
        draft=data['visual_draft']
        self.assertEqual(draft['kind'],'partial')
        self.assertEqual(data['pieces'],[])
        self.assertIn('caixas das gavetas',data['questions'][0])
        model=draft['model']
        expected=[
            ('Frente 1',(25,0,40),(410,18,185)),
            ('Frente 2',(500,2,50),(380,21,215)),
            ('Divisória 1',(458,27,33),(19,420,535)),
        ]
        self.assertEqual([(p['name'],tuple(p['origin_mm']),tuple(p['size_mm'])) for p in model['pieces']],expected)
        _,parts,questions,_=parse_geometry(model)
        self.assertFalse(questions)
        self.assertEqual([p.size for p in parts],[row[2] for row in expected])
        self.assertAlmostEqual(parts[1].xyz[0]-parts[0].xyz[0],475)

    def test_fragmented_conflicting_or_overlapping_views_do_not_generate_parts(self):
        scenarios = (
            (CAPTION.replace(ORIGIN,'Origem: topo direito'), 'origem'),
            (CAPTION.replace(CUT[-1],''), 'corte lateral'),
            (CAPTION.replace('Y=27 mm; P=420 mm','Y=27 mm; P=420 mm; P=400 mm'), 'conflitantes'),
            (CAPTION.replace('Y=27 mm; P=420 mm','Y=27 mm; P=480 mm'), 'fora'),
            (CAPTION.replace('X=500 mm','X=36 mm'), 'sobrepõem'),
            (CAPTION.replace('Frente 2','Frente 3'), 'legenda'),
        )
        for raw,word in scenarios:
            with self.subTest(word=word):
                data,_ = preview(raw)
                self.assertIn(word,data['questions'][0])
                self.assertEqual(len(data['visual_draft']['model']['pieces']),1)
                self.assertEqual(data['pieces'],[])

    def test_does_not_join_views_across_two_item_captions(self):
        left='\n'.join((LEGEND,ORIGIN,*FRONT))
        right='\n'.join((LEGEND.replace('930','970'),ORIGIN,*CUT))
        im,txt=self.load(left,right,pos=(40,535))
        with patch('vision._chat',side_effect=AssertionError):
            entries=analyze(im,txt,'')['pdf_caption_items']
        self.assertEqual([len(item['draft']['model']['pieces']) for item in entries],[1,1])

    def test_internal_skp_smoke_preserves_the_three_editable_definitions(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from engine import skp
        from openskp import SkpFile
        result,_=preview(CAPTION)
        spec,parts,_,_=parse_geometry(result['visual_draft']['model'])
        with TemporaryDirectory() as folder:
            artifact=Path(folder)/'ensaio_interno.skp'
            skp(spec,parts,artifact)
            parsed=SkpFile.open(artifact).parse()
            self.assertEqual(len(parsed.root.instances),3)
            dimensions=[]
            for obj in parsed.definitions.values():
                ranges=[]
                for axis in ('x','y','z'):
                    samples=[getattr(vertex,axis) for vertex in obj.vertices.values()]
                    ranges.append(round((max(samples)-min(samples))*25.4,3))
                dimensions.append(tuple(ranges))
            self.assertEqual(sorted(dimensions),sorted(p.size for p in parts))

    def test_detail_preview_is_not_directly_exportable(self):
        r,_=preview(CAPTION)
        view=MagicMock(analysis_revision=1,ai_session={})
        with patch('app.ttk.Button'),patch('app.ttk.Label'):
            App.ai_result(view,r,1,{})
        self.assertTrue(view.show_visual_draft.called)
        self.assertIn('Peças conferidas',str(view.note.call_args))
        view.busy=False
        view.visual_draft=r['visual_draft']
        with patch('app.filedialog.askdirectory') as dialog:
            App.export(view)
        self.assertIn('parcial',str(view.error.call_args))
        dialog.assert_not_called()
