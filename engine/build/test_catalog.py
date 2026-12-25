import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest
from catalog import engine_package


class PackageTest(unittest.TestCase):
    def test_package(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/'revisions.json').write_text('{}')
            for name in ['goldfish.exe', 'emulator.exe', 'goldfish']:
                with ZipFile(root/'source.zip', 'w') as src:
                    src.writestr('package/'+name,b'launcher')
                    src.writestr('package/lib64/support.dll',b'support')
                    src.writestr('NOTICE.txt',b'license')
                result=engine_package(root/'source.zip',root/'output.zip')
                self.assertEqual(result['sha256'],hashlib.sha256((root/'output.zip').read_bytes()).hexdigest())
                with ZipFile(root/'output.zip') as z:
                    self.assertEqual(z.read('emulator/emulator.exe'),b'launcher')
                    self.assertEqual(z.read('emulator/lib64/support.dll'),b'support')
                    self.assertEqual(z.read('emulator/provenance/NOTICE.txt'),b'license')
                    self.assertEqual(sum(i.file_size for i in z.infolist()), result['expanded'])

if __name__=='__main__':
    unittest.main()
