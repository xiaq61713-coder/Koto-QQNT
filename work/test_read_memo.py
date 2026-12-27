"""Test incremental reads on synthetic UIA nodes. Never opens QQ."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
import stream_source as s
from unittest.mock import patch,Mock
from types import SimpleNamespace as NS
from contextlib import ExitStack
pane=0,90,640,460
win=0,0,960,700
def row(i):
    uid=str(i+12345678901234567)
    n=NS(CachedAutomationId=uid,box=(0,i*48,640,i*48+48))
    n.BuildUpdatedCache=Mock(return_value=n)
    return n
def message(n,mid,media,box):
    media.append(n)
    return s.Msg(n.CachedAutomationId,'user','text',True)
a,b,c,d,e=(row(i) for i in range(5))
box=NS(kids=[a,b,c],box=pane,CachedAutomationId='')
box.BuildUpdatedCache=Mock(return_value=box)
main=NS(kids=[box],CurrentBoundingRectangle=NS(left=0,top=90,right=640,bottom=460))
r=Mock()
head=Mock();head.BuildUpdatedCache.return_value='room'
bind=main,head,None
memo=s.ReadMemo()
with ExitStack() as stack:
    parse=Mock(side_effect=message)
    for key,val in dict(frame=lambda h:win,bounds=lambda x:x.box,children=lambda x:x.kids,
        message=parse,group_header=lambda el:True,titleof=lambda el:el,u=NS(GetDpiForWindow=lambda _:96)).items():
        stack.enter_context(patch.object(s,key,val))
    items=memo.read(main,pane,[])
    assert parse.call_count==3
    data=1,'room',win,pane,items
    memo.remember(data,2,False)
    def probe():return memo.probe(r,1,bind,2,[],[])
    assert probe() is data and parse.call_count==3
    assert not memo.probe(r,1,bind,1,[],[])
    head.BuildUpdatedCache.return_value='changed'
    assert not probe()
    head.BuildUpdatedCache.return_value='room'
    main.CurrentBoundingRectangle.right=750
    assert not probe()
    main.CurrentBoundingRectangle.right=640
    box.kids=[b,a,c]
    assert not probe()
    box.kids=[b,c,d]
    nxt=probe();assert nxt and nxt[-1][-1].uid==d.CachedAutomationId
    assert parse.call_count==4 and not c.BuildUpdatedCache.called and d.BuildUpdatedCache.call_count==1
    assert probe() is nxt
    box.kids=[b,c,d,e]
    assert probe()[-1][-1].uid==e.CachedAutomationId
    assert parse.call_count==5
    box.kids=[b,c,d,e,e]
    assert not probe()
    box.kids.pop();memo.until=time.monotonic()-1
    assert not probe()
    print('PASS unchanged 0 reparses, new tail 1 reparse, virtual list shift, duplicate, reorder, generation, title, resize, expiry')
