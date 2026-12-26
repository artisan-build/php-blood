"""Opt-in comparisons against an installed, trusted Laravel application."""

import argparse
from pathlib import Path
import subprocess


ILLUMINATE = 'vendor/laravel/framework/src/Illuminate/'
COMPONENTS = {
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
    failures = 0
    for name, (paths, probe) in COMPONENTS.items():
        files = [p if p.startswith('vendor/') else ILLUMINATE + p for p in paths]
        code = ''.join(f'require __DIR__."/{p}";\n' for p in files) + probe
        reference = subprocess.run(php + ['-r', code], cwd=app, capture_output=True, timeout=30, check=True)
        source = ('<?php ' + code).encode()
        command = ['./php_blood', '--php', '--bundle', str(len(source))]
        for path in files:
            body = (app / path).read_bytes()
            command.extend(['--source-unit', path, str(len(body))])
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
