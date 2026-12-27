"""QQ's virtual conversation list. Scanning only uses ScrollIntoView on list rows."""
from dataclasses import dataclass,field,replace
from collections import Counter
import time,re
from qq_access import children,walk,name,role,rid,it

@dataclass(frozen=True)
class Entry:
    title:str
    preview:str=''
    clock:str=''
    unread:str=''
    muted:bool=False
    token:tuple=field(default=(),compare=False)
    duplicate:bool=False
    draft:bool=False
    cached:bool=False
    @property
    def enabled(self):return bool(self.token) and not self.duplicate

@dataclass
class Cell:
    entry:Entry
    body:object
    label:object
    y:int|None
    height:int

@dataclass
class Page:
    cells:list
    height:int
    @property
    def first(self):return self.cells[0]
    @property
    def last(self):return self.cells[-1]
    def top(self):return self.first.y is not None and abs(self.first.y)<=3
    def bottom(self):
        e=self.last
        return e.y is not None and (abs(e.y+e.height-self.height)<5 or (self.top() and e.y+e.height<=self.height+3))
    def lookup(self,title):
        found=[c for c in self.cells if c.entry.title==title]
        if len(found)==1 and found[0].entry.enabled:return found[0]
    def visible(self,c):
        return c.y is not None and c.y>=-2 and c.y+c.height<=self.height+2

BADGE=re.compile(r'未[读讀]|未読|unread',re.I)
MUTE=re.compile(r'免打扰|免打擾|静音|通知オフ|muted',re.I)
def text(el):
    return ''.join(n.CachedName or '' for n in walk(el) if n.CachedControlType==50020).strip()
def parse_row(row,top):
    ch=children(row)
    if len(ch)!=1 or row.CachedControlType!=50026:return
    body=ch[0];parts=children(body)
    if len(parts)!=2 or body.CachedControlType!=50026 or any(n.CachedControlType!=50026 for n in parts):return
    col=children(parts[1])
    if len(col)<2 or col[0].CachedControlType!=50020:return
    i=1
    while i<len(col) and col[i].CachedControlType==50020:i+=1
    if i>=len(col) or col[i].CachedControlType!=50026:return
    title=''.join(x.CachedName or '' for x in col[:i]).strip()
    if not title:return
    label=col[0]
    stamp=text(col[i]);unread='';muted=False;preview=''
    # QQ places unread markers either next to, or inside, the preview container.
    # Only parse an accessibility label on a control. Never interpret message text as a badge.
    def content(n):
        nonlocal unread,muted
        if n.CachedControlType==50020:return n.CachedName or ''
        a=name(n)
        if BADGE.search(a):
            count=re.search(r'(\d{1,7}\+?)',a)
            unread=count.group(1) if count and count.group(1)!='0' else '•'
            return ''
        if MUTE.search(a):muted=True;return ''
        return ''.join(content(x) for x in children(n))
    content(parts[0])
    for j,node in enumerate(col[i+1:]):
        item=content(node)
        if not j:preview=item.strip()
    draft=bool(re.match(r'^[【\[]?(草稿|下書き|draft)',preview,re.I))
    # Do not show unsent text in the list.
    if draft:preview='[草稿]'
    token=(title,rid(body),rid(label)) if rid(body) and rid(label) else ()
    b=body.CachedBoundingRectangle
    return Cell(Entry(title,preview,stamp,unread,muted,token,False,draft),body,label,b.top-top if b.bottom>b.top else None,b.bottom-b.top)

def parse_page(pane):
    b=pane.CachedBoundingRectangle
    cells=[r for n in children(pane) if (r:=parse_row(n,b.top))]
    if not cells:return
    counts=Counter(c.entry.title for c in cells)
    for cell in cells:
        if counts[cell.entry.title]>1:cell.entry=replace(cell.entry,duplicate=True)
    return Page(cells,b.bottom-b.top)

def find_list(tree,main):
    panes=[]
    for p in walk(tree):
        if p.CachedControlType!=50032 or role(p)!='application':continue
        b=p.CachedBoundingRectangle
        if b.bottom-b.top<160:continue
        if main is not None:
            if b.right>main.CachedBoundingRectangle.left+6:continue
        # A parked renderer reports local bounds on the root but desktop bounds on rows.
        # Require one structurally valid list. Do not mix coordinate origins.
        page=parse_page(p)
        if page:panes.append((p,page))
    return panes[0] if len(panes)==1 else (None,None)

ASSISTANT='群助手'
def folder_header(tree,pane):
    if pane is None or not rid(pane):return None
    # Only the QQ list header with its own Back control qualifies. Ignore
    # mentions of these words in previews, conversation names and chat text.
    for parent in walk(tree):
        if parent.CachedControlType!=50026:continue
        seq=children(parent)
        if len(seq)!=3 or rid(seq[-1])!=rid(pane):continue
        back,caption,_=seq
        if caption.CachedControlType!=50020 or name(caption)!=ASSISTANT:continue
        if back.CachedControlType==50026 and text(back)=='返回' and rid(back):return back

def scroll(cell):
    sc=cell.body.GetCurrentPattern(10017).QueryInterface(it.IUIAutomationScrollItemPattern)
    sc.ScrollIntoView()


