"""Native mode launcher."""
import os,sys,ctypes
from pathlib import Path
sys.dont_write_bytecode=True
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home/'lib')]
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.CreateMutexW.restype=ctypes.c_void_p
kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
mutex=kernel.CreateMutexW(None,False,'Local\\KotoQQMirror.v2')
if mutex and ctypes.get_last_error()==183:
    kernel.OpenEventW.restype=ctypes.c_void_p
    event=kernel.OpenEventW(2,False,'Local\\KotoNativeRefresh')
    if event:
        kernel.SetEvent(ctypes.c_void_p(event))
        sys.exit(0)
    ctypes.windll.user32.MessageBoxW(None,'Koto 已在运行。原生模式请使用托盘中的 K 图标。切换模式时请先退出当前版本。','Koto',64)
    sys.exit(0)
try:
    from native_app import Native,QApplication,QSystemTrayIcon
    app=QApplication([]);app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():raise RuntimeError('system tray')
    controller=Native(app)
    from PySide6.QtCore import QTimer
    kernel.CreateEventW.restype=ctypes.c_void_p
    wake=ctypes.c_void_p(kernel.CreateEventW(None,False,False,'Local\\KotoNativeRefresh'))
    timer=QTimer()
    def refresh():
        if wake and kernel.WaitForSingleObject(wake,0)==0:controller.reconnect()
    timer.timeout.connect(refresh);timer.start(300)
    app.exec()
except Exception as exc:
    ctypes.windll.user32.MessageBoxW(None,'原生模式启动失败，请检查系统托盘和程序文件。\n'+type(exc).__name__,'Koto',16)
    raise
