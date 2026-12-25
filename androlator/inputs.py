"""Touch control: key mapping, gamepad, aiming, macros and synchronizing.

Positions are fractions of the screen (0 to 1). Key mapping uses the picture as
the player sees it; macros and synchronizing use the unrotated screen.
"""
import ctypes
import json
import os
import queue
import re
import tempfile
import threading
import time
from pathlib import Path

try:
    import grpc
except ImportError:
    grpc = None

WINDOWS = os.name == "nt"

# ---------- key names ----------

SPECIAL = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x10: "Shift",
           0x11: "Ctrl", 0x12: "Alt", 0x14: "CapsLock", 0x1B: "Esc", 0x20: "Space",
           0x21: "PageUp", 0x22: "PageDown", 0x23: "End", 0x24: "Home",
           0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down",
           0x2D: "Insert", 0x2E: "Delete", 0xBA: ";", 0xBB: "=", 0xBC: ",",
           0xBD: "-", 0xBE: ".", 0xBF: "/", 0xC0: "`", 0xDB: "[", 0xDC: "\\",
           0xDD: "]", 0xDE: "'"}
SIDES = {0xA0: 0x10, 0xA1: 0x10, 0xA2: 0x11, 0xA3: 0x11, 0xA4: 0x12, 0xA5: 0x12}
PAD = {0x1000: "PadA", 0x2000: "PadB", 0x4000: "PadX", 0x8000: "PadY",
       0x0100: "PadLB", 0x0200: "PadRB", 0x0010: "PadStart", 0x0020: "PadBack",
       0x0040: "PadL3", 0x0080: "PadR3", 0x0001: "PadUp", 0x0002: "PadDown",
       0x0004: "PadLeft", 0x0008: "PadRight"}
EXTRA_KEYS = ["MouseLeft", "MouseRight", *PAD.values(), "PadLT", "PadRT"]
STICKS = {"WASD": ["W", "A", "S", "D"], "Arrows": ["Up", "Left", "Down", "Right"]}
SWITCH_KEY = "F12"  # turns key mapping on and off


def key_name(vk):
    vk = SIDES.get(vk, vk)
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return f"Num{vk - 0x60}"
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    return SPECIAL.get(vk, f"Key{vk}")


# ---------- sending touches ----------

def varint(n):
    out = bytearray()
    while n > 0x7F:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def encode_touches(touches):
    """Encode [(finger, x, y, down)] as the emulator's TouchEvent message."""
    message = b""
    for finger, x, y, down in touches:
        body = b""
        for field, value in ((1, x), (2, y), (3, finger),
                             (4, 1024 if down else 0), (7, 1)):  # 7: never expire
            if value:
                body += varint(field << 3) + varint(value)
        message += b"\x0a" + varint(len(body)) + body
    return message


def find_token(port):
    """The emulator may ask for a token that it writes to a local file."""
    local = os.environ.get("LOCALAPPDATA")
    folders = [Path(tempfile.gettempdir())] + ([Path(local) / "Temp"] if local else [])
    for folder in folders:
        for file in (folder / "avd" / "running").glob("pid_*.ini"):
            try:
                pairs = dict(l.split("=", 1) for l in
                             file.read_text("utf-8", "replace").splitlines() if "=" in l)
            except OSError:
                continue
            if pairs.get("grpc.port", "").strip() == str(port):
                return pairs.get("grpc.token", "").strip()
    return ""


def unrotate(u, v, rotation):
    """From the picture as seen to the unrotated screen."""
    return ((u, v), (1 - v, u), (1 - u, 1 - v), (v, 1 - u))[rotation]


