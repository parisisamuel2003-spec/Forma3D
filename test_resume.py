import unittest
from unittest.mock import patch
import sys
from types import SimpleNamespace
from PIL import Image
from cabinet import collect_replies, input_fields
from vision import analyze

QUESTIONS=[
    'Qual é a espessura da chapa (frente) do armário?',
    'Qual é a espessura das portas?',
    'Há folga entre as portas? Se sim, qual o valor em mm?',
]
DIMENSIONS={'largura_mm':1100,'altura_mm':600,'profundidade_mm':360}
REPLIES=dict(zip(QUESTIONS,['1,5 cm','15 mm','0,004 m']))
INCOMPLETE={'unit':'mm','questions':QUESTIONS,'warnings':[],'overall_mm':[],'pieces':[]}

class ResumeTests(unittest.TestCase):
    def test_mixed_units_and_duplicate_front_question(self):
        fields,details=collect_replies(REPLIES)
        self.assertEqual(fields,{'porta_mm':15,'folga_mm':4})
        self.assertTrue(all(d.endswith(' mm') for d in details))
        with self.assertRaisesRegex(ValueError,'mesma medida'):
            collect_replies({**REPLIES,QUESTIONS[1]:'18 mm'})
        with self.assertRaisesRegex(ValueError,'Espessura'):
            input_fields({'porta_mm':',15 cm'})
        self.assertEqual(input_fields({'largura_mm':'1,10 m'}),{'largura_mm':1100})

    def test_cached_resume_deterministic_cabinet(self):
        dims={**DIMENSIONS,'portas':3}
        evidence={'cabinet':{'kind':'rectangular',**dims},'visual_volume':DIMENSIONS}
        facts={'cabinet':evidence['cabinet'],'measurements':[{'name':'espessura_caixa','mm':16,'source':'cota do detalhe'}]}
        session={'facts':facts,'image':'mock','observations':[(evidence,(900,600))]}
        with patch('vision._chat',side_effect=AssertionError('Não deve chamar IA')), patch('vision.read_view',side_effect=AssertionError('Não deve reler')):
            r=analyze(None,'','',session=session,cabinet_answers=collect_replies(REPLIES)[0])
        self.assertEqual(r['overall_mm'],[1100,360,600])
        self.assertEqual(r['cabinet_preview']['fields']['chapa_mm'],16)
        self.assertEqual(r['cabinet_preview']['fields']['porta_mm'],15)
        self.assertEqual(r['cabinet_preview']['fields']['folga_mm'],4)
        self.assertEqual(len(r['pieces']),7)
        self.assertEqual(r['questions'],[])

    def test_known_dimensions_show_envelope_even_if_ai_asks_for_inside(self):
        session={'facts':{'views':[],'dimensions':[],'components':[],'uncertainties':[]},'image':'mock'}
        incomplete={**INCOMPLETE,'questions':['Qual é a largura total do vão interno?','Qual é a altura interna?']}
        with patch('vision._chat',return_value=incomplete):
            r=analyze(None,'','',session=session,user_dimensions=DIMENSIONS)
        self.assertEqual(r['visual_draft']['kind'],'envelope')
        self.assertEqual(r['visual_draft']['model']['overall_mm'],[1100,360,600])

    @unittest.skipUnless(sys.platform=='win32','Teste da interface Tk no Windows')
    def test_windows_actual_buttons_feedback_and_fallback(self):
        from app import App
        class ImmediateThread:
            def __init__(self,target,daemon): self.target=target
            def start(self): self.target()
        a=App()
        self.addCleanup(a.destroy)
        a.geometry('1090x700'); a.update()
        a.im=Image.new('RGB',(100,100),'white')
        a.ai_session={'questions':QUESTIONS,'facts':{'views':[],'dimensions':[],'components':[],'uncertainties':[]},
                      'image':'mock','observations':[]}
        a.show_questions(QUESTIONS)
        for k,v in DIMENSIONS.items(): a.user_dimensions[k].set(str(v))
        for q,v in REPLIES.items(): a.answers[q].set(v)
        with patch('app.threading.Thread',ImmediateThread), patch('app.needs_setup',return_value=False), patch('vision._chat',return_value=dict(INCOMPLETE)):
            a.resume_btn.invoke()
            self.assertTrue(a.busy)
            self.assertEqual(a.visual_draft['kind'],'envelope')
            self.assertTrue(a.resume_btn.instate(['disabled']))
            self.assertLess(a.pack_slaves().index(a.progress_panel),a.pack_slaves().index(a.main_panel))
            a.update()
            self.assertFalse(a.busy)
            self.assertIn('não foi possível confirmar',a.status.get())
            self.assertIsNone(a.preview_btn, 'Não oferecer outro móvel no fluxo principal')
            self.assertEqual(a.answers[QUESTIONS[0]].get(),'1,5 cm')
            self.assertEqual(a.ai_session['cabinet_answers']['folga_mm'],4)
        with patch('app.threading.Thread',ImmediateThread), patch('vision._chat',side_effect=AssertionError('A prévia não deve chamar IA')):
            a.manual_toggle.invoke()
            manual_cabinet=next(w for w in a.manual_panel.winfo_children()
                                if w.winfo_class()=='TButton' and w.cget('text').startswith('Prévia de armário'))
            manual_cabinet.invoke()
            a.cabinet_inputs['portas'].set('3')
            a.resume_btn.invoke()
            a.update()
        self.assertTrue(a.preview_meta['preview_only'])
        self.assertEqual(len(a.parts),7)
        self.assertIn('1100 × 600 × 360',a.status.get())
