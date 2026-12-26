"""Compare independent programs as bytes. Run from the package root."""

import argparse
from collections import Counter
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess

import cases


@cache
def pinned_cli():
    return run([PHP, *FLAGS, '-r', 'echo PHP_VERSION, ":", PHP_INT_SIZE;'], b'') == (0, b'8.5.7:8', b'')


# A single false condition on the pinned CLI. Never run fixture PHP to
# decide eligibility, including when it follows a recognized condition.
PLATFORM_GUARD = re.compile(
    rb'<\?php\s+if\s*\(\s*(?:PHP_INT_SIZE\s*(?:!==?\s*8|===?\s*4|<\s*8)'
    rb'|PHP_INT_MAX\s*!==\s*9223372036854775807|\(1\s*<<\s*31\)\s*<\s*0'
    rb'|!function_exists\((?P<fnquote>[\x22\x27])(?P<function>[a-zA-Z_][a-zA-Z0-9_]*)(?P=fnquote)\)'
    rb"|defined\('(?P<constant>[A-Z_][A-Z0-9_]*)'\)"
    rb'|extension_loaded\("(?P<extension>[a-zA-Z0-9_]+)"\)'
    rb"|!method_exists\('(?P<owner>[a-zA-Z_][a-zA-Z0-9_]*)',\s*'(?P<method>[a-zA-Z_][a-zA-Z0-9_]*)'\)"
    rb"|version_compare\(PHP_VERSION,\s*'(?P<minimum>[0-9]{1,3}(?:\.[0-9]{1,3}){1,2})',\s*'<'\)"
    rb'|(?P<preload>getenv\((?P<envquote>[\x22\x27])SKIP_PRELOAD(?P=envquote)\))'
    rb"|(?P<utf8>@preg_match\('/\./u',\s*''\)\s*===\s*false)"
    rb"|(?P<unicode>@preg_match_all\('/\\p\{N\}/',\s*'0123456789',\s*\$dummy\)\s*===\s*false)"
    rb'|(?P<windows>substr\(PHP_OS,\s*0,\s*3\)\s*===?\s*(?P<osquote>[\x22\x27])WIN(?P=osquote)))\s*\)\s*'
    rb'(?P<brace>\{\s*)?(?:(?P<die>die\s*\(\s*)|print\s+)'
    rb'(?P<quote>[\x22\x27])(?i:skip)(?:[a-zA-Z0-9_ :=.<>-]|\(\)|\\p)*(?P=quote)\s*(?(die)\)\s*);\s*'
    rb'(?(brace)\}\s*)\?>'
)


@cache
def regex_guard_is_false(unicode_class, settings):
    # Fixed capability probes only. A fixture can lower the limits enough to
    # make the probe itself fail, regardless of INI and SKIPIF section order.
    query = (r"echo (int) (@preg_match_all('/\p{N}/', '0123456789', $m) !== false);" if unicode_class
             else "echo (int) (@preg_match('/./u', '') !== false);")
    flags = [arg for name, value in settings for arg in ('-d', f'{name.decode()}={value}')]
    return run([PHP, *FLAGS, *flags, '-r', query], b'') == (0, b'1', b'')


@cache
def windows_guard_is_false():
    return run([PHP, *FLAGS, '-r', 'echo (int) (substr(PHP_OS, 0, 3) == "WIN");'], b'') == (0, b'0', b'')


# These compound guards exclude Darwin/OpenBSD or require IPv6. Check a
# sufficient condition ourselves, without executing any part of SKIPIF.
NETWORK_GUARDS = {
    '74d2b6a87a5a7d2879d1dd51ebc02009c78bf3c32ec214c6113cc128dd7ebc56',  # ip2long_variation2_x64
    '203938afc29bba830f905d0c1833655df5c932b10def51a178bb09b665e0c89f',  # inet_ipv6
}


@cache
def fixture_defaults():
    # Compare these settings to the pinned CLI without forwarding fixture text.
    names = ['precision', 'serialize_precision', 'arg_separator.output', 'zend.assertions', 'assert.exception',
             'date.timezone', 'allow_url_fopen', 'opcache.save_comments', 'opcache.enable_cli', 'output_handler']
    query = 'foreach (array_slice($argv, 1) as $key) echo ini_get($key), "\\n";'
    status, values, errors = run([PHP, *FLAGS, '-r', query, '--', *names], b'')
    if status or errors or len(values.splitlines()) != len(names):
        raise SystemExit('Cannot verify PHP fixture settings')
    return dict(zip(map(str.encode, names), values.splitlines()))


