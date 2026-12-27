"""Merge original messages only after checking the native selection.

Never handles contacts, the optional note, or the final Send button.
"""
import re,time
from stream_source import History,walk,children,bounds,inside,role,titleof,name,joined,frame,owner,is_qq,it,u,message
from stream_geometry import current as adjusted
from stream_capture import crops

class Changed(Exception):pass

def selection_controls(editor):
    groups=[g for g in walk(editor) if g.CachedControlType==50008
            and {'逐条转发','合并转发'} <= {joined(c) for c in children(g)}]
    if len(groups)!=1:return None
    items=children(groups[0])
    match=[el for el in items if joined(el)=='合并转发']
    if len(match)!=1:return None
    buttons=[el for el in children(match[0]) if el.CachedControlType==50000]
    tail=children(items[-1])
    if (len(buttons)!=1 or len(tail)!=1 or joined(items[-1]) or tail[0].CachedControlType!=50026
        or not any(x.CachedControlType==50006 for x in children(tail[0]))):return None
    return buttons[0],tail[0]

def check_node(row):
    for el in walk(row):
        p=children(el)
        if (len(p)>=3 and p[0].CachedControlType==50020 and not name(p[0])
            and p[1].CachedControlType in (50026,50006)):
            return p[0]

def checked(pic):
    # QQ uses a blank text node for both states. Only the checkbox pixels
    # are needed. Unknown styles or missing frames are never treated as checked.
    if pic is None or pic.width()<10 or pic.height()<10:return None
    blue=light=0
    for y in range(pic.height()):
        for x in range(pic.width()):
            px=pic.pixel(x,y)
            r,g,b=px>>16&255,px>>8&255,px&255
            blue+=int(b>193 and g>89 and b-g>35 and g-r>55)
            light+=int(min(r,g,b)>210)
    total=pic.width()*pic.height()
    if blue>total*.35 and light>total*.025:return True
    if blue<total*.025 and light>total*.55:return False
    return None

def unchanged(a,b):
    return (a and a.uid==b.uid and (b.anonymous or a.sender==b.sender)
            and (a.src,a.pictures,a.voice,a.card)==(b.src,b.pictures,b.voice,b.card))

def invoke(el):
    el.GetCurrentPattern(10000).QueryInterface(it.IUIAutomationInvokePattern).Invoke()

