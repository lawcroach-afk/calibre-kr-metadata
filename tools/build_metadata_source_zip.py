#!/usr/bin/env python3
"""Build dist/Korea_metadata_source.zip (third-party metadata source).

ZIP layout follows calibre convention: __init__.py at the root defining
the Source plugin class, plus README.md. No subfolders.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'metadata-source'
OUT = ROOT / 'dist' / 'Korea_metadata_source.zip'


def main():
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ('__init__.py', 'README.md'):
            z.write(SRC / name, name)
    print(OUT)
    with zipfile.ZipFile(OUT) as z:
        for info in z.infolist():
            print(f'  {info.filename}  {info.file_size} bytes')


if __name__ == '__main__':
    main()
