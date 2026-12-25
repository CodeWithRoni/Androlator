"""Root with Magisk, and the phone model that apps see.

Only the phone's own copy of the startup file (ramdisk) is changed; Android and
the other phones stay as they are, so root can always be taken away again.
"""
import gzip
import hashlib
import io
import re
import tarfile
import tempfile
import zipfile
from pathlib import Path

from . import core

VERSION = "v31.1"
URL = (f"https://github.com/topjohnwu/Magisk/releases/download/{VERSION}/"
       f"Magisk-{VERSION}.apk")
SHA256 = "89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7"

TOOLS = ("busybox", "magisk", "magiskboot", "magiskinit", "magiskpolicy", "init-ld")
SCRIPTS = ("util_functions.sh", "boot_patch.sh", "addon.d.sh")
WORK = "/data/local/tmp/androlator_root"

# name: (brand, manufacturer, model)
MODELS = {
    "Samsung Galaxy S24 Ultra": ("samsung", "samsung", "SM-S928B"),
    "Samsung Galaxy S23 Ultra": ("samsung", "samsung", "SM-S918B"),
    "Google Pixel 9 Pro": ("google", "Google", "Pixel 9 Pro"),
    "Google Pixel 8 Pro": ("google", "Google", "Pixel 8 Pro"),
    "Xiaomi 14": ("Xiaomi", "Xiaomi", "23127PN0CG"),
    "OnePlus 12": ("OnePlus", "OnePlus", "CPH2581"),
    "ASUS ROG Phone 8": ("asus", "asus", "ASUS_AI2401"),
}

# Runs inside the phone; the steps follow Magisk's own avd_patch.sh.
PATCH = f"""set -e
cd {WORK}
chmod 755 magisk* busybox
./magiskboot decompress ramdisk.img ramdisk.cpio
cp ramdisk.cpio ramdisk.cpio.orig
export KEEPVERITY=true KEEPFORCEENCRYPT=true
echo KEEPVERITY=true > config
echo KEEPFORCEENCRYPT=true >> config
echo "PREINITDEVICE=$(./magisk --preinit-device)" >> config
./magiskboot compress=xz magisk magisk.xz
./magiskboot compress=xz init-ld init-ld.xz
./magiskboot cpio ramdisk.cpio \\
  "add 0750 init magiskinit" \\
  "mkdir 0750 overlay.d" \\
  "mkdir 0750 overlay.d/sbin" \\
  "add 0644 overlay.d/sbin/magisk.xz magisk.xz" \\
  "add 0644 overlay.d/sbin/init-ld.xz init-ld.xz" \\
  "add 0644 overlay.d/sbin/androlator.tar androlator.tar" \\
  "add 0644 overlay.d/sbin/androlator.sh androlator.sh" \\
  "add 0644 overlay.d/androlator.rc androlator.rc" \\
  "patch" \\
  "backup ramdisk.cpio.orig" \\
  "mkdir 000 .backup" \\
  "add 000 .backup/.magisk config"
./magiskboot compress=gzip ramdisk.cpio rooted.img
echo PATCH_OK
"""

# Magisk adds this to init.rc before its own post-fs-data step.
BOOT_RC = """on post-fs-data
    exec u:r:magisk:s0 0 0 -- /system/bin/sh ${MAGISKTMP}/androlator.sh ${MAGISKTMP}
"""

BOOT_SCRIPT = """bin=/data/adb/magisk
if [ ! -f $bin/busybox ]; then
  mkdir -p $bin
  tar -xf $1/androlator.tar -C $bin
  chown -R 0:0 $bin
  chmod -R 755 $bin
fi
if [ -f $1/androlator.prop ]; then
  while IFS='=' read -r key value; do
    [ -n "$value" ] && $1/magisk resetprop -n "$key" "$value"
  done < $1/androlator.prop
fi
"""


def rooted_ramdisk(phone):
    return core.AVD_HOME / f"{phone['name']}.avd" / "androlator-rooted.img"


