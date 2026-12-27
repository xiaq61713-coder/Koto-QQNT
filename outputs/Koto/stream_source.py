"""Koto: live and historical QQ UIA readers. No sending, typing or clipboard access."""
import threading,time,re,queue
from ctypes import wintypes as wt
from dataclasses import dataclass,replace
from stream_popups import EditorPanels,Popups,FloatingPanels,menu_target,request_menu
from stream_assets import collect,images,audio,Assets,body_nodes,body_runs,outgoing_metadata
from stream_cards import Card,classify,TIME
from qq_access import QQ,u,comtypes,it,renderers,owner,is_qq,walk,children,joined,name,titleof,role
from stream_geometry import bounds,local,calibration,current as adjusted
from native_view import inside,frame
from stream_text import text_runs

UNPLACED, BUBBLE, AVATAR = range(3)

@dataclass(frozen=True)
class Msg:
    uid:str
    sender:str
    src:str
    own:bool=False
    pictures:int=0
    voice:str=""
    anonymous:bool=False
    mentions:tuple=()
    side_rank:int=AVATAR
    captions:tuple=()
    card:Card|None=None
    stamp:str=''

    @property
    def kind(self):
        return self.card.kind if self.card else '语音' if self.voice else '图片' if self.pictures else '文字'

    @property
    def query(self):
        return (self.src,self.mentions) if self.mentions else self.src

    @property
    def face(self):
        # Two different people may have the same group display name.
        return self.uid if self.anonymous else (self.own,self.sender)

def parts(node):
    for n in walk(node):
        p=children(n)
        if len(p)>=3 and p[0].CachedControlType==50020 and not name(p[0]):p=p[1:]
        if len(p)<2 or p[0].CachedControlType not in (50006,50026):continue
        group=len(p)>=3 and p[2].CachedControlType==50026 and any(x.CachedControlType==50020 and name(x) for x in children(p[1]))
        body=p[2 if group else 1]
        if not name(p[0]):
            x,y,r,b=bounds(p[0])
            if p[1].CachedControlType!=50026:continue
            if not (22<=r-x<=190 and abs((r-x)-(b-y))<=4):
                # QQ's buffered direct-chat avatars have no name or bounds.
                # Accept only the exact nested avatar structure, never a
                # timestamp, filename or arbitrary image inside a card.
                if r>x or p[0].CachedControlType!=50026:continue
                icon=children(p[0])
                if len(icon)!=1 or icon[0].CachedControlType!=50026:continue
                leaf=children(icon[0])
                if len(leaf)!=1 or leaf[0].CachedControlType!=50006:continue
        return p[0],body

def placement(avatar,body,mid,pane=None):
    """Use only non-empty cached rectangles. Chromium zeroes buffered rows."""
    x,y,r,b=bounds(avatar)
    width=r-x
    if 16<=width<=190 and abs(width-(b-y))<=5:
        if pane is None or (pane[0]-3<=x and r<=pane[2]+3 and
                            min(x-pane[0],pane[2]-r)<=(pane[2]-pane[0])*.24):
            return (x+r)/2>mid,AVATAR
    x,y,r,b=bounds(body)
    if r>x and b>y and (pane is None or pane[0]-3<=x<r<=pane[2]+3):
        # Compare both margins. A long outgoing message can start on the left.
        if abs(x+r-2*mid)>max(5,(r-x)*.025):
            return (x+r)/2>mid,BUBBLE
    return False,UNPLACED

def timestamp(node):
    # QQ places the time in a sibling ABOVE the message wrapper. Do not
    # mistake a typed time, a video duration or a quoted time for a divider.
    if not hasattr(node,'GetCachedChildren'):return ''
    for _ in range(3):
        group=children(node)
        if len(group)==1:
            node=group[0];continue
        if len(group)!=2 or any(n.CachedControlType!=50026 for n in group):break
        labels=children(group[0])
        if len(labels)==1 and labels[0].CachedControlType==50020:
            text=name(labels[0])
            if TIME.fullmatch(text):return text
        break
    return ''

def message(node,mid,media=None,pane=None):
    uid=node.CachedAutomationId or ''
    if not re.fullmatch(r'\d{15,22}',uid):return
    pair=parts(node)
    if pair:
        avatar,body=pair
        own,rank=placement(avatar,body,mid,pane)
        nodes=body_nodes(body)
        sound,label=audio(body,nodes)
        nick=name(avatar)
        sender=nick or ('我' if own else '群成员')
        pics=images(body,nodes)
        card=None if label else classify(nodes,bool(pics))
        if label or (card and card.kind!='图片文件'):pics=[]
        captions=()
        if label or card:text,mentions='',()
        elif pics and rank<AVATAR:
            # The sender may be resolved later. Retain both versions only
            # if an upload label changes the caption, never the UIA nodes.
            runs=list(body_runs(body,pics,False,nodes))
            plain=text_runs(runs)
            sent=text_runs(t for t in runs if not outgoing_metadata(t))
            if plain!=sent:captions=(plain,sent)
            text,mentions=sent if own else plain
        else:text,mentions=text_runs(body_runs(body,pics,own,nodes))
        item=Msg(uid,sender,text,own,len(pics),label,not nick,mentions,rank,captions,card,timestamp(node))
        if media is not None:collect(media,node,avatar,body,uid,item.face,pics)
        return item
    return Msg(uid,'QQ','',side_rank=UNPLACED,card=classify(walk(node),system=True),stamp=timestamp(node))

