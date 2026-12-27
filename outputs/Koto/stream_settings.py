"""Standalone settings for the native QQ reader. Only sample messages enter the preview."""
from types import SimpleNamespace
from dataclasses import asdict
from design import *
from stream_preferences import Preferences, COLORS
from stream_identity import room_key
from stream_source import Msg

BLUE='#0079DB'
INK='#1B283C'
SUB='#687789'
CSS="""
QDialog#preferences{background:white;}
QFrame#rail{background:#F4F7FB;border-right:1px solid #E9EEF4}
QPushButton{color:#324056;border:1px solid #DFE5ED;background:white;border-radius:7px;padding:7px 16px}
QPushButton:hover{background:#F4F9FF;border-color:#B2D9FF}
QPushButton:focus{border-color:#55A9FB}
QPushButton#apply{color:white;background:#0089F0;border-color:#0089F0}
QPushButton#apply:hover{background:#0073D9}
QPushButton#nav{text-align:left;padding-left:13px;background:transparent;border:1px solid transparent}
QPushButton#nav:hover{background:#EBF0F7}
QPushButton#nav:checked{color:#006FCB;background:#DDEEFF}
QPushButton#nav:focus,QPushButton#flat:focus{border:1px solid #82BFF6}
QPushButton#flat{color:#57718D;border:1px solid transparent;background:transparent;padding:7px 5px}
QPushButton#flat:hover{color:#0079DB;background:#F2F8FF}
QPushButton#danger{color:#B94745;padding:6px 12px}
QPushButton#segment{color:#536378;background:transparent;padding:4px 6px;border:1px solid transparent;border-radius:6px}
QPushButton#segment:checked{color:#006FCB;background:white;border-color:#DCE5EE}
QPushButton#segment:hover{color:#0073D9}
QPushButton#segment:focus{border-color:#68ADFF}
QSlider::groove:horizontal{height:5px;background:#E6ECF4;border-radius:2px}
QSlider::sub-page:horizontal{background:#169AFF;border-radius:2px}
QSlider::handle:horizontal{width:11px;background:white;border:3px solid #169AFF;border-radius:8px;margin:-6px 0}
QSlider::handle:horizontal:hover,QSlider::handle:horizontal:focus{border-color:#006FCA}
QLineEdit{padding:10px 12px;background:white;color:#182638;border-radius:8px;border:1px solid #DCE3ED;selection-background-color:#138EEC;selection-color:white}
QLineEdit:focus{border-color:#2497FF}
QLineEdit:disabled{color:#718298;background:#F5F7FB}
QScrollArea{border:none;background:white}
QScrollBar:vertical{width:6px;margin:0;background:transparent}
QScrollBar::handle:vertical{background:#CDD7E2;min-height:26px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent}
"""

def button(title,role='',size=13):
    b=QPushButton(title);b.setObjectName(role);b.setFont(font(size,500))
    b.setCursor(Qt.PointingHandCursor);b.setAutoDefault(False)
    return b

def rule():
    w=surface('#E9EEF4');w.setFixedHeight(1);return w

def caption(value):
    w=label(value,12,SUB);w.setWordWrap(True)
    return w

class Switch(QCheckBox):
    def __init__(self,title):
        super().__init__();self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor);self.setFixedSize(44,28)
    def hitButton(self,pos):return self.rect().contains(pos)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen);p.setBrush(QColor('#008EF5' if self.isChecked() else '#C3CEDC'))
        p.drawRoundedRect(QRectF(3,3,38,22),11,11)
        p.setBrush(Qt.white);p.drawEllipse(QRectF(21 if self.isChecked() else 5,5,18,18))
        if self.hasFocus():
            p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor('#67B8FF'),1))
            p.drawRoundedRect(QRectF(1,1,42,26),13,13)
        p.end()

