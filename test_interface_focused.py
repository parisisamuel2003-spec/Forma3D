import tkinter as tk
import unittest
from unittest.mock import patch
from PIL import Image
from app import App, CABINET_FIELDS

class FocusedInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.ui=App()
        self.addCleanup(self.ui.destroy)
        self.ui.update_idletasks()
    def test_default_hides_all_unrequested_entries_and_manual_model(self):
        ui=self.ui
        self.assertFalse(ui.reference_options.winfo_manager())
        self.assertFalse(ui.manual_panel.winfo_manager())
        self.assertEqual(ui.answers,{})
        self.assertEqual(ui.cabinet_inputs,{})
        ui.toggle_reference_options()
        self.assertEqual(ui.reference_options.winfo_manager(),'pack')
        ui.toggle_reference_options()
        self.assertFalse(ui.reference_options.winfo_manager())
        ui.toggle_manual()
        self.assertTrue(any(str(w.cget('text')).startswith('Mesa redonda') for w in ui.manual_panel.winfo_children() if w.winfo_class()=='TButton'))
    def test_known_armario_no_form_until_edit_is_clicked(self):
        ui=self.ui
        ui.show_cabinet({'fields':{'largura_mm':920},'missing':[]})
        self.assertFalse(ui.cabinet_inputs)
        self.assertIsNone(ui.resume_btn)
        self.assertEqual(ui.preview_btn.cget('text'),'Editar cotas da prévia')
        ui.preview_btn.invoke()
        self.assertEqual(list(ui.cabinet_inputs),list(CABINET_FIELDS))
    def test_cabinet_one_missing_only(self):
        ui=self.ui
        ui.show_cabinet({'rear_confirmed':True,'fields':{'largura_mm':920,'altura_mm':858,'profundidade_mm':342},'missing':['fundo_mm']})
        self.assertEqual(list(ui.cabinet_inputs),['fundo_mm'])
        self.assertEqual(ui.resume_btn.cget('text'),'Continuar')
        self.assertTrue(any(w.winfo_class()=='TLabel' and w.cget('text')=='Espessura do fundo (mm)' for w in ui.questions_panel.winfo_children()))
    def test_estimated_outer_axis_only(self):
        ui=self.ui
        ui.show_cabinet({'fields':{'largura_mm':900,'chapa_mm':18},
                         'sources':{'largura_mm':'estimada pela imagem','chapa_mm':'estimativa padrão'},
                         'unscaled_export_block':True,'missing':[]})
        self.assertEqual(list(ui.cabinet_inputs),['largura_mm'])
    def test_same_measure_does_not_create_duplicate_or_offer_armario(self):
        ui=self.ui
        q='Qual é a profundidade da chapa retangular, em mm?'
        ui.show_questions([q,q],preview_first=True,offer_cabinet=True)
        self.assertEqual(list(ui.answers),[q])
        self.assertIsNone(ui.preview_btn)
    def test_drawing_request_is_button_not_textbox(self):
        ui=self.ui
        ui.show_questions(['Envie uma vista superior cotada para confirmar o contorno.'])
        self.assertEqual(ui.answers,{})
        self.assertIsNone(ui.resume_btn)
        self.assertEqual(ui.preview_btn.cget('text'),'Adicionar imagem ou PDF')
        with patch.object(ui,'add_views',return_value=True) as add, patch.object(ui,'run_ai') as run:
            ui.preview_btn.invoke()
        add.assert_called_once()
        run.assert_called_once()
    def test_mix_still_asks_only_the_specific_measure(self):
        ui=self.ui
        view='Adicione uma vista lateral cotada.'
        measure='Qual é a altura total, em mm?'
        ui.show_questions([view,measure])
        self.assertEqual(list(ui.answers),[measure])
        self.assertIsNotNone(ui.preview_btn)
        self.assertIsNotNone(ui.resume_btn)

if __name__=='__main__': unittest.main()
