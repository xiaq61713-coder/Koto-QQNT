import json,hashlib,urllib.request as req,os,time,concurrent.futures,shutil
from pathlib import Path
info=json.load(open('work/model-files.json', encoding='utf8'))
dest_check=Path('outputs/Koto/model')
dest_check.mkdir(parents=True,exist_ok=True)
if any(dest_check.iterdir()): raise SystemExit('Use an empty model directory.')
files={i['rfilename']:i for i in info['siblings']}
dest=Path('outputs/Koto/model')
def get(name):
 f=files[name]
 url='/'+info['id']+'/resolve/'+info['sha']+'/'+name
 tmp=Path('work')/(name+'.part')
 for attempt in range(4):
  try:
   base='https://huggingface.co'
   with req.urlopen(base+url,timeout=45) as r,open(tmp,'wb') as w:
    while data:=r.read(256*1024):w.write(data)
   assert tmp.stat().st_size==f['size'],tmp.stat().st_size
   if 'lfs' in f:assert hashlib.file_digest(open(tmp,'rb'),'sha256').hexdigest()==f['lfs']['sha256']
   else:assert hashlib.sha1(('blob %d\0'%f['size']).encode()+tmp.read_bytes()).hexdigest()==f['blobId']
   shutil.move(tmp,dest/name)
   print('verified',name,flush=True);return
  except Exception as e:print(name,attempt,str(e)[:100],flush=True)
 raise RuntimeError(name)
with concurrent.futures.ThreadPoolExecutor(6) as t:list(t.map(get,['model.bin','shared_vocabulary.json','source.spm','target.spm','config.json','README.md']))
