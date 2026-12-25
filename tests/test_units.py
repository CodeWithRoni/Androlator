import gzip
import subprocess
import sys

import pytest

from androlator import core, inputs, rooting


def test_rotation():
    # A point on a turned picture, and where it is on the unrotated screen.
    assert inputs.unrotate(.1, .2, 0) == (.1, .2)
    assert inputs.unrotate(.1, .2, 1) == pytest.approx((.8, .1))
    assert inputs.unrotate(.1, .2, 3) == pytest.approx((.2, .9))
    assert core.parse_rotation("mCurrentRotation=ROTATION_270") == 3
    assert core.parse_rotation("mCurrentRotation=1") == 1
    assert core.parse_rotation("") == 0


def test_progress_covers_all_steps():
    seen = []
    progress = core.Progress(lambda text, f: seen.append((text, round(f, 3))), [1, 3])
    progress.step("a")
    progress.tool("[=====     ] 50% Downloading x.zip")
    progress.step("b")
    progress.tool("[==========] 100% Done")
    progress.tool("no number here")
    assert seen == [("a", 0), ("a", .125), ("b", .25), ("b", 1)]


def test_grid():
    assert core.grid(1, 100, 100) == [(0, 0, 100, 100)]
    assert core.grid(5, 1920, 1000)[4] == (640, 500, 640, 500)


def test_encoding():
    data = inputs.encode_touches([(1, 300, 0, True)])
    assert data == bytes([10, 10, 8, 0xAC, 2, 24, 1, 32, 0x80, 8, 56, 1])


def test_key_names():
    assert [inputs.key_name(k) for k in (0x41, 0xA1, 0x7B, 0x20)] == \
        ["A", "Shift", "F12", "Space"]


def test_window_titles():
    assert inputs.window_port("Android Emulator - droid1:5556") == 5556
    assert inputs.window_port("Android Emulator") is None


def test_names_are_cleaned():
    assert rooting.clean("Acme$(rm)\n; X") == "Acme(rm) X"


def test_model_archive():
    data = rooting.cpio("overlay.d/sbin/androlator.prop",
                        rooting.model_props(("a", "b", "c")))
    assert data.startswith(b"070701") and b"ro.product.vendor.model=c\n" in data
    assert len(data) % 4 == 0 and b"TRAILER!!!" in data
    assert gzip.decompress(gzip.compress(data)) == data


@pytest.mark.skipif(not core.WINDOWS, reason="needs Windows")
def test_batch_arguments(tmp_path):
    tool = tmp_path / "a b.bat"
    tool.write_text("@echo %1 %2\r\n")
    assert core.run([tool, "system-images;android-35;x", "a b"]) == \
        '"system-images;android-35;x" "a b"'


@pytest.mark.skipif(not core.WINDOWS, reason="needs Windows")
def test_run_kills_a_stuck_tool():
    core.run([sys.executable, "-c", "import time; time.sleep(60)"], check=False, timeout=1)


def test_module_starts():
    subprocess.run([sys.executable, "-m", "androlator", "--help"], check=True)