class Merge(History):
    def __init__(self,snap,chosen):
        super().__init__(snap,('menu',chosen[0],'多选'))
        self.chosen=chosen;self.opened=False;self.entered=False
    def same(self):
        return (u.IsWindowVisible(self.h) and not u.IsIconic(self.h) and is_qq(owner(self.h))
                and titleof(self.head.BuildUpdatedCache(self.r.lean))==self.snap[1])
    def guard(self):
        if self.cancel.is_set():raise Changed('已取消合并转发')
        if u.GetForegroundWindow()!=self.h or not self.same():raise Changed('窗口或会话已变化，已取消')
    def controls(self):
        return selection_controls(self.editor.BuildUpdatedCache(self.r.lean))
    def rows_now(self):
        self.guard()
        tree=self.main.BuildUpdatedCache(self.r.lean)
        pane=bounds(tree)
        if role(tree)!='main' or not inside(pane,frame(self.h)):raise Changed('无法核对聊天区')
        result={}
        for n in walk(tree):
            uid=n.CachedAutomationId or ''
            if not re.fullmatch(r'\d{15,22}',uid):continue
            if uid in result:raise Changed('消息标识重复，请重新选择')
            result[uid]=n
        return result,pane
    def locate(self,item):
        previous=None
        for i in range(36):
            rows,pane=self.rows_now()
            n=rows.get(item.uid)
            if n is None:
                if not rows or previous==tuple(rows):break
                previous=tuple(rows)
                target=rows[next(reversed(rows))]
            else:
                if not unchanged(message(n,(pane[0]+pane[2])/2),item):raise Changed('所选消息有变化，请重新选择')
                tick=check_node(n)
                if not tick:break
                if inside(bounds(tick),pane):return rows,pane,n,tick
                target=tick
            target.GetCurrentPattern(10017).QueryInterface(it.IUIAutomationScrollItemPattern).ScrollIntoView()
            self.cancel.wait(.21)
        raise Changed('QQ 暂时无法定位所选消息')
    def inspect(self,rows,pane,selected):
        boxes={}
        for uid,node in rows.items():
            tick=check_node(node)
            if tick and inside(bounds(tick),pane):boxes[uid]=bounds(tick)
        if not boxes:raise Changed('无法确认勾选位置')
        images=crops(self.h,boxes)
        self.guard()
        out={}
        for uid,rect in boxes.items():
            tick=check_node(rows[uid])
            current=tick.CurrentBoundingRectangle
            if adjusted(current)!=rect or rows[uid].CurrentAutomationId!=uid:
                raise Changed('消息位置已变化，请重试')
            state=checked(images.get(uid))
            if state and uid not in selected:raise Changed('QQ 中有额外勾选，已取消')
            out[uid]=state
        return out
    def select(self):
        checked_ids=set()
        todo=list(self.chosen)
        wanted={item.uid for item in todo}
        while todo:
            self.notify(f'核对原消息 {len(checked_ids)+1}/{len(self.chosen)}')
            rows,pane,_,_=self.locate(todo[0])
            states=self.inspect(rows,pane,wanted)
            # The context menu must have selected exactly its own row.
            if not checked_ids and not states.get(todo[0].uid):raise Changed('首条消息未被 QQ 选中')
            batch=[]
            for item in todo:
                if item.uid not in states:break
                row=rows[item.uid]
                if not unchanged(message(row,(pane[0]+pane[2])/2),item):raise Changed('所选消息已变化')
                if states[item.uid] is None:raise Changed('无法确认 QQ 勾选状态')
                batch.append(item)
            if not batch:raise Changed('无法核对当前消息')
            for item in batch:
                if states[item.uid]:continue
                self.guard()
                row=rows[item.uid];tick=check_node(row)
                box=tick.CurrentBoundingRectangle
                if row.CurrentAutomationId!=item.uid or bounds(tick)!=adjusted(box):
                    raise Changed('消息位置有变化，请重试')
                invoke(tick)
            required=checked_ids|{m.uid for m in batch}
            for _ in range(2):
                self.cancel.wait(.14)
                rows,pane=self.rows_now()
                states=self.inspect(rows,pane,wanted)
                if all(states.get(m.uid) and unchanged(message(rows[m.uid],(pane[0]+pane[2])/2),m)
                       for m in batch) and all(states[uid] for uid in required.intersection(states)):break
            else:raise Changed('QQ 勾选结果不一致，已取消')
            checked_ids=required
            del todo[:len(batch)]
        if checked_ids!=wanted:raise Changed('所选条数不一致')
        self.guard()
    def launch_picker(self,button):
        if not button.CurrentIsEnabled:raise Changed('QQ 合并转发按钮不可用')
        self.guard()
        invoke(button)
        self.opened=True
        self.notify('请在 QQ 选择接收人并确认')
        self.cancel.wait(.32)
        # While the picker owns focus, retain the Koto surface underneath.
        for _ in range(6000):
            if self.cancel.is_set():break
            active=u.GetForegroundWindow()
            if active==self.h:
                try:
                    if not self.scan(self.h,self.snap[3]):break
                except Exception:break
            elif not active or not is_qq(owner(active)):break
            self.cancel.wait(.12)
    def load(self,r,binding,assets):
        self.r=r;self.h=self.snap[0]
        self.main,self.head,self.editor=binding
        try:
            self.guard()
            if len({m.uid for m in self.chosen})!=len(self.chosen) or len(self.chosen)<2:
                raise Changed('请至少选择两条消息')
            if self.controls():raise Changed('请先结束 QQ 中已有的多选')
            super().load(r,binding,assets)
            if self.invoked!='多选':raise Changed('无法在 QQ 定位第一条消息')
            self.entered=True
            for _ in range(16):
                time.sleep(.065)
                if self.controls():break
            else:raise Changed('QQ 多选工具栏不可用')
            self.select()
            controls=self.controls()
            if not controls:raise Changed('QQ 多选状态已改变')
            self.launch_picker(controls[0])
        except Changed as exc:self.notify(str(exc))
        except Exception:self.notify('未能核对勾选结果，已停止')
        finally:
            if self.entered:
                try:
                    if self.same() and u.GetForegroundWindow()==self.h and not self.scan(self.h,self.snap[3]):
                        controls=self.controls()
                        if controls:invoke(controls[1]);time.sleep(.15)
                except Exception:pass
