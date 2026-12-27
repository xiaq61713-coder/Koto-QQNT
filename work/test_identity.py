import sys,time,tempfile,json
from pathlib import Path
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_source import Msg,AVATAR,UNPLACED,BUBBLE
from stream_identity import IdentityBook,room_key
from local_cache import Cache,protect
from dataclasses import replace
from unittest.mock import patch
import stream_view as sv
from PySide6.QtWidgets import QDialog,QApplication,QLineEdit
from PySide6.QtCore import QTimer
def row(i,name='朝霞',own=False,rank=UNPLACED):
    return Msg(str(10000000000000000+i),name,'never-persist-this-body',own,side_rank=rank)
with tempfile.TemporaryDirectory() as tmp,patch('stream_identity.owner',return_value=127):
    path=Path(tmp)/'saved.dpapi'
    def open_book():
        cache=Cache(path);cache.enable(True)
        return IdentityBook(cache)
    scope=1,'群甲'
    key=room_key(scope[1],True)
    b=open_book()
    mine=row(1,own=True,rank=AVATAR);other=row(2,'日出',False,AVATAR)
    a=b.apply(scope,True,(mine,other,row(3)))
    assert [e.own for e in a]==[True,False,True]
    b.cache.flush(True)
    blob=path.read_bytes();assert '朝霞'.encode() not in blob and b'never-persist' not in protect(blob,True)
    b=open_book()
    assert b.apply(scope,True,(row(9),))[0].own
    assert b.apply((2,'群甲'),True,(row(1),row(4)))[1].own
    assert not b.apply((2,'群甲'),True,(row(6),))[0].own
    assert not b.apply((1,'群乙'),True,(row(1),))[0].own
    assert not b.apply(scope,False,(row(1),))[0].own
    assert b.apply(scope,True,(row(1,rank=BUBBLE),))[0].own
    assert not b.cache.dirty
    print('PASS DPAPI reload, exact ID, same group, changed window, cross-room isolation, no new message bodies')
    dup=row(4,'朝霞',False,AVATAR)
    assert not b.apply(scope,True,(mine,dup,row(5)))[-1].own
    b.cache.flush(True);b=open_book()
    assert not b.apply(scope,True,(row(8),))[0].own
    assert b.apply(scope,True,(row(1),))[0].own
    b.configure('阿雪',key,'群名片')
    assert b.apply((1,'群乙'),True,(row(7,'阿雪'),))[0].own
    assert b.apply(scope,True,(row(7,'群名片'),))[0].own
    assert not b.apply(scope,True,(row(7,'阿雪'),))[0].own
    assert not b.apply(scope,True,(row(7,'群名片',False,AVATAR),))[0].own
    b.reset();b.cache.flush(True)
    b=open_book();assert not b.rooms and not b.nickname
    for i in range(105):b.apply((1,str(i)),True,(mine,))
    b.apply(scope,True,tuple(row(i,'U',True,AVATAR) for i in range(1,320)))
    assert len(b.rooms)==96 and len(b.rooms[key]['ids'])==160
    b.cache.flush(True);b=open_book();assert len(b.rooms)==96
    print('PASS duplicates, explicit names, reset, 96-room and 160-message caps')
    b.cache.enable(False);b.configure('name');b.cache.flush(True);assert not path.exists()
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    with patch.object(sv,'Cache',side_effect=lambda:Cache(path)):
        c=sv.Controller(app);c.timer.stop();c.feed.stop.set();c.feed.wake.set();c.feed.thread.join(2)
        try:
            c.current=(1,'群甲',(),(),());c.view.list.group=True
            c.edit_identity()
            dialog=c.settings_window
            assert dialog.pages.currentIndex()==2
            dialog.nick.setText('春风');dialog.local.setText('青松')
            c.current=(1,'群乙',(),(),())
            dialog.accept()
            assert c.identity.nickname=='春风' and c.identity.rooms[key]['manual']=='青松' and c.identity_dirty
        finally:c.finish()
    b=open_book();assert b.nickname=='春风' and b.rooms[key]['manual']=='青松'
    print('PASS disabled cache, Qt edit/save/reload using isolated test file')
