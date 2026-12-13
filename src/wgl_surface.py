"""An OpenGL context attached to an existing Win32 window (Windows only). Copied from gl_view.py, which is retired with Carbon."""
import ctypes
import sys
from ctypes import wintypes


class WglSurface:
    """An OpenGL context attached to an existing window (Windows only)."""

    def __init__(self, hwnd):
        if sys.platform != 'win32':
            raise OSError('The GPU window needs Windows')
        self.user32, self.gdi32, self.gl = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.opengl32
        for function, restype, argtypes in (
                (self.user32.GetDC, wintypes.HDC, [wintypes.HWND]),
                (self.user32.ReleaseDC, ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
                (self.gdi32.ChoosePixelFormat, ctypes.c_int, [wintypes.HDC, ctypes.c_void_p]),
                (self.gdi32.SetPixelFormat, wintypes.BOOL, [wintypes.HDC, ctypes.c_int, ctypes.c_void_p]),
                (self.gdi32.SwapBuffers, wintypes.BOOL, [wintypes.HDC]),
                (self.gl.wglCreateContext, ctypes.c_void_p, [wintypes.HDC]),
                (self.gl.wglMakeCurrent, wintypes.BOOL, [wintypes.HDC, ctypes.c_void_p]),
                (self.gl.wglDeleteContext, wintypes.BOOL, [ctypes.c_void_p]),
                (self.gl.wglGetProcAddress, ctypes.c_void_p, [ctypes.c_char_p])):
            function.restype, function.argtypes = restype, argtypes

        class PIXELFORMATDESCRIPTOR(ctypes.Structure):
            _fields_ = [('nSize', wintypes.WORD), ('nVersion', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                        ('iPixelType', ctypes.c_ubyte), ('cColorBits', ctypes.c_ubyte),
                        ('cRedBits', ctypes.c_ubyte), ('cRedShift', ctypes.c_ubyte),
                        ('cGreenBits', ctypes.c_ubyte), ('cGreenShift', ctypes.c_ubyte),
                        ('cBlueBits', ctypes.c_ubyte), ('cBlueShift', ctypes.c_ubyte),
                        ('cAlphaBits', ctypes.c_ubyte), ('cAlphaShift', ctypes.c_ubyte),
                        ('cAccumBits', ctypes.c_ubyte), ('cAccumRedBits', ctypes.c_ubyte),
                        ('cAccumGreenBits', ctypes.c_ubyte), ('cAccumBlueBits', ctypes.c_ubyte),
                        ('cAccumAlphaBits', ctypes.c_ubyte), ('cDepthBits', ctypes.c_ubyte),
                        ('cStencilBits', ctypes.c_ubyte), ('cAuxBuffers', ctypes.c_ubyte),
                        ('iLayerType', ctypes.c_ubyte), ('bReserved', ctypes.c_ubyte),
                        ('dwLayerMask', wintypes.DWORD), ('dwVisibleMask', wintypes.DWORD),
                        ('dwDamageMask', wintypes.DWORD)]

        self.hwnd = hwnd
        self.hdc = self.user32.GetDC(hwnd)
        if not self.hdc:
            raise OSError('Could not get the window device context')
        pfd = PIXELFORMATDESCRIPTOR()
        pfd.nSize, pfd.nVersion = ctypes.sizeof(pfd), 1
        pfd.dwFlags = 0x00000004 | 0x00000020 | 0x00000001          # draw to window, OpenGL, double buffered
        pfd.iPixelType, pfd.cColorBits, pfd.cAlphaBits, pfd.cDepthBits = 0, 32, 8, 0
        fmt = self.gdi32.ChoosePixelFormat(self.hdc, ctypes.byref(pfd))
        if not fmt or not self.gdi32.SetPixelFormat(self.hdc, fmt, ctypes.byref(pfd)):
            raise OSError('No usable OpenGL pixel format for the window')
        self.context = self.gl.wglCreateContext(self.hdc)
        if not self.context:
            raise OSError('Could not create the OpenGL context')
        self.make_current()
        self.set_vsync(1)

    def make_current(self):
        if not self.gl.wglMakeCurrent(self.hdc, self.context):
            raise OSError('Could not activate the OpenGL context')

    def set_vsync(self, interval):
        address = self.gl.wglGetProcAddress(b'wglSwapIntervalEXT')
        if address:
            ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)(address)(interval)

    def swap(self):
        self.gdi32.SwapBuffers(self.hdc)

    def close(self):
        try:
            self.gl.wglMakeCurrent(None, None)
            self.gl.wglDeleteContext(self.context)
            self.user32.ReleaseDC(self.hwnd, self.hdc)
        except Exception:
            pass
