"""Koto desktop window. Local session and local model only."""
import sys,os,ctypes
from pathlib import Path
sys.dont_write_bytecode=True
home=Path(__file__).resolve().parent
sys.path[:0]=[str(home),str(home/'lib')]
title='Koto  ·  QQ 日语镜像  2'
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.CreateMutexW.restype=ctypes.c_void_p
kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
mutex=kernel.CreateMutexW(None,False,'Local\\KotoQQMirror.v2')
if mutex and ctypes.get_last_error()==183:
    ui=ctypes.windll.user32
    hwnd=ui.FindWindowW(None,title)
    if hwnd:
        ui.ShowWindowAsync(hwnd,9)
        ui.SetForegroundWindow(hwnd)
    sys.exit(0)
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Koto.Local.QQMirror2')
    from mirror import App,QApplication,STYLE,font
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setFont(font(13))
    app.setStyleSheet(STYLE)
    window=App()
    window.show()
    window.start()
    app.exec()
    window.svc.shutdown()
    for thread in window.svc.threads:thread.join(3)
except Exception as exc:
    ctypes.windll.user32.MessageBoxW(None,'启动失败，请检查文件夹与依赖是否完整。\n'+type(exc).__name__,'Koto',16)
    raise