def with_side(m,own,rank):
    if m.own==own and m.side_rank==rank:return m
    sender=('我' if own else '群成员') if m.anonymous else m.sender
    text,mentions=m.captions[own] if m.captions and m.own!=own else (m.src,m.mentions)
    return replace(m,own=own,side_rank=rank,sender=sender,src=text,mentions=mentions)

def resolve_sides(rows):
    """Infer only inside a linked conversation. A guess never becomes a vote."""
    if not any(m.side_rank==UNPLACED for m in rows):return rows
    evidence={}
    for m in rows:
        if m.side_rank!=AVATAR or m.anonymous or m.sender in ('QQ','群成员','我',''):continue
        evidence[m.sender]=evidence.get(m.sender,0) | (2 if m.own else 1)
    return tuple(with_side(m,evidence.get(m.sender)==2,UNPLACED)
                 if m.side_rank==UNPLACED and not m.anonymous else m for m in rows)

def reconcile(current,other):
    # Same QQ message ID. Prefer the strongest observation even when the
    # history page supplying that geometry is older than the current text.
    if not current.stamp and other.stamp:current=replace(current,stamp=other.stamp)
    if other.side_rank>current.side_rank and current.sender!='QQ':
        return with_side(current,other.own,other.side_rank)
    return current

def linked(a,b):
    left={m.uid for m in a};right={m.uid for m in b}
    x=[m.uid for m in a if m.uid in right]
    return len(x)>=2 and len(x)==len(set(x)) and x==[m.uid for m in b if m.uid in left]

def combine(old,new,history=False):
    if not old:return resolve_sides(tuple(new))
    if not new:return tuple(old)
    known={m.uid:m for m in old};fresh={m.uid:m for m in new}
    overlap=[i for i,m in enumerate(new) if m.uid in known]
    if not overlap:return tuple(old) if history else resolve_sides(tuple(new))
    if [m.uid for m in old if m.uid in fresh]!=[new[i].uid for i in overlap]:
        return tuple(old) if history else resolve_sides(tuple(new))
    if history:
        tail=tuple(reconcile(m,fresh[m.uid]) if m.uid in fresh else m for m in old)
        return resolve_sides(tuple(new[:overlap[0]])+tail)
    # QQ may backfill a prefix or replace a recalled message with a new
    # notice ID between two known messages. Trust the contiguous live range.
    indices=[i for i,m in enumerate(old) if m.uid in fresh]
    prefix=tuple(old[:indices[0]])
    suffix=tuple(old[indices[-1]+1:]) if overlap[-1]==len(new)-1 else ()
    start=overlap[0] if prefix else 0
    current=tuple(reconcile(m,known[m.uid]) if m.uid in known else m for m in new[start:])
    return resolve_sides((prefix+current+suffix)[-600:])

def reader():
    r=QQ()
    r.lean.AddProperty(30011)
    return r

def target(r,h):
    if not h or not is_qq(owner(h)) or u.IsIconic(h) or not u.IsWindowVisible(h):return
    for k in renderers(h,owner(h)):
        p=r.locate(k)
        if p and p[1] and p[2] and titleof(p[1]):
            r.renderer=k
            return p[:3]

def group_header(head):
    return any(name(n).strip() in ('群应用','群公告','群成员','群设置','群文件','群资料','群相册')
               for n in walk(head))

def chat_group(win,pane,dpi,header=False,rows=()):
    return (header or (win[2]-pane[2])*96/(dpi or 96)>96 or
            len({m.sender for m in rows if not m.own and m.sender!='QQ' and not m.anonymous})>1)

