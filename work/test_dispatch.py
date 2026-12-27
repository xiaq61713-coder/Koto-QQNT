import sys
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
import stream_popups as sp
from unittest.mock import patch,Mock
from types import SimpleNamespace as NS
p=sp.Popups.__new__(sp.Popups)
p.root=Mock();p.shallow=Mock()
reader=Mock()
item=Mock(CurrentName='转发',CurrentIsEnabled=True)
menu=Mock()
menu.BuildUpdatedCache.return_value=menu
item.GetRuntimeId.return_value=[1];menu.GetRuntimeId.return_value=[2]
invoke=item.GetCurrentPattern.return_value.QueryInterface.return_value.Invoke
with patch.object(sp,'children',return_value=[menu]),patch.object(sp,'role',side_effect=lambda n:'menu' if n is menu else 'menuitem'),patch.object(sp,'name',return_value='转发'),patch.object(sp,'walk',return_value=[item]) as walk,patch.object(sp,'rid',side_effect=lambda n:(2,) if n is menu else (1,)),patch.object(sp,'bounds',return_value=(5,5,40,40)):
 def dispatch(command='转发',valid=True):return p.invoke_action(reader,command,lambda:valid)
 assert not dispatch('删除') and not dispatch(valid=False)
 item.CurrentIsEnabled=False;assert not dispatch()
 item.CurrentIsEnabled=True;item.CurrentName='其他';assert not dispatch()
 item.CurrentName='转发';item.GetRuntimeId.return_value=[3];assert not dispatch()
 item.GetRuntimeId.return_value=[1];walk.return_value=[item,item];assert not dispatch()
 invoke.assert_not_called()
 walk.return_value=[item];assert dispatch()
 invoke.assert_called_once()
print('PASS mock UIA action, disabled, duplicate, changed binding, stale IDs, disallowed action')
