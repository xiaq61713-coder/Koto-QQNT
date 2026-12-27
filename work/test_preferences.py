"""Reader preferences end to end, no actual QQ data or changes to user settings."""
import sys,time,tempfile
from pathlib import Path
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
import stream_view as sv
from stream_view import *
from stream_source import Msg
from stream_settings import Settings,Swatch,Switch
from unittest.mock import patch
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
def spin(n=80):
    stop=time.monotonic()+n/1000
    while time.monotonic()<stop:app.processEvents();time.sleep(.003)
def save(d,name):
    spin();d.grab().save('work/settings_'+name+'.png')
def start():
    c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
    v=c.view;v.setAttribute(Qt.WA_DontShowOnScreen);v.resize(500,540);v.show();spin()
    rows=tuple(Msg(str(i),'A','こんにちは！',bool(i%2),stamp='12:00') for i in range(24))
    c.current=(v.handle,'春日散步社',frame(v.handle),frame(v.handle),rows)
    c.rows=rows;tl=v.list;tl.scope=c.current[:2];tl.group=True;tl.setrows(rows,True)
    return c
with tempfile.TemporaryDirectory() as temp,patch.object(prefs,'FILE',Path(temp)/'reader.json'),patch.object(sv,'Cache',side_effect=lambda:Cache(Path(temp)/'cache')):
    prefs.FILE.write_text('{"width":true,"size":901,"avatar":"ss","dual":true,"color":-2,"gap":0}')
    assert prefs.load()==prefs.Preferences(dual=True)
    prefs.FILE.write_text('invalid')
    assert prefs.load()==prefs.Preferences()
    c=start();v=c.view;tl=v.list
    try:
        d=Settings(c);d.setAttribute(Qt.WA_DontShowOnScreen);d.resize(876,596);d.show()
        assert d.values()==prefs.Preferences()
        save(d,'look')
        assert d.preview.rows and d.preview.width()>235
        for i,title in enumerate(('look','reading','identity')):
            d.nav[i].click();spin();print(title,d.pages.currentWidget().verticalScrollBar().maximum())
            if i:save(d,title)
        d.resize(760,480)
        for i in range(3):
            d.select(i);spin()
            print('small',i,d.size(),d.pages.currentWidget().horizontalScrollBar().maximum())
            assert d.pages.currentWidget().horizontalScrollBar().maximum()==0
        d.select(0);d.resize(876,596)
        d.findChildren(Swatch)[2].click()
        assert d.values().color==2 and d.preview.style_options.color==2 and c.options.color==0
        d.findChildren(QSlider)[0].setValue(19)
        assert d.preview.layoutrows[0][0][0][1].font().pixelSize()==19
        d.nav[1].click();d.findChildren(Switch)[0].click()
        assert d.values().dual and d.preview.dual
        d.reset.click();assert not d.values().dual and d.values().size==19
        d.select(0);d.reset.click();assert d.values()==prefs.Preferences()
        d.assign(replace(d.values(),avatar=10,radius=16,color=2,size=17,gap=12,width=80))
        save(d,'purple');d.cancel.click()
        assert c.options==prefs.Preferences() and prefs.FILE.read_text()=='invalid'
        print('PASS cancel, live changes, per-page reset, corruption protection')
        v.settings.click();spin()
        d=c.settings_window;assert d and d.isVisible()
        assert c.open_settings() is d
        values=prefs.Preferences(size=19,width=80,radius=18,avatar=3,gap=24,color=1,compact=True,animation='off',history=50,photos=False,dual=True,times=False,qq_faces=False)
        d.assign(values);d.nick.setText('春风');d.local.setText('海边')
        tl.verticalScrollBar().setValue(tl.starts[5]+8)
        d.apply.click();spin()
        assert c.settings_window is None and c.options==values and prefs.load()==values
        assert tl.verticalScrollBar().value()==tl.starts[5]+8
        assert v.compare.isChecked() and not tl.motion.enabled and not c.animations.isChecked()
        assert not v.brand.isVisible() and tl.dual and tl.style_options==values
        assert tl.layoutrows[0][3]==21
        assert tl.layoutrows[0][0][0][1].font().pixelSize()==19
        assert tl.row_height(tl.layoutrows[1])==max(40,tl.layoutrows[1][2])+24
        assert c.identity.nickname=='春风'
        assert '春风' not in prefs.FILE.read_text() and '海边' not in prefs.FILE.read_text()
        assert c.identity.rooms['g:春日散步社']['manual']=='海边'
        with patch.object(c,'submit'):
            c.load();assert c.job.target_count==50;c.job=None
        with patch.object(tl,'visible_pictures',side_effect=AssertionError):
            c.scan_photos(time.monotonic()+2)
        print('PASS settings in reader, scroll position, photo pause, history count, name storage isolation')
    finally:c.finish()
    c=start()
    try:
        assert c.options==values and c.view.list.dual and not c.view.list.motion.enabled
        d=c.open_settings();d.inputs['size'](22)
        c.view.compare.click();c.animations.trigger()
        assert d.values()==replace(values,size=22,animation='on',dual=False)
        d.reject()
        assert prefs.load()==replace(values,animation='on',dual=False)
        for width in (250,290,320,420):
            c.view.resize(width,430);spin()
            assert c.view.width()==width and c.view.back.geometry().right()<width
        print('PASS restart, tray sync, narrow toolbar')
    finally:c.finish()
