import sys
sys.path.insert(0,'outputs/Koto')
from prism import *
from types import SimpleNamespace as Box
from native_view import Translator
rows=[(0,'远',None),(0,'上',None),(1,'下',None),(1,'底',None)]
assert [s for _,s,_ in prioritize(rows)]==list('上下远底')
mt=Translator(Cache());mt.update([Span('当前',(),False,True)],('上','下','当前'))
assert mt.wanted==('当前','上','下')
a=np.full((360,400,4),255,np.uint8)
cv2.putText(a,'test',(22,134),cv2.FONT_HERSHEY_SIMPLEX,.75,(0,0,0,255),2)
packet=(1,(0,0),a,now());st=Box(latest=packet)
sc=Scene(0,(0,0,400,360),(0,60,400,360),())
title=title_key(packet,sc)
n=Box(CurrentName='上',CurrentBoundingRectangle=Box(left=0,top=0,right=0,bottom=0))
assert incoming(n,'上',sc,st,title) is None
n.CurrentBoundingRectangle=Box(left=20,top=105,right=100,bottom=145)
g=incoming(n,'上',sc,st,title)
assert g.locate(gray(region(packet,sc)))==43
n.CurrentName='替换';assert incoming(n,'上',sc,st,title) is None
n.CurrentName='上';a[22,30,:]=0
assert incoming(n,'上',sc,st,title) is None
print('PASS queue, zero bounds, entering, recycled node and title change')
# Exercise the real worker loop with a synthetic zero-bounds element.
import prism
a[22,30,:]=255
hidden=Box(left=0,top=0,right=0,bottom=0)
shown=n.CurrentBoundingRectangle;n.CurrentBoundingRectangle=hidden
st.h=123
class FakeCapture:
    anchors=[]
    reads=0
    def read(self,h,fn,rows):
        FakeCapture.reads+=1;rows.append((0,'上',n));return sc
    def reset(self):pass
prism.Capture=FakeCapture
prism.frame=lambda h:sc.window
reader=ReaderThread();reader.source=st;reader.start()
try:
    until=now()+1
    while not reader.result and now()<until:time.sleep(.002)
    assert reader.result[4]==('上',) and not reader.result[2]
    time.sleep(.07)
    n.CurrentBoundingRectangle=shown
    start=now();reader.motion=start;st.latest=(2,(0,0),a,start)
    while not reader.result[2] and now()-start<.5:time.sleep(.001)
    assert reader.result[2] and FakeCapture.reads==1
    print('PASS appeared before second tree scan, synthetic delay ms',round((now()-start)*1000,2))
finally:reader.done.set();reader.join()
