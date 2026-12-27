"""Independent, message-anchored scrolling surface for the official QQ chat pane."""
import time,bisect,re,ctypes as ct,sys,os
from ctypes import wintypes as wt
from collections import OrderedDict,Counter,deque
from functools import lru_cache
from design import *
from stream_motion import RowMotion,ChangeCover,ActivityLine,ease
from stream_popups import ToolbarGuard
from native_app import u,frame,allow_cache,Cache,cursor
from stream_translate import ChatTranslator as Translator
from native_view import hwnd_class,is_qq,owner
from stream_source import Feed,History,combine,linked,chat_group,resolve_sides
from stream_identity import IdentityBook
from stream_cards import UNKNOWN
from stream_tools import Search,Details,Links,transcript,web_url,message_links
from qq_access import qq_windows
from stream_text import needs,resolve_members
import stream_preferences as prefs
from stream_motion import system_motion
from dataclasses import replace

@lru_cache(maxsize=720)
def wrap(text,width,ja,size=15):
    f=font(size,400,ja)
    lines=QTextLayout(text.replace('\n','\u2028'),f)
    opt=QTextOption();opt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    lines.setTextOption(opt);lines.setCacheEnabled(True)
    lines.beginLayout();y=0;w=0
    while True:
        line=lines.createLine()
        if not line.isValid():break
        line.setLineWidth(width);line.setPosition(QPointF(0,y))
        y+=int(line.height()+2);w=max(w,line.naturalTextWidth())
    lines.endLayout()
    return lines,min(width,int(w+1)),y

from pathlib import Path
import zlib
BLUE='#0099FF'
INK='#171717'
GRAY='#80838A'
BG='#F2F2F2'
QQSTYLE=STYLE+"""
QWidget#panel {background:#F2F2F2}
QPushButton {color:#53565D;background:transparent;border-radius:5px;padding:0 8px}
QPushButton#tool {padding:0}
QPushButton:hover,QPushButton#tool:checked {background:#E3E6EA;color:#1687E0}
QPushButton#primary {background:#0099FF;color:white;border-radius:15px;padding:0 14px}
QPushButton#primary:hover {background:#007DE1}
QScrollBar::handle:vertical {background:#C9C9C9;border-radius:3px;min-height:24px}
"""
ICON_HOME=Path(os.environ['LOCALAPPDATA'])/'KotoQQMirror'/'icons'
ICON_NAMES=('bocchi-1.png','bocchi-2.png','bocchi-3.png','bocchi-4.png',
            'chino.jpg','cocoa.jpg','rize.jpg','syaro.jpg','chiya.jpg')
ICONS=tuple(ICON_HOME/n for n in ICON_NAMES if (ICON_HOME/n).is_file())

@lru_cache(maxsize=16)
def default_face(i):
    if ICONS:
        pic=QImage(str(ICONS[i%len(ICONS)]))
        if not pic.isNull():
            return pic.scaled(100,100,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    # No downloaded art on a fresh installation. Use the bundled app icon.
    return logo(100).toImage()

def rounded(p,rect,pic,r):
    path=QPainterPath();path.addRoundedRect(QRectF(rect),r,r)
    p.save();p.setClipPath(path,Qt.IntersectClip)
    p.drawImage(QRectF(rect),pic);p.restore()

def draw_card(p,rect,card):
    p.save();p.setClipRect(rect,Qt.IntersectClip)
    x,y,w,h=rect.x(),rect.y(),rect.width(),rect.height()
    if card.badge and w>=156:
        color={'视频':'#7965D9','链接':'#208CDA','图片文件':'#30A570','音频文件':'#E48A31',
               '压缩包':'#C88A2A'}.get(card.kind,'#D95550' if card.badge=='PDF' else '#377DD2')
        p.setPen(Qt.NoPen);p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(x,y+3,41,42),8,8)
        p.setPen(Qt.white);p.setFont(font(11 if len(card.badge)<=4 else 9,600))
        p.drawText(QRect(x,y+3,41,42),Qt.AlignCenter,card.badge[:5])
        x+=51;w-=51
    def line(text,dy,size,color,mode):
        p.setFont(font(size));p.setPen(QColor(color))
        text=QFontMetrics(p.font()).elidedText(' '.join(text.split()),mode,w)
        p.drawText(QRect(x,y+dy,w,23),Qt.AlignLeft|Qt.AlignVCenter,text)
    meta=' · '.join(q for q in (card.kind,card.detail) if q)
    if card.title:
        line(card.title,0,14,INK,Qt.ElideMiddle if card.badge and card.badge!='URL' else Qt.ElideRight)
        line(meta,24,12,'#47627A',Qt.ElideRight)
    else:line(meta,12,14,INK,Qt.ElideRight)
    p.restore()

