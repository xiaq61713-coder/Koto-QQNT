import sys
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from types import SimpleNamespace as NS
from unittest.mock import patch
from stream_view import *
import stream_source as s,stream_assets as sa
from stream_cards import classify,Card,UNKNOWN
from stream_merge import unchanged
def n(t,v='',box=(0,0,0,0)):return NS(CachedControlType=t,CachedName=v,box=box)
def txt(v):return n(50020,v)
def image(box):return n(50006,'',box)
def read(nodes):
    a=n(50026,'test',(550,100,610,160))
    with patch.object(sa,'walk',side_effect=lambda el:el),patch.object(sa,'bounds',side_effect=lambda p:p.box),patch.object(s,'bounds',side_effect=lambda p:p.box),patch.object(s,'parts',return_value=(a,nodes)):
        media=[]
        row=s.message(NS(CachedAutomationId='12345678901234567'),320,media)
        assert len(media)==1+row.pictures
        return row
img=image((80,10,460,310));icon=image((228,118,312,202))
video=read([img,txt('QQ20000101-1000'),txt('41.mp4'),txt('1.25\u2009MB'),icon,txt('0%'),icon])
assert video.kind=='视频' and video.card.title=='QQ20000101-100041.mp4' and video.card.detail=='1.25 MB · 0%' and video.pictures==0,video
assert read([img,txt('QQ20000101-1100'),txt('14.mp4'),txt('2.35\u2009MB'),icon,icon]).kind=='视频'
assert read([img,icon,icon]).pictures==3
assert read([img,txt('远处的风景')]).src=='远处的风景'
assert read([txt('视频')]).src=='视频'
assert read([txt('我想下载5 MB的东西')]).src=='我想下载5 MB的东西'
assert read([txt('我想看'),txt('视频')]).src=='我想看视频'
assert read([txt('hello.mp4')]).src=='hello.mp4'
assert read([n(50000,'播放语音4秒')]).voice=='播放语音4秒'
pdf=read([txt('项目计划'),txt('书.pdf'),txt('148.36\u2009KB 下载')])
assert pdf.kind=='文档' and pdf.card.title=='项目计划书.pdf' and pdf.card.detail=='148.36 KB'
link=read([txt('https://example.org/path?a=1')])
assert link.kind=='链接' and link.card.title=='example.org'
links=read([txt('参考'),n(50005,'https://example.org/1'),n(50005,'https://example.net/2')])
assert links.kind=='链接' and links.card.title=='参考' and links.card.raw.splitlines()==['https://example.org/1','https://example.net/2']
assert not unchanged(video,pdf)
assert classify([txt('11:30'),txt('甲撤回了一条消息')],system=True).kind=='撤回消息'
assert classify([n(50005,'甲'),txt('拍了拍'),n(50005,'乙')],system=True).kind=='拍一拍'
for tag,expected in [('小程序','小程序'),('转发的聊天记录','聊天记录'),('QQ红包','红包'),('语音消息','语音消息'),('位置','位置分享'),('表情','表情')]:
    assert classify([n(50000,tag)]).kind==expected
assert classify([])==UNKNOWN
print('PASS original dimensions, upload 0%, split names, files, links, multiple images, captions, voice, events and generic cards')
app=QApplication([])
v=Panel(NS(load=lambda:None,toggle=lambda:None))
v.setAttribute(Qt.WA_DontShowOnScreen);v.resize(520,550);v.show();app.processEvents()
tl=v.list;tl.mt=NS(failed=False,answers={});tl.group=False
rows=(video,s.replace(pdf,uid='2',own=False),s.Msg('3','QQ','',card=Card('撤回消息','对方撤回了一条消息')),s.replace(link,uid='4',own=False),s.Msg('5','other','',card=Card('聊天记录','群聊的聊天记录','3 条消息')))
tl.setrows(rows,True);app.processEvents()
assert [r[0][0][0] for r in tl.layoutrows]==['card','card','notice','card','card']
assert not tl.visible_pictures()
tl.original.add(video.uid);tl.setrows(rows);assert tl.layoutrows[0][0][-1][0]=='cn'
tl.original.clear();tl.setrows(rows);app.processEvents();v.grab().save('work/card_preview.png')
v.close()
print('PASS card UI, full text expansion, system notice, no video photo load')
