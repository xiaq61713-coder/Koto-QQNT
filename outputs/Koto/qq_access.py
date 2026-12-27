"""Native QQ accessibility bridge. Only an explicit send command writes to the editor."""
import ctypes as c
from ctypes import wintypes as w
import os, sys, re, time
from pathlib import Path
from dataclasses import dataclass, field
from quiet_window import QuietWindow, Unavailable, until
from collections import OrderedDict

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'lib'))
sys.coinit_flags=2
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
u.EnumChildWindows.argtypes=[w.HWND,CB,w.LPARAM]
u.EnumWindows.argtypes=[CB,w.LPARAM]

def hwnd_class(h):
    buf=c.create_unicode_buffer(128)
    u.GetClassNameW(h,buf,len(buf))
    return buf.value

def owner(h):
    pid=w.DWORD()
    u.GetWindowThreadProcessId(h,c.byref(pid))
    return pid.value

def is_qq(pid):
    handle=kernel.OpenProcess(0x1000,False,pid)
    if not handle:return False
    try:
        buf=c.create_unicode_buffer(2048)
        length=w.DWORD(len(buf))
        return bool(kernel.QueryFullProcessImageNameW(handle,0,buf,c.byref(length))) and os.path.basename(buf.value).lower()=='qq.exe'
    finally:kernel.CloseHandle(handle)

def qq_hosts():
    found={}
    checked={}
    @CB
    def visit(h,_):
        cl=hwnd_class(h)
        if cl not in ('Chrome_WidgetWin_0','Chrome_WidgetWin_1'):return True
        pid=owner(h)
        if pid not in checked:checked[pid]=is_qq(pid)
        if checked[pid]:found[h]=(pid,cl,bool(u.IsWindowVisible(h)),bool(u.IsIconic(h)))
        return True
    u.EnumWindows(visit,0)
    return found

def qq_windows(include_min=False):
    return [h for h,(_,cls,visible,mini) in qq_hosts().items()
            if cls=='Chrome_WidgetWin_1' and visible and (include_min or not mini)]

def renderers(host,pid):
    result=[]
    @CB
    def child(k,_):
        if hwnd_class(k)=='Chrome_RenderWidgetHostHWND' and owner(k)==pid:result.append(k)
        return True
    u.EnumChildWindows(host,child,0)
    return result

def sources():
    # Chromium may reparent its renderer to a hidden Chromium owner while minimized.
    # Only the actual renderer is used for reading and writing. Never invoke a hidden parent.
    hosts=qq_hosts()
    items={}
    orphaned={}
    # A covered Chromium window may also park its renderer, even when it isn't minimized.
    for host,(pid,cls,visible,mini) in hosts.items():
        if not visible or cls!='Chrome_WidgetWin_1':continue
        live=renderers(host,pid)
        for k in live:items[k]=(host,pid,False)
        if not live:
            rect=w.RECT()
            u.GetWindowRect(host,c.byref(rect))
            if mini or (rect.right-rect.left>=270 and rect.bottom-rect.top>=240):
                orphaned.setdefault(pid,[]).append(host)
    for host,(pid,cls,visible,mini) in hosts.items():
        if cls!='Chrome_WidgetWin_0':continue
        roots=orphaned.get(pid,[])
        for k in renderers(host,pid):
            items[k]=(roots[0] if len(roots)==1 else 0,pid,True)
    return items,hosts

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
        if len(ch)<2 or len(ch)>6 or ch[0].CachedControlType not in (50026,50006):continue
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
        if not has_label and not width:continue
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
        # QQ sometimes removes the old tail while reshaping the virtual list.
        # Anchor on the last surviving row and omit any recycled, older rows.
        anchors={(r.uid,r.key) for r in old if r.uid}
        for i in range(len(rows)-1,-1,-1):
            if (rows[i].uid,rows[i].key) in anchors:
                return [r for r in rows[i+1:] if (r.uid,r.key) not in anchors]
        return []
    def incoming(self,rows,include_self=False):
        return [r for r in rows if r.text and (include_self or r.side=='left' or (r.side=='?' and self.sides.get(r.sender)=='left'))]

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
        for k in (30003,30001,30005,30101,30000,30043,30009):self.raw.AddProperty(k)
        self.lean=self.api.CreateCacheRequest()
        self.lean.TreeScope=7
        self.lean.TreeFilter=self.api.RawViewCondition
        for k in (30003,30001,30005,30101,30000):self.lean.AddProperty(k)
        self.brief=self.api.CreateCacheRequest()
        self.brief.TreeScope=1
        for k in (30000,30101):self.brief.AddProperty(k)
        self.recheck=None
        self.panes={}
        self.roots={}
        self.folders={}
        self.pages={}
        self.targets={}
        self.retry={}