@cache
def registered_directives():
    query = 'echo implode("\\n", array_keys(ini_get_all(null, false)));'
    status, names, errors = run([PHP, *FLAGS, '-r', query], b'')
    if status or errors or not names:
        raise SystemExit('Cannot verify PHP directives')
    return set(names.lower().splitlines())


@cache
def fixture_functions():
    query = 'echo implode("\\n", get_defined_functions()["internal"]);'
    status, names, errors = run([PHP, *FLAGS, '-r', query], b'')
    if status or errors or not names:
        raise SystemExit('Cannot verify PHP functions')
    return set(names.lower().splitlines())


@cache
def fixture_extensions():
    # Query the oracle once. Fixture text never becomes a PHP option or path.
    query = 'echo implode("\\n", get_loaded_extensions());'
    status, values, errors = run([PHP, *FLAGS, '-r', query], b'')
    if status or errors or not values:
        raise SystemExit('Cannot verify PHP extensions')
    # run-tests.php maps the module name independently of CLI cache activation.
    return {b'opcache' if name == b'zend opcache' else name
            for name in values.lower().splitlines() if name != b'core'}


ARCHIVE = Path('.tools/php-8.5.7')
ZEND_TEST = ARCHIVE / 'modules/zend_test.so'
MODULES = {b'zend_test': ZEND_TEST, b'mbstring': ARCHIVE / 'modules/mbstring.so'}


@cache
def has_module(name):
    path = MODULES[name]
    return path.is_file() and pinned_cli() and run(
        [PHP, *FLAGS, '-d', f'extension={path.resolve()}', '-r', 'echo (int)extension_loaded($argv[1]);', '--', name],
        b'') == (0, b'1', b'')


FILTER_ERRORS = ARCHIVE / 'ext/standard/tests/filters/filter_errors.inc'
FILTER_ERRORS_SHA = '1e378cef0b9e62d941be5cca878e5aecda5ead36b34a49dfc1522e7e05d8eef2'
EXTERNAL_SECTIONS = {
    (FILTER_ERRORS.with_name('filter_errors_convert_base64_decode.phpt'), b'SKIPIF'):
        (FILTER_ERRORS.name, FILTER_ERRORS_SHA),
    (ARCHIVE / 'ext/standard/tests/image/image_type_to_extension.phpt', b'SKIPIF'):
        ('skipif_imagetype.inc', 'd31043b19d5dd1a27fec421387363f5b88e1c2db531d6e9e62fe0e5ad4590be3'),
    (ARCHIVE / 'Zend/tests/exit/bug79948.phpt', b'auto_prepend_file'):
        ('bug79948.inc', '51cb60b449eca0607ce1edd6baeb6d44a96bed6950e6dfa27f33ac21b895f54f'),
    (ARCHIVE / 'tests/lang/bug32924.phpt', b'auto_prepend_file'):
        ('inc.inc', '6f3df4b440a8cbe108df6d5ca79283f23d7a1fb44440da153566ee3fbe1a4787'),
    (ARCHIVE / 'Zend/tests/php_tag_only.phpt', b'FILE_EXTERNAL'):
        ('php_tag_only.inc', 'fe5bcb54c56e0b9f456a060364dd28b2248f3a0e21c168d4ce9d009b73e83e3c'),
    (ARCHIVE / 'tests/run-test/test011.phpt', b'EXPECT_EXTERNAL'):
        ('test011.txt', 'edeaaff3f1774ad2888673770c6d64097e391bc362d7d6fb34982ddf0efd18cb'),
    (ARCHIVE / 'tests/run-test/test012.phpt', b'EXPECTF_EXTERNAL'):
        ('test012.txt', 'ce01197541f5b46658571a47d820841ce38bab4a2a6ae3ee9b0c59d038de9337'),
    (ARCHIVE / 'tests/run-test/test013.phpt', b'EXPECTREGEX_EXTERNAL'):
        ('test013.txt', '3ccc235edeee4131888c297d0fa7d606b0ccafe19e711f2ba8c2fb279b5ae221'),
}


