import sys,time,statistics
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
app=QApplication([])
class List(Timeline):
    measured=0
    def measure(self,*args):
        self.measured+=1
        return super().measure(*args)
tl=List();tl.setAttribute(Qt.WA_DontShowOnScreen);tl.resize(460,595);tl.show();app.processEvents()
rows=tuple(Msg(str(i),'A','これからもよろしくお願いします。'*(i%5+1)+str(i),i%2==1) for i in range(600))
tl.setrows(rows,True);app.processEvents()
bar=tl.verticalScrollBar()
def anchor():
 i=max(0,bisect.bisect_right(tl.starts,bar.value())-1)
 return i,bar.value()-tl.starts[i]
tl.measured=0
for i in range(110):
 tl.resize(460,490+i)
 assert bar.value()==bar.maximum()
print('height-only measured',tl.measured)
assert tl.measured==0
for bottom in [True,False]:
 if not bottom:bar.setValue(24013)
 old=anchor();tl.measured=0
 costs=[]
 for width in list(range(462,860,6))+list(range(860,390,-5)):
    t=time.perf_counter();tl.resize(width,600)
    costs.append((time.perf_counter()-t)*1000)
    if bottom:assert bar.value()==bar.maximum()
    else:assert (old[0],min(old[1],tl.row_height(tl.layoutrows[old[0]])-1))==anchor(),(old,anchor())
    i=anchor()[0]
    while i<len(rows) and tl.starts[i]-bar.value()<600:
        assert tl.layoutrows[i][1:] == Timeline.measure(tl,rows[i],tl.width_limit())[1:]
        i+=1
 print('bottom',bottom,'mean rows',round(tl.measured/len(costs),1),'p95 resize ms',round(statistics.quantiles(costs,n=20)[-1],2))
 assert tl.measured<25*len(costs)
 time.sleep(.16);app.processEvents()
 assert not tl.reflow.isActive()
 if bottom:assert bar.value()==bar.maximum()
 else:assert old==anchor()
 assert tl.content_height==16+sum(tl.row_height(e) for e in tl.layoutrows)
print('PASS live resize and final scroll anchor')
fit=PaneFit()
def sample(w,h=1270,scale=1):
 left=min(723,w-1153)
 return ((0,0,round(w*scale),round(h*scale)),tuple(round(v*scale) for v in (left,183,w-369,h-309)))
fit.observe(*sample(1640),192)
for w in (1640,1740,1840,1876):assert fit.predict(sample(w)[0],192)==sample(w)[1]
fit.observe(*sample(2140),192)
for dpi in (192,144):
 for w in range(1640,2380):
    frame1,pane=sample(w,1290,dpi/192)
    assert max(abs(x-y) for x,y in zip(fit.predict(frame1,dpi),pane))<=1
print('PASS piecewise layout at 150% and 200%')

# During real manual drags QQ may keep the splitter still, even if an earlier
# programmatic resize used a wider session list.
for w in range(1640,2380):
    win,pane=sample(w)
    assert fit.predict(win,192,243.5)==(487,183,w-369,961)
print('PASS native drag, constant splitter, 740 widths')
