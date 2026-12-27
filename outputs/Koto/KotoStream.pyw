import sys,ctypes as c
from pathlib import Path
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home/'lib')]
kernel=c.WinDLL('kernel32',use_last_error=True)
kernel.CreateMutexW.restype=c.c_void_p
mutex=kernel.CreateMutexW(None,False,'Local\\KotoQQMirror.v2')
settings='--settings' in sys.argv
if c.get_last_error()==183:
    kernel.OpenEventW.restype=c.c_void_p
    active=kernel.OpenEventW(2,False,'Local\\KotoStreamSettings' if settings else 'Local\\KotoStreamShow')
    if active:kernel.SetEvent(c.c_void_p(active))
    else:c.windll.user32.MessageBoxW(None,'请先在托盘中退出其他版本的 Koto。','Koto',64)
    sys.exit()
try:
    from stream_view import Controller,QApplication,QTimer
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    controller=Controller(app)
    kernel.CreateEventW.restype=c.c_void_p
    event=c.c_void_p(kernel.CreateEventW(None,False,False,'Local\\KotoStreamShow'))
    preferences=c.c_void_p(kernel.CreateEventW(None,False,False,'Local\\KotoStreamSettings'))
    def refresh():
        if kernel.WaitForSingleObject(event,0)==0 and not controller.running:controller.toggle()
        if kernel.WaitForSingleObject(preferences,0)==0:controller.open_settings()
    timer=QTimer();timer.timeout.connect(refresh);timer.start(300)
    if settings:QTimer.singleShot(500,controller.open_settings)
    app.exec()
except Exception as e:
    c.windll.user32.MessageBoxW(None,'Koto 启动失败 · '+type(e).__name__,'Koto',16)
    raise