def external_section(path, kind, reference):
    # Never use fixture bytes as a filesystem path or rescan external data as PHPT.
    entry = EXTERNAL_SECTIONS.get((path, kind))
    if not entry or reference.strip() != entry[0].encode():
        return None
    target = path.with_name(entry[0])
    if target.is_symlink() or not target.is_file():
        return None
    data = target.read_bytes()
    return data if hashlib.sha256(data).hexdigest() == entry[1] else None


def read_fixture(path):
    return parse_fixture(path.read_bytes(), path)


def parse_fixture(data, path=None):
    # Match section headers, not output such as '-- Iteration 1 --'. Strip
    # only header terminators: both executables must see the original bytes.
    sections = list(re.finditer(rb'^--([_A-Z]+)--(\r?\n)?', data, re.M))
    if len(sections) < 3 or sections[0][1] != b'TEST' or sections[-2][1] not in (b'FILE', b'FILEEOF', b'FILE_EXTERNAL'):
        return None
    seen = set()
    options = {}
    regex_guard = None
    for index, header in enumerate(sections[1:-2], 1):
        kind = header[1]
        if not header[2] or kind not in (b'CREDITS', b'DESCRIPTION', b'INI', b'ARGS', b'ENV', b'SKIPIF', b'EXTENSIONS', b'WHITESPACE_SENSITIVE', b'XFAIL') or kind in seen:
            return None
        seen.add(kind)
        if kind == b'XFAIL':
            if not data[header.end():sections[index+1].start()].strip():
                return None
            options[kind] = True
            continue
        if kind == b'ENV':
            # Never allow fixture data to configure the loader, PHP, or SKIPIF.
            lines = data[header.end():sections[index+1].start()].splitlines()
            if not 1 <= len(lines) <= 16:
                return None
            entries = {}
            for line in lines:
                name, sep, value = line.strip(b' \t').partition(b'=')
                if not sep or not re.fullmatch(rb'FOO|BAR|(?:TEST|ENSURE)_[A-Z0-9_]{1,64}|basicq?val|falsyval|emptyval', name):
                    return None
                if name.decode() in entries or not re.fullmatch(rb'[ -~]{0,256}', value):
                    return None
                entries[name.decode()] = value.decode()
            # run-tests.php passes these through proc_open(), which omits
            # empty values on Linux. The string "0" still reaches the child.
            options[b'ENV'] = {k: v for k, v in entries.items() if v}
        if kind == b'ARGS':
            # Only plain words with unambiguous boundaries. Never invoke a shell.
            words = data[header.end():sections[index+1].start()].strip()
            if len(words) > 8192 or not re.fullmatch(rb'[-a-zA-Z0-9_./=+]+(?:[ \t]+[-a-zA-Z0-9_./=+]+)*', words):
                return None
            options[b'ARGS'] = words.decode('ascii').split()
            if len(options[b'ARGS']) > 1024:
                return None
        if kind == b'WHITESPACE_SENSITIVE' and data[header.end():sections[index+1].start()].strip():
            return None
        if kind == b'EXTENSIONS':
            required = data[header.end():sections[index+1].start()].strip().splitlines()
            if not required or len(required) != len(set(required)):
                return None
            for name in required:
                if name in MODULES:
                    if not has_module(name):
                        return None
                    options[name.upper()] = True
                elif not re.fullmatch(rb'[a-z0-9_]+', name) or name not in fixture_extensions():
                    return None
        if kind == b'SKIPIF':
            guard = data[header.end():sections[index+1].start()].strip()
            # GH-13177 marks Windows before 8.4 as XFAIL. Reject additional conditions.
            digest = hashlib.sha256(guard).hexdigest()
            if digest == '76e536812458355300f56363436aacef48feb67409ce5c6a8edd072521d5723e' and pinned_cli():
                continue
            stream_guard = re.fullmatch(
                rb'<\?php\s+\$filters\s*=\s*stream_get_filters\(\);\s*if\s*\(\s*!\s*'
                rb'in_array\(\s*"([a-zA-Z0-9_.-]+)",\s*\$filters\s*\)\s*\)\s*'
                rb'die\(\s*"skip [a-zA-Z0-9 .-]+"\s*\);\s*\?>', guard)
            if stream_guard:
                probe = 'echo (int) in_array($argv[1], stream_get_filters(), true);'
                if not pinned_cli() or run([PHP, *FLAGS, '-r', probe, '--', stream_guard[1]], b'') != (0, b'1', b''):
                    return None
                continue
            if guard == b"<?php require 'filter_errors.inc'; filter_errors_skipif('convert.base64-decode'); ?>":
                if not external_section(path, kind, b'filter_errors.inc') or not pinned_cli():
                    return None
                probe = '''if (!function_exists('fnmatch')) exit(1);
                    foreach (stream_get_filters() as $pattern)
                        if (fnmatch($pattern, 'convert.base64-decode')) exit(0);
                    exit(1);'''
                if run([PHP, *FLAGS, '-r', probe], b'') != (0, b'', b''):
                    return None
                continue
            if guard == b"<?php\n    require_once('skipif_imagetype.inc');\n?>":
                if not external_section(path, kind, b'skipif_imagetype.inc') or not pinned_cli():
                    return None
                probe = '''foreach (explode(' ', 'GIF JPEG PNG SWF PSD BMP TIFF_II TIFF_MM JPC IFF') as $type)
                    if (!defined('IMAGETYPE_'.$type)) exit(1);'''
                if run([PHP, *FLAGS, '-r', probe], b'') != (0, b'', b''):
                    return None
                continue
            if digest in NETWORK_GUARDS:
                probe = 'echo PHP_OS, ":", inet_ntop(str_repeat(chr(0), 15) . chr(1));'
                if not pinned_cli() or run([PHP, *FLAGS, '-r', probe], b'') != (0, b'Linux:::1', b''):
                    return None
                continue
            match = PLATFORM_GUARD.fullmatch(guard)
            if not match or not pinned_cli() or (match['windows'] and not windows_guard_is_false()):
                return None
            if match['function'] and match['function'].lower() not in fixture_functions():
                return None
            if match['constant'] or match['extension']:
                query = 'echo (int) defined($argv[1]);' if match['constant'] else 'echo (int) extension_loaded($argv[1]);'
                if run([PHP, *FLAGS, '-r', query, '--', match['constant'] or match['extension']], b'') != (0, b'0', b''):
                    return None
            if match['method']:
                query = 'echo (int) method_exists($argv[1], $argv[2]);'
                if run([PHP, *FLAGS, '-r', query, '--', match['owner'], match['method']], b'') != (0, b'1', b''):
                    return None
            if match['minimum']:
                query = 'echo (int) version_compare(PHP_VERSION, $argv[1], ">=");'
                if run([PHP, *FLAGS, '-r', query, '--', match['minimum']], b'') != (0, b'1', b''):
                    return None
            if match['utf8'] or match['unicode']:
                regex_guard = bool(match['unicode'])
            # Both processes receive ENV instead of the host environment.
            if match['preload'] and ENV.get('SKIP_PRELOAD') not in (None, '', '0'):
                return None
        if kind == b'INI':
            settings = data[header.end():sections[index+1].start()]
            directives = set()
            for line in settings.splitlines():
                # run-tests.php splits even comment-looking lines containing '='.
                if not line.strip() or (line.lstrip().startswith((b'#', b';')) and b'=' not in line):
                    continue
                name, sep, value = line.partition(b'=')
                name, value = name.strip(), value.strip()
                if not sep or name in directives:
                    return None
                directives.add(name)
                if name == b'zend.assertions' and value in (b'0', b'-1'):
                    options[name] = int(value)
                elif name == b'memory_limit' and re.fullmatch(rb'[1-9][0-9]{0,2}M', value) and 8 <= int(value[:-1]) <= 128:
                    # Never raise the pinned CLI's 128M ceiling or disable it.
                    options[name] = value.decode('ascii')
                elif name == b'zend_test.quantity_value' and re.fullmatch(rb'[+-]?[0-9][a-zA-Z0-9]{0,63}', value):
                    options[name] = value.decode('ascii')
                elif name == b'display_errors' and value == b'1':
                    options[name] = 1
                elif name == b'assert.exception' and value == fixture_defaults()[name]:
                    continue
                elif name in (b'assert.active', b'assert.warning', b'assert.exception', b'assert.bail') and value in (b'0', b'1'):
                    options[name] = int(value)
                elif name == b'assert.callback' and (not value or re.fullmatch(rb'[a-zA-Z_]\w{0,63}', value)):
                    options[name] = value.decode('ascii')
                elif name == b'error_log' and not value:
                    # Only the CLI's empty destination. Never accept a log file.
                    options[name] = ''
                elif name == b'include_path' and value == b'.':
                    options[name] = '.'
                elif name == b'include_path' and value == b'{PWD}' and (path, b'auto_prepend_file') in EXTERNAL_SECTIONS:
                    # The oracle already restricts include_path to the private fixture directory.
                    continue
                elif name == b'auto_prepend_file':
                    helper = external_section(path, name, value.removeprefix(b'{PWD}/'))
                    if helper is None:
                        return None
                    options[name] = (EXTERNAL_SECTIONS[path, name][0], helper)
                elif name == b'zend_test.replace_zend_execute_ex' and value == b'1':
                    options[name] = 1
                elif name == b'opcache.jit' and value == b'disable':
                    options[name] = 'disable'
                elif name in (b'opcache.enable_cli', b'opcache.enable') and value == b'1':
                    # PHP runs with the requested setting. Kin exposes it as startup data only.
                    options[name] = 1
                elif name == b'opcache.optimization_level' and value in (b'0', b'-1', b'0x7FFEBFFF & ~0x400'):
                    # Keep the literal mask for PHP's INI parser. Do not evaluate fixture expressions.
                    options[name] = value.decode('ascii')
                elif re.fullmatch(rb'INI(?::[A-Z]{1,24}){1,4}', name) and re.fullmatch(rb'[a-z_]{1,64}', value) and b'_' in value:
                    # Unregistered colon-separated keys, literal data only.
                    options[name] = value.decode('ascii')
                elif name == b'opcache.jit_hot_func' and re.fullmatch(rb'0|[1-9][0-9]{0,2}', value) and int(value) <= 255:
                    options[name] = int(value)
                elif array := re.fullmatch(rb'([a-z][a-z0-9]{0,31})\[([a-z0-9]{1,32})\]', name):
                    # Array entries are data only. Do not allow module loading,
                    # startup flags, INI expressions or environment expansion.
                    if (array[1] == b'extension' or array[1] in registered_directives()
                            or len(directives) > 32 or not re.fullmatch(rb'[a-z0-9]{1,64}', value)
                            or set((*array.groups(), value)) & {b'true', b'false', b'yes', b'no', b'on', b'off', b'none', b'null'}):
                        return None
                    options[name] = value.decode('ascii')
                elif name == b'disable_classes':
                    # PHP 8.5 removed this directive. A nonzero integer (or
                    # an INI boolean such as On) would abort startup.
                    if len(value) > 512 or not re.fullmatch(rb'[A-Za-z_][A-Za-z0-9_]*(?:,[A-Za-z_][A-Za-z0-9_]*)*', value):
                        return None
                    if value.lower() in (b'on', b'off', b'yes', b'no', b'true', b'false', b'none', b'null'):
                        return None
                    options[name] = value.decode('ascii')
                elif name == b'filter.default' and value == b'unsafe_raw':
                    # The filter extension's unchanged startup default.
                    options[name] = value.decode('ascii')
                elif (name, value) in ((b'session.use_cookies', b'0'), (b'session.serialize_handler', b'php'),
                                       (b'session.save_handler', b'files')):
                    # No session module is loaded on the pinned CLI.
                    options[name] = value.decode('ascii')
                elif name == b'disable_functions':
                    if len(value) > 512 or not re.fullmatch(rb'[a-z_][a-z0-9_]*(?:,[a-z_][a-z0-9_]*)*', value):
                        return None
                    if not set(value.split(b',')) <= fixture_functions():
                        return None
                    options[name] = value.decode('ascii')
                elif name == b'register_argc_argv' and value in (b'On', b'1', b'0'):
                    options[name] = int(value != b'0')
                elif name == b'variables_order' and re.fullmatch(rb'(?i)[egpcs]{1,5}|"[egpcs]{1,5}"', value):
                    options[name] = value.strip(b'"').decode('ascii')
                elif name == b'internal_encoding' and value.lower() in (b'utf-8', b'iso-8859-1', b'big5', b'euc-jp', b'sjis', b'shift_jis'):
                    options[name] = value.decode('ascii')
                elif name == b'zend.script_encoding' and value in (b'ISO-8859-1', b'Shift_JIS', b'pass'):
                    options[name] = value.decode('ascii')
                elif name == b'mbstring.encoding_translation' and value == b'On':
                    options[name] = 1
                elif name == b'default_charset' and value.lower() in (
                    b'utf-8', b'iso-8859-1', b'iso-8859-15', b'cp1252', b'windows-1252',
                    b'iso-8859-5', b'cp1251', b'windows-1251', b'cp866', b'koi8-r', b'macroman',
                    b'euc-jp', b'sjis', b'shift_jis', b'big5', b'big5-hkscs', b'gb2312',
                ):
                    options[name] = value.decode('ascii')
                elif name in (b'highlight.string', b'highlight.comment', b'highlight.keyword', b'highlight.default', b'highlight.html'):
                    if not re.fullmatch(rb'#[0-9a-fA-F]{6}', value):
                        return None
                    options[name] = value.decode('ascii')
                elif name == b'pcre.jit' and value == b'0':
                    options[name] = 0  # Kin always uses the interpreter.
                elif name in (b'pcre.backtrack_limit', b'pcre.recursion_limit'):
                    maximum = 1000000 if name == b'pcre.backtrack_limit' else 100000
                    if not re.fullmatch(rb'0|[1-9][0-9]{0,6}', value) or int(value) > maximum:
                        return None
                    options[name] = int(value)
                elif name in (b'precision', b'serialize_precision') and value != fixture_defaults()[name]:
                    if not re.fullmatch(rb'-1|0|[1-9][0-9]{0,3}', value) or int(value) > 1075:
                        return None
                    options[name] = int(value)
                elif name == b'arg_separator.input' and re.fullmatch(rb'"[&;/]{1,16}"', value):
                    options[name] = value[1:-1].decode('ascii')
                elif name == b'error_reporting':
                    # PHP 8.5 excludes E_STRICT from E_ALL. Never evaluate fixture expressions.
                    value = {b'E_ALL': b'30719', b'E_ALL ^ E_WARNING': b'30717',
                             b'E_ALL&~E_NOTICE': b'30711'}.get(value, value)
                    if not re.fullmatch(rb'-1|0|[1-9][0-9]{0,4}', value):
                        return None
                    reporting = int(value)
                    if reporting > 32767 or reporting & 341 not in (0, 341):
                        return None
                    options[name] = reporting
                elif name == b'zend.exception_string_param_max_len':
                    if not re.fullmatch(rb'0|[1-9][0-9]{0,6}', value) or int(value) > 1000000:
                        return None
                    options[name] = int(value)
                elif name == b'zend.exception_ignore_args':
                    if value.lower() not in (b'0', b'1', b'on', b'off'):
                        return None
                    options[name] = int(value.lower() in (b'1', b'on'))
                elif name in (b'fatal_error_backtraces', b'ignore_repeated_errors', b'ignore_repeated_source', b'short_open_tag', b'zend.enable_gc', b'zend.multibyte'):
                    # Off and 0 both disable the option but ini_get distinguishes them.
                    if value.lower() not in (b'0', b'1', b'on', b'off'):
                        return None
                    options[name] = 'off' if value.lower() == b'off' else int(value != b'0')
                elif fixture_defaults().get(name) != value:
                    return None
            if b'include_path' in directives and b'include_path' not in options and b'auto_prepend_file' not in options:
                return None
    if any(name.startswith(b'zend_test.') for name in options) and b'ZEND_TEST' not in options:
        return None
    if b'MBSTRING' not in options and (b'zend.script_encoding' in options or b'mbstring.encoding_translation' in options
                                       or options.get(b'internal_encoding', 'utf-8').lower() != 'utf-8'):
        return None
    # A function guard queried the default CLI inventory, before INI overrides.
    if (b'disable_functions' in options or any(name.upper() in options for name in MODULES)) and b'SKIPIF' in seen:
        return None
    if regex_guard is not None:
        settings = tuple((k, v) for k, v in options.items() if k.startswith(b'pcre.'))
        if not regex_guard_is_false(regex_guard, settings):
            return None
    source, expected = sections[-2:]
    if not source[2] or not expected[2]:
        return None
    program = data[source.end():expected.start()]
    # run-tests.php removes only trailing line breaks from FILEEOF, before execution.
    if source[1] == b'FILEEOF':
        program = program.rstrip(b'\r\n')
    elif source[1] == b'FILE_EXTERNAL':
        program = external_section(path, source[1], program)
        if program is None:
            return None
    kind, output = expected[1], data[expected.end():]
    if kind.endswith(b'_EXTERNAL'):
        output = external_section(path, kind, output)
        if output is None:
            return None
        kind = kind.removesuffix(b'_EXTERNAL')
    return kind, program, output, options or None


