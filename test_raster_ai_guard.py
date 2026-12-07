from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from app import App
from cabinet import collect_replies
from engine import parse_geometry
from vision import analyze


OBS = {'views':[], 'dimensions':[], 'components':[], 'uncertainties':[],
       'cabinet':{'kind':'other'},
       'measurements':[{'name':'altura_mm','mm':431,'source':'suposta cota lateral'}],
       'visual_volume':{'altura_mm':431,'largura_mm':983,'profundidade_mm':17}}
BASE = {'largura_mm':983,'profundidade_mm':17}


def model(h, split=False):
    pieces=[{'name':'Painel', 'shape':'box','origin_mm':[0,0,0],'size_mm':[983,17,h]}]
    if split:
        pieces[0]['size_mm'][2] = 20
        pieces.append({'name':'Outra parte','shape':'box','origin_mm':[0,0,20],
                       'size_mm':[983,17,h-20]})
    return {'questions':[],'warnings':[],'unit':'mm','overall_mm':[983,17,h],'pieces':pieces}


class RasterAIGuard(unittest.TestCase):
    def setUp(self):
        self.picture=Image.new('RGB',(940,560),'white')
        self.session={}

    def initial(self, ocr):
        with patch('vision.offline_ocr',return_value=ocr), patch('vision._chat',side_effect=[
                deepcopy(OBS),model(431)]) as ai:
            result=analyze(self.picture,'','',session=self.session,user_dimensions=BASE)
        self.assertEqual(ai.call_count,1, 'Do not construct unconfirmed geometry')
        self.assertEqual(result['questions'],['Altura total (mm)'])
        self.assertEqual(result['pieces'],[])
        self.assertEqual(self.session['dimension_evidence'],BASE)
        self.assertTrue(self.session['raster_ai_pending'])
        app=SimpleNamespace(busy=False,ai_session=self.session,error=Mock())
        App.export(app)
        app.error.assert_called_once_with('Confirme as cotas pedidas antes de exportar.')
        return result

    def test_repeated_wrong_ai_answer_cannot_validate_against_itself(self):
        self.initial('')

    def test_located_ocr_digit_does_not_turn_ai_guess_into_evidence(self):
        self.initial('Vista frontal\nCotas em mm\nPosições de cotas (0–1000):\n150,440: 481')

    def test_confirmed_height_resumes_without_reloading_and_rejects_old_digit(self):
        first=self.initial('')
        answer,_=collect_replies({first['questions'][0]:'48,1 cm'})
        with patch('vision.read_view',side_effect=AssertionError('Already read')), patch(
                'vision._chat',side_effect=[model(431),model(481)]) as ai:
            output=analyze(self.picture,'','',session=self.session,user_dimensions=BASE,cabinet_answers=answer)
        self.assertEqual(ai.call_count,2)
        self.assertFalse(self.session['raster_ai_pending'])
        self.assertEqual(output['overall_mm'],[983,17,481])
        _,parts,questions,_=parse_geometry(output)
        self.assertEqual(questions,[])
        self.assertEqual(parts[0].size,(983,17,481))
        self.assertNotIn('visual_draft',output)

    def test_confirmed_envelope_does_not_prove_multiple_pieces(self):
        self.initial('')
        with patch('vision._chat',side_effect=lambda *a,**k: model(481,split=True)):
            output=analyze(None,'','',session=self.session,user_dimensions={**BASE,'altura_mm':481})
        self.assertEqual(output['visual_draft']['kind'],'estimated')
        app=SimpleNamespace(busy=False,ai_session=self.session,visual_draft=output['visual_draft'],error=Mock())
        App.export(app)
        app.error.assert_called_once_with('A prévia parcial não pode ser exportada como modelo técnico.')

    def test_digital_p02_exports_one_editable_component_after_answer(self):
        import re
        import tempfile
        from pathlib import Path
        from openskp import SkpFile
        from test_elevation_pdf import render

        html=(Path(__file__).parent/'test_fixtures/piloto_foto_cotada/pranchas.html').read_text(encoding='utf-8')
        svg=re.search(r'<section id="P02">.*?(<svg.*?</svg>)',html,re.S)[1]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            _,picture=render('P02',svg,root)
            with Image.open(picture) as raw:
                self.picture=raw.convert('RGB')
            first=self.initial('')
            answer,_=collect_replies({first['questions'][0]:'481'})
            with patch('vision._chat',return_value=model(481)):
                result=analyze(self.picture,'','',session=self.session,
                               user_dimensions=BASE,cabinet_answers=answer)
            spec,parts,_,_=parse_geometry(result)
            app=SimpleNamespace(busy=False,ai_session=self.session,visual_draft=None,
                                preview_meta=None,confirm=Mock(),parts=parts,spec=spec,
                                format=Mock(),error=Mock(),status=Mock())
            app.confirm.get.return_value=True
            app.format.get.return_value='SKP moderno'
            with patch('app.filedialog.askdirectory',return_value=directory),patch('app.messagebox.showinfo'):
                App.export(app)
            app.error.assert_not_called()
            parsed=SkpFile.open(next(root.glob('Forma3D_*.skp'))).parse()
            self.assertEqual(len(parsed.root.instances),1)
            piece=next(iter(parsed.definitions.values()))
            points=[tuple(getattr(v,a)*25.4 for a in 'xyz') for v in piece.vertices.values()]
            spans=tuple(round(max(axis)-min(axis),3) for axis in zip(*points))
            self.assertEqual(spans,(983,17,481))
