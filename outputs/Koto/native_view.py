"""Read the foreground QQ message pane; never invoke, scroll or write to QQ."""
from dataclasses import dataclass
import ctypes as ct
from ctypes import wintypes as wt
import re,threading,time
from qq_access import Reader,children,walk,name,role,rid,u,comtypes,owner,is_qq,hwnd_class,renderers
from translate_local import HAN,GREETING,LocalJA

u.GetWindowRect.argtypes=[wt.HWND,ct.POINTER(wt.RECT)]
u.GetAsyncKeyState.argtypes=[ct.c_int]
u.GetAsyncKeyState.restype=ct.c_short
u.GetCursorPos.argtypes=[ct.POINTER(wt.POINT)]

def frame(h):
    b=wt.RECT()
    if h and u.GetWindowRect(h,ct.byref(b)):return b.left,b.top,b.right,b.bottom
    return (0,0,0,0)
def bounds(el):
    b=el.CachedBoundingRectangle
    return b.left,b.top,b.right,b.bottom
def inside(inner,outer):
    x,y,r,b=inner;l,t,right,bottom=outer
    return l<=x<r<=right and t<=y<b<=bottom
def overlap(a,b):
    return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]
def eligible(text):
    return bool(text and len(text)<=600 and HAN.search(text) and
                not re.search(r'[ぁ-んァ-ヶ]|https?://|www\.|[\\/]([a-zA-Z]:)?\\',text,re.I))
@dataclass(frozen=True)
class Span:
    src:str
    rect:tuple
    own:bool
    extend:bool
@dataclass(frozen=True)
class Scene:
    hwnd:int
    window:tuple
    pane:tuple
    spans:tuple

def visible_spans(main,anchors=None,nearby=None):
    # Only actual message bodies with a sibling avatar. Keep sender labels,
    # reply toolbars, images, hyperlinks, timestamps and system cards intact.
    box=bounds(main);mid=(box[0]+box[2])/2
    ans=[];used=set()
    for row in walk(main):
        parts=children(row)
        if not 2<=len(parts)<=6 or parts[0].CachedControlType not in (50026,50006):continue
        rb=bounds(row)
        if nearby is not None and (not inside(rb,box) or not rb[2]):
            # Chromium keeps text nodes for buffered rows, but reports zero
            # bounds. Only use the avatar/body structure, never the nickname.
            avatar=parts[0];ac=children(avatar)
            if ((name(avatar) and len(ac)==1 and ac[0].CachedControlType==50026)
                    or avatar.CachedControlType==50006):
                group=(len(parts)>=3 and parts[2].CachedControlType==50026
                       and any(n.CachedControlType==50020 and name(n) for n in children(parts[1])))
                body=parts[2] if group else parts[1]
                if body.CachedControlType in (50026,50020,50025):
                    nodes=list(walk(body))
                    if not any(n.CachedControlType in (50000,50005,50006,50030,50004) for n in nodes):
                        texts=[n for n in nodes if n.CachedControlType==50020 and name(n)]
                        src=''.join(n.CachedName or '' for n in texts).strip()
                        if eligible(src) and not all(inside(bounds(n),box) for n in texts):
                            nearby.append((len(ans),src,texts[0] if len(texts)==1 else None))
        if not overlap(rb,box) or rb[2]-rb[0]<(box[2]-box[0])*.72:continue
        av=bounds(parts[0]);aw=av[2]-av[0]
        if aw and (not 18<=aw<=190 or abs(av[3]-av[1]-aw)>4):continue
        label=parts[1]
        named=(len(parts)>=3 and label.CachedControlType==50026 and parts[2].CachedControlType==50026
               and any(x.CachedControlType==50020 and name(x) for x in children(label)))
        if not named and not aw:continue
        body=parts[2] if named else label
        br=bounds(body)
        if not overlap(br,box) or body.CachedControlType not in (50026,50020,50025):continue
        if aw and (min(abs(av[0]-box[0]),abs(box[2]-av[2]))>(box[2]-box[0])*.23):continue
        own=av[0]>mid if aw else br[0]-box[0]>box[2]-br[2]
        # Some Chromium versions split a single sentence into adjacent text nodes.
        texts=[];obstacles=[];nodes={}
        def collect(n):
            k=n.CachedControlType;r=bounds(n)
            if k in (50000,50005,50006,50030,50004):
                if overlap(r,box):obstacles.append(r)
                return
            if k==50020:
                if r[2]>r[0] and r[3]>r[1] and overlap(r,box):
                    texts.append((n.CachedName or '',r));nodes[r]=n
                return
            for z in children(n):collect(z)
        collect(body)
        if not texts:continue
        groups=[]
        for source,r in texts:
            if groups:
                prev=groups[-1][-1][1]
                if not obstacles or (abs(prev[1]-r[1])<4 and abs(r[0]-prev[2])<=6):
                    groups[-1].append((source,r));continue
            groups.append([(source,r)])
        for group in groups:
            src=''.join(v for v,_ in group).strip()
            if not eligible(src):continue
            rr=[r for _,r in group]
            area=(min(r[0] for r in rr),min(r[1] for r in rr),max(r[2] for r in rr),max(r[3] for r in rr))
            if area in used or not inside(area,box) or area[3]-area[1]<10:continue
            if any(overlap(area,r) for r in obstacles):continue
            used.add(area)
            if anchors is not None:
                value,rect=max(group,key=lambda pair:len(pair[0]))
                anchors.append((nodes[rect],value,rect))
            ans.append(Span(src,tuple(a-box[i%2] for i,a in enumerate(area)),own,len(groups)==1 and not obstacles))
    return tuple(ans)

