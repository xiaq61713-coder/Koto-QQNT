import sys
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
from stream_text import text_runs,resolve_members,render,pieces,needs
from stream_assets import body_runs
import stream_assets as sa
import stream_source as source
from types import SimpleNamespace as NS
from unittest.mock import patch
from stream_translate import cache_key
app=QApplication([])
v=Panel(NS(load=lambda:None,toggle=lambda:None))
v.resize(430,530);v.setAttribute(Qt.WA_DontShowOnScreen);v.show();app.processEvents()
tl=v.list;tl.mt=NS(get=lambda k:'写真の説明',answers={},failed=False)
def read(texts,own=True,has_pic=True):
    pic=NS(CachedControlType=50006,CachedName='图片',box=(80,20,280,230))
    text=[NS(CachedControlType=50020,CachedName=t,box=(90,245,190,269)) for t in texts]
    body=([pic] if has_pic else [])+text
    a=NS(CachedName='sender',box=(310,20,355,65) if own else (20,20,65,65))
    with patch.object(sa,'walk',side_effect=lambda el:el),patch.object(sa,'bounds',side_effect=lambda n:n.box),patch.object(source,'bounds',side_effect=lambda n:n.box),patch.object(source,'parts',return_value=(a,body)):
        return source.message(NS(CachedAutomationId='12345678901234567'),195)
for labels in [('图片',),('[图片]',),('\ufffc',),('QQ截图20000101120000.png','发送中'),('图片','98%'),('已读','[图片]'),('查看原图','1.2 MB'),('C:\\Users\\Me\\Pictures\\IMG_112.jpg',)]:
    photo=read(labels)
    assert photo.src=='' and photo.pictures==1 and photo.own,(labels,photo)
    assert [b[0] for b in tl.measure(photo,300)[0]]==['image']
for caption in [('图片','今天拍的照片'),('[图片]今天拍的照片',),('今天拍的照片',)]:
    msg=read(caption)
    assert msg.src=='今天拍的照片'
    assert [b[0] for b in tl.measure(msg,300)[0]]==['image','text']
assert read(['[图片]'],has_pic=False).src=='[图片]'
assert read(['明天发图片给你']).src=='明天发图片给你'
assert read(['照片拍得真好'],own=False).src=='照片拍得真好'
print('PASS own-photo placeholders, progress, native labels, filenames; genuine captions and plain text retained')
def check(runs,person,rest,group=(),senders=()):
    raw,spans=text_runs(runs)
    m=Msg('A','S',raw,mentions=spans)
    rows=tuple(Msg(str(i),s,'OK') for i,s in enumerate(senders))+(m,)
    linked=resolve_members(rows,group)[-1];key=linked.query
    assert needs(key),(key,pieces(key))
    seen=[]
    ja=render(key,lambda t:seen.append(t) or '訳文')
    assert ja.startswith(person) and ja!=raw and linked.src==raw and rest not in ja,(key,pieces(key),ja)
    assert not any('@' in t or '＠' in t for t in seen)
    assert not cache_key(key,True).startswith('chat3')
    print('PASS',raw,'=>',ja)
check(['@蓝天图书馆','你吃了吗'],'@蓝天图书馆','你吃了吗')
check(['@蓝天图书馆你吃了吗'],'@蓝天图书馆','你吃了吗')
check(['@张三晚上好'],'@张三','晚上好')
check(['@小王老师天气真好'],'@小王老师','天气真好',('小王','小王老师'))
check(['@小王老师天气真好'],'@小王老师','天气真好',senders=['小王老师'])
check(['@小敏今天晚上几点开黑？'],'@小敏','今天晚上几点开黑')
check(['＠Aki明天回家吗'],'＠Aki','明天回家吗')
check(['@李 老师','明天下午见。'],'@李 老师','明天下午见')
check(['@张三@李四今天还去不去'],'@张三@李四','今天还去不去')
check(['@张三 今晚来吗'],'@张三','今晚来吗')
check(['@山田さん\u2005你好'],'@山田さん','你好')
assert not needs('@蓝天图书馆')
v.close()
