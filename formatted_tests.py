"""Check EXPECTF and EXPECTREGEX without applying wildcards to Kin's output."""

import argparse
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from harness import ENV, FILTER_ERRORS, FILTER_ERRORS_SHA, FLAGS, MODULES, PHP, read_fixture, run

ROOT = Path('.tools/php-8.5.7/Zend/tests')
MISSING_UNITS = {
    ROOT.parents[1] / 'ext/standard/tests/dir/opendir_error2.phpt': 'idonotexist',
    ROOT / 'require_once_warning_to_exception.phpt': 'does-not-exist.php',
    ROOT / 'exceptions/exception_during_include_stat.phpt': 'doesnt_exist.php',
    ROOT / 'include_stat_is_quiet.phpt': 'doesnt_exist.php',
    ROOT / 'bug60909_1.phpt': 'notfound.php',
}
MATH_FUNCTIONS = 'sin cos tan asin acos atan log10 deg2rad rad2deg sinh cosh tanh asinh acosh atanh'.split()
COMPANIONS = {
    FILTER_ERRORS: FILTER_ERRORS_SHA,
    ROOT / 'name_collision/delayed_early_binding_redeclaration-1.inc': '08d0f08a1ce2b90059c4b639fd54ae5d71dd0427acd0de610aed86d8c34ad853',
    ROOT / 'name_collision/delayed_early_binding_redeclaration-2.inc': '08d0f08a1ce2b90059c4b639fd54ae5d71dd0427acd0de610aed86d8c34ad853',
    ROOT / 'bug39542/bug39542.inc': '52f2585deb170949d48ee4f66e3867bfc36a1ac7a24d2d8af91b7d963dd1db79',
    ROOT / 'bug74603.ini': '409a45f20bceeb5cc12f9d32462071d1e78afe46d560196022065338d796709a',
    ROOT / 'dim_assign_001.txt': '5b2d1e3e93b7342c999aaa368454f623e7d7f43ff218a89b825dd33b26f3d2ea',
    ROOT.parents[1] / 'ext/json/tests/json_validate_requires.inc': '192a9f16af196bff96c8e196665d227562fc29e0b16d15b63f37cac069df4114',
    ROOT / 'globals.inc': 'bf6c6b4708b0cebad0c35dcbb9faacd6d0ae18a1b2e625bfbdbbe30dabe4769f',
    ROOT / 'property_hooks/set_value_parameter_type_variance_004.inc': '3fc57ed74a5f3bb72185f9a61417975901119db37eeec4d8ec428db35dfcc076',
    ROOT / 'offsets/test_offset_helpers.inc': '34f49d2602d8f797044ffdb96e60d6f634b08849b3e1b5826f7a58a08316cd3d',
    ROOT / 'closures/closure_from_callable.inc': 'a737138ce93c63616ffd5f6076e0e666054e4797d06b194bb5782731864f6e3d',
    ROOT / 'closures/closure_const_expr/attributes_autoload.inc': '5855b68fb4dcee4aa871b6dd228db9c488ffe81d1e6559dc14bb7f0f43350ac1',
    ROOT / 'coalesce/gh11108_shutdown.inc': 'b36121e39ddc7a5801ebffd2e1e0153949816584c99ddfd8ad60cb16d724f487',
    ROOT / 'coalesce/gh11108_test.inc': 'f04d03f07c0737f99008a06e7341a6d841aef22c8d50d2a0b635dc3b50a1dadd',
    ROOT / 'attributes/030_strict_types.inc': 'e290fa4e9947017287f26772e99ca0147369690b3b50a2944a1a43c90cc6d548',
    ROOT / 'constants/gh18850.inc': '205351a16ca7031f1f614453158b8aabfa2129c1633dbfc33de967fa0fba7339',
    ROOT / 'constants/halt_compiler/bug54804.inc': 'f4e5482937c225de36cbd2477c413c17f2e9372c49ac36dd9c45780b5662555b',
    ROOT / 'first_class_callable/first_class_callable_015_strict.inc': 'cb52583312d1e2159b1eaa1633aed8cfa9cef5d9d8969c2c161cdd3a9eee8593',
    ROOT / 'first_class_callable/first_class_callable_015_weak.inc': 'c020686d4fc4d04f5c503cb76418ed4f485450bdf29713eaf3a180f7b92e09ee',
    ROOT / 'unset/unset.inc': '14cbc73cdc4ba4f0044aabfdddc9bb92dcd5794812a815f47e7dab90733b8676',
    ROOT / 'autoload/bug46665_autoload.inc': 'ceed9846b1fde3bfc7650c39d9b52d915350e0271f40371d1f333178c5553b27',
    ROOT / 'bug67436/a.inc': 'd7e92809ac4486e0cdb24b2bb0339bf37ca716270a9dc100b339d507e2e667a7',
    ROOT / 'bug67436/b.inc': '020a4ae86a701c788abb2672fca936df21200d6e53a58ab0aca653d38d3fa3a5',
    ROOT / 'bug67436/c.inc': 'c0d06456482894fa19ed6769502948df472f4517a6d6cff670fde54f44229461',
    ROOT / 'use_no_file_conflict_1.inc': 'ffac84962289610940c383486a6319d1e72d88344aac20c5f351e851b8686790',
    ROOT / 'use_no_file_conflict_2.inc': '117fea4b4198eb192547e25593f757d04dd4e1676e3fb1d0d996890fa36230a5',
    ROOT / 'namespaces/ns_067.inc': '65fd8949d6df44343773016a6d933d29f86464ba9d8490814319b9d78f041615',
    ROOT / 'namespaces/ns_069.inc': 'a3c0f9ba24959a1d446964863bc8a38a21feb58fc0ed40bbd1f05ca8e83b8bd3',
    ROOT / 'early_binding_unreachable.inc': 'a3f70498b0349c42763cd600c6235a7a6b91d02576b4bc1e511bc0f99f02b71a',
    ROOT / 'no_early_binding_if_already_declared.inc': '053e2f6e92f34af18848eb6287334ab08ed220b2cb9ebb9ad0a13f3baa62d4a4',
    ROOT / 'try/exceptions.inc': '5c5332f21cea299dc1abfa3fbcd2f3d39c9fe04bdce25de22661e7a86f06251c',
    ROOT / 'return_types/classes.php.inc': 'eeca4803e9767c27b430ddda8bcf7672516e095afc908e84d8276a5c2b4b3b2a',
    ROOT / 'anon/bug77652.inc': 'a84ed18381cd4e7537c8038749935409be3bacc2ca7cfcf8a17867f0bccd009d',
    ROOT / 'constexpr/constant_expressions_exceptions.inc': 'b4471d4f130a2ec400090bfc916ae22d9ca313cef9ec99edbc493eca683b790e',
    **{ROOT / f'constants/fixtures/folder{i}/fixture.inc':
       '8830451c346ca602674576fa03caa96789ec35c750d07ff190b743e69fcdb2f4' for i in range(1, 5)},
    **{ROOT / f'constants/fixtures/folder{i}/subfolder{j}/fixture.inc':
       '593748ca4ab7cd9f82cd42cc32852b0c2b5ffd3439ef70c1bcca6e44839885b1'
       for i in range(1, 5) for j in range(1, 5)},
    ROOT / 'use_const/includes/global_baz.inc': 'cda4e5d9cbe141493f62cf81620078eb7499c2521e65e6166aededff931f459c',
    ROOT / 'use_const/includes/foo_php_version.inc': 'b0f6f93f5f56004431fe61bb7c3f47545b92217f535a96973a326a9c28260b66',
    ROOT / 'use_const/includes/global_bar.inc': 'c4485a5b4a8a55a36e29838d8076cf95ffc84cd3ded2fa8f608f0f532174000f',
    ROOT / 'use_const/includes/foo_bar.inc': '747de70df79c094d89b6dce5d8e76315823fc9c8dae0c995932cea21858d7548',
    ROOT / 'use_function/includes/foo_strlen.inc': '34e75bdf645fa587849153a09dfc20ce3ba345e278a6210cc01f0b42108d8a01',
    ROOT / 'use_function/includes/global_bar.inc': '912a01bb6c4e3313d0d16c160e3efdcf5e42e971d298bf97b07f16caf99bfb67',
    ROOT / 'use_function/includes/global_baz.inc': 'b45ad90f4f831c4758f72f5b96caf16a30ff8b84219580521a39375cc7949a71',
    ROOT / 'use_function/includes/foo_bar.inc': '72a34cf8a11cef145458ff182eac150e8321bc9813537cff4baf84ac15ccfa57',
    ROOT / 'traits/bug81192_trait.inc': 'c809f2aac48c592b1ea7660a14bc606baba5b98099e77b213548d49a3dab0618',
    ROOT / 'traits/bug74922b.inc': 'a9e3d09d99ce578b8152c3d6fa51cca36604f4f271188b531df50da359dcc682',
    ROOT.parents[1] / 'ext/standard/tests/url/urls.inc': '07df82a201429af848c05735e9346a1a7cf1e58377d4f1fec57c52c80e6fb1ee',
    ROOT.parents[1] / 'ext/standard/tests/strings/bug71806.data': 'b6797cf66295b11864d654609a4bf0ae59e12d85bb6d59187bfeb0d2ba728bb5',
    ROOT.parents[1] / 'ext/standard/tests/general_functions/parse_ini_booleans.data': '503be9a247c9f8344a0553ff5aad30fde917fd47daa3b23c9c8880bbc18166f9',
    ROOT.parents[1] / 'ext/standard/tests/general_functions/parse_ini_basic.data': '7f889b25d19f68654de1645ac6a15e7f3ff0550034428e96323ab07552d5fa61',
    ROOT.parents[1] / 'ext/standard/tests/array/compare_function.inc': '5b529c077a165fa1d076782aa45f3885502580f96508be5354eaff0af5763797',
    ROOT.parents[1] / 'ext/standard/tests/math/allowed_rounding_error.inc': '09ce18ba2134e1ab6d2489695dea462fbdb3cb02366af95db40d72ac4f225a4e',
    ROOT.parents[1] / 'tests/lang/015.inc': '55ea543e0f584c719727fab676797601fa1ca5a8ec791ccd19b4710f3fbe116d',
    ROOT.parents[1] / 'tests/lang/016.inc': 'a2b3040a39092dedb2fa3d9325718a2ced4f0c491b244a3551eebd64d5f8d002',
    ROOT.parents[1] / 'tests/lang/inc.inc': '6f3df4b440a8cbe108df6d5ca79283f23d7a1fb44440da153566ee3fbe1a4787',
    ROOT.parents[1] / 'tests/lang/include_files/function.inc': '3c3c69b088c559b2bc01aac51e228da81a4d67a7e24521c0a68fa309cf273e42',
    ROOT.parents[1] / 'tests/lang/include_files/eval.inc': 'd1d70d7856c13bbf1e5d41a4151fe305e14de8a81c0f548e9ebf74c5b1ea8e0d',
    ROOT.parents[1] / 'tests/lang/include_files/echo.inc': '6f3df4b440a8cbe108df6d5ca79283f23d7a1fb44440da153566ee3fbe1a4787',
    ROOT.parents[1] / 'tests/lang/inc_throw.inc': 'a53bd2cc9bb57347f0d0d4966da13baf43b69bbc23cb6a7bdde725c4aa5b8781',
    ROOT / 'namespaces/ns_022.inc': '836295ae507426bf23e158f551b58992288d3a909b85692fd139bbd2428807b8',
    ROOT / 'namespaces/ns_027.inc': 'eb34d5df792f97b958f70a947c0a2f783b280bed0079eb9daaaad7dee2c7969f',
    ROOT / 'namespaces/ns_028.inc': '5212c0c2abf14e2c1666f1b6ae701fa9bb6a67ea7e9012a8b3f0564467c3674b',
    ROOT / 'namespaces/ns_065.inc': '961ceec78cb3af988e211851333bff6af61c6030e94b4c79317964c13fabcbf3',
    ROOT / 'class_alias/bug76451.inc': '0ff2c9669f468d8276b6b77c8944f673228caee49436cb185395e485ba70b9a9',
    ROOT / 'class_alias/bug76451_2.inc': '104f3c314b19d6ea2f125b6c70839bf4a5ec99e355861f73c984970878dcbd9d',
    ROOT / 'get_included_files_basic.inc': 'be6beba0385cb45cdb278f67d6ba8b9e982b6a78196533c32b9310071426a9ce',
    ROOT / 'line_numbers/gh16509.inc': 'a1eba50ad6fe3605e3681e551e8c0ef5aa58b07ebb0eb83e63325946fb9a096b',
    ROOT / 'list/list_keyed_evaluation_order.inc': '02e47044cb0933e7878dc6563b28ca1b8653e26d3ab9899ab282b3a372d790f2',
    ROOT / 'type_declarations/strict_call_weak_2.inc': '024749bfaf52938b3c62c16b0e4446746cd711053ca0a42f877c3347d7046264',
    ROOT / 'type_declarations/strict_call_weak_explicit_2.inc': 'c0d79d2cc4c9c2ca21a90608ca9cd3404211d5e30eef758851137e22af09d6a7',
    ROOT / 'type_declarations/weak_call_strict_2.inc': 'ed959faaf894be42bd402013dc9800ad858ca94911e1b062e3714a659d892754',
    ROOT / 'type_declarations/strict_include_explicit_weak_2.inc': 'c6471b8cb3e5c5ec0d1e3bea2c55a4f92e791aa16af250d9c54c7531cfc8bb0f',
    ROOT / 'type_declarations/strict_include_weak_2.inc': '3b9ef6d805a2b7d9498ba6e0f4660b8e00894b95efdb112711245aea23e5857f',
    ROOT / 'type_declarations/weak_include_strict_2.inc': 'e1dca1f14eb14a48015548f28f65d47e2cab43b869d17e27c20a97d46b544a76',
    ROOT / 'heredoc_nowdoc/nowdoc.inc': '6d15494da1a64984349e7b65a05402e9a67c02a7c1fbccf9a21739b658989c55',
    ROOT / 'constexpr/gh7771_1_definition.inc': '9fd7d8cdafdccaaa5ed4ee5d9d122cf0d03020486513b7b08a75f1426a60bb8d',
    ROOT / 'constexpr/gh7771_2_definition.inc': '4f4a0df0b9f8f617e201062a778ed04f7ce2a97b8396211243282bbbef62e983',
    ROOT / 'gh10232/constant_def.inc': '900611068471651b612d245d5726bd582fc8b819ef1f0e1692bff050c663101d',
    ROOT / 'gh10232/required.inc': 'b13a07aa74897c89f4fcc6a12104b5da8a784ef82f51d99e7a3d8619426a0fc0',
}