class Touch:
    """Sends real multi-touch to one emulator."""
    METHOD = "/android.emulation.control.EmulatorController/sendTouch"

    def __init__(self, size, port):
        if grpc is None:
            raise RuntimeError("The grpcio package is missing. Start the app "
                               "with run.bat, which installs it.")
        self.width, self.height = size
        self.channel = grpc.insecure_channel(
            f"127.0.0.1:{port}", options=[("grpc.enable_http_proxy", 0)])
        self.call = self.channel.unary_unary(
            self.METHOD, request_serializer=bytes, response_deserializer=bytes)
        token = find_token(port)
        self.metadata = [("authorization", f"Bearer {token}")] if token else []
        self.lock = threading.Lock()

    def send(self, touches):
        """touches: [(finger, x, y, down)], x and y as unrotated fractions."""
        pixels = [(f, min(max(int(x * self.width), 0), self.width - 1),
                   min(max(int(y * self.height), 0), self.height - 1), d)
                  for f, x, y, d in touches]
        with self.lock:  # keep the order of events
            self.call(encode_touches(pixels), metadata=self.metadata, timeout=2)

    def close(self):
        self.channel.close()


# ---------- key mapping ----------

class KeyEngine:
    """Turns named keys into touches, following a phone's list of controls.

    A control is a dict with type, x, y and:
      tap, rapid   key
      swipe        key, dir (up, down, left, right)
      stick        keys (up, left, down, right), r
      aim          key (switches aiming on and off), speed
      macro        key, macro (name)
    """

    def __init__(self, touch, size, controls, rotation=lambda: 0,
                 play_macro=lambda name: None, on_error=lambda e: None):
        self.touch, self.size = touch, size
        self.get_rotation, self.play_macro = rotation, play_macro
        self.on_error = on_error
        self.rotation = 0
        self.jobs = queue.Queue()
        self.timers = []
        self.running = True
        self.set_controls(controls)
        threading.Thread(target=self.work, daemon=True).start()
        threading.Thread(target=self.watch_rotation, daemon=True).start()

    def set_controls(self, controls):
        keys = {}
        for i, control in enumerate(controls):
            for key in control.get("keys") or [control.get("key")]:
                if key:
                    keys.setdefault(key, []).append((i + 1, control))
        self.keys = keys
        self.aim = next(((i + 1, c) for i, c in enumerate(controls)
                         if c["type"] == "aim"), None)
        self.stick = next(((i + 1, c) for i, c in enumerate(controls)
                           if c["type"] == "stick"), None)
        self.post(self.release)

    def has(self, key):
        return key in self.keys

    # The public calls below only queue work, so they return at once.
    def post(self, job, *args):
        self.jobs.put((job, args))

    def key(self, name, down):
        self.post(self.on_key, name, down)

    def pad_stick(self, x, y):
        self.post(self.on_pad_stick, x, y)

    def aim_by(self, dx, dy):
        self.post(self.on_aim, dx, dy)

    def end_aim(self):
        self.post(self.on_end_aim)

    def close(self):
        self.running = False
        self.post(self.release)

    def watch_rotation(self):
        while self.running:
            try:
                self.rotation = self.get_rotation()
            except Exception:
                pass  # adb may be busy; keep the last known value
            time.sleep(2)

    def work(self):
        self.held, self.fingers, self.aim_at = set(), {}, None
        failed = False
        while self.running or not self.jobs.empty():
            now = time.monotonic()
            due = [t for t in self.timers if t[0] <= now]
            self.timers = [t for t in self.timers if t[0] > now]
            jobs = [t[1:] for t in due]
            if not jobs:
                wait = min((t[0] - now for t in self.timers), default=1)
                try:
                    jobs = [self.jobs.get(timeout=wait)]
                except queue.Empty:
                    continue
            for job, args in jobs:
                try:
                    job(*args)
                    failed = False
                except Exception as e:
                    if not failed and self.running:  # report a problem once
                        self.on_error(e)
                    failed = True

    def later(self, delay, job, *args):
        self.timers.append((time.monotonic() + delay, job, args))

    def put(self, finger, x, y, down=True):
        """Touch the point (x, y) of the picture as seen."""
        if down:
            self.fingers[finger] = (x, y)
        elif self.fingers.pop(finger, None) is None:
            return
        self.touch.send([(finger, *unrotate(x, y, self.rotation), down)])

    def lift(self, finger):
        if finger in self.fingers:
            self.put(finger, *self.fingers[finger], down=False)

    def release(self):
        self.timers.clear()
        self.held.clear()
        self.aim_at = None
        for finger in list(self.fingers):
            self.lift(finger)

    def radius(self, r):
        """A circle of r times the shorter side, as fractions of each side."""
        w, h = self.size if self.rotation % 2 == 0 else self.size[::-1]
        short = min(w, h)
        return r * short / w, r * short / h

    def on_key(self, name, down):
        if down == (name in self.held):
            return
        (self.held.add if down else self.held.discard)(name)
        for finger, control in self.keys.get(name, []):
            kind = control["type"]
            if kind == "tap":
                if down:
                    self.put(finger, control["x"], control["y"])
                else:
                    self.lift(finger)
            elif kind == "rapid":
                if down:
                    self.rapid(finger, control, True)
                else:
                    self.lift(finger)
            elif kind == "swipe" and down:
                self.swipe(finger, control, 0)
            elif kind == "stick":
                up, left, back, right = (k in self.held for k in control["keys"])
                self.tilt(finger, control, right - left, back - up)
            elif kind == "macro" and down:
                self.play_macro(control["macro"])

    def rapid(self, finger, control, down):
        if control["key"] not in self.held:
            return
        if down:
            self.put(finger, control["x"], control["y"])
        else:
            self.lift(finger)
        self.later(0.04, self.rapid, finger, control, not down)

    def swipe(self, finger, control, step):
        steps = 8
        if step > steps:
            self.lift(finger)
            return
        rx, ry = self.radius(0.3)
        dx, dy = {"up": (0, -ry), "down": (0, ry),
                  "left": (-rx, 0), "right": (rx, 0)}[control["dir"]]
        part = step / steps
        self.put(finger, control["x"] + dx * part, control["y"] + dy * part)
        self.later(0.015, self.swipe, finger, control, step + 1)

    def tilt(self, finger, control, x, y):
        """Hold an on-screen joystick; x and y are -1 to 1."""
        length = (x * x + y * y) ** 0.5
        if length < 0.01:
            self.lift(finger)
            return
        if length > 1:
            x, y = x / length, y / length
        if finger not in self.fingers:
            self.put(finger, control["x"], control["y"])
        rx, ry = self.radius(control["r"])
        self.put(finger, control["x"] + x * rx, control["y"] + y * ry)

    def on_pad_stick(self, x, y):
        if self.stick:
            self.tilt(*self.stick, x, y)

    def on_aim(self, dx, dy):
        if not self.aim:
            return
        finger, control = self.aim
        w, h = self.size if self.rotation % 2 == 0 else self.size[::-1]
        rx, ry = self.radius(0.3)
        centre = control["x"], control["y"]
        if self.aim_at is None:
            self.aim_at = centre
            self.put(finger, *centre)
        x = self.aim_at[0] + dx * control["speed"] / w
        y = self.aim_at[1] + dy * control["speed"] / h
        if abs(x - centre[0]) > rx or abs(y - centre[1]) > ry:
            # Too far from the start: lift the finger and begin again.
            self.lift(finger)
            self.aim_at = None
            return
        self.aim_at = x, y
        self.put(finger, x, y)

    def on_end_aim(self):
        self.aim_at = None
        if self.aim:
            self.lift(self.aim[0])


