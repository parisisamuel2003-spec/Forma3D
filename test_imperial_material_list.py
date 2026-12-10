"""Safety and scope checks for native imperial material tables."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import fitz

import imperial_material_list as inventory
import vision


def table(page, group, rows, *, x=80, y=95, shifted_header=0, column_gap=125):
    left=x
    right=x+column_gap
    page.insert_text((left,y),"MATERIAL LIST",fontsize=12)
    page.insert_text((left,y+23),group,fontsize=10)
    page.insert_text((right+shifted_header,y+23),"T x W x L",fontsize=10)
    for i,(label,cuts) in enumerate(rows):
        line=y+37+i*15
        if label:
            page.insert_text((left,line),label,fontsize=10)
        if cuts:
            page.insert_text((right,line),cuts,fontsize=10)


BOX=[('1 Left and right sides (2)','1/2" x 6" x 20 1/2"'),
     ('2 Shelf (1)','1/2" x 5 1/4" x 16"'),
     ('3 Base (1)','1/2" x 6" x 16"')]
DOOR=[('1 Single front (1)','3/4" x 18" x 19 3/4"'),
      ('2 Trim board (2)','1/4" x 1 1/2" x 20 1/4"')]


class ImperialMaterialList(unittest.TestCase):
    def test_fraction_with_no_boundary_is_not_treated_as_mixed(self):
        self.assertIsNone(inventory._dimensions('3/4" x 5" x 233/4"'))
        self.assertEqual(inventory._dimensions('3/4" x 5" x 23 3/4"'),[19.05,127,603.25])

    def test_small_raised_numerator_is_a_measured_boundary(self):
        def sp(s,size,y):
            return dict(text=s,size=size,origin=(0,y))
        spans=[sp('3/4" x 5" x 32',10,300),sp('7',5,297),sp('⁄',10,300),sp('8',5,300),sp('"',10,300)]
        txt=inventory._text(spans,10,300)
        self.assertEqual(txt,'3/4" x 5" x 32 7/8"')
        self.assertEqual(inventory._dimensions(txt),[19.05,127,835.025])
        spans[1]['origin']=(0,300)
        self.assertIsNone(inventory._dimensions(inventory._text(spans,10,300)))

    def test_separate_groups_can_restart_at_one_with_variant_dimensions(self):
        with fitz.open() as doc:
            table(doc.new_page(),"Door",DOOR,x=110,y=240)
            p=doc.new_page()
            table(p,"Carcass",BOX,x=55,y=300)
            p.insert_text((60,95),"This uses an adjustable shelf.")
            p=doc.new_page()
            p.insert_text((20,30),'Supply guide; 2 pieces of 2" x 3" x 4".')
            out=inventory.inspect(doc)
        self.assertEqual(out['unread_pages'],[])
        self.assertEqual([t['group'] for t in out['tables']],['Door','Carcass'])
        self.assertEqual([t['page'] for t in out['tables']],[1,2])
        self.assertEqual(out['tables'][0]['rows'][0]['twl_mm'],[19.05,457.2,501.65])
        self.assertEqual(out['tables'][1]['rows'][1]['twl_mm'],[12.7,133.35,406.4])
        self.assertTrue(out['adjustable_shelf'])
        self.assertIs(out['technical_export_allowed'],False)

    def test_no_table_promoted_when_last_row_is_invalid(self):
        for last in (('3 Base (1)','1/2" x 6" x 406 mm'),
                     ('3 Base (1)','1/2" x 6" x 16'),
                     ('3 Base (1)','1/2" x 6" x 161/2"'),
                     ('3 Base (1)',None),
                     (None,'1/2" x 6" x 16"'),
                     ('5 Base (1)','1/2" x 6" x 16"'),
                     ('3 Shelf (1)','1/2" x 6" x 16"')):
            with self.subTest(last=last),fitz.open() as doc:
                table(doc.new_page(),"Cabinet",BOX[:2]+[last])
                result=inventory.inspect(doc)
                self.assertEqual(result['unread_pages'],[1])
                self.assertEqual(result['tables'],[])
                item,=inventory.entries(doc)
                self.assertIsNone(item['draft'])
                self.assertIn('Nenhum SKP',item['note'])

    def test_continuation_checks_page_and_scope_and_separates_hardware(self):
        previous=BOX+[('4 Hinges (2)','1 1/16" x 23 3/4" Piano')]
        continued=[('5 Lower rail (1)','1/2" x 6" x 16"'),
                   ('6 Bottom strip (1)','1/4" x 2" x 16"')]
        with fitz.open() as doc:
            table(doc.new_page(),"Cabinet",previous)
            table(doc.new_page(),"Cabinet",continued)
            out=inventory.inspect(doc)
            self.assertEqual(out['unread_pages'],[])
            self.assertEqual([4,6],[t['last_number'] for t in out['tables']])
            self.assertFalse(out['tables'][0]['continued'])
            self.assertTrue(out['tables'][1]['continued'])
            self.assertEqual(out['tables'][0]['hardware'],[
                {'number':4,'name':'Hinges','quantity':2}])
            self.assertEqual(len(out['tables'][0]['rows']),3)
        for group, gap in (("Door",False),("Cabinet",True)):
            with self.subTest(group=group,gap=gap),fitz.open() as doc:
                table(doc.new_page(),"Cabinet",previous)
                if gap:
                    doc.new_page().insert_text((70,45),"A detached table is not a continuation.")
                table(doc.new_page(),group,continued)
                out=inventory.inspect(doc)
                self.assertEqual(len(out['tables']),1)
                self.assertEqual(out['unread_pages'],[3 if gap else 2])

    def test_unrelated_prose_or_headers_do_not_activate(self):
        with fitz.open() as doc:
            page=doc.new_page()
            page.insert_text((85,45),'Tools and materials')
            page.insert_text((110,70),'MATERIAL LIST')
            page.insert_text((110,90),'1 drill (1) 200 mm')
            page.insert_text((110,120),'T x W x L x QTY')
            self.assertIsNone(inventory.inspect(doc))
            self.assertEqual(inventory.entries(doc),[])

    def test_adjustable_feet_and_drawer_slides_are_separate_from_continued_board_counts(self):
        first=[('1 Top (1)','3/4" x 16" x 23"'),
               ('2 Sides (2)','3/4" x 15" x 21"'),
               ('3 Adjustable Cabinet Legs (4)','2" dia. x 6"')]
        second=[('4 Drawer Faces (3)','3/4" x 7" x 23"'),
                ('5 Drawer Fronts and Backs (6)','1/2" x 6" x 21"'),
                ('6 Drawer Sides (6)','1/2" x 6" x 15"'),
                ('7 Drawer Bottoms (3)','1/4" x 15" x 22"'),
                ('8 Pulls (3)','96mm reference'),
                ('9 Drawer Slides (3)','16" reference')]
        with fitz.open() as doc:
            table(doc.new_page(),"Cabinet",first,x=75,y=110,column_gap=175)
            table(doc.new_page(),"Cabinet",second,x=90,y=180,column_gap=160)
            entry,=inventory.entries(doc)
        data=entry["cut_list_unpositioned"]
        self.assertFalse(data["unread_pages"])
        self.assertTrue(data["tables"][1]["continued"])
        self.assertEqual([len(t["rows"]) for t in data["tables"]],[2,4])
        self.assertEqual([[h["quantity"] for h in t["hardware"]] for t in data["tables"]],[[4],[3,3]])
        self.assertEqual(entry["status"],"21 peças listadas • posições pendentes")
        self.assertIn("frente decorativa da caixa",entry["note"])
        self.assertIn("posição do fundo em um corte",entry["note"])
        self.assertIsNone(entry["draft"])
        self.assertFalse(data["technical_export_allowed"])

    def test_wood_parts_with_similar_names_are_not_reclassified_as_hardware(self):
        for name in ("Drawer Slide Supports","Cabinet Legs"):
            with self.subTest(name=name),fitz.open() as doc:
                table(doc.new_page(),"Cabinet",BOX+[('4 '+name+' (4)','1/2" x 5" x 20"')])
                table(doc.new_page(),"Drawer",DOOR+[('3 '+name+' (4)','2" dia. x 6"')])
                out=inventory.inspect(doc)
                self.assertEqual(out['unread_pages'],[2])
                self.assertEqual([r['name'] for r in out["tables"][0]["rows"]][-1],name)
                self.assertEqual(out['tables'][0]['hardware'],[])


class InventoryIntegration(unittest.TestCase):
    def assert_blocked_at_ui(self,entry):
        from app import App
        s=SimpleNamespace(analysis_revision=2,busy=False,error=Mock(),clear_questions=Mock(),
            show_detail_actions=Mock(),questions_panel=None,details_actions=None,status=Mock(),
            note=Mock(),ai_btn=Mock(),progress_finish=Mock(),reference_focus=Mock(),
            confirm=Mock(),render=Mock())
        s.clear_model=lambda: App.clear_model(s)
        buttons={}
        menu=Mock()
        menu.current.return_value=0

        def button(*args,**kwargs):
            b=Mock(**{"invoke.side_effect":kwargs["command"]})
            buttons[kwargs["text"]]=b
            return b

        with (patch("app.ttk.Label"),patch("app.ttk.Combobox",return_value=menu),
              patch("app.ttk.Button",side_effect=button),patch("app.filedialog.askdirectory") as choose):
            App.show_pdf_caption_items(s,[entry],s.analysis_revision)
            save,=[b for n,b in buttons.items() if n.startswith("Salvar")]
            save.state.assert_called_with(["disabled"])
            save.invoke()
            self.assertEqual(s.parts,[])
            App.export(s)
            choose.assert_not_called()
            s.error.assert_called_once()

    def test_pilot_and_default_recognize_the_cut_list_offline_without_any_model(self):
        with TemporaryDirectory() as root,fitz.open() as doc:
            table(doc.new_page(),"Carcass",BOX)
            table(doc.new_page(),"Door",DOOR)
            p=Path(root)/"cabinet-test.pdf"
            doc.save(p)
            im,text,_=vision.load_reference(p)
        for flag in ("0","1"):
            with self.subTest(light=flag),patch.dict(os.environ,{"FORMA3D_LIGHT_PANEL":flag}),patch.object(
                    vision,"_chat",side_effect=AssertionError("no chat")),patch.object(
                    vision,"_light_panel_read",side_effect=AssertionError("no light chat")):
                result=vision.analyze(im,text,"")
                self.assertEqual(result["pieces"],[])
                entry,=result["pdf_caption_items"]
                self.assertEqual(entry['status'],"7 peças listadas • posições pendentes")
                self.assert_blocked_at_ui(entry)

    @unittest.skipUnless(os.environ.get("FORMA3D_QA_IMPERIAL_PDF") and
                         os.environ.get("FORMA3D_QA_IMPERIAL_GOLD"),"requires PDF and independent checklist")
    def test_public_original_matches_independent_row_checklist(self):
        from hashlib import sha256
        src=Path(os.environ['FORMA3D_QA_IMPERIAL_PDF'])
        gold=json.loads(Path(os.environ['FORMA3D_QA_IMPERIAL_GOLD']).read_text())
        self.assertEqual(sha256(src.read_bytes()).hexdigest(),gold['source_sha256'])
        im,text,_=vision.load_reference(src)
        with patch("vision._chat",side_effect=AssertionError("no Qwen needed")):
            result=vision.analyze(im,text,"")
        entry,=result["pdf_caption_items"]
        data=entry["cut_list_unpositioned"]
        rows=[[t['page'],t['group'],r['number'],r['name'],r['quantity'],r['twl_mm']]
              for t in data['tables'] for r in t['rows']]
        self.assertEqual(rows,gold["rows"])
        self.assertEqual(sum(r[4] for r in rows),gold["count"])
        self.assertEqual(data["unread_pages"],[])
        self.assertIn("altura escolhida",entry["note"])
        self.assert_blocked_at_ui(entry)


if __name__=="__main__":
    unittest.main()
