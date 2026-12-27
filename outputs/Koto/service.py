from dataclasses import dataclass,field
from collections import OrderedDict
import time,queue,threading
from qq_access import Row,Session,comtypes,Diff,QQ,switch_window
from offscreen import Offscreen,outside
from inbox import Directory
from local_cache import Cache
from translate_local import HAN,LocalJA
import re

@dataclass
class Message:
    id:int
    sender:str
    cn:str
    side:str
    origin:str
    clock:str
    ja:str=''
    state:str='pending'
    kind:str='text'

@dataclass
class Room:
    key:tuple
    title:str
    diff:Diff=field(default_factory=Diff)
    messages:list=field(default_factory=list)
    draft:str=''
    unread:int=0
    live:bool=False
    snapshot:object=None
    cleared:bool=False
    seen:set=field(default_factory=set)
    last_preview:str=''

class Timeline:
    def __init__(self,offer):
        self.rooms=OrderedDict()
        self.seq=0
        self.offer=offer
    def clear(self,room):
        room.messages.clear()
        room.unread=0
        room.cleared=True
        room.seen.clear()
    def add(self,room,row,origin):
        self.seq+=1
        side=room.diff.sides.get(row.sender,'?') if row.side=='?' else row.side
        m=Message(self.seq,row.sender or ('我' if side=='right' else '对方'),row.text,side,origin,
                  time.strftime('%H:%M') if origin=='live' else '',kind=row.kind)
        if row.kind=='image':
            m.state='ready';m.ja='［画像］'
        elif not HAN.search(row.text) or re.search('[ぁ-んァ-ヶ]',row.text):
            m.state='ready';m.ja=row.text
        else:self.offer(room.key,m)
        room.messages.append(m)
        if len(room.messages)>180:del room.messages[:-180]
        if row.uid:room.seen.add((row.uid,row.key))
        if len(room.seen)>900:room.seen={(r.uid,r.key) for r in room.diff.previous if r.uid}
        return m
    def accept(self,snap,limit):
        key=snap.key
        room=self.rooms.get(key)
        if not room:
            room=Room(key,snap.title)
            self.rooms[key]=room
        first=not room.diff.ready
        before=room.diff.previous
        room.snapshot=snap
        room.live=True
        rows=snap.rows
        if first and not rows:return room,[]
        new=room.diff.update(rows)
        origin='live'
        if first:
            origin='recent'
            new=rows[-limit:] if limit else []
        elif before and rows and not new and limit and not room.cleared:
            # A full viewport change can have zero common messages.
            prior={r.key for r in before}
            if not any(r.key in prior for r in rows):
                new=rows[-limit:]
                origin='recent'
        # The sidebar can be fresher than the actual chat. Show at most one
        # clearly labeled temporary preview until the full bubbles arrive.
        preview=snap.preview
        changed_preview=bool(preview and room.last_preview and preview!=room.last_preview)
        if preview:room.last_preview=preview
        if (new or changed_preview) and room.messages and room.messages[-1].kind=='preview':
            room.messages.pop()
        if not new and changed_preview and not snap.draft and not first:
            compact=lambda x:re.sub(r'\s+','',x)
            tail=compact(rows[-1].text) if rows else ''
            if not tail or tail[:18] not in compact(preview):
                new=[Row('QQ 预览',preview,'?',kind='preview')]
                origin='live'
        additions=[]
        for r in new:
            if r.uid and (r.uid,r.key) in room.seen:continue
            additions.append(self.add(room,r,origin))
        if additions or first:self.rooms.move_to_end(key,last=False)
        return room,additions
    def backfill(self,room):
        if not room.snapshot:return 0
        old=room.messages[:]
        room.messages=[]
        room.seen.clear()
        room.cleared=False
        rows=room.snapshot.rows[-30:]
        # A manual refresh replaces the view with the loaded QQ interval.
        for r in rows:self.add(room,r,'recent')
        if not rows:room.messages=old
        return len(rows)

