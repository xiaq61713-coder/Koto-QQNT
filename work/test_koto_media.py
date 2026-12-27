import sys
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
import stream_source as src

from unittest.mock import Mock,patch
from types import SimpleNamespace
app=QApplication([])
v=Panel(SimpleNamespace(load=lambda:None,toggle=lambda:None))
v.resize(555,605);v.setAttribute(Qt.WA_DontShowOnScreen);v.show();app.processEvents()
tl=v.list;tl.mt=SimpleNamespace(failed=False,answers={})
tl.scope=(100,'test');tl.assets=src.Assets()
photo=default_face(5).scaled(170,170)
assert not photo.isNull()
key=tl.scope+('p','2',0)
tl.assets.updates.put((key,photo,False));assert tl.assets.drain()
rows=(src.Msg('1','夏天','おはよう！'),src.Msg('2','夏天','',False,1),src.Msg('3','我','とてもかわいいね。',True),src.Msg('4','青空','',False,0,'语音4秒'),src.Msg('5','青空','',False,1))
tl.setrows(rows,True);v.status.setText('5 条');app.processEvents()
v.grab().save('work/media_sample.png')
events=[]
tl.media.connect(lambda *args:events.append(args))
def click(uid):
 app.processEvents()
 r=next(r for r,k,m,j in tl.hits if m.uid==uid)
 tl.mousePressEvent(SimpleNamespace(button=lambda:Qt.LeftButton,position=lambda:QPointF(r.center())));app.processEvents()
click('2');assert tl.zoom and not events
click('2');assert not tl.zoom
click('5');assert events.pop()==('image',rows[4],0)
click('4');assert events.pop()==('voice',rows[3],0)
tl.assets.updates.put((key,photo,True));tl.assets.drain()
click('2');assert events.pop()==('image',rows[1],0)
job=History(None,('voice',rows[3],0))
button=Mock(CurrentName='语音4秒');pattern=button.GetCurrentPattern.return_value.QueryInterface.return_value
node=Mock(CurrentAutomationId='4')
def attempt(same=True):return job.handle_media(100,'test',None,node,None,None,lambda:same)
with patch.object(src,'parts',return_value=(Mock(CachedName='青空'),node)),patch.object(src,'audio',return_value=(button,'语音4秒')),patch.object(src,'u') as lib:
 lib.GetForegroundWindow.return_value=100
 attempt(False);node.CurrentAutomationId='5';attempt()
 node.CurrentAutomationId='4';lib.GetForegroundWindow.return_value=200;attempt()
 lib.GetForegroundWindow.return_value=100;button.CurrentName='语音5秒';attempt()
 pattern.Invoke.assert_not_called()
 button.CurrentName='语音4秒';attempt();pattern.Invoke.assert_called_once()
 job.cancel.set();attempt();pattern.Invoke.assert_called_once()
print('PASS zoom, partial, missing photo, voice click, mismatch, cancel, mock play')
