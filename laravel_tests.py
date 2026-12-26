"""Opt-in comparisons against an installed, trusted Laravel application."""

import argparse
from pathlib import Path
import re
import subprocess


ILLUMINATE = 'vendor/laravel/framework/src/Illuminate/'
LOADER = 'vendor/composer/ClassLoader.php'
BOOT = 'vendor/composer/autoload_real.php'
COMPONENTS = {
    'Composer': ([], r'var_dump(get_class($loader), array_keys($GLOBALS["__composer_autoload_files"]));'),
    'retry': ([], r'var_dump(retry(3, function($n) { echo $n; if ($n < 3) throw new Exception; return "ok"; }));'),
    'Container': (['vendor/psr/container/src/ContainerInterface.php',
                   'Contracts/Container/Container.php', 'Reflection/Traits/ReflectsClosures.php',
                   'Container/Container.php'],
                  r'$app=new Illuminate\Container\Container; $app->instance("key",42); var_dump($app->make("key"));'),
    'Arr': (['Macroable/Traits/Macroable.php', 'Collections/Arr.php'],
            r'var_dump(Illuminate\Support\Arr::get(["a"=>["b"=>42]],"a.b"));'),
    'Str': (['Macroable/Traits/Macroable.php', 'Support/Str.php'],
            r'var_dump(Illuminate\Support\Str::after("hello world"," "));'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('--php', required=True, type=Path)
    args = parser.parse_args()
    app = args.app.resolve()
    php = [args.php.resolve(), '-n']
    if subprocess.check_output(php + ['-r', 'echo PHP_VERSION;']) != b'8.5.7':
        parser.error('use a PHP 8.5.7 CLI')
    units = dict.fromkeys(['vendor/autoload.php', BOOT, LOADER, 'vendor/composer/platform_check.php',
                           'vendor/composer/autoload_static.php'])
    manifest = (app / 'vendor/composer/autoload_files.php').read_text()
    for suffix in re.findall(r"\$vendorDir \. '(/[^']+)'", manifest):
        path = 'vendor' + suffix
        units[path] = BOOT
        if path.endswith('/bootstrap.php'):
            for helper in sorted((app / path).parent.glob('bootstrap[0-9]*.php')):
                units[str(helper.relative_to(app))] = None
    failures = 0
    for name, (paths, probe) in COMPONENTS.items():
        files = [p if p.startswith('vendor/') else ILLUMINATE + p for p in paths]
        code = '$loader=require __DIR__."/vendor/autoload.php";\n' + probe
        reference = subprocess.run(php + ['-r', code], cwd=app, capture_output=True, timeout=30, check=True)
        source = ('<?php ' + code).encode()
        command = ['./php_blood', '--php', '--bundle', str(len(source))]
        for path, loader in (units | dict.fromkeys(files, LOADER)).items():
            body = (app / path).read_bytes()
            command.extend(['--loader-unit', loader] if loader else ['--source-unit'])
            command.extend([path, str(len(body))])
            source += body
        actual = subprocess.run(command + ['--source-name', str(app / 'probe.php')],
                                input=source, capture_output=True, timeout=30)
        if (actual.returncode, actual.stdout, actual.stderr) != (0, reference.stdout, reference.stderr):
            print(f'FAIL {name}: PHP {reference.stdout!r} {reference.stderr!r}; Kin {actual.returncode} {actual.stdout!r} {actual.stderr!r}')
            failures += 1
        else:
            print(f'PASS {name}')
    return failures != 0


if __name__ == '__main__':
    raise SystemExit(main())
