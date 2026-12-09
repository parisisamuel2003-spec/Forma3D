import unittest
from unittest.mock import patch
import fitz
from cabinet_shelf_position import read_position, _level


class ShelfPositionTests(unittest.TestCase):
    def test_geometry_identifies_shelf_edge_but_not_measure_value(self):
        r=fitz.Rect(0,0,110,250)
        rails=[(1,(10,100),(10,174))]
        vertical=[(22,134.2,136),(22,136,166.2),(22,166.2,168),(22,168,174)]
        horizontal=[(134.2,41,82),(136,41,82)]
        info=_level(None,r,rails,vertical,horizontal,18,18,740,410)
        self.assertIsNotNone(info)
        self.assertEqual(info[-1],True)
        self.assertIsNone(_level(None,r,rails,vertical,[(134.2,41,82)],18,18,740,410))
        self.assertIsNone(_level(None,r,rails,vertical,horizontal,18,18,740,450))

    def input(self):
        d=fitz.open()
        self.addCleanup(d.close)
        p=d.new_page(width=700,height=500)
        p.insert_text((30,30),'Fechamento inferior e prateleiras internas removíveis em MDF 18 mm')
        return p,{'corte a':fitz.Rect(0,0,240,242),'corte b':fitz.Rect(250,0,490,242)},{
                 'cut_views':['corte a'],'depth_mm':410,'thickness_mm':18}

    def test_sum_of_written_dimensions_sets_z_not_xy(self):
        p,views,shelf=self.input()
        a=(22,136,166.2,168,174,.1,True)
        b=(322,136,166.2,168,174,.1,False)
        with patch('cabinet_shelf_position.rails',return_value=[]),patch('cabinet_shelf_position._segments',return_value=([],[])),patch('cabinet_shelf_position._level',side_effect=[a,b]),patch('cabinet_shelf_position._digits',side_effect=[(302,(1,1,10,10)),(60,(1,1,10,10)),(302,(1,1,10,10))]):
            r=read_position(p,views,shelf,740,None,'m')
        self.assertEqual((r['z_mm'],r['top_mm']),(380,398))
        self.assertNotIn('x_mm',r)
        self.assertNotIn('y_mm',r)

    def test_disagreement_or_no_confirmed_unit_blocks_placement(self):
        p,views,shelf=self.input()
        a=(22,136,166.2,168,174,.1,True)
        b=(322,136,166.2,168,174,.1,False)
        self.assertIsNone(read_position(p,views,shelf,740,None,'cm'))
        with patch('cabinet_shelf_position.rails',return_value=[]),patch('cabinet_shelf_position._segments',return_value=([],[])),patch('cabinet_shelf_position._level',side_effect=[a,b]),patch('cabinet_shelf_position._digits',side_effect=[(302,(1,1,10,10)),(60,(1,1,10,10)),(305,(1,1,10,10))]):
            self.assertIsNone(read_position(p,views,shelf,740,None,'m'))