def fixture_parts(path, expectation=b'EXPECT'):
    fixture = read_fixture(path)
    if fixture and fixture[0] == expectation and fixture[3] is None:
        return fixture[1:3]


PHP = os.getenv('PHP', '.tools/php-8.5.7/sapi/cli/php')
ENV = {'LC_ALL': 'C', 'TZ': 'UTC'}
FLAGS = ['-n', '-d', 'log_errors=0', '-d', 'error_reporting=-1', '-d', 'opcache.enable_cli=0']
HEADER = '''<?php function emit($x){
    $tag = match(gettype($x)) {
        'integer'=>'i', 'string'=>'s', 'double'=>'d', 'boolean'=>'b', 'NULL'=>'n'
    };
    $data = match($tag) {'d'=>pack('E',$x), 'b'=>(string)(int)$x, default=>(string)$x};
    echo $tag, strlen($data), ':', $data;
}'''.replace('\n', ' ')


def literal(token):
    if token.startswith('s'):
        return f"hex2bin('{token[1:]}')"
    if token.startswith(('i', 'd')):
        return token[1:]
    return {'t': 'true', 'f': 'false', 'n': 'null', '+': ''}[token]


def path(text):
    name, *keys = text.split('/')
    return '$' + name + ''.join(f'[{literal(k)}]' for k in keys)


