"""Exercise Koto on generated conversations only. No QQ actions or real clipboard writes."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_cards import Card
from stream_source import Msg,History
import stream_source as src
from stream_tools import *
from unittest.mock import patch,Mock
from types import SimpleNamespace as NS
def click(widget,button,pos):
    for step in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease):
        e=QMouseEvent(step,QPointF(pos),QPointF(widget.mapToGlobal(pos)),button,button if step==QEvent.MouseButtonPress else Qt.NoButton,Qt.NoModifier)
        QApplication.sendEvent(widget,e)

app=QApplication([]);app.setQuitOnLastWindowClosed(False)
c=Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
v=c.view;tl=v.list;v.setAttribute(Qt.WA_DontShowOnScreen);v.resize(490,580);v.show()
def spin(ms=60):
    until=time.monotonic()+ms/1000
    while time.monotonic()<until:app.processEvents();time.sleep(.003)
spin()
mt=NS(get=lambda q: {'明天见':'また明日'}.get(q),failed=False,answers={})
tl.mt=mt;tl.group=True;tl.motion.enabled=False
file=Msg('pdf','小林','',card=Card('文档','会议记录.pdf','124 KB','PDF','会议记录.pdf'),stamp='昨天 13:28')
video=Msg('movie','美咲','',True,card=Card('视频','video.mp4','1.25 MB','MP4','video.mp4'))
link=Msg('site','林','',card=Card('链接','example.org','https://example.org/','URL','https://example.org/'))
rows=(Msg('time','小田','明天见',stamp='昨天 13:15'),file)+tuple(Msg(str(i),'里香','OK',i%2==1) for i in range(18))+(video,link,Msg('pending','小田','一起去玩吗？',stamp='21:52'))
scope=(v.handle,'test')
c.current=scope+(frame(v.handle),frame(v.handle),rows);c.rows=rows;tl.scope=scope
tl.present(rows,True);spin()
try:
    assert [a[0] for a in tl.layoutrows[-1][0]]==['pending']
    assert tl.layoutrows[-1][3]==49
    assert all(web_url(x) is None for x in ['file:///C:/test.exe','javascript:alert(1)','https://foo@bar.com','https://site\\evil','https://foo/a\nb','http:missing'])
    assert web_url(link.card.raw).host()=='example.org'
    mixed=Msg('mix','小田','请看（https://example.org/a_(b)），还有 https://example.net/p?q=2。')
    urls=message_links(mixed)
    assert urls==('https://example.org/a_(b)','https://example.net/p?q=2'),urls
    box=Links(v,urls);box.setAttribute(Qt.WA_DontShowOnScreen)
    assert box.text.toPlainText()==urls[0]
    box.options.setCurrentIndex(1);assert box.text.toPlainText()==urls[1];box.reject()
    with patch.object(QDesktopServices,'openUrl',return_value=True) as browser:
        c.visit(scope,mixed,urls[0]);c.visit(scope,link,urls[1]);c.visit(('other','room'),link,link.card.raw)
        browser.assert_not_called()
        c.visit(scope,link,link.card.raw)
        browser.assert_called_once_with(web_url(link.card.raw))
    s=c.search;s.setAttribute(Qt.WA_DontShowOnScreen)
    with patch.object(c,'mt',mt):v.find.click();spin()
    assert s.isVisible() and s.results.count()==len(rows)
    for term,want in [('明天见','time'),('また明日','time'),('小林 会议','pdf'),('１２４ kb','pdf'),('13:28','pdf')]:
        s.term.setText(term);spin(130)
        assert s.results.count()==1 and s.results.currentItem().data(Qt.UserRole)==want,term
    s.term.clear();s.type.setCurrentText('视频');assert s.results.count()==1
    s.type.setCurrentText('文件');s.pick();spin()
    assert tl.focus_id=='pdf' and 1 in tl.visible_indices()
    assert tl.bubble_at(QPoint(100,tl.starts[1]-tl.visual_offset()+54))==file
    tl.latest();spin()
    def hit(kind,key):
        return next(r for r,k,m,j in tl.hits if k==kind and (j if k=='action' else m.uid)==key)
    click(tl.viewport(),Qt.LeftButton,pos=hit('card','site').center());spin()
    assert 'site' in tl.original and hit('action','web')
    v.grab().save('work/reader_actions.png')
    with patch.object(c,'open_media') as issue:
        click(tl.viewport(),Qt.LeftButton,pos=hit('action','locate').center())
        issue.assert_called_once_with('locate',link,0)
    assert transcript((file,video),{'movie','pdf'}).index('pdf')<transcript((file,video),{'movie','pdf'}).index('mp4')
    print('PASS text and translation search, time, filters, jump, pending dots, safe URLs, inline actions, ordered copy')
    pic=default_face(3).scaled(130,160);tl.zoom=pic;tl.zoom_scale=1.
    wheel=NS(pixelDelta=lambda:QPoint(),angleDelta=lambda:QPoint(0,120),position=lambda:QPointF(128,122),accept=lambda:None)
    tl.wheelEvent(wheel);spin();assert tl.zoom_scale>1
    tl.mousePressEvent(NS(button=lambda:Qt.LeftButton,position=lambda:QPointF(88,97)))
    tl.mouseMoveEvent(NS(position=lambda:QPointF(105,137)));spin()
    tl.mouseReleaseEvent(NS(button=lambda:Qt.LeftButton));assert tl.zoom
    tl.zoom=None
    v.resize(256,410);spin(180);assert v.width()<=260 and v.find.isVisible(),v.width()
    v.grab().save('work/reader_narrow.png')
    print('PASS zoom, pan, narrow toolbar')
    testjob=History(c.current,('locate',file,0));testjob._reader=NS(lean=1)
    body=NS(box=(220,210,380,304));node=Mock(CurrentAutomationId=file.uid)
    box=(190,170,570,630)
    with patch.object(src,'parts',return_value=(None,body)),patch.object(src,'bounds',side_effect=lambda n:n.box),patch.object(src,'message',return_value=file),patch.object(src.u,'GetForegroundWindow',return_value=v.handle):
        c.job=testjob
        def back(_):
            v.reveal(testjob.revealed)
            assert v.original_area and not v.mask().contains(QPoint(120,200))
            assert v.mask().contains(v.return_read.geometry().center())
            v.return_read.click();return testjob.resume.is_set()
        with patch.object(testjob.resume,'wait',side_effect=back):
            assert testjob.handle_media(v.handle,'demo',None,node,box,None,lambda:True)=='已返回日语阅读'
        assert not testjob.revealed and not v.original_area and v.mask().isEmpty()
        node.CurrentAutomationId='other'
        assert testjob.handle_media(v.handle,'demo',None,node,box,None,lambda:True)=='会话已变化'
        assert not node.GetCurrentPattern.called
    print('PASS locate only verified message, native pane mask, return, stale ID rejected')
    c.job=None
finally:c.finish()
