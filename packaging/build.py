"""Build the Windows x64 reader ZIP from tracked code and official CPython."""
import hashlib
import io
from pathlib import Path
import urllib.request
import zipfile
import subprocess

ROOT = Path(__file__).resolve().parents[1]
RELEASE = 'Koto-1.18'
DEST = ROOT / 'dist'
PYTHON = 'https://www.python.org/ftp/python/3.13.13/python-3.13.13-embed-amd64.zip'
SHA256 = '8766a8775746235e23cf5aee5027ab1060bb981d93110577adcf3508aa0cbd55'


def build():
    DEST.mkdir(exist_ok=True)
    target = DEST / 'Koto-1.18-Windows-x64.zip'
    with urllib.request.urlopen(PYTHON, timeout=90) as src:
        embed = src.read()
    if hashlib.sha256(embed).hexdigest() != SHA256:
        raise ValueError('Embedded Python checksum mismatch')
    files = {
        'packaging/Koto.cmd': 'Koto.cmd',
        'packaging/setup.py': 'setup.py',
        'packaging/wheels.json': 'wheels.json',
        'packaging/使用说明.txt': '使用说明.txt',
        'outputs/日语阅读使用说明.txt': '日语阅读使用说明.txt',
        'outputs/Koto/KotoStream.pyw': 'outputs/Koto/KotoStream.pyw',
        'work/binread.py': 'work/binread.py',
        'work/small.py': 'work/small.py',
        'work/model-files.json': 'work/model-files.json',
    }
    modules = subprocess.check_output(['git', 'ls-files', '-z', 'outputs/Koto/*.py'], cwd=ROOT)
    for name in modules.decode().strip('\0').split('\0'):
        if Path(name).parent == Path('outputs/Koto'):
            files[name] = name
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        def write(name, data):
            info = zipfile.ZipInfo(RELEASE + '/' + name)
            info.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(info, data)
        with zipfile.ZipFile(io.BytesIO(embed)) as runtime:
            for name in runtime.namelist():
                write('runtime/' + name, runtime.read(name))
        for src, dst in files.items():
            data = (ROOT / src).read_bytes().replace(b'\r\n', b'\n')
            if dst.endswith('.cmd'):
                data = data.replace(b'\n', b'\r\n')
            write(dst, data)
    with target.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    (DEST / 'SHA256SUMS.txt').write_text(f'{digest}  {target.name}\n', encoding='ascii')
    print(target, digest)


if __name__ == '__main__':
    build()