class ReadMemo:
    """Keep a single live list handle. Never cache a row used for an action."""
    def __init__(self):
        self.container=None;self.quick=None;self.last=None;self.hits=0;self.full=0
    @staticmethod
    def signature(container,items):
        return bounds(container),tuple((n.CachedAutomationId,bounds(n)) for n in items)
    def read(self,main,pane,media):
        self.container=None;self.last=None
        mid=(pane[0]+pane[2])/2
        nodes=[];parents=[]
        def visit(parent):
            kids=children(parent)
            found=False
            for n in kids:
                if re.fullmatch(r'\d{15,22}',n.CachedAutomationId or ''):
                    nodes.append(n);found=True
                else:visit(n)
            if found:parents.append((parent,kids))
        visit(main)
        rows=resolve_sides(tuple(message(n,mid,media,pane) for n in nodes))
        if len(parents)==1 and len(nodes)==len(parents[0][1]) and rows:
            self.container,items=parents[0]
            self.stamp=self.signature(self.container,items)
        return rows
    def remember(self,data,epoch,background):
        self.full+=1
        self.last=data if self.container and data else None
        self.epoch=epoch
        self.until=time.monotonic()+(3 if background else 1.6)
    def probe(self,r,h,binding,epoch,media,layout):
        data=self.last
        if not data or self.epoch!=epoch or data[0]!=h or time.monotonic()>=self.until:return
        if frame(h)!=data[2]:return
        main,head,_=binding
        try:
            if self.quick is None:
                req=r.api.CreateCacheRequest()
                req.TreeScope=3
                req.TreeFilter=r.api.RawViewCondition
                for key in (30011,30001):req.AddProperty(key)
                self.quick=req
            check=self.container.BuildUpdatedCache(self.quick)
            items=children(check)
            stamp=self.signature(check,items)
            appended=None
            if stamp!=self.stamp:
                # Only tail additions may reuse previous bodies. A scroll,
                # reorder, removal or unknown ID requires a complete snapshot.
                previous=data[-1]
                ids=[x[0] for x in stamp[1]]
                if len(ids)<3 or len(set(ids))!=len(ids):return
                start=next((i for i,m in enumerate(previous) if m.uid==ids[0]),None)
                if start is None:return
                kept=previous[start:]
                if (len(kept)<2 or not 1<=len(ids)-len(kept)<=3 or
                        [m.uid for m in kept]!=ids[:len(kept)]):return
                pane=data[3];mid=(pane[0]+pane[2])/2
                extra=[];batch=[]
                for n in items[len(kept):]:
                    row=n.BuildUpdatedCache(r.lean)
                    m=message(row,mid,batch,pane)
                    if not m or m.uid!=n.CachedAutomationId or not (m.src or m.pictures or m.voice or m.card):return
                    extra.append(m)
                appended=resolve_sides(kept+tuple(extra))
            rect=main.CurrentBoundingRectangle
            if adjusted(rect)!=data[3]:return
            header=head.BuildUpdatedCache(r.lean)
            if titleof(header)!=data[1] or frame(h)!=data[2]:return
            if appended is not None:
                data=data[:4]+(appended,)
                layout.append(chat_group(data[2],data[3],u.GetDpiForWindow(h),group_header(header),appended))
                media.extend(batch)
                self.stamp=stamp;self.last=data
                # Do not move the full recheck deadline on a busy chat.
                self.until=min(self.until,time.monotonic()+.65)
            self.hits+=1
            return data
        except Exception:
            self.container=None;self.last=None

def snapshot(r,h,binding,assets=None,deferred=None,layout=None):
    main,head,_=binding
    header=head.BuildUpdatedCache(r.lean)
    title=titleof(header)
    pos=frame(h);m=main.BuildUpdatedCache(r.lean);pane=bounds(m)
    if (not title or title!=titleof(head.BuildUpdatedCache(r.lean)) or role(m)!='main'
        or not inside(pane,pos) or frame(h)!=pos or pane[1]-pos[1]<32 or pos[3]-pane[3]<45):return
    mid=(pane[0]+pane[2])/2
    media=[]
    memo=getattr(r,'memo',None)
    rows=(memo.read(m,pane,media) if memo else
          resolve_sides(tuple(z for n in walk(m) if (z:=message(n,mid,media,pane)))))
    if deferred is not None:deferred.extend(media)
    elif assets:assets.capture(h,title,pane,media)
    if not rows or len({z.uid for z in rows})!=len(rows):return
    if layout is not None:layout.append(chat_group(pos,pane,u.GetDpiForWindow(h),group_header(header),rows))
    return h,title,pos,pane,rows

