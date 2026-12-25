"""Setup, phones, and everything that talks to Google's Android tools."""
import hashlib
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

WINDOWS = os.name == "nt"


def base_folder():
    parent = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    if WINDOWS and not str(parent).isascii():
        # The emulator can hang when its path has non-English letters.
        parent = Path(os.environ.get("SystemDrive", "C:") + "\\")
    old = parent / "DroidLauncher"  # the name of the first versions
    new = parent / "Androlator"
    return old if (old / "sdk").exists() and not new.exists() else new


BASE = base_folder()
SDK = BASE / "sdk"
JAVA = BASE / "java"
AVD_HOME = BASE / "avd"
MACROS = BASE / "macros"
PHONES = BASE / "phones.json"

REPO = "https://dl.google.com/android/repository/"
REPO_XML = REPO + "repository2-3.xml"
HOST = "windows" if WINDOWS else "linux"  # Linux is only used for testing
JRE_URL = ("https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jre/"
           "hotspot/normal/eclipse")
LICENSE_URL = "https://developer.android.com/studio/terms"

MIN_FREE_GB = 15
ANDROIDS = {"Android 15": 35, "Android 14": 34}
GPUS = ["auto", "host", "software", "swiftshader", "lavapipe"]
SCREENS = {
    "Phone 1080 x 2400": (1080, 2400, 420),
    "Phone 720 x 1600": (720, 1600, 280),
    "Landscape 1280 x 720": (1280, 720, 240),
    "Landscape 1600 x 900": (1600, 900, 240),
    "Landscape 1920 x 1080": (1920, 1080, 320),
    "Landscape 2560 x 1440": (2560, 1440, 400),
}
DEFAULTS = {"api": 35, "ram": 4096, "cores": 4, "gpu": "auto", "width": 1280,
            "height": 720, "dpi": 240, "fps": 60, "keys": [], "applied": None,
            "root": False, "model": None}
# adb looks for emulators on these ports by itself.
PORTS = range(5556, 5586, 2)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def exe(name):
    return name + ".exe" if WINDOWS else name


def bat(name):
    return name + ".bat" if WINDOWS else name


EMULATOR = SDK / "emulator" / exe("emulator")
ADB = SDK / "platform-tools" / exe("adb")
TOOLS = SDK / "cmdline-tools" / "latest"


def image(api):
    return f"system-images;android-{api};google_apis_playstore;x86_64"


def image_dir(api):
    return SDK.joinpath(*image(api).split(";"))


def is_ready():
    return EMULATOR.exists() and ADB.exists() and TOOLS.exists()


# ---------- running tools ----------

def tool_env():
    env = os.environ.copy()
    env.update(ANDROID_HOME=str(SDK), ANDROID_SDK_ROOT=str(SDK),
               ANDROID_AVD_HOME=str(AVD_HOME))
    if WINDOWS:
        env["JAVA_HOME"] = str(JAVA)
    return env


def run(args, log=None, stdin=None, check=True, timeout=None):
    """Run a tool, stream its output to log, and return all of it."""
    args = [str(a) for a in args]
    command = args
    if WINDOWS and args[0].lower().endswith(".bat"):
        # Quote every argument: cmd.exe treats ; as a separator otherwise.
        command = 'cmd.exe /d /s /c "' + " ".join(f'"{a}"' for a in args) + '"'
    process = subprocess.Popen(
        command, env=tool_env(), text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=NO_WINDOW)
    timer = threading.Timer(timeout, process.kill) if timeout else None
    if timer:
        timer.start()
    try:
        if stdin:
            try:
                process.stdin.write(stdin)
                process.stdin.close()
            except OSError:
                pass  # the tool finished without reading all the answers
        lines = []
        for line in process.stdout:
            line = line.strip()
            if line:
                lines.append(line)
                if log:
                    log(line)
        code = process.wait()
    finally:
        if timer:
            timer.cancel()
    if check and code != 0:
        raise RuntimeError(f"{Path(args[0]).name} failed (code {code}):\n"
                           + "\n".join(lines[-8:]))
    return "\n".join(lines)


