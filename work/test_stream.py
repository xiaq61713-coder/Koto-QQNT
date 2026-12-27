import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
def spin(t):
 end=time.monotonic()+t
 while time.monotonic()<end:app.processEvents();time.sleep(.005)
if '--live' in sys.argv:
 c=Controller(app);spin(3.4)
 try:
  print('visible',c.view.isVisible(),len(c.rows),c.view.width(),c.view.height(),c.view.handle,c.tray.toolTip(),flush=True)
  if c.view.isVisible():
   print('bounds',frame(c.view.handle),c.current[3],c.view.list.verticalScrollBar().maximum(),flush=True)
   assert frame(c.view.handle)==c.current[3]
   c.toggle();assert not c.view.isVisible();c.toggle();spin(.35);assert c.view.isVisible()
   if '--history' in sys.argv:
    c.load()
    for i in range(50):
     spin(1)
     print(i,c.note,'total',len(c.rows),'window',c.job.window if c.job else 0,'parked',c.job.parked if c.job else None,'visible',c.view.isVisible(),flush=True)
     if not c.job:break
 finally:c.finish()
else:
 c=Controller(app);c.timer.stop()
 try:
  v=c.view;v.resize(394,575);v.setAttribute(Qt.WA_DontShowOnScreen);v.show();spin(.15)
  rows=tuple(Msg(str(i),'朋友','你好' if i%2 else '明日は駅で会いましょう。'*4,i%3==1) for i in range(200))
  tl=v.list;tl.setrows(rows[-100:],True);spin(.12)
  bar=tl.verticalScrollBar();assert bar.value()==bar.maximum()>3000
  bar.setValue(1503)
  def anchor():
   i=bisect.bisect_right(tl.starts,bar.value())-1
   return tl.rows[i].uid,bar.value()-tl.starts[i]
  old=anchor()
  tl.setrows(combine(tl.rows,rows[:125],True));assert anchor()==old
  new=rows+(Msg('201','友人','こんにちは'),);tl.setrows(new);assert anchor()==old and tl.new==1
  v.grab().save('work/stream_sample.png');tl.latest();assert bar.value()==bar.maximum() and not tl.new
  print('PASS history prepend, live append, anchor, unread, render, bottom')
 finally:c.finish()
