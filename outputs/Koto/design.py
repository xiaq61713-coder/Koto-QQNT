"""Koto visual primitives. All conversation text is rendered as plain text."""
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtSvg import QSvgRenderer
import hashlib
DARK='#182D31'; MUTED='#657979'; TEAL='#08786B';LINE='#DFE8E6';PAPER='#F4F7F7'
ICONS={
'pause':'M8 5v14 M16 5v14',
'play':'M7 4l13 8-13 8z',
'send':'M3 3l18 9-18 9 3-9z M6 12h14',
'pin':'M14 4l6 6m-1-1-6 6-1 4-7-7 4-1 6-6M9 15l-6 6',
'mini':'M4 9V4h5M15 4h5v5M4 15v5h5M14 14h7v7h-7z',
'full':'M9 4H4v5M15 4h5v5M4 15v5h5M20 15v5h-5M8 16l8-8M10 8h6v6',
'search':'M17 17l4 4M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
'gear':'M4 7h8m5 0h3M4 17h3m5 0h8M12 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M7 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
'profile':'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1',
'more':'M4 12h.8M11.6 12h.8M19.2 12h.8',
'down':'M6 10l6 6 6-6',
'text':'M3 6h10M8 3v3M5 8l6 6M12 6c-1 5-4 8-9 10M12 20l4-11h1l4 11M14 16h5',
'copy':'M9 9h11v12H9zM5 15H3V3h11v2',
'tray':'M4 5h16v11H4zM8 20h8M12 16v4',
'sync':'M20 10a8 8 0 0 0-14-3L4 9M4 4v5h5M4 14a8 8 0 0 0 14 3l2-2M20 20v-5h-5',
'check':'M4 12l5 5L20 6',
'lock':'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',
'back':'M20 12H4l7-7M4 12l7 7',
'logo':'M4 5h16v12h-9l-5 4v-4H4zM9 9h6M9 13h4',
}
def svg(xml,size):
    pm=QPixmap(2*size,2*size);pm.fill(Qt.transparent)
    p=QPainter(pm);QSvgRenderer(xml.encode()).render(p);p.end();pm.setDevicePixelRatio(2)
    return pm
