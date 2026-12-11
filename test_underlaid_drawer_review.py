import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from openskp import SkpFile

from drawing import pdf
from engine import parse_geometry
from profile_geometry import signed_area
from underlaid_drawer_review import assemble, assemble_rabbeted, save, write_rabbeted_review

# Kreg / Woodshop Diaries, Workbench with Drawer, cut list p.3 and step 7
# on p.10. Independently specified full-width/full-depth bottom added below.
QA = dict(side=('3/4"','16"','4"'),ends=('3/4"','21 1/2"','4"'),
          floor=('1/4"','16"','23"'),box=('23"','16"','4"'),
          joints="ends_between_sides",floor_attachment="full_face_under")


class UnderlaidDrawerReview(unittest.TestCase):
    def test_full_envelope_and_contact_without_overlapping_interior(self):
        model=assemble(**QA)
        self.assertEqual(model["overall_mm"],[584.2,406.4,107.95])
        for a,b in itertools.combinations(model["pieces"],2):
            self.assertTrue(any(x+s<=y+1e-9 or y+t<=x+1e-9 for x,s,y,t in
                zip(a["origin_mm"],a["size_mm"],b["origin_mm"],b["size_mm"])))
        bottom=model["pieces"][-1]
        self.assertTrue(all(p["origin_mm"][2]==bottom["size_mm"][2]
                            for p in model["pieces"][:-1]))

    def test_mismatched_or_misplaced_parts_never_export(self):
        for change in (dict(floor=('1/4"','16"','22 7/8"')),
                       dict(box=('23"','16"','4 1/4"')),
                       dict(ends=('3/4"','23"','4"')),
                       dict(joints="ends_over_sides"),dict(floor_attachment="groove")):
            with TemporaryDirectory() as dest,self.subTest(change=change):
                with self.assertRaises(ValueError):
                    save(dest,**(QA|change))
                self.assertFalse(list(Path(dest).glob("*.skp")))

    def test_skp_five_separate_solids_and_their_positions(self):
        with TemporaryDirectory() as dest:
            f=save(dest,**QA)
            model=SkpFile.open(str(f)).parse()
        expected=[((0,0,6.35),(19.05,406.4,101.6)),
                  ((565.15,0,6.35),(19.05,406.4,101.6)),
                  ((19.05,0,6.35),(546.1,19.05,101.6)),
                  ((19.05,387.35,6.35),(546.1,19.05,101.6)),
                  ((0,0,0),(584.2,406.4,6.35))]
        self.assertEqual(len(model.root.instances),len(expected))
        self.assertEqual(len({i.ref_idx for i in model.root.instances}),5)
        for inst,(origin,size) in zip(model.root.instances,expected):
            self.assertEqual(tuple(round(n*25.4,5) for n in inst.matrix[9:12]),origin)
            part=model.definitions[inst.ref_idx]
            self.assertIn("NAO FABRICAR",part.name)
            self.assertEqual(len(part.faces),6)
            for axis,dim in zip("xyz",size):
                vals=[getattr(v,axis) for v in part.vertices.values()]
                self.assertAlmostEqual((max(vals)-min(vals))*25.4,dim,places=5)


# A nominal box with confirmations transcribed from the Simple Dresser drawing
# and its author's assembly article; not a whole dresser or a fabrication model.
RECESSED=dict(side=(12.7,152.4,401.6375),ends=(12.7,152.4,520.7),floor=(6.35,401.6375,533.4),
              box_width=533.4,rabbet=(6.35,12.7),
              topology="paired_inside_end_rabbets_full_height_and_flush_underlay")