@dataclass
class Session:
    hwnd:int
    title:str
    identity:tuple
    rows:list
    editor:bool=False
    minimized:bool=False
    draft:bool=False
    renderer:int=0
    pid:int=0
    background:bool=False
    contacts:tuple=()
    preview:str=''
    offscreen:bool=False
    inbox:tuple=()
    list_status:str='partial'
    ambiguous:bool=False
    list_only:bool=False
    folder:str=''
    @property
    def key(self):return (self.hwnd or self.renderer,self.title or self.identity)

def role(n):
    return n.GetCachedPropertyValue(30101)
def titleof(header):
    if header is None:return ''
    # The title precedes the toolbar. Never take arbitrary toolbar button labels as a recipient.
    for part in children(header):
        if any(e.CachedControlType==50021 for e in walk(part)):continue
        for n in walk(part):
            if n.CachedControlType==50000 and name(n):return name(n)
        text=joined(part)
        if text:return text
    return ''
def composer(area):
    if area is None:return None,None
    elems=list(walk(area))
    edit=[e for e in elems if e.GetCachedPropertyValue(30043) and e.GetCachedPropertyValue(30009) and e.CachedControlType in (50026,50004,50030)]
    buttons=[e for e in elems if e.CachedControlType==50000 and re.fullmatch(r'(发送|send|送信)(\s*[（(].*?[)）])?',name(e),re.I)]
    return (edit[0] if len(edit)==1 else None,buttons[0] if len(buttons)==1 else None)

def conversations(tree,main):
    from inbox import find_list
    _,page=find_list(tree,main)
    return [(c.entry.token,c.body,c.label) for c in page.cells if c.entry.enabled] if page else []