def matches_format(expected, output, kind=b'EXPECTF'):
    # Use the oracle's PCRE dialect. Neither pattern nor output is PHP code.
    data = str(len(expected)).encode() + b'\n' + expected + output
    result = run([PHP, *FLAGS, 'tests/phpt_match.php', kind], data)
    if result == (1, b'', b''):
        return False
    if result == (0, b'', b''):
        return True
    return None  # Invalid patterns cannot establish an expected failure.


def check(path):
    parts = read_fixture(path)
    if parts is None or parts[0] not in (b'EXPECTF', b'EXPECTREGEX'):
        return 'excluded'
    return check_fixture(path, parts)


def check_fixture(path, parts):
    kind, source, expected, options = parts
    prepend = (options or {}).get(b'auto_prepend_file')
    name = path.with_suffix('.php').name
    lists_files = b'get_included_files(' in source or b'get_required_files(' in source
    needs_filename = lists_files or name.encode() in expected or (kind == b'EXPECTF' and (b'%s.php' in expected or b'%d.php' in expected))
    # OPcache bypasses stdin and, by default, newly written files. Match run-tests.php.
    if (options or {}).get(b'opcache.enable_cli'):
        needs_filename = True
        options = {b'opcache.file_update_protection': 0, **options}
    needs_directory = b'__DIR__' in source and path.is_relative_to(ROOT.parents[1])
    readers = ('realpath', 'stream_resolve_include_path', 'fopen', 'file_get_contents', 'file', 'parse_ini_file', 'readfile',
               'filesize', 'filetype', 'file_exists', 'is_file', 'is_dir', 'is_link', 'is_readable',
               'show_source', 'highlight_file', 'php_strip_whitespace', 'dir', 'opendir', 'scandir')
    needs_filename |= b'basename(__FILE__)' in source
    reads_source = b'__FILE__' in source and (re.search(rb'\b(?:' + '|'.join(readers).encode() + rb')\s*\(', source, re.I)
        or re.search(rb'''\b(?:include|require)(?:_once)?\s*\(?\s*(?:['"]php://filter/[^'"]*/resource=['"]\s*\.\s*)?__FILE__\b''', source, re.I))
    units = [prepend] if prepend else []
    for helper, digest in COMPANIONS.items():
        if not helper.is_relative_to(path.parent):
            continue
        relative = helper.relative_to(path.parent).as_posix()
        if prepend and relative == prepend[0]:
            continue
        sibling = any(Path(name).parent == Path(relative).parent and
                      b"require_once '" + helper.name.encode() + b"';" in data for name, data in units)
        if helper.parent == path.with_suffix('') and helper.suffix == '.inc' and b'spl_autoload_register(' in source:
            sibling = True
        if helper.parent == path.parent and helper.suffix == '.inc' and re.search(
                rb'\b(?:require|include)(?:_once)?\s+__DIR__\s*\.\s*"/\{\$\w+\}\.inc";', source):
            sibling = True
        if not sibling and relative.encode() not in source:
            continue
        expressions = [f'{q}{relative}{q}' for q in ('"', "'")]
        expressions.extend(f'__DIR__ . DIRECTORY_SEPARATOR . {q}{relative}{q}' for q in ('"', "'"))
        expressions.extend(f'__DIR__{dot}{q}/{relative}{q}' for dot in ('.', ' .', '. ', ' . ') for q in ('"', "'"))
        directives = (f'{op}{argument};' for op in ('require', 'include', 'require_once', 'include_once')
                      for expr in expressions for argument in (f' {expr}', f'({expr})'))
        via_directory = re.search(rb'(\$[A-Za-z_]\w*)\s*=\s*__DIR__;\s*(?:require|include)(?:_once)?\(\1\s*\.\s*([\x22\x27])/'
                                  + re.escape(relative.encode()) + rb'\2\);', source)
        paths = [expr for expr in expressions if expr.startswith('__DIR__')]
        assigned = re.findall(rb'(\$[A-Za-z_]\w*)\s*=\s*__DIR__\s*\.\s*([\x22\x27])/'
                              + re.escape(relative.encode()) + rb'\2;', source)
        paths.extend(var.decode() for var, _ in assigned)
        reads_helper = any(f'{op}({expr})'.encode() in source or f'{op}({expr},'.encode() in source
                           for expr in paths for op in readers)
        if sibling or via_directory or reads_helper or any(d.encode() in source for d in directives):
            data = helper.read_bytes()
            if sha256(data).hexdigest() != digest:
                return 'excluded'
            units.append((relative, data))
    missing = MISSING_UNITS.get(path)
    if not (needs_filename or reads_source or needs_directory or units or missing):
        return check_output(*parts)
    # Preserve the archive-relative directory for __DIR__ without writing into
    # the archive. Use PHP's canonical filename on both sides.
    with TemporaryDirectory(dir='.tools') as directory:
        folder = Path(directory).resolve()
        if needs_directory:
            folder = folder / path.parent.resolve().relative_to(ROOT.parents[1].resolve())
            folder.mkdir(parents=True)
        script = folder / name
        script.write_bytes(source)
        for relative, data in units:
            target = folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return check_output(kind, source, expected, options, script=script, units=units, missing=missing)


