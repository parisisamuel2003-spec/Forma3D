import tempfile
import unittest
from pathlib import Path

from export_files import free_stem, write_new_file

class SafeExport(unittest.TestCase):
    def test_exports_do_not_mix_existing_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'Modelo_faces.dxf').write_bytes(b'original')
            (root/'Modelo_02.skp').mkdir()
            self.assertEqual(free_stem(root,'Modelo',['.skp','_faces.dxf']),'Modelo_03')
            self.assertEqual((root/'Modelo_faces.dxf').read_bytes(),b'original')

    def test_existing_destination_is_preserved_even_if_collision_is_late(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            stem=free_stem(root,'Modelo',['.skp'])
            path=root/(stem+'.skp')
            path.write_bytes(b'existing model')
            with self.assertRaises(FileExistsError):
                write_new_file(path,lambda scratch:scratch.write_bytes(b'other model'))
            self.assertEqual(path.read_bytes(),b'existing model')
            self.assertEqual(list(root.iterdir()),[path])

    def test_writer_failure_leaves_no_partial_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); out=root/'Modelo.skp'
            def broken(staged):
                staged.write_bytes(b'partial')
                raise OSError('falha de teste')
            with self.assertRaisesRegex(OSError,'falha de teste'):
                write_new_file(out,broken)
            self.assertEqual(list(root.iterdir()),[])
            with self.assertRaises(OSError):
                write_new_file(out,lambda staged:staged.touch())
            self.assertFalse(out.exists())
            write_new_file(out,lambda staged:staged.write_bytes(b'valid'))
            self.assertEqual(out.read_bytes(),b'valid')
