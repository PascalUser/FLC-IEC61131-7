#!/usr/bin/env python3
"""Verify rendered Mermaid PNGs are referenced by internal DOCX drawings."""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as et
import zipfile

# noinspection HttpUrlsUsage
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
# noinspection HttpUrlsUsage
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
# noinspection HttpUrlsUsage
P = '{http://schemas.openxmlformats.org/package/2006/relationships}'


def verify(workspace: Path, docx: Path) -> int:
    rendered = {hashlib.sha256(p.read_bytes()).hexdigest(): p.name
                for p in (workspace / 'rendered_diagrams').glob('*.png')}
    with zipfile.ZipFile(docx) as archive:
        xml = et.fromstring(archive.read('word/document.xml'))
        rels = et.fromstring(archive.read('word/_rels/document.xml.rels'))
        targets = {r.get('Id'): r.get('Target') for r in rels.findall(P+'Relationship')
                   if r.get('Type', '').endswith('/image') and r.get('TargetMode') != 'External'}
        embedded = set()
        for blip in xml.iter(A+'blip'):
            target = targets.get(blip.get(R+'embed'))
            if not target:
                continue
            path = PurePosixPath(target.lstrip('/')) if target.startswith('/') else PurePosixPath('word') / target
            if '..' in path.parts or not path.is_relative_to('word/media'):
                continue
            embedded.add(hashlib.sha256(archive.read(str(path))).hexdigest())
    missing = sorted(name for digest, name in rendered.items() if digest not in embedded)
    if missing:
        raise ValueError('Rendered Mermaid PNGs not embedded in DOCX: ' + ', '.join(missing))
    return len(rendered)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('docx', type=Path)
    args = parser.parse_args()
    try:
        count = verify(args.workspace, args.docx)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, et.ParseError) as exc:
        parser.exit(1, f'Thesis figure verification failed: {exc}\n')
    print(f'Verified {count} unique rendered Mermaid PNG(s) embedded in DOCX')


if __name__ == '__main__':
    main()
