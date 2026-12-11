import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from app import App
from door_interference import door_interferences, door_interference_message
from engine import Part, Spec, build, geometry_json, parse_geometry

COLOR=(220,220,216)


def door_pair(x=90,z=0,mirror=False):
    # Independent synthetic dimensions, not geometry from a customer model.
    p=[
        Part('Porta frente 1',(100,120,0),(400,18,560),COLOR),
        Part('Porta retorno direito 2',(x,0,z),(18,125,560),COLOR),
    ]
    if mirror:
        for leaf in p:
            u,v,w=leaf.xyz
            leaf.xyz=(600-u-leaf.size[0],v,w)
    return p


def positioned(parts):
    low=[min(p.xyz[i] for p in parts) for i in range(3)]
    overall=[max(p.xyz[i]+p.size[i] for p in parts)-low[i] for i in range(3)]
    s=Spec(tipo='personalizado',largura=overall[0]/10,altura=overall[2]/10,profundidade=overall[1]/10)
    return geometry_json(s,parts)


def fake_export(parts, *, fmt='SKP moderno', review=False):
    s,p,q,_=parse_geometry(positioned(parts))
    assert not q
    return SimpleNamespace(busy=False,ai_session={},preview_meta=None,
                           visual_draft={'kind':'measured_parts'} if review else None,
                           spec=s,parts=p,confirm=Mock(),format=Mock(),
                           error=Mock(),status=Mock())


class DoorInterferenceTests(unittest.TestCase):
    def test_overlap_confirmed_in_mirror_corners(self):
        for mirror in (False,True):
            with self.subTest(mirror=mirror):
                parts=door_pair(mirror=mirror)
                [issue]=door_interferences(parts)
                self.assertEqual(issue.overlap_mm,(8,5,560))
                self.assertEqual(issue.first,parts[0].name)
                self.assertEqual(issue.second,parts[1].name)

    def test_contact_and_gap_on_any_axis_are_not_intersections(self):
        for x,z in ((82,0),(79,0),(90,560),(90,561),(82+1e-8,0),(90,-560),(90,-561)):
            for mirror in (False,True):
                with self.subTest(x=x,z=z,mirror=mirror):
                    self.assertEqual(door_interferences(door_pair(x,z,mirror)),[])

    def test_contained_door_and_decimal_measure_not_lost(self):
        shell,inner=door_pair()
        inner.xyz=(100.25,120.5,90)
        inner.size=(2.25,0.0125,0.1)
        [issue]=door_interferences([shell,inner])
        for a,b in zip(issue.overlap_mm,inner.size):
            self.assertAlmostEqual(a,b,8)
        self.assertIn("2,25 × 0,0125 × 0,1 mm",door_interference_message([shell,inner]))

    def test_noncanonical_names_and_review_annotations(self):
        first,second=door_pair()
        for label in ("Puxador da porta 2","Porta-objeto","Porta de correr 2","Porta aberta",
                      "Porta lateral alternativa 2","Frente da gaveta","Lateral da porta"):
            second.name=label
            with self.subTest(label=label):
                self.assertFalse(door_interferences([first,second]))
        second.name="REVISÃO NÃO FABRICAR – Porta esquerda 2"
        self.assertEqual(len(door_interferences([first,second])),1)

    def test_profiles_and_cylinders_are_not_verified_by_outer_boxes(self):
        for sh in ("profile","cylinder"):
            with self.subTest(sh=sh):
                p=door_pair()
                p[1].shape=sh
                self.assertFalse(door_interferences(p))
        self.assertFalse(door_interferences([]))

    def test_regular_parametric_adjacent_doors_pass(self):
        s=Spec(tipo='armario',largura=100,altura=90,profundidade=50,espessura=1.8,
               portas=3,prateleiras=2,material='MDF branco')
        parts=build(s)
        self.assertEqual(sum(x.name.startswith('Porta') for x in parts),3)
        self.assertFalse(door_interferences(parts))

    def test_reports_first_three_pairs_then_total_remaining(self):
        parts=[Part(f"Porta {i}",(0,0,0),(400,18,560),COLOR) for i in range(1,11)]
        self.assertEqual(len(door_interferences(parts)),45)
        m=door_interference_message(parts)
        self.assertEqual(m.count("• "),3)
        self.assertIn('Mais 42 par(es)',m)

    def test_no_change_to_exact_coordinate_values(self):
        parts=door_pair()
        before=[(p.name,p.xyz,p.size,p.shape) for p in parts]
        self.assertTrue(door_interferences(parts))
        self.assertEqual([(p.name,p.xyz,p.size,p.shape) for p in parts],before)