def check_output(kind, source, expected, options=None, *, script=None, units=(), missing=None):
    # run-tests.php sets E_ALL. Unlike -1, this is observable as 30719 on 8.5.
    options = {b'error_reporting': 30719, **(options or {})}
    # The explicit inline setting is already applied for EXPECT validation.
    # Keep the additional stderr comparison, without passing duplicate -d flags.
    options.pop(b'display_errors', None)
    xfail = options.pop(b'XFAIL', False)
    modules = [name for name in MODULES if options.pop(name.upper(), False)]
    arguments = options.pop(b'ARGS', [])
    environment = options.pop(b'ENV', {})
    prepend = options.pop(b'auto_prepend_file', None)
    if prepend and (not script or not units or units[0] != prepend):
        return 'excluded'

    def oracle(*settings):
        cmd = [PHP, *FLAGS]
        for name in modules:
            cmd.extend(['-d', f'extension={MODULES[name].resolve()}'])
        if missing:
            # Search only the empty fixture directory, never the checkout.
            cmd[0] = Path(PHP).resolve()
            cmd.extend(['-d', 'include_path=.:'])
        if units:
            cmd.extend(['-d', f'include_path={script.parent}'])
        if prepend:
            cmd.extend(['-d', f'auto_prepend_file={script.parent / prepend[0]}'])
        for name, value in options.items():
            if name == b'arg_separator.input':
                value = f'"{value}"'
            cmd.extend(['-d', f'{name.decode()}={value}'])
        cmd.extend(settings)
        if script:
            return run([*cmd, script, *arguments], b'', env=ENV | environment, cwd=script.parent if missing else None)
        return run([*cmd, '--', *arguments] if arguments else cmd, source, env=ENV | environment)

    if kind not in (b'EXPECT', b'EXPECTF', b'EXPECTREGEX'):
        return 'excluded'
    defaults = [] if b'fatal_error_backtraces' in options else ['-d', 'fatal_error_backtraces=Off']
    status, output, errors = oracle('-d', 'display_errors=1', *defaults)
    if status not in (0, 255) or errors:
        return 'disputed'
    matches = matches_format(expected, output, kind)
    if matches is None or (not matches and not xfail):
        return 'disputed'
    if matches and xfail:
        return 'xpass'
    # Check both modes before attributing a failure to Kin. A random value
    # can repeat in the first pair even when the second pair differs.
    references = []
    for mode, args in [('stderr', []), ('1', ['--inline'])]:
        setting = 'display_errors=' + mode
        reference = oracle('-d', setting)
        if reference[0] != status or reference != oracle('-d', setting):
            return 'unstable'
        if status == 0 and mode == '1' and reference[1] != output:
            return 'unstable'
        references.append((args, reference))
    for args, reference in references:
        for name in modules:
            args.append('--' + name.decode().replace('_', '-'))
        if options[b'error_reporting'] != -1:
            args.extend(['--error-reporting', str(options[b'error_reporting'])])
        if b'zend.exception_string_param_max_len' in options:
            args.extend(['--trace-limit', str(options[b'zend.exception_string_param_max_len'])])
        if options.get(b'zend.exception_ignore_args'):
            args.append('--ignore-args')
        if b'zend.assertions' in options:
            args.extend(['--assertions', str(options[b'zend.assertions'])])
        if b'precision' in options:
            args.extend(['--precision', str(options[b'precision'])])
        if b'serialize_precision' in options:
            args.extend(['--serialize-precision', str(options[b'serialize_precision'])])
        if b'pcre.backtrack_limit' in options:
            args.extend(['--backtrack-limit', str(options[b'pcre.backtrack_limit'])])
        if b'pcre.recursion_limit' in options:
            args.extend(['--recursion-limit', str(options[b'pcre.recursion_limit'])])
        for name, flag in [(b'fatal_error_backtraces', '--fatal-backtraces'),
                           (b'ignore_repeated_errors', '--ignore-repeated-errors'),
                           (b'ignore_repeated_source', '--ignore-repeated-source'),
                           (b'short_open_tag', '--short-open-tag'),
                           (b'zend.enable_gc', '--enable-gc'),
                           (b'zend.multibyte', '--multibyte'),
                           (b'assert.active', '--assert-active'), (b'assert.bail', '--assert-bail'),
                           (b'assert.warning', '--assert-warning'), (b'assert.callback', '--assert-callback'),
                           (b'assert.exception', '--assert-exception')]:
            if name in options:
                args.extend([flag, str(options[name])])
        if b'arg_separator.input' in options:
            args.extend(['--input-separators', options[b'arg_separator.input']])
        if options.get(b'register_argc_argv'):
            args.append('--register-args')
        if b'variables_order' in options:
            args.extend(['--variables-order', options[b'variables_order']])
        if b'internal_encoding' in options:
            args.extend(['--internal-encoding', options[b'internal_encoding']])
        if b'default_charset' in options:
            args.extend(['--default-charset', options[b'default_charset']])
        if b'disable_functions' in options:
            args.extend(['--disable-functions', options[b'disable_functions']])
        if options.get(b'include_path') == '.':
            args.append('--include-current')
        for name, value in options.items():
            if name.startswith(b'highlight.'):
                args.extend(['--highlight', name.decode(), value])
        for name, value in options.items():
            if (name in (b'disable_classes', b'error_log', b'memory_limit', b'pcre.jit', b'zend.script_encoding', b'mbstring.encoding_translation')
                    or name.startswith((b'session.', b'INI:', b'zend_test.', b'opcache.')) or b'[' in name
                    or (name in (b'register_argc_argv', b'zend.exception_ignore_args') and not value)):
                args.extend(['--config-only', name.decode(), str(value)])
        for name, value in environment.items():
            args.extend(['--env', name, value])
        for unit in units:
            args.extend(['--prepend-unit' if unit == prepend else '--source-unit', *unit])
        if missing:
            args.extend(['--missing-unit', missing])
        if script:
            args.extend(['--source-name', script])
        if arguments:
            args.extend(['--', *arguments])
        actual = run(['./php_blood', '--php', *args], source)
        if actual[0] is None:
            return 'timeout'
        if actual[0] < 0 or actual[0] == 101:
            return 'crash'
        if actual[0] == 2:
            return 'unsupported'
        if actual != reference:
            return 'mismatch'
    return 'xfail' if xfail else 'pass'


