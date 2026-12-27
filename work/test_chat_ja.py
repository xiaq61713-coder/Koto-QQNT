"""Synthetic strings only. No QQ navigation, clipboard or online translation."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg
from stream_text import text_runs,needs,render,pieces
from stream_translate import ChatTranslator,cache_key
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch

def msg(*runs):
    src,spans=text_runs(runs)
    return Msg('0','test',src,mentions=spans)
for runs,expected in [
 (['@山田 太郎',' 你好'],'@山田 太郎 こんにちは'),
 (['@全体成员\u2005收到'],'@全体成员\u2005了解です'),
 (['@蓝天图书馆','今天晚上几点开黑？'],'@蓝天图书馆今夜何時から一緒にゲームする？'),
 (['＠小美\u3000谢谢'],'＠小美\u3000ありがとう'),
 (['@小明 @小王 晚安'],'@小明 @小王 おやすみ'),
 (['@小张，笑死我了'],'@小张，笑いすぎて死ぬかと思った'),
 (['@小明　@朋友\u2005我也是服了'],'@小明　@朋友\u2005ほんとにもう、参ったよ'),
 (['@はなちゃん 你吃了吗'],'@はなちゃん もうご飯食べた？'),
 (['@蓝天 图书馆\u2005在吗'],'@蓝天 图书馆\u2005今いる？'),
 (['@张三'],'@张三'),
 (['你好 @张三 谢谢'],'こんにちは @张三 ありがとう'),
 (['@全体成员请回复'],'@全体成员翻訳'),
 (['@','小王','我下了'],'@小王もう落ちるね'),
 (['你好\u2005@小王\u2005www.qq.com'],'こんにちは\u2005@小王\u2005www.qq.com'),
 (['@小王 你好[微笑] a@example.com'],'@小王 こんにちは[微笑] a@example.com'),
 (['@李 老师','明天放学后见'],'@李 老师翻訳'),
 (['我在路上了，你们先吃吧，不用等我。'],'今向かってるよ、先に食べててね、待たなくていいよ。')]:
    m=msg(*runs);seen=[]
    ja=render(m.query,lambda s:seen.append(s) or '翻訳')
    assert ja==expected,(m,ja,expected,pieces(m.query))
    assert not any('@' in s or '＠' in s or '老师' in s for s in seen)
    assert m.src==''.join(runs)
assert not needs('@张三') and not needs('＠山田さん') and needs('@山田さん 我想看电影')
assert not needs('明日は何時に会う？')
print('PASS mention boundaries, spacing, mixed kana, multiple names, punctuation, emoji, mail and original text')
app=QApplication([])
assert all(not QImage(str(n)).isNull() for n in ICONS)
class Memory:
    def __init__(self):self.store={}
    def get(self,k):return self.store.get(k,'')
    def put(self,k,v):self.store[k]=v
    def flush(self,*_):pass
cache=Memory();key=msg('@小明',' 明天下午学校门口见。')
cache.store[key.src]='old translation'
mt=ChatTranslator(cache)
assert not mt.get(key.query) and mt.get('我也是服了')=='ほんとにもう、参ったよ'
v=Panel(NS(load=lambda:None,toggle=lambda:None));v.setAttribute(Qt.WA_DontShowOnScreen)
v.resize(485,510);v.show();app.processEvents()
v.list.mt=mt;v.list.setrows(tuple(Msg(str(i),s,t) for i,(s,t) in enumerate([('夏','@小明 你好'),('山','@山田さん 你吃了吗'),('青空','今天晚上几点开黑？'),('夜','我也是服了'),('雪','@全体成员\u2005收到')])),True)
v.status.setText('5 条');app.processEvents()
v.grab().save('work/mentions_ui.png')
v.close()
if '--live-model' in sys.argv:
    lines=[key,msg('我没说不去，只是得晚点到。'),msg('这把打完就下了，明天还要早起。'),msg('我以为你早就睡着了'),msg('那个文件我刚刚发群里了，你看一下。')]
    mt.idle_timeout=.25
    assert mt.hy
    mt.update(lines);mt.worker.start()
    try:
        t=time.monotonic()
        while time.monotonic()-t<60 and not all(mt.get(m.query) for m in lines):time.sleep(.06)
        for m in lines:
            ja=mt.get(m.query);print(m.src,'->',ja)
            assert ja and ja!=m.src and cache.get(cache_key(m.query,True))==ja
        assert mt.get(key.query).startswith('@小明 ')
        time.sleep(2);assert mt.engine=='idle',mt.engine
        print('PASS GPU translation, fresh cache and idle release',round(time.monotonic()-t,2))
    finally:mt.halt.set();mt.wake.set();mt.worker.join(2)
