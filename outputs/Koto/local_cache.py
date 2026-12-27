"""Bounded, per-Windows-user cache. Nothing is written before DPAPI protection."""
import ctypes as c
from ctypes import wintypes as w
import json,os,threading,time
from pathlib import Path
from collections import OrderedDict
from inbox import Entry

class Blob(c.Structure):
    _fields_=[('size',w.DWORD),('data',c.c_void_p)]
dp=c.WinDLL('crypt32',use_last_error=True)
kernel=c.WinDLL('kernel32',use_last_error=True)
kernel.LocalFree.argtypes=[c.c_void_p]
for fn in (dp.CryptProtectData,dp.CryptUnprotectData):
    fn.argtypes=[c.POINTER(Blob),c.c_void_p,c.c_void_p,c.c_void_p,c.c_void_p,w.DWORD,c.POINTER(Blob)]
    fn.restype=w.BOOL

def protect(data,decode=False):
    buf=c.create_string_buffer(data)
    src=Blob(len(data),c.addressof(buf));dst=Blob()
    fn=dp.CryptUnprotectData if decode else dp.CryptProtectData
    if not fn(c.byref(src),None,None,None,None,1,c.byref(dst)):raise c.WinError(c.get_last_error())
    try:return c.string_at(dst.data,dst.size)
    finally:kernel.LocalFree(dst.data)

class Cache:
    def __init__(self,path=None):
        self.path=path or Path(os.environ['LOCALAPPDATA'])/'KotoQQMirror'/'recent.dpapi'
        self.enabled=False;self.lock=threading.RLock()
        self.lists={};self.ja=OrderedDict();self.dirty=False;self.saved=0
        self.error=False;self.identity={}
    def enable(self,on):
        with self.lock:
            if not on:
                self.enabled=False;self.lists.clear();self.ja.clear();self.identity={};self.dirty=False
                try:
                    self.path.unlink(missing_ok=True)
                    self.path.with_suffix('.new').unlink(missing_ok=True)
                except OSError:self.error=True
                return
            if self.enabled:return
            self.enabled=True
            if not self.path.exists():return
            try:
                if self.path.stat().st_size>16000000:return
                data=json.loads(protect(self.path.read_bytes(),True))
                if data['version']!=1 or time.time()-data['stamp']>30*86400:return
                self.ja=OrderedDict(data['translations'][-2400:])
                self.lists=data['directories']
                self.identity=data.get('identity',{})
            except Exception:self.lists={};self.ja.clear()
    def get(self,src):
        if not self.enabled:return ''
        with self.lock:return self.ja.get(src,'')
    def put(self,src,ja):
        if not self.enabled or not ja or len(src)>600 or len(ja)>900:return
        with self.lock:
            if not self.enabled or self.ja.get(src)==ja:return
            self.ja[src]=ja
            if len(self.ja)>2400:self.ja.popitem(last=False)
            self.dirty=True
    def remember(self,key,folder,d):
        if not self.enabled or not key or not d.order:return
        with self.lock:
            if not self.enabled:return
            rows=[(e.title,'' if e.draft else e.preview[:300],e.clock,e.unread,e.muted,e.duplicate)
                  for e in (d.rows[t] for t in d.order[:3500])]
            progress=None
            if d.phase=='down' and not d.seeking and 0<len(d.collected)<=3500:
                progress=[time.time(),list(d.collected)]
            payload=[key,rows,d.complete and len(rows)==len(d.order),progress]
            previous=self.lists.get(folder)
            if progress and previous and len(previous)>3 and previous[3] and previous[3][1]==progress[1]:
                progress[0]=previous[3][0]
            if self.lists.get(folder)!=payload:
                self.lists[folder]=payload;self.dirty=True
    def seed(self,key,folder,d,page):
        if not self.enabled or not key:return False
        with self.lock:
            try:
                old,rows,complete,*extra=self.lists[folder]
                lookup={row[0]:row[1] for row in rows}
                overlap={c.entry.title for c in page.cells if c.entry.title in lookup}
                # After QQ itself restarts there is no stable account ID. Require
                # several matching titles AND matching, nontrivial previews.
                if old!=key:
                    common={c.entry.preview for c in page.cells if len(c.entry.preview)>=6 and
                            c.entry.preview==lookup.get(c.entry.title) and not c.entry.draft}
                    if len(overlap)<6 or len(common)<3:return False
                entries={t:Entry(t,p,tm,n,m,(t,),dup,False,True) for t,p,tm,n,m,dup in rows}
                d.rows=entries;d.order=list(entries)
                d.ambiguous={t for t,e in entries.items() if e.duplicate}
                progress=extra[0] if extra else None
                if (old==key and progress and not page.top() and time.time()-progress[0]<600
                        and len(overlap.intersection(progress[1][-14:]))>=3):
                    d.phase='down';d.collected=list(progress[1])
                elif complete:
                    d.complete=True
                    d.phase='idle' if page.top() else 'up'
                    d.next_run=time.monotonic()+60
                return True
            except (KeyError,TypeError,ValueError):return False
    def save_identity(self,identity):
        # The UI publishes immutable snapshots. Disk I/O stays on the cache worker.
        with self.lock:
            if self.enabled:
                self.identity=identity;self.dirty=True
    def flush(self,force=False):
        if not self.enabled or not self.dirty or (not force and time.monotonic()-self.saved<4):return
        with self.lock:
            if not self.enabled:return
            self.saved=time.monotonic()
            try:
                data=dict(version=1,stamp=time.time(),translations=list(self.ja.items()),directories=self.lists,
                          identity=self.identity)
                blob=protect(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode())
                self.path.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.path.with_suffix('.new')
                tmp.write_bytes(blob);tmp.replace(self.path)
                self.dirty=False;self.error=False
            except Exception:self.error=True
