"""Read QQ's own popups and expose native context menus without choosing actions."""
import ctypes as ct
from ctypes import wintypes as wt
from stream_geometry import bounds,current as adjusted
from native_view import frame,inside,overlap
from qq_access import u,role,children,name,walk,owner,is_qq,rid,it

class FloatingPanels:
    """Windowless QQ flyouts, including application-role mention lists.
    Scan the layout containers, never the virtual message list or text values.
    """
    roles={'application','dialog','alertdialog','listbox','menu','tree','tooltip','grid'}
    types={50003,50008,50009,50022,50023,50025,50028,50032}
    def __init__(self,r,renderer):
        self.root=r.api.RawViewWalker.GetFirstChildElement(r.api.ElementFromHandle(renderer))
        self.request=r.api.CreateCacheRequest()
        self.request.TreeScope=3
        self.request.TreeFilter=r.api.RawViewCondition
        for prop in (30001,30003,30101):self.request.AddProperty(prop)

    @staticmethod
    def section(rect,pane):
        x,y,r,b=rect;left,top,right,bottom=pane
        x,y,r,b=max(x,left),max(y,top),min(r,right),min(b,bottom)
        if r-x<24 or b-y<9:return
        # A layout shell and QQ's own message application may be off by a
        # few physical pixels on a fractional-DPI screen.
        if r-x>=right-left-10 and b-y>=bottom-top-10:return
        return x,y,r,b

    def read(self,pane):
        pending=[(self.root,0,False)];result=[]
        for _ in range(16):
            if not pending:break
            node,depth,portal=pending.pop(0)
            for el in children(node.BuildUpdatedCache(self.request)):
                rect=bounds(el);kind=el.CachedControlType;tag=role(el)
                if tag in ('main','navigation','toolbar','textbox') or kind in (50004,50021):continue
                if kind not in (50026,50030,50033) and kind not in self.types and tag not in self.roles:continue
                cut=self.section(rect,pane)
                if cut:
                    # Structural siblings of the chat area (including new
                    # unlabelled popup wrappers) can also contain a panel.
                    if (tag in self.roles or kind in self.types or
                        (kind==50026 and (portal or depth<=2) and cut[2]-cut[0]>=58 and cut[3]-cut[1]>=22)):
                        if depth==0 and (tag in ('menu','dialog','listbox') or kind in (50009,50025)):
                            continue  # Popups.read owns these, including QQ menu commands.
                        result.append(('flyout',rect))
                    continue
                if depth>=6 or tag=='application' or kind==50032:continue
                zero=rect[2]<=rect[0] or rect[3]<=rect[1]
                if zero and depth<3:
                    pending.append((el,depth+1,True))
                elif overlap(rect,pane) and kind in (50026,50030,50033):
                    pending.append((el,depth+1,portal))
        return tuple(dict.fromkeys(result))

def toolbar_kind(label):
    if label=='表情':return 'emoji'
    if label=='文件弹出菜单':return 'files'
    if label.startswith('截图') and label.endswith('弹出菜单'):return 'snip'

class ToolbarGuard:
    """Reserve a flyout on the physical release, then defer to actual UIA bounds."""
    def __init__(self):
        self.armed=None;self.pending=None;self.sizes={}
    def press(self,h,point,buttons):
        x,y=point
        self.pending=None
        self.armed=next(((h,kind,box) for kind,box in buttons
            if box[0]<=x<box[2] and box[1]<=y<box[3]),None)
    def release(self,h,point,scale,now):
        armed=self.armed;self.armed=None
        if not armed or armed[0]!=h:return
        _,kind,box=armed
        x,y,r,b=box
        if not (x<=point[0]<r and y<=point[1]<b):return
        width,height=self.sizes.get(kind,{'emoji':(450,338),'snip':(211,187),'files':(266,86)}[kind])
        if kind=='emoji':
            left=x-12*scale;bottom=y
        else:
            left=(x+r)/2-(6+width/2)*scale;bottom=y-4*scale
        rect=tuple(round(z) for z in (left,bottom-height*scale,left+width*scale,bottom))
        self.pending=(h,kind,rect,scale,now+.95)
    def resolve(self,h,actual,now):
        if not self.pending:return actual
        host,kind,box,scale,until=self.pending
        if host==h and not actual and now<until:return (('reserve',box),)
        self.pending=None
        if host==h and actual and actual[0][0]=='editor':
            x,y,r,b=actual[0][1]
            if 80*scale<r-x<650*scale and 35*scale<b-y<550*scale:
                self.sizes[kind]=((r-x)/scale,(b-y)/scale)
        return actual

