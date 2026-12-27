"""Local chat tools. Strings from QQ are always rendered as plain text."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QListWidget,QListWidgetItem,QComboBox,QPushButton,QPlainTextEdit,QAbstractItemView)
from PySide6.QtCore import Qt,QUrl,Signal,QTimer
from PySide6.QtGui import QColor
from design import font
from stream_text import needs
from stream_cards import addresses
from functools import lru_cache
import unicodedata

STYLE="""
QDialog {background:#f6f8fb;color:#17202a}
QLabel {color:#53677d}
QLineEdit, QComboBox, QPlainTextEdit, QListWidget {color:#18202b;background:white;border:1px solid #dce4ec;border-radius:7px;padding:6px}
QLineEdit:focus,QPlainTextEdit:focus {border-color:#0099ff}
QListWidget::item {padding:8px 6px;border-radius:5px}
QListWidget::item:selected {background:#dcf0ff;color:#173857}
QPushButton {color:#196aa9;background:#e4f2ff;border:none;border-radius:6px;padding:7px 14px}
QPushButton:hover {background:#cce9ff}
QPushButton:disabled {color:#94a2b0;background:#ecf0f5}
"""

def original(m):
    if m.card:
        c=m.card
        return '\n'.join(dict.fromkeys(v for v in (c.kind,c.title,c.detail,c.raw) if v))
    return m.src or m.voice or (f'图片 × {m.pictures}' if m.pictures else '未识别的消息')

def translate(m,mt):
    return mt.get(m.query) or '' if m.src and needs(m.query) else ''

def summary(m,mt):
    text=original(m)
    ja=translate(m,mt)
    if ja and ja!=text:text=ja+'\n'+text
    if m.pictures and m.src:text=f'[图片 × {m.pictures}]\n'+text
    return text

def sender(m):
    return '我' if m.own else m.sender

def transcript(rows,selection):
    result=[]
    for m in rows:
        if m.uid not in selection:continue
        prefix='  '.join(x for x in (sender(m),m.stamp) if x)
        body=original(m)
        if m.pictures and m.src:body=f'[图片 × {m.pictures}] '+body
        result.append(prefix+'\n'+body)
    return '\n\n'.join(result)

def web_url(raw):
    if not raw or any(ch.isspace() or unicodedata.category(ch) in ('Cc','Cf') for ch in raw) or '\\' in raw:return
    url=QUrl(raw,QUrl.StrictMode)
    if (url.isValid() and url.scheme() in ('http','https') and url.host()
            and not url.userInfo() and '@' not in url.authority()):return url

@lru_cache(maxsize=32)
def valid_addresses(raw):
    return tuple(value for value in addresses(raw) if web_url(value))

def message_links(m):
    return valid_addresses(m.card.raw if m.card and m.card.kind=='链接' else m.src)

class Links(QDialog):
    """Preview the actual destination. Selection alone never opens a URL."""
    def __init__(self,parent,values):
        super().__init__(parent,Qt.Tool)
        self.setFont(font(14));self.setStyleSheet(STYLE);self.resize(455,235)
        self.setWindowTitle('打开网页')
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel('请核对地址，确认后将使用默认浏览器打开'))
        self.options=QComboBox()
        self.options.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for i,raw in enumerate(values,1):
            host=bytes(web_url(raw).toEncoded()).decode('ascii').split('/')[2]
            self.options.addItem(f'{i}  ·  {host}',raw)
        layout.addWidget(self.options)
        if len(values)==1:self.options.hide()
        self.text=QPlainTextEdit();self.text.setReadOnly(True);layout.addWidget(self.text,1)
        self.options.currentIndexChanged.connect(self.preview);self.preview()
        actions=QHBoxLayout();layout.addLayout(actions)
        copy=QPushButton('复制地址');actions.addWidget(copy);actions.addStretch(1)
        copy.clicked.connect(lambda:(self.text.selectAll(),self.text.copy()))
        cancel=QPushButton('取消');actions.addWidget(cancel);cancel.clicked.connect(self.reject)
        go=QPushButton('打开网页');actions.addWidget(go);go.clicked.connect(self.accept)
        for button in (copy,cancel,go):button.setAutoDefault(False)
        cancel.setDefault(True)
    def preview(self):
        self.text.setPlainText(bytes(web_url(self.options.currentData()).toEncoded()).decode('ascii'))

def normalize(text):
    return unicodedata.normalize('NFKC',text).casefold()

def category(m):
    if m.sender=='QQ' and m.card:return '系统'
    if m.card and m.card.kind in ('图片文件','文档','压缩包','音频文件','文件'):return '文件'
    if m.card:return m.card.kind if m.card.kind in ('视频','链接','聊天记录') else '其他'
    if m.voice:return '语音'
    return '图片' if m.pictures else '文字'

class Search(QDialog):
    jump=Signal(str)
    def __init__(self,parent):
        super().__init__(parent,Qt.Tool)
        self.setWindowTitle('查找聊天消息')
        self.setFont(font(13));self.setStyleSheet(STYLE);self.resize(455,430)
        self.scope=();self.data=()
        layout=QVBoxLayout(self);layout.setSpacing(9)
        line=QHBoxLayout();layout.addLayout(line)
        self.term=QLineEdit();self.term.setPlaceholderText('原文、译文、发言人、文件名或时间')
        self.term.setClearButtonEnabled(True);line.addWidget(self.term,1)
        self.type=QComboBox();self.type.addItems(['全部','文字','图片','视频','语音','文件','链接','聊天记录','系统','其他'])
        line.addWidget(self.type)
        self.results=QListWidget();self.results.setTextElideMode(Qt.ElideRight)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        layout.addWidget(self.results,1)
        footer=QHBoxLayout();layout.addLayout(footer)
        self.count=QLabel();footer.addWidget(self.count,1)
        self.find=QPushButton('定位消息');footer.addWidget(self.find)
        self.find.setAutoDefault(False)
        self.wait=QTimer(self);self.wait.setSingleShot(True);self.wait.setInterval(95)
        self.wait.timeout.connect(self.filter)
        self.term.textChanged.connect(lambda:self.wait.start())
        self.type.currentIndexChanged.connect(self.filter)
        self.term.returnPressed.connect(self.pick)
        self.results.itemActivated.connect(self.pick)
        self.find.clicked.connect(self.pick)
    def refresh(self,scope,rows,mt):
        if self.scope!=scope:
            self.scope=scope;self.term.clear();self.type.setCurrentIndex(0)
        entries=[]
        for m in reversed(rows):
            header='   ·   '.join(v for v in (sender(m),m.stamp,m.kind) if v)
            body=summary(m,mt)
            entries.append((m.uid,category(m),header,body,normalize(header+' '+m.sender+' '+body)))
        self.data=entries;self.filter()
    def filter(self):
        self.wait.stop()
        words=normalize(self.term.text()).split()
        kind=self.type.currentText()
        current=self.results.currentItem()
        uid=current.data(Qt.UserRole) if current else None
        self.results.clear();at=0
        for key,group,header,body,index in self.data:
            if kind!='全部' and group!=kind:continue
            if not all(w in index for w in words):continue
            if uid==key:at=self.results.count()
            preview=' '.join(body.split())
            if words:
                pos=normalize(preview).find(words[0])
                if pos>18:preview='…'+preview[pos-10:]
            item=QListWidgetItem(header[:88]+'\n'+preview[:160])
            item.setData(Qt.UserRole,key);self.results.addItem(item)
        n=self.results.count()
        self.find.setEnabled(n>0)
        if n:self.results.setCurrentRow(at)
        self.count.setText(f'{n} 条匹配  ·  已加载 {len(self.data)} 条' if n else '未找到，可关闭后加载更早的消息')
    def pick(self,*_):
        if self.wait.isActive():self.filter()
        item=self.results.currentItem()
        if item:
            uid=item.data(Qt.UserRole);self.accept();self.jump.emit(uid)
    def done(self,code):
        self.wait.stop();self.results.clear();self.data=()
        super().done(code)

class Details(QDialog):
    def __init__(self,parent,m,mt):
        super().__init__(parent,Qt.Tool)
        self.setFont(font(14));self.setStyleSheet(STYLE);self.resize(430,330)
        self.setWindowTitle('  ·  '.join(s for s in (sender(m),m.stamp,m.kind) if s))
        layout=QVBoxLayout(self)
        self.text=QPlainTextEdit();self.text.setReadOnly(True)
        self.text.setPlainText(summary(m,mt));layout.addWidget(self.text,1)
        actions=QHBoxLayout();layout.addLayout(actions)
        actions.addWidget(QLabel('可选取任意文字复制'),1)
        copy=QPushButton('复制全部');actions.addWidget(copy)
        copy.clicked.connect(lambda:(self.text.selectAll(),self.text.copy()))
        close=QPushButton('关闭');close.clicked.connect(self.accept);actions.addWidget(close)