# ---------- reading touches: macros and synchronizing ----------

def parse_touch_ranges(text):
    """From 'getevent -p': {device: (max x, max y)} for touch screens."""
    ranges, device = {}, None
    for line in text.splitlines():
        if match := re.search(r"add device \d+: (\S+)", line):
            device = match[1]
        elif match := re.search(r"\b(0035|0036)\s*:.*?max (\d+)", line):
            ranges.setdefault(device, {})[match[1]] = int(match[2])
    return {d: (r["0035"], r["0036"]) for d, r in ranges.items() if len(r) == 2}


class TouchParser:
    """Turns 'getevent' lines into [(finger, x, y, down)] per screen update."""

    def __init__(self, ranges):
        self.ranges, self.slots, self.slot, self.changed = ranges, {}, {}, {}

    def feed(self, line):
        match = re.search(r"(/dev/input/\S+): ([0-9a-f]{4}) ([0-9a-f]{4}) ([0-9a-f]{8})",
                          line)
        if not match or match[1] not in self.ranges:
            return []
        device, kind, code, value = match[1], match[2], match[3], int(match[4], 16)
        slots = self.slots.setdefault(device, {})
        changed = self.changed.setdefault(device, set())
        slot = self.slot.get(device, 0)
        if kind == "0000" and code == "0000":
            result = [(s, slots[s]["x"], slots[s]["y"], slots[s]["down"])
                      for s in sorted(changed)]
            changed.clear()
            return result
        if kind != "0003":
            return []
        if code == "002f":
            self.slot[device] = value
        elif code in ("0035", "0036", "0039"):
            state = slots.setdefault(slot, {"x": 0, "y": 0, "down": False})
            if code == "0039":
                state["down"] = value != 0xFFFFFFFF
            else:
                axis = code == "0036"
                state["y" if axis else "x"] = value / (self.ranges[device][axis] or 1)
            changed.add(slot)
        return []


