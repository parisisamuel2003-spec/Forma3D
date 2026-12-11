"""The dimension is evidence for a notch, not an assembly decision."""
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

import fitz

import imperial_material_list as inventory
from native_rabbet_detail import extract
from test_imperial_material_list import table
from test_rabbeted_inventory import DRAWER


def example(scale=1, *, mirrored=False, depth='1/4"', missing_arrow=False, number='3',
            square_mark=False, stock_inches=.5, recess_inches=.25, run_inches=.5, run_label='1/2"',
            portuguese=False, floor_mismatch=False):
    doc=fitz.open()
    page=doc.new_page()
    def coords(x,y):
        return (236+scale*(220-x if mirrored else x),64+scale*y)
    heading_x=coords(120,0)[0]-60
    page.insert_text((heading_x,42), 'Lateral da gaveta' if portuguese else 'Drawer Side')
    page.insert_text((heading_x,52), '(Vista superior)' if portuguese else '(Top View)',fontsize=8)
    def outline(points):
        page.draw_polyline([coords(*p) for p in points],closePath=True,fill=(.95,.82,.55))
    bottom=72*stock_inches
    inner=bottom-72*recess_inches
    edge=220-72*run_inches
    outline([(-240,0),(220,0),(220,inner),(edge,inner),(edge,bottom),(-240,bottom)])
    x,y=coords(120,15)
    page.insert_text((x,y),number,fontsize=7)
    x,y=coords((edge+220)/2,bottom+9)
    page.insert_text((x-fitz.get_text_length(run_label,fontsize=8)/2,y),run_label,fontsize=8)
    x,y=coords(224,(inner+bottom)/2+1)
    page.insert_text((x-16 if mirrored else x,y),depth,fontsize=8)
    for i,tri in enumerate((
           [(edge,bottom+6),(edge+5,bottom+4.5),(edge+5,bottom+7.5)],
           [(220,bottom+6),(215,bottom+4.5),(215,bottom+7.5)],
           [(225,inner),(223.5,inner-5),(226.5,inner-5)],
           [(225,bottom),(223.5,bottom+5),(226.5,bottom+5)])):
        if i==3 and missing_arrow:
            continue
        if i==3 and square_mark:
            tri=[(223.5,bottom),(226.5,bottom),(226.5,bottom+5),(223.5,bottom+5)]
        outline(tri)
    rows=list(DRAWER)
    if floor_mismatch:
        rows[3]=(rows[3][0],'1/4" x 15" x 22"')
    table(page,'Drawer',rows,x=50,y=210,column_gap=140)
    return doc


