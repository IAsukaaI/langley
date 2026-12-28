import os
import time
import queue
import base64
import ctypes
import ctypes.wintypes
import tempfile
import threading
import subprocess

try:
    import mss  # type: ignore
    HAS_MSS = True
except Exception:
    mss = None
    HAS_MSS = False

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    HAS_CV2 = True
except Exception:
    cv2 = None
    np = None
    HAS_CV2 = False

try:
    import pytesseract  # type: ignore
    HAS_PYTESSERACT = True
except Exception:
    pytesseract = None
    HAS_PYTESSERACT = False

try:
    from PIL import Image, ImageGrab, ImageOps
    HAS_PIL = True
except Exception:
    Image = None
    ImageGrab = None
    ImageOps = None
    HAS_PIL = False


_WIN_OCR_PS = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) {
    $lang = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]::new('en-US')
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
}
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::Out.WriteLine("__LANGLEY_OCR_READY__")
[Console]::Out.Flush()
while ($true) {
    $path = [Console]::In.ReadLine()
    if ($null -eq $path -or $path -eq 'EXIT') { break }
    $path = $path.Trim()
    if (-not $path -or -not $engine -or -not (Test-Path -LiteralPath $path)) {
        [Console]::Out.WriteLine("")
        [Console]::Out.Flush()
        continue
    }
    $stream = $null
    $bmp = $null
    try {
        $sf = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Await ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        $lines = @()
        foreach ($ln in $res.Lines) { $lines += $ln.Text }
        $out = ($lines -join "`t") -replace "[\r\n]+", " "
        [Console]::Out.WriteLine($out)
        [Console]::Out.Flush()
    } catch {
        [Console]::Out.WriteLine("")
        [Console]::Out.Flush()
    } finally {
        if ($bmp) { try { $bmp.Dispose() } catch {} }
        if ($stream) { try { $stream.Dispose() } catch {} }
    }
}
"""


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", ctypes.wintypes.WORD),
        ("biBitCount", ctypes.wintypes.WORD),
        ("biCompression", ctypes.wintypes.DWORD),
        ("biSizeImage", ctypes.wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", ctypes.wintypes.DWORD),
        ("biClrImportant", ctypes.wintypes.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BITMAPINFOHEADER),
        ("bmiColors", ctypes.wintypes.DWORD * 3),
    ]


def _resolve_powershell_exe() -> str:
    sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
    for rel in (
        os.path.join("System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
        os.path.join("Sysnative", "WindowsPowerShell", "v1.0", "powershell.exe"),
    ):
        cand = os.path.join(sys_root, rel)
        if os.path.isfile(cand):
            return cand
    return "powershell"


def get_window_physical_rect(hwnd: int):
    try:
        user32 = ctypes.windll.user32
        left = top = w = h = 0

        crect = ctypes.wintypes.RECT()
        pt = ctypes.wintypes.POINT(0, 0)
        if user32.GetClientRect(hwnd, ctypes.byref(crect)) and user32.ClientToScreen(hwnd, ctypes.byref(pt)):
            cw = int(crect.right - crect.left)
            ch = int(crect.bottom - crect.top)
            if cw >= 320 and ch >= 200:
                left, top, w, h = int(pt.x), int(pt.y), cw, ch

        if w < 320 or h < 200:
            rect = ctypes.wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return None
            left, top = int(rect.left), int(rect.top)
            w, h = int(rect.right - rect.left), int(rect.bottom - rect.top)
            if w < 320 or h < 200:
                return None

        scale = 1.0
        try:
            dc = user32.GetDC(0)
            gdi32 = ctypes.windll.gdi32
            log_w = user32.GetSystemMetrics(0)
            phys_w = gdi32.GetDeviceCaps(dc, 118)  # DESKTOPHORZRES
            user32.ReleaseDC(0, dc)
            if log_w > 0 and phys_w > log_w:
                scale = float(phys_w) / float(log_w)
        except Exception:
            scale = 1.0

        if scale > 1.01:
            left = int(round(left * scale))
            top = int(round(top * scale))
            w = int(round(w * scale))
            h = int(round(h * scale))
        return (left, top, w, h)
    except Exception:
        return None


def _is_solid_black(img_pil) -> bool:
    try:
        ext = img_pil.getextrema()
        if isinstance(ext[0], tuple):
            return all(hi <= 2 for _, hi in ext)
        return ext[1] <= 2
    except Exception:
        return False


def _grab_window_printwindow(hwnd: int, rel_x: int, rel_y: int, width: int, height: int):
    if not hwnd or not HAS_PIL or width <= 16 or height <= 16:
        return None
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    hdc_win = hdc_mem = hbm = old_obj = 0
    try:
        crect = ctypes.wintypes.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(crect)):
            return None
        full_w = int(crect.right - crect.left)
        full_h = int(crect.bottom - crect.top)
        if full_w < 320 or full_h < 200:
            return None

        hdc_win = user32.GetDC(hwnd)
        if not hdc_win:
            return None
        hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
        hbm = gdi32.CreateCompatibleBitmap(hdc_win, full_w, full_h)
        if not hdc_mem or not hbm:
            return None
        old_obj = gdi32.SelectObject(hdc_mem, hbm)

        ok = user32.PrintWindow(hwnd, hdc_mem, 3)
        if not ok:
            ok = user32.PrintWindow(hwnd, hdc_mem, 2)
        if not ok:
            return None

        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = full_w
        bmi.bmiHeader.biHeight = -full_h  # top-down DIB
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        buf = ctypes.create_string_buffer(full_w * full_h * 4)
        rows = gdi32.GetDIBits(hdc_mem, hbm, 0, full_h, buf, ctypes.byref(bmi), 0)
        if rows <= 0:
            return None

        full_img = Image.frombuffer("RGB", (full_w, full_h), buf, "raw", "BGRX", 0, 1).copy()
        x0 = max(0, min(full_w - 1, int(rel_x)))
        y0 = max(0, min(full_h - 1, int(rel_y)))
        x1 = max(x0 + 1, min(full_w, int(rel_x + width)))
        y1 = max(y0 + 1, min(full_h, int(rel_y + height)))
        return full_img.crop((x0, y0, x1, y1))
    except Exception:
        return None
    finally:
        if old_obj and hdc_mem:
            try:
                gdi32.SelectObject(hdc_mem, old_obj)
            except Exception:
                pass
        if hbm:
            try:
                gdi32.DeleteObject(hbm)
            except Exception:
                pass
        if hdc_mem:
            try:
                gdi32.DeleteDC(hdc_mem)
            except Exception:
                pass
        if hdc_win:
            try:
                user32.ReleaseDC(hwnd, hdc_win)
            except Exception:
                pass


def grab_region_pil(left: int, top: int, width: int, height: int, hwnd: int = 0, rel_x: int = 0, rel_y: int = 0):
    if width <= 16 or height <= 16 or not HAS_PIL:
        return None
    img = None
    try:
        if HAS_MSS:
            with mss.mss() as sct:
                shot = sct.grab({"left": int(left), "top": int(top), "width": int(width), "height": int(height)})
                img = Image.frombytes("RGB", shot.size, shot.rgb)
        else:
            bbox = (int(left), int(top), int(left + width), int(top + height))
            try:
                img = ImageGrab.grab(bbox=bbox, all_screens=True)
            except TypeError:
                img = ImageGrab.grab(bbox=bbox)
    except Exception:
        img = None

    if hwnd and (img is None or _is_solid_black(img)):
        pw_img = _grab_window_printwindow(hwnd, rel_x, rel_y, width, height)
        if pw_img is not None:
            return pw_img
    return img


class WindowsOCRHelper:

    def __init__(self):
        self._lock = threading.Lock()
        self._proc = None
        self._out_q = None
        self._ready = False
        self._backoff_until = 0.0
        self._stopping = False
        self._seq = 0
        self._tmp_dir = tempfile.gettempdir()
        self._last_tmp_path = ""
        self._ps_exe = _resolve_powershell_exe()

    def is_available(self) -> bool:
        return HAS_PIL

    def _kill_proc(self):
        p = self._proc
        self._proc = None
        self._out_q = None
        self._ready = False
        if p:
            try:
                if p.stdin:
                    p.stdin.write("EXIT\n")
                    p.stdin.flush()
            except Exception:
                pass
            try:
                p.kill()
            except Exception:
                pass

    def stop(self):
        self._stopping = True
        self._kill_proc()
        if self._last_tmp_path:
            try:
                if os.path.exists(self._last_tmp_path):
                    os.remove(self._last_tmp_path)
            except OSError:
                pass
            self._last_tmp_path = ""

    @staticmethod
    def _stdout_reader(pipe, out_q):
        try:
            for line in iter(pipe.readline, ""):
                out_q.put(line)
        except Exception:
            pass
        finally:
            try:
                out_q.put(None)
            except Exception:
                pass

    def _ensure_proc(self):
        if self._stopping:
            return None, None
        if self._proc and self._proc.poll() is None and self._ready and self._out_q is not None:
            return self._proc, self._out_q

        self._kill_proc()
        try:
            enc = base64.b64encode(_WIN_OCR_PS.encode("utf-16-le")).decode("ascii")
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0
            proc = subprocess.Popen(
                [
                    self._ps_exe,
                    "-NoProfile",
                    "-NonInteractive",
                    "-WindowStyle",
                    "Hidden",
                    "-EncodedCommand",
                    enc,
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="ignore",
                startupinfo=si,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            out_q = queue.Queue()
            threading.Thread(target=self._stdout_reader, args=(proc.stdout, out_q), daemon=True).start()

            deadline = time.monotonic() + 12.0
            while time.monotonic() < deadline and not self._stopping:
                rem = max(0.1, deadline - time.monotonic())
                try:
                    msg = out_q.get(timeout=min(0.5, rem))
                except queue.Empty:
                    if proc.poll() is not None:
                        break
                    continue
                if msg is None:
                    break
                if "__LANGLEY_OCR_READY__" in msg:
                    self._proc = proc
                    self._out_q = out_q
                    self._ready = True
                    return proc, out_q

            try:
                proc.kill()
            except Exception:
                pass
            return None, None
        except Exception:
            self._kill_proc()
            return None, None

    def _ocr_via_winrt(self, img_pil) -> str:
        if self._stopping or time.monotonic() < self._backoff_until:
            return ""
        if not self._lock.acquire(timeout=1.5):
            return ""
        try:
            proc, out_q = self._ensure_proc()
            if not proc or not proc.stdin or out_q is None:
                self._backoff_until = time.monotonic() + 5.0
                return ""

            while True:
                try:
                    out_q.get_nowait()
                except queue.Empty:
                    break

            w, h = img_pil.size
            if w < 260 or h < 50:
                img_pil = img_pil.resize((max(w * 2, 120), max(h * 2, 48)), Image.BICUBIC)
            self._seq += 1
            tmp_path = os.path.join(self._tmp_dir, f"langley_ocr_{os.getpid()}_{self._seq & 3}.bmp")
            prev_path = self._last_tmp_path
            self._last_tmp_path = tmp_path
            img_pil.save(tmp_path, format="BMP")
            proc.stdin.write(tmp_path + "\n")
            proc.stdin.flush()

            try:
                line = out_q.get(timeout=4.0)
            except queue.Empty:
                raise TimeoutError("WinRT OCR timeout")

            if prev_path and prev_path != tmp_path:
                try:
                    if os.path.exists(prev_path):
                        os.remove(prev_path)
                except OSError:
                    pass
            if line is None:
                raise EOFError("WinRT OCR closed")
            return line.strip().replace("\t", "\n")
        except Exception:
            self._kill_proc()
            self._backoff_until = time.monotonic() + 4.0
            return ""
        finally:
            self._lock.release()

    def recognize(self, img_pil, psm=6) -> str:
        if img_pil is None or self._stopping:
            return ""
        txt = self._ocr_via_winrt(img_pil)
        if txt:
            return txt
        if HAS_PYTESSERACT and pytesseract is not None:
            try:
                if HAS_CV2 and np is not None:
                    arr = np.array(img_pil)
                    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
                    _, thresh = cv2.threshold(gray, 175, 255, cv2.THRESH_BINARY)
                    return pytesseract.image_to_string(thresh, config=f"--psm {psm}")
                gray = ImageOps.grayscale(img_pil)
                return pytesseract.image_to_string(gray, config=f"--psm {psm}")
            except Exception:
                pass
        return ""


SHARED_OCR = WindowsOCRHelper()

