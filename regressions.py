"""Small reductions and controls kept outside the frozen denominators."""

from harness import check, parse_fixture


def fixture_controls():
    title = b'--TEST--\r\nmetadata\r\n'
    body = b'--FILE--\r\n<?php echo "x";\r\n--EXPECT--\r\nx\x00\r\n'
    metadata = b'--DESCRIPTION--\ntext\n--CREDITS--\nname\n--INI--\nprecision = 14\nzend.assertions=1\n'
    if parse_fixture(title + metadata + body) != (b'EXPECT', b'<?php echo "x";\r\n', b'x\x00\r\n'):
        raise SystemExit('PHPT metadata changed source or expectation bytes')
    for section in [b'--INI--\nprecision=12', b'--INI--\nprecision=14\nauto_prepend_file=x',
                    b'--INI--\nzend.assertions=0', b'--SKIPIF--', b'--CLEAN--', b'--CREDITS--\n--CREDITS--']:
        if parse_fixture(title + section + b'\n' + body) is not None:
            raise SystemExit(f'Accepted unsupported PHPT section: {section!r}')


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
    fixture_controls()
    for name, ops in regressions():
        for mode in ['stderr', 'inline']:
            if check(name, ops, mode)[0] != 'pass':
                raise SystemExit(1)
    print('Regression controls passed')
