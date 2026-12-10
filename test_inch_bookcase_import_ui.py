import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

from app import App, caption_route
from vision import analyze, load_reference


@unittest.skipUnless(os.environ.get("FORMA3D_QA_TOOLS_BOOKCASE"), "requires Tools & Shop original")
class InchBookcaseImportTests(unittest.TestCase):
    def _import(self, path):
        image, text, _ = load_reference(path)
        self.assertTrue(caption_route(image))
        with patch("vision._chat", side_effect=AssertionError("no AI fallback")):
            result = analyze(image, text, "")
        self.assertEqual(result["pieces"], [])
        entry, = result["pdf_caption_items"]
        self.assertTrue(entry["bookcase_unverified"])
        self.assertTrue(entry["diagnostic"])
        self.assertIsNone(entry["draft"])
        return entry

    def test_review_displays_cut_rows_and_next_measurements_but_cannot_save(self):
        entry = self._import(os.environ["FORMA3D_QA_TOOLS_BOOKCASE"])
        state = SimpleNamespace(analysis_revision=3, busy=False, error=Mock(), clear_questions=Mock(),
                                show_detail_actions=Mock(), questions_panel=None, details_actions=None,
                                status=Mock(), note=Mock(), ai_btn=Mock(), progress_finish=Mock(),
                                reference_focus=Mock(), confirm=Mock(), render=Mock(), parts=[object()])
        state.clear_model = lambda: App.clear_model(state)
        state.confirm.get.return_value = True  # Even an affirmative confirmation is insufficient.
        buttons = {}
        menu = Mock()
        menu.current.return_value = 0

        def button(*args, **kwargs):
            b = Mock()
            b.invoke.side_effect = kwargs["command"]
            buttons[kwargs["text"]] = b
            return b

        with patch("app.ttk.Label"), patch("app.ttk.Combobox", return_value=menu), \
                patch("app.ttk.Button", side_effect=button), patch("app.filedialog.askdirectory") as choose, \
                patch("app.messagebox.showinfo") as review:
            App.show_pdf_caption_items(state, [entry], state.analysis_revision)
            state.status.set.assert_called_with("8 chapas lidas • faltam posições de montagem")
            save, = (b for title, b in buttons.items() if title.startswith("Salvar"))
            save.state.assert_called_with(["disabled"])
            save.invoke()
            App.export(state)
            state.error.assert_called_once_with("Gere um modelo antes de exportar.")
            choose.assert_not_called()
            buttons["Revisar o que falta"].invoke()
            note = review.call_args.args[1]
            for expected in ("alturas da base e das prateleiras", "frente do rodapé", "Lista da pág. 2",
                             "Tampo e prateleiras: 4 × (19,05 × 285,75 × 755,65) mm",
                             "Medidas gerais na pág. 3"):
                self.assertIn(expected, note)

    def test_missing_view_import_has_no_verified_cut_claim(self):
        with TemporaryDirectory() as tmp, fitz.open(os.environ["FORMA3D_QA_TOOLS_BOOKCASE"]) as src, fitz.open() as short:
            path = Path(tmp) / "missing_view.pdf"
            short.insert_pdf(src, from_page=0, to_page=1)
            short.save(path)
            entry = self._import(path)
        self.assertIn("não puderam ser conferidas", entry["note"])
        self.assertNotIn("8 chapas", entry["status"])