class Timeline(QAbstractScrollArea):
    unread=Signal(int)
    media=Signal(str,object,int)
    actions=Signal(object,QPoint)
    picked=Signal(object)
    command=Signal(object,str)
    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame);self.setFocusPolicy(Qt.NoFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.selected=None;self.locked=False
        self.style_options=prefs.Preferences()
        self.rows=();self.layoutrows=[];self.starts=[];self.original=set()
        self.dual=False;self.new=0;self.mt=None;self.building=False
        self.verticalScrollBar().valueChanged.connect(self.scrolled)
        self.viewport().setAutoFillBackground(False)
        self.viewport().setAttribute(Qt.WA_OpaquePaintEvent)
        self.viewport().setMouseTracking(True)
        self.content_height=0;self.text_width=None;self.resize_anchor=None;self.measured_at=[]
        self.reflow=QTimer(self);self.reflow.setSingleShot(True)
        self.reflow.timeout.connect(self.finish_resize)
        self.interactive=False;self.tiles={};self.tile_bytes=0
        self.dismiss_popup=None;self.right_press=None
        self.assets=None;self.scope=();self.zoom=None;self.hits=[];self.faces=OrderedDict()
        self.motion=RowMotion(self);self.group=True
        self.photo_failed=set();self.last_scroll=0
        self.focus_id=None;self.focus_timer=QTimer(self);self.focus_timer.setSingleShot(True)
        self.focus_timer.timeout.connect(self.clear_focus)
        self.zoom_scale=1.;self.pan=QPointF();self.drag_point=None;self.dragged=False
    def configure(self,options):
        self.motion.reset()
        self.style_options=options
        self.dual=options.dual
        self.setrows(self.rows)
    def clear_focus(self):
        self.focus_id=None;self.viewport().update()
    def find_row(self,uid):
        index=next((i for i,m in enumerate(self.rows) if m.uid==uid),None)
        if index is None:return False
        self.motion.reset();self.zoom=None
        height=self.row_height(self.layoutrows[index])
        self.verticalScrollBar().setValue(self.starts[index]-max(0,(self.viewport().height()-height)//2))
        self.focus_id=uid;self.focus_timer.start(2100);self.viewport().update()
        return True
    def hideEvent(self,e):
        self.motion.reset()
        super().hideEvent(e)
    def visual_offset(self):
        return self.verticalScrollBar().value()-self.motion.offset
    def visible_indices(self):
        offset=self.visual_offset()
        return range(max(0,bisect.bisect_right(self.starts,offset)-1),
                     bisect.bisect_left(self.starts,offset+self.viewport().height()))
    def visual_rows(self):
        rows=self.visible_indices()
        fx=self.motion
        if not fx.flow:return rows
        return range(min(rows.start,fx.first),min(len(self.rows),max(rows.stop,fx.last)))
    def visual_rect(self,i):
        _,w,h,top=self.layoutrows[i]
        y=self.starts[i]-self.visual_offset()
        diff=self.motion.flow.get(self.rows[i].uid)
        if diff:
            a=self.motion.remaining
            y+=round(diff[0]*a);w+=round(diff[1]*a);h+=round(diff[2]*a)
        return y,w,h
    def row_at(self,y):
        if not self.motion.flow:
            return bisect.bisect_right(self.starts,y+self.visual_offset())-1
        for i in self.visual_rows():
            top,_,h=self.visual_rect(i)
            if top<=y<top+max(40,h+self.layoutrows[i][3])+self.style_options.gap:return i
        return -1
    def present(self,rows,reset=False):
        # Animate incoming data only. Geometry changes and user input stay immediate.
        fx=self.motion
        if reset:self.photo_failed.clear()
        if reset or not fx.enabled or not self.isVisible() or self.interactive or self.zoom or not self.rows:
            if reset:fx.reset()
            self.setrows(rows,reset);return
        bar=self.verticalScrollBar()
        pinned=bar.maximum()-bar.value()<=4
        last=self.rows[-1].uid
        old_y=self.starts[-1]-self.visual_offset()
        pending={self.rows[i].uid for i in self.visual_rows()
                 if any(b[0]=='pending' for b in self.layoutrows[i][0])}
        fresh={(uid,j) for h,title,_,uid,j in getattr(self.assets,'fresh',()) if (h,title)==self.scope}
        before={self.rows[i].uid:self.visual_rect(i) for i in self.visual_rows()} if pending or fresh else {}
        self.setrows(rows)
        now=time.monotonic()
        if pinned and rows and last!=rows[-1].uid:
            anchor=next((i for i in range(len(rows)-1,-1,-1) if rows[i].uid==last),None)
            fx.stop_moving()
            if anchor is not None:
                distance=old_y-(self.starts[anchor]-bar.value())
                if 0<distance<self.viewport().height()*.75:
                    fx.distance=fx.offset=distance;fx.slide=now
                for i in range(max(anchor+1,bisect.bisect_right(self.starts,bar.value())-1),len(rows)):
                    fx.arrived[rows[i].uid]=now
        if pending or fresh:
            # Measure once and interpolate only the small set of visible rows.
            # Reserve the final scroll range so the thumb never bounces.
            arrived={i:m.uid for i,m in enumerate(rows) if m.uid in before}
            ready={uid for i,uid in arrived.items() if uid in pending
                   and any(b[0]=='text' for b in self.layoutrows[i][0])}
            fx.resolved.update(dict.fromkeys(ready,now))
            photos={key for key in fresh if key[0] in before}
            fx.photos.update(dict.fromkeys(photos,now))
            self.photo_failed.difference_update(key for key in photos if self.scope+('p',)+key not in self.assets.partial)
            if (ready or photos) and not fx.slide and rows and rows[-1].uid==last:
                fx.flow.clear()
                for i,uid in arrived.items():
                    y,w,h=self.visual_rect(i)
                    oy,ow,oh=before[uid]
                    if (oy,ow,oh)!=(y,w,h):
                        fx.flow[uid]=(oy-y,ow-w,oh-h)
                fx.first=min(arrived);fx.last=max(arrived)+1
                fx.began=now;fx.remaining=1.
        if fx.arrived or fx.resolved or fx.photos:fx.animate()
    def fallback_face(self,m):
        key='@self' if m.own else m.sender
        if key in self.faces:
            self.faces.move_to_end(key)
        else:
            count=max(1,len(ICONS))
            index=zlib.crc32(key.encode())%count
            if len(self.faces)>=384:self.faces.popitem(last=False)
            recent=set(list(self.faces.values())[-(count-1):]) if count>1 else set()
            while index in recent:index=(index+1)%count
            self.faces[key]=index
        return default_face(self.faces[key])
    def picture(self,m,j):
        return self.assets.get(self.scope+('p',m.uid,j)) if self.assets else None
    def partial(self,m,j):
        return self.assets and self.scope+('p',m.uid,j) in self.assets.partial
    def visible_pictures(self):
        # Use the actual image block, not the row or its avatar. Multi-image
        # messages can be much taller than the viewport.
        height=self.viewport().height()
        found=[]
        for i in self.visual_rows():
            m=self.rows[i]
            if not m.pictures:continue
            y,_,h=self.visual_rect(i)
            blocks,_,_,top=self.layoutrows[i]
            for kind,j,dy,bw,bh in blocks:
                if kind!='image':continue
                upper=y+top+8+dy
                lower=min(upper+bh,y+top+h)
                if max(0,upper)>=min(lower,height):continue
                if self.picture(m,j) is not None and not self.partial(m,j):continue
                found.append((abs((upper+lower-height)/2),m,j))
        return {(m.uid,j):m for _,m,j in sorted(found,key=lambda hit:hit[0])}
    def scrolled(self,v):
        self.hits=[]
        if self.building:return
        self.last_scroll=time.monotonic()
        self.motion.stop_moving()
        self.resize_anchor=None
        if v>=self.verticalScrollBar().maximum()-3:
            self.new=0;self.unread.emit(0)
        self.viewport().update()
    def scrollContentsBy(self,*args):self.viewport().update()
    def wheelEvent(self,e):
        if self.zoom:
            delta=e.pixelDelta().y() or e.angleDelta().y()
            old=self.zoom_scale;self.zoom_scale=max(1.,min(8.,old*1.2**(max(-4,min(4,delta/120)))))
            pos=e.position()-QPointF(self.viewport().rect().center())
            self.pan=pos+(self.pan-pos)*(self.zoom_scale/old)
            self.motion.preview=None;self.viewport().update();e.accept();return
        bar=self.verticalScrollBar()
        delta=e.pixelDelta().y() or round(e.angleDelta().y()*.85)
        bar.setValue(bar.value()-delta)
        e.accept()
    def latest(self):
        self.zoom=None;self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())
        self.new=0;self.unread.emit(0);self.viewport().update()
    def finish_resize(self):
        if self.interactive:return
        if self.rows:self.setrows(self.rows)
    def interaction(self,active):
        if self.interactive==active:return
        self.interactive=active
        self.tiles.clear();self.tile_bytes=0
        if active:self.reflow.stop();self.motion.reset()
        else:
            if self.rows and (self.width_limit()!=self.text_width or self.measured_at.count(self.text_width)!=len(self.rows)):
                self.reflow.start(25)
            self.viewport().update()
    def setrows(self,rows,reset=False):
        self.reflow.stop()
        self.tiles.clear();self.tile_bytes=0
        bar=self.verticalScrollBar();bottom=reset or bar.maximum()-bar.value()<=4
        old=bar.value();anchor=None;inset=0
        if not bottom and self.starts:
            i=max(0,bisect.bisect_right(self.starts,old)-1)
            anchor=self.rows[i].uid;inset=old-self.starts[i]
            if self.resize_anchor and self.resize_anchor[0]==i:inset=self.resize_anchor[1]
            if rows and self.rows[-1].uid!=rows[-1].uid:
                idx=next((j for j,m in enumerate(rows) if m.uid==self.rows[-1].uid),None)
                if idx is not None:self.new+=len(rows)-idx-1
        if reset:
            self.original.clear();self.new=0;self.zoom=None;self.clear_focus()
        else:self.original.intersection_update(m.uid for m in rows)
        self.rows=rows;self.starts=[];self.layoutrows=[];self.hits=[];self.resize_anchor=None
        width=self.width_limit()
        y=16;dest=old
        for m in rows:
            self.starts.append(y)
            entry=self.measure(m,width)
            if m.uid==anchor:dest=y+min(inset,self.row_height(entry)-1)
            self.layoutrows.append(entry)
            y+=self.row_height(entry)
        self.text_width=width;self.content_height=y;self.measured_at=[width]*len(rows)
        self.apply_range(bottom,dest)
    def measure(self,m,width):
        options=self.style_options
        ja=self.mt.get(m.query) if m.src and needs(m.query) else m.src
        # A result can arrive between get() and this check. Only an explicit
        # failed result may reveal the fallback, never a newly published answer.
        fail=not ja and (self.mt.failed or self.mt.answers.get(m.query)=='')
        blocks=[];w=0;bh=0
        def add(kind,data,bw,height):
            nonlocal w,bh
            if blocks:bh+=5
            blocks.append((kind,data,bh,bw,height))
            w=max(w,bw);bh+=height
        if m.voice:
            sec=re.search(r'\d+',m.voice)
            sec=int(sec[0]) if sec else 0
            add('voice',str(sec)+'″' if sec else '语音',min(width,92+sec*4),24)
        for j in range(m.pictures):
            pic=self.picture(m,j)
            if pic is not None:
                scale=min(width/pic.width(),300/pic.height(),1.0)
                add('image',j,max(1,round(pic.width()*scale)),max(1,round(pic.height()*scale)))
            else:add('image',j,min(width,149),60)
        if m.card or (not m.src and not blocks):
            card=m.card or UNKNOWN
            if m.sender=='QQ':
                summary='  ·  '.join(s for s in (card.kind,card.title,card.detail) if s)
                lines,tw,th=wrap(summary,width,False,options.size)
                add('notice',lines,tw,th)
            else:
                add('card',card,min(width,292 if card.badge else 245),48)
                if m.uid in self.original:
                    add('actions',None,min(width,292),29)
                    if card.raw:
                        lines,tw,th=wrap(card.raw,width,False,options.size)
                        add('cn',lines,tw,th+6)
        if m.src and not ja and not fail:
            add('pending',None,34,24)
        elif m.src:
            text=ja or '翻译失败'
            lines,tw,th=wrap(text,width,bool(ja),options.size)
            add('text' if ja else 'hint',lines,tw,th)
        if m.src and ja!=m.src and (fail or self.dual or m.uid in self.original):
            cn,cw,ch=wrap(m.src,width,False,options.size)
            add('cn',cn,cw,ch+6)
        top=(21 if self.group and not m.own and blocks[0][0]!='notice' else 0)+(28 if m.stamp and options.times else 0)
        return (blocks,max(40,w+20),bh+16,top)
    def row_height(self,entry):
        return max(40,entry[2]+entry[3])+self.style_options.gap
    def width_limit(self):
        width=self.viewport().width()
        return max(86,min(width-124,width*self.style_options.width//100)-20)
    def apply_range(self,bottom,dest):
        bar=self.verticalScrollBar()
        height=self.viewport().height()
        self.building=True
        before=self.new
        bar.setRange(0,max(0,self.content_height-height))
        bar.setPageStep(height)
        if bottom:dest=bar.maximum();self.new=0
        bar.setValue(dest);self.building=False
        if not self.interactive or self.new!=before:self.unread.emit(self.new)
        self.viewport().update()
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if not self.rows:return
        self.motion.stop_moving()
        bar=self.verticalScrollBar()
        old=bar.value();bottom=bar.maximum()-old<=4
        width=self.width_limit()
        self.hits=[]
        if self.interactive and self.text_width is not None:
            # Keep the same bubble pixels while enough space remains on both
            # sides. Rewrap in steps, then restore exact wrapping on release.
            if abs(width-self.text_width)<48 and self.text_width<=self.viewport().width()-140:
                width=self.text_width
            else:width=max(86,width//24*24)
        if width!=self.text_width or self.reflow.isActive() or (self.interactive and e.size().height()>e.oldSize().height()):
            # Preserve the message at the reading edge. Only wrap the exposed
            # rows now. Unseen rows retain their previous heights until idle.
            n=len(self.rows)
            first=max(0,bisect.bisect_right(self.starts,old)-1)
            if not bottom and not self.resize_anchor:self.resize_anchor=(first,old-self.starts[first])
            order=range(n-1,-1,-1) if bottom else range(first,n)
            remaining=self.viewport().height()+80+(0 if bottom else old-self.starts[first])
            changed=n
            for i in order:
                if self.measured_at[i]==width:entry=self.layoutrows[i]
                else:
                    entry=self.measure(self.rows[i],width)
                    self.measured_at[i]=width
                if self.row_height(entry)!=self.row_height(self.layoutrows[i]):changed=min(i,changed)
                self.layoutrows[i]=entry
                remaining-=self.row_height(entry)
                if remaining<=0:break
            if changed<n:
                y=self.starts[changed]
                for i in range(changed,n):
                    self.starts[i]=y;y+=self.row_height(self.layoutrows[i])
                self.content_height=y
            if not bottom and self.resize_anchor and self.resize_anchor[0]==first:
                old=self.starts[first]+min(self.resize_anchor[1],self.row_height(self.layoutrows[first])-1)
            if self.text_width!=width:
                self.tiles.clear();self.tile_bytes=0
                if not self.interactive:self.reflow.start(110)
            self.text_width=width
        self.apply_range(bottom,old)
    def mouseMoveEvent(self,e):
        if self.zoom and self.drag_point is not None:
            delta=e.position()-self.drag_point
            if self.dragged or delta.manhattanLength()>4:
                self.dragged=True;self.pan+=delta;self.drag_point=e.position()
                self.viewport().update()
            return
        hand=self.selected is not None or self.zoom or any(r.contains(e.position().toPoint()) for r,*_ in self.hits)
        self.viewport().setCursor(Qt.PointingHandCursor if hand else Qt.ArrowCursor)
    def bubble_at(self,point):
        if self.zoom or not self.starts:return
        i=self.row_at(point.y())
        if i<0 or i>=len(self.rows):return
        m=self.rows[i];y,w,h=self.visual_rect(i)
        if self.layoutrows[i][0][0][0]=='notice':
            left=(self.viewport().width()-w)//2
            if left<=point.x()<left+w and y+self.layoutrows[i][3]<=point.y()<y+self.layoutrows[i][3]+h:return m
            return
        y+=self.layoutrows[i][3]
        left=self.viewport().width()-w-61 if m.own else 68
        if left<=point.x()<left+w and y<=point.y()<y+h:return m
    def mouseReleaseEvent(self,e):
        if self.zoom and self.drag_point is not None and e.button()==Qt.LeftButton:
            self.drag_point=None
            if not self.dragged:self.zoom=None
            self.viewport().update();return
        if e.button()==Qt.RightButton:
            press=self.right_press;self.right_press=None
            m=self.bubble_at(e.position().toPoint())
            if m and press==(self.scope,m):
                self.actions.emit(m,self.viewport().mapToGlobal(e.position().toPoint()))
            e.accept();return
        super().mouseReleaseEvent(e)
    def mousePressEvent(self,e):
        self.right_press=None
        if self.dismiss_popup and self.dismiss_popup():
            e.accept();return
        if self.selected is not None:
            if e.button()==Qt.LeftButton and not self.locked:
                y=int(e.position().y());i=self.row_at(y)
                if 0<=i<len(self.rows):
                    top,_,h=self.visual_rect(i)
                    if top+(28 if self.rows[i].stamp and self.style_options.times else 0)<=y<top+max(40,h+self.layoutrows[i][3])+8:self.picked.emit(self.rows[i])
            e.accept();return
        if e.button()==Qt.RightButton and not self.zoom:
            self.right_press=(self.scope,self.bubble_at(e.position().toPoint()))
            e.accept();return
        if self.zoom:
            if self.zoom_scale>1 and e.button()==Qt.LeftButton:
                self.drag_point=e.position();self.dragged=False;return
            self.zoom=None;self.motion.preview=None;self.viewport().update();return
        if e.button()!=Qt.LeftButton:return
        for r,kind,m,j in self.hits:
            if r.contains(e.position().toPoint()):
                if kind=='image' and self.picture(m,j) is not None and not self.partial(m,j):
                    self.zoom_scale=1.;self.pan=QPointF();self.drag_point=None
                    self.zoom=self.picture(m,j);self.viewport().update()
                    if self.motion.enabled and not self.interactive:
                        self.motion.preview=(time.monotonic(),QRect(r));self.motion.animate()
                elif kind=='card':
                    self.motion.stop_moving();self.original.symmetric_difference_update({m.uid})
                    self.setrows(self.rows)
                    if m.uid in self.original:
                        i=self.rows.index(m)
                        start=self.starts[i]+self.layoutrows[i][3]
                        offset=next(b[2] for b in self.layoutrows[i][0] if b[0]=='actions')
                        bar=self.verticalScrollBar()
                        bar.setValue(max(start+offset+48-self.viewport().height(),min(start,bar.value())))
                elif kind=='action':self.command.emit(m,j)
                else:self.media.emit(kind,m,j)
                return
    def mouseDoubleClickEvent(self,e):
        if self.zoom or self.selected is not None:return
        i=self.row_at(int(e.position().y()))
        if 0<=i<len(self.rows) and self.rows[i].src:
            self.motion.stop_moving()
            self.original.symmetric_difference_update({self.rows[i].uid});self.setrows(self.rows)
    def paintEvent(self,e):
        p=QPainter(self.viewport());p.setRenderHint(QPainter.Antialiasing);p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.hits=[]
        try:
            p.fillRect(self.viewport().rect(),QColor(BG))
            self.motion.dots=[]
            width=self.viewport().width()
            for i in self.visual_rows():
                y,w,h=self.visual_rect(i)
                if y>=self.viewport().height() or y+h+self.layoutrows[i][3]<0:continue
                if self.rows[i].uid==self.focus_id:
                    p.fillRect(QRect(0,y-5,width,max(40,h+self.layoutrows[i][3])+10),QColor('#D6ECFE'))
                if self.selected is not None and self.rows[i].uid in self.selected:
                    p.fillRect(QRect(0,y-5,width,max(40,h+self.layoutrows[i][3])+10),QColor('#DFEEFF'))
                if self.selected is None and self.interactive and self.draw_cached(p,i,y,width):continue
                arrival=self.motion.arrived.get(self.rows[i].uid)
                if arrival:p.setOpacity(.18+.82*ease((time.monotonic()-arrival)/.165))
                self.draw_row(p,i,y,width,self.hits)
                if arrival:p.setOpacity(1)
            if self.zoom:
                area=self.viewport().rect().adjusted(12,14,-12,-14)
                size=self.zoom.size().scaled(area.size(),Qt.KeepAspectRatio)
                size=size*self.zoom_scale
                dx=max(0,(size.width()-area.width())/2);dy=max(0,(size.height()-area.height())/2)
                self.pan=QPointF(max(-dx,min(dx,self.pan.x())),max(-dy,min(dy,self.pan.y())))
                dest=QRect(QPoint(),size);dest.moveCenter(area.center()+self.pan.toPoint())
                target,alpha=self.motion.zoom_frame(dest)
                p.fillRect(self.viewport().rect(),QColor(0,0,0,round(220*alpha)))
                p.drawImage(target,self.zoom)
        finally:p.end()


    def draw_row(self,p,i,y,width,hits):
        m=self.rows[i];blocks,w,h,top=self.layoutrows[i]
        options=self.style_options
        if m.stamp and options.times:
            p.setPen(QColor('#80858E'));p.setFont(font(12))
            p.drawText(QRect(0,y,width,22),Qt.AlignCenter,m.stamp)
            y+=28;top-=28
        if blocks[0][0]=='notice':
            p.setPen(QColor('#707780'));blocks[0][1].draw(p,QPointF((width-blocks[0][3])/2,y+8))
            if m.card==UNKNOWN:
                hits.append((QRect((width-w)//2,y,w,h),'action',m,'locate'))
            return
        morph=m.uid in self.motion.flow
        if morph:_,w,h=self.visual_rect(i)
        x=width-w-61 if m.own else 68
        ax=width-53 if m.own else 20
        image=self.assets.get(self.scope+('a',m.face)) if self.assets and options.qq_faces else None
        if image is None:image=self.fallback_face(m)
        rounded(p,QRect(ax,y,40,40),image,options.avatar)
        if self.selected is not None:
            selected=m.uid in self.selected
            cx=ax+34;cy=y+34
            tick=self.motion.ticks.get(m.uid)
            if tick:
                scale=.62+.38*ease((time.monotonic()-tick)/.15)
                p.save();p.translate(cx,cy);p.scale(scale,scale);p.translate(-cx,-cy)
            p.setPen(QPen(QColor('#FFFFFF' if selected else '#AEBBC8'),1.5))
            p.setBrush(QColor(BLUE if selected else '#FFFFFF'))
            p.drawEllipse(QPointF(cx,cy),9,9)
            if selected:
                p.setPen(QPen(Qt.white,2,Qt.SolidLine,Qt.RoundCap))
                p.drawLine(cx-4,cy,cx-1,cy+3);p.drawLine(cx-1,cy+3,cx+5,cy-3)
            if tick:p.restore()
        if top:
            p.setPen(QColor(GRAY));p.setFont(font(13))
            p.drawText(QRect(x,y,width-x-10,18),Qt.AlignVCenter|Qt.AlignLeft,shorten(m.sender,13,width-x-14))
        y+=top
        p.setPen(Qt.NoPen);p.setBrush(QColor(prefs.COLORS[options.color][1] if m.own else '#FFFFFF'))
        p.drawRoundedRect(QRectF(x,y,w,h),options.radius,options.radius)
        if morph:
            p.save();p.setClipRect(QRect(x+4,y+3,w-8,h-6),Qt.IntersectClip)
        for kind,data,dy,bw,bh in blocks:
            l=x+10;t=y+8+dy;rect=QRect(l,t,bw,bh)
            if kind=='image':
                key=(m.uid,data);pic=self.picture(m,data)
                partial=self.partial(m,data)
                if pic is not None:
                    start=self.motion.photos.get(key)
                    if start:
                        # Fit the real aspect ratio inside the expanding bubble.
                        room=QSize(max(1,w-20),max(1,h-16-dy))
                        size=rect.size().scaled(room,Qt.KeepAspectRatio)
                        rect.setSize(size.boundedTo(rect.size()))
                        p.save();p.setOpacity(p.opacity()*ease((time.monotonic()-start)/.18))
                    rounded(p,rect,pic,5)
                    if start:p.restore()
                if pic is None or partial:
                    if key in self.photo_failed or not options.photos:
                        if partial:
                            caption=QRect(l,t+bh-23,bw,23)
                            p.fillRect(caption,QColor(0,0,0,128));p.setPen(Qt.white)
                        else:
                            caption=rect
                            p.setPen(Qt.NoPen);p.setBrush(QColor('#EEF3F8'));p.drawRoundedRect(rect,5,5)
                            p.setPen(QColor('#397BBE'))
                        p.setFont(font(12));p.drawText(caption,Qt.AlignCenter,'点击重试' if key in self.photo_failed else '点击加载图片')
                    else:
                        self.motion.loading_image(p,rect,pic is not None)
                hits.append((rect,kind,m,data))
            elif kind=='card':
                draw_card(p,rect,data)
                hits.append((rect,'card',m,0))
            elif kind=='actions':
                choices=[('原消息','locate'),('详情','detail')]
                if m.card.kind=='链接' and message_links(m):choices.insert(0,('打开链接','web'))
                if bw<170:choices=choices[:2]
                step=bw//len(choices)
                for k,(label,action) in enumerate(choices):
                    area=QRect(l+k*step,t,step-3,bh)
                    p.setPen(Qt.NoPen);p.setBrush(QColor(255,255,255,178) if m.own else QColor('#EFF6FF'))
                    p.drawRoundedRect(area,5,5);p.setPen(QColor('#086BA9'));p.setFont(font(12))
                    p.drawText(area,Qt.AlignCenter,label)
                    hits.append((area,'action',m,action))
            elif kind=='pending':
                self.motion.translation(p,rect,m.own)
            elif kind=='voice':
                p.setPen(QColor(INK));p.setFont(font(15))
                p.drawText(rect.adjusted(0,0,-1,0),Qt.AlignVCenter|Qt.AlignRight,data)
                p.setPen(QPen(QColor('#30353C'),2,Qt.SolidLine,Qt.RoundCap))
                for a in (4,9,14):p.drawArc(QRect(l+3-a,t+12-a,a*2,a*2),-42*16,84*16)
                hits.append((QRect(x,y,w,h),kind,m,0))
            else:
                if kind=='cn':
                    p.setPen(QColor('#D7DFE7'));p.drawLine(l,t,l+w-20,t);t+=6
                start=self.motion.resolved.get(m.uid) if kind=='text' else None
                if start:
                    p.save();p.setOpacity(p.opacity()*(.22+.78*ease((time.monotonic()-start)/.15)))
                p.setPen(QColor(INK if kind=='text' else '#717A85'));data.draw(p,QPointF(l,t))
                if start:p.restore()
        if morph:p.restore()
    def draw_cached(self,p,i,y,width):
        if self.rows[i].stamp or self.layoutrows[i][0][0][0]=='notice':return False
        # Cache only the bubble, name and avatar, never the window background.
        # Incoming and outgoing rows slide independently along their own edge.
        dpr=p.deviceTransform().m11()
        m=self.rows[i];entry=self.layoutrows[i]
        key=(i,dpr)
        tile=self.tiles.get(key)
        if tile is None:
            tw=min(width,entry[1]+88 if m.own else max(243,entry[1]+76))
            if not m.own and len(m.sender)>10:tw=width
            th=self.row_height(entry)-self.style_options.gap+4
            iw,ih=round(tw*dpr),round(th*dpr)
            if iw<=0 or ih<=0 or self.tile_bytes+iw*ih*4>6*1024*1024:return False
            img=QImage(iw,ih,QImage.Format_RGB32)
            if img.isNull():return False
            img.setDevicePixelRatio(dpr);img.fill(QColor(BG))
            hits=[];q=QPainter(img)
            try:
                q.setRenderHint(QPainter.Antialiasing)
                q.setRenderHint(QPainter.SmoothPixmapTransform)
                self.draw_row(q,i,0,tw,hits)
            finally:q.end()
            tile=self.tiles[key]=(img,hits,tw)
            self.tile_bytes+=img.sizeInBytes()
        img,hits,tw=tile
        x=width-tw if m.own else 0
        # Round at the device boundary on fractional scale factors. A half
        # pixel origin would resample the entire cached image on every move.
        p.drawImage(QPointF(round(x*dpr)/dpr,round(y*dpr)/dpr),img)
        for rect,kind,msg,j in hits:self.hits.append((rect.translated(x,y),kind,msg,j))
        return True

# An owned tool surface stays above its host during native mouse activation.
# Set the owner on our own top-level window only. Never reparent a QQ window.
u.SetWindowLongPtrW.argtypes=[wt.HWND,ct.c_int,wt.HWND]
u.SetWindowLongPtrW.restype=wt.HWND
GWLP_HWNDPARENT=-8
GW_OWNER=4

class Panel(QWidget):
    def __init__(self,host):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowDoesNotAcceptFocus|Qt.NoDropShadowWindowHint)
        self.cuts=()
        self.traces=deque(maxlen=128);self.totals=Counter()
        self.next_exposure=0
        self.host_hwnd=None;self.retry_owner=0;self.misaligned_since=None
        self.setAttribute(Qt.WA_ShowWithoutActivating);self.setWindowTitle('Koto · 日语阅读')
        self.setObjectName('panel');self.setStyleSheet(QQSTYLE)
        root=box(self,True)
        bar=box(edges=(8,3,6,3),gap=2);root.addLayout(bar)
        self.brand=label('日语',12,BLUE,True);bar.addWidget(self.brand)
        self.status=label('连接中',11,GRAY,False);self.status.setMinimumWidth(20);self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);bar.addWidget(self.status,1)
        self.history=btn('加载历史',host.load,'','history','在当前会话中加载历史，期间新消息可能延后显示')
        self.history.setFixedHeight(28);bar.addWidget(self.history)
        jump=getattr(host,'jump_latest',self.list_latest)
        self.jump=btn('',jump,'down',tip='让 QQ 和 Koto 一起回到最新消息')
        bar.addWidget(self.jump)
        self.find=btn('',lambda:host.search_messages(),'search',tip='查找已加载的消息、文件和译文')
        bar.addWidget(self.find)
        self.compare=btn('',self.dual,'text',tip='同时显示原文');self.compare.setCheckable(True);bar.addWidget(self.compare)
        self.settings=btn('',lambda:host.open_settings(),'gear',tip='Koto 设置')
        bar.addWidget(self.settings)
        self.back=btn('',host.toggle,'back',tip='查看 QQ 原界面，单击托盘 K 恢复')
        bar.addWidget(self.back)
        self.compact=False
        self.activity=ActivityLine();root.addWidget(self.activity)
        self.list=Timeline();root.addWidget(self.list,1)
        self.selection=QWidget();self.selection.setObjectName('selection')
        self.selection.setStyleSheet('QWidget#selection{background:#FFFFFF;border-top:1px solid #E0E4E8}')
        actions=box(self.selection,False,edges=(8,6,8,6),gap=4)
        self.count_label=label('已选 0 条',12,INK,True);actions.addWidget(self.count_label,1)
        self.cancel_pick=btn('取消',lambda:host.cancel_selection(),'','history')
        self.copy_pick=btn('复制',lambda:host.copy_selection(),'','history','按聊天顺序复制所选原文')
        self.merge=btn('合并转发',lambda:host.merge_selection(),'','primary','通过 QQ 合并转发所选原消息')
        actions.addWidget(self.cancel_pick);actions.addWidget(self.copy_pick);actions.addWidget(self.merge)
        self.selection.hide();root.addWidget(self.selection)
        self.bottom=btn('最新',jump,'down','primary')
        self.bottom.setParent(self);self.list.unread.connect(self.badge);self.bottom.hide()
        self.cover=ChangeCover(self)
        self.return_read=btn('返回日语',lambda:host.return_reading(),'back','primary')
        self.return_read.setParent(self);self.return_read.adjustSize();self.return_read.hide()
        self.original_area=None
        self.setMinimumSize(250,130);self.handle=int(self.winId())
    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.fit_toolbar()
        self.place_cover()
        self.scroll_port()
    def fit_toolbar(self):
        narrow=self.width()<325
        self.brand.setVisible(not self.compact and not narrow)
        self.status.setMinimumWidth(4 if narrow else 20)
        for b in (self.jump,self.find,self.compare,self.settings,self.back):
            b.setFixedSize(26 if narrow or self.compact else 32,26 if self.compact else 32)
        self.history.setFixedHeight(25 if self.compact else 28)
    def list_latest(self):self.list.latest()
    def place_cover(self):
        y=self.list.y()
        self.cover.setGeometry(0,y,self.width(),max(0,self.height()-y))
    def expose(self,panels):
        if not panels:
            cuts=()
        else:
            l,t,_,_=frame(self.handle)
            scale=self.devicePixelRatioF()
            cuts=tuple((int((x-l)/scale)-2,int((y-t)/scale)-2,
                        round((r-x)/scale)+5,round((b-y)/scale)+5) for kind,(x,y,r,b) in panels)
        if cuts!=self.cuts:
            self.cuts=cuts;self.scroll_port()
            self.mark('Expose' if cuts else 'Restore')
    def scroll_port(self):
        if self.original_area:
            box,target=self.original_area
            left=target[0]+target[2]>box[0]+box[2]
            bottom=target[1]+target[3]<box[1]+box[3]
            b=self.return_read
            b.move(9 if left else self.width()-b.width()-9,self.height()-b.height()-9 if bottom else 9)
            self.setMask(QRegion(b.geometry()));return
        # A native window region affects both painting and hit testing. QQ
        # receives clicks directly inside its own flyouts.
        region=QRegion(self.rect())
        if getattr(self,'paging',False):
            region=region.subtracted(QRegion(2,self.height()//2-3,6,6))
        for cut in getattr(self,'cuts',()):
            region=region.subtracted(QRegion(*cut))
        if region.isEmpty():self.setMask(QRegion(-4,-4,1,1))
        elif not self.cuts and not getattr(self,'paging',False):self.clearMask()
        else:self.setMask(region)
    def reveal(self,area):
        if self.original_area==area:return
        self.original_area=area
        self.return_read.setVisible(bool(area))
        self.scroll_port()
        if area:self.return_read.raise_()
    def badge(self,n):
        self.bottom.setText(f'{n} 条新消息');self.bottom.adjustSize()
        self.bottom.move(self.width()-self.bottom.width()-15,self.height()-49-(self.selection.height() if self.selection.isVisible() else 0))
        self.bottom.setVisible(n>0);self.bottom.raise_()
        if self.cover.isVisible():self.cover.raise_()
    def dual(self):
        self.list.motion.stop_moving()
        self.list.dual=self.compare.isChecked();self.list.setrows(self.list.rows)
    def mark(self,reason):
        self.traces.append((time.monotonic(),reason))
        self.totals[reason]+=1
        u.SetPropW(self.handle,'KotoTrace'+reason,self.totals[reason])
    def set_host(self,h):
        if self.host_hwnd==h and (not h or u.GetWindow(self.handle,GW_OWNER)==h):return
        if h and time.monotonic()<self.retry_owner:return
        if not h and self.host_hwnd is None:return
        u.SetWindowLongPtrW(self.handle,GWLP_HWNDPARENT,h)
        self.host_hwnd=u.GetWindow(self.handle,GW_OWNER)
        if h and self.host_hwnd!=h:
            self.mark('OwnerFallback');self.retry_owner=time.monotonic()+2
        else:self.retry_owner=0
    def dismiss(self,reason):
        self.reveal(None)
        if self.isVisible():
            self.mark(reason);self.hide()
        if self.cover.begin is not None:self.cover.clear()
        self.activity.set_busy(False,False)
        self.set_host(None)
        self.expose(())
        self.list.interaction(False)
        self.misaligned_since=None
    def keep_attached(self,h,rect):
        # A newly started instance may find QQ open on the other monitor.
        # Only attach on an exposed chat. An obscured one is warmed in memory.
        if not self.isVisible():
            now=time.monotonic()
            if now<self.next_exposure:return
            self.next_exposure=now+.5
            l,t,r,b=rect
            for x in (l+5,(l+r)//2,r-6):
                for y in (t+5,(t+b)//2,b-6):
                    if u.GetAncestor(u.WindowFromPoint(wt.POINT(x,y)),2)!=h:return
            self.set_host(h)
            if self.host_hwnd!=h:return
            self.show_at(h,rect)
            if not self.isVisible():return
        if self.host_hwnd!=h or u.GetWindow(self.handle,GW_OWNER)!=h:
            self.dismiss('Detached');return
        previous=u.GetWindow(h,3)
        x,y,r,b=rect
        if r-x<1 or b-y<1:return
        if previous and previous!=self.handle and not (u.GetWindowLongW(previous,-20)&8):
            u.SetWindowPos(self.handle,previous,x,y,r-x,b-y,0x210)
        elif frame(self.handle)!=rect:
            u.SetWindowPos(self.handle,None,x,y,r-x,b-y,0x214)
    def show_at(self,h,rect):
        x,y,r,b=rect
        dpi=u.GetDpiForWindow(h)
        if not dpi or r-x<250*dpi/96 or b-y<130*dpi/96:
            self.dismiss('TooSmall');return
        self.handle=int(self.winId())
        first=not self.isVisible()
        if first:
            # Stage off-screen geometry before exposing a previously hidden panel.
            u.SetWindowPos(self.handle,None,x,y,r-x,b-y,0x214)
            self.show();self.handle=int(self.winId());self.mark('Show')
        self.set_host(h)
        prev=u.GetWindow(h,3)
        now=frame(self.handle)
        if prev==self.handle and now==rect:
            self.misaligned_since=None;return
        if prev==self.handle:
            flags=0x214
            if (r-x,b-y)==(now[2]-now[0],now[3]-now[1]):flags|=1
            prev=None
        else:
            if not first:self.mark('Restack')
            if prev and u.GetWindowLongW(prev,-20)&8:prev=None
            flags=0x210
        u.SetWindowPos(self.handle,prev,x,y,r-x,b-y,flags)
        # Per-monitor DPI changes can deliver a second suggested size while
        # SetWindowPos is running. Correct it on the next tick without a hide/show.
        if max(abs(a-b) for a,b in zip(frame(self.handle),rect))<=2:
            self.misaligned_since=None
        elif self.misaligned_since is None:
            self.misaligned_since=time.monotonic();self.mark('GeometryRetry')
        elif time.monotonic()-self.misaligned_since>.22:
            self.dismiss('GeometryTimeout')

def place(snap,now):
    a,b,c,d=snap[2];x,y,r,t=snap[3]
    l,top,right,bottom=now
    rect=(l+x-a,top+y-b,right-(c-r),bottom-(d-t))
    if rect[2]-rect[0]>150 and rect[3]-rect[1]>80:return rect

class PaneWidths:
    """A numeric UI preference, independent of message and translation data."""
    path=Path(os.environ['LOCALAPPDATA'])/'KotoQQMirror'/'sidebar.width'
    def __init__(self):
        self.value=None
        try:
            value=float(self.path.read_text('ascii'))
            if 120<=value<=750:self.value=value
        except (OSError,ValueError):pass
    def remember(self,width):
        if width is None or not 120<=width<=750:return
        if self.value and abs(self.value-width)<1:return
        self.value=width
        try:
            self.path.parent.mkdir(exist_ok=True,parents=True)
            self.path.write_text(str(round(width,2)),'ascii')
        except OSError:pass

class PaneFit:
    """Learn the session list's preferred width from QQ's own chat bounds.

    All stored dimensions are in 96-DPI units. Keep the editor and the group
    panel attached to the bottom/right edges. In a narrow QQ main window the
    chat stops shrinking before the session list does.
    """
    def __init__(self,widths=None):
        self.widths=widths
        self.edges=None;self.preferred=None;self.floor=None
        self.last=None;self.dpi=96
    def observe(self,window,box,dpi):
        if not dpi:return
        a,b,c,d=window;x,y,r,t=box
        if not (a<=x<r<=c and b<=y<t<=d):return
        k=96/dpi
        edges=((x-a)*k,(y-b)*k,(c-r)*k,(d-t)*k)
        left,top,right,bottom=edges
        width=(r-x)*k
        if not self.edges or abs(right-self.edges[2])>3 or (left>120)!=(self.edges[0]>120):
            self.preferred=None;self.last=None
            self.floor=392 if left>120 and width>=391 else None
            if self.floor and self.widths:self.preferred=self.widths.value
        if self.last and left>120:
            old_left,old_width=self.last
            if abs(width-old_width)<=1 and abs(left-old_left)>2:
                self.floor=width
            if self.floor and width<self.floor-1:
                self.floor=None;self.preferred=None
        if self.floor is not None:
            if width>self.floor+1:self.preferred=left
            elif self.preferred is not None and left>self.preferred+1:self.preferred=None
        self.edges=edges;self.last=left,width;self.dpi=dpi
    def predict(self,window,dpi,split=None):
        if not self.edges:return
        a,b,c,d=window;k=(dpi or self.dpi)/96
        left,top,right,bottom=self.edges
        if self.floor is not None:
            available=(c-a)/k-right-self.floor
            if split is not None:
                left=min(split,available)
            elif self.preferred is not None:
                left=min(self.preferred,available)
            elif abs(self.last[1]-self.floor)<=1:
                left=available
        rect=(a+round(max(0,left)*k),b+round(top*k),c-round(right*k),d-round(bottom*k))
        if rect[2]-rect[0]>150 and rect[3]-rect[1]>80:return rect


_Callback=ct.WINFUNCTYPE(None,wt.HANDLE,wt.DWORD,wt.HWND,wt.LONG,wt.LONG,wt.DWORD,wt.DWORD)
u.SetWinEventHook.argtypes=[wt.DWORD,wt.DWORD,wt.HMODULE,_Callback,wt.DWORD,wt.DWORD,wt.DWORD]
u.SetWinEventHook.restype=wt.HANDLE
u.UnhookWinEvent.argtypes=[wt.HANDLE]

class Follow:
    """Out-of-process window position events. No changes to QQ window styles."""
    def __init__(self,panel):
        self.panel=panel;self.hook=None;self.snap=None;self.feed=None;self.last_move=0;self.draghook=None;self.dragging=False
        self.callback=_Callback(self.moved)
        self.split=None;self.drag_time=0
        self.widths=PaneWidths();self.fit=PaneFit(self.widths);self.sample=None;self.last_size=None;self.sample_due=0
    def bind(self,snap):
        same=self.snap and self.snap[0]==snap[0]
        if not same:
            self.close();self.fit=PaneFit(self.widths)
        self.snap=snap;self.split=None;self.drag_time=0
        dpi=u.GetDpiForWindow(snap[0]) or 96
        self.fit.observe(snap[2],snap[3],dpi)
        if self.fit.floor and self.fit.preferred and self.fit.last[1]>self.fit.floor+1:
            self.widths.remember(self.fit.preferred)
        a,b,c,d=snap[2]
        self.last_size=(c-a,d-b,dpi)
        if self.feed:self.sample=self.feed.geometry
        if same:return
        pid=owner(snap[0])
        if pid:
            self.hook=u.SetWinEventHook(0x800B,0x800B,None,self.callback,pid,0,0)
            self.draghook=u.SetWinEventHook(10,11,None,self.callback,pid,0,0)
    def placement(self,h,pos):
        dpi=u.GetDpiForWindow(h) or 96
        size=(pos[2]-pos[0],pos[3]-pos[1],dpi)
        if self.feed:
            sample=self.feed.geometry
            if sample and sample is not self.sample and sample[0]==h:
                self.sample=sample
                if self.drag_time and sample[1]>=self.drag_time and self.fit.edges:
                    left=sample[2]
                    if 120<left<750 and self.fit.edges[0]>120:
                        # Ignore sub-pixel rounding from Chromium at 150/200%.
                        if self.split is None or abs(left-self.split)>1:self.split=left
            if size!=self.last_size:
                self.last_size=size
                t=time.monotonic()
                self.feed.moving_until=max(self.feed.moving_until,t+.11)
                self.feed.size_request=(h,t)
                if t>=self.sample_due:
                    self.feed.wake.set();self.sample_due=t+.095
        return self.fit.predict(pos,dpi,self.split)
    def moved(self,hook,event,h,obj,child,tid,stamp):
        s=self.snap
        if not s or h!=s[0]:return
        if event in (10,11):
            self.panel.mark('DragStart' if event==10 else 'DragEnd')
            self.dragging=event==10
            self.panel.list.interaction(self.dragging)
            self.last_move=time.monotonic()
            if self.dragging and self.fit.edges:
                self.drag_time=self.last_move
                self.split=self.fit.edges[0] if self.fit.edges[0]>120 else None
            if self.feed:self.feed.moving_until=self.last_move+.14
        elif obj or child:return
        if not self.panel.isVisible():return
        if u.IsIconic(h) or not u.IsWindowVisible(h):
            self.panel.dismiss('Minimized');return
        rect=self.placement(h,frame(h))
        current=frame(self.panel.handle)
        if rect and u.GetForegroundWindow()==h and u.GetWindow(h,3)!=self.panel.handle:
            self.panel.show_at(h,rect)
        elif rect and rect!=current:
            self.last_move=time.monotonic()
            if self.feed:self.feed.moving_until=self.last_move+.09
            l,t,r,b=rect
            # Skip sizing and repaint for a pure move.
            flags=0x214
            if (r-l,b-t)==(current[2]-current[0],current[3]-current[1]):flags|=1
            u.SetWindowPos(self.panel.handle,None,l,t,r-l,b-t,flags)
    def close(self):
        self.snap=None
        self.dragging=False
        if self.draghook:u.UnhookWinEvent(self.draghook);self.draghook=None
        if self.hook:u.UnhookWinEvent(self.hook);self.hook=None

u.IsWindowEnabled.argtypes=[wt.HWND]

def native_flyout(host,front):
    # A Windows file picker belongs to QQ, but has its own HWND. Do not
    # switch chats or place Koto over a foreground modal or capture surface.
    if not host or not front or host==front or not u.IsWindowVisible(front):return
    cls=hwnd_class(front)
    owned=u.GetWindow(front,GW_OWNER)==host or u.GetAncestor(front,3)==host
    if not owned and (cls not in ('#32770','Chrome_WidgetWin_0') or owner(host)!=owner(front)):return
    if cls=='Chrome_WidgetWin_1' and u.IsWindowEnabled(host) and not (u.GetWindowLongW(front,-20)&8):return
    rect=frame(front)
    if rect[2]>rect[0] and rect[3]>rect[1]:return rect

class Controller:
    def __init__(self,app):
        self.app=app;self.cache=Cache()
        if allow_cache():self.cache.enable(True)
        self.identity=IdentityBook(self.cache);self.identity_dirty=False
        self.mt=Translator(self.cache);self.feed=Feed()
        self.view=Panel(self);self.view.list.mt=self.mt;self.follow=Follow(self.view);self.follow.feed=self.feed
        self.view.list.assets=self.feed.assets
        self.view.list.media.connect(self.open_media)
        self.context_menu=QMenu(self.view)
        self.context_menu.setAttribute(Qt.WA_ShowWithoutActivating)
        self.context_menu.setWindowFlag(Qt.WindowDoesNotAcceptFocus,True)
        self.context_menu.setFont(font(13))
        self.context_menu.aboutToShow.connect(lambda:self.view.mark('CursorMenu'))
        self.context_menu.aboutToHide.connect(lambda:self.view.mark('CursorClose'))
        self.context_menu.setStyleSheet("""
          QMenu{background:#fff;color:#171717;border:1px solid #DCDDE0;border-radius:7px;padding:4px}
          QMenu::item{padding:6px 22px 6px 15px;border-radius:4px}
          QMenu::item:selected{background:#EAF3FE;color:#151515}
          QMenu::separator{height:1px;background:#E6E7E9;margin:4px 6px}
        """)
        self.pick_scope=None;self.view.list.picked.connect(self.select_message)
        self.view.list.actions.connect(self.show_actions)
        self.view.list.command.connect(lambda m,action:self.choose_action(self.view.list.scope,m,action))
        self.search=Search(self.view);self.search.jump.connect(self.go_to_result)
        self.details=None;self.image_target=None
        self.view.list.dismiss_popup=self.dismiss_popup
        self.tray=QSystemTrayIcon(QIcon(logo(40)),app)
        self.menu=QMenu();self.menu.setStyleSheet(STYLE)
        self.switch=self.menu.addAction('查看 QQ 原界面',self.toggle)
        self.menu.addAction('回到最新消息',self.jump_latest)
        self.menu.addAction('Koto 设置…',lambda:self.open_settings())
        self.menu.addAction('我的昵称与群名片…',self.edit_identity)
        self.animations=self.menu.addAction('界面动画')
        self.animations.setCheckable(True);self.animations.setChecked(self.view.list.motion.enabled)
        self.animations.toggled.connect(self.set_motion)
        self.menu.addSeparator();self.menu.addAction('退出 Koto',app.quit)
        self.tray.setContextMenu(self.menu);self.tray.activated.connect(self.activate)
        self.tray.setToolTip('Koto · 日语阅读 | 单击切换原界面');self.tray.show()
        self.running=True;self.job=None;self.current=None;self.rows=();self.rev=0;self.waiting=False
        self.note='';self.until=0;self.clicked=False;self.scan=0;self.historykey=None
        self.recent=OrderedDict();self.pending=0;self.lost_front=None
        self.feed.thread.start();self.mt.worker.start()
        self.timer=QTimer();self.timer.timeout.connect(self.tick);self.timer.setTimerType(Qt.PreciseTimer);self.timer.start(24);self.last_front=None
        app.aboutToQuit.connect(self.finish)
        self.switch_time=0;self.pending_jump=None;self.on_toolbar=False;self.native_panel=None
        self.toolbar_guard=ToolbarGuard()
        self.discover=0;self.last_preview=None;self.background_reads=0
        self.photo_job=None;self.photo_scan=0;self.photo_candidates={}
        self.photo_scope=None;self.photo_retry={}
        self.settings_window=None
        self.options=prefs.load()
        self.apply_options(self.options)
        self.animations.triggered.connect(lambda on:self.quick_change(animation='on' if on else 'off'))
        self.view.compare.clicked.connect(lambda on:self.quick_change(dual=on))
    def open_settings(self,tab=None):
        from stream_settings import Settings
        dlg=self.settings_window
        if dlg is None:
            dlg=self.settings_window=Settings(self,tab or 0)
            dlg.finished.connect(self.settings_closed)
        elif tab is not None:dlg.select(tab)
        if dlg.isMinimized():dlg.showNormal()
        else:dlg.show()
        dlg.raise_();dlg.activateWindow()
        return dlg
    def settings_closed(self,*args):
        if self.settings_window:
            self.settings_window.deleteLater();self.settings_window=None
    def edit_identity(self):
        self.open_settings(2)
    def apply_options(self,options):
        self.options=options
        v=self.view
        v.compact=options.compact;v.fit_toolbar()
        v.layout().activate();v.place_cover()
        v.compare.setChecked(options.dual)
        v.cover.avatar_radius=options.avatar;v.cover.bubble_radius=options.radius
        v.cover.tint=prefs.COLORS[options.color][1];v.cover.gap=options.gap
        v.list.configure(options)
        enabled=system_motion() if options.animation=='system' else options.animation=='on'
        self.animations.setChecked(enabled)
        if v.list.motion.enabled!=enabled:self.set_motion(enabled)
        if not options.photos:
            self.photo_candidates.clear()
            if self.photo_job:self.photo_job.cancel.set()
        v.history.setToolTip(f'在当前会话中尝试加载约 {options.history} 条更早的消息')
    def commit_options(self,options,parent=None):
        if options==self.options:return True
        try:prefs.save(options)
        except OSError:
            QMessageBox.warning(parent,'无法保存设置','无法写入本机设置文件，请检查磁盘空间和目录权限。')
            return False
        self.apply_options(options);return True
    def quick_change(self,**changes):
        # A toolbar shortcut must not overwrite other, unsaved edits.
        if not self.commit_options(replace(self.options,**changes)):
            self.apply_options(self.options);return
        dlg=self.settings_window
        if dlg:dlg.assign(self.options,set(changes))
    def set_motion(self,enabled):
        v=self.view
        v.list.motion.enabled=enabled
        if not enabled:
            v.list.motion.reset()
            v.activity.set_busy(False,False)
            if v.cover.end is not None:v.cover.clear()
            elif v.cover.begin is not None:v.cover.start(False,v.cover.group)
        v.list.viewport().update()
    def activate(self,why):
        if why==QSystemTrayIcon.Trigger:self.toggle()
    def toggle(self):
        self.search.close()
        if self.details:self.details.close()
        if self.job and getattr(self.job,'revealed',None):self.job.cancel.set()
        self.running=not self.running;self.view.dismiss('Toggle')
        self.switch.setText('查看 QQ 原界面' if self.running else '恢复日语阅读')
        if not self.running and self.photo_job:self.photo_job.cancel.set()
        if not self.running and self.job:self.job.cancel.set()
        if not self.running:self.pending_jump=None;self.clear_selection();self.mt.update([])
    def finish(self):
        self.timer.stop();self.follow.close();self.view.dismiss('Quit');self.tray.hide();self.feed.stop.set()
        if self.feed.flyout_thread:self.feed.flyout_thread.join(.6)
        if self.photo_job:self.photo_job.cancel.set()
        if self.job:self.job.cancel.set()
        if self.photo_job or self.job:self.feed.thread.join(35)
        if "stream_capture" in sys.modules:sys.modules["stream_capture"].session.close()
        self.mt.halt.set();self.mt.wake.set();self.mt.worker.join(1.5);self.cache.flush(True)
    def search_messages(self):
        if self.waiting or not self.current or self.view.list.locked:return
        self.search.refresh(self.current[:2],self.rows,self.mt)
        self.search.show();self.search.raise_();self.search.activateWindow()
        self.search.term.setFocus();self.search.term.selectAll()
    def go_to_result(self,uid):
        if not self.current or self.waiting or self.current[:2]!=self.search.scope:return
        if not self.view.list.find_row(uid):
            self.note='消息已变化';self.until=time.monotonic()+3
    def return_reading(self):
        if self.job and getattr(self.job,'revealed',None):
            self.job.resume.set()
        self.view.reveal(None)
    def copy_selection(self):
        tl=self.view.list
        if tl.locked or not tl.selected or not self.current or self.current[:2]!=self.pick_scope or self.waiting:return
        if any(m not in self.rows for m in tl.selected.values()):
            self.note='所选消息已变化，请重新选择';self.until=time.monotonic()+4;return
        text=transcript(self.rows,tl.selected)
        if text:
            self.app.clipboard().setText(text)
            self.note=f'已复制 {len(tl.selected)} 条';self.until=time.monotonic()+2
    def select_message(self,m):
        tl=self.view.list
        if tl.locked or self.job or m not in self.rows or self.waiting:return
        if not (m.src or m.pictures or m.voice or (m.card and m.sender!='QQ' and m.card!=UNKNOWN)):
            self.note='此类消息暂不支持多选';self.until=time.monotonic()+3;return
        if self.photo_job:self.photo_job.cancel.set()
        if tl.selected is None:
            tl.selected={};tl.zoom=None
            self.pick_scope=self.current[:2]
        if self.pick_scope!=self.current[:2]:self.clear_selection();return
        if m.uid in tl.selected:del tl.selected[m.uid]
        else:
            tl.selected[m.uid]=m
            if tl.motion.enabled and not tl.interactive:
                tl.motion.ticks[m.uid]=time.monotonic();tl.motion.animate()
        self.update_selection()
    def update_selection(self):
        v=self.view;tl=v.list
        active=tl.selected is not None
        n=len(tl.selected or {})
        v.count_label.setText(f'已选 {n} 条')
        v.selection.setVisible(active)
        v.merge.setText('正在核对…' if tl.locked else '合并转发')
        v.merge.setEnabled(n>=2 and not tl.locked and not self.job)
        v.cancel_pick.setText('停止' if tl.locked else '取消')
        v.copy_pick.setEnabled(n>0 and not tl.locked)
        v.history.setEnabled(not tl.locked)
        tl.viewport().update()
    def clear_selection(self):
        tl=self.view.list
        tl.selected=None;tl.locked=False;self.pick_scope=None
        self.update_selection()
    def cancel_selection(self):
        if self.view.list.locked and self.job:
            self.job.cancel.set();self.note='正在取消…';return
        self.clear_selection()
    def merge_selection(self):
        tl=self.view.list
        if self.job or not tl.selected or len(tl.selected)<2 or self.waiting or not self.current:return
        if self.pick_scope!=self.current[:2] or u.GetForegroundWindow()!=self.current[0]:return
        chosen=tuple(tl.selected[m.uid] for m in self.rows if m.uid in tl.selected)
        if len(chosen)!=len(tl.selected) or any(m!=tl.selected[m.uid] for m in self.rows if m.uid in tl.selected):
            self.note='部分消息已失效，请重新选择';self.until=time.monotonic()+4;return
        from stream_merge import Merge
        self.job=Merge(self.current,chosen)
        self.historykey=self.current[:2];tl.locked=True
        self.view.paging=True;self.view.scroll_port();self.update_selection()
        self.note='正在核对所选原消息…';self.submit()

    def show_actions(self,m,point):
        if self.job or self.waiting or not self.current or not self.running or m not in self.rows:return
        if self.photo_job:self.photo_job.cancel.set()
        scope=self.current[:2]
        menu=self.context_menu
        menu.clear()
        def entry(text,command):
            action=menu.addAction(text)
            action.triggered.connect(lambda checked=False:self.choose_action(scope,m,command))
        ja=self.mt.get(m.query) if m.src and needs(m.query) else ''
        self.image_target=None
        if m.pictures:
            tl=self.view.list;pos=tl.viewport().mapFromGlobal(point)
            j=next((j for rect,kind,row,j in tl.hits if kind=='image' and row.uid==m.uid and rect.contains(pos)),0 if m.pictures==1 else None)
            if j is not None and tl.picture(m,j) is not None and not tl.partial(m,j):
                self.image_target=(scope,m.uid,j)
                entry('复制预览图','copy_image');entry('保存预览图…','save_image')
        urls=message_links(m)
        if urls:entry('打开链接…' if len(urls)==1 else f'选择链接（{len(urls)}）…','web')
        if urls and not m.card:entry('复制链接' if len(urls)==1 else '复制全部链接','urls')
        if m.card and m.card.raw:
            entry(('复制全部链接' if len(urls)>1 else '复制链接') if urls else '复制文件名' if m.card.badge and m.card.kind!='链接' else '复制摘要','card')
            menu.addSeparator()
        if m.src:
            if ja and ja!=m.src:entry('复制译文','translation')
            entry('复制原文','original')
            if not ja and m.query in self.mt.answers:entry('重新翻译','retry')
            menu.addSeparator()
        if m.src or m.card:entry('查看详情与选取文字','detail')
        entry('定位原消息','locate')
        if m.sender!='QQ':
            menu.addSeparator()
            for title in ('引用','转发','收藏','多选'):entry(title,title)
            menu.addSeparator()
            entry('更多 QQ 操作…','native')
        menu.ensurePolished()
        hint=menu.sizeHint()
        screen=QGuiApplication.screenAt(point) or self.view.screen()
        area=screen.availableGeometry().adjusted(3,3,-3,-3)
        x,y=point.x(),point.y()
        if x+hint.width()>area.right()+1:x-=hint.width()
        if y+hint.height()>area.bottom()+1:y-=hint.height()
        menu.popup(QPoint(max(area.left(),x),max(area.top(),y)))
    def choose_action(self,scope,m,command):
        if (not self.current or scope!=self.current[:2] or self.waiting or not self.running or
            m not in self.rows or self.job):return
        if command=='urls':
            urls=message_links(m)
            if urls:self.app.clipboard().setText('\n'.join(urls))
            return
        if command in ('detail','web'):
            if command=='web':
                urls=message_links(m)
                if not urls:return
            if self.details:self.details.close();self.details.deleteLater()
            if command=='web':
                self.details=Links(self.view,urls)
                self.details.accepted.connect(lambda dlg=self.details:self.visit(scope,m,dlg.options.currentData()))
            else:self.details=Details(self.view,m,self.mt)
            self.details.show();self.details.raise_();self.details.activateWindow();return
        if command=='retry':
            if self.mt.answers.get(m.query)=='':
                self.mt.answers.pop(m.query,None);self.mt.wake.set();self.rev=-1
            return
        if command in ('copy_image','save_image') and self.image_target and self.image_target[:2]==(scope,m.uid):
            j=self.image_target[2];tl=self.view.list
            pic=tl.picture(m,j)
            if pic is None or tl.partial(m,j):return
            if command=='copy_image':self.app.clipboard().setImage(pic);return
            path,_=QFileDialog.getSaveFileName(self.view,'保存 QQ 预览图','Koto.png','PNG 图片 (*.png)')
            if path:
                self.note='预览图已保存' if pic.save(path,'PNG') else '保存失败'
                self.until=time.monotonic()+3
            return
        if command=='locate':
            if self.view.list.selected is None:self.open_media('locate',m,0)
            return
        if command=='card' and m.card and m.card.raw:
            self.app.clipboard().setText(m.card.raw);return
        if command in ('translation','original'):
            text=m.src if command=='original' else self.mt.get(m.query)
            if text:self.app.clipboard().setText(text)
            return
        if command=='多选':
            self.select_message(m);return
        if command not in ('转发','收藏','引用','native'):return
        # Let the transient Qt menu release its mouse grab before contacting QQ.
        def dispatch():
            if (self.current and self.current[:2]==scope and m in self.rows and self.running and
                not self.waiting and not self.job and u.GetForegroundWindow()==scope[0]):
                self.load(('menu',m,0 if command=='native' else command))
            elif self.current and scope==self.current[:2]:
                self.note='会话或焦点已变化，操作已取消';self.until=time.monotonic()+3
        QTimer.singleShot(25,dispatch)

    def visit(self,scope,m,raw):
        if not self.current or self.current[:2]!=scope or self.waiting or not self.running or m not in self.rows:return
        if raw not in message_links(m):return
        if not QDesktopServices.openUrl(web_url(raw)):
            self.note='未能启动浏览器';self.until=time.monotonic()+3
    def dismiss_popup(self):
        if not self.view.cuts:return False
        panels=self.feed.popups
        if panels and all(kind in ('menu','editor') for kind,_ in panels[1]):
            self.feed.close_request=(panels,time.monotonic())
            self.feed.wake.set()
        return True
    def open_media(self,kind,m,index):
        if not self.job and self.current and self.running and not self.waiting and m in self.rows:
            self.load((kind,m,index))
    def jump_latest(self):
        if self.waiting or not self.current or not self.running or self.view.list.locked:return
        self.view.list.latest()
        if self.job:
            # A running history scan returns to the live tail in its cleanup.
            if not self.job.action and not self.job.latest_only:
                self.job.cancel.set()
                self.pending_jump=(self.current[:2],time.monotonic()+35)
            return
        # Opening the tray menu can temporarily take foreground away from QQ.
        if u.GetForegroundWindow()!=self.current[0] and not self.feed.can_read(self.current[0]):
            self.pending_jump=(self.current[:2],time.monotonic()+5);return
        self.load(latest_only=True)
    def load(self,action=None,latest_only=False):
        if self.waiting or self.dismiss_popup():return
        if self.job:
            self.job.cancel.set();self.view.history.setEnabled(False)
            self.note='正在停止…';return
        if self.current:
            self.job=History(self.current,action);self.historykey=self.current[:2]
            self.job.latest_only=latest_only;self.job.known_rows=self.rows
            self.job.target_count=self.options.history
            self.view.paging=True;self.view.scroll_port()
            if self.view.list.selected is not None:self.update_selection()
            if action and action[0]=='image':
                self.view.list.photo_failed.discard((action[1].uid,action[2]))
                self.view.list.viewport().update()
            self.view.history.setText('停止');self.submit()
            self.note={'voice':'正在定位语音…','image':'正在加载图片…','menu':'正在打开 QQ 右键菜单…','locate':'正在定位原消息…'}[action[0]] if action else '正在同步最新消息…' if latest_only else '正在加载历史…'
            self.until=time.monotonic()+5
    def submit(self):
        # Only one worker may navigate QQ. An explicit action takes priority
        # as soon as an automatic lookup has restored the native scroll position.
        if self.photo_job:
            self.photo_job.cancel.set();return
        self.feed.job=self.job;self.feed.wake.set()
    def photo_result(self,job,t):
        tl=self.view.list
        _,m,j=job.action
        key=(m.uid,j)
        if tl.picture(m,j) is None or tl.partial(m,j):
            tl.photo_failed.add(key);self.photo_retry[key]=t+8
        else:
            tl.photo_failed.discard(key);self.photo_retry.pop(key,None)
        tl.viewport().update()
    def accept_newer(self,job):
        # A job can pass through multiple QQ pages while the normal feed is
        # suspended. Only connect pages whose actual message identities agree.
        if (self.waiting or not self.current or self.current[:2]!=job.snap[:2]
                or not job.forward or not linked(self.rows,job.forward)):return False
        merged=combine(self.rows,job.forward)
        if merged==self.rows:return False
        self.rows=merged
        return True
    def finish_photo(self,t):
        job=self.photo_job
        if not job or not job.done.is_set():return
        self.photo_job=None
        changed=self.accept_newer(job)
        tl=self.view.list
        if not job.cancel.is_set() and not self.waiting and tl.scope==job.snap[:2]:
            self.photo_result(job,t)
        if self.job:self.submit()
        else:
            self.view.paging=False;self.view.scroll_port()
        return changed
    def scan_photos(self,t,blocked=False):
        tl=self.view.list
        if (not self.options.photos or blocked or self.waiting or not self.current or self.job or not self.view.isVisible()
            or tl.zoom or tl.interactive or tl.selected is not None or self.feed.popups
            or self.view.cover.isVisible() or self.current[:2]!=tl.scope):
            self.photo_candidates.clear()
            if self.photo_job:self.photo_job.cancel.set()
            return
        if t<self.photo_scan:return
        self.photo_scan=t+.075
        if self.photo_scope!=tl.scope:
            self.photo_scope=tl.scope;self.photo_candidates.clear();self.photo_retry.clear()
            tl.photo_failed.clear()
        visible=tl.visible_pictures()
        # A failed lookup should not repeatedly page through the same chat.
        # Allow a later re-entry or an explicit click to retry it.
        for key,until in tuple(self.photo_retry.items()):
            if key not in visible and t>=until:
                self.photo_retry.pop(key);tl.photo_failed.discard(key)
        self.photo_candidates={key:self.photo_candidates.get(key,t) for key in visible}
        if self.photo_job:
            _,m,j=self.photo_job.action
            if (m.uid,j) not in visible and (tl.picture(m,j) is None or tl.partial(m,j)):
                self.photo_job.cancel.set()
            return
        if t-tl.last_scroll<.16 or tl.motion.slide or tl.motion.flow:return
        wanted={key:visible[key] for key,since in self.photo_candidates.items()
                if key not in tl.photo_failed and t-since>=.16}
        if not wanted:return
        key=next(iter(wanted))
        job=History(self.current,('image',wanted[key],key[1]))
        job.visible_images=set(wanted);job.known_rows=self.rows
        self.photo_job=job;self.view.paging=True;self.view.scroll_port()
        self.feed.job=job;self.feed.wake.set()
    def tick(self):
        try:self.poll()
        except Exception as e:
            self.view.dismiss('Error');self.tray.setToolTip('Koto · '+type(e).__name__)
    def poll(self):
        t=time.monotonic();h=u.GetForegroundWindow()
        if self.job and not self.job.done.is_set() and getattr(self.job,'opened',False) and self.current and h!=self.current[0] and h and is_qq(owner(h)):
            # Keep the reader behind QQ's own recipient picker.
            return
        if self.context_menu.isVisible():
            if not h:return
            if self.current and self.running and h in (self.current[0],self.view.handle,int(self.context_menu.winId())):
                if not u.IsIconic(self.current[0]) and frame(self.current[0])==self.current[2]:return
            self.context_menu.close()
        if h==self.view.handle and self.current:h=self.current[0]
        # A null foreground handle during activation is distinct from switching
        # to an actual app. Never cover a different foreground window.
        if not h and self.current and self.running and self.view.isVisible():
            if self.lost_front is None:
                self.lost_front=t;self.view.mark('FocusGap')
            old=self.current[0]
            if t-self.lost_front<.075 and u.IsWindowVisible(old) and not u.IsIconic(old):return
        else:self.lost_front=None
        if h!=self.last_front or t>=self.scan:
            self.native_panel=native_flyout(self.feed.hwnd,h)
            self.last_front=h;self.scan=t+.5
            if not self.native_panel and h and hwnd_class(h)=='Chrome_WidgetWin_1' and is_qq(owner(h)) and not (self.job and h!=self.feed.hwnd):
                if self.feed.hwnd!=h:
                    self.feed.hwnd=h;self.feed.wake.set()
        # Window focus controls interaction, not the lifetime of a read.
        # If started from another app, prewarm only an unambiguous QQ host.
        host=self.feed.hwnd
        if self.running and t>=self.discover and (not host or not u.IsWindowVisible(host)):
            self.discover=t+1.5
            options=qq_windows()
            if len(options)==1:
                host=self.feed.hwnd=options[0];self.feed.wake.set()
        paused=not self.running or not host or not u.IsWindowVisible(host) or bool(u.IsIconic(host))
        if paused:
            if self.search.isVisible():self.search.close()
            if self.details and self.details.isVisible():self.details.close()
            if self.job and getattr(self.job,'revealed',None):self.job.cancel.set()
        background=not paused and h!=host
        if self.feed.background!=background:
            self.feed.background=background;self.feed.wake.set()
        if self.native_panel and background:
            self.native_panel=frame(h)
            if self.photo_job:self.photo_job.cancel.set()
        self.feed.modal=bool(self.native_panel and background)
        if background:h=host
        if self.photo_job and (paused or self.waiting or self.follow.dragging or self.feed.popups):
            self.photo_job.cancel.set()
        if self.feed.paused!=paused:
            self.feed.paused=paused;self.feed.wake.set()
            if paused:
                if not self.running:self.mt.update([])
            else:
                self.mt.update([m for m in self.rows if needs(m.query)])
                self.waiting=True
        down=not background and not paused and bool(u.GetAsyncKeyState(1)&0x8000)
        if self.follow.dragging:
            if not down and t-self.follow.last_move>.25:
                self.follow.dragging=False;self.view.list.interaction(False)
            else:self.feed.moving_until=t+.14
        moving=t<self.feed.moving_until
        interval=100 if paused else 75 if background else 8 if moving or not self.follow.hook else 20
        if self.timer.interval()!=interval:self.timer.setInterval(interval)
        if moving and not paused and self.view.isVisible() and self.current and h==self.current[0]:
            self.clicked=down
            self.view.activity.set_busy(False,False)
            self.follow.moved(None,None,h,0,0,0,0)
            return
        # The snapshot and the read generation are published as a pair.
        # A read already in progress when QQ was clicked cannot end a switch.
        if self.waiting and self.view.cover.begin is not None and self.clicked and not down:
            self.feed.generation+=1;self.feed.request_layout(h);self.feed.wake.set()
        snap=self.feed.snap;reset=False;dirty=False
        if self.waiting and self.view.cover.begin is not None and down and self.clicked:
            snap=None
        # Drain the completed scan before processing a newly published tail
        # that may have no overlap with the original starting page.
        if (snap and self.current and not self.waiting and snap[:2]==self.current[:2]
             and any(task and task.done.is_set() for task in (self.job,self.photo_job))):
            snap=self.current
        if snap and snap is not self.current:
            self.follow.bind(snap)
            if background:
                self.background_reads+=1
                u.SetPropW(self.view.handle,'KotoBackgroundReads',self.background_reads)
            layout=self.feed.layout
            group=(layout[2] if layout and layout[1] is snap else
                   chat_group(snap[2],snap[3],u.GetDpiForWindow(snap[0]),rows=snap[-1]))
            if self.view.cover.begin is not None:self.view.cover.configure(group)
            if self.view.list.group!=group:
                self.view.list.group=group;dirty=True
            previous={s.uid for s in self.current[-1]} if self.current else set()
            reset=(not self.current or self.current[:2]!=snap[:2] or
                   (not any(m.uid in previous for m in snap[-1]) and not linked(self.rows,snap[-1])))
            if reset:
                if self.search.isVisible():self.search.close()
                if self.details:self.details.close()
                if self.pending_jump and self.pending_jump[0]!=snap[:2]:self.pending_jump=None
                if self.photo_job:self.photo_job.cancel.set()
                if self.view.list.selected is not None:self.clear_selection()
                if self.job:self.job.cancel.set()
                if self.current and self.rows:
                    self.recent[self.current[:2]]=self.rows
                    self.recent.move_to_end(self.current[:2])
                    if len(self.recent)>8:self.recent.popitem(last=False)
                self.rows=();self.note='';self.until=0
                old=self.recent.get(snap[:2],())
                if old and linked(old,snap[-1]):self.rows=old
            self.view.list.scope=snap[:2]
            unchanged=not reset and self.current[-1]==snap[-1]
            self.current=snap;rows=self.rows if unchanged else combine(self.rows,snap[-1])
            dirty=dirty or reset or self.rows!=rows;self.rows=rows;self.waiting=False
        media_changed=self.feed.assets.drain()
        if self.job:
            while not self.job.output.empty():
                info,history=self.job.output.get()
                if self.current and self.current[:2]==self.historykey and not self.waiting:
                    self.note=info;self.until=t+4
                    if history and linked(self.rows,history):
                        self.rows=combine(self.rows,history,True);dirty=True
            if self.job.done.is_set() and self.job.output.empty():
                if self.accept_newer(self.job):dirty=True
                self.view.paging=False;self.view.scroll_port()
                if self.job.action and self.job.action[0]=='image' and self.current and self.current[:2]==self.historykey:
                    self.photo_result(self.job,t)
                merged=getattr(self.job,'opened',False)
                self.job=None;self.view.history.setText('加载历史');self.view.history.setEnabled(True)
                if merged:
                    self.clear_selection();self.note='';self.until=0
                elif self.view.list.selected is not None:
                    self.view.list.locked=False;self.update_selection()
        if self.finish_photo(t):dirty=True
        if self.identity_dirty and self.current and not self.waiting:
            self.identity_dirty=False;dirty=True
            self.rows=resolve_sides(self.rows)
        if dirty and self.current:
            self.rows=self.identity.apply(self.current[:2],self.view.list.group,self.rows)
            sidebar=self.feed.sidebar
            names=sidebar[1] if sidebar and sidebar[0]==self.current[:2] else ()
            self.rows=resolve_members(self.rows,names)
        if dirty and not paused:self.mt.update([m for m in self.rows if needs(m.query)])
        dirty=dirty or media_changed
        if paused and not self.job:
            self.view.dismiss('Background')
            if dirty:self.rev=-1
            return
        if dirty or self.rev!=self.mt.revision:
            self.view.mark('Layout')
            self.rev=self.mt.revision;self.view.list.present(self.rows,reset)
            if self.search.isVisible() and self.current and self.search.scope==self.current[:2]:
                self.search.refresh(self.current[:2],self.rows,self.mt)
            self.pending=sum(1 for m in self.rows if needs(m.query) and not self.mt.get(m.query) and m.query not in self.mt.answers)
        if not snap and not paused and self.current and h==self.current[0] and not self.waiting and t-self.follow.last_move<.48:
            snap=self.current
        if not snap and self.waiting and self.view.cover.begin is not None and t-self.switch_time<1.5:
            snap=self.current
        if paused or not snap or h!=snap[0]:
            self.view.dismiss('NoSnapshot' if not snap else 'Background');return
        rect=self.follow.placement(h,frame(h))
        if not rect:self.view.dismiss('InvalidBounds');return
        x,y,r,b=rect;mx,my=cursor() if not background else (-1,-1)
        # The title bar, search strip and resize borders are never chat rows.
        left,top,right,bottom=frame(h)
        border=max(16,round(18*u.GetDpiForWindow(h)/96))
        if down and not self.clicked and left+border<=mx<x-4 and y<=my<bottom-border and not self.feed.popups:
            if self.photo_job:self.photo_job.cancel.set()
            self.waiting=True;self.switch_time=t
            self.feed.generation+=1;self.feed.wake.set()
            if self.view.isVisible():
                self.view.list.motion.reset()
                self.view.activity.set_busy(False,False)
                self.view.status.setText('正在切换…')
                self.view.place_cover()
                self.view.cover.start(self.view.list.motion.enabled,None)
            if self.job:self.job.cancel.set()
        toolbar=not background and x<=mx<r and b-3<=my<b+round(48*u.GetDpiForWindow(h)/96)
        if down and not self.clicked:
            buttons=getattr(self.feed.probe,'buttons',()) if toolbar and not self.feed.popups else ()
            self.toolbar_guard.press(h,(mx,my),buttons)
        elif self.clicked and not down:
            self.toolbar_guard.release(h,(mx,my),(u.GetDpiForWindow(h) or 96)/96,t)
        if toolbar and (not self.on_toolbar or down!=self.clicked):
            self.feed.watch_editor(h,rect)
            if down or self.clicked:
                self.feed.watch_until=t+.60;self.feed.wake.set()
                if self.photo_job:self.photo_job.cancel.set()
                if self.job:self.job.cancel.set()
        self.on_toolbar=toolbar
        self.clicked=down
        if self.waiting:
            self.view.reveal(None)
            if self.search.isVisible():self.search.close()
            if self.details and self.details.isVisible():self.details.close()
            preview=self.feed.preview
            if (self.view.cover.begin is not None and preview and preview is not self.last_preview
                    and preview[:3]==(self.feed.generation,h,frame(h))):
                self.last_preview=preview
                if background:self.view.keep_attached(h,preview[3])
                else:self.view.show_at(h,preview[3])
                self.view.cover.configure(preview[4])
                self.view.mark('GroupPreview' if preview[4] else 'DirectPreview')
            if self.view.cover.begin is None or t-self.switch_time>=1.5:
                self.view.dismiss('Conversation')
            return
        pending=self.pending
        status=self.note if self.job or t<self.until else (f'翻译中 · {pending}' if pending else f'{len(self.rows)} 条')
        if pending and not self.job and t>=self.until and getattr(self.mt,'engine',None)=='loading':
            status='正在启动本地翻译…'
        if self.view.status.toolTip()!=status:self.view.status.setToolTip(status)
        shown=status
        if self.view.status.width()<85:
            if status.startswith('正在启动本地'):shown='启动'
            elif status.startswith('正在同步最新'):shown='同步'
            elif status.startswith('已回到最新'):shown='最新'
            elif status.startswith('正在加载历史'):shown='加载'
            elif status.startswith('未能确认最新'):shown='重试'
        if self.view.status.text()!=shown:self.view.status.setText(shown)
        if background:self.view.keep_attached(h,rect)
        else:self.view.show_at(h,rect)
        self.view.cover.reveal()
        if self.pending_jump and not self.job and not background:
            scope,expiry=self.pending_jump
            self.pending_jump=None
            if t<expiry and self.current[:2]==scope:self.jump_latest()
        self.scan_photos(t,down or moving or self.feed.modal or t<self.feed.watch_until)
        self.view.activity.set_busy(bool(self.job or (pending and not self.mt.failed)),self.view.list.motion.enabled)
        panels=self.feed.popups
        shortcut=self.job and self.job.action and self.job.action[0]=='menu' and self.job.action[2] and not getattr(self.job,'opened',False)
        cuts=panels[1] if panels and panels[0]==h else ()
        if background or frame(h)!=self.current[2]:
            cuts=tuple(p for p in cuts if p[0]!='flyout')
        if shortcut:cuts=tuple(p for p in cuts if p[0]!='menu')
        if self.feed.modal:
            l0,t0,r0,b0=self.native_panel
            if l0<r and x<r0 and t0<b and y<b0:cuts+=(('native',self.native_panel),)
        if self.waiting or background:self.toolbar_guard.pending=None
        cuts=self.toolbar_guard.resolve(h,cuts,t)
        self.view.expose(cuts)
        area=getattr(self.job,'revealed',None)
        self.view.reveal(area if area and not self.job.resume.is_set() and not self.job.cancel.is_set() else None)
        if getattr(self,'read_counts',None)!=self.feed.read_counts:
            self.read_counts=self.feed.read_counts
            u.SetPropW(self.view.handle,'KotoTraceQuickReads',self.read_counts[0])
            u.SetPropW(self.view.handle,'KotoTraceFullReads',self.read_counts[1])
        if dirty or getattr(self,'counts',None)!=(len(self.rows),pending):
            self.counts=len(self.rows),pending
            u.SetPropW(self.view.handle,'KotoStreamRows',len(self.rows)+1)
            u.SetPropW(self.view.handle,'KotoStreamPending',pending+1)
            keys=[k[2] for k in self.feed.assets.store if k[:2]==snap[:2]]
            u.SetPropW(self.view.handle,'KotoPhotos',keys.count('p')+1)
            u.SetPropW(self.view.handle,'KotoFaces',keys.count('a')+1)
            u.SetPropW(self.view.handle,'KotoVoices',sum(bool(m.voice) for m in self.rows)+1)
