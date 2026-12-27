from binread import *
import sys,pathlib,shutil
sys.path.insert(0,'outputs/Koto/lib')
import numpy as np
base=pathlib.Path('work/int8')
base.mkdir(exist_ok=True)
for f in pathlib.Path('outputs/Koto/model').iterdir():
 if f.name!='model.bin':shutil.copy2(f,base/f.name)
out=open(base/'model.bin','wb')
ver=num('I');sp=name();rev=num('I');count=num('I')
out.write(struct.pack('<I',ver)+text(sp)+struct.pack('<I',rev))
pos=out.tell()
out.write(struct.pack('<I',count))
def head(n,sh,t,b):
 out.write(text(n)+struct.pack('<B',len(sh))+b''.join(struct.pack('<I',i) for i in sh)+struct.pack('<BI',t,b))
extra=0
for i in range(count):
 n,sh,t,size=meta()
 if t==4 and len(sh)==2 and n.endswith('/weight'):
    head(n,sh,1,size//2)
    scale=[]
    for j in range(0,sh[0],128):
        dim=min(sh[0]-j,128)
        x=np.fromfile(file,dtype='<f2',count=dim*sh[1]).reshape(dim,-1).astype(np.float32)
        hi=np.amax(np.abs(x),axis=1);hi[hi==0]=127.
        sc=127./hi
        x*=sc[:,None]
        out.write(np.rint(x).astype(np.int8).tobytes())
        scale.append(sc)
    head(n+'_scale',(sh[0],),0,4*sh[0])
    out.write(np.concatenate(scale).astype('<f4').tobytes())
    extra+=1
 elif t==4:
    head(n,sh,0,2*size)
    out.write(np.fromfile(file,dtype='<f2',count=size//2).astype(np.float32).tobytes())
 else:
    head(n,sh,t,size)
    out.write(file.read(size))
out.write(file.read())
out.seek(pos);out.write(struct.pack('<I',count+extra));out.close();file.close()
import ctranslate2 as ct
m=ct.Translator(str(base),device='cpu',compute_type='int8',intra_threads=4)
import sentencepiece as s,json
v=json.load(open(base/'shared_vocabulary.json',encoding='utf8'))
zh=s.SentencePieceProcessor(model_file=str(base/'source.spm'));ja=s.SentencePieceProcessor(model_file=str(base/'target.spm'))
for example in ['今天晚上有空吗？','明天一起去吃饭吧。','我正在学习日语。','你在哪里？']:
 print(ja.decode(m.translate_batch([[v[i] for i in zh.encode(example)]+['</s>']],beam_size=3)[0].hypotheses[0]))
