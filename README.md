# php-blood

Can a language with one owner per value reproduce PHP's shared references, including the surprising ones? This experiment implements a small part of the PHP 8.5.7 value model in [Blood](https://blood-lang.org/). When intuition disagrees with PHP, PHP wins.

**This is a runtime experiment, not a PHP interpreter.** The Blood executable reads a small instruction stream. A separate test harness translates the same instructions into real PHP and compares the two processes. There is no PHP parser in Blood yet, and no Zend or Rust code linked into the candidate.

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
make test                     # native checks and 100 curated comparisons
python3 harness.py L01        # one case
python3 harness.py order-0017 # one deterministic generated case
make allocations              # check live bytes at each reset with AddressSanitizer
make verify                   # all comparisons, allocation checks and RSS stress
```

To see what Blood actually executes, run this after building:

```sh
printf 'stderr\narray a\nset a/i0 i7\nref c a/i0\ncopy b a\nset b/i0 i123\nshow a/i0\nshow b/i0\n' | ./php_blood
```

Expect `i3:123i3:123` with no trailing newline. Each record has a type tag, a decimal byte count, a colon and that many bytes. Floats use big-endian binary64. `keys` emits ordered key records followed by `;`. Input `s00ff` denotes two bytes, not Unicode text. The instruction format is internal and assumes trusted, well-formed test programs. Do not expose it to untrusted input.

## How to read a result

[The harness](harness.py) runs PHP twice with `-n`, all diagnostics, a fixed locale and timezone, then checks the Blood result against PHP. It compares raw stdout, stderr and exit status. Cases that produce diagnostics also run with errors displayed inline to check ordering. A PHP failure, unstable reference, crash, timeout or single differing byte fails the run. No skipped cases count as passes.

The 100 curated programs cover keys, order, nested copies, references, loop aliases, binary strings, diagnostics and lifetime. The generator adds 2,500 distinct programs per family: order, copy, alias and loop. Seeds 0000–1999 are development cases; 2000–2499 were held out for the first evaluation. The harness checks both manifest digests. Distinct programs can still exercise the same behavior. These counts measure this corpus only, **not a percentage of PHP compatibility or official PHPT passes**.

`results/` contains per-ID verdicts, tool hashes, PHP configuration and RSS samples. On failure, inspect the case directory for PHP source, Blood instructions, statuses, raw streams and the first differing byte offsets. Keep the failing seed, reduce it to a small example and add a regression before changing the runtime. Never fix a mismatch by normalizing output.

## Where to learn from the failures

- [heap.blood](heap.blood) separates array owners from references to cells. Blood owns the vectors. PHP variables and entries store indices, so cycles need no host pointer tricks.
- [main.blood](main.blood) translates typed operands into writes and reads. PHP 8.5 deprecates a null offset on assignment but stays quiet on `unset`. Our first attempt missed that distinction.
- [audit.blood](audit.blood) recounts all graph edges after each instruction. [stress.py](stress.py) exercises 12 mutual cycles per request in one process. It warms up for 1,000 requests, then samples RSS every 100 for 10,000 more. A rise above 8 MiB between the first and last ten-sample medians fails the check.
- [Experiment notes](EXPERIMENT.md) record the initial mismatches and what changed. The [Rust port](https://github.com/francescotinti/php-rust) inspired the differential approach. PHP itself decides outcomes.

The model has seven variable slots, one local-return pattern, restricted loops and selected diagnostics. It does not implement general PHP expressions, objects, extensions, destructors, in-request cycle collection or the full range of numeric conversions. Dead slot indices remain allocated until the request ends. The stress test measures bounded process memory, not arbitrary-script safety.

## License

[MIT](LICENSE) covers the original code and documentation in this repository. This is an independent project, unaffiliated with the PHP Group or Anomaly. We do not redistribute the PHP source, upstream tests, Rust implementation or compiler binaries. The separate [PHP](https://github.com/php/php-src/blob/php-8.5.7/LICENSE) and [Blood](https://github.com/anomalyco/blood/blob/v0.0.19/LICENSE) downloads retain their own licenses.
