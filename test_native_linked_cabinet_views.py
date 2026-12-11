import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fitz
from native_linked_cabinet_views import entries
from vision import analyze,load_reference


def _label(page,x,y,value):
    page.insert_text((x,y),value,fontsize=9)


def _front(page,code,*,count=4, shoe=2, frame=True, offset_top=False, ambiguous=False):
    for x,y,t in [
        (50,475 if offset_top else 510,code+' - VISTA SUPERIOR'),
        (250,510,code+' - VISTA FRONTAL INTERNA'),(750,510,code+' - CORTE AA'),
    ]:
        _label(page,x,y,t)
    if frame:
        page.draw_rect(fitz.Rect(246,220,642,480),color=None,fill=(.92,.92,.92),overlay=False)
    if ambiguous:
        # Plausible second frame, but its right side excludes some rows.
        page.draw_rect(fitz.Rect(246,220,534,480),color=None,fill=(.85,.85,.85),overlay=False)
    for i in range(count):
        _label(page,360 if i<2 else 555,350+15*i,'GAVETA')
    for i in range(shoe):
        _label(page,555,440+12*i,'SAPATEIRA')
    # Same literal words elsewhere on the page may not inflate the result.
    for j in range(5):
        _label(page,790,352+15*j,'GAVETA')
    _label(page,270,627,'3- NAS GAVETAS DOS ARMÁRIOS, AS CAVAS TERÃO 27,5 cm DE COMPRIMENTO.')
    _label(page,270,646,'4- NAS PORTAS DO ARMÁRIO, AS CAVAS TERÃO 51 cm DE COMPRIMENTO.')
    _label(page,270,668,'PROFUNDIDADE DA GAVETA 410 mm')
    _label(page,270,689,'CAVAS DAS GAVETAS E PORTAS: PIXEL DE OUTRA COTA 70 cm DE COMPRIMENTO.')


def _rest(page, code, *, same=False, conflicting=False, other=False):
    _label(page,130,510,code+' - CORTE BB')
    _label(page,410,510,code+' - CORTE CC')
    if other:
        _label(page,730,510,'M2 - CORTE BB')
    for n in range(5):
        _label(page,240,360+18*n,'GAVETA')
    _label(page,410,652,('NAS GAVETAS DO ARMÁRIO AS CAVAS TERÃO '
                         + ('31 cm' if conflicting else '0,275 m') + ' DE COMPRIMENTO.'))
    if same:
        _label(page,250,510,code+' - VISTA FRONTAL INTERNA')


