"""All data is synthetic. Feed is stopped before supplying mock handles."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
from unittest.mock import patch
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(3)
assert not c.feed.thread.is_alive()
v=c.view;tl=v.list;fx=tl.motion;fx.enabled=True
v.setAttribute(Qt.WA_DontShowOnScreen);v.resize(425,418);v.show()
def spin(s):
    until=time.monotonic()+s
    while time.monotonic()<until:app.processEvents();time.sleep(.004)
spin(.06)
rows=tuple(Msg(str(i),'ユキ','' if i==4 else 'おはよう！',False,2 if i==4 else 0) for i in range(21))
c.current=(v.handle,'mock',frame(v.handle),frame(v.handle),rows)
c.rows=rows;tl.scope=c.current[:2];tl.present(rows,True)
def scan():
    global now
    now+=.12;c.scan_photos(now)
now=time.monotonic()+1
bar=tl.verticalScrollBar()
assets=c.feed.assets
try:
    scan();scan();scan();assert not c.photo_job and not tl.visible_pictures()
    y=tl.starts[4]+21+8
    bar.setValue(y-tl.viewport().height()+2);spin(.03)
    assert set(tl.visible_pictures())=={('4',0)}
    scan();assert not c.photo_job
    tl.latest();scan();scan();scan();assert not c.photo_job
    bar.setValue(tl.starts[4]-84);spin(.06)
    assert set(tl.visible_pictures())=={('4',0),('4',1)}
    scan();scan();assert not c.photo_job
    scan();job=c.photo_job
    assert job and job is c.feed.job and job.action[0]=='image' and job.visible_images=={('4',0),('4',1)}
    assert fx.timer.isActive() and fx.dots
    img=v.grab().toImage();img.save('work/load_picture.png')
    spin(.19);assert v.grab().toImage()!=img
    scan();assert job is c.photo_job
    tl.latest();scan();assert job.cancel.is_set()
    job.done.set();c.finish_photo(now);assert not c.photo_job and not v.paging
    bar.setValue(tl.starts[4]-84);spin(.04)
    scan();scan();scan();job=c.photo_job
    key=('4',job.action[2]);other=('4',1-key[1])
    image=default_face(8).scaled(228,228)
    saved=bar.value()
    assets.updates.put((tl.scope+('p',)+key,image,False));assets.drain()
    job.done.set();c.finish_photo(now);tl.present(rows)
    assert key in fx.photos and fx.flow and bar.value()==saved
    spin(.29)
    assert key not in tl.visible_pictures() and not fx.photos and bar.value()==saved
    v.grab().save('work/photo_loaded.png')
    # Visit the remaining picture, including the case where only a clipped image exists.
    bar.setValue(tl.starts[4]+80)
    assets.updates.put((tl.scope+('p',)+other,image,True));assets.drain();tl.present(rows);spin(.24)
    scan();scan();scan();job=c.photo_job
    assert job and job.action[2]==other[1]
    job.done.set();c.finish_photo(now);assets.drain();spin(.18)
    assert other in tl.photo_failed and not fx.timer.isActive()
    now+=12;scan();scan();scan();assert not c.photo_job
    tl.latest();scan();bar.setValue(tl.starts[4]+80);scan();scan();scan()
    assert c.photo_job and other not in tl.photo_failed
    job=c.photo_job
    c.load(('image',rows[4],other[1]))
    assert c.job and c.feed.job is job and job.cancel.is_set()
    job.done.set();c.finish_photo(now);assert c.feed.job is c.job
    c.job=None;c.feed.job=None
    c.waiting=True;scan();scan();scan();assert not c.photo_job
    c.waiting=False;tl.selected={};scan();scan();scan();assert not c.photo_job
    tl.selected=None;c.feed.hwnd=v.handle
    c.feed.popups=(v.handle,(('flyout',(10,10,110,110)),))
    assert c.feed.popups
    scan();scan();scan();assert not c.photo_job
    c.feed.popups=();v.hide();scan();scan();scan();assert not c.photo_job and not fx.timer.isActive()
    print('PASS image-level visibility, debounce, motion, single worker, cancel, cached, anchor, partial, retry, preemption, guards')
finally:c.finish()
