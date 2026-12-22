"""Small reductions and controls kept outside the frozen denominators."""

from harness import check


def regressions():
    # Reduced from order-0017, order-1394 and order-1713. The initial storage
    # boundary is visible even when no entries survive from the original array.
    for index in [1, 7, 8]:
        yield f'packed-{index}', [
            'array a', f'set a/i{index} i9', f'unset a/i{index}',
            'set a/i0 i1', 'set a/+ i2', 'keys a',
        ]
    yield 'missing-unset', ['array a', 'unset a/i10', 'set a/+ i3', 'keys a']
    yield 'null-unset', ['array a', 'set a/n t', 'unset a/n', 'keys a']


if __name__ == '__main__':
    for name, ops in regressions():
        for mode in ['stderr', 'inline']:
            if check(name, ops, mode)[0] != 'pass':
                raise SystemExit(1)
    print('Regression controls passed')
