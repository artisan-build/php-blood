"""Run selected upstream FILE sections unchanged. No vendored PHP fixtures."""

from pathlib import Path

from harness import FLAGS, PHP, run


def compare_source(name, source, expected=None):
    reference = run([PHP, *FLAGS, '-d', 'display_errors=stderr'], source)
    actual = run(['./php_blood', '--php'], source)
    if expected is not None and reference != (0, expected, b''):
        raise SystemExit(f'{name}: reference disagrees with upstream EXPECT: {reference!r}')
    if reference[0] != 0 or actual != reference:
        raise SystemExit(f'{name}: PHP {reference!r}, Blood {actual!r}')
    print('PASS', name)


if __name__ == '__main__':
    root = Path('.tools/php-8.5.7/Zend/tests')
    for name in ['bug69376.phpt', 'bug71539_5.phpt', 'bug79364.phpt']:
        _, body = (root / name).read_bytes().split(b'--FILE--\n')
        source, expected = body.split(b'--EXPECT--\n')
        compare_source(name, source, expected)

    compare_source('named alias', b'''<?php
        $basket = [7]; // Copies keep an active reference.
        $alias = &$basket[0]; $copy = $basket;
        $copy[0] = 123; var_dump($basket[0], $copy[0]);''')
    compare_source('recursive display', b'<?php $a=[]; $a[]=&$a; var_dump($a); print_r($a);')
    compare_source('lingering loop alias', b'''<?php
        $items = ['first', 'second', 'third'];
        foreach ($items as &$item) {}
        foreach ($items as $item) {}
        var_dump($items);''')
    compare_source('binary and nested arrays', b'''<?php
        $a = array(); $a['key'][2] = hex2bin('6100ff');
        print_r($a); var_dump($a);''')
    for suffix in [b'unsupported();', b'$a = [', b"$a = 'unterminated"]:
        source = b'<?php $a = [1]; var_dump($a);\n' + suffix
        status, output, error = run(['./php_blood', '--php'], source)
        if (status, output, error) != (2, b'', b'Unsupported PHP syntax on line 2\n'):
            raise SystemExit(f'Expected rejection before execution: {status}, {output!r}, {error!r}')