class QQ(Reader):
    def bind_list(self,h,tree,main):
        from inbox import find_list,folder_header,ASSISTANT
        pane,page=find_list(tree,main)
        self.panes[h],self.pages[h]=pane,page
        self.roots[h]=rid(tree)
        self.folders[h]=ASSISTANT if folder_header(tree,pane) else ''
        return pane,page
    def locate(self,h,listing=False):
        tree=self.api.ElementFromHandle(h).BuildUpdatedCache(self.raw)
        pair=find_area(tree)
        if not pair:
            if listing:
                pane,page=self.bind_list(h,tree,None)
                if pane and page:
                    return None,None,None,time.monotonic()
            return
        main,path=pair
        head=area=None
        for p in reversed(path[-3:]):
            ch=children(p)
            if not ch:continue
            b=ch[0].CachedBoundingRectangle;mb=main.CachedBoundingRectangle
            if 10<b.bottom-b.top<240 and abs(b.bottom-mb.top)<10:
                head=ch[0];break
        if path:
            ch=children(path[-1])
            if len(ch)>=2 and rid(ch[0])==rid(main):area=ch[1]
        if listing:
            try:self.bind_list(h,tree,main)
            except Exception:self.panes.pop(h,None);self.pages.pop(h,None)
        observe=getattr(self,'on_chat_tree',None)
        if observe and head:observe(tree,main,head)
        return main,head,area,time.monotonic()
    def snapshot(self,h,host,pid,hidden):
        target=self.targets.get(h)
        now=time.monotonic()
        fresh=not target or now-target[3]>(4 if target[0] is None else 12)
        if fresh:
            if now<self.retry.get(h,0):return
            target=self.locate(h,True)
            if not target or (target[0] is not None and (target[1] is None or target[2] is None)):
                self.targets.pop(h,None)
                self.retry[h]=now+2
                return
            self.targets[h]=target
        main,head,area,_=target
        if main is None:
            from inbox import parse_page
            pane=self.panes[h] if fresh else self.panes[h].BuildUpdatedCache(self.lean)
            page=self.pages.get(h) if fresh else parse_page(pane)
            if not page or not rid(pane):self.targets.pop(h,None);return
            self.pages[h]=page
            return Session(host,'',rid(pane),[],False,bool(host and u.IsIconic(host)),False,h,pid,hidden,
                tuple(c.entry.token for c in page.cells if c.entry.enabled),inbox=tuple(c.entry for c in page.cells),list_only=True)
        title=titleof(head if fresh else head.BuildUpdatedCache(self.lean)) if head else ''
        el=main if fresh else main.BuildUpdatedCache(self.lean)
        if role(el)!='main' or (head and title!=titleof(head.BuildUpdatedCache(self.lean))):
            self.targets.pop(h,None);return
        ident=rid(el)
        edit,send=composer(area) if area else (None,None)
        draft=False
        if edit and send:
            try:
                value=edit.GetCurrentPropertyValue(it.UIA_ValueValuePropertyId)
                draft=isinstance(value,str) and bool(value.rstrip('\r\n'))
            except Exception:pass
        if not title or not (edit and send):self.targets.pop(h,None);return None
        result=Session(host,title,ident,extract(el),bool(title and ident and edit and send),bool(host and u.IsIconic(host)),draft,h,pid,hidden)
        from inbox import parse_page
        pane=self.panes.get(h)
        try:
            page=self.pages.get(h) if fresh else (parse_page(pane.BuildUpdatedCache(self.lean)) if pane else None)
            if page:
                self.pages[h]=page
                result.inbox=tuple(c.entry for c in page.cells)
                result.contacts=tuple(e.token for e in result.inbox if e.enabled)
                current=page.lookup(title)
                if current and not draft and not current.entry.draft:result.preview=current.entry.preview
                if any(e.title==title and e.duplicate for e in result.inbox):result.ambiguous=True;result.editor=False
            else:self.pages.pop(h,None)
        except Exception:
            self.pages.pop(h,None);self.targets.pop(h,None)
        return result
    def quick_list(self,s):
        from inbox import parse_page
        from dataclasses import replace
        if not s.offscreen or u.GetForegroundWindow()==s.hwnd or not self.matches(s):return
        pane=self.panes.get(s.renderer)
        if not pane:return
        live=pane.BuildUpdatedCache(self.lean)
        if not rid(live) or rid(live)!=rid(pane):return
        page=parse_page(live)
        if not page:return
        self.pages[s.renderer]=page
        return replace(s,inbox=(),contacts=(),preview='',offscreen=False)
    def scan(self):
        items,hosts=sources()
        for mapping in (self.targets,self.retry,self.panes,self.pages,self.folders,self.roots):
            for k in list(mapping):
                if k not in items:mapping.pop(k,None)
        samples=[];errors=0
        for h,(host,pid,hidden) in items.items():
            try:
                shot=self.snapshot(h,host,pid,hidden)
                if shot:
                    shot.folder=self.folders.get(h,'')
                    samples.append(shot)
            except Exception:
                self.targets.pop(h,None)
                self.retry[h]=time.monotonic()+.75
                errors+=1
        samples.sort(key=lambda s:(s.minimized,s.hwnd!=u.GetForegroundWindow()))
        # When a parked renderer has no unique corresponding QQ top-level window,
        # permit reading, never send from a detached/ambiguous session.
        for s in samples:
            if not s.hwnd or sum(o.hwnd==s.hwnd for o in samples)>1:s.editor=False
        return samples,len(hosts),errors

    def matches(self,snap):
        if not snap.hwnd or (not snap.list_only and (not snap.editor or not snap.title)):return False
        pair=sources()[0].get(snap.renderer)
        return bool(pair and pair[:2]==(snap.hwnd,snap.pid))

    def resolve(self,snap):
        if snap.list_only or not self.matches(snap):return
        # A full binding before writing. For the second check rebuild the same
        # three live subtrees, without copying unrelated contacts and messages.
        if self.recheck and self.recheck[0] is snap:
            _,main,head,area=self.recheck
            self.recheck=None
            main=main.BuildUpdatedCache(self.brief)
            if role(main)!='main':return
            head=head.BuildUpdatedCache(self.raw)
            area=area.BuildUpdatedCache(self.raw)
        else:
            target=self.locate(snap.renderer)
            if not target:return
            main,head,area,_=target
            self.last_bound=(snap,main,head,area)
        if titleof(head)!=snap.title or not rid(main) or rid(main)!=snap.identity:return
        editor,button=composer(area)
        if not editor or not button:return
        val=editor.GetCurrentPattern(10002).QueryInterface(it.IUIAutomationValuePattern)
        invoke=button.GetCurrentPattern(10000).QueryInterface(it.IUIAutomationInvokePattern)
        if not val or not invoke or val.CurrentIsReadOnly:return
        return editor,button,val,invoke,head,main

    def choose(self,snap,contact,cancelled=lambda:False,*,go_back=False):
        from inbox import find_list,parse_page,folder_header,ASSISTANT,text
        if not self.matches(snap) or (not go_back and (not contact or contact[0]==snap.title)):
            return False,'当前会话已变化，请重新选择'
        try:
            with QuietWindow(snap) as window:
                tree=self.api.ElementFromHandle(snap.renderer).BuildUpdatedCache(self.raw)
                pair=find_area(tree)
                if snap.list_only:
                    if pair:return False,'当前会话已变化'
                    pane,page=find_list(tree,None)
                    if not pane or rid(pane)!=snap.identity:return False,'列表已变化'
                else:
                    if not pair or rid(pair[0])!=snap.identity:return False,'当前会话已变更'
                    pane,page=find_list(tree,pair[0])
                old=self.targets.get(snap.renderer)
                if not old or (not snap.list_only and titleof(old[1].BuildUpdatedCache(self.raw))!=snap.title):return False,'当前会话已变化'
                back=folder_header(tree,pane)
                if (ASSISTANT if back else '')!=snap.folder:return False,'QQ 列表已切换'
                if go_back:
                    if not back or not self.matches(snap) or cancelled():return False,'已停止返回主列表'
                    action=back.GetCurrentPattern(10000).QueryInterface(it.IUIAutomationInvokePattern)
                    if not window.activate():return False,'请在 Koto 中重新点击返回'
                    if text(back.BuildUpdatedCache(self.raw))!='返回' or not window.ready() or cancelled():
                        return False,'QQ 列表已变化'
                    action.Invoke()
                    time.sleep(.15);window.return_input()
                    return True,'正在核对主列表'
                cell=page.lookup(contact[0]) if page else None
                if not cell:return False,'会话不在当前列表或名称重复'
                # IDs may have changed during virtualization. Rebind by the unique title
                # in the newly loaded page, then verify both node IDs again before invoke.
                fresh=parse_page(pane.BuildUpdatedCache(self.raw))
                again=fresh.lookup(contact[0]) if fresh else None
                if not again or again.entry.token!=cell.entry.token:return False,'列表正在变化，请重新选择'
                if cancelled():return False,'已取消切换'
                if not self.matches(snap) or not window.activate():return False,'请在 Koto 中重新点击会话'
                if not window.ready() or (again.label.CurrentName or '').strip()!=name(again.label):return False,'名称已变化'
                invoke=again.body.GetCurrentPattern(10000).QueryInterface(it.IUIAutomationInvokePattern)
                if not window.ready():return False,'窗口已改变'
                if cancelled():return False,'已取消切换'
                invoke.Invoke()
                time.sleep(.15);window.return_input()
            return True,'正在核对所选会话'
        except Unavailable as exc:return False,str(exc)
        except Exception:return False,'切换结果待确认，请核对会话名'
        finally:
            self.targets.pop(snap.renderer,None)
            self.retry.pop(snap.renderer,None)

    def send(self,snap,text):
        if not text.strip() or len(text)>2000 or '\x00' in text:return 'blocked','请输入 1 至 2000 个字符'
        if snap.list_only or snap.ambiguous or not self.matches(snap):return 'blocked','QQ 会话未连接或同名，已保留草稿'
        try:
            with QuietWindow(snap) as window:
                if window.armed and not until(lambda:snap.renderer in renderers(snap.hwnd,snap.pid),.8):
                    return 'blocked','QQ 未加载当前会话，未发送'
                return self.write_verified(snap,text,window)
        except Unavailable as exc:return 'blocked',str(exc)

    def write_verified(self,snap,text,window=None):
        bound=self.resolve(snap)
        if not bound:return 'blocked','会话或输入区已变更，请在 QQ 确认收件人'
        editor,button,val,invoke,head,main=bound
        def norm(value):return (value or '').replace('\r\n','\n').replace('\r','\n').replace('\xa0',' ').rstrip('\n')
        if norm(val.CurrentValue).strip('\u200b\ufeff') or joined(editor) or any(n.CachedControlType==50006 for n in walk(editor)):
            return 'blocked','QQ 输入框已有草稿，未覆盖、未发送'
        if titleof(head.BuildUpdatedCache(self.raw))!=snap.title:return 'blocked','会话已改变，未发送'
        if not self.matches(snap) or norm(val.CurrentValue):return 'blocked','会话或输入框已变化，未发送'
        if window and not window.activate():return 'blocked','窗口已切换或 QQ 未就绪，未发送'
        if norm(val.CurrentValue) or titleof(head.BuildUpdatedCache(self.raw))!=snap.title:
            return 'blocked','会话或输入框已变化，未发送'
        if window and not window.ready():return 'blocked','窗口已切换，未发送'
        try:val.SetValue(text)
        except Exception:
            # Some QQ versions report a COM error before the edit is applied. Never repeat the write.
            pass
        if window:window.return_input()
        for _ in range(9):
            time.sleep(.055)
            if window and not window.ready():return 'blocked','窗口已切换，未发送，请核对 QQ 草稿'
            if norm(val.CurrentValue)==norm(text) and button.CurrentIsEnabled:break
        else:return 'blocked','文字或发送按钮未就绪，请在 QQ 核对草稿'
        # Re-acquire the UIA subtree after the edit. No blind Enter, no mouse or clipboard.
        self.recheck=getattr(self,'last_bound',None)
        try:second=self.resolve(snap)
        finally:self.recheck=None
        if not second:return 'blocked','会话发生变化，未点击发送，请核对 QQ 草稿'
        e2,b2,v2,i2,h2,m2=second
        if not rid(editor) or rid(e2)!=rid(editor) or norm(v2.CurrentValue)!=norm(text) or not b2.CurrentIsEnabled:
            return 'blocked','草稿校验未通过，未发送，请检查 QQ'
        if not self.matches(snap) or norm(v2.CurrentValue)!=norm(text):
            return 'blocked','会话或文字发生变化，未发送'
        if window and not window.activate():return 'blocked','焦点已变化，未发送，请核对 QQ 草稿'
        if norm(v2.CurrentValue)!=norm(text) or titleof(h2.BuildUpdatedCache(self.raw))!=snap.title or (window and not window.ready()):
            return 'blocked','会话或文字发生变化，未发送'
        # This is the sole commit point. Never retry an uncertain result.
        i2.Invoke()
        if window:window.release()
        for _ in range(7):
            time.sleep(.16)
            if not norm(v2.CurrentValue):
                return 'accepted','QQ 已接收发送操作'
        return 'unknown','已点击发送，结果待确认。请检查 QQ，勿重复发送'

u.ShowWindowAsync.argtypes=[w.HWND,c.c_int]
def switch_window(hwnd,minimize):
    if hwnd in qq_windows(True):
        u.ShowWindowAsync(hwnd,(6 if u.GetForegroundWindow()==hwnd else 7) if minimize else 9)
        return True
    return False
def restore_chat(known=0):
    windows=qq_windows(True)
    candidates=[h for h in windows if u.IsIconic(h)]
    if known in candidates:return switch_window(known,False)
    if len(candidates)==1:return switch_window(candidates[0],False)
    return False
