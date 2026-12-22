"""Sample a single Linux process only between completed batches."""

import json
from pathlib import Path
from select import select
from statistics import median
import subprocess

from cases import curated


def measure():
    cycle = dict(curated())['L04']
    workload = '\n'.join(['stderr', *(cycle * 12)])
    rss = []
    with subprocess.Popen(['./php_blood', 'stress', workload], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as p:
        for batch in range(110):
            p.stdin.write(b'.')
            p.stdin.flush()
            if not select([p.stdout], [], [], 10)[0] or p.stdout.readline() != b'ok\n':
                p.kill()
                raise RuntimeError(f'Batch {batch} failed')
            if batch >= 10:
                status = Path(f'/proc/{p.pid}/status').read_text().splitlines()
                rss.append(next(int(s.split()[1]) for s in status if s.startswith('VmRSS:')))
        p.stdin.close()
        if p.wait(timeout=5) != 0:
            raise RuntimeError('Worker failed on shutdown')
    return rss


if __name__ == '__main__':
    samples = measure()
    Path('results').mkdir(exist_ok=True)
    Path('results/rss-kib.json').write_text(json.dumps(samples))
    delta = median(samples[-10:]) - median(samples[:10])
    print(f'RSS: {min(samples)}–{max(samples)} KiB, median change {delta:+} KiB')
    raise SystemExit(int(delta > 8192))
