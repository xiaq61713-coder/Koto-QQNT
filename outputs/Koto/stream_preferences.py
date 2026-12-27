"""Reader preferences only. Sender hints stay in the encrypted IdentityBook."""
from dataclasses import dataclass,asdict
from pathlib import Path
import os,json,tempfile

FILE=Path(os.environ['LOCALAPPDATA'])/'KotoQQMirror'/'reader.json'
COLORS=(('晴空蓝','#CCEBFF','#6DC1FF'),('薄荷绿','#CFF3E1','#5CCC9B'),
        ('丁香紫','#E5DEFF','#B69AF6'),('蜜桃粉','#FFDDE6','#FA93AF'),
        ('杏仁黄','#FFEDC6','#EFB250'),('云雾灰','#DFE6EF','#9EAFC4'))
CHOICES=dict(size=range(13,23),width=range(50,86),radius=range(0,19),
             gap=(12,16,24),avatar=(20,10,3),color=range(len(COLORS)),
             animation=('system','on','off'),history=(50,100,150))

@dataclass(frozen=True)
class Preferences:
    size:int=15
    width:int=67
    radius:int=8
    gap:int=16
    avatar:int=20
    color:int=0
    animation:str='system'
    history:int=100
    dual:bool=False
    times:bool=True
    photos:bool=True
    qq_faces:bool=True
    compact:bool=False

def load():
    try:
        data=json.loads(FILE.read_text('utf-8-sig'))
        if not isinstance(data,dict):return Preferences()
        fields={}
        for k,default in asdict(Preferences()).items():
            value=data.get(k)
            if type(value) is type(default) and (k not in CHOICES or value in CHOICES[k]):
                fields[k]=value
        return Preferences(**fields)
    except (OSError,ValueError,RecursionError):
        return Preferences()

def save(prefs):
    FILE.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=FILE.parent,delete=False) as f:
            tmp=Path(f.name)
            json.dump(asdict(prefs),f,indent=2)
        tmp.replace(FILE)
    finally:
        if tmp:tmp.unlink(missing_ok=True)
