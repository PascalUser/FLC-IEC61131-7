#!/usr/bin/env python3
"""Verify rendered Mermaid PNGs are referenced by internal DOCX drawings."""
from __future__ import annotations
import argparse
import hashlib
import struct
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as et
import zipfile

# noinspection HttpUrlsUsage
A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
# noinspection HttpUrlsUsage
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
# noinspection HttpUrlsUsage
P = '{http://schemas.openxmlformats.org/package/2006/relationships}'


WP = '{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}'
EMU_PER_INCH = 914400


def verify(workspace: Path, docx: Path) -> int:
    rendered = {hashlib.sha256(p.read_bytes()).hexdigest(): p.name
                for p in (workspace / 'rendered_diagrams').glob('*.png')}
    with zipfile.ZipFile(docx) as archive:
        xml = et.fromstring(archive.read('word/document.xml'))
        rels = et.fromstring(archive.read('word/_rels/document.xml.rels'))
        targets = {r.get('Id'): r.get('Target') for r in rels.findall(P+'Relationship')
                   if r.get('Type', '').endswith('/image') and r.get('TargetMode') != 'External'}
        embedded = set()
        for drawing in xml.iter():
            if drawing.tag not in (WP+'inline', WP+'anchor'):
                continue
            blip = drawing.find('.//' + A+'blip')
            if blip is None:
                continue
            target = targets.get(blip.get(R+'embed'))
            if not target:
                continue
            path = PurePosixPath(target.lstrip('/')) if target.startswith('/') else PurePosixPath('word') / target
            if '..' in path.parts or not path.is_relative_to('word/media'):
                continue
            data = archive.read(str(path))
            digest = hashlib.sha256(data).hexdigest()
            embedded.add(digest)
            if digest in rendered:
                extent = drawing.find(WP+'extent')
                if extent is None:
                    raise ValueError(f'Missing drawing size: {rendered[digest]}')
                width, height = (int(extent.attrib[key]) / EMU_PER_INCH for key in ('cx', 'cy'))
                if min(width, height) <= 0:
                    raise ValueError(f'Invalid drawing size: {rendered[digest]}')
                pixels_x, pixels_y = struct.unpack('>II', data[16:24])
                dpi = min(pixels_x / width, pixels_y / height)
                print(f'{rendered[digest]}: {width*2.54:.1f} × {height*2.54:.1f} cm, '
                      f'{dpi:.0f} effective DPI. Check labels at printed size.')
                if dpi < 300:
                    print('Review raster resolution against the 300 DPI print target.')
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