def translate(line, source_mode=False):
    op, dst, *args = line.split()
    x = path(dst)
    if source_mode and op in ('keys', 'show'):
        return f'var_dump(array_keys({x}));' if op == 'keys' else f'var_dump({x});'
    if op == 'set':
        return f'{x} = {literal(args[0])};'
    y = path(args[0]) if args else ''
    return {
        'array': f'{x} = [];', 'copy': f'{x} = {y};', 'ref': f'{x} =& {y};',
        'unset': f'unset({x});', 'show': f'emit({x});',
        'keys': f'foreach (array_keys({x}) as $key) emit($key); echo ";";',
        'refs': f'foreach ({x} as &{y}) {{}}', 'values': f'foreach ({x} as {y}) {{}}',
        'local': 'function &frame() {', 'return': f'return {y}; }} {x} = frame();',
    }[op]


def run(cmd, data, *, env=ENV, cwd=None):
    try:
        p = subprocess.run(cmd, input=data, capture_output=True, env=env, cwd=cwd, timeout=2)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        return None, e.stdout or b'', e.stderr or b''


def compare(expected, actual):
    if expected[0] != 0:
        return 'oracle-error'
    if actual[0] is None:
        return 'timeout'
    if actual[0] < 0 or actual[0] == 101:
        return 'crash'
    return 'pass' if expected == actual else 'mismatch'