class DoorExportGuard(unittest.TestCase):
    def test_guard_runs_before_any_export_picker_even_after_confirmation(self):
        for fmt in ("SKP moderno","STL","DXF 3D","CSV peças","Pacote completo"):
            with self.subTest(fmt=fmt),patch('app.filedialog.askdirectory') as choose,patch('app.write_new_file') as write:
                app=fake_export(door_pair())
                app.confirm.get.return_value=True
                app.format.get.return_value=fmt
                App.export(app)
                choose.assert_not_called()
                write.assert_not_called()
                [m]=app.error.call_args.args
                self.assertIn('Exportação bloqueada',m)
                self.assertIn('Porta frente 1 × Porta retorno direito 2: 8 × 5 × 560 mm',m)

    def test_collision_also_blocks_measured_review_export_without_override(self):
        with patch('app.filedialog.askdirectory') as choose,patch('app.messagebox.askyesno') as ask:
            app=fake_export(door_pair(mirror=True),review=True)
            app.format.get.return_value='PDF vistas'
            App.export(app)
            choose.assert_not_called()
            ask.assert_not_called()
            self.assertIn('projeto editável (.json)',app.error.call_args.args[0])

    @unittest.skipUnless(importlib.util.find_spec("openskp"),"OpenSKP required to reopen the result")
    def test_same_baseline_plus_mirror_accepts_three_noninterfering_exports(self):
        from openskp import SkpFile
        for x,z in ((82,0),(79,0),(90,561)):
            for mirror in (False,True):
                with self.subTest(x=x,z=z,mirror=mirror),TemporaryDirectory() as directory:
                    app=fake_export(door_pair(x,z,mirror))
                    app.format.get.return_value='SKP moderno'
                    app.confirm.get.return_value=True
                    with patch('app.filedialog.askdirectory',return_value=directory) as choose,patch('app.messagebox.showinfo'):
                        App.export(app)
                    app.error.assert_not_called()
                    choose.assert_called_once()
                    [f]=Path(directory).glob('*.skp')
                    content=SkpFile.open(f).parse()
                    self.assertEqual(len(content.root.instances),2)

    def test_reopen_project_shows_note_and_json_remains_editable(self):
        app=fake_export(door_pair(),review=True)
        app.clear_project_reference=Mock()
        app.clear_questions=Mock()
        app.render=Mock()
        app.note=Mock()
        app.show_cabinet=Mock()
        app.analysis_revision=0
        data=positioned(door_pair())
        data['review_only']=True
        data['warnings']=['Nota pré-existente de revisão.']
        with TemporaryDirectory() as root:
            inp,out=Path(root)/"in.json",Path(root)/"out.json"
            inp.write_text(json.dumps(data),encoding='utf8')
            with patch('app.filedialog.askopenfilename',return_value=inp):
                App.open_project(app)
            app.error.assert_not_called()
            self.assertIn('sobreposição de portas',app.status.set.call_args.args[0])
            self.assertIn('Nota pré-existente',app.note.call_args.args[0])
            self.assertIn('8 × 5 × 560 mm',app.note.call_args.args[0])
            with patch('app.filedialog.asksaveasfilename',return_value=out):
                App.save_project(app)
            saved=json.loads(out.read_text())
            self.assertEqual(len(saved['pieces']),2)
            self.assertIs(saved['review_only'],True)
            self.assertTrue(door_interferences(parse_geometry(saved)[1]))
            self.assertEqual(app.status.set.call_args.args[0],'Projeto salvo')

    @unittest.skipUnless(os.name=='nt',"Windowed acceptance runs on Windows")
    def test_windows_real_tk_window_opens_with_warning_then_blocks_export(self):
        a=App()
        self.addCleanup(a.destroy)
        with TemporaryDirectory() as directory:
            source=Path(directory)/'portas.json'
            source.write_text(json.dumps(positioned(door_pair())),encoding='utf8')
            with patch('app.filedialog.askopenfilename',return_value=source):
                a.open_project()
            a.update_idletasks()
            self.assertIn('sobreposição de portas',a.status.get())
            self.assertIn('8 × 5 × 560 mm',a.notes.get('1.0','end'))
            a.confirm.set(True)
            a.format.set('SKP moderno')
            with patch('app.filedialog.askdirectory') as choose,patch('app.messagebox.showerror') as error:
                a.export()
            choose.assert_not_called()
            error.assert_called_once()
            self.assertIn('Exportação bloqueada',error.call_args.args[1])