# ---------- first-time setup ----------

def find_cmdline_tools(xml_bytes, host=HOST):
    """Return (url, sha1) of the newest command-line tools in Google's index."""
    root = ET.fromstring(xml_bytes)
    for package in root.iter("remotePackage"):
        if package.get("path") != "cmdline-tools;latest":
            continue
        for archive in package.iter("archive"):
            if archive.findtext("host-os") == host:
                complete = archive.find("complete")
                return (REPO + complete.findtext("url").strip(),
                        complete.findtext("checksum").strip())
    raise RuntimeError("Command-line tools not found in Google's package list.")


def open_url(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Androlator"})
    return urllib.request.urlopen(request, timeout=60)


def download(url, target, progress=lambda fraction: None, sha1=None):
    digest = hashlib.sha1()
    done = 0
    with open_url(url) as response, open(target, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        while chunk := response.read(1 << 18):
            out.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if total:
                progress(done / total)
    if total and done != total:
        raise RuntimeError("The download was cut off. Please try again.")
    if sha1 and digest.hexdigest() != sha1.lower():
        raise RuntimeError("The downloaded file is damaged. Please try again.")


def unpack_single_folder(archive, target):
    """Extract a zip that holds one top-level folder, as target."""
    temp = target.with_name(target.name + "_tmp")
    shutil.rmtree(temp, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(temp)
    folders = [p for p in temp.iterdir() if p.is_dir()]
    if len(folders) != 1:
        raise RuntimeError(f"Unexpected contents in {archive.name}")
    shutil.rmtree(target, ignore_errors=True)
    shutil.move(str(folders[0]), str(target))
    shutil.rmtree(temp, ignore_errors=True)


class Progress:
    """Turns the steps of an installation into one bar from 0 to 1."""

    def __init__(self, report, weights):
        self.report, self.total = report, sum(weights) or 1
        self.weights, self.done, self.weight = list(weights), 0, 0
        self.text = ""

    def step(self, text):
        self.done += self.weight
        self.weight = self.weights.pop(0) if self.weights else 0
        self.text = text
        self(0)

    def __call__(self, fraction):
        self.report(self.text, min((self.done + self.weight * fraction) / self.total, 1))

    def tool(self, line):
        """Follow the '[====   ] 35% Downloading' lines of Google's sdkmanager."""
        if match := re.search(r"(\d+)%", line):
            self(int(match[1]) / 100)


def ensure_space():
    BASE.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(BASE).free < MIN_FREE_GB << 30:
        raise RuntimeError(f"At least {MIN_FREE_GB} GB of free space is needed on "
                           f"the drive with {BASE}.")


def install(report, apis=(35,), root_tools=False, first_phone=False):
    """Download everything Androlator needs. Safe to run again after a failure.

    report(text, fraction) is called as the work moves on.
    """
    from . import rooting  # rooting builds on this module
    wanted = [a for a in apis if not image_dir(a).exists()]
    phones = load_phones()
    add_phone = first_phone and not phones and apis
    progress = Progress(report, [5, 15, 40] + [150] * len(wanted)
                        + [2] * bool(root_tools) + [5] * bool(add_phone))
    ensure_space()
    for folder in (SDK, AVD_HOME, TOOLS.parent):
        folder.mkdir(parents=True, exist_ok=True)

    progress.step("Downloading Java")
    if WINDOWS and not (JAVA / "bin" / exe("java")).exists():
        archive = BASE / "java.zip"
        download(JRE_URL, archive, progress)
        unpack_single_folder(archive, JAVA)
        archive.unlink()

    progress.step("Downloading Android tools")
    if not (TOOLS / "bin" / bat("sdkmanager")).exists():
        with open_url(REPO_XML) as response:
            url, sha1 = find_cmdline_tools(response.read())
        archive = BASE / "tools.zip"
        download(url, archive, progress, sha1)
        unpack_single_folder(archive, TOOLS)
        archive.unlink()
        if not WINDOWS:
            for tool in (TOOLS / "bin").iterdir():
                tool.chmod(0o755)

    progress.step("Installing the emulator")
    # The person accepted the licenses in the installer or on the setup page.
    sdkmanager("--licenses", stdin="y\n" * 50)
    sdkmanager("platform-tools", "emulator", log=progress.tool)

    for api in wanted:
        progress.step(f"Downloading {android_name(api)}")
        sdkmanager(image(api), log=progress.tool)
    if root_tools:
        progress.step("Downloading Magisk")
        rooting.get_magisk(progress)
    if add_phone:
        progress.step("Creating your first phone")
        phone = new_phone(phones, "Phone 1", api=apis[0], cores=default_cores())
        create_avd(phone)
        save_phones([phone])
    report("Everything is ready", 1)


def sdkmanager(*args, log=None, stdin=None):
    run([TOOLS / "bin" / bat("sdkmanager"), f"--sdk_root={SDK}", *args], log, stdin)


def check_virtualization():
    """Raise with instructions when phones cannot run on this computer."""
    try:
        run([EMULATOR, "-accel-check"], timeout=60)
    except RuntimeError as e:
        raise RuntimeError(
            "This computer cannot run phones yet. Two things must be on:\n\n"
            "1. Intel VT-x or AMD SVM, in the BIOS.\n"
            "2. Windows Hypervisor Platform, in Windows Features. Androlator can "
            "turn this on: Settings, Turn on Windows Hypervisor Platform.\n\n"
            f"Restart the computer afterwards.\n\n{e}") from e


def enable_hypervisor():
    """Ask Windows, as administrator, to turn on the Hypervisor Platform."""
    import ctypes
    arguments = ("/online /enable-feature /featurename:HypervisorPlatform /all "
                 "/norestart")
    if ctypes.windll.shell32.ShellExecuteW(None, "runas", "dism.exe", arguments,
                                           None, 1) <= 32:
        raise RuntimeError("Windows did not allow the change.")


def remove_data():
    """Delete every phone and download. Used by the uninstaller."""
    if BASE.name in ("Androlator", "DroidLauncher") and BASE.exists():
        if ADB.exists():
            run([ADB, "kill-server"], check=False, timeout=20)
        shutil.rmtree(BASE, ignore_errors=True)


# ---------- phones ----------

def android_name(api):
    return next((n for n, a in ANDROIDS.items() if a == api), f"Android API {api}")


def default_cores():
    return min(4, max(1, (os.cpu_count() or 4) // 2))


def load_phones():
    try:
        saved = json.loads(PHONES.read_text("utf-8"))
        return [{**DEFAULTS, **p} for p in saved]
    except (OSError, ValueError, TypeError):
        pass
    if (AVD_HOME / "DroidLauncher.ini").exists():  # made by the first version
        return [{**DEFAULTS, "name": "DroidLauncher", "title": "My phone",
                 "api": 34, "width": 1080, "height": 2400, "dpi": 420, "keys": []}]
    return []


def save_phones(phones):
    BASE.mkdir(parents=True, exist_ok=True)
    temp = PHONES.with_suffix(".tmp")
    temp.write_text(json.dumps(phones, indent=1), "utf-8")
    temp.replace(PHONES)


def new_phone(phones, title, like=None, **settings):
    number = 1
    while any(p["name"] == f"droid{number}" for p in phones):
        number += 1
    source = json.loads(json.dumps(like or DEFAULTS))  # deep copy
    return {**source, **settings, "name": f"droid{number}", "title": title,
            "applied": None, "root": False, "model": None}


def create_avd(phone, report=lambda text, fraction: None):
    """Create, or wipe and recreate, the virtual device."""
    if not image_dir(phone["api"]).exists():
        ensure_space()
        progress = Progress(report, [1])
        progress.step(f"Downloading {android_name(phone['api'])}")
        sdkmanager(image(phone["api"]), log=progress.tool)
    run([TOOLS / "bin" / bat("avdmanager"), "create", "avd", "--force",
         "--name", phone["name"], "--package", image(phone["api"]),
         "--device", "pixel_6"], stdin="no\n")
    phone.update(applied=None, root=False, model=None)


def delete_avd(phone):
    shutil.rmtree(AVD_HOME / f"{phone['name']}.avd", ignore_errors=True)
    (AVD_HOME / f"{phone['name']}.ini").unlink(missing_ok=True)


def set_ini(path, values, drop=()):
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    lines = [l for l in lines if (key := l.split("=")[0].strip()) not in values
             and not key.startswith(tuple(drop))]
    lines += [f"{k}={v}" for k, v in values.items()]
    path.write_text("\n".join(lines) + "\n", "utf-8")


def apply_settings(phone):
    """Write the settings for the emulator. True when they changed."""
    size = f"{phone['width']}x{phone['height']}"
    landscape = phone["width"] > phone["height"]
    values = {
        "avd.ini.displayname": phone["title"],
        "hw.lcd.width": phone["width"], "hw.lcd.height": phone["height"],
        "hw.lcd.density": phone["dpi"], "hw.lcd.vsync": phone["fps"],
        "hw.initialOrientation": "landscape" if landscape else "portrait",
        "skin.name": size, "skin.path": size, "skin.dynamic": "yes",
        "showDeviceFrame": "no", "hw.keyboard": "yes",
        "hw.ramSize": phone["ram"], "hw.cpu.ncore": phone["cores"],
        "PlayStore.enabled": "true",
    }
    set_ini(AVD_HOME / f"{phone['name']}.avd" / "config.ini", values,
            drop=["hw.device."])
    # The title does not affect a saved state; everything else does.
    state = [phone[k] for k in ("width", "height", "dpi", "fps", "ram", "cores", "gpu",
                               "root", "model")]
    changed = phone["applied"] != state
    phone["applied"] = state
    return changed


def port_free(port):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def pick_port(used):
    for port in PORTS:
        if port not in used and all(map(port_free, (port, port + 1, port + 3000))):
            return port
    raise RuntimeError("Too many phones are running.")


HEADLESS = [] if WINDOWS else ["-no-window", "-no-audio"]  # for testing


def emulator_args(phone, port, cold):
    args = [str(EMULATOR), "-avd", phone["name"], "-port", str(port),
            "-grpc", str(port + 3000), "-memory", str(phone["ram"]),
            "-cores", str(phone["cores"]), "-gpu", phone["gpu"], *HEADLESS]
    return args + ["-no-snapshot-load"] if cold else args


# ---------- a running phone ----------

class Device:
    """One running emulator."""

    def __init__(self, phone, port, process):
        self.phone, self.port, self.process = phone, port, process
        self.booted = False
        self.recorder = None

    @classmethod
    def start(cls, phone, port, cold=False, extra=()):
        cold = apply_settings(phone) or cold
        with open(BASE / f"emulator-{phone['name']}.log", "w", encoding="utf-8") as out:
            process = subprocess.Popen(
                emulator_args(phone, port, cold) + list(extra), env=tool_env(), stdout=out,
                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=NO_WINDOW)
        return cls(phone, port, process)

    @property
    def size(self):
        return self.phone["width"], self.phone["height"]

    def adb_command(self, *args):
        return [str(ADB), "-s", f"emulator-{self.port}", *map(str, args)]

    def adb(self, *args, timeout=30, check=True):
        return run(self.adb_command(*args), timeout=timeout, check=check)

    def shell(self, *args, **options):
        return self.adb("shell", *args, **options)

    def popen(self, *args):
        return subprocess.Popen(
            self.adb_command(*args), env=tool_env(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW)

    def wait_boot(self):
        while self.process.poll() is None:
            if self.shell("getprop", "sys.boot_completed", timeout=10,
                          check=False).strip() == "1":
                self.booted = True
                return True
            time.sleep(2)
        return False

    def stop(self):
        self.adb("emu", "kill", check=False)
        try:
            self.process.wait(60)
        except subprocess.TimeoutExpired:
            self.process.terminate()

    def key(self, code):
        self.shell("input", "keyevent", code)

    def rotation(self):
        """How far the picture is turned: 0, 1, 2 or 3 quarter turns."""
        return parse_rotation(self.shell("dumpsys", "window", "displays",
                                         timeout=10, check=False))

    def screenshot(self):
        result = subprocess.run(
            self.adb_command("exec-out", "screencap", "-p"), env=tool_env(),
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
            creationflags=NO_WINDOW)
        start = result.stdout.find(b"\x89PNG")
        if start < 0:
            raise RuntimeError("The screenshot failed. Please try again.")
        return result.stdout[start:]

    def install(self, file):
        file = Path(file)
        if file.suffix.lower() == ".apk":
            self.adb("install", "-r", file, timeout=900)
            return
        # .xapk, .apks and .apkm are zips of split APKs, sometimes with game data.
        with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(file) as z:
            names = [n for n in z.namelist() if not n.startswith("standalones/")]
            apks = [z.extract(n, folder) for n in names if n.lower().endswith(".apk")]
            if not apks:
                raise RuntimeError(f"There is no app inside {file.name}.")
            self.adb("install-multiple", "-r", *apks, timeout=900)
            for name in names:
                if name.lower().endswith(".obb"):
                    path = Path(z.extract(name, folder))
                    package = re.sub(r"^(main|patch)\.\d+\.|\.obb$", "", path.name)
                    target = f"/sdcard/Android/obb/{package}"
                    self.shell("mkdir", "-p", target)
                    self.adb("push", path, f"{target}/{path.name}", timeout=1800)

    def push(self, file):
        self.adb("push", file, "/sdcard/Download/", timeout=1800)

    def pull_downloads(self, folder):
        self.adb("pull", "/sdcard/Download/.", folder, timeout=1800)

    def shake(self):
        for i in range(10):
            force = 25 if i % 2 else -25
            self.adb("emu", "sensor", "set", "acceleration", f"{force}:{force}:9.8")
        self.adb("emu", "sensor", "set", "acceleration", "0:9.8:0")

    def locate(self, latitude, longitude):
        if not (abs(latitude) <= 90 and abs(longitude) <= 180):
            raise RuntimeError("Latitude is -90 to 90, longitude is -180 to 180.")
        self.adb("emu", "geo", "fix", longitude, latitude)

    def start_recording(self):
        self.recorder = self.popen("shell", "screenrecord", "--bit-rate",
                                   "12000000", "/sdcard/androlator.mp4")

    def stop_recording(self, target):
        recorder, self.recorder = self.recorder, None
        self.shell("pkill", "-INT", "screenrecord", check=False)
        try:
            recorder.wait(15)  # the video is finished before it exits
        except subprocess.TimeoutExpired:
            recorder.kill()
        self.adb("pull", "/sdcard/androlator.mp4", target, timeout=600)
        self.shell("rm", "/sdcard/androlator.mp4", check=False)


def parse_rotation(text):
    match = re.search(r"mCurrentRotation=(?:ROTATION_)?(\d+)", text)
    if not match:
        return 0
    value = int(match[1])
    return value // 90 % 4 if value >= 90 else value % 4


def grid(count, width, height):
    """Split a screen into cells for count windows: (x, y, w, h) each."""
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    w, h = width // columns, height // rows
    return [(i % columns * w, i // columns * h, w, h) for i in range(count)]