class Capture(Reader):
    def __init__(self):
        super().__init__()
        self.condition=self.api.CreatePropertyCondition(30101,'main')
        self.view=self.api.CreateCacheRequest()
        self.view.TreeScope=7;self.view.TreeFilter=self.api.RawViewCondition
        self.view.AutomationElementMode=1
        for k in (30001,30003,30005,30101):self.view.AddProperty(k)
        self.reset()
    def reset(self):
        self.bound=None;self.hwnd=0;self.check=0
    def read(self,h,available=None,nearby=None):
        if available is None:available=lambda handle:u.GetForegroundWindow()==handle
        if not h or not available(h) or u.IsIconic(h):return
        pos=frame(h);now=time.monotonic()
        if self.hwnd!=h or now>self.check or self.bound is None:
            self.reset()
            pid=owner(h)
            if hwnd_class(h)!='Chrome_WidgetWin_1' or not is_qq(pid):return
            for handle in renderers(h,pid):
                root=self.api.ElementFromHandle(handle)
                el=root.FindFirst(4,self.condition)
                if el:
                    self.bound=el;self.hwnd=h;self.check=now+4;break
            if self.bound is None:return
        main=self.bound.BuildUpdatedCache(self.view)
        box=bounds(main)
        if (role(main)!='main' or not inside(box,pos) or box[1]-pos[1]<30 or pos[3]-box[3]<35
                or box[2]-box[0]<150 or box[3]-box[1]<45):
            self.reset();return
        self.anchors=[]
        spans=visible_spans(main,self.anchors,nearby)
        if available(h) and frame(h)==pos and not u.IsIconic(h):
            return Scene(h,pos,box,spans)

def moved(scene,dy):
    if not dy:return scene
    height=scene.pane[3]-scene.pane[1]
    spans=[]
    for s in scene.spans:
        x,y,r,b=s.rect
        if y+dy>=0 and b+dy<=height:
            spans.append(Span(s.src,(x,y+dy,r,b+dy),s.own,s.extend))
    return Scene(scene.hwnd,scene.window,scene.pane,tuple(spans))