class TouchReader:
    """Calls callback([(finger, x, y, down)]) for each touch on a phone."""

    def __init__(self, device, callback):
        ranges = parse_touch_ranges(device.shell("getevent", "-p"))
        if not ranges:
            raise RuntimeError("No touch screen was found on this phone.")
        self.parser, self.callback = TouchParser(ranges), callback
        # -tt gives getevent a terminal, so it does not hold lines back.
        self.process = device.popen("shell", "-tt", "getevent")
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.process.stdout:
            touches = self.parser.feed(line.decode("ascii", "replace"))
            if touches:
                self.callback(touches)

    def close(self):
        self.process.terminate()


class Sync:
    """Repeats the touches of one phone on others."""
    FINGERS = 100

    def __init__(self, device, targets):
        self.queues = []
        for touch in targets:
            jobs = queue.Queue()
            self.queues.append(jobs)
            threading.Thread(target=self.work, args=(touch, jobs), daemon=True).start()
        self.reader = TouchReader(device, self.on_touch)

    def on_touch(self, touches):
        moved = [(f + self.FINGERS, x, y, d) for f, x, y, d in touches]
        for jobs in self.queues:
            jobs.put(moved)

    @staticmethod
    def work(touch, jobs):
        while (touches := jobs.get()) is not None:
            try:
                touch.send(touches)
            except Exception:
                pass  # that phone was closed

    def close(self):
        self.reader.close()
        for jobs in self.queues:
            jobs.put(None)


class MacroRecorder:
    def __init__(self, device):
        self.start, self.steps = None, []
        self.reader = TouchReader(device, self.on_touch)

    def on_touch(self, touches):
        now = time.monotonic()
        self.start = self.start or now
        self.steps.append([round(now - self.start, 4), touches])

    def stop(self):
        self.reader.close()
        return self.steps


class MacroPlayer:
    FINGERS = 200

    def __init__(self, touch, steps, loops=1, speed=1.0, on_done=lambda e: None):
        """loops 0 repeats until stop()."""
        self.touch, self.steps, self.loops = touch, steps, loops
        self.speed, self.on_done = speed, on_done
        self.stopped = threading.Event()
        threading.Thread(target=self.play, daemon=True).start()

    def play(self):
        error, down = None, {}
        try:
            count = 0
            while self.steps and (not self.loops or count < self.loops):
                begin = time.monotonic()
                for at, touches in self.steps:
                    wait = begin + at / self.speed - time.monotonic()
                    if self.stopped.wait(max(wait, 0)):
                        return
                    moved = [(f + self.FINGERS, x, y, d) for f, x, y, d in touches]
                    self.touch.send(moved)
                    for touch in moved:
                        down[touch[0]] = touch
                count += 1
                if self.stopped.wait(0.3):
                    return
        except Exception as e:
            error = e
        finally:
            held = [(f, x, y, False) for f, x, y, d in down.values() if d]
            try:
                if held:
                    self.touch.send(held)
            except Exception:
                pass
            self.on_done(error)

    def stop(self):
        self.stopped.set()