def controls():
    good = (0, b'\xff', b'warning line 2\n')
    for bad in [(0, b'\xfe', good[2]), (0, b'\xff\n', good[2]),
                (0, good[1] + good[2], b''), (0, good[1], b'warning line 3\n'),
                (1, *good[1:])]:
        if compare(good, bad) != 'mismatch':
            raise RuntimeError('Comparator accepted a negative control')


def check(name, ops, mode, explain=False, source_mode=False):
    statements = [translate(op, source_mode) for op in ops]
    source = ('\n'.join(['<?php' if source_mode else HEADER, *statements]) + '\n').encode()
    stream = source if source_mode else ('\n'.join([mode, *ops]) + '\n').encode()
    candidate = ['./php_blood']
    if source_mode:
        candidate.append('--php')
        if mode == 'inline':
            candidate.append('--inline')
    cmd = [PHP, *FLAGS, '-d', 'display_errors=' + ('1' if mode == 'inline' else 'stderr')]
    oracle = run(cmd, source)
    actual = run(candidate, stream)
    if explain:
        print(f'{name} ({mode})  instruction             PHP')
        for line, op in enumerate(ops, 2):
            print(f'{line:3}  {op:<30} {statements[line-2]}')
        print('        status, stdout, stderr')
        print('PHP    ', oracle)
        print('Blood  ', actual)
    status = compare(oracle, actual)
    if oracle != run(cmd, source):
        status = 'unstable-oracle'
    if status != 'pass':
        folder = Path('results', 'source' if source_mode else 'runtime', name, mode)
        folder.mkdir(parents=True, exist_ok=True)
        for field, left, right in zip(('stdout', 'stderr'), oracle[1:], actual[1:]):
            if left != right:
                offset = next((i for i, (a, b) in enumerate(zip(left, right)) if a != b),
                              min(len(left), len(right)))
                (folder / f'{field}.offset').write_text(str(offset))
        (folder / 'case.php').write_bytes(source)
        (folder / 'instructions').write_bytes(stream)
        for side, (code, stdout, stderr) in [('php', oracle), ('blood', actual)]:
            (folder / f'{side}.status').write_text(str(code))
            (folder / f'{side}.stdout').write_bytes(stdout)
            (folder / f'{side}.stderr').write_bytes(stderr)
        print(name, mode, status, repr(oracle)[:180], repr(actual)[:180], flush=True)
    return status, bool(oracle[2])


