"""Utilidades de janela do Windows (via ctypes). Em outros sistemas devolve None sem erro."""
from __future__ import annotations

import sys


def foreground() -> dict | None:
    """Janela ativa: título, exe, retângulo, tela cheia?"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return None
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        rect = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(rect))
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe, path = "", ""
        try:
            import psutil
            pr = psutil.Process(pid.value)
            exe, path = (pr.name() or "").lower(), (pr.exe() or "")
        except Exception:  # noqa: BLE001
            pass
        mon = u.MonitorFromWindow(hwnd, 2)

        class MI(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        mi = MI(); mi.cbSize = ctypes.sizeof(MI)
        u.GetMonitorInfoW(mon, ctypes.byref(mi))
        m = mi.rcMonitor
        full = (rect.left <= m.left + 2 and rect.top <= m.top + 2 and rect.right >= m.right - 2 and rect.bottom >= m.bottom - 2)
        return {"title": buf.value, "exe": exe, "path": path, "pid": pid.value,
                "rect": (rect.left, rect.top, rect.right, rect.bottom), "fullscreen": bool(full)}
    except Exception:  # noqa: BLE001
        return None