class Feed:
    def __init__(self):
        self.modal=False;self.background=False;self.layout=None;self.preview=None;self.preview_request=None
        self.live_binding=None;self.preview_lock=threading.Lock();self.sidebar=None
        self.generation=0;self.hwnd=0;self.snap=None;self.stop=threading.Event();self.job=None
        self.read_counts=(0,0)
        self.tool_sample=None;self.tool_lock=threading.Lock();self.tool_request=None;self.watching=False
        self.popups=();self.probe=None;self.watch_until=0;self.close_request=None
        self.floating=None;self.flyout_thread=None;self.scaling=None
        self.size_request=None;self.geometry=None;self.sample_after=0
        self.paused=False;self.moving_until=0;self.assets=Assets();self.wake=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True)
    @property
    def snap(self):
        epoch,data=self._snapshot
        return data if epoch==self.generation else None
    @snap.setter
    def snap(self,data):
        self._snapshot=(self.generation,data)
    def request_layout(self,h):
        # The regular reader can still be collecting the previous conversation.
        # Reuse its MTA elements to measure just the new chat, never on Qt's thread.
        if not self.live_binding or self.stop.is_set():return
        with self.preview_lock:
            self.preview_request=(self.generation,h)
            if getattr(self,'measuring',False):return
            self.measuring=True
            threading.Thread(target=self.measure_layout,daemon=True).start()
    def measure_layout(self):
        comtypes.CoInitializeEx(0)
        try:
            r=reader()
            while not self.stop.is_set():
                with self.preview_lock:
                    request=self.preview_request;self.preview_request=None
                    if not request:
                        self.measuring=False;return
                epoch,h=request
                if self.stop.wait(.035) or epoch!=self.generation or h!=self.hwnd:continue
                binding=self.live_binding
                if not binding or binding[0]!=h:continue
                pos=frame(h)
                try:
                    local.fix=self.scaling
                    main,head,_=binding[1]
                    rect=main.CurrentBoundingRectangle
                    pane=adjusted(rect)
                    header=group_header(head.BuildUpdatedCache(r.lean))
                except Exception:
                    # QQ sometimes replaces the entire chat subtree.
                    try:
                        root=r.api.ElementFromHandle(binding[2])
                        rect=root.FindFirst(4,r.api.CreatePropertyCondition(30101,'main')).CurrentBoundingRectangle
                        pane=adjusted(rect);header=False
                    except Exception:continue
                if (epoch==self.generation and h==self.hwnd and pos==frame(h) and inside(pane,pos)
                        and pane[1]-pos[1]>=32 and pos[3]-pane[3]>=45):
                    self.preview=(epoch,h,pos,pane,chat_group(pos,pane,u.GetDpiForWindow(h),header))
        except Exception:
            with self.preview_lock:self.measuring=False
        finally:comtypes.CoUninitialize()
    @property
    def popups(self):
        sample=self.tool_sample;now=time.monotonic()
        items=self._popups[1] if self._popups and self._popups[0]==self.hwnd else ()
        if sample and sample[0]==self.hwnd and sample[1]==self.generation and now<sample[2]:
            previous=items
            items=sample[3]
            items+=tuple(p for p in previous if p[0]!='editor')
        extra=self.floating
        if (extra and extra[0] is self.live_binding and extra[1]==self.generation and
            self.snap and self.snap[0]==self.hwnd and self.snap[2:4]==extra[2] and
            not self.paused and now<extra[3]):
            items+=tuple(p for p in extra[4] if not any(q[1]==p[1] for q in items))
        return (self.hwnd,items) if items else ()
    @popups.setter
    def popups(self,value):self._popups=value
    def flyout_loop(self):
        # Keep QQ history paging and image capture off the popup path.
        comtypes.CoInitializeEx(0)
        try:
            r=reader();previous=None;probe=None
            while not self.stop.is_set():
                binding=self.live_binding;epoch=self.generation;snap=self.snap
                if (not binding or not snap or self.paused or self.modal or self.background
                    or self.hwnd!=binding[0] or snap[0]!=binding[0] or time.monotonic()<self.moving_until):
                    self.floating=None
                    if binding is not previous:previous=probe=None
                    self.stop.wait(.13);continue
                try:
                    if previous is not binding:
                        probe=FloatingPanels(r,binding[2]);previous=binding
                    local.fix=self.scaling
                    panels=probe.read(snap[3])
                    if (binding is self.live_binding and self.generation==epoch and self.snap and
                            self.snap[2:4]==snap[2:4] and frame(binding[0])==snap[2]):
                        # A full Chromium tree read can block the provider for
                        # > 420 ms. A successful empty scan clears immediately.
                        self.floating=(binding,epoch,snap[2:4],time.monotonic()+1.8,panels) if panels else None
                    self.stop.wait(.045 if panels else .085)
                except Exception:
                    previous=probe=None
                    self.stop.wait(.16)
        finally:
            self.floating=None
            comtypes.CoUninitialize()
    def watch_editor(self,h,pane):
        if self.stop.is_set() or not self.live_binding or self.live_binding[0]!=h:return
        with self.tool_lock:
            self.tool_request=(h,self.generation,pane,time.monotonic()+.95)
            if self.watching:return
            self.watching=True
            threading.Thread(target=self.editor_loop,daemon=True).start()
    def editor_loop(self):
        # Independent of history paging, image capture and full chat reads.
        comtypes.CoInitializeEx(0)
        try:
            r=reader();old=None
            while not self.stop.is_set():
                with self.tool_lock:
                    h,epoch,pane,expiry=self.tool_request
                binding=self.live_binding
                if (not binding or binding[0]!=h or h!=self.hwnd or epoch!=self.generation
                    or self.paused or time.monotonic()>expiry):break
                if old is not binding:
                    probe=EditorPanels(r,binding[1][2]);old=binding
                local.fix=self.scaling
                panels=probe.editor_panels(pane)
                if old is not self.live_binding:continue
                now=time.monotonic()
                self.tool_sample=(h,epoch,now+.45,panels)
                if panels:
                    with self.tool_lock:
                        if self.tool_request[:3]==(h,epoch,pane):
                            self.tool_request=(h,epoch,pane,max(self.tool_request[3],now+.16))
                if self.stop.wait(.055 if panels else .03):break
        except Exception:
            self.tool_sample=None
        finally:
            with self.tool_lock:self.watching=False
            self.wake.set()
            comtypes.CoUninitialize()
    def can_read(self,h):
        return (not self.stop.is_set() and not self.modal and not self.paused and h==self.hwnd and not self.popups
                and u.IsWindowVisible(h) and not u.IsIconic(h) and is_qq(owner(h)))
    def scan_popups(self,h,pane):
        if not self.probe:return ()
        panels=self.probe.read(pane)
        self.popups=(h,panels) if panels else ()
        request=self.close_request
        if request:
            self.close_request=None
            if (panels and request[0]==(h,panels) and time.monotonic()-request[1]<.7
                and u.GetForegroundWindow()==h and all(kind in ('editor','menu') for kind,_ in panels)):
                if any(kind=='editor' for kind,_ in panels):
                    if len(panels)==1:self.probe.close_editor(h,panels[0][1])
                    return panels
                # A click outside the native context menu only dismisses it.
                u.PostMessageW(h,0x100,27,0x00010001)
                u.PostMessageW(h,0x101,27,0xC0010001)
        return panels
    def room_names(self,tree,main,head):
        # This tree was already obtained for binding. Do not open member lists
        # or inspect names from the conversation sidebar on the left.
        self.sidebar=None
        try:
            x,y,r,b=bounds(main);title=titleof(head)
            if not title or bounds(tree)[2]-r<90:return
            names=set()
            for n in walk(tree):
                if n.CachedControlType not in (50020,50006):continue
                left,top,right,bottom=bounds(n)
                if left<r-1 or top<y or bottom<=top or right<=left:continue
                text=name(n)
                if 1<=len(text)<=64 and text not in ('群成员','群公告','群应用','群文件'):names.add(text)
            self.sidebar=((self.hwnd,title),frozenset(names))
        except Exception:self.sidebar=None
    def run(self):
        comtypes.CoInitializeEx(0)
        try:
            r=reader();r.memo=ReadMemo();r.on_chat_tree=self.room_names;binding=None;prev=0
            while not self.stop.is_set():
                self.wake.clear()
                h=self.hwnd
                if h!=prev:binding=None;self.live_binding=None;prev=h;self.probe=None;self.popups=();self.close_request=None
                job=self.job
                if job:
                    r.memo.last=None
                    try:
                        if binding and job.snap[0]==h and not job.cancel.is_set():
                            job.scan=self.scan_popups;job.probe=self.probe
                            job.background_ok=self.can_read
                            job.load(r,binding,self.assets)
                        else:job.notify('会话已变化')
                    except Exception:
                        job.notify('菜单定位失败，请在 QQ 中操作' if job.action and job.action[0]=='menu' else '读取中断，可点顶部向下箭头恢复')
                    finally:
                        self.job=None;job.done.set()
                    continue
                if not h or self.paused or self.modal:
                    r.memo.last=None;r.memo.container=None
                    self.wake.wait(.8);continue
                if time.monotonic()<self.moving_until:
                    # In a native resize QQ can retain the original splitter
                    # even though its right edge has not been painted yet.
                    # Read only the left edge of the chat header, relative to
                    # the current origin. Never use its delayed right edge.
                    request=self.size_request
                    active=request and request[0]==h and binding and time.monotonic()-request[1]<.24
                    if active and time.monotonic()>=self.sample_after:
                        self.sample_after=time.monotonic()+.085
                        pos=frame(h)
                        try:
                            dpi=u.GetDpiForWindow(h)
                            box=binding[1].CurrentBoundingRectangle
                            if frame(h)==pos and box.right>box.left and box.bottom>box.top:
                                if local_fix:=getattr(local,'fix',None):
                                    local.fix=(pos[0],pos[1],local_fix[2])
                                self.geometry=(h,time.monotonic(),(adjusted(box)[0]-pos[0])*96/dpi)
                        except Exception:pass
                    self.wake.wait(.08);continue
                epoch=self.generation
                pos=frame(h)
                try:
                    if not binding:
                        r.memo.last=None
                        local.fix=self.scaling=None
                        binding=target(r,h)
                        if binding:
                            self.live_binding=(h,binding,r.renderer)
                            if not self.flyout_thread or not self.flyout_thread.is_alive():
                                self.flyout_thread=threading.Thread(target=self.flyout_loop,daemon=True)
                                self.flyout_thread.start()
                            try:self.probe=Popups(r,r.renderer,binding[2])
                            except Exception:self.probe=None
                    if binding and self.probe:
                        recent=self.snap
                        if self.probe.root and (not recent or recent[2]!=pos or time.monotonic()>=getattr(r.memo,'until',0)):
                            b=self.probe.root.CurrentBoundingRectangle
                            correction=calibration(pos,(b.left,b.top,b.right,b.bottom))
                            if self.scaling!=correction:r.memo.last=None
                            local.fix=self.scaling=correction
                        pane=recent[3] if recent and recent[0]==h else bounds(binding[0])
                        try:
                            if (recent and self.watching and self.tool_sample and self.tool_sample[0:2]==(h,epoch)
                                    and time.monotonic()<self.tool_sample[2] and not self.close_request
                                    and time.monotonic()<self.watch_until):
                                self.wake.wait(.045);continue
                            if self.scan_popups(h,pane) and recent and recent[0]==h and pos==recent[2]:
                                self.wake.wait(.075);continue
                        except Exception:self.probe=None;self.popups=();binding=None
                        if self.snap and time.monotonic()<self.watch_until:
                            self.wake.wait(.032);continue
                    media=[];layout=[]
                    data=r.memo.probe(r,h,binding,epoch,media,layout) if binding and self.snap else None
                    if data is None and binding:
                        data=snapshot(r,h,binding,deferred=media,layout=layout)
                        r.memo.remember(data,epoch,self.background)
                    self.read_counts=(r.memo.hits,r.memo.full)
                except Exception:data=None
                if h!=self.hwnd or frame(h)!=pos or time.monotonic()<self.moving_until:continue
                if epoch!=self.generation:continue
                if data and layout:self.layout=(epoch,data,layout[0])
                self._snapshot=(epoch,data)
                if data and media and not self.paused and not self.job and not self.popups and time.monotonic()>=self.watch_until:
                    try:self.assets.capture(h,data[1],data[3],media)
                    except Exception:self.assets.retry=time.monotonic()+2
                media=[]
                if not data and frame(h)==pos:binding=None
                self.wake.wait(.40 if self.background else .14 if data else .35)
        finally:comtypes.CoUninitialize()

