"""Safe per-file publishing for CAD exports, even on an existing filename."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil

def free_stem(folder, stem, suffixes):
    """Use one suffix for all files in a model or package."""
    suffixes=tuple(suffixes)
    for i in range(1,10000):
        candidate=stem if i==1 else f'{stem}_{i:02d}'
        if all(not os.path.lexists(folder/(candidate+suffix)) for suffix in suffixes):
            return candidate
    raise FileExistsError('Já existem muitas exportações com esse nome. Escolha outra pasta.')

def write_new_file(target, writer):
    """Do not ask an exporter to open the user-facing path in write mode."""
    target=Path(target)
    with TemporaryDirectory(prefix='.forma3d-',dir=target.parent) as temp:
        staged=Path(temp)/target.name
        writer(staged)
        if not staged.is_file() or not staged.stat().st_size:
            raise OSError('O exportador não gerou um arquivo válido.')
        if os.name=='nt':
            # Windows rename never replaces a destination. Same filesystem, no partial output.
            os.rename(staged,target)
            return
        try:
            os.link(staged,target)
        except FileExistsError:
            raise
        except OSError:
            # Some removable or network volumes cannot link. Exclusive create still
            # guarantees that an existing project never gets opened for writing.
            with staged.open('rb') as source:
                output=target.open('xb')
                try:
                    with output: shutil.copyfileobj(source,output)
                except BaseException:
                    target.unlink(missing_ok=True)
                    raise
