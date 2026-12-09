import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import App, reference_box

from vision import analyze, load_reference


class SectionImport(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("FORMA3D_QA_ARIPUANA"), "requires public PDF")
    def test_full_pdf_import_returns_only_nonexportable_diagnostic(self):
        im, text, count = load_reference(os.environ["FORMA3D_QA_ARIPUANA"], page=19)
        self.assertGreaterEqual(count, 20)
        data = analyze(im, text, "")
        self.assertEqual(data["pieces"], [])
        self.assertEqual(data["overall_mm"], [])
        self.assertNotIn("visual_draft", data)
        self.assertEqual(len(data["pdf_caption_items"]), 1)
        item = data["pdf_caption_items"][0]
        self.assertIsNone(item["draft"])
        self.assertTrue(item["diagnostic"])
        self.assertEqual(item["section_review_id"], "B.I 02")
        self.assertIn("3 / 7", item["note"])
        self.assertIsNone(reference_box(item["draft"]))
        app_state = SimpleNamespace(busy=False, ai_session={}, visual_draft=None,
                                    preview_meta=None, parts=data["pieces"], spec=None,
                                    confirm=SimpleNamespace(get=lambda: True), error=Mock())
        with patch("app.filedialog.askdirectory") as ask_directory:
            App.export(app_state)
        ask_directory.assert_not_called()
        app_state.error.assert_called_once_with("Gere um modelo antes de exportar.")

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_NONOAI"), "requires public negative PDF")
    def test_negative_page_does_not_get_section_review(self):
        im, _, _ = load_reference(os.environ["FORMA3D_QA_NONOAI"], page=9)
        self.assertFalse(any(item.get("section_review_id")
                             for item in im.info.get("forma3d_catalog_items", ())))

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_PORTO"), "requires public Porto Esperidião PDF")
    def test_porto_closed_open_and_cut_are_not_silently_joined(self):
        im, _, page_count = load_reference(os.environ["FORMA3D_QA_PORTO"], page=72)
        self.assertGreaterEqual(page_count, 73)
        self.assertFalse(any(item.get("section_review_id")
                             for item in im.info.get("forma3d_catalog_items", ())))