def contiguous(old,new):
    idx={m.uid:i for i,m in enumerate(old)}
    offsets=[idx[m.uid]-j for j,m in enumerate(new) if m.uid in idx]
    if len(offsets)<2 or len(set(offsets))!=1:return False
    d=offsets[0]
    return len(offsets)==min(len(old)-max(0,d),len(new)+min(d,0))

class History:
    """Page only the bound conversation, behind Koto. Never invoke a records window."""
    def __init__(self,snap,action=None):
        self.visible_images=None
        self.latest_only=False;self.forward=();self.known_rows=();self.target_count=100
        self.background_ok=None
        self.action=action;self.scan=None;self.menu_open=False;self.probe=None;self.invoked=None
        self.revealed=None;self.resume=threading.Event()
        self.snap=snap;self.cancel=threading.Event();self.done=threading.Event()
        self.output=queue.SimpleQueue()
    def reading(self,h):
        if u.GetForegroundWindow()==h:return True
        return bool((not self.action or self.action[0]=='image') and self.background_ok and self.background_ok(h))
    def notify(self,status,rows=()):self.output.put((status,rows))
    def load(self,r,binding,assets):
        self._reader=r
        h,title,pos,pane,original=self.snap
        main,head,_=binding
        def same():
            return (u.IsWindowVisible(h) and not u.IsIconic(h) and
                    titleof(head.BuildUpdatedCache(r.lean))==title)
        def read(capture=True):
            m=main.BuildUpdatedCache(r.lean)
            if not same() or role(m)!='main':raise RuntimeError('changed')
            box=bounds(m);mid=(box[0]+box[2])/2
            els=[];messages=[];media=[]
            for n in walk(m):
                item=message(n,mid,media,box)
                if item:els.append(n);messages.append(item)
            if not els or len(set(i.uid for i in messages))!=len(els):raise ValueError('invalid page')
            if capture and not self.action and not self.latest_only:assets.capture(h,title,box,media)
            return resolve_sides(tuple(messages)),els,box
        def nearby(els,box):
            if not self.visible_images or self.cancel.is_set() or not self.reading(h):return
            # Collect other requested pictures already fully exposed on this
            # page in one capture. Never scroll for a neighbouring picture.
            nodes=[]
            for el in els:
                uid=el.CachedAutomationId
                if uid==self.action[1].uid or not any(k[0]==uid for k in self.visible_images):continue
                pair=parts(el)
                if not pair:continue
                for i,pic in enumerate(images(pair[1])):
                    if (uid,i) in self.visible_images and inside(bounds(pic),box):
                        nodes.append((('p',uid,i),pic,el))
            if nodes and same():assets.capture(h,title,box,nodes)
        def step(el,box,down,stuck):
            if not same() or not self.reading(h):raise RuntimeError('changed')
            left,top,right,bottom=box
            rect=bounds(el)
            x=left+round(5*u.GetDpiForWindow(h)/96);y=(top+bottom)//2
            direct=(down or stuck or rect[3]-rect[1]>bottom-top)
            def wheel():
                if not inside(box,frame(h)):return False
                if u.GetForegroundWindow()==h:
                    if u.GetAncestor(u.WindowFromPoint(wt.POINT(x,y)),2)!=h:return False
                elif not self.reading(h) or not same():return False
                # Always address the bound QQ window, even if another app covers it.
                xy=(x&65535)|((y&65535)<<16)
                # Smaller steps while collecting a previously unseen stretch.
                delta=(-600 if down and bridging else -1800) if down else 360
                return bool(u.PostMessageW(h,0x20a,(delta&65535)<<16,xy))
            if down and stuck>=2 and rect[3]>bottom:direct=False
            if not direct or not wheel():
                try:el.GetCurrentPattern(10017).QueryInterface(it.IUIAutomationScrollItemPattern).ScrollIntoView()
                except Exception:
                    if direct or not same() or not self.reading(h) or not wheel():raise
            time.sleep(.22 if down else .38 if stuck else .15)
        page,els,box=read()
        if (not linked(original,page) and not linked(self.known_rows,page)
                and not (len(original)==1 and original[0].uid in {i.uid for i in page})):
            self.notify('会话已变化');return
        start=page[-1].uid
        initial=page
        bridging=self.latest_only
        def restore(budget):
            # A short conversation can end far above the input area. Confirm
            # that downward requests have stopped moving the same visible tail.
            previous=None;stable=0
            deadline=time.monotonic()+min(32.,max(6.,budget*.65))
            for _ in range(budget):
                if (not self.reading(h) or not same() or time.monotonic()>deadline
                        or (self.latest_only and self.cancel.is_set())):return False
                current,nodes,area=read(False)
                if contiguous(self.forward or initial,current):
                    self.forward=combine(self.forward or initial,current)
                last=bounds(nodes[-1])
                stamp=(current[-1].uid,last[1]-area[1],last[3]-area[3],area[3]-area[1])
                stable=stable+1 if stamp==previous else 0
                visible=last[3]>max(last[1],area[1]) and last[1]<area[3]
                aligned=abs(last[3]-area[3])<=5
                if visible and ((aligned and not bridging and start in {m.uid for m in current})
                                or (aligned and stable>=1) or (last[3]<=area[3] and stable>=2)):
                    return True
                if stable>=4:return False
                previous=stamp
                step(nodes[-1],area,True,stable)
            return False
        if self.latest_only:
            self.notify('正在同步最新消息…')
            ok=restore(72)
            self.notify('已回到最新消息' if ok else '未能确认最新位置，可点向下箭头重试')
            return
        nearby(els,box)
        if self.action and any(i.uid==self.action[1].uid for i in page):
            kind,item,index=self.action
            n=els[next(k for k,i in enumerate(page) if i.uid==item.uid)]
            pair=parts(n)
            pics=images(pair[1]) if pair else []
            if kind=='menu' and pair and menu_target(pair[1],box):
                self.handle_media(h,title,main,n,box,assets,same);return
            if kind=='voice' or (kind=='image' and index<len(pics) and inside(bounds(pics[index]),box)):
                self.handle_media(h,title,main,n,box,assets,same);return
        # Start where QQ actually is. The Koto scroll bar is independent of QQ.
        # No bottom-alignment check is needed to read older messages.
        bridging=abs(bounds(els[-1])[3]-box[3])>5
        result=page;stall=0;steps=0;media_status=None
        # QQ is restored to the bottom after each page. Count only rows
        # before the earliest known ID, otherwise "load more" stops at page 1.
        known={m.uid for m in self.known_rows or initial}
        def older():
            return next((i for i,m in enumerate(result) if m.uid in known),0)
        limit=min(150,42+len(known)//4)
        try:
            while steps<limit and (self.action or older()<self.target_count):
                if self.action and any(i.uid==self.action[1].uid for i in page):
                    steps+=1
                    n=els[next(k for k,i in enumerate(page) if i.uid==self.action[1].uid)]
                    media_status=self.handle_media(h,title,main,n,box,assets,same);break
                if self.cancel.is_set() or not self.reading(h):break
                steps+=1
                step(els[0],box,False,stall)
                new,els,box=read()
                if not contiguous(page,new):break
                nearby(els,box)
                page=new;size=len(result);result=combine(result,page,True)
                stall=stall+1 if len(result)==size else 0
                if not self.action and older():self.notify(f'新增 {older()} 条',result)
                if stall>=5:break
        finally:
            if steps and self.menu_open and self.scan:
                # Do not move the original message while its menu is still up.
                while not self.cancel.wait(.09) and u.GetForegroundWindow()==h:
                    if not self.scan(h,box):break
            if steps and self.invoked=='多选':return
            if steps or (bridging and not self.action):
                if not self.reading(h) or not same():
                    self.notify('已暂停，返回聊天后可继续加载');return
                self.notify('正在同步最新消息…')
                ok=restore(max(56 if bridging else 10,steps*2+8))
                if self.action:
                    self.notify(media_status or '未找到该消息，请在 QQ 查看')
                else:
                    count=older()
                    info=f'已补入 {count} 条' if count else '暂时没有更早的消息'
                    if not ok:info+=' · 点向下箭头恢复最新位置'
                    self.notify(info,result)
            else:self.notify('当前消息已就绪')

    def handle_media(self,h,title,main,node,box,assets,same):
        kind,item,index=self.action
        def finish(s):
            self.notify(s)
            return s
        if self.cancel.is_set() or not same() or node.CurrentAutomationId!=item.uid:return finish('会话已变化')
        if kind=='locate':
            # Expose the real QQ pane for the user's next click. No automatic
            # click, file execution, download, or inferred path from a filename.
            if u.GetForegroundWindow()!=h:return finish('请先返回 QQ')
            for attempt in range(5):
                if self.cancel.is_set() or u.GetForegroundWindow()!=h or not same():return finish('定位已取消')
                updated=node.BuildUpdatedCache(self._reader.lean)
                actual=message(updated,(box[0]+box[2])/2)
                if not actual or actual.uid!=item.uid or (not item.anonymous and actual.sender!=item.sender):
                    return finish('原消息已变化')
                if actual.card and item.card:
                    if (actual.kind,actual.card.raw,actual.card.title)!=(item.kind,item.card.raw,item.card.title):
                        return finish('卡片内容已变化')
                elif (actual.src,actual.pictures,actual.voice,actual.card)!=(item.src,item.pictures,item.voice,item.card):
                    return finish('消息内容已变化')
                pair=parts(updated)
                target=bounds(pair[1] if pair else updated)
                x,y,right,bottom=target
                if (right>x and bottom>y and min(right,box[2])-max(x,box[0])>=8 and
                        min(bottom,box[3])-max(y,box[1])>=min(52,bottom-y) and
                        (inside(target,box) or bottom-y>box[3]-box[1] or attempt>=2)):
                    if node.CurrentAutomationId!=item.uid or not same():return finish('定位已取消')
                    self.revealed=(box,target)
                    try:
                        while not self.resume.wait(.35):
                            if self.cancel.is_set() or not same() or frame(h)!=self.snap[2]:break
                    finally:self.revealed=None
                    return '已返回日语阅读'
                if not attempt:
                    node.GetCurrentPattern(10017).QueryInterface(it.IUIAutomationScrollItemPattern).ScrollIntoView()
                self.cancel.wait(.13)
            return finish('未能显示原消息')
        pair=parts(node)
        if not pair or (not item.anonymous and name(pair[0])!=item.sender):return finish('消息已变化')
        body=pair[1]
        if kind=='menu':
            def valid():
                return not self.cancel.is_set() and u.GetForegroundWindow()==h and same()
            if not self.scan or not valid() or self.scan(h,box):return finish('请先关闭 QQ 弹层')
            if not menu_target(body,box):
                body.GetCurrentPattern(10017).QueryInterface(it.IUIAutomationScrollItemPattern).ScrollIntoView()
                if self.cancel.wait(.25):return finish('已停止')
            for attempt in range(3):
                if not valid():break
                updated=node.BuildUpdatedCache(self._reader.lean)
                actual=message(updated,(box[0]+box[2])/2)
                pair=parts(updated)
                if (not pair or not actual or actual.uid!=item.uid or
                    (not item.anonymous and actual.sender!=item.sender) or
                    (actual.src,actual.pictures,actual.voice,actual.card)!=(item.src,item.pictures,item.voice,item.card)):
                    return finish('消息已变化，已取消右键')
                if menu_target(pair[1],box):
                    if self.scan(h,box) or not request_menu(h,updated,item,pair[1],box,valid):break
                    for _ in range(18):
                        if self.cancel.wait(.018) or u.GetForegroundWindow()!=h:break
                        panels=self.scan(h,box)
                        if not panels:continue
                        if not any(kind=='menu' for kind,_ in panels):break
                        self.menu_open=True
                        if index and self.probe:
                            def still_bound():
                                return valid() and updated.CurrentAutomationId==item.uid
                            if self.probe.invoke_action(self._reader,index,still_bound):
                                self.invoked=index
                                self.menu_open=False
                                return finish('已调用 QQ 的「'+index+'」')
                            return finish('当前消息不支持该快捷操作，请在 QQ 菜单中选择')
                        return finish('请在 QQ 菜单中选择操作')
                    break
                if self.cancel.wait(.13):break
            return finish('无法确认菜单，请用顶部返回箭头在 QQ 操作')
        if kind=='voice':
            button,label=audio(body)
            if not button or not label or label!=item.voice or button.CurrentName!=label:
                return finish('无法确认语音，请在 QQ 打开')
            if not same() or u.GetForegroundWindow()!=h or node.CurrentAutomationId!=item.uid:
                return finish('已取消播放')
            pattern=button.GetCurrentPattern(10000).QueryInterface(it.IUIAutomationInvokePattern)
            if self.cancel.is_set() or not same() or u.GetForegroundWindow()!=h or node.CurrentAutomationId!=item.uid or button.CurrentName!=label:
                return finish('已取消播放')
            pattern.Invoke()
            return finish('已请求 QQ 播放')
        pics=images(body)
        if not 0<=index<len(pics):return finish('找不到图片')
        n=pics[index]
        if self.cancel.is_set() or not self.reading(h):return finish('已停止')
        if not inside(bounds(n),box):
            n.GetCurrentPattern(10017).QueryInterface(it.IUIAutomationScrollItemPattern).ScrollIntoView()
            if self.cancel.wait(.31):return finish('已停止')
        for _ in range(3):
            if self.cancel.is_set() or not self.reading(h) or not same() or node.CurrentAutomationId!=item.uid:break
            updated=node.BuildUpdatedCache(self._reader.lean)
            pair=parts(updated)
            if not pair or (not item.anonymous and name(pair[0])!=item.sender):break
            pics=images(pair[1])
            if index>=len(pics):break
            nodes=[(('p',item.uid,i),p,updated) for i,p in enumerate(pics)]
            assets.retry=0
            key=(h,title,'p',item.uid,index)
            if key not in assets.store:assets.known.pop(key,None)
            assets.capture(h,title,box,nodes)
            if assets.known.get((h,title,'p',item.uid,index)) is False:return finish('图片已载入')
            if self.cancel.wait(.22):break
        return finish('图片未完整显示，请在 QQ 查看')
