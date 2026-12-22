"""One line per operation. No expected values or PHP coercions live here."""

from random import Random


def binary(text):
    return 's' + text.encode().hex()


def rows(group, scripts):
    for number, script in enumerate(scripts, 1):
        yield f'{group}{number:02}', script.split(';')


def curated():
    # Collision probes: the observed keys include both type and insertion order.
    keys = ['i8', 's38', 's3038', 's2b38', 's2d30', 's30', 's', 'n', 't', 'f',
            'd2.0', 'd1.5', *map(binary, ['-8', ' 8', '9223372036854775807',
                                          '9223372036854775808', '-9223372036854775808',
                                          '-9223372036854775809'])]
    yield from rows('K', [f'array a;set a/i8 i1;set a/{k} i2;keys a;show a/i8' for k in keys])

    yield from rows('O', [f'array a;{ops};keys a' for ops in [
        'set a/+ i1;set a/+ i2;set a/i0 i3;show a/i0',
        'set a/+ i1;set a/+ i2;unset a/i0;set a/i0 i3',
        'set a/i5 i1;unset a/i5;set a/+ i2',
        'set a/i-8 i1;set a/+ i2',
        'set a/i-8 i1;set a/i-2 i2;set a/+ i3',
        'set a/s61 i1;set a/i-3 i2;set a/+ i3',
        'set a/s61 i1;set a/s62 i2;unset a/s61;set a/s61 i3',
        'set a/i20 i1;set a/i2 i2;set a/+ i3',
        'set a/i2 i1;set a/i0 i2;set a/i1 i3',
        'set a/s31 i1;set a/t i2;show a/i1',
        'set a/i0 i1;set a/f i2;show a/i0',
        'set a/n i1;set a/s i2;show a/s',
        'set a/+ i1;unset a/i0;set a/+ i2',
        'set a/s61 i1;set a/+ i2;set a/s62 i3;set a/+ i4',
    ]])

    base = 'array a;set a/i0 i7;'
    pair = 'copy b a;set b/i0 i123;show a/i0;show b/i0'
    copies = [base + pair, base + 'ref c a/i0;' + pair, base + 'ref c a/i0;unset c;' + pair]
    for path in ['i0', 's78', 'i-2']:
        p = f'{path}/i1'
        start = f'array a;array a/{path};set a/{p} i7;'
        for ops in ['', f'ref c a/{p};', f'ref c a/{path};', f'copy c a/{path};',
                    f'array a/i2;copy a/i2 a/{path};']:
            copies.append(start + ops + f'copy b a;set b/{p} i9;show a/{p};show b/{p}')
    yield from rows('C', copies)

    yield from rows('R', [base + ops for ops in [
        'ref c a/i0;set c i2;show a/i0',
        'ref c a/i0;set a/i0 i2;show c',
        'ref c a/i0;unset a/i0;show c;keys a',
        'ref c a/i0;unset c;set c i2;show a/i0',
        'ref c a/i0;ref d c;unset c;set d i3;show a/i0',
        'ref c a/i0;set d i8;ref c d;set c i1;show a/i0;show d',
        'ref a/+ a/i0;set a/i1 i3;show a/i0',
        'ref a/s61 a/i0;unset a/i0;show a/s61',
        'copy b a;ref c a/i0;set c i3;show b/i0;show a/i0',
        'ref b a;set b/i0 i3;show a/i0',
        'ref b a;unset a;show b/i0',
        'ref b a;copy c b;set b/i0 i3;show c/i0',
        'ref c a/i0;copy b a;unset c;set b/i0 i3;show a/i0',
        'ref c a/i0;copy b a;set b/+ i4;unset c;set b/i0 i3;show a/i0',
        'set c s00;ref a/i0 c;set c t;show a/i0',
        'ref c a/i1;show c;keys a',
        'ref c a/+;set c i9;show a/i1',
        'ref c a/i0;copy d c;set d f;show c;show d',
        'ref c a/i0;ref d c;ref e d;set e n;show a/i0',
        'ref c a/i0;ref c c;set c i8;show a/i0',
    ]])

    # Empty loops leave the prior variable intact. Nonempty loops can leave an alias.
    loops = ['array a;set c i9;refs a c;show c', 'array a;refs a c;keys a']
    for length in [1, 3]:
        start = 'array a;' + ''.join(f'set a/+ i{i};' for i in range(length)) + 'refs a c;'
        for end in ['set c i9', 'unset c;set c i9', 'values a c', 'unset c;values a c']:
            loops.append(f'{start}{end};show a/i{length-1};show c')
    yield from rows('F', loops)

    yield from rows('B', [f'array a;set a/s{b} s{b};keys a;show a/s{b}'
                          for b in ['', '00', 'ff', '610062', '0d0a', '2020', 'c080', 'f09f9982']])
    yield from rows('D', [base + 'show a/i0;' + ops + ';show a/i0' for ops in [
        'show a/i1', 'show a/s78', 'set a/s78 n;show a/s78', 'set a/d1.5 i8',
        'set a/d-2.5 i9;keys a', 'show a/i-3;show a/s78',
    ]])

    # The local frame exits before the caller copies the returned self-reference.
    yield from rows('L', [
        'local g;array g;ref g/+ g;return a g;' + pair,
        'local g;array g;set g/+ i7;return a g;' + pair,
        'array a;ref a/+ a;keys a;unset a',
        'array a;array b;ref a/+ b;ref b/+ a;keys a;keys b;unset a;unset b',
        'array a;ref a/+ a;unset a/i0;keys a',
        'array a;ref b a;ref a/+ a;unset a;keys b;unset b',
    ])


def generated():
    for family in ['order', 'copy', 'alias', 'loop']:
        for seed in range(2500):
            rng = Random(f'v1:{family}:{seed}')
            pick = rng.choice
            key = pick(['i0', 'i-3', 's00', 's3031', 's31', 't', 'n'])
            value = pick(['s00ff', 't', 'f', 'd2.5', 'n', f'i{rng.randrange(-500,500)}'])
            ops = ['array a', f'set a/{key} i{rng.randrange(1000000000)}']
            if family == 'order':
                for _ in range(rng.randrange(4, 16)):
                    k = pick(['s31', 's30', 'i-5', 'i3', 'f', 'n', 's', 's2b31'])
                    ops.append(pick([f'set a/{k} {value}', f'set a/+ {value}', f'unset a/{k}']))
                ops += [f'set a/{key} {value}', 'keys a', f'show a/{key}']
            elif family == 'copy':
                ops += ['array a/s78', 'array a/s78/i0', f'set a/s78/i0/{key} {value}']
                if rng.randrange(2):
                    ops.append('ref c a/' + pick(['s78', 's78/i0', f's78/i0/{key}']))
                ops += ['copy b a', f'set b/s78/i0/{key} i42', f'show a/s78/i0/{key}',
                        f'show b/s78/i0/{key}', f'show a/{key}']
            elif family == 'alias':
                ops += [f'ref c a/{key}', 'ref d c', 'set e i7']
                for _ in range(rng.randrange(1, 8)):
                    ops.append(pick(['ref c e', 'ref d c', 'ref c d', f'ref d a/{key}', 'set d i1']))
                ops += [f'set c {value}', 'show d', 'show e', f'show a/{key}']
            else:
                ops += [f'set a/+ i{rng.randrange(1000)}' for _ in range(rng.randrange(1, 9))]
                ops += ['refs a c', 'copy b a']
                if rng.randrange(2):
                    ops.append('unset c')
                ops += [pick(['values a c', f'set c {value}']), 'show c', 'values b d', 'show d', 'keys a']
            yield f'{family}-{seed:04}', ops
