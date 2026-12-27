"""Synthetic QQ scroll driver. No real chat, input or Windows event is used."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
import stream_source as src
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
from contextlib import ExitStack

app=QApplication([]);app.setQuitOnLastWindowClosed(False)
class Pages:
    def __init__(self,total,end,padding=0,stuck=False):
        self.rows=tuple(src.Msg(str(i),'User','OK') for i in range(total))
        self.end=end;self.pad=padding;self.stuck=stuck
        self.moves=[];self.title='same';self.active=1
        self.pane=(0,0,400,500)
        self.GetForegroundWindow=lambda:self.active
        self.GetDpiForWindow=lambda h:96
        self.GetAncestor=lambda *_:1
        self.WindowFromPoint=lambda *_:1
        self.IsWindowVisible=lambda _:True
        self.IsIconic=lambda _:False
        self.bound=(self,NS(BuildUpdatedCache=lambda r:self.title),None)
    def current(self):return self.rows[max(0,self.end-16):self.end]
    def move(self,down):
        self.moves.append(down)
        if self.stuck:return
        self.end=min(len(self.rows),max(min(len(self.rows),16),self.end+(8 if down else -8)))
    def PostMessageW(self,h,msg,delta,xy):
        assert h==1 and msg==0x20a
        self.move(bool(delta&0x80000000));return 1
    def BuildUpdatedCache(self,r):
        last=500-self.pad if self.end==len(self.rows) else 912
        els=[]
        for i,m in enumerate(self.current()):
            y=last-(len(self.current())-i)*54
            el=NS(box=(0,y,395,y+54),msg=m,CachedAutomationId=m.uid)
            down=i!=0
            el.GetCurrentPattern=lambda p,d=down:NS(QueryInterface=lambda it:NS(ScrollIntoView=lambda:self.move(d)))
            els.append(el)
        return NS(box=self.pane,els=els)
    def run(self,latest=False,mismatch=False,change=False,allow_background=False,known=()):
        snap=(1,'same',self.pane,self.pane,self.current())
        if mismatch:self.title='other'
        job=src.History(snap);job.latest_only=latest;job.known_rows=known
        if allow_background:job.background_ok=lambda host:host==1
        with ExitStack() as ctx:
            for key,value in dict(u=self,frame=lambda h:self.pane,bounds=lambda e:e.box,
                    message=lambda n,*_:n.msg,walk=lambda m:m.els,titleof=lambda x:x,
                    role=lambda _: 'main',it=NS(IUIAutomationScrollItemPattern=None)).items():
                ctx.enter_context(patch.object(src,key,value))
            def spin(t):
                if change:self.active=2
            ctx.enter_context(patch.object(src,'time',NS(sleep=spin,monotonic=time.monotonic)))
            job.load(NS(lean=True),self.bound,Mock())
        self.output=[]
        while not job.output.empty():self.output.append(job.output.get())
        assert all('请先回到' not in s for s,items in self.output)
        return job

multiple=Pages(380,380)
multiple.run()
batch=multiple.output[-1][1]
multiple.run(known=batch)
extended=multiple.output[-1][1]
assert len(extended)>=len(batch)+100 and multiple.end==380
assert extended==multiple.rows[-len(extended):]
assert combine((batch[-1],),batch)==batch
notice=src.Msg('notice','QQ','')
assert combine(batch,(batch[-3],notice,batch[-1]))==batch[:-2]+(notice,batch[-1])
print('PASS repeated history, fresh prefix and in-place recall',len(batch),len(extended))
p=Pages(188,144,padding=19);j=p.run()
assert p.end==188 and not p.moves[0] and p.moves[-1]
assert len(p.output[-1][1])>=100 and j.forward[-1].uid=='187',p.output[-1][0]
assert '已补入' in p.output[-1][0] and '箭头' not in p.output[-1][0]
print('PASS history from middle, stitched newer pages, padded tail',len(p.moves))
v=Pages(9,9,209);v.run()
assert '暂时没有' in v.output[-1][0] and '箭头' not in v.output[-1][0]
v=Pages(1,1,270);v.run(latest=True)
assert '已回到' in v.output[-1][0]
v=Pages(188,188,0);v.run()
assert v.end==188 and len(v.output[-1][1])>=100
v=Pages(180,95);v.run(latest=True)
assert v.end==180 and all(v.moves) and '已回到' in v.output[-1][0]
v=Pages(145,66,stuck=True);v.run(latest=True)
assert len(v.moves)<=8 and '未能' in v.output[-1][0]
v=Pages(149,75);v.run(change=True)
assert len(v.moves)==1
v=Pages(149,75)
try:v.run(mismatch=True)
except RuntimeError:pass
else:raise AssertionError('expected mismatch')
assert not v.moves
print('PASS single, short, exact, down-only, stalled, focus loss and changed chat')
v=Pages(160,112,padding=16);v.run(change=True,allow_background=True)
assert v.end==160 and v.active==2 and len(v.output[-1][1])>=100
with patch.object(src.u,'GetForegroundWindow',return_value=2):
    for action,expect in [(None,True),('image',True),('voice',False),('menu',False)]:
        test=src.History((1,'same',v.pane,v.pane,v.current()),(action,v.rows[0],0) if action else None)
        test.background_ok=lambda host:host==1
        assert test.reading(1)==expect
print('PASS background history and restoration, no background voice/menu')
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
try:
    c.view.setAttribute(Qt.WA_DontShowOnScreen);c.view.resize(480,530);c.view.show();app.processEvents()
    h=c.view.handle;c.rows=j.snap[-1];c.current=(h,)+j.snap[1:]
    c.view.list.scope=c.current[:2];c.view.list.setrows(c.rows,True)
    j.snap=c.current
    c.rows=combine(c.rows,p.output[-1][1],True)
    assert c.accept_newer(j) and c.rows[-1].uid=='187'
    assert all(int(y.uid)-int(x.uid)==1 for x,y in zip(c.rows,c.rows[1:]))
    c.view.list.present(c.rows)
    bar=c.view.list.verticalScrollBar();bar.setValue(10)
    with patch.object(u,'GetForegroundWindow',return_value=h):
        c.view.jump.click()
        assert c.job and c.job.latest_only and c.feed.job is c.job
        assert bar.value()==bar.maximum()>10
    print('PASS joined history and latest with no gaps; toolbar scrolls both lists')
finally:c.finish()
