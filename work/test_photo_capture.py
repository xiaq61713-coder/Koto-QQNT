"""Exercise the real History and Assets path without touching the user's QQ."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
import stream_source as src
import stream_assets as sa
import stream_capture as cap
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
from contextlib import ExitStack
app=QApplication([])
v=Panel(NS(load=lambda:None,toggle=lambda:None))
v.setAttribute(Qt.WA_DontShowOnScreen);v.resize(420,480);v.show();app.processEvents()
tl=v.list;tl.motion.enabled=True;tl.assets=sa.Assets();tl.mt=NS(failed=False,answers={})
h=81;title='test';tl.scope=(h,title)
pane=(18,26,409,511);pos=(0,0,455,640)
rect=lambda x,y,r,b:NS(left=x,top=y,right=r,bottom=b)
rows=tuple(src.Msg(str(i),'test','',False,1) for i in range(3))
snap=(h,title,pos,pane,rows)
tl.present(rows,True)
main=Mock();main.BuildUpdatedCache.return_value=NS(CachedBoundingRectangle=rect(*pane))
els=[]
for j,m in enumerate(rows):
    box=rect(50,40+145*j,184,174+145*j)
    pic=NS(CurrentBoundingRectangle=box,CachedBoundingRectangle=box)
    node=Mock(CachedAutomationId=m.uid,CurrentAutomationId=m.uid,msg=m,pic=pic)
    node.BuildUpdatedCache.return_value=node;els.append(node)
r=NS(lean=1)
def crops(handle,boxes):
    assert handle==h
    return {k:default_face(int(k[3])).scaled(134,134) for k in boxes}
with ExitStack() as ctx:
    def bind(obj,key,new):ctx.enter_context(patch.object(obj,key,new))
    fake=NS(IsWindowVisible=lambda _:True,IsIconic=lambda _:False,GetForegroundWindow=lambda:h)
    bind(src,'u',fake);bind(sa,'u',fake);bind(sa,'frame',lambda _:pos)
    bind(src,'titleof',lambda _:title);bind(src,'role',lambda _:'main')
    bind(src,'walk',lambda _:els);bind(src,'message',lambda n,*_:n.msg)
    bind(src,'parts',lambda n:('test',n));bind(src,'name',lambda n:n)
    bind(src,'images',lambda n:[n.pic]);bind(cap,'crops',crops)
    job=src.History(snap,('image',rows[1],0));job.visible_images={('0',0),('1',0)}
    job.load(r,(main,Mock(),None),tl.assets)
    assert tl.assets.drain()
    tl.present(rows)
    assert set(tl.motion.photos)==job.visible_images
    assert set(tl.visible_pictures())=={('2',0)}
    assert tl.picture(rows[1],0) and tl.picture(rows[0],0) and not tl.picture(rows[2],0)
    job=src.History(snap,('image',rows[2],0));job.visible_images={('2',0)}
    els[2].CurrentAutomationId='bad'
    job.load(r,(main,Mock(),None),tl.assets)
    assert not tl.assets.drain() and not tl.picture(rows[2],0)
print('PASS History -> validated crop -> Assets -> Timeline, nearby batch, changed identity rejected')
v.close()
