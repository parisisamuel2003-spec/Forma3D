import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import App
from openskp import SkpFile
from test_drawer_box_review import SIZES


class DrawerBoxExportUI(unittest.TestCase):
    def test_requires_review_and_never_defaults_the_missing_measurement(self):
        state=SimpleNamespace(error=Mock())
        for confirmed,raw in ((False,None),(True,None),(True,''),(True,'NaN'),
                              (True,'-1'),(True,'102'),(True,'18 mm')):
            with self.subTest(confirmed=confirmed,raw=raw), \
                    patch("app.messagebox.askyesno",return_value=confirmed), \
                    patch("app.simpledialog.askstring",return_value=raw) as ask, \
                    patch("app.filedialog.askdirectory") as folder:
                App.export_drawer_box_review(state,SIZES,lambda:True)
                folder.assert_not_called()
                if not confirmed:
                    ask.assert_not_called()

    def test_stale_selection_does_not_write_to_a_chosen_folder(self):
        state=SimpleNamespace(error=Mock())
        with TemporaryDirectory() as folder,patch("app.messagebox.askyesno",return_value=True), \
                patch("app.simpledialog.askstring",return_value='0'), \
                patch("app.filedialog.askdirectory",return_value=folder):
            active=iter((True,True,True,False))
            App.export_drawer_box_review(state,SIZES,lambda:next(active))
            self.assertFalse(list(Path(folder).glob('*.skp')))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_STUDIO") and os.environ.get("FORMA3D_TESSDATA")
                         and (Path(os.environ["FORMA3D_TESSDATA"])/"eng.traineddata").is_file(),"requires original Studio PDF")
    def test_import_and_catalog_button_save_four_editable_pieces(self):
        from vision import load_reference,analyze
        image,text,_=load_reference(os.environ["FORMA3D_QA_STUDIO"],page=2)
        with patch("vision._chat",side_effect=AssertionError):
            result=analyze(image,text,"")
        s=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
            clear_model=Mock(),show_detail_actions=Mock(),questions_panel=None,details_actions=None,
            status=Mock(),note=Mock(),ai_btn=Mock(),progress_finish=Mock(),reference_focus=Mock())
        s.export_drawer_box_review=lambda evidence,active:App.export_drawer_box_review(s,evidence,active)
        buttons=[]
        def make_button(*_,**kwargs):
            b=Mock(**{'invoke.side_effect':kwargs['command']})
            buttons.append(b)
            return b
        menu=Mock()
        menu.current.return_value=0
        with TemporaryDirectory() as folder,patch("app.ttk.Label"),patch("app.ttk.Combobox",return_value=menu), \
                patch("app.ttk.Button",side_effect=make_button),patch("app.messagebox.askyesno",return_value=True), \
                patch("app.simpledialog.askstring",return_value='6,5') as ask, \
                patch("app.filedialog.askdirectory",return_value=folder),patch("app.messagebox.showinfo"):
            App.show_pdf_caption_items(s,result["pdf_caption_items"],s.analysis_revision)
            buttons[0].configure.assert_called_with(text='Salvar caixa para revisão (.skp)')
            buttons[0].state.assert_called_with(['!disabled'])
            buttons[0].invoke()
            ask.assert_called_once()
            s.error.assert_not_called()
            path,=Path(folder).glob('*.skp')
            self.assertIn('NAO_FABRICAR',path.name)
            parsed=SkpFile.open(str(path)).parse()
            self.assertEqual(len(parsed.root.instances),4)
            self.assertEqual(len({i.ref_idx for i in parsed.root.instances}),4)
            floor=parsed.root.instances[-1]
            self.assertAlmostEqual(floor.matrix[11]*25.4,6.5)