def displacement(anchors):
    if not anchors:return 0
    for i in dict.fromkeys((len(anchors)//2,0,len(anchors)-1)):
        node,title,r=anchors[i]
        try:
            b=node.CurrentBoundingRectangle
            if b.right<=b.left or abs(b.left-r[0])>2 or abs(b.right-r[2])>2:continue
            if (node.CurrentName or '')!=title:return None
            return b.top-r[1]
        except Exception:continue
    return None

class LiveReader:
    def __init__(self):
        self.halt=threading.Event();self.request=threading.Event()
        self.target=(0,0);self.result=None
        self.batch=None
        self.motion=0;self.jump=0
        self.tracker=threading.Thread(target=self.track,daemon=True)
        self.worker=threading.Thread(target=self.run,daemon=True)
    def focus(self,h,epoch):
        if self.target!=(h,epoch):
            self.target=(h,epoch);self.result=None;self.batch=None;self.request.set()
    def track(self):
        # Both UIA workers live in the same COM MTA. Never block Qt on an RPC.
        comtypes.CoInitializeEx(0)
        try:
            previous=None;delta=0
            while not self.halt.is_set():
                # High-resolution sleep on Windows. Keep UIA traffic low at rest.
                time.sleep((.007 if time.monotonic()-self.motion<.22 else .016) if self.batch else .04)
                batch=self.batch
                if not batch:continue
                key,scene,anchors,started=batch
                if self.target!=key or u.GetForegroundWindow()!=key[0]:continue
                dy=displacement(anchors)
                if batch is not self.batch or self.target!=key:continue
                if dy is None:
                    self.result=None;self.request.set();self.batch=None;continue
                current=self.result
                if batch is not previous or dy!=delta or not current or time.monotonic()-current[3]>.6:
                    if (batch is previous and dy!=delta) or (batch is not previous and dy):
                        distance=abs(dy-delta) if batch is previous else abs(dy)
                        self.motion=time.monotonic()
                        if distance>max(34,(scene.pane[3]-scene.pane[1])*.06):
                            self.jump=self.motion
                        self.request.set()
                    self.result=(key,moved(scene,dy),started,time.monotonic())
                    previous=batch;delta=dy
        finally:comtypes.CoUninitialize()
    def run(self):
        comtypes.CoInitializeEx(0)
        try:
            cap=Capture()
            self.tracker.start()
            while not self.halt.is_set():
                self.request.clear()
                key=self.target;h,epoch=key
                if not h:
                    cap.reset();self.request.wait(.45);continue
                # QQ serializes accessibility requests. While the original
                # bubble remains visible, let cheap position reads go first.
                if (self.batch and time.monotonic()-self.motion<.115 and
                        time.monotonic()-self.batch[3]<1.0):
                    self.request.wait(.035);continue
                started=time.monotonic()
                try:scene=cap.read(h)
                except Exception:cap.reset();scene=None
                if self.target==key:
                    if scene:self.batch=(key,scene,tuple(cap.anchors),started)
                    else:self.batch=None;self.result=None
                self.request.wait(max(.06,(1.05 if scene and scene.spans else .24)-(time.monotonic()-started)))
        finally:comtypes.CoUninitialize()

class Translator:
    def __init__(self,cache):
        self.cache=cache;self.answers={};self.wanted=();self.revision=0
        self.wake=threading.Event();self.halt=threading.Event();self.failed=False
        self.worker=threading.Thread(target=self.run,daemon=True)
    def update(self,items,ahead=()):
        keys=tuple(dict.fromkeys([i.src for i in reversed(items)]+list(ahead)))
        if self.wanted!=keys:self.wanted=keys;self.wake.set()
    def get(self,s):
        return GREETING.get(s) or self.answers.get(s) or self.cache.get(s)
    idle_timeout=30
    def run(self):
        model=None
        last=0
        while not self.halt.is_set():
            self.wake.clear()
            src=next((x for x in self.wanted if x not in self.answers and not self.get(x)),None)
            if not src:
                if model is not None and time.monotonic()-last>=self.idle_timeout:
                    model.translate.cache_clear()
                    model=None
                self.cache.flush();self.wake.wait(1);continue
            if model is None:
                try:model=LocalJA();self.failed=False
                except Exception:
                    self.failed=True;self.revision+=1;self.halt.wait(20);continue
                if src not in self.wanted: last=time.monotonic();continue
            try:
                ja=model.translate(src)
                if ja:self.cache.put(src,ja)
            except Exception:ja=''
            last=time.monotonic()
            self.answers[src]=ja
            self.revision+=1
            if len(self.answers)>768:self.answers.pop(next(iter(self.answers)))
        if model is not None:model.translate.cache_clear()
        self.cache.flush(True)