class RabbetedDrawerReview(unittest.TestCase):
    def assert_pairwise_disjoint_material(self,model):
        pieces=model["pieces"]
        planes=[set(),set(),set()]
        for piece in pieces:
            origin,size=piece['origin_mm'],piece['size_mm']
            for k,(o,d) in enumerate(zip(origin,size)):
                planes[k].update((round(o,7),round(o+d,7)))
            for x,y in piece.get('profile',{}).get('points_mm',[]):
                planes[0].add(round(origin[0]+x,7))
                planes[1].add(round(origin[1]+y,7))
        def has(piece,coords):
            q=[x-o for x,o in zip(coords,piece['origin_mm'])]
            if not all(0<x<d for x,d in zip(q,piece['size_mm'])):
                return False
            profile=piece.get('profile',{}).get('points_mm')
            if not profile:
                return True
            a,b=q[:2]
            return sum((y<=b<Y or Y<=b<y) and a<(X-x)*(b-y)/(Y-y)+x
                       for (x,y),(X,Y) in zip(profile,profile[1:]+profile[:1]))%2==1
        def midpoints(values):
            n=sorted(values)
            return [(a+b)/2 for a,b in zip(n,n[1:])]
        for p in itertools.product(*(midpoints(values) for values in planes)):
            overlapping=[e['name'] for e in pieces if has(e,p)]
            self.assertLessEqual(len(overlapping),1,(p,overlapping))

    def test_box_with_measured_end_rabbets_not_overlapping_full_rectangles(self):
        out=assemble_rabbeted(**RECESSED)
        self.assertEqual(out['overall_mm'],[533.4,401.6375,158.75])
        self.assertTrue(out['review_only'])
        self.assertFalse(out['technical_export_allowed'])
        a,b,f,r,bottom=out['pieces']
        self.assertEqual((a['shape'],b['shape']),('profile','profile'))
        self.assertEqual((f['origin_mm'],r['origin_mm']),([6.35,0,6.35],[6.35,388.9375,6.35]))
        self.assertEqual(bottom['size_mm'],[533.4,401.6375,6.35])
        for p in (a,b):
            profile=p['profile']['points_mm']
            self.assertEqual(len(profile),8)
            self.assertAlmostEqual(signed_area(profile),12.7*401.6375-2*6.35*12.7)
        self.assertEqual({tuple(t) for t in b['profile']['points_mm']},
                         {(12.7-x,y) for x,y in a['profile']['points_mm']})
        self.assert_pairwise_disjoint_material(out)

    def test_two_real_decorative_offsets_remain_distinct_in_native_skp(self):
        face=dict(face=(19.05,192.0875,590.55),face_alignment="centered_against_box_front")
        for overhang,wall_z in ((6.35,12.7),(23.8125,30.1625)):
            with self.subTest(overhang=overhang),TemporaryDirectory() as folder:
                model=assemble_rabbeted(**RECESSED,**face,face_overhang=overhang)
                self.assertEqual(model['overall_mm'],[590.55,420.6875,192.0875])
                self.assertEqual(model['pieces'][0]['origin_mm'],[28.575,19.05,wall_z])
                self.assertEqual(model['pieces'][4]['origin_mm'],[28.575,19.05,overhang])
                self.assertFalse(model['technical_export_allowed'])
                self.assert_pairwise_disjoint_material(model)
                partfile=write_rabbeted_review(folder,model)
                parsed=SkpFile.open(str(partfile)).parse()
                self.assertEqual(len({i.ref_idx for i in parsed.root.instances}),6)
                for inst,expected in zip(parsed.root.instances,model['pieces']):
                    self.assertIn("REVISAO NAO FABRICAR",parsed.definitions[inst.ref_idx].name)
                    self.assertEqual([round(n*25.4,5) for n in inst.matrix[9:12]],expected['origin_mm'])
                    if expected['shape']=='profile':
                        self.assertEqual(len(parsed.definitions[inst.ref_idx].vertices),16)

    def test_rejects_grooved_floor_uncertain_topology_and_wrong_stock_or_offset(self):
        for changes in (dict(topology="grooved"),dict(box_width=540),dict(rabbet=(12.7,12.7)),
                        dict(rabbet=(6.35,11)),dict(floor=(6.35,400,533.4)),
                        dict(face=(19.05,192.0875,590.55)),
                        dict(face=(19.05,192.0875,590.55),face_alignment="centered_against_box_front",face_overhang=35)):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    assemble_rabbeted(**(RECESSED|changes))

    def test_review_pdf_never_reports_zero_thickness_and_preserves_review_notice(self):
        import fitz
        spec,parts,_,_=parse_geometry(assemble_rabbeted(**RECESSED))
        with TemporaryDirectory() as temp:
            target=Path(temp)/"gaveta.pdf"
            pdf(spec,parts,target,"Gaveta de revisão",review_only=True)
            with fitz.open(target) as doc:
                self.assertEqual(len(doc),1)
                text=doc[0].get_text()
        for label in ("Espessuras por peça","NÃO USAR PARA FABRICAÇÃO","Isométrica","Frontal",
                      "Lateral","Superior","Interna","Posterior"):
            self.assertIn(label,text)
        self.assertNotIn("Chapa 0 cm",text)
