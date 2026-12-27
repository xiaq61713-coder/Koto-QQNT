"""Synthetic structural UIA nodes only. No QQ or IME input."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from types import SimpleNamespace as NS
from unittest.mock import patch
from stream_source import Feed
from stream_popups import FloatingPanels
import stream_popups as sp
from stream_geometry import local,calibration,mapped
from stream_view import QApplication,Panel,Qt,QPoint,frame,Controller

class Node:
    def __init__(self,box,*kids,role='',typ=50026):
        self.box=box;self.kids=kids;self.tag=role;self.CachedControlType=typ
    def BuildUpdatedCache(self,req):
        assert self.tag not in ('main','navigation','textbox')
        return self.kids

app=QApplication([])
local.fix=calibration((460,145,2162,1221),(459,144,2729,1580))
assert mapped((1071,328,2361,1272))==(918,282,1886,990)
assert mapped((1111,839,1635,1363))==(948,665,1341,1059)
assert calibration((0,0,800,600),(0,0,800,601)) is None
assert calibration((0,0,800,600),(0,0,800,800)) is None
local.fix=None
v=Panel(NS(load=lambda:None,toggle=lambda:None))
v.setAttribute(Qt.WA_DontShowOnScreen)
v.resize(648,488);v.show();app.processEvents()
pane=frame(v.handle);l,t,r,b=pane
root=(l-350,t-120,r+220,b+235)
def fly(rect):return Node(rect,role='application',typ=50032)
side=fly((r+2,t,r+200,b));nav=fly((l-240,t,l,b+100))
chat=Node(pane,role='main')
candidate=(l+18,b-324,l+304,b+11)
extra=(l+353,t+9,r-30,t+135)
probe=FloatingPanels.__new__(FloatingPanels);probe.request=object()
def read(*nodes):
    shell=Node(root,Node((l,t-68,r,t)),nav,Node(root,chat,side),Node((0,0,0,0),*nodes))
    probe.root=Node(root,shell)
    return probe.read(pane)
with patch.object(sp,'bounds',lambda n:n.box),patch.object(sp,'children',lambda n:n),patch.object(sp,'role',lambda n:n.tag):
    assert read()==()
    assert not read(fly(pane),fly((l+3,t+3,r-3,b-3)),fly((0,0,0,0)))
    cuts=read(fly(candidate),Node(extra,typ=50008),fly(candidate))
    assert cuts==(('flyout',candidate),('flyout',extra)),cuts
    assert read(Node(extra))==(('flyout',extra),)
    assert read(Node(candidate,role='textbox'))==()
    assert read(fly(extra))==(('flyout',extra),)
    assert not read()
print('PASS application popup, list, unknown wrapper, simultaneous panels, no message traversal, baseline exclusions')
feed=Feed();feed.hwnd=100;feed.live_binding=(100,None,101)
feed.snap=(100,'demo',root,pane,())
feed.floating=(feed.live_binding,0,(root,pane),time.monotonic()+1,cuts)
assert feed.popups==(100,cuts)
v.expose(feed.popups[1]);app.processEvents()
scale=v.devicePixelRatioF()
assert not v.mask().isEmpty()
assert not v.mask().contains(QPoint(round(110/scale),v.height()-55))
assert v.mask().contains(QPoint(v.width()-22,v.height()//2))
host=NS(view=v,feed=feed)
assert Controller.dismiss_popup(host) and feed.close_request is None
feed.tool_sample=(100,0,time.monotonic()+1,(('editor',extra),))
assert feed.popups[1]==(('editor',extra),('flyout',candidate))
feed.tool_sample=None;feed.paused=True;assert not feed.popups
feed.paused=False;feed.generation+=1;assert not feed.popups
feed.generation=0;feed.snap=(100,'demo',root,extra,());assert not feed.popups
feed.snap=(100,'demo',root,pane,());feed.floating=(feed.live_binding,0,(root,pane),0,cuts)
assert not feed.popups
v.expose(());assert v.mask().isEmpty();v.close()
print('PASS scaled native cutout and restoration, stale epoch/geometry/expiry, no Escape, merge handoff')
