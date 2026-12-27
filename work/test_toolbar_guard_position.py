import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_popups import EditorPanels,toolbar_kind
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
import stream_popups as sp
from stream_source import Msg,Feed
import stream_view as sv
buttons=(('emoji',(390,1220,438,1268)),('snip',(477,1226,489,1256)),('files',(543,1226,555,1256)))
rects=((372,714,1047,1220),(316,940,632,1220),(341,1092,739,1220))
for dpi in (96,120,144,192):
    scale=dpi/96
    convert=lambda z:tuple(round(c*scale/1.5) for c in z)
    g=ToolbarGuard()
    for (kind,box),expected in zip(buttons,rects):
        box=convert(box);expected=convert(expected)
        pt=((box[0]+box[2])//2,(box[1]+box[3])//2)
        g.press(1,pt,[(kind,box)])
        g.release(1,pt,scale,0)
        predicted=g.resolve(1,(),.02)
        assert predicted and max(abs(a-b) for a,b in zip(predicted[0][1],expected))<=3
        actual=(('editor',expected),)
        assert g.resolve(1,actual,.6)==actual and not g.resolve(1,(),.7)
        g.press(1,pt,[(kind,box)]);g.release(1,pt,scale,0)
        assert not g.resolve(1,(),1.0)
        g.press(1,pt,[(kind,box)]);g.release(1,(0,0),scale,0)
        assert not g.resolve(1,(),.1)
assert not toolbar_kind('截图 Ctrl + Alt + A') and not toolbar_kind('文件') and not toolbar_kind('图片')
p=EditorPanels.__new__(EditorPanels);p.editor=Mock();p.shallow='root';p.tools='toolbar'
bar=Mock(CachedControlType=50021,box=(366,1208,2285,1268))
child=Mock(CachedControlType=50009,box=rects[2])
p.editor.BuildUpdatedCache.return_value=[bar];bar.BuildUpdatedCache.return_value=[child]
with patch.object(sp,'children',side_effect=lambda x:x),patch.object(sp,'walk',side_effect=lambda x:x),patch.object(sp,'bounds',side_effect=lambda x:x.box):
    assert p.editor_panels((366,138,2285,1208))==( ('editor',rects[2]), )
f=Feed();f.hwnd=1;f.probe=Mock();f.probe.read.return_value=()
f.tool_sample=(1,0,time.monotonic()+.35,(('editor',rects[0]),))
f.close_request=(f.popups,time.monotonic())
with patch.object(u,'PostMessageW') as post:
    f.scan_popups(1,rects[0]);post.assert_not_called();f.probe.close_editor.assert_not_called()
f.generation+=1;assert not f.popups
print('PASS reservation on release at 4 DPIs, cancel, timeout, nested menu and stale dismiss')
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
w=QWidget(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus)
w.setAttribute(Qt.WA_ShowWithoutActivating);w.setGeometry(2640,45,480,440);w.show();w.raise_();app.processEvents()
h=int(w.winId());x,y,r,b=frame(h);s=u.GetDpiForWindow(h)/96
pane=(x+round(90*s),y+round(60*s),r-30,b-round(128*s))
rows=(Msg('1','A','OK'),Msg('2','B','OK'))
c.feed.hwnd=h;c.feed.snap=(h,'mock',frame(h),pane,rows)
a,d=pane[0]+round(16*s),pane[3]+round(8*s)
c.feed.probe=NS(buttons=(('emoji',(a,d,a+round(32*s),d+round(32*s))),))
try:
 with patch.object(u,'GetForegroundWindow',return_value=h),patch.object(u,'GetAsyncKeyState',return_value=0) as down,patch.object(sv,'cursor',return_value=(a+12,d+12)):
    c.poll();app.processEvents()
    pt=wt.POINT(a+100,d-100)
    root=lambda:u.GetAncestor(u.WindowFromPoint(pt),2)
    print(frame(h),frame(c.view.handle),c.view.isVisible(),pt.x,pt.y,root(),h,c.view.handle,hwnd_class(root()),c.view.cuts);assert root()==c.view.handle
    down.return_value=0x8000;c.poll()
    down.return_value=0;c.poll();app.processEvents()
    assert c.view.cuts and root()==h,(c.view.cuts,root(),h)
    c.feed.popups=(h,(('editor',(a-10,d-200,a+200,d)),));c.poll();app.processEvents()
    assert root()==h
    c.feed.popups=();c.poll();app.processEvents()
    assert not c.view.cuts and root()==c.view.handle
    print('PASS first release tick native Windows hit testing and restore')
finally:c.finish();w.close()
