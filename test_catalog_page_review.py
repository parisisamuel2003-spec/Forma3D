import unittest

import fitz

from catalog_review import page_summary, review_text
from pdf_caption_items import inspect


class PageReviewTests(unittest.TestCase):
    def test_groups_only_sections_from_same_caption(self):
        with fitz.open() as doc:
            page = doc.new_page()
            page.insert_text((30, 90), 'Armario: 700 x 900 x 540 / 810 x 960 x 550 mm (LAP)')
            page.insert_text((30, 310), 'Armario: 830 x 950 x 560 / 860 x 990 x 580 mm (LAP)')
            items, _ = inspect(page)
        self.assertEqual(len(items), 4)
        self.assertTrue(page_summary(items).startswith('2 itens reconhecidos'))
        self.assertEqual(items[0]['caption_group'], items[1]['caption_group'])
        self.assertNotEqual(items[0]['caption_group'], items[2]['caption_group'])
        review = review_text(items[0], items[0]['draft'])
        self.assertIn('L 700', review)
        self.assertIn('P 540', review)
        self.assertIn('planta cotada', review)