class LinkedCabinetViewTests(unittest.TestCase):
    def test_cuts_do_not_double_count_and_cava_is_not_a_piece_dimension(self):
        with fitz.open() as d:
            p1=d.new_page(width=1000,height=750)
            _front(p1,'A717',count=6,shoe=3)
            p2=d.new_page(width=1000,height=750)
            _rest(p2,'A717')
            chosen=[entries(d,i) for i in (0,1)]
        self.assertEqual(chosen[0],chosen[1])
        [entry]=chosen[0]
        out=entry['linked_views_review']
        self.assertEqual(out['contagem_frontal'],{'gavetas':6,'sapateiras':3})
        self.assertEqual(out['pagina_frontal'],1)
        self.assertEqual(out['cavas']['gavetas'],dict(comprimento_mm=275,paginas=[1,2]))
        self.assertEqual(out['cavas']['portas'],dict(comprimento_mm=510,paginas=[1]))
        self.assertIs(out['technical_export_allowed'],False)
        self.assertIsNone(entry['draft'])
        self.assertNotIn('410',entry['note'])
        self.assertNotIn('700',entry['note'])

    def test_new_scope_never_uses_unrelated_sheet_or_mixed_codes(self):
        for code,other,title in [('GX14',False,'AX15'),('AX15',True,'AX15'),('AX15',False,'AX15')]:
            with self.subTest(code=code,other=other,title=title),fitz.open() as doc:
                _front(doc.new_page(width=1000,height=750),title)
                _rest(doc.new_page(width=1000,height=750),code,other=other,same=not other and code==title)
                self.assertEqual(entries(doc,0),[])
                self.assertEqual(entries(doc,1),[])

    def test_frame_absent_ambiguous_or_peer_offset_leaves_count_unconfirmed(self):
        for flags in [dict(frame=False),dict(ambiguous=True),dict(offset_top=True)]:
            with self.subTest(flags=flags),fitz.open() as doc:
                _front(doc.new_page(width=1000,height=750),'Z25',**flags)
                _rest(doc.new_page(width=1000,height=750),'Z25',conflicting=True)
                [entry]=entries(doc,0)
                r=entry['linked_views_review']
                self.assertIsNone(r['contagem_frontal'])
                self.assertEqual(r['cavas']['gavetas'],dict(conflito=True,paginas=[1,2]))
                self.assertIn('Não consegui isolar',entry['note'])

    def test_real_import_path_with_extra_page_keeps_only_the_source_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'original.pdf'
            with fitz.open() as doc:
                _front(doc.new_page(width=1000,height=750),'ZZ9')
                _rest(doc.new_page(width=1000,height=750),'ZZ9')
                doc.save(p)
            for idx in (0,1):
                im,txt,n=load_reference(p,idx)
                assert n==2
                extra=load_reference(p,1-idx)[:2]
                with patch('vision._chat',side_effect=AssertionError('Use only the native PDF')):
                    ans=analyze(im,txt,'',extra_views=[extra])
                self.assertEqual(ans['pieces'],[])
                self.assertEqual(ans['overall_mm'],[])
                [e]=ans['pdf_caption_items']
                self.assertIsNone(e['draft'])
                self.assertEqual(e['linked_views_review']['contagem_frontal'],{'gavetas':4,'sapateiras':2})
                self.assertEqual(e['linked_views_review']['paginas_relacionadas'],[1,2])

    @unittest.skipUnless(os.getenv("FORMA3D_QA_LINKED_PDF") and os.getenv("FORMA3D_QA_LINKED_ORACLE"),
                         "requires two public CAD sheets and a frozen independent gabarito")
    def test_actual_rotated_public_sheets_match_frozen_oracle(self):
        source=Path(os.environ['FORMA3D_QA_LINKED_PDF'])
        g=json.loads(Path(os.environ['FORMA3D_QA_LINKED_ORACLE']).read_text(encoding='utf8'))
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),g['sha256_das_duas_folhas'])
        with fitz.open(source) as d:
            self.assertEqual([p.rotation for p in d],[90,90])
        for idx in (0,1):
            im,txt,_=load_reference(source,idx)
            with patch('vision._chat',side_effect=AssertionError('This route is deterministic')):
                ans=analyze(im,txt,'')
            [entry]=ans['pdf_caption_items']
            r=entry['linked_views_review']
            self.assertEqual(r['contagem_frontal'], {
                'gavetas':g['folha_59']['frontal']['gavetas_distintas_confirmadas_na_frontal'],
                'sapateiras':g['folha_59']['frontal']['vao_direito_sapateiras_rotuladas']})
            self.assertEqual(r['cavas']['gavetas']['comprimento_mm'],g['notas_confirmadas']['comprimento_da_cava_da_gaveta_mm'])
            self.assertEqual(r['cavas']['portas']['comprimento_mm'],g['notas_confirmadas']['comprimento_da_cava_da_porta_mm'])
            self.assertEqual(ans['pieces'],[])

    @unittest.skipUnless(os.name == 'nt', "Runs in a real Tk window on Windows CI")
    def test_windows_diagnostic_does_not_offer_manufacturing_export(self):
        from app import App
        app=App()
        self.addCleanup(app.destroy)
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'folhas.pdf'
            with fitz.open() as doc:
                _front(doc.new_page(width=1000,height=750),'AA61')
                _rest(doc.new_page(width=1000,height=750),'AA61')
                doc.save(path)
            im,txt,_=load_reference(path,0)
            with patch('vision._chat',side_effect=AssertionError('Do not use the model')):
                ans=analyze(im,txt,'')
            with patch('app.messagebox.showerror') as error:
                app.ai_result(ans,app.analysis_revision,{})
                error.assert_not_called()
            app.update_idletasks()
            note=app.notes.get('1.0','end')
            self.assertIn('4 gavetas e 2 sapateiras',note)
            self.assertIn('Não é medida da peça',note)
            self.assertIn('somente conferência',app.status.get())
            self.assertFalse(app.parts)
            app.confirm.set(True)
            with patch('app.filedialog.askdirectory') as folder,patch('app.messagebox.showerror') as warning:
                app.export()
            folder.assert_not_called()
            self.assertIn('Gere um modelo antes de exportar',warning.call_args.args[1])