class Swatch(QAbstractButton):
    def __init__(self,index):
        super().__init__()
        name,_,self.color=COLORS[index]
        self.setCheckable(True);self.setFixedSize(34,34)
        self.setToolTip(name);self.setAccessibleName(name);self.setCursor(Qt.PointingHandCursor)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        if self.isChecked() or self.hasFocus():
            p.setPen(QPen(QColor(BLUE if self.isChecked() else '#B0BDCC'),1.6))
            p.drawEllipse(QRectF(1.5,1.5,31,31))
        p.setPen(Qt.NoPen);p.setBrush(QColor(self.color));p.drawEllipse(QRectF(5,5,24,24))
        if self.isChecked():
            p.setPen(QPen(Qt.white,2.3,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.drawPolyline(QPolygonF([QPointF(11.5,17),QPointF(15.5,21),QPointF(22.5,13)]))
        p.end()

class Settings(QDialog):
    def __init__(self,host,tab=0):
        super().__init__(None,Qt.Window|Qt.WindowTitleHint|Qt.WindowSystemMenuHint|
                         Qt.WindowMinimizeButtonHint|Qt.WindowMaximizeButtonHint|Qt.WindowCloseButtonHint)
        self.setWindowTitle('Koto 设置');self.setWindowIcon(QIcon(logo()))
        self.setObjectName('preferences');self.setFont(font(13));self.setStyleSheet(CSS)
        self.setMinimumSize(760,480)
        available=(QGuiApplication.screenAt(QCursor.pos()) or self.screen()).availableGeometry()
        self.resize(min(876,available.width()-36),min(596,available.height()-62))
        self.move(available.center()-self.rect().center())
        self.host=host;self.inputs={};self.readers={};self.updating=True
        layout=box(self);rail=QFrame();rail.setObjectName('rail');rail.setFixedWidth(166)
        layout.addWidget(rail);side=box(rail,True,(13,25,13,18),6)
        logo_line=box(edges=(10,0,0,0),gap=10)
        icon=QLabel();icon.setPixmap(logo(34));logo_line.addWidget(icon)
        logo_line.addWidget(label('Koto',21,INK,True));logo_line.addStretch()
        side.addLayout(logo_line);side.addSpacing(26)
        self.nav=[]
        for index,(name,key) in enumerate((('聊天外观','logo'),('阅读与性能','gear'),('昵称与群名片','profile'))):
            b=button('  '+name,'nav',14);b.setCheckable(True);b.setFixedHeight(42)
            b.setIconSize(QSize(18,18));b.setProperty('iconName',key);b.setAccessibleName(name)
            b.clicked.connect(lambda _,i=index:self.select(i))
            self.nav.append(b);side.addWidget(b)
        side.addStretch()
        about=box(edges=(10,0,0,0),gap=6)
        about.addWidget(label('自用版',12,SUB));about.addWidget(label('1.18',12,'#8494A9'))
        about.addStretch();side.addLayout(about)
        right=box(vertical=True);layout.addLayout(right,1)
        self.pages=QStackedWidget();right.addWidget(self.pages,1)
        self.appearance();self.reading();self.identity()
        right.addWidget(rule())
        foot=box(edges=(23,12,28,12),gap=10);right.addLayout(foot)
        self.reset=button('恢复默认外观','flat');self.reset.clicked.connect(self.defaults)
        foot.addWidget(self.reset);foot.addStretch()
        self.cancel=button('取消');self.cancel.clicked.connect(self.reject);foot.addWidget(self.cancel)
        self.apply=button('保存设置','apply');self.apply.clicked.connect(self.accept);foot.addWidget(self.apply)
        self.assign(host.options);self.select(tab)
    def page(self,title,subtitle):
        pane=QScrollArea();pane.setWidgetResizable(True)
        pane.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root=QWidget();root.setStyleSheet('QWidget#page{background:white}');root.setObjectName('page')
        pane.setWidget(root);self.pages.addWidget(pane)
        layout=box(root,True,(28,22,28,18),6)
        heading=label(title,21,INK,True);heading.setFixedHeight(heading.sizeHint().height())
        desc=caption(subtitle);desc.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        layout.addWidget(heading);layout.addWidget(desc);layout.addSpacing(11)
        return layout
    def select(self,i):
        self.pages.setCurrentIndex(i)
        for index,b in enumerate(self.nav):
            b.setChecked(i==index);b.setIcon(ic(b.property('iconName'),BLUE if i==index else '#63738A',18))
        self.reset.setVisible(i!=2)
        self.reset.setText('恢复默认外观' if i==0 else '恢复默认阅读设置')
    def segment(self,key,values,names):
        shell=surface('#EFF3F8',8);shell.setFixedHeight(34)
        row=box(shell,edges=(3,3,3,3),gap=1)
        group=QButtonGroup(shell)
        for i,name in enumerate(names):
            b=button(name,'segment',12);b.setCheckable(True);group.addButton(b,i)
            row.addWidget(b,1)
        group.idClicked.connect(self.update_preview)
        self.inputs[key]=lambda value:group.button(values.index(value)).setChecked(True)
        self.readers[key]=lambda:values[group.checkedId()]
        return shell
    def slider(self,layout,key,title,low,high,suffix):
        row=box(gap=11)
        name=label(title,13,INK);name.setFixedWidth(58);row.addWidget(name)
        s=QSlider(Qt.Horizontal);s.setRange(low,high);s.setFixedHeight(30);s.setAccessibleName(title)
        s.setCursor(Qt.PointingHandCursor);row.addWidget(s,1)
        value=label('',12,BLUE,True);value.setFixedWidth(38);value.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        row.addWidget(value);layout.addLayout(row)
        def change(n):
            value.setText(str(n)+suffix);self.update_preview()
        s.valueChanged.connect(change);change(s.value())
        self.inputs[key]=s.setValue;self.readers[key]=s.value
    def appearance(self):
        layout=self.page('聊天外观','在右侧预览效果，保存后应用到所有会话。')
        body=box(gap=25);layout.addLayout(body,1)
        form=box(vertical=True,gap=11);body.addLayout(form,9)
        row=box();row.addWidget(label('我的气泡',14,INK,True));row.addStretch()
        self.color_name=label('',12,SUB);row.addWidget(self.color_name);form.addLayout(row)
        palette=box();form.addLayout(palette)
        colors=QButtonGroup(self)
        for i in range(len(COLORS)):
            if i:palette.addStretch()
            sw=Swatch(i);colors.addButton(sw,i);palette.addWidget(sw)
        self.inputs['color']=lambda v:colors.button(v).setChecked(True)
        self.readers['color']=colors.checkedId;colors.idClicked.connect(self.update_preview)
        form.addSpacing(2);form.addWidget(rule());form.addSpacing(1)
        self.slider(form,'size','正文字号',13,22,' px')
        self.slider(form,'width','最大宽度',50,85,'%')
        self.slider(form,'radius','气泡圆角',0,18,' px')
        form.addWidget(rule());form.addSpacing(1)
        form.addWidget(label('消息间距',13,INK))
        form.addWidget(self.segment('gap',(12,16,24),('紧凑','标准','宽松')))
        form.addWidget(label('头像形状',13,INK))
        form.addWidget(self.segment('avatar',(20,10,3),('圆形','圆角','方形')))
        form.addStretch()
        panel=surface('#F2F2F2',12);body.addWidget(panel,11)
        frame=box(panel,True,(2,0,2,7),0)
        bar=box(edges=(16,13,16,13),gap=6)
        bar.addWidget(label('聊天预览',13,INK,True));bar.addStretch()
        bar.addWidget(label('示例消息',12,SUB));frame.addLayout(bar)
        frame.addWidget(rule())
        # Same fonts, bubble measurement, avatar drawing and scrolling as the real reader.
        self.preview=type(self.host.view.list)();self.preview.motion.enabled=False
        self.preview.setMinimumHeight(306)
        self.preview.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        demo={'明天去哪里？':'明日、どこに行く？','一起去看海吧。':'一緒に海を見に行こう。','好呀，十点在车站前见吧！':'いいね、10時に駅前で会おう！','明天见！':'また明日！'}
        self.preview.mt=SimpleNamespace(get=demo.get,failed=False,answers=demo)
        self.sample=tuple(Msg(str(i),'我' if i%2 else 'ひなた',text,bool(i%2),stamp='14:26' if i==0 else '') for i,text in enumerate(demo))
        frame.addWidget(self.preview,1)
        self.appearance_keys=set(self.inputs)
    def reading(self):
        page=self.page('阅读与性能','调整翻译显示、图片加载和历史记录的读取方式。')
        def row(title,sub,key,choices=None):
            container=QWidget();container.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Expanding)
            line=box(container,gap=14);page.addWidget(container,1)
            text=box(vertical=True,gap=4);line.addLayout(text,1)
            text.addWidget(label(title,14,INK));text.addWidget(caption(sub))
            if choices:
                control=self.segment(key,*choices);control.setFixedWidth(210)
            else:
                control=Switch(title)
                self.inputs[key]=control.setChecked;self.readers[key]=control.isChecked
                control.toggled.connect(self.update_preview)
            line.addWidget(control)
            if key!='history':page.addWidget(rule())
        row('中日对照','同时显示日语和原文。关闭后，等待翻译时只显示圆点。','dual')
        row('显示消息时间','显示 QQ 提供的时间分隔行。','times')
        row('紧凑工具栏','缩小顶部按钮，给消息留出更多空间。','compact')
        row('优先使用 QQ 头像','关闭后使用本机的备用头像。','qq_faces')
        row('自动补全图片','图片进入视野时查找预览。关闭后可手动点击加载。','photos')
        row('界面动画','控制气泡出现、翻译完成和切换聊天时的动画。','animation',
            (('system','on','off'),('跟随系统','开启','关闭')))
        row('每次加载历史','实际条数取决于 QQ 可提供的记录。','history',
            ((50,100,150),('50 条','100 条','150 条')))
    def identity(self):
        page=self.page('昵称与群名片','当 QQ 没有提供消息位置时，Koto 会参考这些名字判断哪些消息由你发出。')
        c=self.host;book=c.identity
        current=c.current if c.current and not c.waiting and c.running else None
        group=bool(current and c.view.list.group)
        self.room=room_key(current[1],group) if current else ''
        known=book.rooms.get(self.room,{})
        def field(title,value,hint):
            page.addWidget(label(title,14,INK,True))
            line=QLineEdit();line.setMaxLength(100);line.setText(value)
            line.setAccessibleName(title);line.setPlaceholderText(hint);line.setClearButtonEnabled(True)
            page.addWidget(line);return line
        self.nick=field('我的 QQ 昵称',book.nickname,'留空自动识别')
        page.addWidget(caption('适用于没有单独设置名片的会话。'));page.addSpacing(14)
        self.local=field('群名片' if group else '会话昵称',known.get('manual',''),
                         '留空自动识别' if current else '请先打开一个 QQ 聊天，再重新打开设置')
        self.local.setEnabled(bool(current))
        if current:
            info=caption('仅用于打开设置时的会话「'+current[1]+'」')
            page.addWidget(info)
            if known.get('auto'):page.addWidget(caption('自动识别的名字为「'+known['auto']+'」'))
        self.initial=(self.nick.text(),self.local.text())
        self.forget=False
        page.addSpacing(16);page.addWidget(rule());page.addSpacing(9)
        line=box(gap=18);page.addLayout(line)
        msg=box(vertical=True,gap=7);line.addLayout(msg,1)
        msg.addWidget(label('本机身份记录',14,INK,True))
        msg.addWidget(caption('昵称、群名片和消息归属记录由当前 Windows 用户加密保存。' if c.cache.enabled else '缓存已关闭，身份设置仅本次运行有效。'))
        self.clear=button('清除记录','danger');self.clear.clicked.connect(self.clear_names);line.addWidget(self.clear)
        self.notice=caption('保存后将清除所有会话的身份记录。点取消可放弃清除。')
        self.notice.hide();page.addWidget(self.notice);page.addStretch()
    def clear_names(self):
        if QMessageBox.question(self,'清除身份记录','清除所有昵称、群名片和消息归属记录？保存设置后生效。',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.forget=True;self.nick.clear();self.local.clear()
        self.clear.setEnabled(False);self.notice.show()
    def defaults(self):
        keys=self.appearance_keys if self.pages.currentIndex()==0 else set(self.inputs)-self.appearance_keys
        self.assign(Preferences(),keys)
    def assign(self,options,keys=None):
        self.updating=True
        for name,value in asdict(options).items():
            if keys is None or name in keys:self.inputs[name](value)
        self.updating=False;self.update_preview()
    def values(self):
        return Preferences(**{name:read() for name,read in self.readers.items()})
    def update_preview(self,*_):
        if self.updating:return
        values=self.values();self.color_name.setText(COLORS[values.color][0])
        self.preview.configure(values)
        if not self.preview.rows:self.preview.setrows(self.sample,True)
    def accept(self):
        host=self.host
        if not host.commit_options(self.values(),self):return
        names=(self.nick.text().strip(),self.local.text().strip())
        if self.forget or names!=self.initial:
            if self.forget:host.identity.reset()
            if not self.forget or any(names):
                host.identity.configure(names[0],self.room,names[1])
            host.identity_dirty=True;host.mt.wake.set()
        super().accept()
