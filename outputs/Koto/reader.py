"""Read only the active conversation shown in each open QQ window, using UIA RawView."""
import ctypes as c
from ctypes import wintypes as w
import os, sys, re, time
from pathlib import Path
from dataclasses import dataclass, field
from collections import OrderedDict

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'lib'))
sys.coinit_flags=0
from comtypes.client import CreateObject, GetModule
import comtypes
it=GetModule('UIAutomationCore.dll')
u=c.WinDLL('user32')
kernel=c.WinDLL('kernel32')
u.GetForegroundWindow.restype=w.HWND
u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
kernel.OpenProcess.restype=w.HANDLE
kernel.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
kernel.CloseHandle.argtypes=[w.HANDLE]
for fn in [u.IsWindowVisible,u.IsIconic]:
    fn.argtypes=[w.HWND]
u.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
CB=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
def qq_windows():
    found=[]
    @CB
    def visit(h,_):
        if not u.IsWindowVisible(h) or u.IsIconic(h):return True
        buf=c.create_unicode_buffer(2048)
        u.GetClassNameW(h,buf,len(buf))
        if not buf.value.startswith('Chrome_WidgetWin'):return True
        pid=w.DWORD()
        u.GetWindowThreadProcessId(h,c.byref(pid))
        handle=kernel.OpenProcess(0x1000,False,pid.value)
        if not handle:return True
        try:
            size=w.DWORD(len(buf))
            if kernel.QueryFullProcessImageNameW(handle,0,buf,c.byref(size)) and os.path.basename(buf.value).lower()=='qq.exe':
                found.append(h)
        finally:kernel.CloseHandle(handle)
        return True
    u.EnumWindows(visit,0)
    return found

def children(node):
    arr=node.GetCachedChildren()
    return [arr.GetElement(i) for i in range(arr.Length)] if arr else []

def walk(node):
    yield node
    for k in children(node):yield from walk(k)

def name(el):return (el.CachedName or '').strip()
def joined(el):
    return ''.join(n.CachedName or '' for n in walk(el) if n.CachedControlType==50020).strip()
def rid(e):
    try:return tuple(e.GetCachedPropertyValue(30000))
    except Exception:return ()

@dataclass(frozen=True)
class Row:
    sender:str
    text:str
    side:str
    uid:tuple=()
    kind:str='text'
    @property
    def key(self):return (self.sender,self.text,self.kind)

def extract(main):
    box=main.CachedBoundingRectangle
    mid=(box.left+box.right)/2
    rows=[]
    for row in walk(main):
        ch=children(row)
        if len(ch)<2 or len(ch)>6 or ch[0].CachedControlType!=50026:continue
        avatar=ch[0]
        av=avatar.CachedBoundingRectangle
        width=av.right-av.left
        if width and (abs(width-(av.bottom-av.top))>4 or width>190 or width<18):continue
        if width and min(abs(av.left-box.left),abs(av.right-box.right))>(box.right-box.left)*.23:continue
        if not name(avatar) and not width:continue
        # Group chats have a separate sender line. Direct chats can omit this line.
        label=ch[1]
        direct=[name(n) for n in children(label) if n.CachedControlType==50020 and name(n)]
        has_label=len(ch)>=3 and bool(direct) and label.CachedControlType==50026 and ch[2].CachedControlType==50026
        if not has_label and (not width or not name(avatar)):continue
        body=ch[2] if has_label else label
        if body.CachedControlType not in (50026,50020,50006,50025):continue
        rect=body.CachedBoundingRectangle
        if width and rect.right>rect.left and not has_label:
            if rect.left<av.right-3 and rect.right>av.left+3:continue
        text=joined(body)
        if not text and not any(n.CachedControlType==50006 for n in walk(body)):continue
        side=('left' if av.left<mid else 'right') if width else '?'
        sender=direct[0] if has_label else name(avatar)
        rows.append(Row(sender,text,side,rid(row),'text' if text else 'image'))
    return rows

