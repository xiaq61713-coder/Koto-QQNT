import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
from types import SimpleNamespace
from unittest.mock import patch
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
v=c.view;tl=v.list
v.resize(450,525);v.show()
def spin(s):
 t=time.monotonic()+s
 while time.monotonic()<t:app.processEvents();time.sleep(.005)
spin(.12)
h=u.GetForegroundWindow()
m=Msg('1','test','你好');rows=(m,Msg('2','other','OK',True))
c.current=(h,'scope',frame(h),frame(v.handle),rows);c.rows=rows
tl.scope=c.current[:2];tl.setrows(rows,True);spin(.08)
menu=c.context_menu
try:
 pt=QPoint(90,50)
 assert tl.bubble_at(pt)==m
 event=SimpleNamespace(position=lambda:QPointF(pt),button=lambda:Qt.RightButton,accept=lambda:None)
 tl.mousePressEvent(event);tl.mouseReleaseEvent(event);spin(.12)
 pos=tl.viewport().mapToGlobal(pt)
 print('click',pos,'menu',menu.geometry(),'visible',menu.isVisible(),'actions',[a.text() for a in menu.actions()])
 assert menu.isVisible() and (pos-menu.pos()).manhattanLength()<=4
 assert not c.job
 menu.close()
 for screen in app.screens():
    bounds=screen.availableGeometry()
    for anchor in (bounds.center(),bounds.bottomRight()-QPoint(6,6)):
        c.show_actions(m,anchor);spin(.09)
        print('edge',bounds,anchor,menu.geometry())
        assert menu.isVisible() and bounds.adjusted(-2,-2,2,2).contains(menu.geometry())
        menu.close();spin(.04)
 with patch.object(c,'load') as run,patch.object(u,'GetForegroundWindow',return_value=h):
    c.choose_action((h,'wrong'),m,'转发');spin(.05);run.assert_not_called()
    c.choose_action(tl.scope,m,'转发');spin(.05)
    run.assert_called_once_with(('menu',m,'转发'))
    c.choose_action(tl.scope,m,'删除');spin(.05);assert run.call_count==1
 print('PASS anchor, placement, command binding and scope')
finally:c.finish()