def corpus():
    for fn, size, digest in [
        (cases.curated, 100, '7bbf13bf43b7012e2378b4b1d9985170c5632708e221a131b84c3aec9152b82b'),
        (cases.generated, 10000, '18271e4bcc17fa82f1ffd93ddc37a998be271c308e42a96f4f62c6d59ae07e5f'),
    ]:
        manifest = dict(fn())
        if len(set(map(tuple, manifest.values()))) != size or hashlib.sha256(
                json.dumps(manifest, sort_keys=True).encode()).hexdigest() != digest:
            raise RuntimeError(f'{fn.__name__} manifest drift')
        for name, ops in manifest.items():
            group = 'curated' if '-' not in name else ('holdout' if int(name[-4:]) >= 2000 else 'dev')
            yield group, name, ops


def environment():
    blood = os.getenv('BLOOD', '.tools/blood')
    pins = {name: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for name, path in [('php', PHP), ('blood', blood), ('candidate', 'php_blood')]}
    if pins['blood'] != '64eca06fd298496edcc7b99600f6f7dbee20939b64cfa46b2c255155e76c573d':
        raise SystemExit('Requires the pinned Blood 0.0.19 Linux x86-64 compiler')
    php_info = subprocess.check_output([PHP, *FLAGS, '-d', 'display_errors=stderr', '-r',
        'echo json_encode([get_loaded_extensions(),ini_get_all(null,false)],JSON_THROW_ON_ERROR);'], env=ENV)
    return dict(pins=pins, php=json.loads(php_info), flags=FLAGS, env=ENV,
                host=platform.machine(), python=platform.python_version())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('selection', nargs='?', default='curated', help='curated, dev, holdout, all or one ID')
    parser.add_argument('--php', action='store_true', help='send the same PHP source to both processes')
    args = parser.parse_args()
    selection = args.selection
    controls()
    if not pinned_cli():
        raise SystemExit('Requires 64-bit PHP 8.5.7 CLI')
    metadata = environment()
    results = {}
    for group, name, ops in corpus():
        if selection not in ('all', group, name):
            continue
        status, diagnostics = check(name, ops, 'stderr', selection == name, args.php)
        if status == 'pass' and diagnostics:
            status, _ = check(name, ops, 'inline', selection == name, args.php)
        results[name] = status
    if not results:
        raise SystemExit('Unknown selection')
    if metadata != environment():
        raise SystemExit('Toolchain or configuration changed during the run')
    if args.php:
        selection = 'source-' + selection
    Path('results').mkdir(exist_ok=True)
    Path('results', selection + '.environment.json').write_text(json.dumps(metadata, indent=2))
    Path('results', selection + '.json').write_text(json.dumps(results, indent=2))
    print(selection, len(results), dict(Counter(results.values())))
    return int(any(s != 'pass' for s in results.values()))


if __name__ == '__main__':
    raise SystemExit(main())
