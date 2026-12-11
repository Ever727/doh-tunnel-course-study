"""Verify repository bytes and the frozen experiment manifests; no dependencies."""
import hashlib
import json
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / 'metadata/repository_manifest.json').read_text())
    for name, entry in manifest['files'].items():
        path = root / name
        assert path.is_file(), f'Missing file: {name}'
        assert path.stat().st_size == entry['bytes'], f'Size changed: {name}'
        assert digest(path) == entry['sha256'], f'Content changed: {name}'
    binary = root / 'experiments/binary'
    for name, expected in json.loads((binary / 'study_complete/manifest.json').read_text())['files'].items():
        path = binary / 'cira_full' / name if name.endswith('.csv.gz') else binary / name
        assert digest(path) == expected, name
    sequence = root / 'experiments/sequence'
    for name, expected in json.loads((sequence / 'results/manifest.json').read_text())['files'].items():
        path = sequence / ('data' if name in ('sequences.npz', 'sessions.csv') else 'code') / name
        assert digest(path) == expected, name
    assert len(list((binary / 'study_complete').glob('*/*/result.json'))) == 276
    assert len(list((binary / 'study_complete').glob('*/*/model.joblib'))) == 276
    assert len(list((sequence / 'results').glob('*/*/result.json'))) == 56
    assert len(list((sequence / 'results').glob('*/*/weights.pt'))) == 44
    print(json.dumps({'files_verified': len(manifest['files']), 'binary_configurations': 276,
                      'sequence_configurations': 56, 'binary_model_files': 276,
                      'sequence_neural_models': 44, 'frozen_input_and_code_hashes': True,
                      'AdaDoHTool_full_replication': False}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
