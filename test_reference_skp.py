import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app import App
import caption_drawer, caption_panel
from openskp import SkpFile
from reference_skp import reference_box, write_reference_skp

PANEL='Painel: 1,34 m x 0,82 m (LA), de MDF 18 mm com 12 ganchos.'
DRAWER='Gaveteiro: 1,28 m x 0,96 m x 0,41 m (LAP), 6 gavetas.'
PANEL_AXES=(1340,18,820)
DRAWER_AXES=(1280,410,960)


class ReferenceSkpTests(unittest.TestCase):
    def test_only_native_caption_markers_are_accepted(self):
        panel,axes=caption_panel.preview(PANEL)
        draft=panel['visual_draft']
        self.assertEqual(reference_box(draft),('painel',PANEL_AXES))
        self.assertIsNone(caption_panel.preview(PANEL,{'largura_mm':1000}))
        self.assertIsNone(caption_panel.preview(PANEL,conflicts={'altura_mm'}))
        for mut in (
            lambda d:d.pop('native_reference_volume'),
            lambda d:d.update(kind='estimated'),
            lambda d:d['model']['pieces'][0].update(shape='profile'),
            lambda d:d['model']['pieces'][0].update(size_mm=[1340,17,820]),
            lambda d:d['model'].update(questions=['Qual medida?']),
        ):
            invalid=deepcopy(draft)
            mut(invalid)
            self.assertIsNone(reference_box(invalid))

    def test_normal_technical_export_stays_blocked_and_cancellation_writes_nothing(self):
        draft=caption_drawer.preview(DRAWER)[0]['visual_draft']
        app=SimpleNamespace(busy=False,ai_session={},visual_draft=draft,error=Mock())
        App.export(app)
        app.error.assert_called_once()
        app.error.reset_mock()
        with patch('app.messagebox.askyesno',return_value=False),patch('app.filedialog.askdirectory') as directory:
            App.export_reference_volume(app)
        directory.assert_not_called()
        app.error.assert_not_called()

    def test_reference_file_has_editable_labelled_envelope_and_never_overwrites(self):
        for read,caption,expected in ((caption_panel.preview,PANEL,PANEL_AXES),(caption_drawer.preview,DRAWER,DRAWER_AXES)):
            with self.subTest(caption=caption),tempfile.TemporaryDirectory() as folder:
                d=read(caption)[0]['visual_draft']
                file=write_reference_skp(d,Path(folder))
                before=file.read_bytes()
                newer=write_reference_skp(d,Path(folder))
                self.assertNotEqual(file,newer)
                self.assertEqual(before,file.read_bytes())
                parsed=SkpFile.open(file).parse()
                self.assertIn('REFERENCIA_NAO_FABRICAR',file.name)
                self.assertEqual(len(parsed.root.instances),1)
                piece=next(iter(parsed.definitions.values()))
                points=[tuple(getattr(v,a)*25.4 for a in 'xyz') for v in piece.vertices.values()]
                spans=tuple(round(max(axis)-min(axis),3) for axis in zip(*points))
                self.assertEqual(spans,expected)

    def test_raster_pending_does_not_open_a_save_dialog(self):
        d=caption_panel.preview(PANEL)[0]['visual_draft']
        app=SimpleNamespace(busy=False,ai_session={'raster_ai_pending':True},visual_draft=d,error=Mock())
        with patch('app.messagebox.askyesno') as confirm:
            App.export_reference_volume(app)
        confirm.assert_not_called()
        self.assertIn('Confirme',app.error.call_args.args[0])