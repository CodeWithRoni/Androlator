"""Downloads and starts a real phone, and checks what the stand-ins cannot.

Needs Linux with KVM and Java 17 or newer. Runs in the "Real Android" workflow.
"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from androlator import core, inputs, rooting

SHOTS = Path("shots")


def step(text):
    print(f"== {time.strftime('%H:%M:%S')} {text}", flush=True)


def boot(phone, cold=False):
    device = core.Device.start(phone, core.pick_port(set()), cold, rooting.startup_args(phone))
    timer = threading.Timer(600, device.process.kill)
    timer.start()
    if not device.wait_boot():
        log = core.BASE / f"emulator-{phone['name']}.log"
        sys.exit("The phone did not start:\n" + log.read_text()[-5000:])
    timer.cancel()
    time.sleep(15)
    return device


def check(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {name} {detail}", flush=True)
    failures.extend([] if ok else [name])


failures = []
api = int(sys.argv[1])
SHOTS.mkdir(exist_ok=True)

step("install")
last = [""]


def report(text, fraction):
    if text != last[0]:
        step(text)
    last[0] = text


core.install(report, [api], root_tools=True, first_phone=True)
phone = core.load_phones()[0]
phone.update(ram=3072, gpu="swiftshader", cores=2)

step("first start")
core.check_virtualization()
device = boot(phone)
check("version", device.shell("getprop", "ro.build.version.sdk") == str(api))
check("size", "1280x720" in device.shell("wm", "size"), device.shell("wm", "size"))
check("play store", "com.android.vending" in device.shell("pm", "path", "com.android.vending"))
picture = device.screenshot()
(SHOTS / "home.png").write_bytes(picture)
check("screenshot", len(picture) > 10000)
check("rotation", device.rotation() in range(4) and "mCurrentRotation" in
      device.shell("dumpsys", "window", "displays"), device.rotation())

step("touch, read back as a macro")
touch = inputs.Touch(device.size, device.port + 3000)
recorder = inputs.MacroRecorder(device)
time.sleep(3)
engine = inputs.KeyEngine(touch, device.size, [
    {"type": "stick", "keys": ["W", "A", "S", "D"], "x": .2, "y": .6, "r": .1},
    {"type": "tap", "key": "Space", "x": .75, "y": .5}],
    on_error=lambda e: failures.append(f"touch: {e}"))
engine.key("W", True)
time.sleep(.3)
engine.key("Space", True)   # two fingers at once
time.sleep(.3)
engine.key("Space", False)
engine.key("W", False)
time.sleep(2)
steps = recorder.stop()
points = [t for _, touches in steps for t in touches]
check("touches arrive", any(abs(x - .75) < .02 and abs(y - .5) < .02 for _, x, y, _ in points),
      steps)
check("two fingers", len({t[0] for t in points}) == 2)
check("fingers lift", bool(points) and not points[-1][3])

step("tools")
device.adb("emu", "geo", "fix", "90.4", "23.8")
device.shake()
device.push(__file__)
check("send files", "real_android.py" in device.shell("ls", "/sdcard/Download"))
device.start_recording()
time.sleep(5)
device.stop_recording(SHOTS / "video.mp4")
check("video", (SHOTS / "video.mp4").stat().st_size > 1000)

step("root")
rooting.root(device)
device.stop()
phone.update(root=True, model=list(rooting.MODELS["Samsung Galaxy S24 Ultra"]))
device = boot(phone, True)
version = rooting.check(device)
check("root", bool(version), version)
check("magisk app", "com.topjohnwu.magisk" in device.shell(
    "pm", "path", "com.topjohnwu.magisk", check=False))
check("model", device.shell("getprop", "ro.product.model") == "SM-S928B",
      device.shell("getprop", "ro.product.model"))
device.shell("monkey", "-p", "com.topjohnwu.magisk", "1", check=False)
time.sleep(12)
(SHOTS / "magisk.png").write_bytes(device.screenshot())
device.stop()

step("start from the saved state")
begin = time.time()
device = boot(phone)
check("saved state", bool(rooting.check(device)), f"{time.time() - begin:.0f}s")
device.stop()

step("without root")
phone.update(root=False, model=None)
device = boot(phone)
check("root is gone", rooting.check(device) is None)
check("own model is back", device.shell("getprop", "ro.product.model") != "SM-S928B")
device.stop()
sys.exit(f"Failed: {failures}" if failures else 0)