class NativeRabbetDetail(TestCase):
    def test_positive_right_and_mirror_and_scale(self):
        dims=[(.5,.25,.5,'1/4"','1/2"'),(.75,.375,.625,'3/8"','5/8"'),
              (.625,.1875,.75,'3/16"','3/4"')]
        for t,g,r,gtext,rtext in dims:
            for scale in (.75,1,1.2):
                for mirror in (False,True):
                    with self.subTest(scale=scale,mirror=mirror,stock=t),example(
                         scale,mirrored=mirror,stock_inches=t,recess_inches=g,
                         run_inches=r,depth=gtext,run_label=rtext) as d:
                        result=extract(d[0],list(inventory._lines(d[0])),side_number=3,
                                       side_thickness_mm=t*25.4,end_thickness_mm=r*25.4)
                        self.assertIsNotNone(result)
                        self.assertAlmostEqual(result['depth_mm'],g*25.4)
                        self.assertAlmostEqual(result['run_mm'],r*25.4)

    def test_bad_evidence_leaves_manual_route_available(self):
        for kwargs in ({'depth':'1/2"'},{'missing_arrow':True},{'number':'4'},{'depth':'6.35'},
                       {'square_mark':True},{'floor_mismatch':True}):
            with self.subTest(kwargs=kwargs),example(**kwargs) as d:
                entry,=inventory.entries(d)
                self.assertIn('rabbet_drawer_stock',entry)
                self.assertNotIn('rabbet_drawer_detail',entry)
                self.assertIsNone(entry['draft'])

    def test_portuguese_title_and_metric_detail_with_explicit_units(self):
        with example(scale=1.2,portuguese=True,depth='6,35 mm',run_label='12,7 mm') as d:
            entry,=inventory.entries(d)
            self.assertEqual(entry['rabbet_drawer_detail']['depth_mm'],6.35)

    def test_verified_detail_does_not_create_geometry(self):
        with example() as d:
            entry,=inventory.entries(d)
            self.assertEqual(entry['rabbet_drawer_detail']['page'],1)
            self.assertIn('6,35 mm',entry['note'])
            self.assertIsNone(entry['draft'])
            self.assertIs(entry['cut_list_unpositioned']['technical_export_allowed'],False)
            from underlaid_drawer_review import draft_from_stock
            with self.assertRaises(ValueError):
                draft_from_stock(entry['rabbet_drawer_stock'],'6,35',detail=entry['rabbet_drawer_detail'])
            result=draft_from_stock(entry['rabbet_drawer_stock'],'6,35',topology_confirmed=True,
                                    detail=entry['rabbet_drawer_detail'])
            trace=result['model']['drawer_trace']
            self.assertEqual((trace['depth_origin'],trace['page'],trace['side_number']),
                             ('confirmed_pdf_detail',1,3))
            from app import App
            from engine import parse_geometry
            spec,parts,_,_=parse_geometry(result['model'])
            s=SimpleNamespace(ai_session={},preview_meta=None,visual_draft=result,
                              spec=spec,parts=parts,status=Mock())
            with TemporaryDirectory() as temp:
                dest=Path(temp)/'gaveta.json'
                with patch('app.filedialog.asksaveasfilename',return_value=str(dest)):
                    App.save_project(s)
                saved=json.loads(dest.read_text(encoding='utf8'))
            self.assertTrue(saved['review_only'])
            self.assertEqual(saved['drawer_trace'],trace)
            result=draft_from_stock(entry['rabbet_drawer_stock'],'6,35',topology_confirmed=True,
                                    detail=dict(entry['rabbet_drawer_detail'],depth_mm=5))
            self.assertEqual(result['model']['drawer_trace']['depth_origin'],'user_confirmation')

    def test_prefilled_dimension_still_requires_explicit_confirmation(self):
        import app
        class Variable:
            def __init__(self,value=''):
                self.value=value
            def get(self):
                return self.value
        class Dialog:
            def __init__(self,parent,**_):
                self.body(None)
                if self.validate():
                    raise AssertionError("prefill must never confirm an assembly")
                self.confirmed.value=True
                if self.validate():
                    self.apply()
                else:
                    self.result=None
        with (patch('app.simpledialog.Dialog',Dialog),
              patch('app.tk.StringVar',Variable),patch('app.tk.BooleanVar',Variable),
              patch('app.ttk.Label'),patch('app.ttk.Checkbutton'),patch('app.ttk.Entry'),
              patch('app.messagebox.showerror')):
            self.assertEqual(app.ask_rabbeted_drawer(None,{'depth_mm':6.35,'page':2}),('6,35',''))
            self.assertIsNone(app.ask_rabbeted_drawer(None))

    @skipUnless(os.getenv('FORMA3D_QA_SIMPLE_DRESSER'), 'requires original public PDF')
    def test_original_pdf_routes_detail_without_cloud(self):
        import hashlib
        import vision
        path=Path(os.environ['FORMA3D_QA_SIMPLE_DRESSER'])
        original=path.read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(),'e6dcd3e22eaf8a0ba4d8f6fc0830199ee3e57c7b2e6c56aa9c1e4cc3e79812d1')
        with patch('vision._chat',side_effect=AssertionError('No AI call')),patch('vision._light_panel_read',side_effect=AssertionError('No AI call')):
            im,text,_=vision.load_reference(path)
            model=vision.analyze(im,text,'')
        entry,=model['pdf_caption_items']
        self.assertEqual(entry['rabbet_drawer_detail']['depth_mm'],6.35)
        self.assertEqual(entry['rabbet_drawer_detail']['page'],2)
        self.assertIsNone(entry['draft'])
        self.assertEqual(path.read_bytes(),original)
