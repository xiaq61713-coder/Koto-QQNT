"""Map QQ's accessibility pixels to the actual window after a display-scale change."""
import threading
from native_view import bounds as raw_bounds

local=threading.local()
def calibration(window,root):
    x,y,r,b=window
    l,t,right,bottom=root
    if abs(x-l)>5 or abs(y-t)>5 or min(r-x,b-y,right-l,bottom-t)<130:return
    sx=(r-x)/(right-l);sy=(b-y)/(bottom-t)
    if abs(sx-sy)>.006 or abs(sx-1)<.025 or not .48<sx<2.05:return
    # Only correct isotropic scaling errors consistent with desktop DPI steps.
    scale=min((a/b for a in (4,5,6,7,8,9,10,12) for b in (4,5,6,7,8,9,10,12)),key=lambda v:abs(v-sx))
    if abs(scale*(right-l)-(r-x))>5 or abs(scale*(bottom-t)-(b-y))>5:return
    return (x,y,scale)

def mapped(rect):
    fix=getattr(local,'fix',None)
    if not fix:return rect
    x,y,k=fix
    l,t,r,b=rect
    if l==r==t==b==0:return rect
    return (x+round((l-x)*k),y+round((t-y)*k),x+round((r-x)*k),y+round((b-y)*k))

def bounds(node):
    return mapped(raw_bounds(node))

def current(b):
    return mapped((b.left,b.top,b.right,b.bottom))
