"""How many fingers rest on the touchpad. Windows' scrolling messages don't say when the fingers lift, and go on after
they do; the touchpad's own reports (Raw Input, "Windows Precision Touchpad") tell."""
import ctypes
import sys
import time

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

DIGITIZER, TOUCHPAD, TIP, CONTACT_ID, CONTACT_COUNT = 0x0D, 0x05, 0x42, 0x51, 0x54
WM_INPUT, RID_INPUT, RIDI_PREPARSEDDATA, HID, SUCCESS = 0x00FF, 0x10000003, 0x20000005, 2, 0x00110000


class Touchpad(QObject):
    landed, lifted = Signal(), Signal()   # two fingers are down, no longer are

    def __init__(self):
        super().__init__()
        self.fingers, self.frame, self.missing, self.time = 0, 0, 0, 0.0

    @property
    def holding(self):
        """Two fingers are on it. A touchpad that has gone quiet isn't trusted."""
        return self.fingers > 1 and time.monotonic() - self.time < .5

    def report(self, count, tips):
        """One report: how many contacts the frame has (0 when it continues the last one), whether each one touches."""
        self.time = time.monotonic()
        if count or not self.missing:
            self.frame, self.missing = 0, count
        here = tips[:self.missing]
        self.frame += sum(here)
        self.missing -= len(here)
        if self.missing > 0 and here:
            return
        before, self.fingers, self.missing = self.fingers, self.frame, 0
        if self.fingers > 1 >= before:
            self.landed.emit()
        elif before > 1 >= self.fingers:
            self.lifted.emit()


class Listener(QAbstractNativeEventFilter):
    def __init__(self, touchpad):
        super().__init__()
        from ctypes import wintypes as w
        self.touchpad, self.devices, self.MSG = touchpad, {}, w.MSG
        self.user, self.hid = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("hid")
        p, u, s = ctypes.c_void_p, ctypes.c_uint, ctypes.c_ushort
        self.user.GetRawInputData.argtypes = [p, u, p, p, u]
        self.user.GetRawInputDeviceInfoW.argtypes = [p, u, p, p]
        self.hid.HidP_GetCaps.argtypes = [p, p]
        self.hid.HidP_GetUsageValue.argtypes = [ctypes.c_int, s, s, s, p, p, p, u]
        self.hid.HidP_GetUsages.argtypes = [ctypes.c_int, s, s, p, p, p, p, u]

        class Device(ctypes.Structure):
            _fields_ = [("page", s), ("usage", s), ("flags", w.DWORD), ("window", p)]
        self.user.RegisterRawInputDevices.argtypes = [p, u, u]
        device = Device(DIGITIZER, TOUCHPAD, 0, None)   # only while Tankō is in front
        self.listening = bool(self.user.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)))

    def nativeEventFilter(self, kind, message):
        if kind == b"windows_dispatcher_MSG" or kind == b"windows_generic_MSG":
            m = self.MSG.from_address(int(message))
            if m.message == WM_INPUT:
                try:
                    self.read(m.lParam)
                except Exception:   # never at the expense of the app: turning then waits for the movement to stop
                    self.touchpad.fingers = 0
        return False, 0

    def read(self, handle):
        size, head = ctypes.c_uint(), 8 + 2 * ctypes.sizeof(ctypes.c_void_p)
        self.user.GetRawInputData(handle, RID_INPUT, None, ctypes.byref(size), head)
        if size.value < head + 8:
            return
        data = ctypes.create_string_buffer(size.value)
        if self.user.GetRawInputData(handle, RID_INPUT, data, ctypes.byref(size), head) != size.value:
            return
        if ctypes.c_uint.from_buffer(data).value != HID:
            return
        about, links = self.device(ctypes.c_void_p.from_buffer(data, 8).value)
        length, number = ctypes.c_uint.from_buffer(data, head).value, ctypes.c_uint.from_buffer(data, head + 4).value
        for i in range(number):
            start = head + 8 + i * length
            report = ctypes.create_string_buffer(data.raw[start:start + length], length)
            tips = [self.touches(about, report, length, link) for link in range(1, links)
                    if self.value(about, report, length, link, CONTACT_ID) is not None]
            count = self.value(about, report, length, 0, CONTACT_COUNT)
            if tips and count is not None:
                self.touchpad.report(count, tips)

    def device(self, handle):
        """What Windows needs to read this touchpad's reports, and how many parts they have."""
        if handle not in self.devices:
            size = ctypes.c_uint()
            self.user.GetRawInputDeviceInfoW(handle, RIDI_PREPARSEDDATA, None, ctypes.byref(size))
            about, caps = ctypes.create_string_buffer(size.value), (ctypes.c_ushort * 32)()
            self.user.GetRawInputDeviceInfoW(handle, RIDI_PREPARSEDDATA, about, ctypes.byref(size))
            self.hid.HidP_GetCaps(about, caps)
            self.devices[handle] = about, caps[22]   # NumberLinkCollectionNodes
        return self.devices[handle]

    def value(self, about, report, length, link, usage):
        found = ctypes.c_uint()
        status = self.hid.HidP_GetUsageValue(0, DIGITIZER, link, usage, ctypes.byref(found), about, report, length)
        return found.value if status == SUCCESS else None

    def touches(self, about, report, length, link):
        usages, number = (ctypes.c_ushort * 32)(), ctypes.c_uint(32)
        status = self.hid.HidP_GetUsages(0, DIGITIZER, link, usages, ctypes.byref(number), about, report, length)
        return status == SUCCESS and TIP in usages[:number.value]


_touchpad = _listener = None


def touchpad():
    """The one touchpad of the app."""
    global _touchpad, _listener
    if _touchpad is None:
        _touchpad = Touchpad()
        if sys.platform == "win32":
            _listener = Listener(_touchpad)
            if _listener.listening:
                QCoreApplication.instance().installNativeEventFilter(_listener)
    return _touchpad
