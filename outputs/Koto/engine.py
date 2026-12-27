"""One reader thread, one local translation worker. No chat data is persisted."""
import threading, queue, time, re
from collections import OrderedDict
from dataclasses import dataclass
from reader import Diff,Row,Reader,comtypes
from translate_local import LocalJA,HAN

@dataclass
class Entry:
    num:int
    who:str
    original:str
    origin:str
    when:str
    japanese:str=''
    failed:bool=False

class Engine:
    def __init__(self):
        self.events=queue.Queue()
        self.work=queue.Queue(maxsize=80)
        self.stop=threading.Event()
        self.pause=threading.Event()
        self.recent=threading.Event()
        self.include_self=False
        self.tracks=OrderedDict()
        self.current={}
        self.generation=0
        self.seq=0
        self.lock=threading.Lock()
        self.threads=[]
    def start(self):
        for fn in (self.translate_loop,self.read_loop):
            t=threading.Thread(target=fn,daemon=True)
            t.start()
            self.threads.append(t)
    def clear(self):
        with self.lock:
            self.generation+=1
        self.recent.clear()
    def submit(self,who,text,origin):
        if not HAN.search(text):return
        with self.lock:
            if self.pause.is_set() and origin=='新消息':return
            if self.work.full():
                self.events.put(('notice','翻译队列已满，部分消息已跳过'))
                return
            self.seq+=1
            item=Entry(self.seq,who,text,origin,time.strftime('%H:%M'))
            self.events.put(('entry',item))
            self.work.put((self.generation,item))
    def translate_loop(self):
        try:
            mt=LocalJA()
            self.events.put(('model','本地模型已就绪'))
        except Exception as exc:
            self.events.put(('fatal','模型加载失败 · '+type(exc).__name__))
            return
        while not self.stop.is_set():
            try:gen,item=self.work.get(timeout=.25)
            except queue.Empty:continue
            if gen!=self.generation:continue
            try:
                translated=mt.translate(item.original)
                if not translated:raise ValueError()
                self.events.put(('translated',(gen,item.num,translated,False)))
            except Exception:
                self.events.put(('translated',(gen,item.num,'翻译失败，请查看原文',True)))
    def accept(self,key,rows):
        h=key[0]
        if key not in self.tracks:
            self.tracks[key]=Diff()
            if len(self.tracks)>12:self.tracks.popitem(last=False)
        d=self.tracks[key]
        self.tracks.move_to_end(key)
        if self.current.get(h)!=key:
            d.ready=False
            self.current[h]=key
        new=d.update(rows)
        for r in d.incoming(new,self.include_self):
            self.submit(r.sender or ('我' if r.side=='right' else '对方'),r.text,'新消息')
    def read_loop(self):
        comtypes.CoInitializeEx(0)
        try:
            reader=Reader()
            paused=False
            while not self.stop.is_set():
                if self.pause.is_set():
                    self.events.put(('status',('已暂停',False)))
                    paused=True
                    self.stop.wait(.4)
                    continue
                if paused:
                    self.current.clear()
                    paused=False
                try:
                    samples,n,errors=reader.scan()
                    if self.pause.is_set() or self.stop.is_set():continue
                    if samples:
                        for key,rows in samples:self.accept(key,rows)
                        count=sum(len(rows) for _,rows in samples)
                        status=('监听中  ·  已识别 '+str(count)+' 个气泡' if count else '已连接  ·  等待可识别的气泡')
                        if len(samples)>1:status+=f'  ·  {len(samples)} 个窗口'
                    elif errors:status='QQ 窗口变化中，正在重新连接'
                    elif n:status='请在 QQ 打开一个聊天'
                    else:status='等待 QQ 窗口展开'
                    self.events.put(('status',(status,bool(samples))))
                    if self.recent.is_set():
                        self.recent.clear()
                        # Explicit preview includes both sides, even when older positions are unavailable.
                        history=[r for _,rows in samples for r in rows if HAN.search(r.text)]
                        for r in history[-5:]:
                            self.submit(r.sender or '消息',r.text,'最近消息')
                        if not history:self.events.put(('notice','当前没有可翻译的已加载中文消息'))
                except Exception as exc:
                    self.events.put(('status',('读取重试中 · '+type(exc).__name__,False)))
                    reader.targets.clear()
                self.stop.wait(.85)
        except Exception as exc:
            self.events.put(('fatal','监听初始化失败 · '+type(exc).__name__))
        finally:
            comtypes.CoUninitialize()