class EditorPanels:
    """Only the editor surface and the compact toolbar subtree, never sticker contents."""
    def __init__(self,r,editor):
        self.editor=editor;self.buttons=();self.toggles={}
        self.shallow=r.api.CreateCacheRequest()
        self.shallow.TreeScope=3
        self.shallow.TreeFilter=r.api.RawViewCondition
        for key in (30001,30003,30101):self.shallow.AddProperty(key)
        self.tools=r.api.CreateCacheRequest()
        self.tools.TreeScope=7
        self.tools.TreeFilter=r.api.RawViewCondition
        for key in (30001,30003,30101,30005):self.tools.AddProperty(key)
    def editor_panels(self,pane):
        result=[];bars=[]
        # The emoji/sticker panel is a sibling of QQ's toolbar in the editor.
        # Ask for direct children only. A panel can have hundreds of stickers.
        for el in children(self.editor.BuildUpdatedCache(self.shallow)):
            rect=bounds(el)
            if el.CachedControlType==50021 or role(el)=='toolbar':
                bars.append(el);continue
            if rect[3]-rect[1]>26 and overlap(rect,pane) and rect[1]<pane[3]-12 and not inside(pane,rect):
                result.append(('editor',rect))
        if not result:
            buttons=[];toggles={}
            # The screenshot and file arrows put their menu under the toolbar
            # button, inside a full-window transparent dismiss surface.
            for bar in bars:
                for item in walk(bar.BuildUpdatedCache(self.tools)):
                    if item.CachedControlType==50000:
                        label=name(item);kind=toolbar_kind(label)
                        if kind and bounds(item)[2]>bounds(item)[0]:
                            buttons.append((kind,bounds(item)))
                            toggles[kind]=(label,item)
                        continue
                    if item.CachedControlType not in (50009,50008,50025) and role(item) not in ('menu','listbox','dialog'):continue
                    rect=bounds(item)
                    if overlap(rect,pane) and not inside(pane,rect) and rect[3]-rect[1]>14:
                        result.append(('editor',rect))
            self.buttons=tuple(buttons);self.toggles=toggles
        return tuple(dict.fromkeys(result))
    def close_editor(self,h,rect):
        # Only invoke the same verified disclosure. Esc on a stale toolbar
        # menu can send the whole QQ window to the tray.
        x,y,r,b=rect
        scale=(u.GetDpiForWindow(h) or 96)/96
        for kind,box in self.buttons:
            a,c,d,e=box
            if kind=='emoji':
                match=abs(x-a+12*scale)<12*scale and abs(b-c)<8*scale and r-x>300*scale
            else:
                match=abs(x+r-a-d+12*scale)<16*scale and abs(b-c+4*scale)<8*scale
            if not match:continue
            label,button=self.toggles[kind]
            if button.CurrentName!=label or not button.CurrentIsEnabled or u.GetForegroundWindow()!=h:return False
            if toolbar_kind(label)!=kind:return False
            button.GetCurrentPattern(10000).QueryInterface(it.IUIAutomationInvokePattern).Invoke()
            return True
        return False

class Popups(EditorPanels):
    def __init__(self,r,renderer,editor):
        super().__init__(r,editor)
        self.root=r.api.RawViewWalker.GetFirstChildElement(r.api.ElementFromHandle(renderer))
    def read(self,pane):
        result=list(self.editor_panels(pane))
        if self.root:
            for el in children(self.root.BuildUpdatedCache(self.shallow)):
                rect=bounds(el)
                if (role(el) in ('menu','dialog','listbox') or el.CachedControlType in (50009,50025)) and overlap(rect,pane):
                    kind='menu' if role(el)=='menu' or el.CachedControlType==50009 else 'dialog'
                    if kind=='dialog' and role(el)=='dialog':
                        # QQ's recipient dialog has two siblings: a whole-window
                        # dimmer and the actual centered picker.
                        layers=children(el.BuildUpdatedCache(self.shallow))
                        if len(layers)==2 and bounds(layers[0])==rect:
                            inner=bounds(layers[1])
                            if inside(inner,rect) and inner[2]-inner[0]>200 and inner[3]-inner[1]>150:
                                rect=inner
                    result.append((kind,rect))
        return tuple(result)

    def invoke_action(self,reader,label,valid):
        # No positional fallbacks or fuzzy matches. Only these non-sending
        # commands can be requested by Koto's cursor menu.
        if label not in ('转发','引用','收藏','多选') or not self.root:return False
        menus=[el for el in children(self.root.BuildUpdatedCache(self.shallow))
               if role(el)=='menu' or el.CachedControlType==50009]
        if len(menus)!=1:return False
        menu=menus[0].BuildUpdatedCache(reader.raw)
        matches=[el for el in walk(menu) if role(el)=='menuitem' and name(el)==label]
        if len(matches)!=1:return False
        el=matches[0]
        if not inside(bounds(el),bounds(menu)) or not rid(el):return False
        inv=el.GetCurrentPattern(10000)
        if not inv:return False
        invoke=inv.QueryInterface(it.IUIAutomationInvokePattern)
        if not valid() or not el.CurrentIsEnabled or el.CurrentName!=label:return False
        if tuple(el.GetRuntimeId())!=rid(el) or tuple(menu.GetRuntimeId())!=rid(menu):return False
        invoke.Invoke()
        return True

def menu_target(body,pane):
    # Select only content belonging to the verified message. Do not use the
    # translation's coordinates, which can point at a completely different row.
    candidates=[]
    for el in walk(body):
        if el.CachedControlType not in (50020,50006):continue
        x,y,r,b=bounds(el)
        x=max(x,pane[0]);y=max(y,pane[1]);r=min(r,pane[2]);b=min(b,pane[3])
        if r-x>=5 and b-y>=6:
            candidates.append(((r-x)*(b-y),el,((x+r)//2,(y+b)//2)))
    if candidates:return max(candidates,key=lambda part:part[0])[1:]

def request_menu(h,row,item,body,pane,valid):
    target=menu_target(body,pane)
    if not target:return False
    el,(x,y)=target
    if not is_qq(owner(h)) or not inside(pane,frame(h)) or not valid():return False
    if row.CurrentAutomationId!=item.uid or el.CurrentName!=el.CachedName:return False
    current=el.CurrentBoundingRectangle
    if adjusted(current)!=bounds(el):return False
    pt=wt.POINT(x,y)
    if not u.ScreenToClient(h,ct.byref(pt)) or u.GetForegroundWindow()!=h:return False
    coords=(pt.x&65535)|((pt.y&65535)<<16)
    # A right click only. Do not click any menu item or change the cursor.
    return bool(u.PostMessageW(h,0x204,2,coords) and u.PostMessageW(h,0x205,0,coords))