def controls():
    source = b'<?php class C { function __construct(public callable $x = 8 / 2) {} }'
    expected = b'Fatal error: Cannot use int as default value for parameter $x of type callable in %s on line %d'
    if check_output(b'EXPECTF', source, expected) != 'pass':
        raise SystemExit('A folded parameter error must precede the promoted property error')
    source = b'<?php function unused(string $x = 8 / 0) {} echo "declared";'
    if check_output(b'EXPECT', source, b'declared') != 'pass':
        raise SystemExit('A throwing default must wait until the call')
    source = b'''<?php
        interface Narrow { function __construct(int $x); }
        interface Wide { function __construct(int|float $x); }
        interface Extra extends Narrow {}
        class ParentClass implements Narrow, Wide { function __construct(int|float $x) {} }
        class ChildClass extends ParentClass implements Extra { function __construct(float $x) {} }'''
    expected = b'Fatal error: Declaration of ChildClass::__construct(float $x) must be compatible with Wide::__construct(int|float $x) in %s on line %d'
    if check_output(b'EXPECTF', source, expected) != 'pass':
        raise SystemExit('The inherited constructor prototype must fail before a new interface')
    startup = b'<?php $v=7; var_dump(ini_get("auto_prepend_file")===__FILE__, function_exists("later"), debug_backtrace()); return;'
    program = b'<?php declare(strict_types=1); later($v); function later(int $x){echo $x;}'
    parts = (b'EXPECT', program, b'bool(true)\nbool(false)\narray(0) {\n}\n7', {b'auto_prepend_file': ('start.inc', startup)})
    if check_fixture(Path('startup.phpt'), parts) != 'pass':
        raise SystemExit('Startup file lost its scope, trace or declaration boundary')
    source = b'''<?php
        set_error_handler(function($level, $message) {
            echo debug_backtrace()[1]['function'], ':';
            set_error_handler(function() { echo 'replacement;'; });
        });
        var_dump(include_once 'missing.inc');
        try { require 'missing.inc'; } catch (Error $e) { echo $e->getMessage(); }'''
    expected = b"include_once:replacement;bool(false)\nreplacement;Failed opening required 'missing.inc' (include_path='.:')"
    with TemporaryDirectory(dir='.tools') as directory:
        script = Path(directory).resolve() / 'main.php'
        script.write_bytes(source)
        if check_output(b'EXPECT', source, expected, script=script, missing='missing.inc') != 'pass':
            raise SystemExit('Missing includes lost the replacement handler or required-file error')
        source = b'''<?php
            var_dump(is_file(__FILE__), filetype(__FILE__), filesize(__FILE__));
            $absent = __DIR__.'/missing.inc';
            var_dump(file_exists($absent));
            set_error_handler(function($n,$s) { echo debug_backtrace()[1]['function'], ':', $s; });
            var_dump(filetype($absent));'''
        script.write_bytes(source)
        expected = (f'bool(true)\nstring(4) "file"\nint({len(source)})\nbool(false)\n'
                    f'filetype:filetype(): Lstat failed for {script.parent}/missing.incbool(false)').encode()
        if check_output(b'EXPECT', source, expected, script=script, missing='missing.inc') != 'pass':
            raise SystemExit('File probes must distinguish supplied and explicitly absent files')
        if run(['./php_blood', '--php', '--source-name', script], source)[0] != 2:
            raise SystemExit('A filename outside the manifest must remain unsupported')
        source = b'''<?php
            $a = opendir(__DIR__); $b = opendir(__DIR__);
            echo stream_get_meta_data($a)['stream_type'], ':';
            unset($b); rewinddir($a); echo count(get_resources('stream')), ':';
            @closedir(); echo count(get_resources('stream')), ':';
            closedir($a); echo get_resource_type($a);'''
        script.write_bytes(source)
        if check_output(b'EXPECT', source, b'dir:5:4:Unknown', script=script) != 'pass':
            raise SystemExit('The last directory must survive unset until closed')
        source = b'''<?php
            $d = dir(__DIR__); $h = $d->handle;
            $d->rewind(); closedir($h);
            try { $d->read(); } catch (TypeError $e) { echo $e->getMessage(); }
            $d = dir(__DIR__); $h = $d->handle; $d->close(); echo ':', get_resource_type($h);'''
        script.write_bytes(source)
        expected = b'Directory::read(): cannot use Directory resource after it has been closed:Unknown'
        if check_output(b'EXPECT', source, expected, script=script) != 'pass':
            raise SystemExit('Directory methods and functions must share the open handle')
        source = b'''<?php
            $dir = 'file://'.__DIR__.'/';
            echo filetype($dir), ':', (int)is_dir($dir), (int)is_file($dir), (int)file_exists($dir);
            set_error_handler(function($n, $s) { echo ':', $s; });
            scandir(__FILE__);
            try { scandir(__FILE__, 0, STDIN); } catch (TypeError $e) { echo ':', $e->getMessage(); }'''
        script.write_bytes(source)
        expected = (f'dir:101:scandir({script}): Failed to open directory: Not a directory'
                    ':scandir(): (errno 20): Not a directory'
                    ':scandir(): supplied resource is not a valid Stream-Context resource').encode()
        if check_output(b'EXPECT', source, expected, script=script) != 'pass':
            raise SystemExit('Directory probes must preserve PHP warning order and context errors')
        source = b'''<?php
            $url = 'FiLe://localhost'.__FILE__;
            $f = fopen($url, 'rb');
            var_dump(stream_get_meta_data($f)['uri'] === $url, realpath($url),
                file_get_contents($url) === file_get_contents(__FILE__), filesize($url));'''
        script.write_bytes(source)
        expected = f'bool(true)\nbool(false)\nbool(true)\nint({len(source)})'.encode()
        if check_output(b'EXPECT', source, expected, script=script) != 'pass':
            raise SystemExit('Local file URLs must keep their original spelling outside lookup')
        source = b'''<?php
            class Wrapper {
                public $context;
                function url_stat($path,$flags) { echo $path, ':', $flags; return false; }
                function __destruct() { echo ';'; }
            }
            stream_wrapper_register('demo', Wrapper::class);
            set_include_path('demo://a:demo://b');
            var_dump(@include_once 'missing.inc');'''
        script.write_bytes(source)
        expected = b'demo://a/missing.inc:2;demo://b/missing.inc:2;' * 2 + b'bool(false)'
        if check_output(b'EXPECT', source, expected, script=script, missing='missing.inc') != 'pass':
            raise SystemExit('include_once must release each wrapper and repeat a failed search')
        source = b'''<?php
            class Wrapper {
                public $context=12;
                function __construct() { var_dump($this->context); throw new Exception('stop'); }
                function url_stat($path,$flags) { echo 'unreachable'; return false; }
                function __destruct() { echo 'released:'; }
            }
            stream_wrapper_register('demo', Wrapper::class);
            set_include_path('demo://a');
            try { require 'missing.inc'; } catch (Exception $e) { echo $e->getTrace()[1]['function']; }'''
        script.write_bytes(source)
        if check_output(b'EXPECT', source, b'NULL\nreleased:require', script=script, missing='missing.inc') != 'pass':
            raise SystemExit('Wrapper construction lost the context, destructor or include frame')
        source = b'''<?php
            class NoStat { public $context; function __destruct() { echo 'released:'; } }
            stream_wrapper_register('demo', NoStat::class);
            set_include_path('demo://a');
            set_error_handler(function($n,$message) { throw new Exception($message); });
            try { include 'missing.inc'; } catch (Exception $e) { echo $e->getMessage(); }'''
        script.write_bytes(source)
        expected = b'released:include(): NoStat::url_stat is not implemented!'
        if check_output(b'EXPECT', source, expected, script=script, missing='missing.inc') != 'pass':
            raise SystemExit('Missing url_stat must warn after wrapper destruction')
        source = source.replace(b'public $context;', b'public $context; function url_stat($p,$f) { return []; }')
        args = ['./php_blood', '--php', '--missing-unit', 'missing.inc', '--source-name', script]
        if run(args, source)[0] != 2:
            raise SystemExit('An empty stat array must not be treated as a missing file')
    for source, message in [(b'<?php echo [1,\n2);', "Unclosed '[' on line 1 does not match ')'"),
                            (b'<?php echo 1; }', "Unmatched '}'"),
                            (b'<?php function f(){\n echo "}";\n', "Unclosed '{' on line 1")]:
        expected = f'Parse error: {message} in %s on line %d'.encode()
        if check_output(b'EXPECTF', source, expected) != 'pass':
            raise SystemExit(f'Incorrect delimiter diagnostic for {source!r}')
    source = b'<?php require_once "setup.inc"; require_once \'setup.inc\';\necho $v, __LINE__;'
    for name, code, expected in [('setup.inc', b'<?php echo "once"; $v=__LINE__;', (0, b'once12')),
                                 ('../setup.inc', b'<?php echo 1;', (2, b'')),
                                 ('other.inc', b'<?php echo 1;', (2, b'')),
                                 ('setup.inc', b'<?php $v=3; return 4; echo "late";', (0, b'32'))]:
        if run(['./php_blood', '--php', '--source-unit', name, code], source)[:2] != expected:
            raise SystemExit(f'Incorrect source unit handling for {name}, {code!r}')
    source = (b'<?php $v=7; try { $r=require "step.inc"; var_dump($r,$v,include_once "step.inc"); } '
              b'finally { echo "outer"; }')
    for unit, expected in [(b'', b'int(1)\nint(7)'), (b'return;', b'NULL\nint(7)'),
                           (b'try { return $v; } finally { ++$v; }', b'int(7)\nint(8)'),
                           (b'try { return 4; } finally { return 5; }', b'int(5)\nint(7)')]:
        result = run(['./php_blood', '--php', '--source-unit', 'step.inc', b'<?php '+unit], source)
        if result != (0, expected+b'\nbool(true)\nouter', b''):
            raise SystemExit(f'Incorrect include return for {unit!r}: {result}')
    args = ['./php_blood', '--php', '--source-unit', 'a.inc', '<?php echo "a"; return 7;',
            '--source-unit', 'b.inc', '<?php echo "b"; return 8;', '--source-name', '/app/main.php']
    source = b'<?php foreach (["b","a","b"] as $name) { echo require_once __DIR__."/{$name}.inc"; }'
    if run(args, source) != (0, b'b8a71', b''):
        raise SystemExit('Interpolated require_once did not select exactly one supplied file')
    if run(args, b'<?php $name="../a"; require __DIR__."/{$name}.inc";')[:2] != (2, b''):
        raise SystemExit('Interpolated require accepted an unsupplied path')
    args = ['./php_blood', '--php', '--source-unit', 'a.inc', '<?php echo "root";',
            '--source-unit', 'lib/a.inc', '<?php echo "lib";', '--source-name', '/app/main.php']
    source = b'''<?php $name='a'; foreach(['/app/lib:/app','/app:/app/lib','/app/lib'] as $path){
        set_include_path($path); require_once $name.'.inc'; }'''
    if run(args, source) != (0, b'libroot', b''):
        raise SystemExit('Computed require_once lost the resolved file identity')
    if run(args, b'<?php $name="../a"; require $name.".inc";')[:2] != (2, b''):
        raise SystemExit('Computed require accepted a parent directory')
    source = b'<?php function f(&$x){return include "step.inc";} $x=5;var_dump(f($x),$x);'
    unit = b'<?php $x++;return debug_backtrace(2,1)[0]["function"];'
    result = run(['./php_blood', '--php', '--source-unit', 'step.inc', unit], source)
    if result != (0, b'string(7) "include"\nint(6)\n', b''):
        raise SystemExit(f'Incorrect function-local include: {result}')
    source = b'<?php require "step.inc";echo ":",__COMPILER_HALT_OFFSET__;__halt_compiler();'
    unit = b'<?php echo __COMPILER_HALT_OFFSET__;__halt_compiler();'
    result = run(['./php_blood', '--php', '--source-unit', 'step.inc', unit+b'trailer'], source+b'payload')
    if result != (0, f'{len(unit)}:{len(source)}'.encode(), b''):
        raise SystemExit(f'Incorrect per-file compiler halt offsets: {result}')
    for name in ['', '/x', 'x/', 'x//y', 'x/./y', 'x/../y', 'x\\y', 'setup.inc']:
        args = ['./php_blood', '--php', '--source-unit', 'setup.inc', '<?php echo 1;', '--source-unit', name, '<?php echo 2;']
        if run(args, b'<?php require "setup.inc";')[:2] != (2, b''):
            raise SystemExit(f'Accepted invalid or duplicate source unit {name!r}')
    source = (b'<?php require_once "b/step.inc"; require_once "a/step.inc"; include_once "b/step.inc"; '
              b'echo __DIR__, ":", implode(",", get_included_files());')
    result = run(['./php_blood', '--php', '--source-unit', 'a/step.inc', '<?php echo __DIR__;',
                  '--source-unit', 'b/step.inc', '<?php echo __FILE__;', '--source-name', '/app/test.php'], source)
    if result != (0, b'/app/b/step.inc/app/a/app:/app/test.php,/app/b/step.inc,/app/a/step.inc', b''):
        raise SystemExit(f'Incorrect source identities or inclusion order: {result}')
    source = (b'<?php if (isset($x)) { ++$x; return include_once __FILE__; } '
              b'$x=1; var_dump(require __FILE__, require_once __FILE__, $x, count(get_included_files()));')
    expected = b'bool(true)\nbool(true)\nint(2)\nint(1)'
    if check_fixture(Path('self.phpt'), (b'EXPECT', source, expected, {})) != 'pass':
        raise SystemExit('Self-include lost its caller scope, return value or file identity')
    if run(['./php_blood', '--php', '--source-name', '/app/test.php'], b'<?php require __FILE__;')[:2] != (2, b''):
        raise SystemExit('Accepted unbounded self-inclusion')
    source = b'<?php echo require "lib/start.inc";'
    start = b'<?php echo include "part.inc"; return require __DIR__."/part.inc";'
    part = b'<?php foreach(debug_backtrace(2) as $frame) echo $frame["file"],":"; return 8;'
    args = ['./php_blood', '--php', '--source-unit', 'lib/start.inc', start,
            '--source-unit', 'lib/part.inc', part, '--source-unit', 'part.inc', '<?php return 3;',
            '--source-name', '/app/test.php']
    result = run(args, source)
    if result != (0, b'3/app/lib/start.inc:/app/test.php:8', b''):
        raise SystemExit(f'Incorrect nested include search order, trace or return: {result}')
    result = run(args, b'<?php chdir(__DIR__."/lib"); echo getcwd(),":",__DIR__,":",get_include_path();')
    if result != (0, b'/app/lib:/app:/app', b''):
        raise SystemExit(f'Changing directory changed the script or include root: {result}')
    result = run(args, b'<?php set_include_path("/app/lib"); echo require "part.inc";')
    if result[:2] != (2, b''):
        raise SystemExit('Ran a stale helper after changing the search path')
    cycle = ['./php_blood', '--php', '--source-unit', 'lib/start.inc', '<?php require "start.inc";']
    if run(cycle, source)[:2] != (2, b''):
        raise SystemExit('Accepted recursive source expansion')
    source = (b'<?php if(false){include_once "step.inc";} '
              b'try { require "step.inc"; } catch (Exception $e) { echo $e->getFile(); } '
              b'finally { echo "!"; } include_once "step.inc"; echo $n;')
    unit = b'<?php $n=7; throw new Exception();'
    result = run(['./php_blood', '--php', '--source-unit', 'step.inc', unit, '--source-name', '/app/test.php'], source)
    if result != (0, b'/app/step.inc!7', b''):
        raise SystemExit(f'Incorrect once guard after a throwing include: {result}')
    source = (b'<?php $before=get_included_files(); $i=0; include("step.inc"); '
              b'require_once "step.inc"; require "step.inc"; '
              b'echo count($before), count(get_required_files()), __FILE__;')
    unit = b'<?php echo ++$i, __DIR__, ":", __FILE__, count(get_included_files());'
    result = run(['./php_blood', '--php', '--source-unit', 'step.inc', unit, '--source-name', '/app/test.php'], source)
    if result != (0, b'1/app:/app/step.inc22/app:/app/step.inc212/app/test.php', b''):
        raise SystemExit(f'Incorrect included file snapshots: {result}')
    if check_output(b'EXPECT', b'<?php echo count(get_required_files());', b'0') != 'pass':
        raise SystemExit('Standard input should not count as a file')
    unit = (b'<?php function nested($x) { $trace=debug_backtrace(2); '
            b'echo isset($trace[0]["args"]) ? "unexpected" : $trace[1]["args"][0]; } '
            b'echo count(debug_backtrace(2)[0]); nested(123);')
    result = run(['./php_blood', '--php', '--source-unit', 'step.inc', unit, '--source-name', '/app/test.php'],
                 b'<?php require "step.inc";')
    if result != (0, b'3/app/step.inc', b''):
        raise SystemExit(f'Incorrect include frame with ignored arguments: {result}')
    source = (b'<?php var_dump(class_exists("C"),function_exists("f")); include "defs.inc"; '
              b'echo (new ReflectionFunction("f"))->getFileName(), (new ReflectionClass("C"))->getFileName();')
    unit = b'<?php f(); function f(){var_dump(class_exists("C"));} class C{}'
    result = run(['./php_blood', '--php', '--source-unit', 'defs.inc', unit, '--source-name', '/app/main.php'], source)
    if result != (0, b'bool(false)\nbool(false)\nbool(true)\n/app/defs.inc/app/defs.inc', b''):
        raise SystemExit(f'Incorrect helper declaration timing or origin: {result}')
    source = br'<?php namespace Main { use Outer\A as X; $v=1; require "lib.inc"; echo __NAMESPACE__, X::class, $v; }'
    unit = br'<?php namespace Lib; use Inside\B as X; echo __NAMESPACE__, X::class, ++$v;'
    result = run(['./php_blood', '--php', '--source-unit', 'lib.inc', unit], source)
    if result != (0, br'LibInside\B2MainOuter\A2', b''):
        raise SystemExit(f'Includes share variables but not namespace imports: {result}')
    for path, status in [('/defs.inc', 0), ('/../defs.inc', 2), ('/other.inc', 2)]:
        source = f"<?php include __DIR__ . '{path}';\ntry {{ new C; }} catch (Error $e) {{ echo $e->getFile(), ':', $e->getLine(); }}"
        unit = b'<?php class C { const VALUE =\n Missing::KEY; }'
        result = run(['./php_blood', '--php', '--source-unit', 'defs.inc', unit, '--source-name', '/app/test.php'], source.encode())
        if result[:2] != (status, b'/app/defs.inc:2' if status == 0 else b''):
            raise SystemExit(f'Incorrect source unit location for {path}: {result}')
    for options, expected in [({}, b'30719'), ({b'error_reporting': -1}, b'-1')]:
        if check_output(b'EXPECT', b'<?php echo error_reporting();', expected, options) != 'pass':
            raise SystemExit(f'Incorrect PHPT error reporting for {options}')
    source = (b'<?php $f=fopen(__FILE__,"rb"); echo fread($f,5), ":", '
              b'get_resource_id($f), ":", get_resource_id(fopen("data:,x","r")), ":", '
              b'get_resource_id(fopen(__FILE__,"r")), ":", file_get_contents(__FILE__,offset:-3);'
              b'__halt_compiler();A\x00\xff')
    parts = (b'EXPECT', source, b'<?php:5:6:8:A\x00\xff', {})
    if check_fixture(Path('named,source.phpt'), parts) != 'pass':
        raise SystemExit('Named source did not preserve stream IDs and binary trailer')
    source = b'<?php\necho php_strip_whitespace(__FILE__); /* remove */ $s = <<<END\na  b\nEND; return/**/1;'
    expected = b'<?php\necho php_strip_whitespace(__FILE__); $s = <<<END\na  b\nEND;\nreturn1;'
    if check_fixture(Path('strip.phpt'), (b'EXPECT', source, expected, {})) != 'pass':
        raise SystemExit('Stripping lost heredoc boundaries or inserted a space for a comment')
    companion = ['./php_blood', '--php', '--source-unit', 'sub/input.txt', 'abc', '--source-name', '/app/script.php']
    source = b'''<?php chdir('/app/sub'); set_include_path('/app');
        var_dump(stream_resolve_include_path('input.txt'));
        echo file_get_contents('input.txt', true), ':', stream_get_meta_data(fopen('input.txt','r',true))['uri'];
        set_include_path('.'); echo ':', stream_resolve_include_path('input.txt'), ':', stream_get_meta_data(fopen('input.txt','r',true))['uri'];'''
    if run(companion, source) != (0, b'bool(false)\nabc:input.txt:/app/sub/input.txt:/app/sub/input.txt', b''):
        raise SystemExit('The working directory fallback must not count as an include path hit')
    for expr in [b'opendir("/app/s")', b'opendir("/app/other")',
                 b'is_dir("/app/s")', b'scandir("/app")', b'readdir(opendir("/app"))', b'dir("/app")->read()',
                 b'realpath("/app/other")', b'parse_ini_file("/app/other")', b'file_get_contents("/app/../app/sub/input.txt")',
                 b'stream_resolve_include_path("../input.txt")', b'fopen("../input.txt","r",true)',
                 b'fwrite(fopen("/app/sub/input.txt","r+"),"x")', b'ftruncate(fopen("/app/sub/input.txt","r+"),0)']:
        status, output, _ = run(companion, b'<?php echo '+expr+b';')
        if status != 2 or output:
            raise SystemExit(f'Accepted unsupported companion access: {expr!r}')
    with TemporaryDirectory(dir='.tools') as directory:
        script = Path(directory).resolve() / 'script.php'
        source = (b'<?php var_dump(parse_ini_file(__DIR__."/config.ini", scanner_mode:2));'
                  b'echo (int)fopen("php://memory","r");')
        script.write_bytes(source)
        for data, expected in [(b'x=42', b'array(1) {\n  ["x"]=>\n  int(42)\n}\n6'),
                               (b'x=42\ny==', b"Warning: syntax error, unexpected '=' in %sconfig.ini on line 2\n in %sscript.php on line 1\nbool(false)\n6")]:
            script.with_name('config.ini').write_bytes(data)
            if check_output(b'EXPECTF', source, expected, script=script, units=[('config.ini', data)]) != 'pass':
                raise SystemExit('Supplied INI files lost typed values, error locations or resource IDs')
    for expr in [b'fopen(__FILE__,"w")', b'file_get_contents(__FILE__.".other")']:
        status, output, _ = run(['./php_blood', '--php', '--source-name', '/virtual.php'], b'<?php echo '+expr+b';')
        if status != 2 or output:
            raise SystemExit(f'Accepted unsupported stream access: {expr!r}')
    for kind, expected, valid, invalid in [
        (b'EXPECT', b'\nfirst\nsecond\n', b' first\r\nsecond', b'first\n second'),
        (b'EXPECT', b'%d', b'%d\n', b'42'),
        (b'EXPECT', b'001', b'001', b'1'),
        (b'EXPECTF', b'x%ay', b'x\n\xffy', b'xy'),
        (b'EXPECTF', b'x%Ay', b'xy', b'x'),
        (b'EXPECTF', rb'[%rfoo|bar%r]%0%r\d++%r', b'[bar]\x0012', b'bar\x0012'),
        (b'EXPECTF', b'x%r.', b'x%r.', b'x%ry'),
        (b'EXPECTREGEX', rb'ab\Kc.+%d', b'abc\r\n%d', b'abc\n1'),
    ]:
        if not matches_format(expected, valid, kind) or matches_format(expected, invalid, kind):
            raise SystemExit(f'Incorrect {kind!r} match for {expected!r}')
    if matches_format(b'(', b'', b'EXPECTREGEX'):
        raise SystemExit('Invalid PCRE passed')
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
    print('Zend formatted:', dict(counts))
    if not paths or len(set(paths)) != len(paths) or counts['pass'] != len(paths):
        raise SystemExit(1)
    if not directory:
        # The upstream expectation describes the desired behavior. Require
        # Kin to reproduce the pinned PHP bug, without counting it as a pass.
        known = ROOT / 'inheritance/interface_constructor_prototype_002.phpt'
        result = check(known)
        print(result, known.relative_to(ROOT))
        if result != 'xfail':
            raise SystemExit('Expected the constructor prototype XFAIL to reproduce')
        extensions = {
            'mbstring': ['mb_strimwidth_deprecated'],
            'pcre': ['preg_match_error1', 'bug74183', 'errors03', 'pcre_extra',
                     'match_flags3', 'preg_match_all_error1', 'preg_match_all_error3', 'preg_split_error1', 'split',
                     '002', 'preg_replace_error1', 'bug44925', 'preg_grep_error1',
                     'preg_replace_callback2', 'preg_replace_callback_error1', 'bug37911', 'null_bytes',
                     'preg_replace_callback_array2', 'preg_replace_callback_array_error',
                     'preg_replace_callback_array_fatal_error', 'preg_replace_callback_array_numeric_index_error',
                     'preg_replace_callback_array_trampoline', 'preg_replace_callback_trampoline'],
            'date': ['bug74852', 'bug49778', 'DateTime_constants', 'DateTimeImmutable_constants', 'DateTimeInterface_constants',
                     'DateTime_modify_invalid_format', 'DateTimeImmutable_modify_invalid_format', 'date_time_fractions',
                     'getSetMicroseconds', 'date_time_fractions_serialize', 'bug81097', 'gh20764', 'bug74671',
                     'date_time_fractions_create_from_format', 'bug75232', 'bug73426', 'gh11854'],
            'json': ['001', '003', '004', 'bug50224', 'bug73991', 'pass003', 'json_encode_exceptions',
                     'pass001.1', 'pass001.1_64bit', 'unsupported_type_error', 'json_validate_002',
                     'json_decode_basic', 'json_decode_exceptions', 'json_validate_003', 'json_validate_005'],
            'reflection': ['007', 'ReflectionClass_getParentClass', 'ReflectionClass_getConstant_basic',
                           'ReflectionClassConstant_getValue',
                           '009', '025', 'constructor_promotion', 'ReflectionClassConstant_basic1', 'ReflectionProperty_basic2',
                           'ReflectionClass_getDocComment_001', 'ReflectionMethod_getDocComment_basic',
                           'ReflectionProperty_getDocComment_basic', 'ReflectionFunction_getDocComment.001',
                           'ReflectionClass_toString_002', 'ReflectionClass_toString_003',
                           'ReflectionClass_toString_005', 'ReflectionClass_toString_006', 'ReflectionClass_toString_008',
                           'ReflectionObject___toString_basic1', 'ReflectionObject___toString_basic2',
                           'ReflectionEnumUnitCase_getEnum',
                           'ReflectionEnum_toString', 'ReflectionEnum_toString_unbacked',
                           'ReflectionEnum_toString_backed_int', 'ReflectionEnum_toString_backed_string',
                           'ReflectionReference_errors',
                           'ReflectionFiber_basic', 'ReflectionFiber_backtrace', 'ReflectionFiber_errors',
                           'ReflectionGenerator_after_termination', 'ReflectionGenerator_getFunction',
                           'ReflectionGenerator_getTrace',
                           'ReflectionExtension_bug66218', 'ReflectionExtension_getClasses_basic', 'ReflectionExtension_getVersion_basic',
                           'ReflectionExtension_getDependencies_variation2', 'ReflectionConstant_getExtension',
                           'ReflectionFunction_getExtension',
                           'property_hooks/bug_001',
                           'ReflectionConstant_getAttributes', 'ReflectionConstant_getAttributes_internal',
                           'ReflectionAttribute_newInstance_deprecated',
                           'ReflectionClass_newInstance_001', 'ReflectionClass_newInstanceArgs_001',
                           'ReflectionClass_newInstanceArgs_002',
                           'ReflectionObject_constructor_basic', 'ReflectionObject_getConstant_basic',
                           'ReflectionObject_isSubclassOf.002', 'ReflectionObject_isSubclassOf_error',
                           'ReflectionFunction_getClosureCalledClass', 'ReflectionFunction_getClosureScopeClass',
                           'ReflectionFunction_isDeprecated_userland',
                           'ReflectionParameter_001', 'ReflectionParameter_002', 'ReflectionParameter_003',
                           'ReflectionParameter_getClass_self_parent_closure', 'parameters_002',
                           'bug52057', 'bug62715', 'closures_003_v1', 'closures_bound_getDeclaringFunction',
                           'ReflectionMethod_basic2', 'ReflectionMethod_basic4', 'ReflectionMethod_defaultArg',
                           'ReflectionMethod_getClosureThis', 'ReflectionMethod_invoke_basic',
                           'ReflectionMethod_invokeArgs_basic', 'ReflectionMethod_setAccessible',
                           'ReflectionClass_getMethod_001', 'ReflectionClass_getMethod_002',
                           'ReflectionClass_getMethods_001', 'ReflectionClass_getMethods_003',
                           'ReflectionClass_getProperties_001', 'ReflectionClass_getProperties_003',
                           'ReflectionClass_getProperty_001', 'ReflectionClass_getProperty_002',
                           'ReflectionClass_getProperty_003', 'ReflectionClass_getProperty_004',
                           'ReflectionProperty_getDeclaringClass_variation1', 'ReflectionProperty_getDefaultValue',
                           'ReflectionProperty_setAccessible',
                           'ReflectionProperty_getMangledName_basic', 'ReflectionProperty_getMangledName_dynamic',
                           'ReflectionProperty_getMangledName_hooks', 'ReflectionProperty_getMangledName_inheritance',
                           'ReflectionProperty_getMangledName_instance', 'ReflectionProperty_getMangledName_override',
                           'ReflectionMethod_constructor_error1', 'ReflectionMethod_getDeclaringClass_basic',
                           'ReflectionMethod_isDeprecated_interface', 'ReflectionMethod_isDeprecated_parent',
                           'ReflectionClass_getStaticPropertyValue_002', 'ReflectionClass_setStaticPropertyValue_002',
                           'ReflectionClass_isIterateable_001',
                           'ReflectionClass_getInterfaces_003', 'ReflectionClass_implementsInterface_001',
                           'ReflectionClass_isSubclassOf_002', 'ReflectionClass_isSubclassOf_error1',
                           'ReflectionClass_getConstant_error', 'ReflectionClass_getConstants_filter',
                           'ReflectionClass_getReflectionConstants_filter', 'ReflectionClassConstant_isDeprecated_userland'],
            'standard': ['array/array_count_values2', 'array/array_flip', 'array/array_flip_variation2',
                         'password/password_hash_sensitive_parameter',
                         'http/request_parse_body/multipart_options_invalid_quantity',
                         'assert/assert', 'assert/assert03', 'assert/assert04', 'assert/assert_basic',
                         *(f'assert/assert_basic{i}' for i in range(1, 7)), 'assert/assert_variation',
                         'assert/assert_closures', 'assert/assert_closures_multiple',
                         'assert/assert_custom_exception', 'assert/assert_options_error', 'assert/assert_error2',
                         'assert/assert_return_value', 'assert/assert_warnings',
                         'general_functions/is_callable_variation2', 'general_functions/is_callable_abstract_method-deprecated',
                         'general_functions/call_user_func_array_variation_001',
                         'array/array_udiff_assoc_basic', 'array/array_uintersect_assoc_basic',
                         'array/array_udiff_basic', 'array/array_uintersect_basic',
                         'array/array_udiff_uassoc_basic', 'array/array_uintersect_uassoc_basic',
                         'array/array_fill_keys_variation1', 'array/array_fill_keys_variation3',
                         'array/array_fill_keys_variation4', 'array/array_flip_variation4',
                         'array/array_combine_variation4', 'array/array_combine_variation5',
                         'array/array_unique_variation3', 'array/array_unique_variation4',
                         'file/basename', 'file/pathinfo_basic', 'file/fnmatch_maxpathlen',
                         'file/stream_001', 'file/stream_supports_lock',
                         'dir/closedir_without_arg', 'dir/closedir_variation3', 'dir/rewinddir_variation3',
                         'dir/opendir_error2', 'dir/readdir_variation7',
                         'dir/dir_variation5', 'directory/DirectoryClass_readonly_handle', 'directory/DirectoryClass_readonly_path',
                         'filters/basic', 'filters/php_user_filter_01', 'filters/php_user_filter_02', 'filters/php_user_filter_03',
                         'filters/php_user_filter_onCreate_failure', 'filters/read',
                         'filters/gh20370', 'filters/gh20370_dynamic_stream_property',
                         'filters/object_init_failure', 'filters/object_init_failure_2', 'filters/convert',
                         'filters/filter_errors_convert_base64_decode', 'filters/filter_errors_user',
                         'streams/stream_get_meta_data_file_basic',
                         'streams/stream_context_set_option_basic', 'streams/stream_context_set_option_error',
                         'array/min_variation1', 'array/min_variation2', 'array/max_variation1', 'array/max_variation2',
                         'array/array_unique_variation8',
                         'array/array_shift_variation5', 'array/array_next_error1', 'array/prev_error2',
                         'array/gh16905',
                         'array/array_walk/array_walk_rec_objects', 'array/array_walk/bug39576',
                         'array/array_walk/array_walk_closure',
                         'array/array_walk/array_walk_objects', 'array/array_walk/array_walk_object1',
                         'array/array_walk/array_walk_recursive_object1',
                         'array/array_flip_variation3', 'array/array_fill_object', 'array/array_fill_variation3',
                         'array/array_push_error2', 'array/array_unshift_object',
                         'strings/strlen', 'strings/strcmp', 'strings/strcasecmp', 'serialize/003',
                         'general_functions/head', 'general_functions/intval_variation1', 'strings/strval', 'strings/bug22224',
                         'general_functions/error_get_last', 'general_functions/error_clear_last',
                         'general_functions/get_loaded_extensions_basic',
                         'general_functions/floatval', 'general_functions/floatval_variation1',
                         'general_functions/closures_002',
                         'general_functions/var_export_error2', 'general_functions/var_export_error3',
                         'serialize/sleep_mangled_name_clash', 'serialize/sleep_undefined_declared_properties',
                         'serialize/__serialize_006', 'serialize/unserialize_extra_data_002',
                         'serialize/invalid_signs_in_lengths', 'serialize/unserialize_uppercase_s',
                         'serialize/typed_property_ref_assignment_failure',
                         'serialize/incomplete_class', 'serialize/unserialize_classes', 'serialize/unserialize_subclasses',
                         'class_object/get_declared_traits_basic_001',
                         'class_object/get_declared_classes_basic_001', 'class_object/get_declared_interfaces_basic_001',
                         'class_object/forward_static_call_001', 'class_object/forward_static_call_002',
                         'class_object/forward_static_call_003',
                         'general_functions/parse_ini_string_002', 'general_functions/parse_ini_string_error',
                         'versioning/phpversion', 'versioning/php_sapi_name',
                         'strings/htmlspecialchars_decode_variation6', 'strings/bug44703',
                         'strings/htmlentities13', 'strings/htmlentities21', 'strings/htmlentities22', 'strings/htmlentities23',
                         'strings/pack_A', 'strings/pack_Z', 'strings/pack64',
                         'strings/hex2bin_error',
                         'math/decbin_basic', 'math/decoct_basic', 'math/dechex_basic',
                         'math/abs_basic', 'math/ceil_basic', 'math/floor_basic', 'math/getrandmax_basic',
                         'math/abs_variation', 'math/ceil_variation1', 'math/floor_variation1',
                         'math/pow', 'math/pow_divisionbyzero', 'math/bug45712',
                         'math/number_format_decimals', 'math/bug62112',
                         'math/round_basic', 'math/round_variation1',
                         'math/base_convert_basic', 'math/base_convert_improvements', 'math/base_convert_variation1',
                         'math/hexdec', 'math/hexdec_basic_64bit', 'math/hexdec_variation1_64bit',
                         'math/bindec_basic_64bit', 'math/bindec_variation1_64bit', 'math/octdec_basic_64bit', 'math/octdec_variation1',
                         'math/is_finite_basic', 'math/is_infinite_basic', 'math/is_nan_basic',
                         *(f'math/{op}_basic' for op in MATH_FUNCTIONS),
                         'strings/substr', 'strings/strrchr_variation1', 'strings/strrchr_variation12',
                         'strings/strspn_variation5', 'strings/strspn_variation9',
                         'strings/strcspn_variation5', 'strings/strcspn_variation9',
                         'strings/strtr_variation6', 'strings/strtr_empty_search_string',
                         'strings/str_getcsv_001', 'file/fputcsv_variation17',
                         'streams/bug44818',
                         'strings/utf8', 'strings/bug43957',
                         'strings/quoted_printable_encode_002', 'strings/convert_uuencode_basic', 'strings/uuencode',
                         'strings/strncmp_basic', 'strings/strncmp_variation1', 'strings/strncmp_variation2',
                         'strings/parse_str_basic4', 'strings/strncmp_variation3', 'strings/strncmp_variation8',
                         'strings/strncasecmp_basic', 'strings/strncasecmp_variation2', 'strings/strncasecmp_variation8',
                         'strings/implode_basic', 'strings/join_variation3', 'strings/join_variation4',
                         'strings/join_variation5', 'strings/join_variation6',
                         'strings/chop_basic', 'strings/chop_variation3', 'strings/chop_variation4',
                         'strings/chunk_split_variation5', 'strings/chunk_split_variation7', 'strings/chunk_split_variation9',
                         'strings/chr_out_of_range', 'strings/bug20934', 'strings/bug21453', 'strings/bug26973',
                         'strings/bug36944', 'strings/bug39621', 'strings/bug40915',
                         'strings/bug60801', 'strings/bug61038', 'strings/bug61660',
                         'strings/ord_not_1_byte', 'strings/strtolower', 'strings/strtoupper1',
                         'strings/str_word_count1',
                         'strings/strtok_variation3', 'strings/strtok_variation4',
                         'strings/strtok_variation5', 'strings/strtok_variation6',
                         'strings/ltrim_error', 'strings/rtrim_error', 'strings/trim_error', 'strings/trim1', 'strings/rtrim',
                         'strings/str_split_variation3', 'strings/strrev_variation1',
                         'strings/strrev_variation2', 'strings/strrev_variation3',
                         'strings/lcfirst', 'strings/ucfirst', 'strings/ucwords_variation5',
                         'strings/addcslashes_001', 'strings/addcslashes_003', 'strings/addcslashes_005',
                         'strings/addslashes_variation2', 'strings/stripslashes_basic', 'strings/stripslashes_variation2',
                         'strings/sprintf_f_2', 'strings/vprintf_variation15_64bit'],
            'spl': ['SplFixedArray__construct_param_null', 'SplFixedArray_setSize_param_null',
                    'SplDoublyLinkedList_offsetGet_param_array', 'SplDoublyLinkedList_offsetGet_param_string',
                    'SplDoublyLinkedList_serialization', 'heap_012', 'SplPriorityQueue_setExtractFlags_zero',
                    'iterator_count', 'iterator_count_exception', 'iterator_to_array', 'iterator_to_array_nonscalar_keys',
                    'iterator_069', 'RecursiveIteratorIterator_dtor_order', 'gh18421', 'spl_iterator_recursive_getiterator_error',
                    'iterator_026', 'iterator_036', 'iterator_042', 'AppendIterator_invalid_ctor',
                    'recursive_tree_iterator_001', 'recursive_tree_iterator_006', 'recursive_tree_iterator_007',
                    'SplFixedArray_indirect_modification', 'SplFixedArray_serialize', 'fixedarray_016', 'fixedarray_021',
                    'ArrayObject/array_001', 'ArrayObject/array_002', 'ArrayObject/array_010', 'ArrayObject/array_019',
                    'spl_autoload_013', 'spl_autoload_unregister_without_registrations',
                    'class_uses_variation', 'class_implements_variation',
                    'SplObjectStorage/SplObjectStorage_coalesce', 'SplObjectStorage/SplObjectStorage_var_dump',
                    'SplObjectStorage/observer_003', 'SplObjectStorage/observer_004',
                    'SplObjectStorage/observer_005', 'SplObjectStorage/observer_006', 'serialize_property_tables',
                    'ArrayObject/arrayObject_getFlags_basic2', 'ArrayObject/arrayObject_setFlags_basic1',
                    'ArrayObject/arrayObject_setFlags_basic2',
                    'ArrayObject/ArrayObject_enum', 'ArrayObject/arrayObject_clone_basic2',
                    'ArrayObject/arrayObject___construct_basic2', 'ArrayObject/arrayObject___construct_basic3',
                    'ArrayObject/arrayObject___construct_basic4', 'ArrayObject/arrayObject___construct_basic5',
                    'ArrayObject/arrayObject___construct_basic6',
                    'ArrayObject/arrayObject_exchangeArray_basic2', 'ArrayObject/arrayObject_exchangeArray_basic3',
                    'ArrayObject/arrayObject_asort_basic1', 'ArrayObject/arrayObject_ksort_basic1',
                    'ArrayObject/array_015', 'ArrayObject/arrayObject_exchangeArray_basic1'],
        }
        sorts = '''
            arsort_variation11 arsort_variation3 asort_object1 asort_object2 asort_variation11 asort_variation3
            krsort_object krsort_variation8 ksort_object ksort_variation8
            natcasesort_object1 natcasesort_object2 natcasesort_variation9
            rsort_object1 rsort_object2 rsort_variation11 sort_object1 sort_object2 sort_variation3 sort_variation11
            uasort_object2 uasort_variation3 uasort_variation5 uasort_variation7
            usort_object1 usort_object2 usort_variation5 usort_variation7
        '''.split()
        extensions['standard'].extend('array/sort/'+name for name in sorts)
        for name in ['bug74725', 'ob_clean_basic_001', 'ob_end_clean_basic_001', 'ob_end_flush_basic_001',
                     'ob_flush_basic_001', 'ob_get_level_basic_001', 'ob_013', 'ob_start_basic_005',
                     'ob_start_basic_006', 'ob_start_callback_output/handler_inconsistent_echo',
                     *(f'ob_start_basic_unerasable_{i:03}' for i in range(2, 6)),
                     *(f'ob_start_error_{i:03}' for i in range(1, 6))]:
            result = check(ROOT.parents[1] / 'tests/output' / (name + '.phpt'))
            print(result, 'output', name)
            if result != 'pass':
                raise SystemExit(1)
        for extension, names in extensions.items():
            for name in names:
                result = check(ROOT.parents[1] / 'ext' / extension / 'tests' / (name + '.phpt'))
                print(result, extension, name)
                if result != 'pass':
                    raise SystemExit(1)
