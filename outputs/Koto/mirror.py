import sys,os,time,json,ctypes
from pathlib import Path
from service import Service,Timeline
from qq_access import switch_window,restore_chat,qq_windows,Row,Session
from design import *
import queue
import rail
from translate_local import HAN
from collections import OrderedDict
import re
SETTINGS=Path(__file__).with_name('preferences.json')
DEFAULT=dict(font=16,dual=False,recent=8,follow=True,mini=False,pin=False,interval=.85,fold=True,outside=True,index=True,cache=True)
def options():
    data=DEFAULT.copy()
    try:
        x=json.loads(SETTINGS.read_text('utf8'))
        for k,v in data.items():
            if type(x.get(k))==type(v) and (k!='fold' or x.get('quiet_version')==1):data[k]=x[k]
        for k,values in [('font',[14,16,18,20,22]),('recent',[0,5,8,15,30]),('interval',[.45,.85,1.6])]:
            if data[k] not in values:data[k]=DEFAULT[k]
    except Exception:pass
    return data

class Prefs(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.setWindowTitle('Koto 设置');self.setMinimumWidth(368)
        self.setStyleSheet('QDialog {background:#FFFFFF}')
        page=box(self,True,(22,20,22,20),12)
        page.addWidget(label('显示与同步',18,DARK,True))
        self.fields={}
        for key,caption,vals in [('font','日文字号',[(f'{x} px',x) for x in [14,16,18,20,22]]),('recent','自动补译', [('仅新消息',0)]+[(f'最近 {x} 条',x) for x in [5,8,15,30]]),('interval','读取间隔',[('快速',.45),('标准',.85),('节能',1.6)])]:
            row=box();row.addWidget(label(caption));row.addStretch()
            f=QComboBox();f.setFixedWidth(168)
            for title,value in vals:f.addItem(title,value)
            f.setCurrentIndex(f.findData(owner.opts[key]))
            self.fields[key]=f;row.addWidget(f);page.addLayout(row)
        page.addWidget(line())
        for key,text in [('dual','同时显示中文原文'),('follow','跟随 QQ 当前会话'),('fold','连接后自动收起 QQ'),('outside','收起时将 QQ 移到屏幕外'),('index','在屏幕外自动翻页同步会话列表'),('cache','加密缓存会话和译文（关闭并保存可清除）'),('pin','窗口置顶')]:
            f=QCheckBox(text);f.setChecked(owner.opts[key]);page.addWidget(f)
            self.fields[key]=f
        note=label('自动翻页只滚动 QQ 左栏。点击会话会在 QQ 打开它，并可能将消息标为已读。',12,MUTED);note.setWordWrap(True);page.addWidget(note)
        actions=box(gap=8);actions.addStretch()
        actions.addWidget(btn('取消',self.reject,kind='flat'));actions.addWidget(btn('完成',self.accept,kind='primary'))
        page.addLayout(actions)
    def values(self):return {k:(f.currentData() if isinstance(f,QComboBox) else f.isChecked()) for k,f in self.fields.items()}

class App(QMainWindow):
    def __init__(self,testing=False):
        super().__init__()
        self.testing=testing
        self.opts=DEFAULT.copy() if testing else options()
        self.svc=Service();self.svc.interval=self.opts['interval']
        self.feed=Timeline(self.svc.offer)
        self.selected=None;self.last_active=None;self.pending=None
        self.choosing=None;self.confirm_by=0;self.returning=False
        self.unread_only=False;self.preview_cache=OrderedDict();self.preview_waiting=set()
        self.last_list=None;self.press_key=None;self.list_changed=False
        self.model=None;self.status='正在连接 QQ';self.online=0;self.last_restore=0
        self.parked=set();self.auto_done=set();self.last_scan=0
        self.locked=False;self.focused=False;self.browsing=False;self.exiting=False
        self.sizes={};self.fatal=False;self.last_label='';self.scroll_lock=False
        self.setWindowIcon(QIcon(logo(64)));self.setWindowTitle('Koto  ·  QQ 日语镜像  2')
        shell=surface(PAPER);self.setCentralWidget(shell)
        wrap=box(shell)
        self.sidebar=surface('#FFFFFF');self.sidebar.setFixedWidth(278)
        wrap.addWidget(self.sidebar)
        sl=box(self.sidebar,True,(0,0,0,0))
        brand=box(edges=(18,19,14,17),gap=10)
        sym=label();sym.setPixmap(logo(37));brand.addWidget(sym)
        word=box(vertical=True,gap=0)
        word.addWidget(label('Koto',20,DARK,True));word.addWidget(label('QQ 日语镜像',11,MUTED))
        brand.addLayout(word);brand.addStretch()
        brand.addWidget(btn('',self.settings,'gear',tip='显示与同步设置'))
        sl.addLayout(brand)
        srch=box(edges=(15,2,15,16))
        self.find=QLineEdit();self.find.setPlaceholderText('搜索会话或消息');self.find.setClearButtonEnabled(True)
        self.find.addAction(ic('search'),QLineEdit.LeadingPosition)
        self.find.setFixedHeight(35);self.find.textChanged.connect(self.sidebar_list)
        srch.addWidget(self.find);sl.addLayout(srch)
        folderbar=box(edges=(15,0,15,5))
        self.parent_btn=btn('‹   返回主列表    /    群助手',self.parent_list,kind='soft',tip='返回 QQ 消息列表，保留当前聊天')
        self.parent_btn.setAccessibleName('返回 QQ 主列表')
        self.parent_btn.hide();folderbar.addWidget(self.parent_btn);sl.addLayout(folderbar)
        subtitle=box(edges=(12,0,12,6),gap=3)
        self.choose_btn=btn('全部',lambda:self.filter_list(False),kind='soft',tip='全部 QQ 会话')
        self.unread_btn=btn('未读',lambda:self.filter_list(True),kind='flat',tip='只看有未读标记的会话')
        for b in (self.choose_btn,self.unread_btn):
            b.setFixedHeight(28);subtitle.addWidget(b)
        subtitle.addStretch()
        self.follow=btn('跟随 QQ',self.follow_toggle,'sync','soft')
        self.follow.setFixedHeight(28);subtitle.addWidget(self.follow)
        sl.addLayout(subtitle)
        self.chats=QListWidget();self.chats.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chats.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.chats.setSpacing(0);self.chats.setMouseTracking(True)
        self.chats.setSelectionMode(QAbstractItemView.NoSelection)
        self.delegate=rail.ConversationDelegate(self.chats);self.chats.setItemDelegate(self.delegate)
        self.chats.itemPressed.connect(lambda i:setattr(self,'press_key',tuple(i.data(Qt.UserRole))))
        self.chats.itemClicked.connect(self.click_row)
        self.chats.itemActivated.connect(lambda i:self.click_row(i,True))
        self.nochat=label('打开 QQ 会话后自动同步',12,MUTED);self.nochat.setAlignment(Qt.AlignCenter)
        sl.addWidget(self.nochat);sl.addWidget(self.chats,1);sl.addWidget(line())
        footer_status=box(edges=(15,5,13,1),gap=3)
        self.liststate=label('等待 QQ 列表',11,MUTED)
        footer_status.addWidget(self.liststate,1)
        self.rescan=btn('',self.reload_inbox,'sync',tip='重新同步 QQ 会话列表')
        footer_status.addWidget(self.rescan);sl.addLayout(footer_status)
        bottom=box(edges=(15,1,14,8),gap=9)
        l=label();l.setPixmap(ic('lock',TEAL).pixmap(18,18));bottom.addWidget(l)
        self.modelstate=label('本地模型加载中',12,MUTED);bottom.addWidget(self.modelstate);bottom.addStretch()
        self.pauseb=btn('',self.pause,'pause',tip='暂停监听');bottom.addWidget(self.pauseb);sl.addLayout(bottom)
        self.div=surface(LINE);self.div.setFixedWidth(1);wrap.addWidget(self.div)
        content=box(vertical=True);wrap.addLayout(content,1)
        top=surface('#FFFFFF');th=box(top,False,(18,10,13,10),6);top.setFixedHeight(74)
        self.titlebox=box(vertical=True,gap=4)
        self.title=label('等待 QQ',17,DARK,True)
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.titlebox.addWidget(self.title)
        stat=box(gap=5)
        self.dot=label('●',11,TEAL);self.detail=label('',12,MUTED)
        self.detail.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        stat.addWidget(self.dot);stat.addWidget(self.detail,1);self.titlebox.addLayout(stat)
        th.addLayout(self.titlebox,1)
        self.cancelbtn=btn('取消',self.cancel_switch,kind='flat');self.cancelbtn.hide()
        th.addWidget(self.cancelbtn)
        self.dual=btn('',self.toggle_dual,'text',tip='日语 / 双语');self.dual.setCheckable(True)
        self.pin=btn('',self.toggle_pin,'pin',tip='置顶');self.pin.setCheckable(True)
        self.compact=btn('',self.compact_toggle,'mini',tip='切换小窗')
        self.more=btn('',self.menu,'more',tip='更多操作')
        for w in (self.dual,self.pin,self.compact,self.more):th.addWidget(w)
        content.addWidget(top);content.addWidget(line())
        self.chat=QScrollArea();self.chat.setWidgetResizable(True);self.chat.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chat.setFrameShape(QFrame.NoFrame)
        self.chat.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        content.addWidget(self.chat,1)
        self.jump=btn('回到最新',self.latest,'down','soft');self.jump.hide()
        content.addWidget(self.jump,0,Qt.AlignHCenter)
        self.chat.verticalScrollBar().valueChanged.connect(self.scroll_check)
        self.toast=label('',12,'#975324');self.toast.setStyleSheet('background:#FFF2DD;color:#8A5025;padding:7px 13px')
        self.toast.setWordWrap(True);self.toast.hide();content.addWidget(self.toast)
        self.toasttimer=QTimer(self);self.toasttimer.setSingleShot(True);self.toasttimer.timeout.connect(self.toast.hide)
        footer=surface('#FFFFFF');content.addWidget(line());content.addWidget(footer)
        self.foot=box(footer,True,(16,11,16,12),6)
        self.edit=Composer()
        self.edit.setFont(font(15));self.edit.setTabChangesFocus(True);self.edit.setFixedHeight(62)
        self.edit.setPlaceholderText('输入要发到 QQ 的原文…')
        self.edit.textChanged.connect(self.on_edit);self.edit.submit.connect(self.send)
        self.foot.addWidget(self.edit)
        tools=box(gap=4)
        self.restore=btn('收起 QQ',self.fold_toggle,'tray','flat')
        tools.addWidget(self.restore);tools.addStretch()
        self.keys=label('Ctrl + Enter',11,MUTED);tools.addWidget(self.keys)
        self.sendb=btn('发送原文',self.send,'send','primary')
        tools.addSpacing(5);tools.addWidget(self.sendb);self.foot.addLayout(tools)
        self.redraw=QTimer(self);self.redraw.setSingleShot(True);self.redraw.timeout.connect(self.draw)
        self.pump_timer=QTimer(self);self.pump_timer.timeout.connect(self.pump)
        self.setWindowFlag(Qt.WindowStaysOnTopHint,self.opts['pin'])
        self.layout_mode(True);self.sidebar_list();self.draw(True);self.controls()
    def start(self):
        self.svc.outside=self.opts['outside'] and not self.testing
        self.svc.index=self.opts['index']
        if not self.testing:self.svc.cache.enable(self.opts['cache'])
        self.svc.start();self.pump_timer.start(140)
    @property
    def room(self):return self.feed.rooms.get(self.selected)
    def save(self):
        if self.testing:return
        try:
            temp=SETTINGS.with_suffix('.tmp');temp.write_text(json.dumps(dict(self.opts,quiet_version=1),indent=2),'utf8');temp.replace(SETTINGS)
        except OSError:self.tell('当前目录不可写，设置只在本次运行中有效')
    def tell(self,s,ms=5800):
        self.toast.setText(s);self.toast.show();self.toasttimer.start(ms)
    def layout_mode(self,initial=False):
        mini=self.opts['mini']
        self.sidebar.setVisible(not mini);self.div.setVisible(not mini)
        self.compact.setIcon(ic('full' if mini else 'mini'))
        self.compact.setToolTip('展开会话列表' if mini else '切换小窗')
        self.compact.setAccessibleName(self.compact.toolTip())
        self.keys.setVisible(not mini)
        self.edit.setFixedHeight(46 if mini else 64)
        self.setMinimumSize(340 if mini else 710,390 if mini else 475)
        area=self.screen().availableGeometry()
        wanted=self.sizes.get(mini,QSize(390,555) if mini else QSize(920,690))
        right=self.frameGeometry().right();top=self.frameGeometry().top()
        self.resize(min(wanted.width(),area.width()-28),min(wanted.height(),area.height()-62))
        if initial:
            self.move(area.right()-self.width()-18,area.top()+max(0,(area.height()-self.height()-40)//2))
        else:
            self.move(max(area.left(),min(right-self.width(),area.right()-self.width()-10)),max(area.top(),min(top,area.bottom()-self.height()-44)))
        self.redraw.start(80)
    def compact_toggle(self):
        if self.isMaximized():self.showNormal()
        self.sizes[self.opts['mini']]=self.size()
        self.opts['mini']=not self.opts['mini']
        self.layout_mode();self.save()
    def toggle_pin(self):
        self.opts['pin']=not self.opts['pin']
        self.setWindowFlag(Qt.WindowStaysOnTopHint,self.opts['pin']);self.show();self.controls();self.save()
    def toggle_dual(self):
        self.opts['dual']=not self.opts['dual'];self.draw();self.sidebar_list();self.controls();self.save()
    def follow_toggle(self):
        self.opts['follow']=not self.opts['follow'];self.browsing=False
        if self.opts['follow'] and self.last_active:self.select(self.last_active)
        self.controls();self.save()
    def settings(self):
        dlg=Prefs(self)
        if dlg.exec()!=QDialog.Accepted:return
        was=self.opts.copy();self.opts.update(dlg.values())
        self.svc.interval=self.opts['interval']
        self.svc.outside=self.opts['outside'] and not self.testing
        self.svc.index=self.opts['index']
        if not self.testing and was['cache']!=self.opts['cache']:
            self.svc.cache.enable(self.opts['cache'])
            if not self.opts['cache']:self.tell('加密缓存删除失败，请检查权限' if self.svc.cache.error else '已清除本机缓存文件')
        self.svc.wake.set()
        if was['pin']!=self.opts['pin']:self.setWindowFlag(Qt.WindowStaysOnTopHint,self.opts['pin']);self.show()
        if self.opts['fold']!=was['fold']:
            self.auto_done.clear()
            if not self.opts['fold']:self.parked.clear()
        if self.opts['follow'] and self.last_active:self.select(self.last_active)
        self.controls();self.draw();self.save()
    def pause(self):
        if self.choosing or self.pending:return
        if self.svc.paused.is_set():
            self.last_scan=0
            self.svc.paused.clear();self.svc.wake.set()
        else:self.svc.paused.set();self.svc.wake.set()
        self.controls()
    def change_source(self):
        active=self.feed.rooms.get(self.last_active)
        if (not active or not active.live or not (active.snapshot.editor or active.snapshot.list_only) or not active.snapshot.contacts
                or self.svc.paused.is_set() or self.pending or self.choosing or time.monotonic()-self.last_scan>7):return
        return active.snapshot
    def choose_menu(self):
        snap=self.change_source()
        if not snap:
            self.tell('正在等待 QQ 加载可切换的会话');return
        m=QMenu(self)
        m.addSection('群助手' if snap.folder else 'QQ 已同步的会话')
        badges={e.title:e.unread for e in snap.inbox}
        for contact in snap.contacts:
            title=contact[0]
            action=m.addAction(shorten(title,14,300).replace('&','&&')+('   ['+badges[title]+']' if badges.get(title) else ''))
            if title==snap.title:action.setCheckable(True);action.setChecked(True)
            action.triggered.connect(lambda checked=False,c=contact:self.choose_chat(snap,c))
        b=self.more if self.opts['mini'] else self.choose_btn
        m.aboutToHide.connect(m.deleteLater)
        m.popup(b.mapToGlobal(QPoint(0,b.height())))
    def choose_chat(self,snap,contact):
        current=self.change_source()
        if not current or current.key!=snap.key or current.identity!=snap.identity or contact not in current.contacts:
            self.tell('会话列表已更新，请重新选择');return
        if contact[0]==current.title:self.select(current.key,True);return
        self.choosing=(snap.hwnd,contact[0]);self.confirm_by=0;self.returning=False
        self.svc.choose(current,contact)
        self.controls()
    def parent_list(self):
        snap=self.change_source()
        if not snap or not snap.folder:
            self.tell('正在等待 QQ 群助手列表');return
        self.returning=True;self.choosing=(snap.hwnd,'主列表');self.confirm_by=0
        self.svc.parent_list(snap);self.controls()
    def menu(self):
        m=QMenu(self)
        if self.opts['mini']:
            snap=self.change_source()
            if snap and snap.folder:m.addAction('返回 QQ 主列表',self.parent_list)
            m.addAction('切换会话',self.choose_menu).setEnabled(bool(self.change_source()))
            if self.feed.rooms:
                recent=m.addMenu('回看会话')
                for key,room in self.feed.rooms.items():
                    recent.addAction(shorten(room.title,13,200).replace('&','&&'),lambda checked=False,k=key:self.select(k,True))
            m.addAction('设置',self.settings)
            m.addAction('继续监听' if self.svc.paused.is_set() else '暂停监听',self.pause)
            m.addAction('停止跟随 QQ' if self.opts['follow'] else '跟随 QQ',self.follow_toggle)
            m.addSeparator()
        if self.model is False:m.addAction('重试翻译模型',self.svc.model_retry.set)
        m.addAction('重新同步会话列表',self.reload_inbox)
        m.addAction('刷新当前已加载消息',self.refresh)
        m.addAction('清空本会话的镜像',self.clear)
        m.addAction('试译示例',self.example)
        m.addSeparator()
        m.addAction('退出 Koto',self.close)
        m.exec(self.more.mapToGlobal(QPoint(0,self.more.height())))
    def example(self):
        key=(-1,'日语试译')
        if key not in self.feed.rooms:
            self.feed.accept(Session(-1,key[1],(),[]),0)
        r=self.feed.rooms[key];r.live=False
        self.feed.clear(r)
        for i,(s,t,side) in enumerate([('小林','今天晚上有空吗？','left'),('我','有啊，怎么啦？','right'),('小林','一起去吃饭吧。','left')]):
            self.feed.add(r,Row(s,t,side,(i,)),'example')
        self.select(key,True)
    def refresh(self):
        r=self.room
        if not r or not r.live or self.svc.paused.is_set():self.tell('请先在 QQ 打开该会话并继续监听');return
        n=self.feed.backfill(r);self.draw(True);self.sidebar_list();self.tell(f'已同步 {n} 条已加载消息')
    def clear(self):
        if not self.room:return
        self.feed.clear(self.room);self.draw();self.sidebar_list()
    def fold_toggle(self):
        key=self.last_active
        if not key or not self.feed.rooms[key].live:
            if not restore_chat(key[0] if key else 0):self.tell('请先从托盘打开 QQ 聊天窗口')
            self.svc.wake.set();return
        h=key[0]
        if self.feed.rooms[key].snapshot.offscreen:
            self.svc.expand(self.feed.rooms[key].snapshot)
            self.parked.discard(h);return
        if h in self.parked or (self.feed.rooms.get(key) and self.feed.rooms[key].snapshot.minimized):
            switch_window(h,False);self.parked.discard(h)
        elif switch_window(h,True):self.parked.add(h);self.last_restore=time.monotonic()
        else:self.tell('请从托盘重新打开 QQ')
        self.svc.wake.set();self.controls()
    def reload_inbox(self):
        if self.svc.paused.is_set() or self.choosing or self.pending:return
        self.svc.reindex.set();self.svc.wake.set()
        active=self.feed.rooms.get(self.last_active)
        if not self.opts['index']:self.tell('仅刷新当前页。可在设置中开启自动翻页')
        elif active and active.live and not active.snapshot.offscreen:self.tell('已刷新当前页。收起 QQ 后将自动翻页')
        else:self.tell('正在重新读取 QQ 左侧会话列表',2000)
    def cancel_switch(self):
        if self.choosing and not self.confirm_by:
            self.svc.abort_switch.set();self.svc.wake.set()
    def filter_list(self,on):
        self.unread_only=on
        self.sidebar_list()
        self.chats.scrollToTop()
    def click_row(self,item,keyboard=False):
        key=tuple(item.data(Qt.UserRole))
        if not keyboard and self.press_key and key!=self.press_key:
            self.press_key=None;self.tell('列表刚刚更新，请重新点击会话');return
        self.press_key=None
        if self.choosing or self.pending:return
        if key in self.feed.rooms and self.feed.rooms[key].live:
            self.select(key,True);return
        snap=self.change_source()
        if snap and key[0]==snap.hwnd:
            entry=next((e for e in snap.inbox if e.title==key[1]),None)
            if entry:
                if not entry.enabled:self.tell('会话名称重复或无法验证，已停止切换');return
                self.choose_chat(snap,entry.token);return
        if key in self.feed.rooms:self.select(key,True);return
        self.tell('当前无法确认目标，请等待 QQ 同步')
    def sidebar_list(self):
        query=self.find.text().strip().casefold()
        active=self.feed.rooms.get(self.last_active)
        snap=active.snapshot if active else None
        rows=snap.inbox if snap else ()
        self.parent_btn.setVisible(bool(snap and snap.folder))
        lines=[];known=set();badges=0
        def matches(title,preview,r):
            if not query or query in title.casefold() or query in preview.casefold():return True
            return bool(r and any(query in (m.cn+m.ja+m.sender).casefold() for m in r.messages))
        for e in rows:
            key=(snap.hwnd,e.title);r=self.feed.rooms.get(key);known.add(key)
            if e.unread:badges+=1
            if self.unread_only and not e.unread:continue
            preview=e.preview
            translated=self.preview_cache.get(preview,'') or self.svc.cache.get(preview)
            if not matches(e.title,preview+' '+translated,r):continue
            if not translated and preview and not e.draft and preview not in self.preview_cache and not self.testing:
                if len(self.preview_waiting)<6 and preview not in self.preview_waiting and HAN.search(preview) and not re.search('[ぁ-んァ-ヶ]',preview):
                    if self.svc.preview(preview):self.preview_waiting.add(preview)
            if e.duplicate:display='同名会话 · 暂不可切换'
            else:
                display=translated or preview
                if not display and r and r.messages:display=r.messages[-1].ja or r.messages[-1].cn
                if not display:display='暂无消息预览'
            if e.cached:display='缓存 · '+display
            lines.append(rail.Line(key,e.title,display,e.clock,e.unread,e.muted,key==self.selected,key==self.last_active and active.live,not e.enabled))
        history=[]
        for key,r in self.feed.rooms.items():
            if key in known or (r.snapshot and r.snapshot.list_only):continue
            if snap and r.snapshot and snap.folder!=r.snapshot.folder and not r.live:continue
            last=r.messages[-1] if r.messages else None
            title=r.title or 'QQ 会话'
            preview=(last.ja or last.cn) if last else '等待新消息'
            if self.unread_only:continue
            if not matches(title,preview,r):continue
            if not r.live and key[0]!=-1:preview='回看 · '+preview
            row=rail.Line(key,title,preview,'',str(r.unread) if not rows and r.unread else '',False,key==self.selected,r.live,not r.live)
            if r.live:lines.insert(0,row)
            else:history.append(row)
        lines.extend(history)
        rail.populate(self.chats,self.delegate,lines)
        self.choose_btn.setText('全部')
        self.unread_btn.setText('未读'+(' '+str(badges) if badges else ''))
        for b,on in ((self.choose_btn,not self.unread_only),(self.unread_btn,self.unread_only)):
            b.setObjectName('soft' if on else 'flat')
            b.style().unpolish(b);b.style().polish(b)
        self.nochat.setVisible(not lines)
        self.nochat.setText('未找到相关会话' if query else '暂无已同步的未读会话' if self.unread_only else '正在等待 QQ 会话')
        state='等待 QQ 连接'
        if active and active.live:
            state={'sync':'正在同步','partial':'已加载','ready':'已同步','cached':'含缓存'}.get(snap.list_status,'已加载')+f' {len(rows)} 个会话'
            if badges:state+=f' · {badges} 个未读'
        self.liststate.setText(state)
    def select(self,key,manual=False):
        if isinstance(key,list):key=tuple(key)
        if key not in self.feed.rooms:return
        if manual:self.browsing=key!=self.last_active
        if self.room:self.room.draft=self.edit.toPlainText()
        self.selected=key
        self.room.unread=0
        self.edit.blockSignals(True);self.edit.setPlainText(self.room.draft);self.edit.moveCursor(QTextCursor.End);self.edit.blockSignals(False)
        self.draw(True);self.sidebar_list();self.controls()
    def on_edit(self):
        if self.room:self.room.draft=self.edit.toPlainText()
        self.controls()
    def send(self):
        r=self.room
        if not r or self.pending or self.choosing or not self.sendb.isEnabled():return
        text=self.edit.toPlainText()
        if not text.strip() or self.svc.paused.is_set():return
        if not r.live or not r.snapshot.editor or time.monotonic()-self.last_scan>7:
            self.tell('请先在 QQ 确认当前会话');return
        self.pending=(r.key,text)
        self.svc.send(r.snapshot,text);self.controls()
    def controls(self):
        r=self.room;paused=self.svc.paused.is_set()
        busy=bool(self.pending or self.choosing)
        self.choose_btn.setEnabled(not busy);self.unread_btn.setEnabled(not busy)
        self.cancelbtn.setVisible(bool(self.choosing and not self.confirm_by))
        self.parent_btn.setEnabled(not busy and not paused)
        self.rescan.setEnabled(not busy and not paused)
        self.more.setEnabled(not busy)
        if paused:self.liststate.setText('已暂停同步')
        self.pauseb.setEnabled(not busy)
        self.chats.setEnabled(not busy)
        self.follow.setText('跟随中' if self.opts['follow'] else '跟随 QQ')
        self.dual.setChecked(self.opts['dual']);self.pin.setChecked(self.opts['pin'])
        self.pauseb.setIcon(ic('play' if paused else 'pause'))
        self.pauseb.setToolTip('继续监听' if paused else '暂停监听')
        h=self.last_active[0] if self.last_active else 0
        active=self.feed.rooms.get(self.last_active)
        mini=bool(active and active.snapshot.minimized)
        self.restore.setEnabled(not busy and not (active and active.live and not active.snapshot.hwnd))
        self.restore.setText(('展开 QQ' if mini or h in self.parked else '收起 QQ') if active and active.live else '手动展开 QQ')
        self.modelstate.setText({None:'正在加载翻译模型',True:'本机离线翻译',False:'本地模型重试中'}[self.model])
        title=(r.title or 'QQ 会话') if r else 'Koto 日语镜像'
        self.title.setText(shorten(title,17,max(110,self.width()-(186 if self.opts['mini'] else 438))));self.title.setToolTip(title)
        connected=bool(r and r.live and not paused and not self.fatal)
        if self.choosing:status=('核对 ' if self.confirm_by else '定位 ')+shorten(self.choosing[1],12,118)+'…'
        elif self.pending:status='正在操作 QQ，请稍候…'
        elif self.fatal:status='监听异常，请重启 Koto'
        elif paused:status='已暂停监听'
        elif not r:status=self.status
        elif r.snapshot.list_only and connected:status=('屏幕外同步 · ' if r.snapshot.offscreen else '')+'请选择会话'
        elif r.key[0]==-1:status='示例会话 · 不会发送到 QQ'
        elif not connected:status='后台等待重连 · 保留草稿' if not self.online else '仅回看 · 会话已切换'
        else:
            status='屏幕外同步' if r.snapshot.offscreen else '已最小化 · 可能延迟' if r.snapshot.minimized else '后台同步' if r.snapshot.background else '同步中'
            status+='  ·  '+('双语' if self.opts['dual'] else '日语')
            if r.snapshot.ambiguous:status+='  ·  同名只读'
            elif not r.snapshot.editor:status+='  ·  只读'
            elif r.snapshot.draft:status+='  ·  QQ 已有草稿'
        if self.model is False:status='模型加载失败，20 秒后重试'
        self.detail.setText(status);self.detail.setToolTip(status)
        self.dot.setStyleSheet('color:'+('#0AA887' if connected else '#D99E46'))
        self.edit.setReadOnly(busy or not r or r.snapshot.list_only or r.key[0]<0)
        self.edit.setPlaceholderText('输入原文，Ctrl + Enter 发送' if connected and r.snapshot.editor else ('等待 QQ 聊天窗口' if not r else '当前不可发送'))
        draft=self.edit.toPlainText()
        ok=connected and r.snapshot.editor and not r.snapshot.draft and not busy and bool(draft.strip()) and len(draft)<=2000
        self.sendb.setEnabled(bool(ok and time.monotonic()-self.last_scan<=7));self.sendb.setToolTip('QQ 已有草稿，为防止覆盖暂时停止发送' if connected and r.snapshot.draft else '按原文发送至 '+title)
        self.sendb.setText('核对中…' if self.pending else '发送原文')
        self.keys.setText(f'{len(draft)}/2000' if len(draft)>1500 else 'Ctrl + Enter')
    def scroll_check(self):
        if self.scroll_lock:return
        bar=self.chat.verticalScrollBar()
        self.jump.setVisible(bar.maximum()-bar.value()>90)
    def latest(self):
        b=self.chat.verticalScrollBar();b.setValue(b.maximum());self.jump.hide()
    def draw(self,bottom=False):
        bar=self.chat.verticalScrollBar()
        prev=bar.value();jump=bottom or bar.maximum()-bar.value()<85
        self.scroll_lock=True
        w=surface(PAPER);area=box(w,True,(14,10,14,13),2)
        width=max(235,self.chat.viewport().width()-38)
        r=self.room
        if not r or not r.messages:
            area.addStretch()
            mark=label();mark.setPixmap(logo(50));area.addWidget(mark,0,Qt.AlignCenter)
            area.addSpacing(10)
            area.addWidget(label('选择会话' if r and r.snapshot.list_only else '等待新消息' if r else '打开 QQ 会话',17,DARK,True),0,Qt.AlignCenter)
            note=label('这里会显示自动翻译的消息' if r else '连接后，中文消息会自动译成日语',12,MUTED)
            area.addWidget(note,0,Qt.AlignCenter)
            area.addSpacing(12)
            if not r or not r.snapshot.list_only:area.addWidget(btn('同步已加载消息' if r else '试译示例',self.refresh if r else self.example,'sync','soft'),0,Qt.AlignCenter)
            area.addStretch()
        else:
            page=r.messages[-80:]
            if page[0].origin=='recent':area.addWidget(label('最近消息',11,MUTED),0,Qt.AlignHCenter)
            for m in page:
                area.addWidget(Bubble(m,self.opts,width))
            area.addStretch()
        self.chat.setWidget(w)
        def place():
            self.scroll_lock=False
            if jump:self.latest()
            else:bar.setValue(prev);self.scroll_check()
        QTimer.singleShot(0,place)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'redraw'):self.redraw.start(110);self.controls()
    def process_scan(self,shots,n,errors):
        old_live={k for k,r in self.feed.rooms.items() if r.live}
        for r in self.feed.rooms.values():r.live=False
        self.online=len(shots)
        # Never show QQ in response to a disconnect. The manual button is the only restore path.
        for snap in shots:
            if not snap.minimized:self.parked.discard(snap.hwnd)
        self.status='正在后台重连' if errors else '等待可用的 QQ 会话' if n else '等待 QQ 登录'
        refresh=sidebar=False
        for snap in reversed(shots):
            r,changes=self.feed.accept(snap,self.opts['recent'])
            if changes:
                sidebar=True
                if r.key==self.selected:refresh=True
                else:r.unread+=sum(m.origin=='live' and m.side!='right' for m in changes)
            if snap.hwnd and self.opts['fold'] and snap.hwnd not in self.auto_done and not self.testing and ((snap.title and snap.editor) or snap.list_only):
                self.auto_done.add(snap.hwnd)
                if not snap.minimized and switch_window(snap.hwnd,True):self.parked.add(snap.hwnd);self.last_restore=time.monotonic()
        new_live={s.key for s in shots}
        if new_live!=old_live:sidebar=True
        sig=(shots[0].key,shots[0].inbox,shots[0].list_status,shots[0].folder) if shots else None
        if sig!=self.last_list:self.last_list=sig;sidebar=True
        if self.choosing and self.confirm_by and any(
                s.hwnd==self.choosing[0] and s.inbox and
                ((self.returning and not s.folder) or (not self.returning and s.folder and self.choosing[1]==s.folder))
                for s in shots):
            self.choosing=None;self.confirm_by=0;self.returning=False
            self.find.clear();self.filter_list(False)
        if self.choosing and self.confirm_by and not self.returning and self.choosing in new_live:
            chosen=self.choosing
            self.choosing=None;self.confirm_by=0
            self.select(chosen,True);refresh=False
        if shots:
            key=shots[0].key
            changed=self.last_active!=key
            self.last_active=key;self.last_scan=time.monotonic()
            if not self.selected or (changed and self.opts['follow'] and not self.choosing):
                self.browsing=False
                self.select(key);sidebar=refresh=False
        if sidebar:self.sidebar_list()
        if refresh:self.draw()
        if self.room and self.room.messages and self.room.messages[-1].kind=='preview':self.detail.setToolTip('正在等待 QQ 加载完整消息')
        self.controls()
    def pump(self):
        changed=side=False
        while True:
            try:k,data=self.svc.events.get_nowait()
            except queue.Empty:break
            if k=='model':
                self.model=data
                if not data:self.tell('本地模型暂时无法启动。请释放一些内存，Koto 将自动重试。',15000)
                self.controls()
            elif k=='notice':self.tell(data)
            elif k=='fatal':self.fatal=True;self.controls()
            elif k=='scan' and not self.svc.paused.is_set():self.process_scan(*data)
            elif k=='list' and not self.svc.paused.is_set():
                r=self.feed.rooms.get(self.last_active)
                if r and r.live and r.key==data.key and r.snapshot.identity==data.identity and r.snapshot.folder==data.folder:
                    snap=r.snapshot
                    snap.contacts,snap.inbox,snap.list_status=data.contacts,data.inbox,data.list_status
                    if data.ambiguous:
                        snap.ambiguous=True;snap.editor=False;self.controls()
                    self.last_list=(snap.key,snap.inbox,snap.list_status,snap.folder)
                    side=True
            elif k=='preview':
                src,ja=data
                self.preview_waiting.discard(src)
                self.preview_cache[src]=ja or src
                if len(self.preview_cache)>1000:self.preview_cache.popitem(last=False)
                side=True
            elif k=='translated':
                key,num,ja=data
                r=self.feed.rooms.get(key)
                if not r:continue
                for item in reversed(r.messages):
                    if item.id!=num:continue
                    item.ja=ja;item.state='ready' if ja else 'failed'
                    if key==self.selected:changed=True
                    side=True;break
            elif k=='chosen':
                hwnd,title,ok,msg=data
                if ok:self.confirm_by=time.monotonic()+7
                else:
                    self.choosing=None;self.confirm_by=0;self.tell(msg)
                self.controls()
            elif k=='sent':
                key,text,kind,msg=data
                self.pending=None
                r=self.feed.rooms.get(key)
                if r and kind=='accepted' and r.draft==text:
                    r.draft=''
                    if self.selected==key:self.edit.clear()
                self.tell(msg,3000 if kind=='accepted' else 12000)
                self.controls()
        if self.choosing and self.confirm_by and time.monotonic()>self.confirm_by:
            self.choosing=None;self.confirm_by=0
            self.tell('未确认所选会话，请核对顶部名称。不会自动发送。')
            self.controls()
        if changed and not self.redraw.isActive():self.redraw.start(100)
        if side:self.sidebar_list()
        if self.sendb.isEnabled() and time.monotonic()-self.last_scan>7:self.controls()
    def closeEvent(self,evt):
        if self.pending:
            self.tell('正在核对 QQ 操作，请稍候');evt.ignore();return
        self.svc.abort_switch.set()
        self.exiting=True;self.svc.shutdown()
        self.pump_timer.stop();evt.accept()
