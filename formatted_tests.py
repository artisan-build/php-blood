"""Check simple EXPECTF files without applying wildcards to Kin's output."""

import argparse
from collections import Counter
from pathlib import Path
import re

from harness import FLAGS, PHP, fixture_parts, run

ROOT = Path('.tools/php-8.5.7/Zend/tests')
TOKENS = {
    b'%s': rb'[^\r\n]+', b'%S': rb'[^\r\n]*', b'%d': rb'\d+', b'%i': rb'[+-]?\d+',
    b'%x': rb'[a-fA-F0-9]+', b'%e': b'/', b'%c': b'.', b'%0': rb'\x00', b'%w': rb'\s*',
    b'%f': rb'[+-]?(?:\d+|(?=\.\d))(?:\.\d+)?(?:[Ee][+-]?\d+)?',
}


def formatted_parts(path):
    parts = fixture_parts(path, b'EXPECTF')
    if parts is None:
        return None
    source, expected = parts
    if re.search(rb'%[raA]', expected):
        return None  # Raw PCRE and arbitrary multiline matches are outside this subset.
    return source, expected


def matches_format(expected, output):
    # Only PHP's PHPT gate uses run-tests.php's boundary whitespace rules.
    trim = b' \t\n\r\0\v'
    pieces = re.split(rb'(%[sSdixec0wf])', expected.strip(trim).replace(b'\r\n', b'\n'))
    pattern = b''.join(TOKENS.get(piece, re.escape(piece)) for piece in pieces)
    return re.fullmatch(pattern, output.strip(trim).replace(b'\r\n', b'\n'), re.S) is not None


def check(path):
    parts = formatted_parts(path)
    if parts is None:
        return 'excluded'
    source, expected = parts
    status, output, errors = run([PHP, *FLAGS, '-d', 'display_errors=1',
                                  '-d', 'fatal_error_backtraces=0'], source)
    if status not in (0, 255) or errors or not matches_format(expected, output):
        return 'disputed'
    for mode, args in [('stderr', []), ('1', ['--inline'])]:
        cmd = [PHP, *FLAGS, '-d', 'display_errors=' + mode]
        reference = run(cmd, source)
        if reference[0] != status or reference != run(cmd, source):
            return 'unstable'
        actual = run(['./php_blood', '--php', *args], source)
        if actual[0] is None:
            return 'timeout'
        if actual[0] < 0 or actual[0] == 101:
            return 'crash'
        if actual[0] == 2:
            return 'unsupported'
        if actual != reference:
            return 'mismatch'
    return 'pass'


def controls():
    pattern = b'Error [x] in %s on line %d\n'
    if not matches_format(pattern, b'\nError [x] in Standard input code on line 12\n'):
        raise SystemExit('EXPECTF rejected a valid diagnostic')
    for wrong in [b'Error x in file on line 12', b'Error [x] in a\nb on line 12',
                  b'Error [x] in file on line -1', b'Error [x] in file on line 12 extra']:
        if matches_format(pattern, wrong):
            raise SystemExit(f'EXPECTF accepted {wrong!r}')


if __name__ == '__main__':
    controls()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--survey', choices=['attributes/override', 'asymmetric_visibility',
                        'readonly_props', 'readonly_classes', 'inheritance', 'access_modifiers'])
    directory = parser.parse_args().survey
    if run([PHP, *FLAGS, '-r', 'echo PHP_VERSION, ":", PHP_INT_SIZE;'], b'') != (0, b'8.5.7:8', b''):
        raise SystemExit('Requires PHP 8.5.7 with 64-bit integers')
    paths = sorted((ROOT / directory).rglob('*.phpt')) if directory else [
        ROOT / (name + '.phpt') for name in Path('formatted_cases.txt').read_text().split()]
    counts = Counter()
    for path in paths:
        result = check(path)
        counts[result] += 1
        print(result, path.relative_to(ROOT))
    print('Zend EXPECTF:', dict(counts))
    if not paths or len(set(paths)) != len(paths) or counts['pass'] != len(paths):
        raise SystemExit(1)
    if not directory:
        extensions = {
            'standard': ['array/array_count_values2', 'array/array_flip', 'array/array_flip_variation2',
                         'array/min_variation1', 'array/min_variation2', 'array/max_variation1', 'array/max_variation2',
                         'array/array_unique_variation8',
                         'array/array_walk/array_walk_rec_objects', 'array/array_walk/bug39576',
                         'array/array_walk/array_walk_closure',
                         'array/array_flip_variation3', 'array/array_fill_object', 'array/array_fill_variation3',
                         'array/array_push_error2', 'array/array_unshift_object',
                         'general_functions/intval_variation1', 'strings/strval',
                         'general_functions/var_export_error2', 'general_functions/var_export_error3',
                         'serialize/sleep_mangled_name_clash', 'serialize/sleep_undefined_declared_properties',
                         'serialize/invalid_signs_in_lengths', 'serialize/unserialize_uppercase_s',
                         'serialize/typed_property_ref_assignment_failure',
                         'math/decbin_basic', 'math/decoct_basic', 'math/dechex_basic',
                         'math/is_finite_basic', 'math/is_infinite_basic', 'math/is_nan_basic',
                         'strings/substr', 'strings/strrchr_variation1', 'strings/strrchr_variation12',
                         'strings/implode_basic', 'strings/join_variation3', 'strings/join_variation4',
                         'strings/join_variation5', 'strings/join_variation6',
                         'strings/chop_basic', 'strings/chop_variation3', 'strings/chop_variation4',
                         'strings/chunk_split_variation7', 'strings/chunk_split_variation9',
                         'strings/ltrim_error', 'strings/rtrim_error', 'strings/trim_error', 'strings/trim1', 'strings/rtrim',
                         'strings/str_split_variation3', 'strings/strrev_variation1',
                         'strings/strrev_variation2', 'strings/strrev_variation3'],
            'spl': ['ArrayObject/array_001', 'ArrayObject/array_002', 'ArrayObject/array_010',
                    'ArrayObject/array_015', 'ArrayObject/arrayObject_exchangeArray_basic1'],
        }
        sorts = '''
            arsort_variation11 arsort_variation3 asort_object1 asort_object2 asort_variation11 asort_variation3
            krsort_object krsort_variation8 ksort_object ksort_variation8 natcasesort_variation9
            rsort_object1 rsort_object2 rsort_variation11 sort_object1 sort_object2 sort_variation3 sort_variation11
        '''.split()
        extensions['standard'].extend('array/sort/'+name for name in sorts)
        for extension, names in extensions.items():
            for name in names:
                result = check(ROOT.parents[1] / 'ext' / extension / 'tests' / (name + '.phpt'))
                print(result, extension, name)
                if result != 'pass':
                    raise SystemExit(1)
