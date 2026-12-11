from copy import deepcopy
import os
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


SIMPLE_PANEL_TITLE = 'CHAPA RETANGULAR ÚNICA\nVISTA FRONTAL\nVISTA SUPERIOR'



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
        self.assertEqual(output['visual_draft']['kind'],'estimated')
        self.assertFalse(self.session['raster_simple_panel_source'])

    def test_confirmed_envelope_does_not_prove_multiple_pieces(self):
        self.initial('')
        with patch('vision._chat',side_effect=lambda *a,**k: model(481,split=True)):
            output=analyze(None,'','',session=self.session,user_dimensions={**BASE,'altura_mm':481})
        self.assertEqual(output['visual_draft']['kind'],'estimated')
        app=SimpleNamespace(busy=False,ai_session=self.session,visual_draft=output['visual_draft'],error=Mock())
        App.export(app)
        app.error.assert_called_once_with('A prévia parcial não pode ser exportada como modelo técnico.')

    def test_outer_dimensions_do_not_release_complex_reference_as_a_solid_box(self):
        self.initial(SIMPLE_PANEL_TITLE+'\nGAVETEIRO DE ENSAIO')
        with patch('vision._chat',return_value=model(481)):
            output=analyze(None,'','',session=self.session,user_dimensions={**BASE,'altura_mm':481})
        self.assertEqual(output['overall_mm'],[983,17,481])
        self.assertEqual(len(output['pieces']),1)
        self.assertEqual(output['visual_draft']['kind'],'estimated')
        self.assertFalse(self.session['raster_simple_panel_source'])
        self.assertFalse(self.session['raster_ai_pending'])
        app=SimpleNamespace(busy=False,ai_session=self.session,visual_draft=output['visual_draft'],error=Mock())
        with patch('app.filedialog.askdirectory') as choose:
            App.export(app)
        choose.assert_not_called()
        app.error.assert_called_once_with('A prévia parcial não pode ser exportada como modelo técnico.')
        app.error.reset_mock()
        with patch('app.filedialog.asksaveasfilename') as save:
            App.save_project(app)
        save.assert_not_called()
        app.error.assert_called_once_with('Finalize as cotas e peças antes de salvar como projeto. Esta prévia é só visual.')

    def test_shape_review_requests_a_drawing_not_already_confirmed_dimensions(self):
        self.initial('Gaveteiro')
        with patch('vision._chat',return_value=model(481)):
            output=analyze(None,'','',session=self.session,user_dimensions={**BASE,'altura_mm':481})
        ui=SimpleNamespace(analysis_revision=7,ai_session=self.session)
        for callback in ('set_analysis_buttons','reference_focus','show_questions','ai_btn','confirm',
                         'render','progress_finish','progress_title','note','status','error'):
            setattr(ui,callback,Mock())
        App.ai_result(ui,output,7,self.session)
        ui.error.assert_not_called()
        ui.show_questions.assert_called_once_with(['Adicione um desenho cotado das peças ou um corte que mostre o interior.'])
        ui.progress_title.set.assert_called_once_with('Forma e peças não confirmadas')
        self.assertIs(ui.visual_draft['shape_needs_reference'],True)
        self.assertIsNone(ui.preview_meta)

    def test_adding_shape_reference_retains_only_dimensions_typed_for_this_object(self):
        spec={**BASE,'altura_mm':481}
        ui=SimpleNamespace(visual_draft={'shape_needs_reference':True},
                           ai_session={'cabinet_answers':{**spec,'portas':3},'facts':{'a':'stale'},
                                       'dimension_evidence':{'chapa_mm':32}},run_ai=Mock())
        def add_view():
            ui.ai_session={};ui.visual_draft=None
            return True
        ui.add_views=add_view
        App.add_requested_views(ui)
        self.assertEqual(ui.ai_session,{'cabinet_answers':spec})
        ui.run_ai.assert_called_once_with()

    @unittest.skipUnless(os.name=='nt','testa a janela Tk no Windows')
    def test_windows_shape_check_asks_for_part_drawing_and_disables_technical_export(self):
        self.initial('GAVETEIRO DE ENSAIO')
        with patch('vision._chat',return_value=model(481)):
            output=analyze(None,'','',session=self.session,user_dimensions={**BASE,'altura_mm':481})
        ui=App()
        try:
            ui.withdraw()
            ui.ai_result(output,ui.analysis_revision,self.session)
            ui.update_idletasks()
            self.assertEqual(ui.answers,{})
            self.assertEqual(ui.preview_btn.cget('text'),'Adicionar imagem ou PDF')
            self.assertEqual(ui.progress_title.get(),'Forma e peças não confirmadas')
            self.assertFalse(ui.confirm.get())
            ui.confirm.set(True)
            with patch.object(ui,'error') as error,patch('app.filedialog.askdirectory') as choose:
                ui.export()
            choose.assert_not_called()
            error.assert_called_once_with('A prévia parcial não pode ser exportada como modelo técnico.')
        finally:
            ui.destroy()

    def test_recognized_single_panel_does_not_release_invented_multiple_pieces(self):
        self.initial(SIMPLE_PANEL_TITLE)
        self.assertTrue(self.session['raster_simple_panel_source'])
        with patch('vision._chat',return_value=model(481,split=True)):
            output=analyze(None,'','',session=self.session,user_dimensions={**BASE,'altura_mm':481})
        self.assertEqual(output['visual_draft']['kind'],'estimated')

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
            first=self.initial(SIMPLE_PANEL_TITLE)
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
