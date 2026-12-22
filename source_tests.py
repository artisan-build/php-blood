"""Run selected upstream FILE sections unchanged. No vendored PHP fixtures."""

import argparse
from pathlib import Path

from harness import FLAGS, PHP, run

ZEND_CASES = '''
array_addition_not_commutative array_unpack/gh19303 array_unpack/ref1
array_unpack/unpack_string_keys_compile_time array_unpack_string_keys
array_with_refs_identical assign_to_var_001 assign_to_var_002 bug33282 bug35163
bug55135 bug67985 bug69376 bug69376_2 bug69893 bug71539 bug71539_2 bug71539_3
bug71539_4 bug71539_5 bug72543_1 bug79364 constants/line_const_in_array
foreach/foreach_reference unset/bug34518 unset/unset_cv11
'''.split()


def mismatch(name, source, expected=None):
    reference = run([PHP, *FLAGS, '-d', 'display_errors=stderr'], source)
    actual = run(['./php_blood', '--php'], source)
    if expected is not None and reference != (0, expected, b''):
        raise SystemExit(f'{name}: reference disagrees with upstream EXPECT: {reference!r}')
    if reference[0] != 0 or actual != reference:
        return f'{name}: PHP {reference!r}, Blood {actual!r}'


def compare_source(name, source, expected=None):
    if error := mismatch(name, source, expected):
        raise SystemExit(error)
    print('PASS', name)


def fixture_parts(path):
    fixture = path.read_bytes()
    sections = [line for line in fixture.splitlines() if line.startswith(b'--') and line.endswith(b'--')]
    if sections != [b'--TEST--', b'--FILE--', b'--EXPECT--']:
        return None
    _, body = fixture.split(b'--FILE--\n')
    return body.split(b'--EXPECT--\n')


def survey_unpack(root):
    passed = failed = excluded = 0
    for path in sorted((root / 'array_unpack').glob('*.phpt')):
        parts = fixture_parts(path)
        if parts is None:
            print('EXCLUDED', path.name, 'unsupported PHPT sections')
            excluded += 1
        elif error := mismatch(path.name, *parts):
            print('FAIL', error)
            failed += 1
        else:
            print('PASS', path.name)
            passed += 1
    print(f'array_unpack: {passed} passed, {failed} failed, {excluded} excluded')
    return 1 if failed or not passed else 0


if __name__ == '__main__':
    root = Path('.tools/php-8.5.7/Zend/tests')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--survey-unpack', action='store_true', help='report the whole array_unpack directory, including failures')
    if parser.parse_args().survey_unpack:
        raise SystemExit(survey_unpack(root))
    for case in ZEND_CASES:
        name = case + '.phpt'
        parts = fixture_parts(root / name)
        if parts is None:
            raise SystemExit(f'{name}: unexpected PHPT sections')
        compare_source(name, *parts)
    print(f'{len(ZEND_CASES)} selected Zend tests passed')

    compare_source('literal evaluation before reassignment', b'''<?php
        $a = [7]; $a = ["old" => $a, 5 => [$a[0], 2]]; var_dump($a);''')
    compare_source('spread renumbers only integer keys', b'''<?php
        $n = 7; $a = [5 => &$n, 's' => 'old', 9 => 4];
        $b = [2 => 1, ...$a, 's' => 'new']; $n = 8; var_dump($a, $b);''')
    compare_source('union preserves keys and left values', b'''<?php
        $a = [3 => 7, 's' => 2] + [3 => 5, 1 => 4, 's' => 3]; var_dump($a);''')
    compare_source('identity checks order, types and nesting', b'''<?php
        var_dump([1, 2] === [1 => 2, 0 => 1], [1] !== ['1'], [[1]] === [[1]]);''')
    compare_source('copy reads before nested destination exists', b'''<?php
        $a = [[1]]; $a[0][] = $a; var_dump($a);''')
    compare_source('duplicate keys replace rather than mutate references', b'''<?php
        $n = 42; $a = ['x' => &$n, 'x' => 3]; $b = ['x' => &$n, ...$a];
        var_dump($n, $a, $b);''')
    compare_source('integer addition before identity', b'''<?php
        var_dump(2 + 3 + 4 === 9, (7 + -2) !== '5', -0.0 === 0.0);''')
    compare_source('nested functions skip deleted keys', b'''<?php
        $a = ['x' => 1, 7 => 2, 'y' => 3]; unset($a[7]);
        var_dump(array_reverse(array_keys($a)), array_values($a) === [1,3]);''')
    compare_source('negative byte offset', b'''<?php
        $x = hex2bin('ff0061'); var_dump($x[-3], $x[-2], $x[-1]);''')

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
