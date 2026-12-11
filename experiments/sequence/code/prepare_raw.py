"""Verify the author's downloaded ZIP and extract only the three aggregate PCAPs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from zipfile import ZipFile


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    provenance = json.loads((root / 'data/raw_provenance.json').read_text())
    assert args.archive.stat().st_size == provenance['archive_bytes'], 'Archive size mismatch'
    assert sha256(args.archive) == provenance['archive_sha256'], 'Archive SHA256 mismatch'
    args.output.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.archive) as archive:
        for entry in provenance['members']:
            name = entry['member']
            destination = args.output / Path(name).name
            if destination.exists():
                assert sha256(destination) == entry['sha256'], 'Existing PCAP differs; use a new folder'
            else:
                temporary = destination.with_suffix('.partial')
                with archive.open(name) as source, temporary.open('wb') as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
                assert temporary.stat().st_size == entry['bytes']
                assert sha256(temporary) == entry['sha256'], 'PCAP SHA256 mismatch'
                temporary.rename(destination)
            print('Verified:', destination)


if __name__ == '__main__':
    main()
