import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
from PIL import Image
from openskp import SkpFile

from engine import dxf, parse_geometry, skp
from round_table import round_pedestal, manual_round_table
from vision import analyze, load_reference, interference_pairs, offline_ocr

COTAS = """Mesa redonda com pedestal central
Diâmetro do tampo: 1,10 m
Altura total: 75 cm
Espessura do tampo: 3 cm
Diâmetro do pedestal: 120 mm
Diâmetro da base: 70 cm
Espessura da base: 2,5 cm"""

class CircularPedestal(unittest.TestCase):
    def test_pdf_cotado_genera_local_e_exporta_pecas(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/'mesa-redonda.pdf'
            with fitz.open() as doc:
                page=doc.new_page()
                page.draw_circle((210,160),105,color=(0,0,0))
                for i,line in enumerate(COTAS.splitlines()):
                    page.insert_text((65,295+22*i),line,fontsize=14)
                doc.save(path)
            image,txt,_=load_reference(path)
            with patch('vision._chat',side_effect=AssertionError('não usar Qwen')), \
                 patch('vision.offline_ocr',side_effect=AssertionError('PDF já tem texto')):
                result=analyze(image,txt,'')
            self.assertEqual(result['overall_mm'],[1100,1100,750])
            self.assertEqual(result['visual_draft']['kind'],'measured_parts')
            spec,parts,questions,_=parse_geometry(result)
            self.assertEqual([part.shape for part in parts],['cylinder']*3)
            self.assertFalse(questions)
            self.assertFalse(interference_pairs(parts))
            self.assertEqual(parts[1].size,(120,120,695))
            target=root/'mesa.skp'
            skp(spec,parts,target)
            self.assertEqual(len(SkpFile.open(target).parse().root.instances),3)
            dxf_path=root/'mesa.dxf'
            dxf(spec,parts,dxf_path,faces=True)
            import ezdxf
            document=ezdxf.readfile(dxf_path)
            self.assertFalse(document.audit().errors)
            self.assertEqual(document.units,4)
            self.assertGreater(len(document.modelspace().query('3DFACE')),200)
            self.assertEqual([document.groups.get(f'FORMA3D_P{i:04d}').dxf.description for i in (1,2,3)],
                             [part.name for part in parts])
            self.assertEqual(sum(len(list(document.groups.get(f'FORMA3D_P{i:04d}'))) for i in (1,2,3)),
                             len(document.modelspace().query('3DFACE')))

    def test_conflicts_missing_bad_fit_and_other_shapes_never_use_shortcut(self):
        for text in [COTAS+'\\nDiâmetro da base: 90 cm',
                     COTAS.replace('Espessura da base: 2,5 cm',''),
                     COTAS.replace('120 mm','80 cm'),
                     COTAS.replace('75 cm','4 cm'),
                     COTAS.replace('mesa redonda','mesa oval').replace('Mesa redonda','Mesa oval'),
                     COTAS+'\\nPedestal cônico',
                     COTAS.replace('75 cm','75')]:
            with self.subTest(note=text):
                self.assertIsNone(round_pedestal([text.replace('\\n','\n')]))

    def test_imagem_cotada_usa_ocr_sem_qwen(self):
        im=Image.new('RGB',(50,50),'white')
        with patch('vision.read_dimensioned_cabinet',return_value=None), \
             patch('vision.offline_ocr',return_value=COTAS) as ocr, \
             patch('vision._chat',side_effect=AssertionError('não usar Qwen')):
            result=analyze(im,'','')
        ocr.assert_called_once()
        self.assertEqual(len(result['pieces']),3)

    @unittest.skipUnless(os.environ.get('FORMA3D_ORTHO_OCR'),'Requer OCR real')
    def test_scan_cotado_e_rotacao_leve_com_ocr_real(self):
        folder=os.environ['FORMA3D_ORTHO_OCR']
        with fitz.open() as doc:
            page=doc.new_page()
            page.draw_circle((225,135),65,color=(0,0,0))
            for i,line in enumerate(COTAS.splitlines()):
                page.insert_text((65,253+28*i),line,fontsize=18)
            pix=page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
            image=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
        for scan in (image,image.rotate(1,fillcolor='white')):
            with self.subTest(size=scan.size):
                text=offline_ocr(scan,folder)
                self.assertIsNotNone(round_pedestal([text]),repr(text))
                with patch.dict(os.environ,{'FORMA3D_TESSDATA':folder}), \
                     patch('vision._chat',side_effect=AssertionError('O OCR deve bastar')):
                    result=analyze(scan,'','')
                self.assertEqual(result['overall_mm'],[1100,1100,750])

    def test_manual_accepts_units_and_reports_bad_dimensions(self):
        fields=dict(top_d='110 cm', height='750', top_t='30 mm', post_d='0,12 m', base_d='70 cm',base_t='25')
        data=manual_round_table(fields)
        self.assertEqual(data['overall_mm'],[1100,1100,750])
        self.assertIn('informadas',' '.join(data['warnings']))
        self.assertEqual(len(data['pieces']),3)
        with self.assertRaisesRegex(ValueError,'Diâmetro da base'):
            manual_round_table({**fields,'base_d':''})
        with self.assertRaisesRegex(ValueError,'mais largo'):
            manual_round_table({**fields,'post_d':'90 cm'})

    def test_manual_form_saves_reopens_and_exports_review_dxf(self):
        import json
        from app import App
        app=App(); self.addCleanup(app.destroy)
        with tempfile.TemporaryDirectory() as name, \
             patch('vision._chat',side_effect=AssertionError('Não carregar o modelo')), \
             patch('vision.offline_ocr',side_effect=AssertionError('Não usar OCR no modo manual')), \
             patch('app.messagebox.showinfo'),patch('app.messagebox.showerror') as errors:
            path=Path(name)/'mesa.json'
            app.open_round_table()
            app.round_submit.invoke()
            self.assertTrue(app.round_window.winfo_exists())
            self.assertEqual(app.parts,[])
            for key,value in dict(top_d='110 cm',height='75 cm',top_t='30',post_d='120',base_d='700',base_t='25').items():
                app.round_fields[key].set(value)
            app.round_submit.invoke()
            self.assertFalse(app.round_window.winfo_exists())
            self.assertEqual(len(app.parts),3)
            with patch('app.filedialog.asksaveasfilename',return_value=str(path)):
                app.save_project()
            self.assertTrue(json.loads(path.read_text(encoding='utf8'))['review_only'])
            with patch('app.filedialog.askopenfilename',return_value=str(path)):
                app.open_project()
            self.assertEqual(app.visual_draft['kind'],'measured_parts')
            self.assertEqual(len(app.parts),3)
            app.format.set('DXF faces')
            with patch('app.filedialog.askdirectory',return_value=name), \
                 patch('app.messagebox.askyesno',return_value=True):
                app.export()
            errors.assert_not_called()
            self.assertTrue((Path(name)/'Forma3D_PREVIA_faces.dxf').exists())

    def test_completa_altura_com_regra_tecnica_sem_perguntar(self):
        text=COTAS.replace('Altura total: 75 cm','Altura do pedestal: 695 mm')
        with patch('vision._chat',side_effect=AssertionError('Sem Qwen')), \
             patch('vision.offline_ocr',side_effect=AssertionError('PDF com texto')):
            result=analyze(Image.new('RGB',(100,100),'white'),text,'')
        self.assertEqual(result['overall_mm'],[1100,1100,750])
        self.assertFalse(result['questions'])
        self.assertIn('Altura total = 750 mm',' '.join(result['warnings']))

    def test_pede_so_cota_que_falta_sem_reler_nem_carregar_ia(self):
        text=COTAS.replace('Diâmetro da base: 70 cm','')
        with patch('vision._chat',side_effect=AssertionError('Sem Qwen')), \
             patch('vision.offline_ocr',side_effect=AssertionError('PDF com texto')):
            result=analyze(Image.new('RGB',(100,100),'white'),text,'')
        self.assertEqual(result['questions'],['Diâmetro da base'])
        self.assertEqual(result['round_table_form']['pending'],['base_d'])
        self.assertEqual(len(result['round_table_form']['values']),5)
        other=analyze(Image.new('RGB',(100,100),'white'),COTAS+'\nDiâmetro da base: 80 cm','')
        self.assertEqual(other['round_table_form']['conflicts'],['base_d'])
        self.assertNotIn('base_d',other['round_table_form']['values'])

    def test_formulario_de_refino_so_tem_o_campo_pendente(self):
        from app import App
        app=App();self.addCleanup(app.destroy)
        scene=Image.new('RGB',(100,100),'white')
        result=analyze(scene,COTAS.replace('Diâmetro da base: 70 cm',''),'')
        with patch('vision._chat',side_effect=AssertionError('Sem Qwen')), \
             patch('vision.offline_ocr',side_effect=AssertionError('Sem OCR na resposta')):
            app.ai_result(result,app.analysis_revision,{})
            self.assertEqual(list(app.round_missing_inputs),['base_d'])
            app.round_missing_inputs['base_d'].set('70 cm')
            app.resume_btn.invoke()
        self.assertEqual(len(app.parts),3)
        self.assertEqual(app.visual_draft['kind'],'measured_parts')
        self.assertEqual(app.round_missing_inputs,{})

    def test_importacao_dispara_geracao_automaticamente_quando_pronto(self):
        from unittest.mock import Mock
        from app import App
        existing=Mock(busy=False)
        existing.user_dimensions={}
        existing.im=object()
        existing.auto_generate.get.return_value=True
        with patch('app.filedialog.askopenfilename',return_value='cotado.pdf'), \
             patch('app.needs_setup',return_value=False):
            App.select(existing)
        existing.refresh_reference.assert_called_once()
        existing.run_ai.assert_called_once()
        existing.run_ai.reset_mock()
        with patch('app.filedialog.askopenfilename',return_value='cotado.pdf'), \
             patch('app.needs_setup',return_value=True):
            App.select(existing)
        existing.run_ai.assert_not_called()


    def test_catalogue_prose_preserves_a_circular_outline_when_model_is_off(self):
        from round_table import read_round_outline
        txt='Mesa redonda medindo 120 cm de diâmetro e\n735 mm de altura; calha central não cotada.'
        dims={'largura_mm':1200,'profundidade_mm':1200,'altura_mm':735}
        self.assertEqual(read_round_outline([txt]),dims)
        self.assertEqual(read_round_outline([txt,txt.replace('120 cm','130 cm')]),{})
        im=Image.new('RGB',(80,80),'white')
        with patch('vision._chat',side_effect=OSError('Sem IA')), \
             patch('vision.offline_ocr',side_effect=AssertionError('PDF com texto')):
            result=analyze(im,txt,'')
        self.assertEqual(result['overall_mm'],[1200,1200,735])
        self.assertEqual(result['visual_draft']['kind'],'envelope')
        self.assertEqual(result['visual_draft']['model']['pieces'][0]['shape'],'cylinder')
        self.assertIn('vista cotada da base',result['questions'][0])


    def test_round_outline_ui_offers_the_missing_view_not_armario(self):
        from app import App
        app=App();self.addCleanup(app.destroy)
        session={}
        scene=Image.new('RGB',(100,100),'white')
        with patch('vision._chat',side_effect=OSError('Sem IA')), \
             patch('vision.offline_ocr',side_effect=AssertionError('PDF com texto')):
            result=analyze(scene,'Mesa redonda medindo 1200 mm de diâmetro e 735 mm altura.','',session=session)
        self.assertTrue(session['round_outline'])
        app.ai_result(result,app.analysis_revision,session)
        self.assertEqual(app.visual_draft['kind'],'envelope')
        self.assertEqual(app.preview_btn.cget('text'),'Adicionar vista cotada da base')
        self.assertFalse(app.answers)