def ic(name,color=MUTED,size=20):
    width=3.1 if name in ('more','pause') else 1.75
    return QIcon(svg(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" fill="none" stroke="{color}" stroke-linecap="round" stroke-linejoin="round" stroke-width="{width}"/></svg>',size))
def logo(size=38):
    return svg('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
    <rect x="0" y="0" width="48" height="48" rx="14" fill="#08796C"/>
    <path fill="#E0FBEC" d="M10 15a5 5 0 0 1 5-5h18a5 5 0 0 1 5 5v12a5 5 0 0 1-5 5H22l-8 7v-7a5 5 0 0 1-4-5z"/>
    <path d="M19 17v10m10-11-7 6 7 5" fill="none" stroke="#08796C" stroke-width="3.3" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="37" cy="34" r="5" fill="#FFC370"/></svg>''',size)
def box(parent=None,vertical=False,edges=(0,0,0,0),gap=0):
    lay=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    lay.setContentsMargins(*edges);lay.setSpacing(gap);return lay
def surface(color,radius=0,border='none'):
    w=QFrame();w.setObjectName('surface')
    w.setStyleSheet(f'QFrame#surface{{background:{color};border:{border};border-radius:{radius}px}}')
    return w
def font(px,weight=400,ja=False):
    f=QFont('Meiryo' if ja else 'Microsoft YaHei UI');f.setPixelSize(px);f.setWeight(QFont.Weight(weight));return f
def label(text='',px=13,color=DARK,bold=False,ja=False):
    l=QLabel(str(text));l.setTextFormat(Qt.PlainText)
    l.setFont(font(px,600 if bold else 400,ja));l.setStyleSheet(f'color:{color};background:transparent;border:none')
    return l
def btn(text,action,icon='',kind='tool',tip=''):
    b=QPushButton(text);b.setObjectName(kind);b.setCursor(Qt.PointingHandCursor)
    b.setFont(font(13,600 if kind=='primary' else 400))
    if icon:b.setIcon(ic(icon,'white' if kind=='primary' else TEAL if kind=='soft' else '#435D5C'));b.setIconSize(QSize(17,17))
    if not text:b.setFixedSize(32,32)
    else:b.setFixedHeight(34)
    b.clicked.connect(lambda _=False:action())
    if tip:b.setToolTip(tip);b.setAccessibleName(tip)
    b.setFocusPolicy(Qt.NoFocus)
    return b
def avatar(name,s=36,own=False):
    palette=[('#D5EDE8','#1A705D'),('#EAE2F9','#685498'),('#F6E6D7','#995A35'),('#DCEAF9','#386596'),('#F5E0E4','#96576B')]
    idx=hashlib.sha1(name.encode('utf8','replace')).digest()[0]%len(palette)
    bg,fg=('#147B6E','white') if own else palette[idx]
    l=label('我' if own else (name.strip() or '聊')[0].upper(),int(s*.44),fg,True)
    l.setAlignment(Qt.AlignCenter);l.setFixedSize(s,s)
    l.setStyleSheet(f'background:{bg};color:{fg};border-radius:{int(s*.35)}px')
    return l
def line():
    w=surface(LINE);w.setFixedHeight(1);return w
def shorten(text,px,width):
    return QFontMetrics(font(px)).elidedText(text.replace('\n',' '),Qt.ElideRight,width)
class Composer(QPlainTextEdit):
    submit=Signal()
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Enter,Qt.Key_Return) and e.modifiers()==Qt.ControlModifier:
            self.submit.emit();e.accept();return
        super().keyPressEvent(e)
    def insertFromMimeData(self,data):
        if data.hasText():self.insertPlainText(data.text())
class CopyText(QLabel):
    def __init__(self,content,px,color,ja,width):
        super().__init__();self.setTextFormat(Qt.PlainText);self.setText(content)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setStyleSheet('background:transparent;color:'+color+';border:none')
        self.setFont(font(px,400,ja));self.setWordWrap(True)
        self.setFixedWidth(width)
        self.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        fm=QFontMetrics(self.font())
        self.setMinimumHeight(fm.boundingRect(QRect(0,0,width,60000),int(Qt.TextWrapAnywhere|Qt.AlignLeft),content).height()+2)
class Bubble(QFrame):
    def __init__(self,m,opts,width):
        super().__init__()
        self.m=m;self.opts=opts;self.show_cn=opts['dual']
        own=m.side=='right'
        layout=box(self,False,(2,5,2,5),10)
        if own:layout.addStretch()
        if not own:layout.addWidget(avatar(m.sender,32),0,Qt.AlignTop)
        column=box(vertical=True,gap=5)
        meta=box(gap=7)
        if own:meta.addStretch()
        meta.addWidget(label('我' if own else shorten(m.sender,12,max(80,width-200)),12,'#536D6D',True))
        if m.clock:meta.addWidget(label(m.clock,11,'#839594'))
        if not own:meta.addStretch()
        column.addLayout(meta)
        self.card=surface('#D9F3E9' if own else '#FFFFFF',13,'1px solid '+('#CDEBE0' if own else '#E3EBE9'))
        inner=box(self.card,True,(14,10,14,10),6)
        text=m.ja if m.state=='ready' else ('翻译中…' if m.state=='pending' else '翻译失败')
        px=opts['font']
        self.maxw=max(90,int((width-64)*.87)-30)
        self.ja=CopyText(text,px,DARK if m.state=='ready' else MUTED,True,self.fit(text,px,True))
        inner.addWidget(self.ja)
        self.cn=None
        if m.cn and m.cn!=m.ja and m.kind!='image':
            self.div=surface('#C3DED6' if own else '#E2EAE8');self.div.setFixedHeight(1);inner.addWidget(self.div)
            self.cn=CopyText(m.cn,px-2,'#4F6767',False,self.fit(m.cn,px-2,False));inner.addWidget(self.cn)
            self.card.setToolTip('双击气泡切换原文，右键复制')
            self.card.mouseDoubleClickEvent=lambda e:self.toggle()
            self.card.installEventFilter(self)
            self.ja.installEventFilter(self);self.cn.installEventFilter(self)
            self.apply()
        self.card.setContextMenuPolicy(Qt.CustomContextMenu)
        self.card.customContextMenuRequested.connect(self.menu)
        for child in [self.ja,self.cn]:
            if child:child.setContextMenuPolicy(Qt.NoContextMenu)
        column.addWidget(self.card,0,Qt.AlignRight if own else Qt.AlignLeft)
        layout.addLayout(column)
        if own:layout.addWidget(avatar('我',32,True),0,Qt.AlignTop)
        else:layout.addStretch()
    def fit(self,s,px,ja):
        fm=QFontMetrics(font(px,400,ja))
        return min(self.maxw,max(36,max((fm.horizontalAdvance(t) for t in s.splitlines()),default=0)+4))
    def menu(self,pos):
        menu=QMenu(self)
        if self.m.ja:menu.addAction('复制日语',lambda:QApplication.clipboard().setText(self.m.ja))
        if self.m.cn:menu.addAction('复制原文',lambda:QApplication.clipboard().setText(self.m.cn))
        if self.cn:menu.addAction('切换原文',self.toggle)
        menu.exec(self.card.mapToGlobal(pos))
    def eventFilter(self,obj,event):
        if event.type()==QEvent.MouseButtonDblClick and event.button()==Qt.LeftButton:
            self.toggle();return True
        return super().eventFilter(obj,event)
    def apply(self):
        if self.cn:
            visible=self.show_cn or self.m.state=='failed'
            self.cn.setVisible(visible);self.div.setVisible(visible)
    def toggle(self):
        self.show_cn=not self.show_cn;self.apply()
STYLE="""
QWidget{color:#182D31;outline:none}
QPushButton{border:none;background:transparent;color:#42615F;border-radius:8px;padding:0px 9px}
QPushButton#tool{padding:0px}
QPushButton:hover,QPushButton#tool:checked{background:#E4EFED;color:#086A5F}
QPushButton#primary{background:#08786B;color:white;padding:0px 15px}
QPushButton#primary:hover{background:#056459}
QPushButton#primary:disabled{background:#D4E5E1;color:#658680}
QPushButton#soft{background:#E0F2EC;color:#086B5F}
QPushButton#soft:hover{background:#CEEAE0}
QPushButton:disabled{color:#98A9A7}
QLineEdit,QComboBox{background:#F1F5F4;border:1px solid #E5ECEB;border-radius:8px;padding:6px 9px}
QLineEdit:focus,QComboBox:focus{border:1px solid #83CABE}
QListWidget,QScrollArea,QPlainTextEdit{border:0;background:transparent}
QListWidget::item{padding:0;margin:0;border:0;background:transparent}
QListWidget::item:selected{background:transparent}
QScrollBar:vertical{background:transparent;width:7px;margin:2px 0}
QScrollBar::handle:vertical{background:#C3D3D1;min-height:24px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}
QMenu{background:#FFF;border:1px solid #D3E2E0;padding:6px}
QMenu::item{padding:8px 18px;border-radius:5px}
QMenu::item:selected{background:#E2F1ED}
QToolTip{background:#1E3534;color:white;border:none;padding:5px}
QCheckBox{spacing:9px;padding:5px 0}
QCheckBox::indicator{width:16px;height:16px;border:1px solid #9DAFAD;border-radius:5px;background:white}
QCheckBox::indicator:checked{border:4px solid #0A786C;width:10px;height:10px;background:#ADFFDE}
"""