class Directory:
    """Maintain a list in QQ order, merging overlapping pages as they load."""
    def __init__(self):
        self.rows={};self.order=[];self.phase='home';self.collected=[]
        self.waiting=None;self.next_run=0;self.complete=False;self.ambiguous=set()
        self.last_page=set()
        self.seeking=None;self.direction=0;self.visited=set();self.failures=0
        self.seek_progress=0;self.last_edges=None
        self.turn=0
        self.repaint=False
    def move(self,cell):
        scroll(cell)
        self.turn+=1
    def ingest(self,page):
        titles=[]
        descending=self.phase=='down' and not self.seeking
        earlier=set(self.collected) if descending else set()
        overlap=False
        for cell in page.cells:
            e=cell.entry
            # A title seen again below the overlap in one downward traversal
            # could belong to a second contact. Runtime IDs are recycled by QQ.
            if e.title in self.last_page:overlap=True
            elif overlap and not page.top() and e.title in earlier:
                self.ambiguous.add(e.title)
            if e.duplicate:self.ambiguous.add(e.title)
            if e.title in self.ambiguous:e=replace(e,duplicate=True)
            self.rows[e.title]=e
            if e.title not in titles:titles.append(e.title)
        shown=set(titles)
        keep=[x for x in self.order if x not in shown]
        indices=[i for i,x in enumerate(self.order) if x in shown]
        i=0 if page.top() else min(indices) if indices else len(keep)
        self.order=keep[:i]+titles+keep[i:]
        if descending:
            self.last_page=shown
            self.collected.extend(x for x in titles if x not in earlier)
    def publish(self,s):
        s.inbox=tuple(self.rows[x] for x in self.order)
        s.contacts=tuple(e.token for e in s.inbox if e.enabled)
        s.list_status='sync' if self.phase in ('home','down','up') else 'ready' if self.complete else 'partial'
        if any(e.cached for e in s.inbox):s.list_status='cached'
        if not s.offscreen:s.list_status='partial'
        s.ambiguous=s.title in self.ambiguous
        if s.ambiguous:s.editor=False
    def restart(self):
        self.phase='home';self.waiting=None;self.collected=[];self.visited.clear()
    def step(self,page,direction):
        # The QQ list can momentarily shrink before the next page is populated.
        # Never infer end-of-list simply because the first and last IDs recur.
        now=time.monotonic()
        self.repaint=False
        cell=page.first if direction<0 else page.last
        if (page.top() if direction<0 else page.bottom()):
            self.waiting=None;return 'end'
        if self.waiting:
            d,title,ts,attempts=self.waiting
            if d==direction and cell.entry.title==title:
                # QQ first exposes just the previous overlap (7-8 rows). Its
                # next render fills the missing rows. Don't scroll twice.
                if attempts==1 and now-ts>=.23 and cell.y is not None:
                    self.repaint=True
                    self.waiting=(d,title,now,2)
                    return 'wait'
                if now-ts<.8:return 'wait'
                if attempts>=9:self.waiting=None;return 'stuck'
                self.waiting=(direction,title,now,attempts+1)
                self.move(cell);return 'wait'
            self.waiting=None
        self.move(cell)
        self.waiting=(direction,cell.entry.title,now,1)
        return 'wait'
    def tick(self,page,can_scroll):
        self.ingest(page)
        if not can_scroll:return
        now=time.monotonic()
        if self.phase=='idle' and now>=self.next_run:self.restart()
        if self.phase=='home' and page.top():
            self.phase='down';self.collected=[];self.waiting=None
            self.ingest(page)
        if self.phase=='idle':return
        direction=1 if self.phase=='down' else -1
        try:
            result=self.step(page,direction);self.failures=0
        except Exception:
            self.failures+=1
            self.waiting=None
            if self.failures<6:return
            result='stuck'
        if result=='wait':return
        if self.phase=='down':
            if result=='end':
                # Only discard stale entries after a traversal of both boundaries.
                keep=set(self.collected)
                self.order=[name for name in self.order if name in keep]
                self.rows={name:self.rows[name] for name in self.order}
                self.complete=True
            self.phase='up';self.waiting=None
        else:
            self.phase='idle';self.waiting=None
            # The newest messages usually arrive at the head of the list. Give
            # long lists proportionally more time there between full sweeps.
            self.next_run=now+(max(55,min(1200,len(self.order)*2)) if self.complete else 12)
    def seek(self,page,title):
        # The caller keeps the input locked until the actual QQ title is confirmed.
        if self.seeking!=title:
            self.seeking=title;self.waiting=None;self.visited.clear()
            self.last_edges=None
            if title not in self.order or title in self.ambiguous:return 'lost'
            here=[self.order.index(c.entry.title) for c in page.cells if c.entry.title in self.order]
            self.direction=-1 if here and self.order.index(title)<min(here) else 1
        edges=(page.first.entry.title,page.last.entry.title)
        if self.last_edges!=edges:
            self.last_edges=edges;self.seek_progress=time.monotonic()
        self.ingest(page)
        if title in self.ambiguous:return 'lost'
        cell=page.lookup(title)
        if cell:
            if page.visible(cell):return 'found'
            if self.waiting and self.waiting[:2]==(0,title):
                if time.monotonic()-self.waiting[2]>4:return 'lost'
                return 'wait'
            self.move(cell)
            self.waiting=(0,title,time.monotonic(),1)
            return 'wait'
        answer=self.step(page,self.direction)
        if answer=='wait':return 'wait'
        if answer=='stuck' or self.visited:return 'lost'
        self.visited.add(self.direction)
        self.direction=-self.direction
        self.waiting=None
        return 'wait'
    def finish_seek(self):
        self.seeking=None;self.waiting=None;self.repaint=False;self.phase='up' if self.complete else 'home'
