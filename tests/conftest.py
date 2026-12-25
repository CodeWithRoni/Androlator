import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# The app keeps its files here; set before it is imported.
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="my user ")
os.environ["HOME"] = os.environ["LOCALAPPDATA"]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
