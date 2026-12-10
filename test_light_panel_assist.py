from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import os
import unittest
import uuid
from unittest.mock import Mock, patch

from PIL import Image

import app
from engine import parse_geometry
import light_panel_assist as assist
import runtime
import vision


SOURCE = 'PAINEL RETANGULAR | CHAPA ÚNICA\nVISTA FRONTAL\nVISTA SUPERIOR'
SUGGESTED = dict(zip(assist.FIELDS, (1200, 600, 18)))
TYPED = dict(zip(assist.QUESTIONS.values(), ('1,2 m', '600 mm', '18 mm')))


def picture():
    im = Image.new('RGB',(620,440), 'white')
    im.info['forma3d_reference_id'] = uuid.uuid4()
    return im


class LightPanelReviewTest(unittest.TestCase):
    def setUp(self):
        enabled = patch.dict(os.environ, {'FORMA3D_LIGHT_PANEL':'1'})
        enabled.start()
        self.addCleanup(enabled.stop)

    def review(self, im, state, source=SOURCE, response=SUGGESTED):
        with patch.object(vision, 'offline_ocr', return_value=source), \
                patch.object(vision, '_light_panel_read', return_value=response) as read, \
                patch.object(vision, '_chat', side_effect=AssertionError('não chamar 9B')):
            result = vision.analyze(im,'','',session=state)
        read.assert_called_once()
        return result

    def test_title_variant_and_compact_labels_preserve_review_scope(self):
        source=SOURCE.replace('|','-')
        self.assertIsNotNone(assist.inspect_source(source))
        self.assertIsNone(assist.inspect_source(source.replace('CHAPA ÚNICA','CHAPAS MÚLTIPLAS')))
        self.assertIsNone(assist.inspect_source(source+'\nFerragens'))
        self.assertEqual(list(assist.FORM_LABELS.values()),['Largura (mm)','Altura (mm)','Espessura (mm)'])
        self.assertEqual(set(assist.FORM_LABELS),set(assist.QUESTIONS.values()))

    def test_proposals_do_not_create_pieces_or_confirm_export(self):
        state={}
        result=self.review(picture(),state)
        self.assertEqual(result['pieces'],[])
        self.assertEqual(result['questions'],list(assist.QUESTIONS.values()))
        self.assertIn('largura: 1200 mm',result['warnings'][0])
        self.assertTrue(state['raster_ai_pending'])
        self.assertNotIn('reply_fields',state)
        fake=SimpleNamespace(busy=False,ai_session=state,error=Mock())
        with patch.object(app.filedialog,'askdirectory') as askdir:
            app.App.export(fake)
        askdir.assert_not_called()
        fake.error.assert_called_once_with('Confirme as cotas pedidas antes de exportar.')

    def test_same_reference_requires_all_typed_values_then_preserves_axes(self):
        im=picture()
        state={}
        self.review(im,state)
        state['reply_fields']=dict(list(TYPED.items())[:2])
        with patch.object(vision,'_light_panel_read',side_effect=AssertionError('sem releitura')):
            partial=vision.analyze(im,'','',session=state)
            self.assertEqual(partial['pieces'],[])
            self.assertTrue(state['raster_ai_pending'])
            state['reply_fields']={**TYPED, assist.QUESTIONS['altura_mm']:'625 mm'}
            completed=vision.analyze(im,'','',session=state)
        spec,parts,questions,warnings=parse_geometry(completed)
        self.assertEqual(questions,[])
        self.assertEqual([p.size for p in parts],[(1200,18,625)])
        self.assertEqual(completed['visual_draft']['kind'],'measured_parts')
        self.assertIn('Não usar para fabricação',warnings[0])
        self.assertFalse(state['raster_ai_pending'])

    def test_actual_skp_writer_reopens_only_confirmed_review(self):
        try:
            from openskp import SkpFile
        except ImportError:
            self.skipTest('Requer OpenSKP para a leitura do SKP gerado')
        im=picture()
        state={}
        self.review(im,state)
        state['reply_fields']=TYPED
        result=vision.analyze(im,'','',session=state)
        spec,parts,_,_=parse_geometry(result)
        fake=SimpleNamespace(busy=False,ai_session=state,error=Mock(),status=Mock(),
                             visual_draft=result['visual_draft'],preview_meta=None,
                             format=Mock(),spec=spec,parts=parts)
        fake.format.get.return_value='SKP moderno'
        with TemporaryDirectory() as root:
            with patch.object(app.messagebox,'askyesno',return_value=False), \
                    patch.object(app.filedialog,'askdirectory') as ask:
                app.App.export(fake)
            ask.assert_not_called()
            self.assertEqual(list(Path(root).iterdir()),[])
            with patch.object(app.messagebox,'askyesno',return_value=True), \
                    patch.object(app.filedialog,'askdirectory',return_value=root), \
                    patch.object(app.messagebox,'showinfo'):
                app.App.export(fake)
            fake.error.assert_not_called()
            skp,=Path(root).glob('Forma3D_PREVIA*.skp')
            parsed=SkpFile.open(skp).parse()
            self.assertEqual(len(parsed.root.instances),1)
            component,=parsed.definitions.values()
            coords=[tuple(v*25.4 for v in (p.x,p.y,p.z)) for p in component.vertices.values()]
            spans=tuple(round(max(a)-min(a),3) for a in zip(*coords))
            self.assertEqual(spans,(1200,18,600))
            self.assertEqual(len(component.faces),6)

    def test_invalid_replies_are_never_accepted(self):
        for invalid in ('', '18 ou 24', '-18', '900 mm', 'sem cota'):
            with self.subTest(invalid=invalid):
                self.assertIsNone(assist.confirmed({**TYPED,assist.QUESTIONS['espessura_mm']:invalid}))

    def test_cannot_carry_answers_to_another_image(self):
        state={}
        self.review(picture(),state)
        state['reply_fields']=TYPED
        with self.assertRaisesRegex(ValueError,'imagem original'):
            vision.analyze(picture(),'','',session=state)
        self.assertTrue(state['raster_ai_pending'])

    def test_explicit_conflict_refuses_analysis_instead_of_hiding_one_value(self):
        with patch.object(vision,'offline_ocr',return_value=SOURCE+'\nEspessura: 18 mm / 24 mm'), \
                patch.object(vision,'_light_panel_read') as read:
            with self.assertRaisesRegex(ValueError,'Cotas conflitantes.*espessura'):
                vision.analyze(picture(),'','',session={})
        read.assert_not_called()

    def test_separate_ocr_vetoes_multiple_values_near_superior_view(self):
        tags=SOURCE+'\n418,156: VISTA\n533,156: FRONTAL\n418,726: VISTA\n535,726: SUPERIOR'
        with patch.object(vision,'offline_ocr',side_effect=[tags,'18 mm\n24 mm']) as ocr, \
                patch.object(vision,'_light_panel_read') as read:
            with self.assertRaisesRegex(ValueError,'mais de uma possível espessura.*18 mm e 24 mm'):
                vision.analyze(picture(),'','',session={})
        self.assertEqual(ocr.call_count,2)
        read.assert_not_called()

    def test_margin_ocr_does_not_certify_one_number_or_ambiguous_layout(self):
        tags='418,156: VISTA\n533,156: FRONTAL\n418,726: VISTA\n535,726: SUPERIOR'
        im=picture()
        reader=Mock(return_value='18 mm')
        self.assertEqual(assist.ambiguous_margin(im,tags,reader),set())
        reader.assert_called_once()
        reader.reset_mock()
        self.assertEqual(assist.ambiguous_margin(im,tags.replace('726','196'),reader),set())
        reader.assert_not_called()

    def test_missing_thickness_and_model_source_disagreement_remain_pending(self):
        state={}
        result=self.review(picture(),state,SOURCE+'\nLargura: 1900 mm',
                           {**SUGGESTED,'espessura_mm':None})
        self.assertNotIn('largura_mm',state['light_panel_state']['suggestions'])
        self.assertEqual(state['light_panel_state']['suggestions'],{'altura_mm':600})
        self.assertTrue(any('divergência' in note for note in result['warnings']))
        self.assertEqual(result['pieces'],[])

    def test_no_model_call_for_unsupported_recortes_or_extra_views(self):
        for source,extra in ((SOURCE+'\nRecorte lateral',None),
                             ('ARMÁRIO COM PRATELEIRAS',None),
                             (SOURCE,[(picture(),'')])):
            with self.subTest(source=source):
                with patch.object(vision,'offline_ocr',return_value=source), \
                        patch.object(vision,'_light_panel_read') as read, \
                        patch.object(vision,'_chat') as generic:
                    with self.assertRaisesRegex(ValueError,'Modo leve'):
                        vision.analyze(picture(),'','',session={},extra_views=extra)
                read.assert_not_called()
                generic.assert_not_called()

    def test_missing_runtime_degrades_to_typed_review_without_guess(self):
        state={}
        with patch.object(vision,'offline_ocr',return_value=SOURCE), \
                patch.object(vision,'_light_panel_read',side_effect=RuntimeError('modelo ausente')):
            result=vision.analyze(picture(),'','',session=state)
        self.assertEqual(result['pieces'],[])
        self.assertTrue(state['raster_ai_pending'])
        self.assertIn('modelo ausente',result['warnings'][0])

    def test_native_shelf_with_all_dimensions_stays_available_without_ai(self):
        from reportlab.pdfgen.canvas import Canvas
        text=[
            'Estante aberta de uma coluna sem fundo', 'Largura: 775 mm',
            'Altura: 1380 mm', 'Profundidade: 360 mm', 'Espessura das chapas: 19 mm',
            'Prateleiras na profundidade total', 'Chapas horizontais entre as laterais',
            'Altura da face inferior da prateleira 1: 386 mm',
            'Altura da face inferior da prateleira 2: 910 mm',
        ]
        with TemporaryDirectory() as root:
            ref=Path(root)/'estante.pdf'
            doc=Canvas(str(ref))
            for i,line in enumerate(text):
                doc.drawString(54,774-i*22,line)
            doc.save()
            im,raw,_=vision.load_reference(ref)
            with patch.object(vision,'_light_panel_read',side_effect=AssertionError('rota leve')), \
                    patch.object(vision,'_chat',side_effect=AssertionError('rota geral')):
                result=vision.analyze(im,raw,'')
        spec,parts,questions,_=parse_geometry(result)
        self.assertFalse(questions)
        self.assertEqual(len(parts),6)
        self.assertEqual([p.xyz[2] for p in parts if p.name.startswith('Prateleira')],[386,910])

    def test_adapter_requests_only_light_model_on_local_api(self):
        response={'model':runtime.LIGHT_PANEL_MODEL,'done':True,'done_reason':'stop',
                  'message':{'content':'{"largura_mm":1200,"altura_mm":600,"espessura_mm":18}'}}
        with patch.object(vision,'api',return_value=response) as api:
            self.assertEqual(vision._light_panel_read(picture()),SUGGESTED)
        route,payload=api.call_args.args
        self.assertEqual(route,'chat')
        self.assertEqual(payload['model'],'qwen3.5:0.8b')
        self.assertEqual(payload['options']['num_ctx'],2048)
        self.assertEqual(payload['keep_alive'],0)
        self.assertEqual(api.call_args.kwargs['timeout'],60)
