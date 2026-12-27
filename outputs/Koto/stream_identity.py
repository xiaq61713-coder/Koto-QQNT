"""Per-chat sender hints. No message text, UIA handles or image data on disk."""
import time,re
from collections import OrderedDict
from stream_source import AVATAR,UNPLACED,with_side
from qq_access import owner

def valid_name(name):
    return isinstance(name,str) and 0<len(name)<=100 and name not in ('QQ','我','群成员')

def room_key(title,group):
    return ('g:' if group else 'd:')+title

class IdentityBook:
    MAX_ROOMS=96
    MAX_IDS=160
    def __init__(self,cache):
        self.cache=cache
        self.nickname=''
        self.rooms=OrderedDict()
        self.last_hits=0
        data=cache.identity if cache.enabled else {}
        if not isinstance(data,dict) or data.get('version')!=1:return
        nick=data.get('nickname')
        if valid_name(nick):self.nickname=nick
        rooms=data.get('rooms')
        if not isinstance(rooms,dict):return
        for k,v in list(rooms.items())[-self.MAX_ROOMS:]:
            if not isinstance(v,dict) or not isinstance(k,str):continue
            try:
                if not 0<=time.time()-float(v['stamp'])<=30*86400:continue
                ids=v['ids']
                if not isinstance(ids,dict) or len(ids)>self.MAX_IDS:continue
                if not all(re.fullmatch(r'\d{15,22}',uid) and type(side)==bool for uid,side in ids.items()):continue
                if not all(isinstance(v[key],str) and len(v[key])<=100 for key in ('auto','manual','host')):continue
                if not isinstance(v['blocked'],list) or not all(valid_name(n) for n in v['blocked']):continue
                self.rooms[k]=v
            except (KeyError,TypeError,ValueError):continue
    def publish(self):
        while len(self.rooms)>self.MAX_ROOMS:self.rooms.popitem(last=False)
        self.cache.save_identity(dict(version=1,nickname=self.nickname,rooms=dict(self.rooms)))
    def reset(self):
        self.rooms.clear();self.nickname='';self.last_hits=0;self.publish()
    def configure(self,nickname,key='',manual=''):
        self.nickname=nickname.strip()[:100]
        if key:
            item=dict(self.rooms.get(key,self.empty()))
            item.update(manual=manual.strip()[:100],stamp=time.time())
            self.rooms[key]=item;self.rooms.move_to_end(key)
        self.publish()
    @staticmethod
    def empty():
        return dict(auto='',manual='',host='',blocked=[],ids={},stamp=0)
    def apply(self,scope,group,rows):
        self.last_hits=0
        if not scope or not rows:return rows
        h,title=scope
        key=room_key(title,group)
        # A window handle is only a session hint. After QQ restarts require
        # matching message IDs before carrying automatic names across sessions.
        host=str(owner(h))+'/'+str(h)
        old=self.rooms.get(key) or self.empty()
        ids=old['ids']
        confirmed=[m for m in rows if m.side_rank==AVATAR and re.fullmatch(r'\d{15,22}',m.uid)]
        if not confirmed and not ids and not old['manual'] and not self.nickname:return rows
        mismatch=any(m.uid in ids and ids[m.uid]!=m.own for m in confirmed)
        overlap=any(m.uid in ids for m in rows)
        trusted=not mismatch and (overlap or old['host']==host)
        if not trusted and (confirmed or mismatch):ids={}
        auto=old['auto'] if trusted else ''
        blocked=set(old['blocked']) if trusted else set()
        right={m.sender for m in confirmed if m.own and not m.anonymous and valid_name(m.sender)}
        left={m.sender for m in confirmed if not m.own and not m.anonymous}
        if right:auto=next(m.sender for m in reversed(confirmed) if m.own and m.sender in right and not m.anonymous)
        # A group nickname never migrates to other groups. Global nickname
        # is supplied explicitly and only fills gaps in the local evidence.
        alias=old['manual'] or auto or self.nickname
        blocked.update(left & (right|{alias,auto,self.nickname,old['manual']}))
        blocked={n for n in blocked if valid_name(n)}
        if confirmed or mismatch:
            updated=dict(ids)
            for m in confirmed:updated[m.uid]=m.own
            if len(updated)>self.MAX_IDS:updated=dict(list(updated.items())[-self.MAX_IDS:])
            item=dict(old,auto=auto,blocked=sorted(blocked)[-16:],ids=updated,host=host)
            if item!=old:
                item['stamp']=time.time()
                self.rooms[key]=item;self.rooms.move_to_end(key);self.publish()
            ids=updated
        result=[]
        for m in rows:
            if m.side_rank!=AVATAR and m.sender!='QQ':
                if m.uid in ids:
                    m=with_side(m,ids[m.uid],m.side_rank)
                    self.last_hits+=1
                elif m.side_rank==UNPLACED and not m.anonymous and valid_name(m.sender):
                    if m.sender in blocked:
                        m=with_side(m,False,UNPLACED)
                    elif m.sender==alias and (not right or alias in right):
                        m=with_side(m,True,UNPLACED)
                        self.last_hits+=1
            result.append(m)
        return tuple(result)
