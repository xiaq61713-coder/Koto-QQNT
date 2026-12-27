import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
from types import SimpleNamespace
from unittest.mock import patch
app=QApplication([])
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
v=c.view;tl=v.list
v.resize(412,590);v.setAttribute(Qt.WA_DontShowOnScreen);v.show();app.processEvents()
rows=tuple(Msg(str(i),'ユキ' if i%2 else '私','おはよう！' if i%3 else '今日はいい天気ですね。',i%2==0) for i in range(40))
h=v.handle
c.rows=rows;c.current=(h,'sample',frame(h),frame(h),rows);tl.scope=c.current[:2]
tl.setrows(rows,True);app.processEvents()
try:
 c.choose_action(tl.scope,rows[-1],'多选');app.processEvents()
 assert c.running and not c.job and list(tl.selected)==['39'] and v.selection.isVisible() and not v.merge.isEnabled()
 def pick(i):
    pt=QPointF(100,tl.starts[i]-tl.verticalScrollBar().value()+29)
    e=SimpleNamespace(position=lambda:pt,button=lambda:Qt.LeftButton,accept=lambda:None)
    tl.mousePressEvent(e)
 pick(37);app.processEvents()
 assert v.merge.isEnabled() and len(tl.selected)==2
 v.grab().save('work/koto_multi_sample.png')
 tl.verticalScrollBar().setValue(0);app.processEvents();pick(0)
 assert list(tl.selected)==['39','37','0']
 pick(0);assert len(tl.selected)==2
 with patch.object(u,'GetForegroundWindow',return_value=h):
    c.merge_selection();assert c.job and [m.uid for m in c.job.chosen]==['37','39']
    assert not v.merge.isEnabled() and tl.locked and c.running
    c.cancel_selection();assert c.job.cancel.is_set()
 c.job=None;c.clear_selection()
 assert not v.selection.isVisible() and not tl.locked and tl.selected is None
 c.choose_action(tl.scope,rows[-1],'多选');c.current=(h,'different',frame(h),frame(h),rows)
 with patch.object(u,'GetForegroundWindow',return_value=h):
    c.select_message(rows[1]);assert tl.selected is None and not c.job
 print('PASS select, deselect, order, preserve scroll, no native toggle, cancel, scope change')
finally:c.finish()
