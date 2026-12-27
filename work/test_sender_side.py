"""Sender assignment and actual Koto row positions. No QQ input needed."""
import sys
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
import stream_source as s
from stream_view import QApplication,Panel,Qt,QPoint
from types import SimpleNamespace as NS
from dataclasses import replace
from unittest.mock import patch

zero=(0,0,0,0)
for origin in (-2560,-600,0,1200):
    for scale in (1,1.25,1.5,2):
        x=lambda offset:origin+round(offset*scale)
        rect=lambda a,b:(x(a),30,x(b),30+x(b-a)-origin)
        pane=(origin,0,x(640),810)
        mid=(pane[0]+pane[2])/2
        with patch.object(s,'bounds',lambda x:x):
            assert s.placement(rect(580,620),zero,mid,pane)==(True,s.AVATAR)
            assert s.placement(rect(20,60),zero,mid,pane)==(False,s.AVATAR)
            assert s.placement(zero,rect(130,572),mid,pane)==(True,s.BUBBLE)
            assert s.placement(zero,rect(68,510),mid,pane)==(False,s.BUBBLE)
            assert s.placement(zero,zero,mid,pane)==(False,s.UNPLACED)
            assert s.placement(rect(298,338),rect(80,560),mid,pane)==(False,s.UNPLACED)
            assert s.placement(rect(650,690),rect(418,572),mid,pane)==(True,s.BUBBLE)
print('PASS edges and long bubbles, missing/invalid geometry, 16 DPI and monitor combinations')
mine=s.Msg('2','A','live',True)
friend=s.Msg('3','B','reply')
unknown=replace(mine,own=False,side_rank=s.UNPLACED)
partial=replace(unknown,side_rank=s.BUBBLE)
old=replace(unknown,uid='1',src='old')
photo=replace(unknown,uid='4',src='',pictures=1)
voice=replace(unknown,uid='5',src='',voice='4秒')
a=s.combine((),(old,mine,friend,photo,voice))
assert [m.own for m in a]==[True,True,False,True,True]
a=s.combine(a,(partial,friend,photo,voice))
assert a[1]==mine and a[-1].own
assert s.combine((partial,), (mine,))==(mine,)
assert s.combine((friend,), (replace(friend,own=True,side_rank=s.BUBBLE),))==(friend,)
assert s.combine((replace(friend,own=True,side_rank=s.BUBBLE),),(friend,))==(friend,)
b=s.combine((unknown,friend,photo),(old,replace(mine,src='preview'),friend),True)
assert b==(replace(old,own=True),mine,friend,replace(photo,own=True))
assert s.combine(b,(unknown,friend,photo))==b
assert s.combine(b,(replace(old,uid='9'),))[0].own==False
assert s.combine(b,(friend,unknown),True)==b
print('PASS same-ID corrections, history overlap with changed content, photos, voice, no cross-chat hints')
dup=replace(friend,sender='A')
assert dup.face!=mine.face
assert [m.own for m in s.resolve_sides((mine,dup,replace(unknown,uid='0',own=True)))]==[True,False,False]
anon=replace(mine,anonymous=True,sender='我')
blind=replace(unknown,anonymous=True,sender='群成员')
assert s.combine((anon,),(blind,))==(anon,)
assert not s.resolve_sides((anon,replace(blind,uid='6')))[1].own
assert not s.resolve_sides((replace(mine,side_rank=s.BUBBLE),photo))[-1].own
print('PASS duplicate names, separate avatar keys, anonymous and low confidence rows')
import stream_assets as assets
pic=NS(CachedControlType=50006,CachedName='图片',box=zero)
body=[pic]+[NS(CachedControlType=50020,CachedName=x,box=zero) for x in ('发送中','IMG_0123.png','照片配文')]
with patch.object(assets,'walk',side_effect=lambda el:el),patch.object(assets,'bounds',side_effect=lambda n:n.box),patch.object(s,'bounds',return_value=zero),patch.object(s,'parts',return_value=(NS(CachedName='A'),body)):
    unplaced=s.message(NS(CachedAutomationId='12345678901234567'),360)
assert unplaced.pictures==1 and unplaced.side_rank==s.UNPLACED
assert s.resolve_sides((mine,unplaced))[1].src=='照片配文'
assert s.resolve_sides((dup,unplaced))[1].src==unplaced.src
assert s.combine((mine,),(replace(unknown,sender='renamed'),))[0].own
print('PASS deferred outgoing image labels and renamed sender')
app=QApplication([])
v=Panel(NS(load=lambda:None,toggle=lambda:None))
v.resize(620,640);v.setAttribute(Qt.WA_DontShowOnScreen);v.show();app.processEvents()
tl=v.list;tl.mt=NS(get=lambda t:t,answers={},failed=False);tl.group=True
tl.present((unknown,friend,photo),True)
assert tl.layoutrows[0][3]>0
tl.present(b)
for i,m in enumerate(b):
    y,w,h=tl.visual_rect(i);top=tl.layoutrows[i][3]
    assert (top==0)==m.own
    x=tl.viewport().width()-61-w//2 if m.own else 68+w//2
    assert tl.bubble_at(QPoint(int(x),int(y+top+h//2)))==m
v.grab()
v.close()
print('PASS corrected Qt bubble locations, group name visibility and right-click hit areas')
