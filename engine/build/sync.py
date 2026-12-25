"""Materialize default and Windows projects from the upstream emulator manifest."""
from concurrent.futures import ThreadPoolExecutor
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
from xml.etree import ElementTree

HOST = "https://android.googlesource.com/"
URI = HOST+"platform/manifest/+/refs/heads/emu-dev/default.xml?format=TEXT"
root = Path(sys.argv[1]).resolve()
root.mkdir(parents=True,exist_ok=False)
root = root.resolve(strict=True)
doc = ElementTree.fromstring(base64.b64decode(urllib.request.urlopen(URI,timeout=60).read()))
if doc.findall("include"):
    raise ValueError('Review manifest includes before building')
projects = []
for p in doc.findall('project'):
    groups = set(p.get('groups','').split(','))
    if 'notdefault' in groups and 'platform-windows' not in groups:
        continue
    if p.get('remote',doc.find('default').get('remote')) != 'aosp':
        raise ValueError('Unexpected non-AOSP remote')
    projects.append(p)

def checked(base, name):
    path=(base/name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Manifest path {name!r} resolved to {path}, outside {root}")
    return path

def checkout(p):
    if shutil.disk_usage(root).free < 10*1024**3:
        raise OSError('Insufficient free space for more checkouts')
    remote=p.get('name')
    output=locations[p]
    ref=p.get('revision',doc.find('default').get('revision'))
    output.mkdir(parents=True,exist_ok=True)
    def git(*args):
        return subprocess.check_output(['git','-c','core.longpaths=true','-c','core.autocrlf=false',
            '-c','core.symlinks=true',*args], cwd=output, text=True).strip()
    print('Fetching',remote,ref,flush=True)
    git('init','-q')
    for attempt in range(3):
        try:
            git('fetch','--quiet','--depth=1','--no-tags','--',HOST+remote,ref)
            break
        except subprocess.CalledProcessError:
            if attempt==2: raise
    git('checkout','-q','--detach','FETCH_HEAD')
    return (remote,git('rev-parse','HEAD'))

locations={p:checked(root,p.get('path',p.get('name'))) for p in projects}
for directory in locations.values():
    directory.mkdir(parents=True,exist_ok=True)
with ThreadPoolExecutor(max_workers=4) as pool:
    revisions=dict(pool.map(checkout,projects))
for p in projects:
    base=checked(root,p.get('path',p.get('name')))
    for link in p.findall('linkfile')+p.findall('copyfile'):
        src=checked(base,link.get('src'))
        dest=checked(root,link.get('dest'))
        dest.parent.mkdir(parents=True,exist_ok=True)
        if link.tag=='copyfile':
            shutil.copyfile(src,dest)
        elif src.is_dir():
            subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(dest),str(src)],check=True)
        else:
            os.link(src,dest)
(root/'revisions.json').write_text(json.dumps(revisions,indent=2))
print('Free bytes after sync',shutil.disk_usage(root).free)
