import sys, ctypes, queue, tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
sys.dont_write_bytecode=True
ctypes.windll.user32.SetProcessDPIAware()
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
try:
    from engine import Engine
except Exception as exc:
    messagebox.showerror('Koto','依赖加载失败，请确认 Koto 文件夹完整。\n'+str(exc)[:260])
    raise

PAPER='#F4F6F5'
INK='#173733'
DIM='#536D68'
TEAL='#086858'
WHITE='#FFFFFF'
MINT='#DFF3EB'
FONT='Microsoft YaHei UI'

class Mirror:
    def __init__(self,root):
        self.root=root
        self.engine=Engine()
        self.items={}
        self.source=tk.BooleanVar(value=False)
        self.selftoo=tk.BooleanVar(value=False)
        self.pin=tk.BooleanVar(value=False)
        self.model='加载本地模型…'
        self.dead=''
        self.status=('查找 QQ 会话…',False)
        self.timer=None
        self.scale=root.winfo_fpixels('1i')/96
        p=self.p
        root.title('Koto  ·  QQ 日语镜像')
        root.configure(bg=PAPER)
        sw,sh=root.winfo_screenwidth(),root.winfo_screenheight()
        ww=min(p(442),sw-p(30));hh=min(p(658),sh-p(96))
        root.geometry(f'{ww}x{hh}+{max(0,sw-ww-p(28))}+{max(p(10),(sh-hh)//2-p(14))}')
        root.minsize(p(380),p(406))
        root.protocol('WM_DELETE_WINDOW',self.close)
        header=self.frame(root,INK)
        header.pack(fill='x')
        top=self.frame(header,INK)
        top.pack(fill='x',padx=p(18),pady=(p(14),p(5)))
        self.label(top,'Koto',INK,WHITE,18,True,'Segoe UI').pack(side='left')
        self.label(top,'  日语镜像',INK,'#AACCC4',10).pack(side='left',pady=(p(7),0))
        self.pause_button=self.button(top,'暂停',self.pause,'#2D514C',WHITE)
        self.pause_button.pack(side='right')
        sub=self.frame(header,INK)
        sub.pack(fill='x',padx=p(18),pady=(0,p(14)))
        self.light=self.label(sub,'● ',INK,'#FFD093',10)
        self.light.pack(side='left')
        self.state=self.label(sub,'查找 QQ 会话…',INK,WHITE,9)
        self.state.pack(side='left')
        toggles=self.frame(root,WHITE)
        toggles.pack(fill='x')
        for label,var,action in [('显示原文',self.source,self.paint),('也译自己',self.selftoo,self.own),('置顶',self.pin,self.pin_window)]:
            tk.Checkbutton(toggles,text=label,variable=var,command=action,font=(FONT,9),fg=INK,bg=WHITE,selectcolor=WHITE,activebackground=WHITE,activeforeground=TEAL,bd=0,highlightthickness=0,cursor='hand2').pack(side='left',expand=True,pady=p(10))
        foot=self.frame(root,WHITE)
        foot.pack(fill='x',side='bottom')
        actions=self.frame(foot,WHITE)
        actions.pack(fill='x',padx=p(13),pady=(p(11),p(5)))
        self.button(actions,'译最近 5 条',self.recent,TEAL,WHITE).pack(side='left')
        self.button(actions,'试译示例',self.example,MINT,TEAL).pack(side='left',padx=p(7))
        self.button(actions,'清空',self.clear,WHITE,DIM).pack(side='right')
        self.hint=self.label(foot,self.model,WHITE,DIM,9)
        self.hint.pack(anchor='w',padx=p(16),pady=(p(2),p(11)))
        body=self.frame(root,PAPER)
        body.pack(fill='both',expand=True,padx=p(8),pady=p(10))
        self.text=tk.Text(body,font=('Meiryo',12),bg=PAPER,fg=INK,relief='flat',wrap='char',borderwidth=0,padx=p(12),pady=p(4),cursor='arrow',highlightthickness=0,selectbackground='#B9E2D6',selectforeground=INK)
        self.scroll=ttk.Scrollbar(body,command=self.text.yview)
        self.text.configure(yscrollcommand=self.scroll.set)
        self.scroll.pack(side='right',fill='y')
        self.text.pack(fill='both',expand=True)
        tags={
            'who':((FONT,9,'bold'),TEAL,9,3),
            'note':((FONT,9),DIM,9,3),
            'ja':(('Meiryo',13),INK,1,6),
            'src':((FONT,10),DIM,0,9),
            'idle':((FONT,12,'bold'),INK,24,9),
            'desc':((FONT,10),DIM,1,7),
            'err':((FONT,10),'#A04929',1,6)}
        for tag,(font,color,above,below) in tags.items():
            self.text.tag_configure(tag,font=font,foreground=color,spacing1=p(above),spacing2=p(3),spacing3=p(below))
        self.paint()
    def p(self,n):return round(n*self.scale)
    def frame(self,parent,color):return tk.Frame(parent,bg=color)
    def label(self,parent,s,bg,fg,size=10,bold=False,family=FONT):
        return tk.Label(parent,text=s,bg=bg,fg=fg,font=(family,size,'bold' if bold else 'normal'),padx=0,pady=0)
    def button(self,parent,s,action,bg,fg):
        return tk.Button(parent,text=s,command=action,bg=bg,fg=fg,activebackground='#BEDFD5',activeforeground=INK,bd=0,highlightthickness=0,relief='flat',font=(FONT,9,'bold'),padx=self.p(11),pady=self.p(6),cursor='hand2')
    def paint(self):
        t=self.text
        a,b=t.yview()
        t.config(state='normal')
        t.delete('1.0','end')
        if not self.items:
            t.insert('end','等待对方的新消息\n','idle')
            t.insert('end','在 QQ 中打开会话，保持窗口展开。新收到的中文会自动译成日语。\n','desc')
            t.insert('end','想先看效果？点「译最近 5 条」可读取当前已加载的双方消息，也可以用示例试译。\n','desc')
        for item in self.items.values():
            t.insert('end',item.who[:30]+'   ','who')
            t.insert('end',item.when+'   '+item.origin+'\n','note')
            t.insert('end',(item.japanese or '翻译中…')+'\n','err' if item.failed else ('ja' if item.japanese else 'desc'))
            if self.source.get() or item.failed:
                t.insert('end',item.original+'\n','src')
        t.config(state='disabled')
        if b>.97:t.see('end')
        else:t.yview_moveto(a)
    def default_hint(self):
        self.timer=None
        self.hint.config(text=self.dead or (self.model+'   ·   仅在本机处理'),fg='#A04929' if self.dead else DIM)
    def notice(self,s):
        if self.timer:self.root.after_cancel(self.timer)
        self.hint.config(text=s)
        self.timer=self.root.after(4200,self.default_hint)
    def pin_window(self):self.root.attributes('-topmost',self.pin.get())
    def own(self):self.engine.include_self=self.selftoo.get()
    def pause(self):
        if self.engine.pause.is_set():
            self.engine.pause.clear()
            self.pause_button.config(text='暂停')
            self.notice('已恢复，从当前会话重新开始')
        else:
            self.engine.pause.set()
            self.pause_button.config(text='继续')
            self.notice('已暂停读取 QQ，正在翻译的内容会完成')
    def clear(self):
        self.engine.clear()
        self.cleared_at=self.engine.seq
        self.items.clear()
        self.paint()
    def example(self):
        if not self.dead:self.engine.submit('Koto','今天晚上有空吗？一起去吃饭吧。','示例')
    def recent(self):
        if self.engine.pause.is_set():self.notice('请先继续监听')
        elif not self.dead:
            self.engine.recent.set()
            self.notice('正在读取已加载的双方文字…')
    def pump(self):
        changed=False
        eng=self.engine
        for i in range(120):
            try:kind,v=eng.events.get_nowait()
            except queue.Empty:break
            if kind=='status':self.status=v
            if kind=='model':
                self.model=v
                if not self.timer:self.default_hint()
            if kind=='notice':self.notice(v)
            if kind=='fatal':
                self.dead=v
                self.default_hint()
                eng.stop.set()
            if kind=='entry':
                if v.num<=getattr(self,'cleared_at',0):continue
                self.items[v.num]=v
                if len(self.items)>90:self.items.pop(next(iter(self.items)))
                changed=True
            if kind=='translated':
                gen,num,ja,err=v
                if gen==eng.generation and num in self.items:
                    self.items[num].japanese=ja
                    self.items[num].failed=err
                    changed=True
        if changed:self.paint()
        s,ok=self.status
        self.state.config(text='启动遇到问题' if self.dead else s)
        self.light.config(fg='#76DFC1' if ok and not self.dead else '#FFD093')
        self.root.after(150,self.pump)
    def close(self):
        self.engine.stop.set()
        self.root.withdraw()
        self.root.after(80,self.finish)
    def finish(self):
        if any(t.is_alive() for t in self.engine.threads):
            self.root.after(120,self.finish)
        else:self.root.destroy()
    def run(self):
        self.engine.start()
        self.pump()
        self.root.mainloop()
if __name__=='__main__':
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.restype=ctypes.c_void_p
    mutex=kernel.CreateMutexW(None,False,'Local\\KotoQQMirror.v1')
    if mutex and ctypes.get_last_error()==183:
        user=ctypes.windll.user32
        hwnd=user.FindWindowW(None,'Koto  ·  QQ 日语镜像')
        if hwnd:
            user.ShowWindow(hwnd,9)
            user.SetForegroundWindow(hwnd)
        sys.exit(0)
    root=tk.Tk()
    Mirror(root).run()
