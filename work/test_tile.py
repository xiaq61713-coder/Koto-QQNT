import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg,Assets
from types import SimpleNamespace
app=QApplication([])
tl=Timeline();tl.setAttribute(Qt.WA_DontShowOnScreen);tl.resize(470,740)
tl.show();app.processEvents();tl.mt=SimpleNamespace(failed=False,answers={})
tl.assets=Assets()
tl.assets.store[('p','2',0)]=default_face(1).scaled(440,247)
rows=[Msg('1','小石','どうしましょう？',True),Msg('2','海','',False,1),Msg('3','木','',True,0,'语音4秒'),Msg('4','山','そうですね。'*7,False)]
tl.setrows(rows,True)
def render(dpr):
 w,h=tl.viewport().width(),tl.viewport().height()
 pic=QImage(round(w*dpr),round(h*dpr),QImage.Format_RGB32)
 pic.fill(QColor(BG))
 pic.setDevicePixelRatio(dpr);tl.viewport().render(pic)

 return bytes(pic.constBits()),list(tl.hits)
for dpr in [1,2,1.5]:
 direct,hits=render(dpr)
 tl.interaction(True)
 cached,again=render(dpr)
 assert hits==again and len(again)==2
 assert tl.tiles and tl.tile_bytes<=6*1024**2
 print('dpr',dpr,'pixel diff fraction',sum(i!=j for i,j in zip(cached,direct))/len(cached),'bytes',tl.tile_bytes)
 for width in [460,440,380,301,297,310,342,410,520,470]:
  tl.resize(width,740);pix,again=render(dpr)
  assert tl.tile_bytes<=6*1024**2
  assert len(again)==2
  for rect,*rest in again:assert tl.viewport().rect().contains(rect)
 tl.interaction(False)
 assert not tl.tiles and tl.tile_bytes==0
 time.sleep(.06);app.processEvents();new,hits=render(dpr)
 assert new==direct and tl.width_limit()==tl.text_width
print('PASS media, geometry, final layout, cache cleanup')
