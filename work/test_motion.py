"""Motion regression tests using generated data only."""
import sys,time
sys.path[:0]=['outputs/Koto','outputs/Koto/lib']
from stream_view import *
from stream_source import Msg, Assets
from types import SimpleNamespace
app=QApplication([])
def spin(d):
    stop=time.monotonic()+d
    while time.monotonic()<stop:
        app.processEvents()
        time.sleep(.002)
v=Panel(SimpleNamespace(load=lambda:None,toggle=lambda:None))
v.setAttribute(Qt.WA_DontShowOnScreen);v.resize(456,565);v.show();spin(.06)
tl=v.list
answers={}
tl.mt=SimpleNamespace(answers=answers,failed=False,get=answers.get)
tl.assets=Assets()
fx=tl.motion
print('Windows animation preference',fx.enabled)
fx.enabled=True
rows=tuple(Msg(str(i),'夏美' if i%3 else '私','おはよう！' if i%3 else '今日もいい天気ですね。',i%3==0) for i in range(16))
tl.present(rows,True);spin(.04)
v.place_cover();v.status.setText("正在切换…");v.cover.start(True);spin(.31);v.grab().save('work/motion_wait.png')
assert v.cover.y()==tl.y() and v.cover.geometry().bottom()==v.rect().bottom() and v.cover.timer.isActive()
v.cover.reveal();spin(.24)
assert v.cover.isHidden() and not v.cover.timer.isActive()
v.activity.set_busy(True,True)
v.status.setText('翻译中 · 1')
rows+=(Msg('16','小春','今天去看樱花吗？'),)
tl.present(rows)
assert fx.slide and fx.arrived and fx.offset>0
bar=tl.verticalScrollBar()
def hit():
    for i in tl.visible_indices():
        _,w,h,top=tl.layoutrows[i]
        y=tl.starts[i]-tl.visual_offset()+top+h//2
        x=tl.viewport().width()-w//2-61 if tl.rows[i].own else 68+w//2
        if 0<=y<tl.viewport().height():assert tl.bubble_at(QPoint(x,y))==tl.rows[i]
for i in range(10):
    hit();spin(.022)
assert not fx.slide and not fx.offset and fx.dots and fx.timer.isActive()
spin(.26)
v.grab().save('work/motion_dots.png')
before=[tl.visual_rect(i) for i in tl.visible_indices()]
answers[rows[-1].src]='今日は桜を見に行く？ 駅の前で待ち合わせて、一緒に行こうよ。'
tl.present(rows)
assert '16' in fx.resolved and fx.flow
assert before==[tl.visual_rect(i) for i in tl.visual_rows()]
for j in range(12):
    for i in tl.visual_rows():
        y,w,h=tl.visual_rect(i)
        y+=tl.layoutrows[i][3]+h//2
        if 0<=y<tl.viewport().height():
            x=tl.viewport().width()-w//2-61 if tl.rows[i].own else 68+w//2
            assert tl.bubble_at(QPoint(x,y))==tl.rows[i]
    spin(.017)
assert not fx.flow
v.status.setText('17 条')
v.activity.set_busy(False,True);spin(.29)
assert not fx.timer.isActive() and not v.activity.timer.isActive()
v.grab().save('work/motion_result.png')
rows+=(Msg('17','小春','うん！'),)
tl.present(rows);spin(.024)
bar.setValue(bar.value()-115)
assert not fx.slide and not fx.offset
old=bar.value()
rows+=(Msg('18','小春','OK！'),)
tl.present(rows)
assert bar.value()==old and tl.new==1 and not fx.arrived
tl.latest();tl.present(rows+(Msg('19','小春','明天'),))
tl.interaction(True);spin(.08)
assert not fx.timer.isActive()
tl.interaction(False);spin(.08)
assert fx.timer.isActive()
v.hide();spin(.05)
assert not fx.timer.isActive()
v.show();fx.enabled=False
tl.present(rows,True);tl.present(rows+(Msg('20','小春','你好'),))
v.activity.set_busy(True,False);v.cover.start(False);spin(.06)
assert not fx.timer.isActive() and not fx.offset and not v.cover.timer.isActive() and not v.activity.timer.isActive()
v.cover.reveal();assert v.cover.isHidden()
def blocks(i):
    return [b[0] for b in tl.layoutrows[i][0]]
waiting=Msg('waiting','小春','这个周末一起去看电影吗？')
history=Msg('history','私','明天几点见面？',True)
tl.present((waiting,),True)
assert blocks(0)==['pending']
tl.present((history,waiting))
assert blocks(0)==blocks(1)==['pending']
tl.original.add(waiting.uid);tl.setrows(tl.rows)
assert blocks(0)==['pending'] and blocks(1)==['pending','cn']
tl.present((waiting,),True)
assert blocks(0)==['pending']
tl.dual=True;tl.setrows(tl.rows);assert blocks(0)==['pending','cn']
tl.dual=False
def simultaneous_answer(key):
    answers[key]='週末に映画を観に行かない？'
    return None
tl.mt.get=simultaneous_answer
tl.present((waiting,))
assert blocks(0)==['pending']
tl.mt.get=answers.get
tl.present((waiting,))
assert blocks(0)==['text'] and tl.layoutrows[0][0][0][1].text()==answers[waiting.query]
answers[history.query]=''
tl.present((history,),True)
assert blocks(0)==['hint','cn']
del answers[history.query]
tl.present((history,))
assert blocks(0)==['pending']
print('PASS pending-only on reset, history, retry and concurrent result; explicit original, dual and failure fallback')
print('PASS cover, pending, arrival, moving click targets, anchor, idle, hidden, drag, reduced motion')
v.close()