def load_macro(path):
    return json.loads(Path(path).read_text("utf-8"))


# ---------- keyboard, mouse and gamepad on Windows ----------

class InputHub:
    """Sends keys to the engine of the phone window that has the focus."""

    def __init__(self, on_message=lambda text: None):
        self.engines = {}      # port -> KeyEngine
        self.enabled = True
        self.on_message = on_message
        self.held = {}         # key -> engine that got its press
        self.aiming = None     # port
        self.focus = lambda: None
        self.on_boss = lambda: None
        self.is_down = lambda vk: False
        self.set_mouse_hook = lambda on: None

    def key(self, name, down):
        """True when the key was used and must not reach the window."""
        if not down:
            engine = self.held.pop(name, None)
            if engine:
                engine.key(name, False)
            return engine is not None
        if name in self.held:
            return True  # auto-repeat
        if name == "B" and self.is_down(0x11) and self.is_down(0x12):
            self.on_boss()
            return True
        port = self.focus()
        engine = self.engines.get(port)
        if self.aiming is not None and port != self.aiming:
            self.stop_aiming()
        if engine is None:
            return False
        if name == SWITCH_KEY:
            self.enabled = not self.enabled
            self.stop_aiming()
            self.on_message(f"Key mapping is {'on' if self.enabled else 'off'}.")
            return True
        if not self.enabled or not engine.has(name):
            return False
        if engine.aim and engine.aim[1]["key"] == name:
            if self.aiming is None:
                self.aiming = port
                self.set_mouse_hook(True)
            else:
                self.stop_aiming()
            return True
        self.held[name] = engine
        engine.key(name, True)
        return True

    def stop_aiming(self):
        if self.aiming is None:
            return
        engine = self.engines.get(self.aiming)
        self.aiming = None
        self.set_mouse_hook(False)
        if engine:
            engine.end_aim()

    def mouse_move(self, dx, dy):
        """True when the pointer must stay where it is."""
        if self.aiming is None:
            return False
        if self.focus() != self.aiming or self.aiming not in self.engines:
            self.stop_aiming()
            return False
        if dx or dy:
            self.engines[self.aiming].aim_by(dx, dy)
        return True

    def remove(self, port):
        engine = self.engines.pop(port, None)
        if engine:
            self.held = {k: e for k, e in self.held.items() if e is not engine}
            engine.close()


