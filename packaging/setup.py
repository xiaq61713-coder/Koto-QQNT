"""One-time package setup, inside the extracted Koto folder. No QQ access."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import msvcrt
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'outputs/Koto'
WORK = ROOT / 'work'
CACHE = WORK / 'downloads'
PY = ROOT / 'runtime/python.exe'


def valid(path, item):
    if not path.is_file() or path.stat().st_size != item['size']:
        return False
    with path.open('rb') as f:
        if 'sha256' in item:
            return hashlib.file_digest(f, 'sha256').hexdigest() == item['sha256']
        if 'lfs' in item:
            return hashlib.file_digest(f, 'sha256').hexdigest() == item['lfs']['sha256']
        return hashlib.sha1(b'blob %d\0' % item['size'] + f.read()).hexdigest() == item['blobId']


def download(item):
    dest = CACHE / item['file']
    if valid(dest, item):
        return dest
    tmp = dest.with_suffix(dest.suffix + '.part')
    for attempt in range(4):
        try:
            print('下载', dest.name, flush=True)
            with urllib.request.urlopen(item['url'], timeout=90) as src, tmp.open('wb') as out:
                last = 0
                while chunk := src.read(512 * 1024):
                    out.write(chunk)
                    if out.tell() - last >= 16 * 1024**2:
                        last = out.tell()
                        print(dest.name, f'{100*last/item["size"]:.0f}%', flush=True)
                    if out.tell() > item['size']:
                        raise ValueError('Unexpected download size')
            if not valid(tmp, item):
                raise ValueError('Checksum mismatch')
            tmp.replace(dest)
            return dest
        except (OSError, ValueError) as e:
            print('下载或校验失败', dest.name, str(e)[:120], flush=True)
            if attempt == 3:
                raise
            time.sleep(attempt + 1)


def setup():
    wheels = json.loads((ROOT / 'wheels.json').read_text('utf8'))
    manifest = json.loads((WORK / 'model-files.json').read_text('utf8'))
    models = [dict(f, file=f['rfilename'], url='https://huggingface.co/{id}/resolve/{sha}/'.format(**manifest)
                   + f['rfilename']) for f in manifest['siblings']]
    CACHE.mkdir(parents=True, exist_ok=True)
    print('首次运行将从 PyPI 和 Hugging Face 下载约 535 MB 文件。可关闭窗口中断，重新启动继续。', flush=True)
    with ThreadPoolExecutor(3) as pool:
        files = list(pool.map(download, wheels + models))
    print('校验完成，正在解压依赖并准备本地翻译模型…', flush=True)
    for path in files[:len(wheels)]:
        with zipfile.ZipFile(path) as wheel:
            target = 'graphics' if path.name.startswith('windows_capture-') else 'lib'
            wheel.extractall(APP / target)
    (APP / 'model').mkdir(exist_ok=True)
    for path in files[len(wheels):]:
        shutil.copyfile(path, APP / 'model' / path.name)
    cmd = 'import runpy,sys;sys.path.insert(0,"work");runpy.run_path("work/small.py",run_name="__main__")'
    subprocess.run([str(PY), '-I', '-B', '-X', 'utf8', '-c', cmd], cwd=ROOT, check=True)
    (WORK / 'int8/model.bin').replace(APP / 'model/model.bin')
    if not (APP / 'graphics/windows_capture/windows_capture.pyd').is_file():
        raise RuntimeError('Missing Windows capture runtime')
    subprocess.run([str(PY), '-I', '-B', '-X', 'utf8', __file__, '--verify'], cwd=ROOT, check=True)
    (ROOT / 'ready-1.18').write_text('1.18\n', encoding='ascii')
    for path in files:
        try:
            path.unlink()
        except OSError:
            pass
    print('Koto 1.18 已就绪。', flush=True)


def verify():
    sys.path[:0] = [str(APP), str(APP / 'lib')]
    from stream_view import QApplication, Panel, Qt
    from stream_source import Msg
    from translate_local import LocalJA
    from types import SimpleNamespace
    app = QApplication([])
    text = '今天下午一起去图书馆看书吧。'
    translated = LocalJA().translate(text)
    if not translated or translated == text:
        raise RuntimeError('Local translation test failed')
    view = Panel(SimpleNamespace(load=lambda: None, toggle=lambda: None))
    view.setAttribute(Qt.WA_DontShowOnScreen)
    view.resize(520, 560)
    view.list.setrows((Msg('1', 'Test', translated, False),), True)
    view.show()
    app.processEvents()
    if view.grab().isNull():
        raise RuntimeError('Qt rendering test failed')
    view.close()
    print('本机翻译与窗口自检通过', translated, flush=True)


if __name__ == '__main__':
    os.chdir(ROOT)
    if '--verify' in sys.argv:
        verify()
    else:
        with (ROOT / 'setup.lock').open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            setup()
