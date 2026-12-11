"""Re-run the 56 sequence configurations without modifying delivered results."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=root / 'reproduced')
    parser.add_argument('--verify-only', action='store_true', help='Check delivered results; do not train again')
    args = parser.parse_args()
    output = args.output.resolve()
    if output == root or output in (root / 'results', root / 'data', root / 'tables', root / 'figures', root / 'code'):
        parser.error('Choose a new output directory; delivered data and results are preserved.')
    output.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(KMP_DUPLICATE_LIB_OK='TRUE', OMP_NUM_THREADS='1', MPLCONFIGDIR=str(output / 'plot_cache'))
    runner = root / 'code/run_sequences.py'
    data = root / 'data'
    result = root / 'results' if args.verify_only else output / 'results'

    def run(arguments):
        subprocess.run([sys.executable, *map(str, arguments)], check=True, env=env)

    if not args.verify_only:
        run([runner, data, result])
        run([runner, data, result, '--protocols', 'chronological', '--models',
             'TGM:no_spatial', 'TGM:no_temporal', 'TGM:no_stats', 'TGM:no_attention'])
        for length in (8, 32):
            run([runner, data, result, '--protocols', 'chronological', '--models', 'TGM',
                 '--seeds', '73', '--length', length])
    run([root / 'code/verify_and_summarize.py', data, result, output / 'tables'])
    print('Verified outputs:', output)


if __name__ == '__main__':
    main()
