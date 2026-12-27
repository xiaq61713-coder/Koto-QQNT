import sys
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
import stream_merge as sm
from stream_source import Msg
from unittest.mock import patch,Mock
from types import SimpleNamespace as S
group=[Msg(str(i),'test','message '+str(i)) for i in range(4)]
nodes={m.uid:S(CurrentAutomationId=m.uid,data=m,CurrentBoundingRectangle=S(left=0,top=0,right=12,bottom=12))for m in group}
class Test(sm.Merge):
 def guard(self):pass
 def locate(self,m):return nodes,(0,0,100,100),nodes[m.uid],nodes[m.uid]
 def rows_now(self):return nodes,(0,0,100,100)
 def inspect(self,rows,pane,wanted):
    if self.active-wanted:raise sm.Changed()
    return {uid:uid in self.active for uid in rows}
def attempt(already,fail=False,changed=False):
 job=Test(None,group[:3]);job.active=set(already);job.cancel=Mock()
 calls=[]
 def click(n):
    calls.append(n.CurrentAutomationId)
    if not fail:job.active.add(n.CurrentAutomationId)
 with patch.object(sm,'message',side_effect=lambda row,mid:group[-1] if changed else row.data),patch.object(sm,'invoke',side_effect=click),patch.object(sm,'check_node',side_effect=lambda n:n),patch.object(sm,'bounds',return_value=(0,0,12,12)):
    try:job.select()
    except sm.Changed:return False,calls
    return True,calls
assert attempt({'0'})==(True,['1','2'])
assert attempt(set())==(False,[])
assert attempt({'0','3'})==(False,[])
assert not attempt({'0'},True)[0]
assert attempt({'0'},changed=True)==(False,[])
print('PASS batch selection, missing first, extra selection, failed toggle, changed ID')
