"""Pin the official Windows development packages at build time, without redistributing the ZIPs."""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

BASE = 'https://dl.google.com/android/repository/'
IMAGE = 'system-images;android-33;default;x86_64'
SOURCES = [('repository2-3.xml', ['emulator', 'platform-tools']),
           ('sys-img/android/sys-img2-3.xml', [IMAGE])]


def fetch(url, path):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=150) as response, path.open('wb') as output:
                if not response.url.startswith('https://'):
                    raise RuntimeError('Insecure redirect')
                while data := response.read(1024 * 1024):
                    output.write(data)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)


def read_index(path, key):
    doc = ET.parse(path)
    for tag in doc.iter():
        tag.tag = tag.tag.split('}')[-1]
    valid = []
    for pkg in doc.findall('remotePackage'):
        if pkg.get('path') != key or pkg.get('obsolete') == 'true':
            continue
        channel = pkg.find('channelRef')
        if channel is not None and channel.get('ref') != 'channel-0':
            continue
        rev = tuple(int(pkg.findtext('revision/' + k, '0')) for k in ('major','minor','micro'))
        for archive in pkg.findall('archives/archive'):
            if archive.findtext('host-os','windows') != 'windows':
                continue
            if archive.findtext('host-bits','64') != '64' or 'arm' in archive.findtext('host-arch',''):
                continue
            valid.append((rev, pkg, archive.find('complete')))
    rev, pkg, archive = max(valid, key=lambda item:item[0])
    lic_id = pkg.find('uses-license').get('ref')
    terms = next(el.text for el in doc.findall('license') if el.get('id') == lic_id)
    name = archive.findtext('url').strip()
    if not re.fullmatch(r'[\w.-]+\.zip',name) or not terms.strip():
        raise ValueError('Unexpected archive or missing license')
    return name, archive.findtext('checksum').strip().lower(), int(archive.findtext('size')), terms.strip(), rev


def catalog(dest, cache):
    cache.mkdir(parents=True, exist_ok=True)
    packages, terms = [], []
    for index, keys in SOURCES:
        xml = cache / Path(index).name
        fetch(BASE + index, xml)
        for key in keys:
            name, expected, size, license_text, revision = read_index(xml, key)
            url = BASE + index.rpartition('/')[0] + ('/' if '/' in index else '') + name
            package = cache / name
            print('Checking', url, size, flush=True)
            fetch(url, package)
            if package.stat().st_size != size:
                raise ValueError('Incomplete ' + name)
            with package.open('rb') as f:
                actual = hashlib.file_digest(f, {40:'sha1',64:'sha256'}[len(expected)]).hexdigest()
            if actual != expected:
                raise ValueError('Upstream checksum mismatch: '+name)
            with package.open('rb') as f:
                digest = hashlib.file_digest(f, 'sha256').hexdigest()
            folder = key.split(';')[-1]
            with ZipFile(package) as archive:
                expanded = sum(item.file_size for item in archive.infolist())
                for entry in archive.namelist():
                    if not entry.startswith(folder+'/') or '..' in entry.split('/') or ':' in entry or '\\' in entry:
                        raise ValueError('Unexpected member '+entry)
            if license_text not in terms:
                terms.append(license_text)
            packages.append(dict(url=url, sha256=digest, size=size, expanded=expanded,
                                 revision='.'.join(map(str,revision)), id=key))
    dest.write_text(json.dumps(dict(terms='\n\n'.join(terms), packages=packages)), encoding='utf-8')


if __name__ == '__main__':
    catalog(Path(sys.argv[1]),Path(sys.argv[2]))
