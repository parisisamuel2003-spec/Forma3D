import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import App
from vision import analyze, load_reference


@unittest.skipUnless(os.getenv("FORMA3D_QA_BENETIL") and os.getenv("FORMA3D_TESSDATA"),
                     "requires original public raster manual")
class HardwareNoteImportTests(unittest.TestCase):
    def test_original_import_has_only_diagnostic_and_focus(self):
        path = os.environ["FORMA3D_QA_BENETIL"]
        im, text, _ = load_reference(path, page=5)
        self.assertEqual(text, "")
        with patch("vision._chat", side_effect=AssertionError("diagnostic cannot call model")):
            result = analyze(im, text, "")
        self.assertEqual(result["pieces"], [])
        entry, = result["pdf_caption_items"]
        self.assertTrue(entry["diagnostic"])
        self.assertIsNone(entry["draft"])
        self.assertIsNone(entry["hardware_note"]["box_setback_mm"])
        self.assertIn("recuo de 5 mm da corrediça", entry["note"])

        s = SimpleNamespace(
            analysis_revision=7, busy=False, error=Mock(), clear_questions=Mock(),
            clear_model=Mock(), show_detail_actions=Mock(), questions_panel=None,
            details_actions=None, status=Mock(), note=Mock(), ai_btn=Mock(),
            progress_finish=Mock(), reference_focus=Mock(), export_reference_volume=Mock())
        menu, buttons = Mock(), {}
        menu.current.return_value = 0

        def button(*args, **kwargs):
            b = Mock(**{"invoke.side_effect": kwargs["command"]})
            buttons[kwargs["text"]] = b
            return b

        with patch("app.ttk.Label"), patch("app.ttk.Combobox", return_value=menu),                 patch("app.ttk.Button", side_effect=button),                 patch("app.messagebox.showinfo") as details,                 patch("app.filedialog.askdirectory") as destination:
            App.show_pdf_caption_items(s, [entry], s.analysis_revision)
            menu.current.assert_any_call(0)
            s.status.set.assert_called_with("Cota de ferragem • sem modelo 3D")
            s.reference_focus.assert_called_once_with(entry["focus"])
            save, = [b for name, b in buttons.items() if name.startswith("Salvar")]
            save.state.assert_called_with(["disabled"])
            save.invoke()  # Forced handler call still cannot open any save dialog.
            s.export_reference_volume.assert_not_called()
            destination.assert_not_called()
            buttons["Revisar o que falta"].invoke()
            details.assert_called_once_with(entry["label"], entry["note"], parent=s)

    def test_neighboring_page_does_not_show_hardware_note(self):
        path = os.environ["FORMA3D_QA_BENETIL"]
        for index in (4, 6):
            im, _, _ = load_reference(path, page=index)
            self.assertFalse(any(e.get("hardware_note")
                                 for e in im.info.get("forma3d_catalog_items", [])))