def find_area(el,path=()):
    if el.GetCachedPropertyValue(30101)=='main':
        return el,path
    for k in children(el):
        answer=find_area(k,path+(el,))
        if answer:return answer

class Reader:
    def __init__(self):
        self.api=CreateObject(it.CUIAutomation8,interface=it.IUIAutomation)
        self.raw=self.api.CreateCacheRequest()
        self.raw.TreeScope=7
        self.raw.TreeFilter=self.api.RawViewCondition
        for k in (30003,30001,30005,30101,30000):self.raw.AddProperty(k)
        self.targets={}
        self.retry={}
    def locate(self,h):
        root=self.api.ElementFromHandle(h).BuildUpdatedCache(self.raw)
        pair=find_area(root)
        if not pair:return
        main,path=pair
        header=None
        # QQ groups the header and message column under the same right-hand panel.
        for p in reversed(path[-3:]):
            ch=children(p)
            if not ch:continue
            b=ch[0].CachedBoundingRectangle
            mb=main.CachedBoundingRectangle
            if 10<b.bottom-b.top<240 and abs(b.bottom-mb.top)<10:
                header=ch[0];break
        return main,header,time.monotonic()
    def snapshot(self,h):
        target=self.targets.get(h)
        now=time.monotonic()
        if not target or now-target[2]>12:
            if now<self.retry.get(h,0):return
            target=self.locate(h)
            if not target:
                self.targets.pop(h,None)
                self.retry[h]=now+2
                return
            self.targets[h]=target
        main,header,_=target
        el=main.BuildUpdatedCache(self.raw)
        if el.GetCachedPropertyValue(30101)!='main':
            self.targets.pop(h,None)
            return
        title=''
        if header:
            view=header.BuildUpdatedCache(self.raw)
            title=next((name(o) for o in walk(view) if o.CachedControlType==50000 and name(o)), '') or joined(view)
            title=re.sub(r'\s*[（(]\d+[)）]\s*$','',title)
        key=(h,title or rid(el) or 'QQ')
        return key,extract(el)
    def scan(self):
        handles=qq_windows()
        for h in list(self.targets):
            if h not in handles:self.targets.pop(h,None)
        samples=[];errors=0
        for h in handles:
            try:
                shot=self.snapshot(h)
                if shot:samples.append(shot)
            except Exception:
                self.targets.pop(h,None);errors+=1
        return samples,len(handles),errors

@dataclass
class Diff:
    previous:list=field(default_factory=list)
    sides:dict=field(default_factory=dict)
    ready:bool=False
    def update(self,rows):
        for r in rows:
            if r.sender and r.side!='?':self.sides[r.sender]=r.side
        if not self.ready:
            self.previous=rows
            self.ready=True
            return []
        old=self.previous
        if not rows:return []
        self.previous=rows
        if not old:return rows
        # Match the longest suffix/prefix. Keep multiple identical messages distinct.
        before=[r.key for r in old]
        after=[r.key for r in rows]
        if before==after:
            if len(old)>1 and old[-1].uid and old[-1].uid!=rows[-1].uid:
                for i in range(len(rows)-2,-1,-1):
                    if old[-1].uid==rows[i].uid:return rows[i+1:]
            return []
        for k in range(min(len(old),len(rows)),0,-1):
            if before[-k:]==after[:k]:return rows[k:]
        # The list may grow upwards while loading history. Only emit after an existing tail.
        if old[-1].uid:
            for i in range(len(rows)-1,-1,-1):
                if rows[i].uid==old[-1].uid and rows[i].key==old[-1].key:return rows[i+1:]
        # No common anchor: scrolling, changing chat, or a complete rerender. Rebaseline.
        return []
    def incoming(self,rows,include_self=False):
        return [r for r in rows if r.text and (include_self or r.side=='left' or (r.side=='?' and self.sides.get(r.sender)=='left'))]