class Service:
    def __init__(self):
        self.events=queue.Queue()
        self.tasks=queue.PriorityQueue()
        self.commands=queue.Queue()
        self.wake=threading.Event()
        self.done=threading.Event()
        self.paused=threading.Event()
        self.interval=.85
        self.outside=False
        self.index=True
        self.abort_switch=threading.Event()
        self.reindex=threading.Event()
        self.threads=[]
        self.serial=0
        self.cancelled=set()
        self.model_retry=threading.Event()
        self.cache=Cache()
    def start(self):
        for func in (self.translator,self.listen):
            thread=threading.Thread(target=func,daemon=True)
            self.threads.append(thread)
            thread.start()
    def offer(self,key,m):
        cached=self.cache.get(m.cn)
        if cached:
            m.ja=cached;m.state='ready';return
        if self.tasks.qsize()>=220:
            m.state="failed";return
        self.serial+=1
        self.tasks.put((0 if m.origin=='live' else 1,self.serial,key,m.id,m.cn))
    def preview(self,text):
        if self.tasks.qsize()>40:return False
        self.serial+=1
        self.tasks.put((2,self.serial,None,-1,text))
        return True
    def send(self,snap,text):
        self.commands.put(('send',snap,text))
        self.wake.set()
    def choose(self,snap,contact):
        self.abort_switch.clear()
        self.commands.put(('choose',snap,contact))
        self.wake.set()
    def parent_list(self,snap):
        self.abort_switch.clear()
        self.commands.put(('back',snap,None));self.wake.set()
    def expand(self,snap):
        self.commands.put(('expand',snap,None));self.wake.set()
    def translator(self):
        while not self.done.is_set():
            try:
                mt=LocalJA()
                self.events.put(('model',True))
                break
            except Exception:
                self.events.put(('model',False))
                self.model_retry.wait(20)
                self.model_retry.clear()
        while not self.done.is_set():
            try:_,_,key,mid,text=self.tasks.get(timeout=.25)
            except queue.Empty:continue
            if mid in self.cancelled:
                self.cancelled.discard(mid);continue
            try:
                ja=self.cache.get(text) or mt.translate(text)
                self.cache.put(text,ja)
            except Exception:ja=''
            if key is None:self.events.put(('preview',(text,ja)))
            else:self.events.put(('translated',(key,mid,ja)))
    def listen(self):
        comtypes.CoInitializeEx(0)
        box=Offscreen()
        dirs={};request=None;recent=None;full_at=0;cache_warned=False
        def finish(ok,msg):
            nonlocal request
            if request:
                src,contact,_,_=request
                d=dirs.get((src.renderer,src.folder))
                if d:d.finish_seek()
                self.events.put(('chosen',(src.hwnd,contact[0],ok,msg)))
            request=None
        try:
            qq=QQ()
            while not self.done.is_set():
                start=time.monotonic()
                turned=False;quick=False;refresh_at=0
                self.wake.clear()
                if not self.outside or self.paused.is_set():box.close()
                try:
                    if not self.commands.empty():
                        recent=None
                        command,snap,payload=self.commands.get()
                        if command=='expand':
                            box.retry=time.monotonic()+2
                            box.close(show=True)
                            if qq.matches(snap):switch_window(snap.hwnd,False)
                            else:self.events.put(('notice','QQ 窗口已改变，请从任务栏展开'))
                        elif command=='choose':
                            request=(snap,payload,start,0)
                        elif command=='back':
                            request=(snap,('主列表',),start,1)
                        elif command=='send':
                            box.close()
                            try:
                                result=('blocked','已暂停，未发送') if self.paused.is_set() or request else qq.send(snap,payload)
                            except Exception:
                                result=('unknown','未能核实结果，请先在 QQ 核对，系统不会自动重发')
                            self.events.put(('sent',(snap.key,payload,*result)))
                    if self.paused.is_set():
                        finish(False,'已暂停')
                        self.wake.wait(.4)
                        continue
                    light=None
                    if (recent and self.index and box.proc and self.outside and outside(recent.hwnd)
                            and start-full_at<(2.5 if request or recent.list_only else max(1.1,self.interval))):
                        try:light=qq.quick_list(recent)
                        except Exception:pass
                    recent=None
                    if light:
                        result=([light],1,0);quick=True
                    else:
                        result=qq.scan()
                        full_at=time.monotonic()
                    shots=result[0]
                    if self.outside and not self.done.is_set() and not self.paused.is_set() and self.commands.empty():
                        turning=bool(request or (self.index and any(
                            (d:=dirs.get((s.renderer,s.folder))) and d.waiting for s in shots)))
                        box.update(shots,turning)
                    for key in list(dirs):
                        if key[0] not in qq.targets and shots and key[0] not in {s.renderer for s in shots}:dirs.pop(key,None)
                    for s in shots:
                        page=getattr(qq,'pages',{}).get(s.renderer)
                        if not page:continue
                        bucket=(s.renderer,s.folder)
                        root=getattr(qq,'roots',{}).get(s.renderer)
                        key=repr((s.pid,s.hwnd,s.renderer,root)) if root and s.hwnd else ''
                        if bucket not in dirs:
                            dirs[bucket]=Directory()
                            if self.index:self.cache.seed(key,s.folder,dirs[bucket],page)
                        d=dirs[bucket]
                        turn_before=d.turn
                        if self.reindex.is_set():
                            d.restart();self.reindex.clear()
                        passive=bool(s.offscreen and box.proc and outside(s.hwnd) and (not s.background or time.monotonic()-box.last_refresh>.22) and self.index and
                                     self.commands.empty() and not self.done.is_set() and not self.paused.is_set())
                        def after_page():
                            nonlocal turned,recent,refresh_at
                            if self.index and s.offscreen and d.waiting:
                                recent=s
                                turned=d.turn!=turn_before or d.repaint
                                d.repaint=False
                                if turned and box.proc and outside(s.hwnd) and box.pulse(b'r'):
                                    refresh_at=box.last_refresh=time.monotonic()
                            if self.index:self.cache.remember(key,s.folder,d)
                        if not request:
                            if not self.index:d=dirs[bucket]=Directory()
                            d.tick(page,passive)
                            d.publish(s)
                            if not self.index:s.list_status='partial'
                            after_page()
                            continue
                        src,contact,since,back=request
                        d.ingest(page);d.publish(s)
                        if src.renderer!=s.renderer:continue
                        if src.folder!=s.folder or src.key!=s.key or not (s.editor or s.list_only) or src.identity!=s.identity or src.pid!=s.pid:
                            finish(False,'当前会话已变更，请重新选择');break
                        if self.abort_switch.is_set() or self.done.is_set():
                            finish(False,'已取消切换');break
                        if not back and not passive and (not page.lookup(contact[0]) or (s.offscreen and self.index)):
                            if not s.offscreen:finish(False,'请先收起 QQ，再选择列表外的会话')
                            break
                        state=d.seek(page,contact[0]) if passive and not back else 'found'
                        if state=='wait':after_page()
                        if state=='lost':finish(False,'无法唯一定位会话，请刷新列表');break
                        if state=='found' and not self.abort_switch.is_set():
                            box.close()
                            if self.abort_switch.is_set() or self.done.is_set():
                                finish(False,'已取消切换');break
                            ok,msg=qq.choose(s,contact,lambda:self.abort_switch.is_set() or self.done.is_set(),go_back=bool(back))
                            finish(ok,msg)
                            if ok:
                                self.wake.set()
                                # A pre-invoke scan cannot confirm the new chat or list.
                                result=None
                                break
                    if request:
                        src,_,since,_=request
                        current=dirs.get((src.renderer,src.folder))
                        progress=max(since,current.seek_progress if current else since)
                        if self.abort_switch.is_set() or time.monotonic()-progress>20 or time.monotonic()-since>600:
                            finish(False,'已停止切换，请重新选择')
                    if result and not self.paused.is_set():
                        self.events.put(('list',result[0][0]) if quick else ('scan',result))
                    self.cache.flush()
                    if self.cache.error and not cache_warned:
                        self.events.put(('notice','本机加密缓存不可用，请检查本地存储权限'));cache_warned=True
                except Exception:
                    recent=None
                    finish(False,'会话列表发生变化，已停止切换')
                    box.close();qq.targets.clear()
                    self.events.put(('scan',([],0,1)))
                if recent:
                    delay=max(.07,refresh_at+.235-time.monotonic()) if turned else .16
                else:delay=max(.09,(.45 if request else self.interval)-(time.monotonic()-start))
                self.wake.wait(delay)
        except Exception:self.events.put(('fatal',True))
        finally:
            box.close();self.cache.flush(True);comtypes.CoUninitialize()
    def shutdown(self):
        self.done.set();self.wake.set();self.model_retry.set()