if WINDOWS:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM,
                                  wintypes.LPARAM)
    ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE,
                                         wintypes.DWORD]
    user32.SetWindowsHookExW.restype = ctypes.c_void_p
    user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                      wintypes.WPARAM, wintypes.LPARAM]
    user32.CallNextHookEx.restype = LRESULT
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                   wintypes.UINT, wintypes.UINT]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + \
        [ctypes.c_int] * 4 + [wintypes.UINT]
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    class KeyInfo(ctypes.Structure):
        _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("extra", ctypes.c_size_t)]

    class MouseInfo(ctypes.Structure):
        _fields_ = [("pt", wintypes.POINT), ("data", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("extra", ctypes.c_size_t)]

    class PadState(ctypes.Structure):
        _fields_ = [("packet", wintypes.DWORD), ("buttons", wintypes.WORD),
                    ("lt", ctypes.c_ubyte), ("rt", ctypes.c_ubyte),
                    ("lx", ctypes.c_short), ("ly", ctypes.c_short),
                    ("rx", ctypes.c_short), ("ry", ctypes.c_short)]


def window_port(title):
    """Phone windows are titled 'Android Emulator - name:port'."""
    match = re.match(r"Android Emulator - .*:(\d+)$", title)
    return int(match[1]) if match else None


def title_of(window):
    text = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(window, text, 256)
    return text.value


def phone_windows():
    """{port: window} of the running phones."""
    found = {}
    if WINDOWS:
        def visit(window, _):
            port = window_port(title_of(window))
            if port:
                found[port] = window
            return True
        user32.EnumWindows(ENUMPROC(visit), 0)
    return found


def show_window(window, visible):
    user32.ShowWindow(window, 5 if visible else 0)


def place_window(window, x, y, w, h):
    user32.ShowWindow(window, 9)
    user32.SetWindowPos(window, None, x, y, w, h, 0x14)  # keep order and focus


def focus_window(window):
    user32.ShowWindow(window, 9)
    user32.SetForegroundWindow(window)


def start_windows_input(hub):
    """Hook the keyboard, the mouse (while aiming) and the first gamepad."""
    hub.focus = lambda: window_port(title_of(user32.GetForegroundWindow()))
    hub.is_down = lambda vk: bool(user32.GetAsyncKeyState(vk) & 0x8000)
    threading.Thread(target=hook_loop, args=(hub,), daemon=True).start()
    threading.Thread(target=pad_loop, args=(hub,), daemon=True).start()


def hook_loop(hub):
    module = kernel32.GetModuleHandleW(None)
    mouse = {"hook": None}

    @HOOKPROC
    def on_key(code, message, data):
        if code == 0:
            info = ctypes.cast(data, ctypes.POINTER(KeyInfo)).contents
            if hub.key(key_name(info.vk), message in (0x100, 0x104)):
                return 1
        return user32.CallNextHookEx(None, code, message, data)

    @HOOKPROC
    def on_mouse(code, message, data):
        if code == 0 and hub.aiming is not None:
            if message == 0x200:
                info = ctypes.cast(data, ctypes.POINTER(MouseInfo)).contents
                now = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(now))
                if hub.mouse_move(info.pt.x - now.x, info.pt.y - now.y):
                    return 1
            elif message in (0x201, 0x202):
                hub.key("MouseLeft", message == 0x201)
                return 1
            elif message in (0x204, 0x205):
                hub.key("MouseRight", message == 0x204)
                return 1
        return user32.CallNextHookEx(None, code, message, data)

    def set_mouse_hook(on):
        # May be called by another thread; the hook must live in this one.
        user32.PostThreadMessageW(thread, 0x8001, int(on), 0)

    thread = kernel32.GetCurrentThreadId()
    hub.set_mouse_hook = set_mouse_hook
    if not user32.SetWindowsHookExW(13, on_key, module, 0):
        hub.on_message("Windows refused the keyboard hook; key mapping is off.")
        return
    message = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == 0x8001:
            if message.wParam and not mouse["hook"]:
                mouse["hook"] = user32.SetWindowsHookExW(14, on_mouse, module, 0)
            elif not message.wParam and mouse["hook"]:
                user32.UnhookWindowsHookEx(mouse["hook"])
                mouse["hook"] = None


def pad_keys(buttons, lt, rt):
    keys = {name for bit, name in PAD.items() if buttons & bit}
    return keys | ({"PadLT"} if lt > 60 else set()) | ({"PadRT"} if rt > 60 else set())


def dead_zone(x, y):
    x, y = x / 32767, -y / 32767
    return (x, y) if x * x + y * y > 0.05 else (0, 0)


def pad_loop(hub):
    try:
        xinput = ctypes.WinDLL("xinput1_4")
    except OSError:
        return
    state, held, stick, last = PadState(), set(), (0, 0), None
    while True:
        if xinput.XInputGetState(0, ctypes.byref(state)) != 0:
            time.sleep(2)  # no gamepad connected
            continue
        now = pad_keys(state.buttons, state.lt, state.rt)
        for key in now ^ held:
            hub.key(key, key in now)
        held = now
        moved = dead_zone(state.lx, state.ly)
        engine = hub.engines.get(hub.focus()) if hub.enabled else None
        if last and last is not engine:
            last.pad_stick(0, 0)  # let go when the window loses the focus
            stick = (0, 0)
        if engine and moved != stick:
            engine.pad_stick(*moved)
            stick = moved
        last = engine
        time.sleep(0.01)