def get_magisk(progress=lambda fraction: None):
    """Download Magisk once and check that it is the expected file."""
    apk = core.BASE / f"Magisk-{VERSION}.apk"
    if not apk.exists() or hashlib.sha256(apk.read_bytes()).hexdigest() != SHA256:
        core.BASE.mkdir(parents=True, exist_ok=True)
        core.download(URL, apk, progress)
        if hashlib.sha256(apk.read_bytes()).hexdigest() != SHA256:
            apk.unlink()
            raise RuntimeError("The Magisk download is not the expected file.")
    return apk


def root(device):
    """Make a rooted ramdisk for a running phone and install the Magisk app."""
    phone = device.phone
    apk = get_magisk()
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(apk) as z:
        folder = Path(temp) / "androlator_root"
        folder.mkdir()
        for name in TOOLS:
            (folder / name).write_bytes(z.read(f"lib/x86_64/lib{name}.so"))
        with tarfile.open(folder / "androlator.tar", "w", format=tarfile.USTAR_FORMAT) as tar:
            for name in TOOLS:
                tar.add(folder / name, name)
            for name in SCRIPTS:
                data = z.read(f"assets/{name}")
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        for name, text in (("patch.sh", PATCH), ("androlator.rc", BOOT_RC),
                           ("androlator.sh", BOOT_SCRIPT)):
            (folder / name).write_bytes(text.encode())  # no Windows line ends
        (folder / "ramdisk.img").write_bytes(
            (core.image_dir(phone["api"]) / "ramdisk.img").read_bytes())
        device.shell("rm", "-rf", WORK, check=False)
        device.adb("push", folder, "/data/local/tmp/", timeout=300)
    output = device.shell("sh", f"{WORK}/patch.sh", timeout=300, check=False)
    if "PATCH_OK" not in output:
        raise RuntimeError("Android could not be patched:\n"
                           + "\n".join(output.splitlines()[-6:]))
    target = rooted_ramdisk(phone)
    temp = target.with_suffix(".tmp")
    device.adb("pull", f"{WORK}/rooted.img", temp, timeout=300)
    temp.replace(target)
    device.shell("rm", "-rf", WORK, check=False)
    device.adb("install", "-r", apk, timeout=300)


def check(device):
    """The version of su that answers, or None."""
    text = device.shell("su", "-v", timeout=20, check=False)
    return text.strip() if "MAGISK" in text.upper() else None


# ---------- the phone model ----------

def clean(text):
    return re.sub(r"[^\w .+()/-]", "", text, flags=re.ASCII).strip()[:60]


def model_props(model):
    lines = []
    for part in ("", "odm.", "product.", "system.", "system_ext.", "vendor."):
        for key, value in zip(("brand", "manufacturer", "model"), model):
            lines.append(f"ro.product.{part}{key}={value}\n")
    return "".join(lines).encode()


def cpio(name, data):
    """A one-file archive in the format of a ramdisk (cpio newc)."""
    def entry(inode, mode, name, data):
        path = name.encode() + b"\0"
        fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0)
        head = b"070701" + b"".join(b"%08X" % f for f in fields) + path
        return (head + b"\0" * (-len(head) % 4)) + data + b"\0" * (-len(data) % 4)
    return entry(1, 0o100644, name, data) + entry(0, 0, "TRAILER!!!", b"")


def startup_args(phone):
    """Emulator arguments that start a rooted phone."""
    if not phone["root"]:
        return []
    rooted = rooted_ramdisk(phone)
    if not rooted.exists():
        raise RuntimeError("The root file is missing. Press Remove root, then "
                           "root the phone again.")
    if not phone["model"]:
        return ["-ramdisk", str(rooted)]
    # Linux reads several compressed archives after each other, so the model is
    # simply added at the end.
    target = rooted.with_name("androlator-model.img")
    extra = cpio("overlay.d/sbin/androlator.prop", model_props(phone["model"]))
    target.write_bytes(rooted.read_bytes() + gzip.compress(extra))
    return ["-ramdisk", str(target)]
