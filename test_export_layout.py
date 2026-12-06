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
        self.assertTrue(app.resume_btn.winfo_ismapped())
        self.assertEqual(app.resume_btn.master,app.details_actions)
        pos=app.resume_btn.winfo_rooty()
        app.details.canvas.yview_moveto(1)
        app.update()
        self.assertEqual(app.resume_btn.winfo_rooty(),pos)
        self.assertLessEqual(pos+app.resume_btn.winfo_height(),app.winfo_rooty()+app.winfo_height())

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
