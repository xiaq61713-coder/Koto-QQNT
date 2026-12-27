"""Capture only QQ window frames, retaining verified image and avatar crops in RAM."""
import time,queue,re
from collections import OrderedDict
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt
from stream_geometry import bounds,current as adjusted
from native_view import inside,frame,u
from qq_access import walk,name,children,it,is_qq,owner

def body_nodes(body):
    return tuple(walk(body))

def images(body,nodes=None):
    return [n for n in (walk(body) if nodes is None else nodes) if n.CachedControlType==50006 and
            (name(n) in ('图片','[图片]','照片','表情包','动态图片','动画表情','表情','Image') or
             (not name(n) and max(bounds(n)[2]-bounds(n)[0],bounds(n)[3]-bounds(n)[1])>=55))]

_LABEL=re.compile(r'(?:\[|【)?(?:图片|照片|图像|动态图片|动画表情|表情包|image|photo)(?:\]|】)?(?:\s*[x×]\s*\d+)?',re.I)
_STATUS=re.compile(r'(?:发送中|上传中|下载中|加载中|发送成功|已发送|已读|未读|已送达|查看原图|查看大图|原图|重新发送|重发|(?:\d{1,3}\s*%)|\d+(?:\.\d+)?\s*[KMG]i?B)(?:\.{1,3}|…)?',re.I)
_FILE=re.compile(r'(?:file:/+|[a-z]:[\\/]|\\\\|(?:QQ(?:图片|截图)|图像|微信图片|IMG[_-]|screenshot|image[_-])[\w .()-]*|[a-f0-9-]{16,}).*\.(?:jpe?g|png|gif|bmp|webp|avif|heic)',re.I)

def outgoing_metadata(text):
    token=text.strip()
    return bool(_STATUS.fullmatch(token) or _FILE.fullmatch(token))

def body_runs(body,pics,own,nodes=None):
    """Discard redundant image accessibility labels, never an authored caption."""
    boxes=[bounds(n) for n in pics]
    for node in (walk(body) if nodes is None else nodes):
        if node.CachedControlType!=50020:continue
        raw=node.CachedName or ''
        if not boxes:
            yield raw;continue
        raw=raw.replace('\ufffc','').replace('\u200b','')
        token=raw.strip()
        if not token or _LABEL.fullmatch(token):continue
        if re.fullmatch(r'(?:\s*(?:\[图片\]|【图片】|\[Image\]))+\s*',token,re.I):continue
        if own and outgoing_metadata(token):continue
        rect=bounds(node)
        if any(inside(rect,box) for box in boxes):
            if _STATUS.fullmatch(token) or re.fullmatch(r'[^\\/\n]+\.(?:jpe?g|png|gif|bmp|webp|avif|heic)',token,re.I):continue
        # A single UIA run can hold both a placeholder and real caption text.
        yield re.sub(r'^(?:(?:\[图片\]|【图片】|\[Image\])\s*)+','',raw,flags=re.I)

def audio(body,nodes=None):
    # Do not treat an ordinary text message mentioning voice as a play button.
    for n in (walk(body) if nodes is None else nodes):
        s=name(n)
        if n.CachedControlType not in (50000,50026):continue
        if re.fullmatch(r'(?:播放)?(?:语音消息|语音|语音条)(?:[，,：:\s]*(?:时长)?\d{1,3}\s*(?:秒|″|"|”))',s):
            return n,s
    return None,''

def collect(nodes,node,avatar,body,uid,sender,pics=None):
    nodes.append((('a',sender),avatar,node))
    for index,n in enumerate(images(body) if pics is None else pics):
        nodes.append((('p',uid,index),n,node))

class Assets:
    def __init__(self):
        self.updates=queue.SimpleQueue()
        self.store=OrderedDict()
        self.known=OrderedDict()
        self.cost=0;self.partial=set();self.fresh=set()
        self.ready=True
        self.retry=0
    def get(self,key):
        return self.store.get(key)
    def drain(self):
        changed=False;self.fresh.clear()
        while not self.updates.empty():
            key,pic,clipped=self.updates.get()
            if key[2]=='p':self.fresh.add(key)
            if clipped:self.partial.add(key)
            else:self.partial.discard(key)
            if key in self.store:self.cost-=self.store.pop(key).sizeInBytes()
            self.store[key]=pic;self.cost+=pic.sizeInBytes()
            while self.cost>24*1024*1024 or len(self.store)>380:
                old,removed=self.store.popitem(last=False)
                self.fresh.discard(old);self.partial.discard(old);self.cost-=removed.sizeInBytes()
            changed=True
        return changed
    def capture(self,h,title,pane,nodes):
        # WGC is scoped to the QQ HWND, not desktop pixels. Occlusion is fine.
        def available():
            return u.GetForegroundWindow()==h or (u.IsWindowVisible(h) and not u.IsIconic(h) and is_qq(owner(h)))
        if time.monotonic()<self.retry or not available():return
        batch={}
        for tail,n,row in nodes:
            key=(h,title)+tail
            box=bounds(n);x,y,r,b=box
            clipped=not inside(box,pane)
            if key in self.store and (key not in self.partial or clipped):continue
            if clipped:
                if tail[0]!='p' or x<pane[0] or r>pane[2]:continue
                if min(b,pane[3])-max(y,pane[1])<max(56,(b-y)*.3):continue
            if min(r-x,b-y)<14:continue
            if tail[0]=='a' and (abs(r-x-b+y)>4 or r-x>190):continue
            batch[key]=(n,row,box)
        if not batch:return

        try:
            from stream_capture import crops
            win=frame(h)
            boxes={k:(x,max(y,pane[1]),r,min(d,pane[3])) for k,(_,_,(x,y,r,d)) in batch.items()}
            pictures=crops(h,boxes)
            if frame(h)!=win or not available():return
            for key,(node,row,box) in batch.items():
                try:
                    b=node.CurrentBoundingRectangle
                    if adjusted(b)!=box or row.CurrentAutomationId!=row.CachedAutomationId:continue
                    clipped=not inside(box,pane)
                    pic=pictures.get(key)
                    if pic is None:continue
                    sample=pic.scaled(12,12,Qt.IgnoreAspectRatio,Qt.FastTransformation)
                    pixels=bytes(sample.constBits())
                    if pixels==pixels[:4]*144:continue
                    limit=128 if key[2]=='a' else 896
                    if max(pic.width(),pic.height())>limit:
                        pic=pic.scaled(limit,limit,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                    self.known[key]=clipped
                    if len(self.known)>380:self.known.popitem(last=False)
                    self.updates.put((key,pic,clipped))
                except Exception:continue
            self.ready=True
            if not pictures:self.retry=time.monotonic()+2
        except Exception:
            self.ready=False;self.retry=time.monotonic()+5
        finally:
            self.retry=max(self.retry,time.monotonic()+(.24 if self.ready else 5))
