"""Lightweight, plain-text painting for the conversation list."""
from dataclasses import dataclass
import hashlib
from design import *

@dataclass(frozen=True)
class Line:
    key:tuple
    title:str
    preview:str
    clock:str=''
    badge:str=''
    muted:bool=False
    selected:bool=False
    current:bool=False
    disabled:bool=False

class ConversationDelegate(QStyledItemDelegate):
    def __init__(self,view):
        super().__init__(view)
        self.rows=[]
    def paint(self,p,opt,index):
        if index.row()>=len(self.rows):return
        e=self.rows[index.row()]
        r=opt.rect
        p.save();p.setClipRect(r);p.translate(r.topLeft())
        p.setRenderHint(QPainter.Antialiasing)
        w=r.width();h=r.height()
        p.setPen(Qt.NoPen)
        if e.selected or opt.state & QStyle.State_MouseOver:
            p.setBrush(QColor('#E0F2ED' if e.selected else '#F1F6F5'))
            p.drawRoundedRect(QRect(3,1,w-6,h-2),10,10)
        def draw(x,y,width,height,s,f,color,align=Qt.AlignLeft):
            if width<=0:return
            p.setFont(f);p.setPen(QColor(color))
            s=QFontMetrics(f).elidedText(' '.join(s.split()),Qt.ElideRight,width)
            p.drawText(QRect(x,y,width,height),align|Qt.AlignVCenter,s)
            p.setPen(Qt.NoPen)
        palette=[('#D5EDE8','#1A705D'),('#EAE2F9','#685498'),('#F6E6D7','#995A35'),('#DCEAF9','#386596'),('#F5E0E4','#96576B')]
        bg,fg=palette[hashlib.sha1(e.title.encode('utf-8','replace')).digest()[0]%len(palette)]
        p.setBrush(QColor(bg));p.drawRoundedRect(QRect(13,13,38,38),12,12)
        draw(13,13,38,38,e.title[:1].upper(),font(16,600),fg,Qt.AlignCenter)
        if e.current:
            p.setBrush(QColor('#109C80'));p.setPen(QPen(QColor('#FFFFFF'),1.7))
            p.drawEllipse(QPoint(49,49),5,5);p.setPen(Qt.NoPen)
        space=min(67,QFontMetrics(font(11)).horizontalAdvance(e.clock)+5) if e.clock else 0
        draw(61,9,w-77-space-(6 if space else 0),22,e.title,font(14,600),TEAL if e.selected else DARK if not e.disabled else MUTED)
        draw(w-15-space,10,space,20,e.clock,font(11),'#6D8183',Qt.AlignRight)
        right=w-15
        if e.badge:
            badge=e.badge
            if badge.isdecimal() and int(badge)>99:badge='99+'
            dot=badge=='•'
            width=9 if dot else max(19,QFontMetrics(font(11,600)).horizontalAdvance(badge)+10)
            right-=width
            p.setBrush(QColor('#8A9FA2' if e.muted else '#D74D49'))
            p.drawRoundedRect(QRect(right,39 if dot else 34,width,9 if dot else 18),9,9)
            if not dot:draw(right,34,width,18,badge,font(11,600),'#FFFFFF',Qt.AlignCenter)
            right-=6
        elif e.muted:
            right-=15
            p.setPen(QPen(QColor('#899B9C'),1.3))
            p.drawLine(right,42,right+3,42);p.drawLine(right+3,42,right+7,38)
            p.drawLine(right+7,38,right+7,48);p.drawLine(right+7,48,right+3,44)
            p.drawLine(right+3,44,right,44);p.drawLine(right,44,right,42)
            p.drawLine(right+10,41,right+14,45);p.drawLine(right+14,41,right+10,45)
            right-=4
        draw(61,32,right-61,22,e.preview,font(12),MUTED)
        p.restore()

def populate(view,delegate,lines):
    if lines==delegate.rows:return
    bar=view.verticalScrollBar();old=bar.value()
    first=view.indexAt(QPoint(12,4))
    anchor=None
    if old>0 and first.isValid() and first.row()<len(delegate.rows):
        anchor=delegate.rows[first.row()].key
    view.setUpdatesEnabled(False)
    try:
        oldrows=delegate.rows
        delegate.rows=lines
        while view.count()>len(lines):view.takeItem(view.count()-1)
        for i,e in enumerate(lines):
            if i<len(oldrows) and e==oldrows[i]:continue
            item=view.item(i)
            if not item:
                item=QListWidgetItem();item.setSizeHint(QSize(190,64));view.addItem(item)
            item.setData(Qt.UserRole,e.key)
            item.setData(Qt.AccessibleTextRole,e.title+(' · 未读 '+e.badge if e.badge else '')+' · '+e.preview)
        if anchor:
            where=next((i for i,e in enumerate(lines) if e.key==anchor),None)
            if where is not None:old+=64*(where-first.row())
        bar.setValue(max(0,old))
    finally:view.setUpdatesEnabled(True)
