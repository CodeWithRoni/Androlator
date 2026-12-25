"""Stand-ins for Google's tools, so the window can be tested without Android.

Called as: fake_android.py emulator|adb ARGUMENTS
"""
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent import futures
from pathlib import Path

HOME = Path(os.environ["ANDROID_AVD_HOME"])


def read_message(data):
    """Decode a protobuf message into [(field, value)]."""
    fields, at = [], 0

    def number():
        nonlocal at
        value = shift = 0
        while True:
            byte = data[at]
            at += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value
    while at < len(data):
        tag = number()
        value = number()
        if tag & 7 == 2:
            value, at = data[at:at + value], at + value
        fields.append((tag >> 3, value))
    return fields


def emulator(args):
    import grpc
    if args == ["-accel-check"]:
        sys.exit(int(os.environ.get("NO_ACCEL", 0)))
    port, grpc_port = (args[args.index(name) + 1] for name in ("-port", "-grpc"))
    (HOME / f"args-{port}").write_text(" ".join(args))
    log = open(HOME / f"touch-{port}", "w")

    def send_touch(request, _):
        for _, body in (f for f in read_message(request) if f[0] == 1):
            touch = dict(read_message(body))
            log.write(json.dumps([touch.get(n, 0) for n in (3, 1, 2, 4)]) + "\n")
        log.flush()
        return b""
    server = grpc.server(futures.ThreadPoolExecutor(1))
    server.add_generic_rpc_handlers([grpc.method_handlers_generic_handler(
        "android.emulation.control.EmulatorController",
        {"sendTouch": grpc.unary_unary_rpc_method_handler(send_touch)})])
    server.add_insecure_port(f"127.0.0.1:{grpc_port}")
    server.start()
    up = HOME / f"up-{port}"
    up.touch()
    while up.exists():
        time.sleep(0.05)


TOUCHES = """0003 002f 00000000
0003 0039 00000005
0003 0035 00004000
0003 0036 00002000
0000 0000 00000000
wait
0003 0035 00006000
0000 0000 00000000
0003 0039 ffffffff
0000 0000 00000000"""

RANGES = """add device 3: /dev/input/event3
  name:     "virtio_input_multi_touch_1"
    ABS (0003): 002f  : value 0, min 0, max 10, fuzz 0
                0035  : value 0, min 0, max 32767, fuzz 0
                0036  : value 0, min 0, max 32767, fuzz 0"""


def adb(args):
    port, args = args[1].split("-")[1], args[2:]
    text = " ".join(args)
    with open(HOME / f"adb-{port}", "a") as log:
        log.write(text + "\n")
    if "boot_completed" in text:
        print(int((HOME / f"up-{port}").exists()))
    elif text == "emu kill":
        (HOME / f"up-{port}").unlink(missing_ok=True)
    elif "screencap" in text:
        sys.stdout.buffer.write(Path(os.environ["FAKE_SCREEN"]).read_bytes())
    elif text.endswith("getevent -p"):
        print(RANGES)
    elif text.endswith("getevent"):
        time.sleep(0.3)
        for line in TOUCHES.splitlines():
            if line == "wait":
                time.sleep(0.2)
            else:
                print(f"/dev/input/event3: {line}", end="\r\n", flush=True)
        time.sleep(60)
    elif text.endswith("bad.apk"):
        sys.exit("INSTALL_FAILED")
    elif "androlator_root" in text:
        phone = HOME / "androlator_root"
        if args[0] == "push":
            shutil.copytree(args[1], phone, dirs_exist_ok=True)
        elif args[0] == "pull":
            shutil.copy(phone / "rooted.img", args[2])
        elif args[1] == "sh":  # the real patch, with the real Magisk tools
            script = (phone / "patch.sh").read_text()
            script = script.replace("/data/local/tmp/androlator_root", f"'{phone}'")
            sys.exit(subprocess.run(["sh", "-c", script]).returncode)
    elif text == "shell su -v":
        rooted = "-ramdisk" in (HOME / f"args-{port}").read_text()
        print("31.1:MAGISKSU" if rooted else "su: not found")
    elif "screenrecord" in text and "--bit-rate" in text:
        time.sleep(1)


{"emulator": emulator, "adb": adb}[sys.argv[1]](sys.argv[2:])
