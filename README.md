# php-blood

Can a language with one owner per value reproduce PHP's shared references, including the surprising ones? This experiment implements a small part of the PHP 8.5.7 value model in [Blood](https://blood-lang.org/). When intuition disagrees with PHP, PHP wins.

**The executable can run a small subset of PHP source.** It has a [lexer and parser](source.blood) written in Blood and a separate instruction input for isolating runtime bugs. It never invokes PHP or Rust. The harness needs PHP only to establish what each program should do.

## Start with a surprising copy

```php
$a = [7];
$c =& $a[0];
$b = $a;
$b[0] = 123;
var_dump($a[0], $b[0]);
```

Both values are `123`. Add `unset($c)` **before** copying and they become `7` and `123`. Move it **after** copying but before writing and the timing of separation matters. Try `C01`, `C02`, `C03` and `R13` in [the corpus](cases.py).

The hardest control is `L01`, inspired by [PHP bug #69376](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug69376.phpt). A local array refers to itself. The caller receives it by value from a function declared to return by reference. After a copy, a write through one array changes both. [The duplication rule](heap.blood) keeps this self-reference shared even when the local binding disappears.

## Reproduce the experiment

Use x86-64 Linux with glibc, a Haswell or Zen CPU or newer, Python 3.13, GNU Make, a C build toolchain, pkg-config, curl, tar, xz, clang-19 and lld-19. The [Makefile](Makefile) downloads the pinned Linux Blood 0.0.19 release and PHP 8.5.7 source, verifies both archive hashes and builds a minimal PHP CLI locally under `.tools/`. It does not change your system PHP. Allow several minutes for the C build.

```sh
make setup
make test                     # native checks, curated cases and selected Zend tests
python3 harness.py L01        # one case
python3 harness.py --php L01  # the same PHP source goes to both executables
python3 harness.py order-0017 # one deterministic generated case
make allocations              # check live bytes at each reset with AddressSanitizer
make verify                   # all comparisons, allocation checks and RSS stress
```

Try the copy example with real PHP input. Delete the line containing the reference and compare the two runs.

```sh
./php_blood --php <<'PHP'
<?php
$basket = [7];
$alias =& $basket[0];
$copy = $basket;
$copy[0] = 123;
var_dump($basket[0], $copy[0]);
PHP
```

For the same experiment without the PHP frontend, run:

```sh
printf 'stderr\narray a\nset a/i0 i7\nref c a/i0\ncopy b a\nset b/i0 i123\nshow a/i0\nshow b/i0\n' | ./php_blood
```

Expect `i3:123i3:123` with no trailing newline. Each record has a type tag, a decimal byte count, a colon and that many bytes. Floats use big-endian binary64. `keys` emits ordered key records followed by `;`. Input `s00ff` denotes two bytes, not Unicode text. The instruction format is internal and assumes trusted, well-formed test programs. Do not expose it to untrusted input.

## How to read a result

`make verify` runs two comparisons for each case. The first isolates value semantics with the instruction format. The second sends **identical PHP source bytes** to both executables and uses `var_dump` for observation. Count these as two checks of one case. [Separate source tests](source_tests.py) run the untouched `--FILE--` sections of 38 chosen Zend regressions and check both interpreters against literal `--EXPECT--` bytes. They also generate 768 loop programs and compare their return values and final counters against PHP. This is not a general PHPT runner.

To see the gaps, run `python3 source_tests.py --survey-unpack`. It examines the whole [array_unpack directory](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/array_unpack) and exits nonzero on mismatches. Three tests match, four fail and six require PHPT sections we cannot run. The three matches are already in the 38 above.

[The harness](harness.py) runs PHP twice with `-n`, all diagnostics, a fixed locale and timezone, then checks the Blood result against PHP. It compares raw stdout, stderr and exit status. Cases that produce diagnostics also run with errors displayed inline to check ordering. A PHP failure, unstable reference, crash, timeout or single differing byte fails the run. No skipped cases count as passes.

The 100 curated programs cover keys, order, nested copies, references, loop aliases, binary strings, diagnostics and lifetime. The generator adds 2,500 distinct programs per family: order, copy, alias and loop. Seeds 0000–1999 are development cases; 2000–2499 were held out for the first evaluation. The harness checks both manifest digests. Distinct programs can still exercise the same behavior. These counts measure this corpus only, **not a percentage of PHP compatibility or official PHPT passes**.

`results/` contains per-ID verdicts, tool hashes, PHP configuration and RSS samples. On failure, inspect the case directory for PHP source, Blood instructions, statuses, raw streams and the first differing byte offsets. Keep the failing seed, reduce it to a small example and add a regression before changing the runtime. Never fix a mismatch by normalizing output.

## Where to learn from the failures

- [heap.blood](heap.blood) separates array owners from references to cells. Blood owns the vectors. PHP variables and entries store indices, so cycles need no host pointer tricks.
- [main.blood](main.blood) translates typed operands into writes and reads. PHP 8.5 deprecates a null offset on assignment but stays quiet on `unset`. Our first attempt missed that distinction.
- [audit.blood](audit.blood) recounts all graph edges after each instruction. [stress.py](stress.py) exercises 12 mutual cycles per request in one process. It warms up for 1,000 requests, then samples RSS every 100 for 10,000 more. A rise above 8 MiB between the first and last ten-sample medians fails the check.
- [Experiment notes](EXPERIMENT.md) record the initial mismatches and what changed. The [Rust port](https://github.com/francescotinti/php-rust) inspired the differential approach. PHP itself decides outcomes.

## Try a function that changes its input

```sh
./php_blood --php <<'PHP'
<?php
function raiseOdd(&$items) {
    foreach ($items as &$item) {
        if ($item % 2 === 0) continue;
        $item += 10;
    }
    return $items;
}
$items = [1, 2, 3];
$before = $items;
var_dump(raiseOdd($items), $before);
PHP
```

The function returns `[11, 2, 13]`. The copy still holds `[1, 2, 3]`. The loop variable aliases the last element until the function returns, when the [interpreter](vm.blood) releases that local along with the other frame slots.

## Where this stops

`--php` accepts trusted UTF-8 snippets on stdin, up to 1 MiB. The [compiler](control.blood) supports top-level named functions, forward calls, recursion, positional parameters, scalar defaults, references and early returns. Each call has its own locals. The prototype allows 26 named variables per scope, 256 active calls and 100,000 instructions per program. These are prototype limits, not PHP rules.

Use `if`/`elseif`/`else`, short-circuit `&&` and `||`, `!`, `while`, `do…while`, `for` with one statement per clause, and array `foreach` with optional keys and by-reference values. `break` and `continue` accept a positive literal depth. Integer expressions support `+`, `-`, `*`, `%`, comparisons, `++`, `--`, `+=` and `-=`. `count` accepts an array. Mixed-type loose comparisons, generators, closures, named arguments and type declarations remain outside this subset.

The [expression parser](expressions.blood) accepts simple literals, nested arrays with explicit keys, references and unpacking, variable offsets, integer string offsets, parentheses, array union or integer addition (`+`), and strict comparisons (`===`, `!==`). Try `var_dump(array_keys([5 => 'a'] + [5 => 'b', 9 => 'c']));` and compare it with `var_dump(array_keys([...[5 => 'a'], ...[5 => 'b', 9 => 'c']]));`. Union keeps keys 5 and 9. Unpacking produces 0, 1 and 2. Other supported forms include `echo`, `print_r`, `array_values`, `array_reverse`, `__LINE__`, `PHP_EOL` and literal `hex2bin` calls.

Syntax outside this grammar can produce an experimental error (exit 2). Unsupported runtime combinations can still trap or return incorrect results. There is no general expression engine, object system, extension support, destructor handling, automatic cycle collection or complete number formatting. Dead slot indices remain allocated until the request ends. Do not run applications or untrusted scripts with this prototype.

## License

[MIT](LICENSE) covers the original code and documentation in this repository. This is an independent project, unaffiliated with the PHP Group or Anomaly. We do not redistribute the PHP source, upstream tests, Rust implementation or compiler binaries. The separate [PHP](https://github.com/php/php-src/blob/php-8.5.7/LICENSE) and [Blood](https://github.com/anomalyco/blood/blob/v0.0.19/LICENSE) downloads retain their own licenses.
