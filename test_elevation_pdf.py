"""Controle digital: não substitui fotos reais nem verifica SKP."""
import json, re, tempfile, time
import sys
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import pymupdf as f
FIXTURES = Path(__file__).resolve().parent

from vision import load_reference, analyze, offline_ocr
def render(i,svg,root):
    el=ET.fromstring(svg)
    with f.open() as d:
        p=d.new_page(width=940,height=560)
        p.insert_text((42,24),i+" - Painel retangular",fontsize=15)
        for e in el.iter():
            t=e.tag.rsplit('}',1)[-1]
            a=e.attrib
            if t=='line':
                x,y,u,v=(float(a[k]) for k in ('x1','y1','x2','y2'))
                p.draw_line((x,y),(u,v),width=1)
                if 'marker-start' in a:
                    for xx,yy in ((x,y),(u,v)):
                        p.draw_line((xx-4,yy+4),(xx+4,yy-4),width=1)
            elif t=='rect':
                x,y,w,h=(float(a[k]) for k in ('x','y','width','height'))
                p.draw_rect((x,y,x+w,y+h),width=1.5)
            elif t=='text':
                s=e.text; z=15 if 'class' in a else 19
                l=f.get_text_length(s,fontsize=z)/2
                x,y=float(a['x']),float(a['y'])
                rotated='transform' in a
                p.insert_text((x if rotated else x-l,y+l if rotated else y),s,fontsize=z,rotate=90 if rotated else 0)
        pdf=root/(i+'.pdf'); png=root/(i+'.png')
        d.save(pdf); p.get_pixmap(matrix=f.Matrix(1.8,1.8),alpha=False).save(png)
        return pdf,png

import native_panel
import unittest
from engine import parse_geometry, skp
from openskp import SkpFile

class TestElevationPDF(unittest.TestCase):
    def case(self, key, transform=lambda x:x):
        html=(Path(__file__).parent/'test_fixtures/piloto_foto_cotada/pranchas.html').read_text(encoding='utf-8')
        svg=re.search(r'<section id="'+key+r'">.*?(<svg.*?</svg>)',html,re.S)[1]
        with tempfile.TemporaryDirectory() as folder:
            path,_=render(key,transform(svg),Path(folder))
            return load_reference(path)
    def compare(self,r,xyz):
        assert not r['questions'],r
        spec,parts,_,_=parse_geometry(r)
        self.assertEqual([tuple(p.size) for p in parts],[xyz])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'painel.skp'
            skp(spec,parts,path)
            parsed=SkpFile.open(path).parse()
            self.assertEqual(len(parsed.root.instances),1)
            component=next(iter(parsed.definitions.values()))
            points=[tuple(getattr(v,a)*25.4 for a in 'xyz') for v in component.vertices.values()]
            spans=tuple(round(max(k)-min(k),3) for k in zip(*points))
            self.assertEqual(spans,xyz)
    def test_complete_without_ocr_or_ai(self):
        im,txt,_=self.case('P01')
        self.assertIn('forma3d_native_panel',im.info)
        with patch('vision.offline_ocr',side_effect=AssertionError('OCR')),patch('vision._chat',side_effect=AssertionError('IA')):
            self.compare(analyze(im,txt,''),(1274,22,603))
    def test_only_missing_thickness_and_resume(self):
        im,txt,_=self.case('P02')
        ses={}
        with patch('vision.offline_ocr',side_effect=AssertionError('OCR')),patch('vision._chat',side_effect=AssertionError('IA')):
            p=analyze(im,txt,'',session=ses)
            self.assertEqual(p['questions'],['Qual é a espessura do painel, em mm?'])
            self.assertFalse(p['pieces'])
            self.compare(analyze(im,txt,p['questions'][0]+': 17 mm',session=ses),(983,17,481))
    def test_conflict_asks_width_without_guessing(self):
        im,txt,_=self.case('P03')
        with patch('vision.offline_ocr',side_effect=AssertionError('OCR')),patch('vision._chat',side_effect=AssertionError('IA')):
            p=analyze(im,txt,'')
            self.assertFalse(p['pieces'])
            self.assertEqual(len(p['questions']),1)
            for token in ('largura','1168','1186'):
                self.assertIn(token,p['questions'][0])
    def test_no_unit_or_missing_extension_does_not_use_shortcut(self):
        for transform in (lambda s:s.replace('Cotas em mm','Cotas sem unidade'),
                          lambda s:s.replace('<line x1="215" y1="144" x2="215" y2="78" />','')):
            with self.subTest(transform=transform):
                im,_,_=self.case('P01',transform)
                self.assertNotIn('forma3d_native_panel',im.info)

    def test_shared_centimeters_and_new_sizes(self):
        def cm(svg):
            for old,new in (('Cotas em mm','Cotas em cm'),('>1274<','>91,7<'),('>603<','>48,6<'),('>22<','>1,8<')):
                self.assertIn(old,svg)
                svg=svg.replace(old,new)
            return svg
        im,txt,_=self.case('P01',cm)
        with patch('vision.offline_ocr',side_effect=AssertionError('OCR')),patch('vision._chat',side_effect=AssertionError('IA')):
            self.compare(analyze(im,txt,''),(917,18,486))
