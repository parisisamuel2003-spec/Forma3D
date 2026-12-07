import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import App
from engine import Spec, build
from openskp import SkpFile


class ExportLayoutTest(unittest.TestCase):
    def test_export_visible_with_progress_and_cabinet_controls(self):
        app = App()
        self.addCleanup(app.destroy)
        app.geometry("920x680+0+0")
        app.progress_begin(False)
        app.progress_finish("success")
        app.spec = Spec()
        app.parts = build(app.spec)
        fields = dict(largura_mm=1100, altura_mm=600, profundidade_mm=360,
                      chapa_mm=18, porta_mm=18, folga_mm=2, portas=2)
        app.preview_meta = {"fields": fields, "missing": []}
        app.show_cabinet(app.preview_meta)
        app.update()

        button = app.export_button
        self.assertTrue(button.winfo_ismapped())
        self.assertGreater(button.winfo_height(), 10)
        self.assertLessEqual(button.winfo_rooty() + button.winfo_height(),
                             app.winfo_rooty() + app.winfo_height())
        self.assertGreater(app.canvas.winfo_height(), 60)
        self.assertGreater(app.details.body.winfo_height(), app.details.canvas.winfo_height())
        self.assertIsNone(app.resume_btn)
        self.assertEqual(app.cabinet_inputs, {})
        edit_button = app.preview_btn
        self.assertIsNotNone(edit_button)
        self.assertTrue(edit_button.winfo_ismapped())
        self.assertEqual(edit_button.master, app.details_actions)
        pos = edit_button.winfo_rooty()
        app.details.canvas.yview_moveto(1)
        app.update()
        self.assertEqual(edit_button.winfo_rooty(), pos)
        self.assertLessEqual(pos + edit_button.winfo_height(),
                             app.winfo_rooty() + app.winfo_height())

        with tempfile.TemporaryDirectory() as temp, \
             patch("app.filedialog.askdirectory", return_value=temp), \
             patch("app.messagebox.askyesno", return_value=True), \
             patch("app.messagebox.showinfo"), \
             patch("app.messagebox.showerror") as error:
            button.invoke()
            error.assert_not_called()
            skp_path = Path(temp) / "Forma3D_PREVIA.skp"
            self.assertGreater(skp_path.stat().st_size, 0)
            parsed = SkpFile.open(skp_path).parse()
            self.assertEqual(len(parsed.root.instances), len(app.parts))

        edit_button.invoke()
        app.update()
        self.assertGreater(len(app.cabinet_inputs), 1)
        self.assertTrue(app.resume_btn.winfo_ismapped())
        self.assertEqual(app.resume_btn.master, app.details_actions)

    def test_incomplete_cabinet_shows_only_the_missing_cota(self):
        app = App()
        self.addCleanup(app.destroy)
        app.geometry("920x680+0+0")
        app.show_cabinet({"fields": {"largura_mm": 1100, "altura_mm": 600},
                          "missing": ["profundidade_mm"]})
        app.update()
        self.assertEqual(list(app.cabinet_inputs), ["profundidade_mm"])
        self.assertIsNone(app.preview_btn)
        self.assertTrue(app.resume_btn.winfo_ismapped())
        self.assertEqual(app.resume_btn.master, app.details_actions)

    def test_round_preview_is_large_on_short_screen(self):
        from round_table import manual_round_table
        app = App()
        self.addCleanup(app.destroy)
        app.geometry("920x680+0+0")
        app.update()
        app.progress_begin(False)
        app.update()
        app.ai_result(manual_round_table(dict(top_d='1100',height='750',top_t='30',
                                             post_d='120',base_d='700',base_t='25')),
                      app.analysis_revision,{})
        app.update()
        self.assertFalse(app.progress_bar.winfo_ismapped())
        self.assertFalse(app.activity_bar.winfo_ismapped())
        self.assertTrue(app.progress_panel.winfo_ismapped())
        self.assertTrue(app.export_button.winfo_ismapped())
        self.assertGreaterEqual(app.canvas.winfo_height(),140)
        polygons=[i for i in app.canvas.find_all() if app.canvas.type(i)=='polygon']
        bbox=app.canvas.bbox(*polygons)
        self.assertGreaterEqual(bbox[3]-bbox[1],80)
        self.assertTrue(0<=bbox[1]<bbox[3]<=app.canvas.winfo_height())
        app.progress_begin(False)
        app.update()
        self.assertTrue(app.progress_bar.winfo_ismapped())
        self.assertTrue(app.activity_bar.winfo_ismapped())
        app.progress_finish('success')

    def test_repeated_ui_export_preserves_old_skp_and_names_second_file(self):
        app=App(); self.addCleanup(app.destroy)
        app.spec=Spec()
        app.parts=build(app.spec)
        app.preview_meta={'fields':{},'missing':[]}
        with tempfile.TemporaryDirectory() as temp, \
             patch('app.filedialog.askdirectory',return_value=temp), \
             patch('app.messagebox.askyesno',return_value=True), \
             patch('app.messagebox.showinfo') as info, \
             patch('app.messagebox.showerror') as error:
            root=Path(temp)
            app.export()
            first=root/'Forma3D_PREVIA.skp'
            original=first.read_bytes()
            app.export()
            second=root/'Forma3D_PREVIA_02.skp'
            self.assertEqual(first.read_bytes(),original)
            parsed=SkpFile.open(second).parse()
            self.assertEqual(len(parsed.root.instances),len(app.parts))
            self.assertIn(second.name,info.call_args.args[1])
            self.assertNotIn(first.name,info.call_args.args[1])
            error.assert_not_called()
