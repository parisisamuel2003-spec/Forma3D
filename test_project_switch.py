import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app import App
from drawing import shapes
from engine import Part, Spec, geometry_json, parse_geometry


def cabinet_project():
    spec = Spec(tipo='personalizado', largura=60, altura=60, profundidade=40)
    names = ['Prateleira', 'Porta esquerda', 'Porta direita']
    dims = [((0, 18, 18), (600, 382, 19)),
            ((0, 0, 0), (298, 18, 600)), ((302, 0, 0), (298, 18, 600))]
    parts = [Part('REVISAO NAO FABRICAR - ' + name, xyz, size, (220, 220, 216))
             for name, (xyz, size) in zip(names, dims)]
    data = geometry_json(spec, parts)
    data['review_only'] = True
    data['projection_trace'] = {
        'format': 'three_view_coordinates_mm_v1',
        'pages': {'frente': 1, 'planta': 2, 'corte': 3},
        'confirmed_thickness': [{'part_id': 'P1', 'axis': 'z', 'mm': 19.0}],
    }
    return data


class ProjectSwitch(unittest.TestCase):
    def test_hide_fronts_hides_only_front_components_of_review_and_standard_models(self):
        _, parts, _, _ = parse_geometry(cabinet_project())
        original = [(p.name, p.xyz, p.size) for p in parts]
        self.assertGreater(len(shapes(parts)), len(shapes(parts, hide=True)))
        self.assertEqual(shapes(parts, hide=True), shapes(parts[:1]))
        self.assertEqual([(p.name, p.xyz, p.size) for p in parts], original)
        drawer = Part('Gaveta 1 frente', (0, 0, 0), (50, 10, 30), (220, 220, 216))
        trim = Part('REVISAO NAO FABRICAR - Frente decorativa', (50, 0, 0), (20, 10, 30), (220, 220, 216))
        portal = Part('Portaleta', (70, 0, 0), (50, 10, 30), (220, 220, 216))
        self.assertEqual(shapes([drawer, trim, portal], hide=True), shapes([portal]))

    def test_busy_open_cannot_invalidate_current_analysis(self):
        app = Mock(busy=True)
        with patch('app.filedialog.askopenfilename') as choose:
            App.open_project(app)
            choose.assert_not_called()
        app.clear_project_reference.assert_not_called()
        app.error.assert_called_once()

    def test_reopen_clears_reference_status_and_old_options(self):
        try:
            app = App()
        except tk.TclError as exc:
            if 'display' not in str(exc).lower():
                raise
            self.skipTest('Requires platform Tk display')
        self.addCleanup(app.destroy)
        app.update()
        app.path = 'old-drawing.pdf'
        app.im = app.thumb = app.reference_preview = object()
        app.text = 'Old drawing data'
        app.ref.create_rectangle(1, 1, 4, 4, tags=('cota_foco',))
        app.extra_views.append((object(), 'old view'))
        app.views_status.set('2 vistas anteriores')
        app.user_dimensions['largura_mm'].set('1500')
        app.instructions.insert('1.0', 'Old instruction')
        app.confirm.set(True)
        app.hide.set(True)
        app.page.set('4')
        app.status.set('Exportação anterior')
        app.progress_begin(False)
        app.progress_finish('success')
        self.assertTrue(app.progress_panel.winfo_manager())
        app.ai_btn.configure(text='Gerar prévia novamente')
        app.ai_session = {'not_this_project': True}
        data = cabinet_project()
        with tempfile.TemporaryDirectory() as root, patch('app.messagebox.showerror') as errors:
            path = Path(root) / 'chair-notes.json'
            path.write_text('not json', encoding='utf-8')
            with patch('app.filedialog.askopenfilename', return_value=str(path)):
                app.open_project()
                errors.assert_called_once()
                self.assertEqual(app.path, 'old-drawing.pdf')
                self.assertEqual(app.page.get(), '4')
                errors.reset_mock()
                path.write_text(json.dumps(data), encoding='utf-8')
                app.open_project()
            errors.assert_not_called()
            app.update_idletasks()
            self.assertIsNone(app.path)
            self.assertIsNone(app.im)
            self.assertIsNone(app.thumb)
            self.assertFalse(app.ref.find_withtag('cota_foco'))
            self.assertEqual(app.text, '')
            self.assertEqual(app.extra_views, [])
            self.assertEqual(app.page.get(), '1')
            self.assertEqual(app.user_dimensions['largura_mm'].get(), '')
            self.assertFalse(app.instructions.get('1.0', 'end').strip())
            self.assertFalse(app.progress_panel.winfo_manager())
            self.assertEqual(app.ai_btn.cget('text'), 'Gerar 3D')
            self.assertEqual(app.status.get(), 'Projeto aberto • 3 peça(s) • somente para revisão')
            self.assertFalse(app.confirm.get())
            self.assertFalse(app.hide.get())
            self.assertEqual(len(app.parts), 3)
            self.assertEqual(app.visual_draft['model']['projection_trace'], data['projection_trace'])
            with patch('app.load_reference') as load:
                app.refresh_reference()
                load.assert_not_called()
            polygons = sum(app.canvas.type(i) == 'polygon' for i in app.canvas.find_all())
            app.hide.set(True)
            app.render()
            self.assertLess(sum(app.canvas.type(i) == 'polygon' for i in app.canvas.find_all()), polygons)
            self.assertEqual(len(app.parts), 3)


if __name__ == '__main__':
    unittest.main()
