# php-blood

Can a language with one owner per value reproduce PHP's shared references, including the surprising ones? This experiment implements a small part of the PHP 8.5.7 value model in [Blood](https://blood-lang.org/). When intuition disagrees with PHP, PHP wins.

**The executable can run a small subset of PHP source.** It has a [lexer and parser](source.blood) written in Blood and a separate instruction input for isolating runtime bugs. It never invokes PHP or Rust. The harness needs PHP only to establish what each program should do.

For floating-point powers, Kin calls the host math library's `pow` through Blood's foreign function interface. This matches the pinned PHP CLI's rounding on Linux. See the [overflow example](EXPERIMENT.md#parentheses-change-the-type-of-2⁶³).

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

Use x86-64 Linux with glibc, a Haswell or Zen CPU or newer, Python 3.13, GNU Make, a C build toolchain, OpenSSL 3 development headers and libcrypto, libxml2 with headers under `/usr/include/libxml2`, SQLite 3.36+ with development headers, serialization and JSON functions enabled, libxxhash 0.8 development headers and library, PCRE2 development headers and the 8-bit library (10.43 or newer), pkg-config, curl, tar, xz, clang-19 and lld-19. The [Makefile](Makefile) downloads the pinned Linux Blood 0.0.19 release and PHP 8.5.7 source, verifies both archive hashes and builds a minimal PHP CLI locally under `.tools/`. It does not change your system PHP. Allow several minutes for the C build.

Install libxcrypt with development headers (`libcrypt-dev` on Debian) for bcrypt. Kin uses the library’s random salt generator and `crypt_rn` for PHP’s default bcrypt hashes. It limits hashing and verification to costs 4 through 12 and leaves higher valid costs unsupported rather than silently lowering them. The reference CLI has no Argon2 support. Kin does not implement legacy `crypt()` formats or provide production authentication.

Kin uses [OpenSSL](digest.c) for `md5()`, `sha1()`, `md5_file()` and `sha1_file()` compatibility. Blood binds PHP arguments and returns raw bytes or lowercase hex. The file variants accept supplied files, inline `data:` URLs and empty `php://memory` or `php://temp` streams. They never open host paths. A host provider that disables either algorithm leaves that operation unsupported. Neither algorithm is suitable for new security designs.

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

`make verify` runs two comparisons for each frozen case. The first isolates value semantics with the instruction format. The second sends **identical PHP source bytes** to both executables and uses `var_dump` for observation. Count these as two checks of one case.

The PHP 8.5.7 archive contains 5,305 Zend tests. Kin checks 4,916 selected programs (92.67%) in three groups, including all 58 `foreach` programs, all 21 `traits/constant_*` programs, all 18 `use_function` programs and all nine `parameter_default_values` programs.
The selection includes all 58 in `Zend/tests/list`, all 33 in `Zend/tests/objects`, all 25 in `Zend/tests/lsb` (late static binding), all 18 in `Zend/tests/ctor_promotion`, all 17 in `Zend/tests/jump`, all 13 in `Zend/tests/access_modifiers`, all 11 each in `Zend/tests/nullable_types`, `Zend/tests/object_types` and `Zend/tests/use_const` and all 10 in `Zend/tests/line_numbers`.
These include all 47 programs in `Zend/tests/nullsafe_operator`, all 40 in `Zend/tests/readonly_props`, all 35 in `Zend/tests/match`, all 33 in `Zend/tests/named_params`, all 21 in `Zend/tests/variadic`, all 20 each in `Zend/tests/varSyntax` and `Zend/tests/prop_const_expr` and all 14 each in `Zend/tests/indirect_function_call`, `Zend/tests/isset`, `Zend/tests/debug_info` and `Zend/tests/dereference`. This measures verified examples, not application compatibility.

* [Literal tests](source_tests.py) compare 2,063 Zend programs against literal `--EXPECT--` bytes.
  They also check 525 standard extension tests (219 array, 178 string, sixteen HTTP, two cookie, six path, six file, one directory, eight stream, seven filter, four object, 27 general functions, five password, five math, five network, four image, three versioning, twelve serialization, sixteen URL tests and one top-level INI test), 161 SPL tests, four random extension tests and 26 core output tests. They generate 768 loop programs, 192 switch programs, 80 argument inspections, 48 variadic comparisons and 40 named calls.
* Another 454 Zend programs use [PHP’s literal PHPT rules](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php#L2602).
  PHP trims the edges and converts CRLF to LF when checking its own output against `EXPECT`. For example, the `enum/serialize` fixture ends with a newline that `echo` never prints. Kin must omit that newline too. We compare both raw streams and the exit status in both diagnostic modes.
* [Formatted tests](formatted_tests.py) run 2,399 [selected Zend programs](formatted_cases.txt) with `--EXPECTF--` or `--EXPECTREGEX--`.
  Separately, [Zend’s constructor prototype test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/inheritance/interface_constructor_prototype_002.phpt) carries `--XFAIL--`. PHP 8.5.7 accepts a narrower constructor because it remembers only the last interface prototype. Reverse the interfaces and the child declaration fails. The runner requires PHP to miss the upstream expectation and Kin to match PHP in both modes. It reports `xfail` outside the pass count. An unexpected PHP pass stops verification.
  They also check 283 standard extension tests, 58 SPL tests and 19 core output tests. Another 29 SPL programs, 407 standard extension programs and six core output programs use the literal PHPT rules above. The runner disables PHP CLI caching by default. With `opcache.enable_cli=1` it writes a temporary script and sets `opcache.file_update_protection=0` as [PHP’s runner does](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php#L293). Otherwise PHP bypasses caching for stdin or newly written files. Kin models the extra class binding pass for simple top-level declarations, without storing or optimizing bytecode.
  Only PHP gets to use the patterns. First the runner checks PHP's inline output with fatal backtraces disabled by default, following the [upstream settings](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php#L275). Then it runs the unchanged source twice in PHP in each diagnostic mode with ordinary backtraces. An explicit `fatal_error_backtraces` directive overrides both defaults. Kin must match the stable exit status, stdout and stderr byte for byte in both modes. A different line number fails even if `%d` would accept it.

Kin also runs 107 [PCRE tests](https://github.com/php/php-src/tree/php-8.5.7/ext/pcre/tests) separately. [Blood](preg.blood) parses PHP delimiters, handles errors and assembles captures. A [C adapter](pcre.c) owns the PCRE2 pointers for one call. The host library here is 10.46, while PHP bundles 10.44. Kin uses the interpreter without JIT and limits matches to 511 capture groups, 1 MiB of capture bytes and 8 MiB of PCRE2 matching heap. Unicode tables, compiler errors and resource failures can differ.

`make zend-test` builds PHP’s test module from the pinned archive. Only fixtures requesting `zend_test` load it in PHP. Kin’s `--zend-test` enables selected quantity, enum, argument and diagnostic probes. The unsigned parser silently accepts `-1` and `-0`, but warns for `-00` and `-2` and returns their positive magnitudes.

Kin compiles fixed test class and trait declarations separately from the script. Reflection can report them as user-defined. PHP runs with the requested executor override in three tests; Kin exposes the setting and compares observable behavior without replacing its own interpreter. The module’s `test()` handler preserves the caller’s spelling: `(new _ZendTestChildClass)->TeSt()` returns `"TeSt"`. The child inherits the instance handler but `_ZendTestChildClass::TeSt()` throws an undefined-method error.

The PHPT runner accepts `pcre.jit=0`, `pcre.backtrack_limit` up to 1,000,000 and `pcre.recursion_limit` up to 100,000. Kin accepts `--backtrack-limit` then `--recursion-limit` after precision options. `ini_restore()` restores the request baseline. A runtime setting above the bounds makes matching unsupported. PHP's JIT can ignore a depth limit that stops the interpreter.

`preg_replace_callback()` counts the match that threw. Start `$count` at 9 and throw on the second match: both calls see 9, then `catch` sees 2. With `/a/` and `['aa', 'aa', 'aa']`, throwing on the first call leaves a count of **three**. PHP still counts the first match in each later subject without invoking the callback again. Kin handles string and array patterns and subjects, but collects matches for each pair before running callbacks, so a later regex failure can prevent an earlier callback from running.

`preg_replace_callback_array()` applies the first callback to every subject before it even checks whether the second callback exists. If the second callback is invalid, the first callback's side effects survive and `$count` keeps its original value. An empty callback map returns the input array without converting its entries to strings. Kin does not yet invoke `__toString()` on objects in these batches.

`preg_grep('/./u', [1, "\xff", 2])` returns `[1]` and sets `PREG_BAD_UTF8_ERROR`. PHP stops at the bad byte, keeping earlier matches in their original types. Kin recompiles the pattern for each element and does not yet convert objects inside the input array.

`preg_filter()` keeps a string even if the replacements put it back exactly as it started. Replacing `a` with `b` and then `b` with `a` in `['a', 'z']` returns `[0 => 'a']` and counts two replacements. Kin handles scalar and array inputs to `preg_filter()` and `preg_replace()` with a 1 MiB output bound. Objects inside those arrays remain unsupported.

`preg_split('/(,)/', ',a,b,c', 2, PREG_SPLIT_NO_EMPTY | PREG_SPLIT_DELIM_CAPTURE)` returns four strings: `[',', 'a', ',', 'b,c']`. Neither the skipped empty field nor the captured commas use up the two-field limit.

`preg_match_all()` can match twice at the same byte. With `/(?=a)|a/` on `a`, the lookahead matches the empty string. PHP retries at byte zero with empty matches forbidden and finds `a` too. Kin records up to 8,192 matches per call, fewer for patterns with capture groups or long marks.

`preg_match('/(?<MARK>a)(*MARK:second)/', 'a', $m)` gives PHP an array with **two `MARK` keys**. `foreach` sees the captured `a` and then the label `second`. Looking up `$m['MARK']` returns only `second`.

Some patterns require the original script basename, such as `double-start.php`, or a filename ending in `.php` (`%s.php`). Other programs read their own source through `__FILE__`. The runner writes these programs into a temporary directory for PHP. Kin reads the same bytes on stdin with `--php --source-name /absolute/path/double-start.php`. This sets `__FILE__`, `__DIR__`, closure names and diagnostic locations without opening the path or rewriting output. Other cases still use stdin on both sides.

Nineteen heredoc and nowdoc programs share [one helper](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/heredoc_nowdoc/nowdoc.inc). Two [constant expression tests](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/constexpr/gh7771_2.phpt) each include a class definition. The runner verifies each helper’s SHA-256, copies it beside PHP’s temporary script and supplies the same bytes to Kin via `--source-unit NAME SOURCE`. Each file has its own `strict_types` setting. The calling file controls scalar argument conversion, while the file that defines the function controls return conversion.

Kin accepts `include`, `require` and their `_once` forms in global scope, functions, methods and closures. A helper that reaches the end returns integer `1`. A bare `return;` gives `null`, and an `_once` that skips the file gives boolean `true`. An explicit return can even hand the caller [an array of closures](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/anon/bug77652.inc).

Repeat `--source-unit NAME SOURCE` for up to 64 helpers within the 1 MiB budget. Use an exact relative name like `includes/foo.inc` or `__DIR__ . '/includes/foo.inc'`. Kin rejects duplicate names and empty, `.` or `..` path components. Each helper shares variables with its caller but has its own namespace, imports, `__DIR__` and `__FILE__`.

Generated Composer maps can exceed Linux’s limit for a single argument. With `--php --bundle MAIN_BYTES`, pass decimal byte counts instead of source text to `--source-unit` and `--prepend-unit`. Write the main program followed by each helper in argument order to stdin, with no separators. Missing units contribute no bytes. Bundles allow 64 ordinary entries and up to 64 candidates per loader, with 128 entries total. Names and sources still share the 1 MiB budget. Kin rejects truncated or trailing data and never opens the supplied paths.

`--php --application-bundle MAIN_BYTES` opts into a larger manifest for trusted applications. The main program still fits in 1 MiB. Source bytes, assets, names, loader paths, directory listings and script arguments share 6 MiB, with a separate 6 MiB ceiling on compiled includes counting repeated expansions. The manifest allows 640 entries total, up to 64 ordinary source or missing entries and up to 576 candidates per loader. The same path and loader restrictions apply.

In application bundles, pass `--asset NAME SIZE` after `--source-name` and before any `--directory-order`. Append the exact bytes to stdin after the source units, in argument order. Assets can contain non-UTF-8 data. They participate in file reads and directory listings without becoming PHP include candidates.

Pass `--mtime NAME SECONDS` after the assets and before the directory listings to supply a file’s modification time. Each name must identify an existing bundled file and appear at most once in the timestamp list. `filemtime()` returns the signed Unix seconds supplied for that file. `touch()` with explicit modification seconds in the reference filesystem’s range updates only this request’s metadata. Neither operation accesses the host filesystem. Creation, access-time reads, implicit current times and files without supplied timestamps stay unsupported.

An application bundle can declare one empty, request-local directory with `--scratch-directory NAME MASK` after the directory listings. Use a single unused name and a decimal permission mask, for example `cache 18` for octal `0022`. Kin accepts up to 16 `tempnam()` files with 1 MiB of combined contents. It handles `chmod()`, two-argument string writes with `file_put_contents()` and renames to unused names inside that directory. These files never reach disk, replace an input asset or become executable units. Kin refuses nested destinations, unknown directories and fallback to the host temporary directory.

`--loader-unit LOADER NAME SIZE` adds a candidate for `require $file` or `include $file` inside a previously supplied loader. Use source text instead of `SIZE` outside bundle mode. Paths must be absolute at runtime. Kin resolves `..` only through known directories within the supplied tree, then checks the result against that loader’s candidates. This limits dynamic dispatch, not visibility to other PHP operations.

To compare an installed Laravel application, run `python3 laravel_tests.py /path/to/app --php /path/to/php-8.5.7`. Use a trusted fixture: the reference CLI executes its code. Each probe requires the original `vendor/autoload.php`. The runner compares Composer’s startup helper keys in order, Laravel’s `retry()` after two exceptions, container resolution, a nested array lookup and a string operation. It also checks the autoload order for `Application` and uses reflection to exercise path bindings without calling its constructor.

The Finder probe uses Symfony’s unchanged subclass of [`SplFileInfo`](file_info.blood) to inspect and read `config/app.php`. It compares relative and real paths, filename, type, size and contents using only supplied files. PHP distinguishes `getFilename()` from `getBasename()` even without a suffix: for `/app.php` they return `/app.php` and `app.php` respectively. `getPath()` returns an empty string. Inspecting one file does not exercise discovery of the configuration directory.

Two more probes enumerate a flat `config` directory of regular PHP files using `Directory` and Symfony’s `RecursiveDirectoryIterator` subclass. PHP’s `FilesystemIterator` skips `.` and `..` by default, but its subclass `RecursiveDirectoryIterator` includes them unless the caller asks to skip them. The iterator casts to the current filename, while the `SplFileInfo` it returns casts to the full pathname.

The discovery probe calls Laravel’s protected `LoadConfiguration::getConfigurationFiles()` through reflection and compares the sorted names and absolute paths. Symfony Finder checks `hasChildren()` after its directory filter accepts an entry and before the outer file and name filters see it. During `foreach`, PHP omits `RecursiveIteratorIterator` from that callback’s backtrace. Calling `rewind()` explicitly puts it back. Kin rejects a child traversal through these user filters. Discovery alone does not load or merge the settings.

The `--kernel` suite also runs `LoadConfiguration` without a configuration cache or callback. It supplies both flat configuration directories and the skeleton’s `storage/framework/views/.gitignore` to establish the compiled view directory. Laravel loads the framework defaults through a path containing four `..` segments. PHP keeps those segments in iterator keys but removes them from `getRealPath()`. Kin checks each parent against the supplied files. The probe compares the cache flag, environment and entire serialized configuration without printing the settings. It stops before provider boot.

Symfony’s `ArgvInput` distinguishes `--version` from `--help`, and its `ConsoleOutput` writes formatted lines to separate output and error streams. The latter checks `php_uname('s')` before choosing a stream. Kin supplies only `s` and `m` from the Linux x86-64 profile. Hostname, kernel details and the combined report remain unsupported. Laravel’s container utility also looks for contextual attributes. Even an unannotated parameter triggers autoload of the interface when PHP filters attributes by subtype.

Tested with Laravel 13.11.0 and Framework 13.49.0 without dev packages, using both optimized class maps and PSR-4 lookup. The latter checks multiple directories before finding `Illuminate\Support\Str`. The runner supplies confirmed misses explicitly. An unknown file stops Kin rather than silently changing the search order. Other dependency sets can exceed the bundle limits. These probes do not boot the application, run Artisan or exercise HTTP serving.

Add `--bootstrap` on a PSR-4 installation (`optimize-autoloader` off) to run the skeleton’s unchanged `bootstrap/app.php`. This compares the class loading sequence, application version and path, container identity, event and router bindings, and `isBooted()`. Both runtimes return `false` for that last check. Laravel has constructed and configured the application, but the kernel has not booted its providers. The optimized map plus bootstrap sources exceed the 1 MiB budget.

`--kernel` includes the bootstrap check and resolves Laravel’s console kernel twice, comparing the autoload sequence and singleton identity. Use a separate fixture with optimization off and four directories under `vendor/laravel/framework/src/Illuminate/` in Composer’s `autoload.classmap`: `Support/`, `Collections/`, `Reflection/` and `Conditionable/`. Regenerate the loader without dev packages, plugins or scripts. This keeps PSR-4 misses within the manifest budget. `Collection` loads `EnumeratesValues`, which itself uses `Conditionable`. Kin can now compose these two forward trait imports without making the traits visible before their files load. The kernel is constructed but no command has run.

The Blade probes need the tokenizer extension in the reference CLI. They compare the PHP source that Laravel’s `BladeCompiler::compileString()` produces for five small templates, the framework’s `health-up.blade.php` and the skeleton’s `welcome.blade.php`. Only after an exact match does the runner put Kin’s generated health view in a private cache under Laravel’s filename. `CompilerEngine` computes the filename again, checks timestamps and renders the view twice, with and without an error and with a title that needs escaping. Laravel considers a view stale when its modification time equals the cached copy’s, so the runner dates the private copy one second later. The probe uses separate compilation and rendering processes, with no HTTP request or `LARAVEL_START` timer.

The stale cache probe gives the source and a PHP-compiled copy identical timestamps. Laravel’s `compile()` appends a path comment to the generated PHP and compares its hash with the existing file. If the bytes match, Laravel calls `touch()` with the source timestamp plus one second. The probe checks expiration before and after, the exact time difference and the final file hash. Replacing a changed file remains unsupported.

The cold cache probe starts without a compiled file. It compares the permissions and every byte Laravel writes through `Filesystem::replace()`, including the path comment. On Linux, PHP [takes at most 63 bytes from the prefix basename](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/file.c#L689-L696), [adds 13 base-32 characters](https://github.com/php/php-src/blob/php-8.5.7/main/php_open_temporary_file.c#L140-L164) and then gets another six from `mkstemp()`. The check ends after reading the generated PHP, before rendering it.

Laravel hashes `v2` followed by the view path relative to the configured base. Kin uses libxxhash’s canonical byte order for `hash('xxh128', ...)`, including raw output and integer seeds. The one-shot `hash()` and `hash_file()` subsets also accept `md5` and `sha1`. They exclude secret options for xxh128 and incremental hashing. File hashes use supplied bytes or supported in-memory streams. Pass a NUL byte in the filename and [PHP 8.5.7 blames argument #1](https://github.com/php/php-src/blob/php-8.5.7/ext/hash/hash.c#L369-L375), the algorithm, even though the filename is argument #2.

Laravel’s `CookieValuePrefix` binds a cookie to its name with HMAC-SHA1. The kernel suite checks an old key followed by the correct one, then a different cookie name. Kin delegates `hash_hmac()` to OpenSSL 3 for MD5, SHA-1, SHA-256 and SHA-512, including binary output. PHP accepts xxh128 for the view cache but rejects it for HMAC and wraps the key in a `SensitiveParameterValue` in the exception trace.

Kin’s `--tokenizer` enables [lexical tokens](tokenizer.blood) for UTF-8 template fragments up to 8,192 tokens. It handles ordinary words, decimal integers, simple strings, operators, comments and tag boundaries. Complex numeric literals, qualified names, casts, interpolation, heredocs and `TOKEN_PARSE` are outside this subset.

Use a clean `--kernel` fixture without `.env` or `bootstrap/cache/config.php`, with `bootstrap/cache/packages.php` already generated by package discovery. The runner clears the reference process environment and runs Laravel’s environment, configuration and exception bootstrappers in sequence. Dotenv suppresses a missing file warning with `@`, but PHP still invokes an installed error handler. Laravel converts a subsequent user warning to `ErrorException`. At this point `hasBeenBootstrapped()` is true while `isBooted()` is false.

The environment, facade and console request probes use `LoadConfiguration::alwaysUse()` with test settings instead of scanning configuration directories. Laravel reports cached configuration even though no cache file exists. Kin uses Symfony’s mbstring polyfill for the UTF-8 setting. Separate probes read and change settings through the Config facade and, with `--filter`, construct a console request from `app.url`. The larger probes explicitly require shared contracts and traits in both runtimes to stay within the loader limit.

The provider probe constructs a minimal `Application` directly. Laravel’s `BootProviders` runs its base providers and a test provider, injects the application’s own event dispatcher into `boot()` and fires the boot callbacks only once across two calls. This application reaches `isBooted() === true`. It does not load the skeleton’s full provider list or routes.

The package and kernel probes need a writable fixture root. They create temporary bootstrap directories with a minimal cached configuration and a copy of the fixture’s package manifest. PHP warms the service cache, then both runtimes use the same files. This avoids regenerating the fixture’s own `services.php`. Even with an empty `app.providers` list, Laravel discovers Carbon and Termwind and defers Tinker until `command.tinker` is needed. The package probe checks registration before booting providers.

The skeleton route probe uses the same isolated cache with the filesystem provider enabled. With no `app/Listeners` directory, event discovery calls `glob()` on that literal path. Kin handles absolute literal paths proved by supplied files, their parent directories or explicit misses. Wildcards in the final component require a complete supplied directory listing. Kin refuses unknown directories, wildcard parents, braces and escapes. `GLOB_NOCHECK` returns a missing path, but adding `GLOB_ONLYDIR` filters it out. The probe loads the unchanged `bootstrap/app.php` and `routes/web.php` and compares GET and HEAD registration for `/up` and `/` without invoking either handler.

With `--filter`, a second skeleton probe dispatches `GET /up` through the application router with `Accept: application/json`. Laravel still resolves a view finder when it constructs the response factory. In `$app['config']['view.paths']`, both brackets invoke `offsetGet()` on different objects. The probe enables the filesystem and view providers and compares status 200, `application/json` and `{"status":"up"}`. It skips the global middleware stack and does not render Blade.

The front controller probe supplies `$_SERVER` and `$_GET`, then requires the skeleton’s unchanged `public/index.php`. That file loads Composer, calls `Request::capture()` and sends `/up` through `Application::handleRequest()`. The global middleware trims a padded name, converts a whitespace-only query value to null and leaves spaces around a password intact. Even on GET, Laravel checks `post_max_size`. PHP’s `ini_get()` returns the default `8M` while `get_cfg_var()` reports false without a startup setting.

Use a fixture without `storage/framework/maintenance.php` or `storage/framework/down`. The probe directs Laravel’s cache paths to the temporary directory and checks the service manifest path after termination. Kin resolves `__DIR__.'/../vendor/autoload.php'` against supplied files only. Leading parent steps may climb as far as the manifest root. This checks CLI output and status with the isolated providers, not the complete provider list or a network listener.

Add `--defaults` to `--kernel --filter /path/to/filter.so` to run requests with the skeleton’s default providers. Use a disposable fixture and a PHP 8.5.7 CLI with iconv, session and PDO. The reference CLI runs `artisan config:cache` with private cache paths and an otherwise empty environment. A warm-up records application and vendor filenames for the bundle. Both runtimes then execute the same uninstrumented entry point and compare the response, transformed query, cache state and loaded provider names in order. Kin receives the generated caches and source files. It does not discover dependencies on disk.

The first `--defaults` comparison runs Laravel’s `PackageManifest::build()` against `composer.json` and `vendor/composer/installed.json` supplied as data. Kin writes `packages.php` in a private directory. The runner checks its bytes against PHP’s own build and the fixture’s installed manifest before using Kin’s copy for requests. A stale fixture or different output stops the run before either runtime loads that copy.

Use `--artisan` instead of `--defaults` with a reference CLI that also includes DOM and mbstring to run the skeleton’s unchanged `artisan --version`, `artisan route:list --json`, `artisan help migrate --format=json`, `artisan config:show hashing.bcrypt` and `artisan env`. Only the reference warm-up has a shutdown hook to record included files. The comparison checks stdout, stderr and exit status against PHP 8.5.7, including the order, middleware and closure source locations of the four routes in the pinned fixture. Symfony scans its completion resources even for a version query, so the runner supplies that directory in filesystem order, with its files as binary assets. For `env`, Laravel renders a line template and Termwind measures the text with Symfony’s Unicode width table, even for an ASCII message.

The sixth command, `artisan list --format=json --short`, lists all 125 commands in the pinned fixture. It omits argument and option definitions. The detailed listing without `--short` exceeded the runner’s 600-second timeout. All six probes use PHP-generated caches. The help probe describes the migration command without running it. The configuration probe renders the heading and three values through Laravel’s two-column template.

The compiler groups the temporary slots released at the end of an expression into one instruction. Kin still releases them in reverse order and pauses for a pending destructor before touching the next slot. The short listing now fits within the same million-instruction application limit, with an independent ownership check after every instruction.

Termwind parses console markup with legacy `DOMDocument::loadHTML()`. The opt-in `--dom-html` reader uses [libxml2](html.c) to parse up to 64 KiB of in-memory HTML and [Blood](dom.blood) to build a snapshot with tag lookup, attributes, child lists and siblings. The snapshot stops at 512 nodes, 32 levels or 256 KiB. Parser diagnostics, file loading, XML parsing, live updates and general DOM mutation are outside this probe. On libxml2 2.9.14, an unlabelled UTF-8 `é` becomes `Ã©` while `&#233;` becomes `é`. Termwind prefixes the document with `<?xml encoding="UTF-8">` so both produce `é`.

The four configuration-cached JSON `--defaults` requests use separate caches. `GET /up` sends JSON and `HEAD /up` returns the same 200 status without a body. `POST /up` returns 405 and lists GET and HEAD in the JSON error. `GET /missing` returns 404. Unlike the health path, this last request checks the maintenance marker before it reaches the router. The runner supplies an explicit miss only after checking the fixture.

A fifth request repeats `GET /up` without running `config:cache`. Laravel discovers both configuration directories, merges settings and reads the skeleton’s `bootstrap/providers.php` during provider registration. The probe still supplies the package and service manifests. This tests the unchanged front controller through the CLI, without a network listener.

Two more requests ask for HTML at `/up`. Both runtimes call `Application::handleRequest()` directly because `public/index.php` defines `LARAVEL_START`, which adds elapsed time to the page. The runner compares every byte without stripping the timer or changing the template. PHP warms a private Blade cache first. One request uses a fresh copy and the other starts with equal timestamps, forcing Laravel to recompile during dispatch. Its path includes `Http/../resources`. Stream reads and status checks both require evidence of the intermediate directory in the bundle.

The `--defaults` welcome probe bootstraps the HTTP kernel and calls `view('welcome')->render()` directly with a PHP-warmed view. Use a skeleton without a Vite dev server or built assets. The template checks for a fonts manifest even when there is no JavaScript build. The runner compares the entire page, including inline CSS and SVG. This probe does not dispatch the `/` route or exercise session and cookie middleware.

The separate HTML `GET /` probe dispatches the skeleton’s web route through its unchanged `public/index.php`. Unlike the health page, the welcome view does not print elapsed time. Its private configuration uses a disposable application key, array sessions and an array cache. This requires OpenSSL in the reference CLI. The CLI comparison covers the body, status and application state, not HTTP transport, cookie headers or session persistence between requests.

Kin first compiles the welcome template into an empty private directory. The runner checks the entire file, including Laravel’s path comment, against both PHP’s standalone compilation and the application’s warmed cache. Only then does it supply Kin’s bytes as a linked source for the request in a second process. The running application cannot execute arbitrary files written to its scratch directory.

`Uncached HTML GET /` repeats the request without `config:cache`. Both runtimes get the same test settings in `$_ENV` and discover the configuration files themselves. This still uses the package manifest and the verified compiled view.

Both `Cold services GET /up` and `Uncached HTML GET /` start without `services.php`. Laravel checks that the directory is writable, builds the list of eager and deferred providers and writes the manifest during dispatch. The runner discards the tracing run’s copy and compares the entire generated file along with the response. PHP reports a writable directory but returns `false` for `is_writable()` on a missing file inside it.

Laravel running on PHP issues a `cart` cookie for both runtimes. The middleware must recover `basket` for `cart` and return `null` for the same encrypted value under another name and for malformed input. Laravel checks the MAC with `hash_equals()` before decrypting. Even in weak typing mode PHP refuses to compare a number with a string. Kin checks both types before passing the bytes to OpenSSL’s `CRYPTO_memcmp`. The [upstream hash test](https://github.com/php/php-src/blob/php-8.5.7/ext/hash/tests/hash_equals.phpt) runs separately from the Zend selection.

`Response cookies` calls the HTTP kernel directly so it can inspect Symfony’s response object. The PHP CLI returns an empty `headers_list()` even after sending a cookie. Each runtime decrypts its own outgoing cookies, validates their names and checks the values against that request’s session ID and CSRF token. The runner compares the page and cookie attributes, including `HttpOnly` on the session cookie and its absence on `XSRF-TOKEN`. Random tokens and ciphertext never enter the output. This checks framework behavior before any browser or network transport.

Two more requests reuse that kernel and Laravel’s array session handler. Before each request the probe clears the active session attributes and changes the ID. Replaying the original encrypted cookies recovers both the saved ID and CSRF token. Truncating just the session cookie recovers neither, even with the original `XSRF-TOKEN`. This exercises three requests in one process, without persistent storage across processes.

`Form submission` registers two test routes in Laravel’s `web` middleware group. A GET supplies the cookies for three POST requests. With the encrypted `XSRF-TOKEN` value in `X-XSRF-TOKEN`, the route validates and returns the trimmed title as JSON (200). With the same cookies but an invalid header, Laravel returns `CSRF token mismatch.` (419). With a valid header and a whitespace-only title, Laravel loads its English validation messages and returns `The title field is required.` (422). The runner supplies `$_POST` directly. It does not parse a wire request.

For this request the runner adds `--openssl` after `--iconv`. Kin uses libcrypto for AES-128-CBC and AES-256-CBC with exact key and IV lengths, standard padding and either Base64 or raw output. PHP writes `null` to the caller’s tag variable for CBC, even when it already holds a string. Other ciphers, key resizing, IV repair and general OpenSSL support are outside this experiment.

The separate `--kernel` environment file probe points Laravel at a temporary directory with a synthetic `.env`. It checks a UTF-8 signature, quotes, boolean conversion and variable interpolation. Symfony ships alternative function declarations for different PHP versions. Kin uses the active declaration’s types and defaults when both branches agree on parameter names, references and variadics. The mbstring polyfill uses `--iconv` for UTF-8 to UTF-8 conversion only. On the pinned Linux build, `//IGNORE` skips illegal bytes but an incomplete final character still returns `false` with a notice.

These probes enable three limited CLI options in order. `--iconv` supports `iconv_strlen()` and `iconv_substr()` for UTF-8, ASCII and Latin-1. The Linux reference checks the entire string even for an empty slice. `--session-interfaces` supplies the three session handler interfaces for signature checks, without tentative return type diagnostics or session storage. `--pdo-constants` exposes PDO fetch modes and `ATTR_EMULATE_PREPARES`. It cannot open a database. The view finder checks template directories even for JSON, so the bundle includes sample files from those directories without rendering them.

The `--kernel --filter` Eloquent probe needs PDO in the reference CLI but no database driver. It checks mass assignment, boolean and JSON casts, dirty attributes and a model query. Laravel also compiles a join with nested conditions for SQLite, MySQL and PostgreSQL. The probe compares generated SQL, binding order and types without executing any SQL. PostgreSQL prepares `true` as integer `1` by default and as the string `"true"` with emulated prepares. An empty `whereIn` becomes `0 = 1` on all three grammars.

The same probe hydrates two orders from supplied row objects and two buyers from arrays. Eloquent matches both orders to the first buyer and leaves the second buyer’s collection empty. Following an order back to its buyer returns the original object. JSON includes the nested buyer’s attributes but stops before repeating the orders. A hidden note is readable on the model and absent from the JSON.

Add `--pdo-sqlite /path/to/pdo_sqlite.so` to that run to execute real SQL. Use the shared extension from the reference PHP 8.5.7 build (`--enable-pdo --with-pdo-sqlite=shared`). Each runtime creates its own `sqlite::memory:` database. Laravel creates both tables, inserts rows with positional bindings, filters active orders, eager loads buyers’ orders and counts a missing match. Without an explicit type, `bindValue(1, 7)` binds text, even though PHP received an integer. Laravel explicitly selects `PDO::PARAM_INT` for integers.

The string-key probe saves two models each with Laravel’s `HasUuids` and `HasUlids`. It checks the key type, UUID version or ULID format, distinctness and lookup, not equality between random IDs. Ramsey’s UUID generator checks `getmypid()` when managing its sequence. [The regression control](regressions.py) runs PHP’s `getmypid_basic.phpt` source and checks the exact child PID instead of accepting any integer.

Kin’s `--pdo-sqlite` replaces `--pdo-constants` for these probes only. [Blood](sqlite.blood) keeps up to four private 256 KiB database images per request. [SQLite](sqlite.c) prepares and runs one statement at `execute()` time, then closes the handle. Each result is limited to 256 rows and 64 KiB including column names. The probes cover integer, NUL-free UTF-8 text and null values with unique columns and `fetchAll` in associative, numeric, mixed or object mode. Files, attachments, extensions, streaming cursors and general PDO compatibility are outside this experiment. Use trusted inputs only.

[PDO accepts `id` and `:id` for the same binding](https://github.com/php/php-src/blob/php-8.5.7/ext/pdo/pdo_stmt.c). Rebinding replaces the value for every occurrence of `:id`, but leaves the SQL literal `':id'` alone. Kin requires all slots to be bound and refuses unknown or overlapping slots.

Even `foreach (new ArrayIterator([]) as $v) {}` affects later object IDs. In a fresh PHP process the iterator takes ID 1 and [the hidden loop cursor](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_iterators.c) takes ID 2. The next two live objects get IDs 2 and 1. Laravel’s schema grammar reduces an empty collection of foreign keys. Missing that cursor swapped IDs 72 and 73 on a subsequent two-row query, even though every field matched. The probe compares raw object dumps to catch this.

SQLite constraint failures during `execute()` raise `PDOException`. PHP gives both duplicate and missing required values the **string** code `"23000"` and SQLite driver code 19. [Laravel reads the message](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Database/SQLiteConnection.php) to distinguish a duplicate from a `NOT NULL` failure. A failed repeat execution leaves the statement’s previous `rowCount()` intact. The next successful execution clears its error. Other SQL errors and unsupported operations still stop Kin.

Two pieces of SQLite state live beyond a statement. [PHP returns the last insert ID as a string](https://github.com/php/php-src/blob/php-8.5.7/ext/pdo_sqlite/sqlite_driver.c#L219-L224) and ignores the sequence name Eloquent passes. [PDO updates `rowCount()` only when the first step finishes without a row](https://github.com/php/php-src/blob/php-8.5.7/ext/pdo_sqlite/sqlite_statement.c#L47-L66). After a two-row insert, a fresh query matching nothing can report 2 while a fresh query matching both rows reports 0. Count results with `SELECT COUNT(*)` instead.

[Laravel’s `unprepared()`](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Database/Connection.php#L654-L669) uses `PDO::exec()`. SQLite discards the result rows here: even `exec('select ...')` can return 2 after a two-row insert. Kin accepts one statement under the same restrictions as `prepare()`. `query()` returns a buffered statement. Floating-point results retain their binary precision, including the difference between 1 and 1.0000000000000002. The Laravel probe doubles two prices, rolls back and reads the original amounts through `FETCH_COLUMN`.

SQLite `INSERT`, `UPDATE` and `DELETE` with `RETURNING` use the same bounded result buffer as `SELECT`. A fresh statement can insert two rows, return both and still report `rowCount()` zero. [Laravel’s query builder](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Database/Query/Builder.php#L4319-L4393) gets IDs 6 and 7 from the first batch. Ignoring a duplicate then inserting Sam returns only ID 9: the ignored row consumed ID 8 on this autoincrement table. The probe also checks an all-duplicate batch, a mixed upsert and the final stored rows. Kin exhausts results during execution, so it does not model a pending write cursor across statements.

The SQLite probes boot Laravel’s `DatabaseServiceProvider` with a private configuration. Before the first statement, the connection holds a closure. Afterward it holds a `Pdo\Sqlite` instance: `PDO::connect()` returns the driver subclass, while `new PDO()` returns `PDO`. Laravel’s schema builder checks for tables and creates both tables with a unique buyer name and an index on `buyer_id`. SQLite requests `REINDEX` permission to populate a new index. Kin allows that step only during index creation.

The [migrator](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Database/Migrations/Migrator.php) discovers all three skeleton files with `glob()`, records one batch and finds no work on the second run. The probe checks eight tables, rolls the batch back in reverse order, checks that all eight disappeared and runs the migrations again. Only the private SQLite image changes. Even a `DROP TABLE IF EXISTS` that finds nothing preserves the previous statement’s change count.

Laravel switches connections with `$this->app['config']['database.default'] = enum_value($name)`. PHP calls `offsetGet()` on the application and `offsetSet()` on the returned repository. Even the order matters: a call on the right runs before `offsetGet()`, but a bare variable on the right can pick up a value changed by that getter.

The cache probe runs the skeleton’s unchanged `0001_01_01_000001_create_cache_table.php` migration against private memory. Its anonymous class needs Composer to load `Migration`. PHP loads an anonymous class’s parent, traits and interfaces before it evaluates the constructor arguments. The probe checks cache insertion and removal, a two-attempt rate limit, and two lock owners taking turns on the same connection. It does not test concurrent workers or real-time expiry.

The queue probe runs the unchanged jobs migration. [Laravel’s database queue](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Queue/DatabaseQueue.php) reserves a raw JSON job, calls a handler that reads an order and releases the job, then retries and deletes it. Release creates a new row with a new ID but keeps the payload and attempt count. A second queue stays untouched. The probe compares PDO’s driver and version attributes, so both executables need the same SQLite version. It runs in one process without a worker daemon.

The object job uses [SerializesModels](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Queue/SerializesModels.php). The original order still contains a lamp when a separate query changes the row to a chair. Laravel’s handler sees the chair because it reloads the model by ID. The comparison checks the handler output and automatic job deletion, not the randomly generated job UUID.

The users migration creates the sessions table. [Laravel’s handler](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Session/DatabaseSessionHandler.php) can validate an expired session ID even when reading it returns an empty string. Garbage collection removes the row. Three fresh stores also check that a flash message lasts one more cycle and `migrate(true)` replaces the ID without replacing the CSRF token.

The session guard loads the skeleton’s unchanged `App\Models\User` through Eloquent. `loginUsingId()` rejects a missing record and rotates both the ID and CSRF token for a valid user. A new guard retrieves that user, serializes the visible fields and logs out. A third guard sees a guest. Login by ID does not check credentials.

The credentials probe creates a user through the skeleton model. Laravel ignores the supplied ID and verification date, hashes the password and hides it in JSON. Reassigning that hash leaves the password unchanged. The probe marks the email verified without sending mail, then calls `attempt()`. A wrong password leaves the guard anonymous and the session ID unchanged. The right one identifies user 1 and rotates the session ID. The probe compares these outcomes and the algorithm metadata, never the random salts or session IDs.

The protected route sends five requests through one HTTP kernel and one session guard. A guest gets 401. After login by ID, the owner gets 200. Asking for someone else’s account gets 403 and consumes the second attempt: [Laravel counts the hit before calling the route](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Routing/Middleware/ThrottleRequests.php#L152-L166). Even the owner then gets 429. Logout returns to 401 because authentication runs before throttling. The probe compares JSON bytes, status, media type, remaining attempts and the presence of `Retry-After`, not elapsed time or a shared cache.

The [signed URL probe](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Routing/UrlGenerator.php#L370-L391) uses an unsaved order with ID 7 and a fixture key. Laravel substitutes the model into `/orders/{order}`, sorts the query parameters and encodes a space as `%20` and a literal plus as `%2B`. Both absolute and relative links verify. Adding `page=3` fails verification unless the verifier explicitly ignores `page`.

The validation probe lets a buyer keep their own unique name, rejects another buyer’s name and checks a list of IDs and an active order. SQLite’s `json_extract` returns the JSON number `42` as an integer. A direct Eloquent query for the string `"42"` finds nothing, but Laravel’s [presence verifier](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Validation/DatabasePresenceVerifier.php#L78-L96) casts the result to text. The `exists` rule accepts `"42"` and rejects `"042"`. `json_type` also distinguishes a present key set to null from an absent key.

Laravel [groups nested SQLite updates into a merge patch](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Database/Query/Grammars/SQLiteGrammar.php#L373-L400). Updating `prefs->note` to `null` removes the key even if it already held JSON null. Updating `mail.daily` preserves `mail.hour`, but a new `tags` array replaces the entire old array. `whereJsonLength(..., 0)` matches an existing number and skips a missing path. Kin permits `json`, `json_patch`, `ifnull` and `json_array_length` for these operations. Virtual tables such as `json_each` remain disabled.

One probe saves, updates, reloads and deletes an order with timestamps disabled. Another handles and terminates three requests through one HTTP kernel with `SubstituteBindings` on `/orders/{order}`. Laravel loads the buyer for orders 7 and 2 and returns the route’s JSON 404 for missing order 42. This minimal application runs in process without the skeleton’s global middleware, a network listener or persistent storage.

The transaction probe inserts order 8, cancels a nested insert of order 9 and commits the outer transaction. Only the outer `afterCommit` callback fires. PHP still reports `"9"` from `lastInsertId()`. A separate rollback restores all three orders after a delete. Kin models this single-connection behavior with up to eight image snapshots per connection. There is no native transaction spanning calls, locking or concurrency.

The Laravel skeleton [enables foreign keys by default](https://github.com/laravel/framework/blob/v13.49.0/src/Illuminate/Database/Connectors/SQLiteConnector.php#L86-L96). Kin allows only the `foreign_keys` pragma and remembers it per connection. [SQLite ignores changes inside a transaction](https://www.sqlite.org/pragma.html#pragma_foreign_keys), so disabling checks there still leaves an orphan insert subject to SQLSTATE `23000`. Deleting one buyer also deletes both orders but reports just one affected row. Rolling back restores all three rows. Deferred checks at commit are outside the snapshot model.

For a buyer without orders, `withCount()` gives zero and `withExists()` gives false. Both `withSum()` and `withAvg()` return null for that buyer, but calling `sum()` directly on the empty query returns zero. The other buyer’s order IDs average 4.5.

The many-to-many probe attaches two orders, sorts them by a pivot column and calls `sync()` to remove one and update the other. The loaded collection still contains two orders until `refresh()`. The detached ID keeps its original array key, so a single removed ID can appear at index 1.

The cursor probe constructs an Eloquent lazy collection, inserts another order, breaks after two models and iterates again. Laravel runs the query on iteration. Kin buffers each bounded result at `execute()` and shares one position across `fetch()`, `fetchColumn()` and `fetchAll()`. PHP consumes a row **before** checking a `fetchColumn()` index. An invalid index throws `ValueError` while rows remain and returns `false` at the end. A SQL `NULL` instead returns `null`.

Laravel’s `toRawSql()` displays `O'Reilly` as `'O''Reilly'` while leaving question marks inside string literals alone. The executed query still uses bound parameters. [PDO SQLite’s quoting function](https://github.com/php/php-src/blob/php-8.5.7/ext/pdo_sqlite/sqlite_driver.c) preserves invalid UTF-8 but rejects NUL even for `PARAM_LOB`. This `PDOException` has integer code `0` and no driver error info. Laravel checks both cases before calling PDO and can display binary strings as hex instead.

The same `--kernel` run separately constructs the HTTP kernel and router, registers a prefixed GET route, creates a request with duplicate query keys and builds a response with a custom header. PHP keeps the last scalar query value while preserving the original URI. Laravel’s prefix code assigns inside `empty()`: even when the trimmed value is `"0"` and tests empty, the assignment still happens. These comparisons do not dispatch the request or send a response.

For PUT, PATCH, DELETE and QUERY, Symfony calls `request_parse_body()`. Setting `$_SERVER['CONTENT_TYPE']` in PHP code does not set the CLI’s native content type. [PHP validates the options first](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/http.c#L327-L346), then throws `RequestParseBodyException`. Symfony catches it and uses `$_POST` and `$_FILES`. Kin models that CLI path, excluding non-UTF-8 option names. It does not parse multipart uploads.

The JSON probe first captures a CLI POST. `php://input` is empty even when stdin carries a source bundle. Opening it with `w+` still gives a read-only `rb` stream. For nonempty bodies the probe passes bytes to Symfony’s `Request::create()` and then calls Laravel’s `createFromBase()`. Laravel reads `9223372036854775808` as a float, while Symfony’s `toArray()` asks PHP to preserve large integers as strings. For malformed JSON Laravel falls back to the query parameter and Symfony throws. No HTTP listener is involved.

For Symfony’s typed input and request path checks, run `make filter` and add `--filter .tools/php-8.5.7/modules/filter.so` to the `--kernel` comparison. Only the reference CLI loads the shared object. Kin’s opt-in `--filter` implements scalar raw, decimal integer and boolean `filter_var` operations with scalar and null-on-failure flags. Other filter modes, callbacks, nested options and array transformations remain unsupported. `FILTER_VALIDATE_INT` rejects `"02"` even though PHP casts it to 2. The comparison includes Symfony’s exception for that input.

With `--kernel --filter`, the runner also dispatches six requests through one standalone Laravel router. It checks a middleware header, HEAD’s empty body, JSON conversion, the exceptions for a missing route and a disallowed POST, then a successful request with a URL-encoded name. Both runtimes explicitly require eighteen contracts and traits before Composer loads the rest. The probe uses a container and event dispatcher directly, without the application kernel, a network listener or an HTTP server.

The application dispatch probe uses the larger manifest without preloading contracts. It boots the base providers of a minimal `Application`, resolves its own router and sends two GET requests through it. Both return 200, first with `hello Jo Li` and then `hello Ada`. Two POST requests use a controller with an injected service, request and integer route parameter. The JSON number `3` wins over the query string `"1"` on the first request. The second has an empty JSON object and returns `"1"`. This goes through the application’s router directly, without `Http\Kernel::handle()`.

The kernel probe supplies `$_SERVER` for `/hi/Jo%20Li` and invokes Laravel’s unchanged `Request::capture()` and `Application::handleRequest()` on a fresh minimal application. The HTTP kernel runs its bootstrap sequence, passes the request through test middleware, sends `hello Jo Li` to CLI output with status 200 and terminates. The route gets `Jo Li`, while the terminating middleware still sees `hi/Jo%20Li`. The application callback sees a Carbon start time that the kernel clears after termination. The probe checks that `isBooted()` changes from false to true. This does not run the stock front controller, the skeleton’s middleware or a network listener.

The separate POST capture checks a cookie, an HTTPS host and a custom header. Laravel reports POST as the real method and PATCH as the effective method because the form contains `_method=PATCH`. The same key returns `book` from `query()` and `pen` from `input()`. The PHP fixture uses native mbstring. Kin supplies Symfony’s mbstring polyfill and its Unicode lowercase table for the case-insensitive JSON content type check.

PHP activates `$_ENV` when it compiles a file mentioning the variable, even inside a function that never runs. Supplying the file is not enough: Kin waits until the loader selects it. This matters when dotenv loads its environment adapter.

Dynamic libraries can contain calls to unavailable extensions. Kin stops with status 2 if execution reaches an unresolved call in a loader candidate or its dependencies. The main program still rejects unknown global calls before execution.

In a named main script, `require_once __DIR__ . "/{$classname}.inc"` can select among supplied `.inc` and `.php` files. Kin compiles the candidates in advance but links only the exact match. All candidates must parse. An unknown path stops execution without searching the host.

With `--source-name`, `realpath`, `file`, `file_get_contents` and `fopen` recognize the exact absolute names of supplied files. Kin never asks the host filesystem to resolve a path. [Zend’s string-key test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/dim_assign_001.phpt) opens its two-line helper with `r+` but only reads it. Kin permits those reads and rejects writes and truncation.

PHP registers the main script before its first statement, so `include_once __FILE__` returns `true` immediately. A plain `require __FILE__` runs the script again in the caller’s scope. Kin supports one level of reentry for a named main script, including [two separate calls that return anonymous objects](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug72594.phpt). It refuses deeper reentry if execution reaches it.

An included [function can load a sibling](https://github.com/php/php-src/blob/php-8.5.7/tests/lang/include_variation2.phpt) even after the file defining it has returned. The runner puts the main directory on `include_path`, so a bare `require 'part.inc'` checks there first. `require __DIR__ . '/part.inc'` goes straight to the helper's directory. Kin expands up to eight levels of supplied helpers and refuses cycles, even with `_once`.

Even when `include_path` points nowhere, [a helper can still require its sibling](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/gh10232.phpt). PHP checks the calling file's directory after the search path. Kin models `chdir()` inside the request for the initial directory, `/`, `.` and supplied file directories. It never changes the host directory. If a new search path would select a different helper, Kin refuses to execute the old one. The runner uses `--include-current` for `include_path=.`.

For [autoloaders that concatenate a class name and `.inc`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug39542.phpt), Kin checks the current search order at each call. The same expression can require two different supplied files once each. Computed basenames also accept `.php`, but no directory components. The runner accepts an empty `error_log=` destination. CLI logging writes to stderr up to the first null byte and adds a newline. File and mail destinations remain unsupported.

`--missing-unit NAME` declares an absent file without opening the host path. Unlisted files still stop the experiment. With the pinned CLI's `.:` include path, `include` warns twice and returns false. `require` warns once and throws `Error`, unless [the warning handler throws first](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/require_once_warning_to_exception.phpt). If the only handler calls `restore_error_handler()` on itself, `get_error_handler()` still returns that callable, but the second warning goes to PHP's default handler.

A variable filename can [throw during string conversion](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exceptions/exception_from_toString.phpt) before PHP looks for the file. If conversion succeeds, Kin accepts only `include_once` and `require_once` with the exact absolute path of an already loaded script. No dynamic path opens a file.

PHP’s math fixtures save `__DIR__` in a variable before requiring a shared rounding helper. Kin accepts that prefix only if the variable still matches the script directory when the include runs. The helper checks a tolerance, but Kin must still print the exact bytes that PHP prints.

Put `--prepend-unit NAME SOURCE` before any other helpers to run a startup file. PHP lists the main script first in `get_included_files()` even while the startup file runs, before the main script's functions exist. A `return` hands control to the main script. An [exit stops both](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exit/bug79948.phpt). The runner accepts `auto_prepend_file` only for two pinned companions. Kin compiles both sources ahead of time, so a syntax error in the main script can still surface too early.

Kin compiles `eval()` of literal strings, nowdocs and their concatenations ahead of time. It also accepts a literal from an earlier `const` declaration or variable assignment. Kin checks the bytes again at execution and refuses a changed value. [Repeated failed evals](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug75252.phpt) preserve caller variables and report the same unexpected identifier each time. Arbitrary computed strings, nested evals and general recovery from syntax errors remain outside this subset.

Evaluating `return new class { private $x; };` twice creates two distinct classes even when the source bytes match. For this single-property form Kin reserves 16 declarations per site. In [bug #73816](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug73816.phpt) a single-quoted `sprintf` format varies the property name. Kin accepts one `%s` or `%d` at the end of that identifier and refuses additional fields or statements in the replacement.

A global function can evaluate its first parameter or interpolate it into a [typed closure declaration](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/union_types/type_checking_weak.phpt). Kin links literal first arguments from direct calls in the same file and rejects runtime bytes that match none of the alternatives. Passing `2.5` to an `array|int` parameter in weak mode produces `2` and a deprecation at the parameter line inside the evaluated string. A type error names the caller separately.

Inside `eval()`, [two visibility modifiers on one property](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug75218.phpt) throw `CompileError` even inside `if (false)`. A `catch (ParseError)` misses it. `catch (CompileError)` catches both kinds because `ParseError` extends `CompileError`.

The [dynamic constant test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/constants/dynamic_class_const_fetch.phpt) builds code from two strings per `foreach` row. Kin links the complete strings from literal pairs and refuses unseen combinations. PHP accepts `Foo::{strtolower("CLASS")}` as the class name, but rejects an integer constant name instead of converting it to a string.

An autoloader can evaluate a string from a literal map with explicit keys. Kin reads the offset once and checks the selected bytes. In [GH-7771](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/constexpr/gh7771_3.phpt), reading `D::HW` loads `D`, then loads a second class to resolve the constant. PHP reports the invalid interpolation on line 1 of the second evaluated string, even though both loads use the same `eval()` site.

When [the map lists a parent before its child](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/constexpr/constant_expressions_classes.phpt), parsing the parent does not declare it. Asking for `B::HW` can load `B` first, run statements before `class B extends A`, then call the same loader for `A`. During that second call, `class_exists('B', false)` is still false.

Reading `$a[]` in an evaluated method body fails when the `eval()` runs, even if nobody calls the method. PHP skips `catch` and `finally`, but a [shutdown callback can still autoload another class](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug55007.phpt). `error_get_last()` reports `E_COMPILE_ERROR` and the evaluated filename even with display suppressed.

Inside an included helper, [evaluated code can include a sibling](https://github.com/php/php-src/blob/php-8.5.7/tests/lang/include_variation3.phpt). Its `__FILE__` ends in `eval()'d code` but `__DIR__` still names the helper's directory. Kin only resolves files supplied to the CLI.

An autoloader can use `eval("class $name {}")`. Kin reserves one class per interpolated declaration site and checks the completed string before publishing the name. It accepts an empty body or a single method where the name also starts a single-quoted string. It refuses qualified names, extra declarations and a second distinct name at the same declaration site. Neither `instanceof` nor a `catch` clause loads a missing class. `is_subclass_of('X1', 'X2')` can load `X1` while leaving `X2` alone.

The same `eval("new $name();")` can construct different classes. In [Zend bug #31102](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exceptions/bug31102.phpt), the first constructor throws. The next loader defines a class and throws before its constructor runs. When a third lookup fails, PHP reports the error inside the evaluated string and keeps `eval()` in the trace.

PHP gives the body [a filename of its own](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/output_started_at_eval.phpt) but leaves it out of `get_included_files()`. A literal uses its opening line. Appending `. ''` can move the reported line to the closing parenthesis even though the bytes stay identical. `eval('')` returns `false`; one space changes the result to `null`. Inside a method the body shares local variables and `$this`. `self::class` can name the class even though `__CLASS__` and `__METHOD__` are empty.

A private `__invoke` in an evaluated class raises a warning before the class exists. If the error handler throws, PHP skips the body but still registers the class. A handler that throws on the deprecated `(integer)` cast interrupts parsing earlier, so even unconditional function declarations in that string stay unavailable.

[Repeated includes](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/get_included_files_basic.phpt) can execute the same code twice, but `get_included_files()` and `get_required_files()` list each helper once, in execution order. Both omit stdin. PHP records the file before its first statement. If the caller [catches an exception from the helper](https://github.com/php/php-src/blob/php-8.5.7/tests/lang/throw_variation_001.phpt), `require_once` still skips it.

Inside a helper, `debug_backtrace()` shows the include without arguments. Call it from a function inside that helper and the include frame gains a path argument, even with `DEBUG_BACKTRACE_IGNORE_ARGS`. Kin also tracks calling and declaring files for scalar argument errors. General includes, arbitrary cross-file diagnostics and filesystem access remain outside this subset.

`get_declared_classes()` and `get_declared_interfaces()` start with the [pinned CLI’s registered types](reflection_extension.blood). A positive existence check does not mean Kin implements the class. User declarations preserve source order within each file. Aliases appear in lowercase, even when the original class keeps its mixed-case name.

[`number_format`](number_format.blood) keeps integer digits through negative precision and accepts binary separators. `number_format(PHP_INT_MAX, -1)` ends in `810`, but casting the input to float first gives `808`. The float is already too coarse to round to tens. Kin refuses results larger than 1 MiB.

`round()` supports all eight `RoundingMode` cases and their integer equivalents. PHP changes how it scales the result at 23 places. `round(-0.15, -22)` returns negative zero, `round(-0.15, -23)` returns positive zero, and `round(-0.0, -23)` preserves negative zero because the input is already zero.

[`base_convert`, `bindec`, `octdec` and `hexdec`](conversions.blood) skip invalid bytes with one deprecation per call. `hexdec("f!f")` returns 255 while `intval("f!f", 16)` stops at 15. After integer overflow, PHP uses a float and `base_convert` keeps at most 64 output digits, even in binary.

Run `python3 formatted_tests.py --survey attributes/override` to see a directory breakdown. Surveys return a nonzero status for exclusions or disagreements. The [oracle matcher](tests/phpt_match.php) uses PHP's PCRE for whole patterns and embedded `%r…%r` groups. `%a` requires at least one byte across lines; `%A` can match nothing.

The runner also checks 203 [core language programs](https://github.com/php/php-src/tree/php-8.5.7/tests/lang) separately from the Zend count. These include 57 operator cases, 24 `foreach` cases and every argument inspection, assignment order and pass-by-reference fixture. If `f` expects a reference, [PHP rejects `f($b = $a)` but accepts `f($b =& $a)`](https://github.com/php/php-src/blob/php-8.5.7/tests/lang/passByReference_010.phpt). The first assignment still happens before the error. The second lets the function change both variables.

All nine [Unicode escape fixtures](https://github.com/php/php-src/tree/php-8.5.7/tests/lang/string) run as byte comparisons. PHP accepts surrogate halves individually: `"\u{D801}\u{DC00}"` produces six bytes, unlike the four bytes of `"\u{10400}"`. A complete `\u{110000}` is too large. An extra character before the closing brace makes the escape malformed before PHP checks its size.

Both readers accept `CREDITS`, `DESCRIPTION` and the empty `WHITESPACE_SENSITIVE` marker. `FILE` preserves every byte. For `FILEEOF`, [PHP’s runner](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php#L3841) removes trailing CR and LF bytes before either executable reads the program. Spaces and tabs stay intact.

`FILE_EXTERNAL`, `EXPECT_EXTERNAL`, `EXPECTF_EXTERNAL` and `EXPECTREGEX_EXTERNAL` read reviewed sibling files only. The [reader](harness.py) checks each filename and SHA-256 digest before using the bytes. PHP accepts a file containing just `<?php` with no final newline. Three upstream `tests/run-test` controls exercise external expectations separately from the Zend count.

The runner checks `date.timezone`, `allow_url_fopen` and `opcache.save_comments` against the PHP CLI defaults. It never executes setup, skip or cleanup sections.

The runner accepts `0` and `1` for `assert.active`, `assert.bail`, `assert.warning` and `assert.exception`, plus an empty or simple function name for `assert.callback`. PHP prints startup deprecations in registration order. Switching off `assert.active` still evaluates `assert(++$i)`, while `zend.assertions=0` skips the increment. `assert_options()` reports the previous flag as an integer, while `ini_get()` keeps the original spelling, such as `off`.

PHP [calls the assertion callback before it checks the exception flag](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/assert.c#L203-L251). A callback can turn the failed assertion that invoked it into a warning. With exceptions off and bail on, [even a callback that throws](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/assert/gh16293_002.phpt) can end the script with status **0**. Kin handles user functions, closures, methods and selected native callbacks such as `var_dump` and `substr`. For `assert(false)` the callback gets four arguments. For `assert(false, null)` it gets three. Callbacks inside `array_map('assert', ...)` remain outside this slice.

The [assertion bailout fixture](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/assert/assert_error2.phpt) explicitly sets `display_errors=1`. The runner checks its inline expectation and still compares stderr separately. A warning handler can cancel bailout by changing `assert.bail` before it returns. Even writing the current value marks a flag as modified, so the next `ini_restore()` can emit a deprecation once.

An assertion can [print a command it never ran](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/ast/ast_serialize_backtick_literal.phpt). PHP keeps the backticks and double quotes in the assertion message even when `false &&` skips the right operand. Kin accepts plain backtick literals only when a constant short circuit excludes them. It refuses interpolation and potentially reachable commands before running the script. Kin has no shell executor.

`make mbstring` builds an optional PHP module without multibyte regex support. Only fixtures requesting `mbstring` load it. Kin’s `--mbstring` handles selected encoding declarations, UTF-16 and UTF-32 scripts with byte-order marks, and UTF-8 `mb_parse_str` queries. It does not implement general charset conversion. A UTF-8 signature survives as inline output when PHP needs no conversion.

Termwind measures text with `mb_strwidth()` and trims it with `mb_strimwidth()` when it lays out two columns. The configuration probe uses Kin’s UTF-8 and ASCII implementation without supplying Symfony’s fallback width table. The start counts characters, but the width counts display columns using [Unicode 17 wide and fullwidth ranges](east_asian_width.blood). PHP keeps the entire marker even if it exceeds the requested width: `mb_strimwidth('abc', 0, 1, '...')` returns three dots. A [negative width](https://github.com/php/php-src/blob/php-8.5.7/ext/mbstring/tests/mb_strimwidth_deprecated.phpt) counts back from the end and emits a deprecation.

The [Shift_JIS fixture](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/multibyte/multibyte_encoding_001.phpt) stores `表` as `95 5c`. Treating the second byte as a backslash would escape the closing quote. Kin asks [libc](shift_jis.c) for a fixed character table, decodes the main script before scanning it, then restores Shift_JIS string literals when requested. This covers a leading encoding declaration or `zend.script_encoding=Shift_JIS`, not arbitrary changes of encoding mid-script.

Without the module, `zend.multibyte=1` (`--multibyte 1`) makes PHP warn even for a `UTF-8` declaration. A byte-order mark on a main script of at least four bytes triggers a conversion error before line 1. The [fallback table](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_multibyte.c#L82-L84) calls both UTF-16LE and UTF-32LE `UTF-32LE`. Kin preserves that name. The runner probes `defined('ZEND_VERIFY_TYPE_INFERENCE')` and `extension_loaded("mbstring")` as skip conditions without running the fixture's PHP guard.

In `--INI--`, the runner skips `#` and `;` comment lines only when they contain no `=`. It accepts decimal `opcache.jit_hot_func` thresholds from 0 through 255 as read-only startup data. [GH-17376](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/property_hooks/gh17376.phpt) checks how child classes add hooks to inherited properties. Both sides run the interpreter, so this comparison says nothing about JIT traces.

The runner accepts `precision` and `serialize_precision` from −1 through 1075. Kin reads `--precision` then `--serialize-precision` after the assertion setting. `ini_restore()` returns to the fixture’s starting values. Changing `precision` from 14 to 0 flips `1.75 <=> "1.75abc"` from −1 to 1: PHP compares the nonnumeric string with `"2"` instead of `"1.75"`. Separately, `serialize_precision=0` gives `d:2.0E+0;` for `serialize(1.75)`, `2.0e+0` for JSON and `float(2)` for `var_dump()`.

`short_open_tag` accepts 0, 1, On or Off. With `--php --short-open-tag off`, Kin prints `<? echo 1; ?>` literally and still executes `<?= 1 ?>`. The setting applies to the script and its supplied helper. `ini_get()` returns an empty string for Off and the string `"0"` for 0.

`zend.assertions` accepts the CLI default `1`, `0` or `-1`. With `--php --assertions 0`, `assert(++$i)` leaves `$i` alone, but calling through `$f = 'assert'; $f(++$i)` increments it. Both return true. At `-1`, PHP also prevents re-enabling assertions during the request. Kin still parses and guards the code in both modes, so a `yield` inside a skipped assertion still marks the function as a generator.

The PHPT matcher uses [PHP's default `E_ALL`](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php#L274) (30719). The raw CLI comparisons use `-1`. Both enable every current error level, but `error_reporting()` returns different integers. An `INI` section can specify `-1`, `E_ALL`, `E_ALL ^ E_WARNING` (30717), `E_ALL&~E_NOTICE` (30711), or a decimal mask from 0 to 32767 with the error, parse, core error, compile error and user error bits either all on or all off. The runner applies that number to both engines before compilation, never the raw setting. With `--php --error-reporting 0`, an uncaught exception prints nothing but still exits with status 255. A shutdown callback can read its message through `error_get_last()`.

[`parse_ini_string` and `parse_ini_file`](ini_string.blood) handle raw, normal and typed values, sections, array entries, constants and nested substitutions. In typed mode `-1` is an integer and `1.5` is a float, but `-1.5` and `1e2` are strings. INI evaluates `1 | 2 & 4` from left to right, giving `0` where PHP code gives `1`. The operators use signed 32-bit integers. Kin limits grouping and substitution nesting to 64 levels each. `parse_ini_file` accepts only the exact absolute name of a supplied file. Even an invalid scanner mode consumes a stream ID because PHP opens the file first.

`${NAME:-${OTHER:-default}}` checks startup settings before the request environment. Raw mode keeps section labels and values literal, yet `row[E_NOTICE]` still writes to index 8 and `row[""]` appends. The [official example](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/general_functions/parse_ini_basic.data) also shows why the final backslash in a quoted Windows path survives at the end of a line.

In an INI value, `E_ALL E_NOTICE` becomes `30719 8`, while `E_ALL/E_NOTICE` stays literal. Double quotes absorb adjacent spaces, so `E_ALL "x" E_NOTICE` becomes `30719x8`. Single quotes keep those spaces.

Twelve [core basic tests](https://github.com/php/php-src/tree/php-8.5.7/tests/basic) run outside the Zend count. Two check `ini_parse_quantity()`: `1MB` warns and returns 1, while `1BM` warns and returns 1048576. Only the last character determines the multiplier.

The runner also accepts `zend.exception_string_param_max_len` (0 to 1,000,000 bytes) and `zend.exception_ignore_args` (0, 1, On or Off). Kin reads `--trace-limit N` and `--ignore-args` in that order after the optional mask. A zero limit prints a nonempty string as `'...'` in traces, but an unmatched string becomes `of type string`. Ignoring arguments removes the `args` key from exception frames and hides even scalar match values. Explicit `debug_backtrace()` calls still follow their own options.

`fatal_error_backtraces` accepts `On`, `Off`, `1` and `0`. Kin takes `--fatal-backtraces 1`, `off` or `0` after the optional precision settings. PHP exposes `Off` as an empty string and `0` as the string `"0"`. Both hide the trace for `E_USER_ERROR` but leave the trace inside an uncaught exception’s message.

`ignore_repeated_errors` and `ignore_repeated_source` take the same values. Kin accepts `--ignore-repeated-errors` then `--ignore-repeated-source` after the trace settings. PHP compares consecutive messages even across severity levels. With both options on, a hidden notice can suppress a visible warning on another line.

Changing `display_errors` at runtime can hide a warning without hiding it from `error_get_last()`. The [CLI sends HTML diagnostics to stdout even when configured for stderr](https://github.com/php/php-src/blob/php-8.5.7/main/main.c#L1473-L1497). Plain stderr ignores `error_prepend_string` and `error_append_string`. Kin handles UTF-8 and selected single-byte encodings for fatal messages. It stores `docref_root`, `docref_ext` and `user_agent` locally without generating manual links or sending requests.

For these trace settings, `error_reporting` and `zend.assertions`, PHP programs can call `ini_get`, `ini_set`, `ini_alter` and `ini_restore`. PHP decides whether to keep arguments when it creates an exception. It applies the string limit later, when printing the trace. Changing the limit can reveal more of an earlier argument, but cannot recover one the exception never stored.

`EXTENSIONS` requires one lowercase module name per line. The runner excludes Core and maps `Zend OPcache` to `opcache` [like PHP](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php#L2906-L2917). A loaded module does not imply CLI caching is active. Fixture text cannot supply a module path.

The runner never executes `SKIPIF`. It checks recognized integer-width, Windows, PCRE, `getenv('SKIP_PRELOAD')` and `!function_exists('name')` guards against the pinned CLI. Fixed probes also check membership in `stream_get_filters()`, `!method_exists('Class', 'method')` and `version_compare(PHP_VERSION, '8.1', '<')`, passing identifiers and numeric versions as data. It recognizes 64-bit checks using `PHP_INT_SIZE`, `PHP_INT_MAX` or the sign of `1 << 31`. Two fixed PCRE probes check UTF-8 and Unicode number classes under the fixture's regex limits. Two compound network guards must match pinned hashes and pass a fixed Linux IPv6 loopback conversion. Only selected and verified programs count toward the total.

[`basename`, `dirname` and `pathinfo`](path_parts.blood) split Linux paths without touching the filesystem. `pathinfo('file', PATHINFO_EXTENSION | PATHINFO_FILENAME)` returns `file` because the extension is absent. Adding a trailing dot makes the extension present but empty, so `pathinfo('file.', PATHINFO_EXTENSION | PATHINFO_FILENAME)` returns `''`.

[`fnmatch`](fnmatch.c) uses the same Linux library as [PHP](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/file.c#L2241-L2264). `?` matches `é` in the CLI’s initial `C.UTF-8` character locale but needs a second `?` after `setlocale(LC_CTYPE, 'C')`. Kin switches only the calling thread during the match. It refuses glibc’s non-PHP extended pattern flag (32). Both inputs must be shorter than 4,096 bytes.

Run `python3 coercion_tests.py` for 49 values in both operand positions across ten operators, plus 1,176 scalar calls, 2,352 union and literal type checks, casts and diagnostic controls. A PHP `TypeError` counts as a match only if Blood reproduces the exit status and both output streams, including the trace.

Run `python3 object_tests.py` for 108 dispatch combinations, 72 method contracts and 48 destructor order comparisons. Targeted cases cover resurrection, magic properties, callable objects, debug views and string conversion. The allocation suite includes 100 requests where a destructor reads a missing property through a cycle and invokes `__get`.

If a later constructor argument throws, PHP runs destructors for temporary arguments before recycling the unfinished object's ID. For nested `new` expressions the inner arguments go first, in the order PHP received them. The unfinished objects never run their own destructors.

When two temporary objects are compared, their destructors can print before `var_dump()` prints the result. If each destructor prints its number, `(new T(1)) < (new T(2))` prints `12`, while `(new T(1)) > (new T(2))` prints `21`. PHP still constructs both objects left to right. It implements greater-than by swapping the operands of less-than, and frees those operands in the swapped order.

Run `python3 exception_tests.py` for 60 combinations of control flow, catch types and `finally` blocks. Separate cases check rethrows, destructor failures, suppressed warnings, handler return values and uncaught traces. The allocation suite checks 100 requests that chain an `Error` to an `Exception` across frames.

An exception subclass can put an object in `$message`. PHP can [run its `__toString()` after the last user frame has unwound](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exceptions/exception_delayed_message.phpt). Kin handles this for `getMessage()`, explicit string output and uncaught exceptions. Conversion through other builtins and messages that are themselves exceptions remain incomplete.

[Output buffers](buffers.blood) nest across calls. `ob_flush()` sends the current bytes to the parent and keeps the buffer open. `ob_get_flush()` also returns those bytes and closes the buffer. Inline diagnostics enter the current buffer, while stderr bypasses it. Kin runs shutdown callbacks before draining open buffers.

User handlers receive the buffered bytes and phase flags. Returning `false` passes the bytes through and disables the handler. Throwing during a chunk flush can even [interrupt `exit("Hello world!\n")`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exit/exit_string_with_buffer_output.phpt): PHP prints the original message and lets the caller catch the exception. A string `var_dump` writes its prefix, payload and closing quote separately. Compound dumps can still group writes differently.

Calling `ob_flush()` inside a handler triggers a fatal error and discards all pending buffers. Direct writes to `STDOUT` survive. `flush()` and `ob_implicit_flush()` leave user buffers alone. Kin collects the final streams rather than flushing them in real time.

PHP accepts `ob_start('str_rot13')` and then calls the handler with **two** arguments. The function accepts one, so flushing raises `ArgumentCountError`. If that happens at shutdown and nobody handles it, even the inline fatal diagnostic disappears with the buffer. The diagnostic still appears in stderr mode. Kin models this for unary string builtins. Other native output callbacks remain incomplete.

`ob_start(null, 0, PHP_OUTPUT_HANDLER_REMOVABLE)` allows `ob_end_clean()` but denies `ob_clean()`. With no removal permission, `ob_get_clean()` still returns a snapshot, emits two notices and leaves the original buffer open.

`ob_start(null, 3)` flushes all four bytes if two writes of two bytes cross the threshold. The parent can flush in turn. Kin accepts chunk sizes up to 1 MiB and checks thresholds at instruction boundaries.

The CLI keeps a response code but discards header fields, so `headers_list()` returns an empty array. `headers_sent($file, $line)` records the first write that reaches the outer sink. The last `header_register_callback()` runs before that write or at the end of a silent request. During an automatic chunk flush, the callback can even overwrite the beginning of the pending bytes: with a two-byte threshold, writing `H` from the callback while flushing `body` produces `HodyH`. Kin models this with a separate copy. It does not send HTTP traffic or support arbitrary buffer changes inside header callbacks.

`setcookie()` can return `true` while the CLI header list stays empty. `setrawcookie()` rejects spaces in the value that `setcookie()` would encode. PHP [checks option names without regard to case](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/head.c#L198-L228) and requires `secure` for `partitioned`. Kin checks scalar options and the positional form. It does not call user-defined `__toString()` inside cookie option arrays or run CGI header expectations.

`ob_list_handlers()` and `ob_get_status(true)` list default buffers from outermost to innermost. Writing exactly 16,384 bytes doubles the reported capacity. Cleaning drops usage to zero but keeps the larger capacity. Kin tracks growth at instruction boundaries, so operations that PHP splits into multiple writes can report a different capacity.

Run `python3 closure_tests.py` for 36 combinations of captures, aliases, clones and rebinding. Separate cases cover recursion, static locals, method scope, callback identity, errors and cleanup. The allocation suite runs 100 requests with a recursive closure and a shutdown callback that captures it.

[`WeakReference::create`](weak.blood) reuses a live wrapper without keeping its target alive. A destructor can still fetch and save its own target. A generator keeps its factory closure alive even after the last yield, until the generator itself dies.

[`gc_collect_cycles()`](cycles.blood) traces arrays and objects from live cells. A WeakMap value contributes a strong edge only when both map and key are reachable. Kin runs pending destructors and checks reachability again before cutting cycles. Suspended locals belong to the generator and can form collectible cycles. Counts can differ for internal storage or constant arrays.

In [GC 016](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/gc/gc_016.phpt), a destructor creates a self-referencing array and calls the collector again. The nested call returns zero. The outer call counts both the object and the array. If two destructors throw, PHP chains the exceptions and shows `gc_collect_cycles()` in both traces.

[PHP retries collection only once](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_gc.c#L2175-L2181). If the destructor of each self-referencing object creates the next one, four objects can take three explicit calls to collect. The calls return 1, 2 and 1 even though the first two calls each run two destructors.

Starting with `zend.enable_gc=0` leaves cycles lost before the first `gc_enable()` untracked. Calling `gc_disable()` after startup leaves explicit collection available even when `gc_enabled()` returns false. Kin tracks these settings per request and collects only on explicit calls. It does not simulate automatic collection at PHP’s root threshold.

Kin supports direct reads of `gc_status()['running']` and `gc_status()['protected']`. In [GC 049](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/gc/gc_049.phpt), destructors see `running` during both collection passes, then see `false` at shutdown. Starting with GC disabled sets `protected` until the first enable. Disabling it again leaves `protected` false. Kin refuses the full status array, including Zend's timing and root-buffer statistics.

[`WeakMap`](weak_map.blood) stores object keys without owning them. Each clone drops its entry when the key dies. Direct `foreach` supports reference values. Replacing an entry detaches an existing reference: after `$m[$k]=10; $r=&$m[$k]; $m[$k]=20;`, `$r` is still 10. Each `getIterator()` keeps the map alive without retaining its keys. Deleting the current key advances the cursor before `next()` moves it again. PHP rejects serialization.

[`SplDoublyLinkedList`, `SplStack` and `SplQueue`](linked_list.blood) use dense storage in Kin. A stack counts offsets from the top, but a clone starts its manual cursor at the bottom until `rewind()`. Each `foreach` captures its own traversal mode. Kin covers ordinary iteration, delete mode, indexed operations, debug output and modern serialization. Mutating the list independently during iteration, legacy serialization and custom iterator overrides remain outside this slice.

Method reflection distinguishes the lookup class from the declaring class. For example, `new ReflectionMethod(SplStack::class, 'add')` can invoke `add` on a queue because `SplDoublyLinkedList` declares the method. `enqueue` belongs to `SplQueue` alone.

Kin can also inspect `ReflectionClass`, `ReflectionObject` and `ReflectionEnum` themselves. On `ReflectionEnum`, `method_exists()` with the class name returns false for `__clone`. `ReflectionClass::hasMethod()` returns true and `getMethod()` finds the private method on `ReflectionClass`. A list from `getMethods()` omits it.

[`MultipleIterator`](multiple_iterator.blood) advances `Generator`, `ArrayIterator` and `EmptyIterator` children together. PHP accepts `2` and `"2"` as separate attachment labels, but both become the same key in an associative result row. The later child wins. Cloning resets the flags to zero and shares child cursors. User-defined iterator classes, changing the attachment list inside a generator and nested multiple iterators remain unsupported.

An exhausted generator that never yielded accepts `rewind()` even though a second `foreach` throws. Once it has yielded and advanced past the first value, both operations can throw.

[`SplMinHeap`, `SplMaxHeap` and `SplPriorityQueue`](spl_heap.blood) remove the current element when iteration advances. Breaking immediately leaves the first element in place. On PHP 8.5.7, six entries inserted with equal priorities come out in order 1, 6, 5, 4, 3, 2. PHP does not guarantee that order across versions. Kin covers native comparisons, extraction flags, cloning and serialization. User-defined comparators and recovery from comparator failures remain outside this slice.

`spl_object_hash` and `SplObjectStorage::getHash` return the same 32 hexadecimal digits. PHP can reuse the hash as soon as the object dies. `spl_classes()` lists all 55 names in PHP 8.5.7’s SPL order, including classes Kin cannot instantiate yet.

[`SplObjectStorage`](object_storage.blood) retains its keys. Iteration yields the objects, and `getInfo()` reads their associated values. `isset($s[$o])` tests membership even when the value is null. Kin covers identity lookup, cloning, seeking and bulk operations. `__serialize()` flattens the object and info pairs into one array and puts ordinary properties in a second array. `__unserialize()` keeps pairs it has already accepted if a later key is invalid. Custom hashes, the old `C` payload and reentrant bulk mutations remain outside this slice.

Two `SplObjectStorage` instances compare equal when they hold the same objects with loosely equal info, even in different orders. Distinct instances of a subclass compare unequal, even after cloning. And [seeking backward](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/spl_observer.c#L792-L833) can change `key()` without restoring `valid()`. In a two-item storage, call `next()` twice and `seek(1)` leaves you off the end. Call `next()` three times instead and PHP rewinds first, so the same seek finds the second item.

PHP checks overrides in the **parent's method order**. Declare `current()` first in a `SplObjectStorage` subclass and PHP can still report a missing return type on `valid()` first. That deprecation survives [even if PHP cannot resolve the return class on `current()`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/tentative_type_early_binding.phpt). Subclasses can override individual iterator steps, call the parent implementation and round-trip public, protected and private properties.

`ReflectionMethod` reports a declared `void` return on `SplObjectStorage::seek()` and a tentative `void` on its prototype, `SeekableIterator::seek()`. Kin uses the same parameter definitions for collection interface reflection and override checks. The signatures describe PHP's API, including methods that Kin cannot execute yet.

To reproduce a tracker row, run `python3 source_tests.py` with its flag. Each file gets one verdict across `EXPECT`, `EXPECTF` and `EXPECTREGEX`. A match requires exact stdout, stderr and status in both diagnostic modes. A Blood failure includes unsupported PHP, a mismatch, a timeout or a crash. Excluded files need unsupported PHPT sections or settings. CLI disagreements include unstable PHP output and expectations PHP cannot reproduce on stdin.

The following snapshot predates the PHPT whitespace and filename checks. Across eleven directories, 911 of 1,253 files matched, 173 failed in Kin, 18 had unsupported sections and 151 had CLI disagreements. These directories cover specific features, so their results do not predict compatibility across PHP.

| Survey | Matches | Blood failures | Unsupported PHPT sections | CLI disagreements |
|---|---:|---:|---:|---:|
| `--survey-unpack` | 12 | 0 | 0 | 1 |
| `--survey-foreach` | 48 | 0 | 0 | 10 |
| `--survey-closures` | 100 | 20 | 1 | 14 |
| `--survey-named` | 28 | 4 | 0 | 1 |
| `--survey-callables` | 46 | 10 | 0 | 9 |
| `--survey-coalesce` | 11 | 0 | 0 | 2 |
| `--survey-list` | 55 | 0 | 0 | 3 |
| `--survey-traits` | 151 | 14 | 3 | 48 |
| `--survey-types` (includes unions, intersections and DNF) | 370 | 102 | 7 | 17 |
| `--survey-coercion` | 41 | 8 | 3 | 20 |
| `--survey-exceptions` | 49 | 15 | 4 | 26 |

The remaining rows are historical literal-only results. The same flags now survey all three formats. Some directories overlap, including the type subsets.

| Survey | Matches | Blood failures | Unsupported PHPT sections | CLI disagreements |
|---|---:|---:|---:|---:|
| `--survey-constants` | 25 | 25 | 39 | 6 |
| `--survey-enums` | 53 | 24 | 69 | 6 |
| `--survey-hooks` | 96 | 17 | 94 | 4 |
| `--survey-setters` | 20 | 1 | 18 | 0 |
| `--survey-readonly` | 18 | 3 | 18 | 1 |
| `--survey-readonly-classes` | 6 | 1 | 16 | 0 |
| `--survey-switch` | 10 | 0 | 2 | 0 |
| `--survey-indirect` | 2 | 5 | 7 | 0 |
| `--survey-variadic` | 9 | 0 | 12 | 0 |
| `--survey-args` | 12 | 0 | 2 | 0 |
| `--survey-map` (standard extension) | 2 | 1 | 4 | 17 |
| `--survey-unions` | 9 | 0 | 38 | 0 |
| `--survey-intersections` | 11 | 3 | 44 | 0 |
| `--survey-dnf` | 7 | 2 | 23 | 0 |
| `--survey-nullable` | 7 | 0 | 4 | 0 |
| `--survey-callbacks` | 2 | 6 | 11 | 0 |
| `--survey-offsets` | 1 | 1 | 10 | 8 |
| `--survey-class-name` | 2 | 3 | 10 | 0 |
| `--survey-match` | 18 | 2 | 13 | 2 |
| `--survey-nullsafe` | 19 | 2 | 26 | 0 |
| `--survey-concat` | 4 | 3 | 6 | 1 |
| `--survey-heredoc` | 9 | 0 | 35 | 21 |
| `--survey-numbers` | 1 | 0 | 10 | 0 |
| `--survey-statics` | 10 | 2 | 1 | 0 |
| `--survey-steps` | 21 | 5 | 13 | 0 |
| `--survey-arrows` | 3 | 1 | 5 | 0 |
| `--survey-try` | 34 | 11 | 24 | 11 |
| `--survey-anon` | 8 | 4 | 9 | 1 |
| `--survey-magic` | 40 | 39 | 71 | 7 |
| `--survey-inheritance` | 18 | 10 | 36 | 6 |
| `--survey-generators` | 78 | 36 | 60 | 10 |
| `--survey-pipe` | 13 | 6 | 12 | 0 |

[The harness](harness.py) runs PHP twice with `-n`, all diagnostics, a fixed locale and timezone, then checks the Blood result against PHP. It compares raw stdout, stderr and exit status. Cases that produce diagnostics also run with errors displayed inline to check ordering. A PHP failure, unstable reference, crash, timeout or single differing byte fails the run. No skipped cases count as passes.

The 100 curated programs cover keys, order, nested copies, references, loop aliases, binary strings, diagnostics and lifetime. The generator adds 2,500 distinct programs per family: order, copy, alias and loop. Seeds 0000–1999 are development cases; 2000–2499 were held out for the first evaluation. The harness checks both manifest digests. Distinct programs can still exercise the same behavior. These counts measure this corpus only, **not a percentage of PHP compatibility or official PHPT passes**.

`results/` contains per-ID verdicts, tool hashes, PHP configuration and RSS samples. On failure, inspect the case directory for PHP source, Blood instructions, statuses, raw streams and the first differing byte offsets. Keep the failing seed, reduce it to a small example and add a regression before changing the runtime. Never fix a mismatch by normalizing output.

## Where to learn from the failures

- [heap.blood](heap.blood) separates array owners from references to cells. Blood owns the vectors. PHP variables and entries store indices, so cycles need no host pointer tricks.
- Kin reuses cells for variables, method receivers and ordinary array entries. Discarded scalars and copies of shared arrays and objects can supply those cells. Without reuse, even a loop that only prints integers leaves every dead temporary in the next ownership check. References, final owners of tables and cells with pending cleanup stay out of the pool.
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

## An object copy keeps the same counter

```sh
./php_blood --php <<'PHP'
<?php
class Counter {
    function __construct(protected int $n) {}
    function next(): int { return ++$this->n; }
}
class DoubleCounter extends Counter {
    function next(): int { return 2 * parent::next(); }
}
$a = new DoubleCounter(3);
$b = $a;
$c = clone $a;
var_dump($a->next(), $b->next(), $c->next());
PHP
```

The first two calls return `8` and `10` because `$a` and `$b` share the same object. The clone starts with its own copy of `3`, so its call returns `8`. Nested objects and active references can still be shared after a shallow clone.

PHP 8.5's [`clone($obj, $updates)`](clone.blood) runs `__clone` before applying the updates in array order. A nonempty list lets each readonly property accept one more write, subject to setter visibility. In PHP 8.5.7 an untouched property keeps that allowance even after the call returns. An empty list does not grant it. Direct calls, first-class `clone(...)` and string callbacks accept updates, including unpacked arguments. Array mapping still requires an empty or omitted update list. `clone($obj)` omits the internal `clone` frame in the hook's trace. `clone(object: $obj)` keeps it. Cloning a lazy proxy initializes it and clones its real instance. The clone hook runs once on that new instance.

## Where this stops

`PHP_VERSION`, its components and the numeric limit constants describe the pinned PHP 8.5.7 compatibility target. They do not certify language coverage. [`version_compare`](versions.blood) uses PHP's prefix ranking: `1.0preview` compares equal to `1.0pl`, above `1.0`. It does not implement semantic versioning.

`phpversion()` and `zend_version()` report the target versions, 8.5.7 and 4.5.7. The pinned CLI starts with `-n`, so both INI file queries return false. `phpversion("json\0extra")` returns `8.5.7`, while `extension_loaded("json\0extra")` returns false. Only the version lookup stops at the first null byte.

[Templates](source.blood) can alternate literal text, `<?php`, `<?=` and short `<?` tags. The pinned CLI enables short tags under `-n`. A closing tag consumes one following line break, even in a `//` comment. A second line break emits text and can make a later `declare(strict_types=1)` illegal. Colon forms of `if`, `foreach`, `for` and `while` work across tag boundaries.

Each part of a `for` header accepts comma-separated expressions. Only the last condition decides whether the body runs. PHP accepts `(void)` anywhere else in the header. Kin checks `break` and `continue` levels before execution, including exits that would cross a `finally` boundary.

`--php` accepts trusted UTF-8 snippets on stdin, up to 1 MiB. The [compiler](control.blood) supports top-level named functions, forward calls, recursion, positional parameters, scalar and array defaults, references and early returns. Each call has its own locals. The prototype allows 52 named variables per scope, 256 active calls and 100,000 instructions per execution pass (1,000,000 with `--application-bundle`). These are prototype limits, not PHP rules.

[Variable variables](symbols.blood) share locals with ordinary variables, including names first spelled later in the function. `$$name`, `${expr}`, `global $$name` and individual `$GLOBALS[$key]` entries support computed names. Nested writes and increments reach the original variable. `get_defined_vars()` snapshots the current scope, while `$GLOBALS` snapshots the outer scope. Both preserve reference groups and separate ordinary values.

For an absent `$GLOBALS['x']`, `+= 3` warns before creating the variable. If the handler throws, the variable stays absent. If it sets `x` to 10 and returns, the original update still starts from null and writes 3.

The same throwing handler leaves `$x` set to 3 after `$x += 3` or `${'x'} += 3`. PHP already knows the local slot and finishes the operation. With `$x /= 0`, the catch block gets a `DivisionByZeroError` whose previous exception came from the warning handler.

For `$box->x += 2`, suppose the property is unset and the warning handler writes 10, then throws. The catch block sees 12 for a declared property and 10 for a dynamic property. A handler that returns normally lets both reach 12. A plain read still returns null even if the handler populated the property.

Moving `function take($x) {}` across a call to `take($a[])` changes whether a catch block can run. PHP rejects the read during compilation if it already knows the parameter takes a value. A forward or recursive call checks it at runtime instead. A reference parameter can append a new element.

The CLI defaults `$argv[0]` to `Standard input code` or the supplied absolute source name. To model `php bin/task`, use `--source-name /app/bin/task --script-name bin/task`. The relative name must match whole trailing path components. PHP preserves that spelling in both argument arrays and in `PHP_SELF`, `SCRIPT_NAME`, `SCRIPT_FILENAME` and `PATH_TRANSLATED`, while `__FILE__` remains absolute. Pass up to 1,024 script arguments after `--`. `$argc` includes the script name. These are ordinary globals, so a function must import them or use `$GLOBALS`. Kin never passes its own options or companion sources to the script.

CLI superglobals share storage across functions and methods. `$_SERVER['argv']` keeps its own snapshot. A direct mention of `$_ENV` or `$_REQUEST` in the main source activates it during compilation, even inside an uncalled function. Kin exposes only `LC_ALL` and `TZ` from the host. It does not process HTTP requests. Lazy activation in included code and insertion order after unsetting a variable can differ.

Use `--env NAME VALUE` to add an entry to the interpreted request. [`putenv()`](environment.blood) changes what `getenv()` sees without touching the host or rewriting the initial `$_ENV` and `$_SERVER` arrays. PHP accepts a name like `a.b` for a single lookup but omits it from the array returned by `getenv()`. The PHPT runner accepts up to 16 plain `ENV` assignments under `FOO`, `BAR`, `TEST_*`, `ENSURE_*` and four reviewed INI test names. Like [PHP’s process launcher](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/proc_open.c#L174), it omits empty values but keeps `0`. Direct `--env` accepts empty values.

[`setlocale()`](locale.blood) models the pinned Linux CLI’s C, POSIX and C.UTF-8 locales inside one request. `0` queries the current setting, while `null` and an empty string consult the request environment. `localeconv()` returns C conventions. `strcoll()` stops at the first NUL, unlike `strcmp()`. Kin does not load other locales or change the host locale.

[`getopt()`](getopt.blood) reads the original arguments even if the script replaces `$argv`. Repeated short and long options with the same key share a list. A required argument can consume the next word, even `--`, but an optional value must be attached. The PHPT reader accepts plain `ARGS` words without shell expansion, `register_argc_argv` (`On`, `1`, `0`) and one to five `variables_order` letters from `EGPCS` in either case.

[compact](compact.blood) reads positional names and nested arrays in the caller's scope. It copies values in first-seen order and rejects recursive input.

[extract](extract.blood) imports array entries into that scope with all seven collision modes. `EXTR_REFS` can link variables to elements of a named array. References through nested input paths and named arguments remain outside this slice.

[Object views](objects.blood) distinguish `get_object_vars` (visible properties and getters) from `get_mangled_object_vars` (stored values with visibility encoded in keys). These cover single positional calls on user objects. Internal classes and mutations during a getter remain partial.

Nested functions become globally callable when execution reaches their declaration. Alternatives with different signatures remain unsupported. `function_exists` recognizes user functions and a subset of built-ins. [Argument inspection](trace.blood) covers `func_num_args`, `func_get_args` and integer positions for `func_get_arg` on ordinary positional calls. Missing required arguments can throw `ArgumentCountError`.

Functions, closures and methods can return typed references. PHP can coerce the original variable even when the caller takes a copy. Kin checks the return before `finally` and checks the reference again if cleanup changes it. An overriding method may add a reference return but cannot drop one.

An offset write such as `$a->items[] = 2` can call `__get` instead of `__set`. An array returned by reference receives the change. An array returned by value stays unchanged and PHP emits a notice. Kin covers direct aliases, array writes and offset removal. Nested object chains and compound updates remain partial.

Functions, closures and methods accept variadic parameters, including `int ...$args` and `&...$args`. Calls to user code can mix positional arguments, unpacked arrays or traversables and named arguments in that order. String keys bind by parameter name after numeric key conversion. Extra names retain their keys in variadic arrays. Property references through dynamic calls, named calls to built-ins and implicit callbacks remain incomplete or unsupported. `array_fill` accepts integer start and count, up to 65,536 elements.

`__call` and `__callStatic` preserve named keys in the argument array. Even `name:` and `args:` go into that array when the method is declared as `__call($name, $args)`. Positional keys are renumbered. The same rule applies to a first-class callable for the missing method.

Use `if`/`elseif`/`else`, short-circuit `&&` and `||`, `!`, `while`, `do…while`, `for` with one statement per clause, and array `foreach` with optional keys and by-reference values. `break` and `continue` accept a positive literal depth. Integer counters support `++`, `--`, `+=` and `-=`.

`count` and `sizeof` accept arrays and `Countable` objects. `COUNT_RECURSIVE` follows nested arrays, counts shared children on each path and warns on cycles. Kin stops at 128 active arrays or a million combined array and slot visits. Counting the whole `$GLOBALS` symbol table remains unsupported.

`foreach` assigns the value before evaluating the key destination. With `foreach ([3 => 4] as $o->k => $o->v)`, a magic setter sees `v` first. Array offsets and properties can also receive references that remain live after the loop.

[GH-12826](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/gh12826.phpt) starts with four keys and deletes the first two. An outer loop visits the remaining keys by reference while an inner loop copies the array by value. Writing to the original can close the gaps left by the deletions. The outer loop still has to visit both keys.

A copy of `[1, 2, 3]` made **before** `foreach ($a as &$v)` stays unchanged when the loop adds ten to each value. Make that copy inside the first iteration instead and it ends up with `[11, 12, 13]` too. PHP separates shared arrays [when the loop starts](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_vm_def.h#L6972-L6990), then fetches later references from the same storage.

`foreach ($a[0] as &$v)` writes through to the nested array. If the key is missing, PHP creates a null entry before warning that it cannot iterate over null. On the destination side, `foreach ($a as &rows()[])` can append aliases if `rows()` returns by reference. If it returns a plain array by value, PHP complains about an array dimension **of an object**, even when no object is involved.

`foreach` calls [user-defined iterators](iterators.blood) through `Iterator` and `IteratorAggregate`. It skips `key()` in value-only loops and rejects by-reference iteration over a user-defined `Iterator`. Direct `iterator_count`, `iterator_to_array`, `var_dump(...$it)` and array literals such as `[...$it]` accept traversables. Passing an iterator item to a reference parameter via `...` warns and passes a copy. Full interface validation remains unsupported.

Direct `iterator_apply` calls pass only the supplied arguments to the callback. PHP checks `valid()` without asking for `current()` or `key()`. If the callback returns false on the second item, the count is two and the iterator still points to that item.

[Fibers](fibers.blood) save nested PHP calls, exception handlers and `@` suppression at `Fiber::suspend()`. A different caller can resume the stack or throw into it. Traces name the latest caller, while `func_get_args()` still sees the start arguments. A parent fiber reports itself running while its child runs. Destroying a suspended fiber skips `catch` and runs pending `finally` blocks. A new exception from `finally` can still reach a catch. Suspension inside most engine callbacks remains unsupported.

When a fiber collects a cycle, PHP runs the destructor in a separate fiber. Suspending that destructor lets collection continue. The original fiber can even resume the destructor itself, as in [the first of eleven Fiber destructor tests](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/fibers/destructors_001.phpt). Kin checks all eleven and all nine GH-9735 stack ownership examples. Kin models the gap that a live Fiber callback leaves in PHP’s root buffer. Other live roots can still change destructor order.

If a generator calls `Fiber::suspend()` during `next()`, the fiber holds its running stack, including any `yield from` calls. The collector must count those locals just once. Destroying the fiber can close the generator and run its `finally` even if another variable still points to the generator. Kin checks all six [GH-15330 examples](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/generators/gh15330-006.phpt).

`Fiber::start()` forwards named and unpacked arguments to the callback. Its trace keeps the original names, while the callback sees values in parameter order. If the callback rejects an unknown name, the fiber already counts as started and terminated even though its body never ran.

Reflection exposes all eleven `Fiber` signatures. `Fiber::suspend(value: 8)` sends 8 to the caller, while `$fiber->resume(value: 4)` makes that same `suspend()` expression return 4 inside the fiber. Invoking these methods through reflection remains unsupported.

Tick callbacks can inspect a fiber but cannot switch to it, even through a helper. PHP accepts zero for `fiber.stack_size` despite warning that the size must be positive when given a negative number. Kin validates and remembers the setting but saves VM frames instead of allocating a native stack.

Generator methods accept dynamic names, array callables and first-class callables with positional, named and unpacked arguments. PHP checks argument counts and the type of `throw`’s exception before starting a fresh generator. Calling `$g->__debugInfo()` reports the function without starting it. Calling `$g->throw($e)` with a valid exception starts it first. If it returns before reaching any `yield`, the caller catches `$e` and can still retrieve the generator’s return value.

[Generators](generators.blood) suspend local variables and exception handlers at `yield`. Functions, closures and methods can yield keys and values, accept `send` and `throw`, and expose a final result through `getReturn`. `yield from` forwards keys from arrays and traversables, and passes input and return values through nested generators. Early close runs pending `finally` blocks. An exhausted generator keeps its last yielded key and value alive even though `key()` and `current()` both return null. Deep delegation, some references and complex traces remain gaps.

[`SplFixedArray`](fixed_array.blood) fills gaps with null when `fromArray` preserves keys. Unsetting an offset resets it to null without shrinking the array. `isset` then returns false, but `count` and `foreach` still include the slot. Kin supports resizing, cloning, array conversion, serialization and JSON encoding up to 65,536 slots. `__unserialize` packs numeric entries in encounter order and ignores the payload if the receiver already has slots. Each `getIterator()` keeps the array alive and tracks its own position. Shrinking past that position makes `current()` throw, but growing the array can make the same position valid again.

Subclasses can override offset methods, counting and iteration. A property named `"0"` can coexist with slot `0` in a dump or serialized value. Casting to an array converts the property name to an integer and overwrites that slot in the result. Nested access through user overrides and restoration of private properties remain gaps.

SPL's [ArrayIterator and ArrayObject](array_iterator.blood) support direct offsets, by-reference loops, `append`, counting, cloning and `getArrayCopy`. An iterator from `getIterator()` follows its `ArrayObject` through `exchangeArray()` but keeps the flags from when it was created. `ArrayIterator` also supports cursor methods and integer `seek`. `ArrayObject` creates custom `ArrayIterator` subclasses without calling their constructors.

`RecursiveArrayIterator::getChildren()` returns null after the last element. On an actual null element it calls `ArrayIterator::__construct(null, $flags)` and throws a `TypeError`. Nested arrays get independent iterators with the parent's flags. An existing child of the same class keeps its identity unless `CHILD_ARRAYS_ONLY` excludes it.

[`RecursiveIteratorIterator`](recursive_iterator.blood) walks native `RecursiveArrayIterator` trees in leaves-only, parent-first or child-first order. Breaking a loop inside a child restores the root iterator. In child-first mode the next call to `next()` can then yield that same parent. Kin limits the active stack to 256 levels. Custom child constructors, traversal hooks and user-defined recursive iterators remain unsupported.

[`CachingIterator`](caching_iterator.blood) advances its source one item ahead. With `FULL_CACHE`, a previously returned `getCache()` array keeps growing until the caller writes to it. `RecursiveCachingIterator` saves the child before advancing so repeated `getChildren()` calls return the same object.

By default the cache calls an object's [`__toString()`](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/iterator_003.phpt) before advancing. If conversion throws, the inner iterator still moves on, the object remains current and the cached string is empty. `TOSTRING_USE_CURRENT` instead calls the method each time the wrapper needs text.

`RecursiveTreeIterator` uses that lookahead to draw branches. For a nonempty array, `current()` can return `|-` before the first `rewind()` and `\-` after the last entry. Both times `valid()` is false. The six prefix parts and postfix accept binary strings. `BYPASS_CURRENT` preserves raw values and `BYPASS_KEY` preserves raw keys.

Both recursive constructors accept a user `IteratorAggregate` that returns a supported native cursor. They call `getIterator()` once. If it returns an `ArrayIterator`, `RecursiveIteratorIterator` throws `InvalidArgumentException`. `RecursiveTreeIterator` instead reports a `TypeError` from its internal `RecursiveCachingIterator` constructor.

[`IteratorIterator`, `LimitIterator` and `InfiniteIterator`](dual_iterator.blood) cache the current key and value. Move the source separately and `NoRewindIterator` sees the change immediately. A limit of zero is legal at construction, but `rewind()` throws because even the first position lies outside the window. Kin supports stacking these wrappers over native array and empty iterators.

`IteratorIterator` can also wrap a user `Iterator` directly. PHP fetches `current()` before `key()`, even for `iterator_count()`. If `key()` throws, the wrapper still has a value and `valid()` returns true. The wrapper can forward a call to its inner object [even during destruction](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/iterator_068.phpt).

`FilterIterator` also exposes the candidate while the inner `key()` runs, but retracts it if that call throws. After the catch, `valid()` returns false and `current()` returns null. The Laravel probe exercises Symfony’s `ExcludeDirectoryFilterIterator`, which extends `FilterIterator` and implements `RecursiveIterator` itself. It excludes directories by name, so adding `app.php` to the exclusion list keeps the regular file of that name.

[`CallbackFilterIterator`](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/CallbackFilterIteratorTest.phpt) passes the value, key and inner iterator to a PHP callback. Calling `accept()` directly returns the callback’s actual result, even an integer. Iteration checks its truth value. If the callback throws, the candidate is still current. Kin supports [nested filters](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/gh7958.phpt) over native array cursors and user-defined iterators. Built-in functions as filter callbacks remain unsupported.

Subclasses of `FilterIterator` implement `accept()` without arguments. They can inspect `current()` and `key()` before PHP decides whether to keep that item. Kin checks the tentative `bool` return type and preserves the original keys across rejected items.

For a [`RecursiveFilterIterator` subclass](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/iterator_040.phpt), each child starts with fresh property defaults. A counter in `accept()` therefore counts candidates at that level alone. Kin supports inherited construction and child methods over recursive array iterators.

[`ParentIterator`](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/iterator_033.phpt) treats even an empty array as a parent. `accept()` checks the inner cursor directly, so it can return true before `rewind()` when the wrapper's own `valid()` is still false.

[`RecursiveCallbackFilterIterator`](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/RecursiveCallbackFilterIteratorTest.phpt) reuses the callback at each level. Reject an array and its children never reach the callback. With `RecursiveIteratorIterator`, if the callback throws while rewinding a child, an explicit `next()` leaves the parent current. If it throws while advancing within that child, the rejected candidate stays current instead.

Wrapping a `Generator` does not start it. If you advance the generator behind the wrapper's back, the wrapper keeps the old key and value. Try to rewind it after the second yield and PHP throws. The wrapper now holds the second value, but its key is null.

For an `IteratorAggregate`, `new IteratorIterator($child, ParentItems::class)` can select the parent's `getIterator()` while `$this` and `get_called_class()` still refer to the child. Pass an `Iterator` directly and PHP checks the second argument's type but ignores even a nonexistent class name.

An `IteratorIterator` subclass can wait until `rewind()` to call `parent::__construct()`. Calling the inherited `key()` before then throws an `Error`, but PHP still lets the override run. During [`yield from`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/generators/gh8289.phpt), the delegating generator can catch a failure in an overridden `key()` and yield a replacement.

[`AppendIterator`](append_iterator.blood) preserves each child's keys. If another reference advances the active child, `key()` still reports the old key until `current()` refreshes both the value and the key. The iterator list returned by `getArrayIterator()` is live.

`method_exists($it, 'offsetGet')` can change from false to true and back on the same `AppendIterator`. The object forwards missing methods to its active iterator. A class name has no current child, so `method_exists(AppendIterator::class, 'offsetGet')` stays false.

On an empty `ArrayObject`, `$o[][1] = 2` raises a notice and leaves storage empty. `$o[null][1] = 2` raises a deprecation and writes under the empty string. The Zend offset helpers also exercise `__DIR__ . DIRECTORY_SEPARATOR` paths to supplied files and `preg_quote`, which escapes NUL as `\000` and uses only the first byte of a delimiter.

The modern serialization hooks preserve the iterator class, flags, storage and members. Appending to the container changes the backing array returned by `__serialize()` until a write on the PHP array separates it. Sorting with `asort`, `ksort`, `natsort` or `natcasesort` separates the storage and preserves the iterator's position. Callback sorting, self-backed objects and legacy SPL payloads remain unsupported.

PHP 8.5 deprecates using an object for storage. A by-reference loop over `new ArrayIterator($o)` coerces 7 to `"7"` for a public `string` property. The same loop over `new ArrayObject($o)` can leave an integer there. Kin checks these paths on ordinary objects. Hooked properties, sorting object storage, appending to it and nested offset writes remain gaps.

Subclasses can override methods and declare properties separately from their backing storage. `get_mangled_object_vars()` reads those properties. An array cast, `var_export()` and ordinary JSON encoding use the stored items unless `STD_PROP_LIST` selects the properties. With `ARRAY_AS_PROPS`, a direct property access can reach an array key when the property is inaccessible or unset. Neither flag changes `getArrayCopy()`.

For ordinary objects, `foreach` visits visible, initialized properties, including new properties added during iteration. By-reference loops preserve property types. Casting an array to `object` turns integer keys into string property names. Casting back to `array` restores canonical integer keys. For a key like `"\0A\0b"`, `foreach` reports `b`, `var_dump` labels it private to `A` and the array cast keeps all four bytes. Malformed visibility prefixes and invalid UTF-8 remain outside this conversion.

A literal array used as a property name can warn before the first statement runs. Even when `$o` is null, `$o?->{[]}` warns about converting an array to a string. `$o?->{[$k]}` skips the conversion entirely. Kin recognizes simple literal arrays here. A failed `++$x->a` on a scalar reports an increment/decrement error, while `$x->a[2] += 1` reports an attempt to modify the property.

`switch` uses loose comparison and supports fallthrough, `default` anywhere and `endswitch`. A `continue` targeting the switch warns even in unreachable code.

[String offsets](strings.blood) support negative reads, repeated indexing and single-level writes below 1 MiB. Writes take one byte and pad gaps with spaces. For `$s = 'abc'`, `isset($s['1x'])` is false but `$s['1x'] ?? 'missing'` warns and returns `b`. Nested writes, nested quiet reads and mutations inside error handlers remain incomplete.

Reading `$s[0]->p` warns and returns null. Writing `$s[0]->p = 1` throws `Cannot use string offset as an object` even when the string is empty. An invalid key changes the error: `$s['x']->p = 1` rejects the key type, while `unset($s['x']->p)` rejects unsetting a string offset.

[Coercion](coercion.blood) covers casts to `int`, `float`, `bool`, `string` and `array`, `is_numeric`, unary signs, arithmetic (`+`, `-`, `*`, `/`, `%`, `**`) and concatenation (`.`). Powers associate to the right and bind more tightly than unary signs. The expression parser supports `**=`; constant initializers still use a narrower grammar. [Comparisons](comparison.blood) include loose equality, identity, ordering and `<=>` for scalars, null and arrays. Functions accept those five declared types, nullable forms and `mixed` for parameters and by-value returns. A leading `declare(strict_types=1);` switches the snippet to strict checking.

With `$a = [&$a]; $b = [[]];`, `$a === $b` throws a catchable `Error`, while `$b === $a` is false. Replacing `$b` with its literal `[[]]` makes both directions throw. Zend [orders equality operands](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_vm_gen.php#L3080-L3085) before [guarding only the first array](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_hash.c#L3212-L3227) against recursion.

PHP rejects `(real)` while scanning tokens and `(unset)` during compilation. `false && (real) 1` fails to parse, but `false && (unset) 1` runs because the compiler drops the right operand. Kin recognizes literal short circuits. More complex constant folding remains incomplete.

Classes, traits, interfaces and enums inside a branch or function become visible when the declaration runs. Catching a [missing trait error](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/traits/gh17959.phpt) leaves the class name free to try again. Kin still composes trait methods before it knows which branch supplied a trait.

At the top level, `class_exists('A')` can see a later `class A {}`. Give A a `__toString()` method and the same call returns false: PHP must link the implicit Stringable interface first. Kin also delays enums, trait users, explicit interface implementations and subclasses whose parents have not bound yet.

Kin checks 274 additional [reflection extension programs](https://github.com/php/php-src/tree/php-8.5.7/ext/reflection/tests) across the literal and formatted suites.

PHP accepts both `ReflectionClass::isIterable()` and `isIterateable()`. Both return false for `Iterator` itself and for an abstract class that implements it. A concrete iterator with a private constructor returns true. [Property hooks alone](https://github.com/php/php-src/blob/php-8.5.7/ext/reflection/tests/ReflectionClass_isIterable_gh20217.phpt) do not make a class iterable.

In a trait method, `__CLASS__` and `self::class` both resolve to the consuming class. Only `__CLASS__` counts as a named constant for `ReflectionParameter::isDefaultValueConstant()`. Kin prints nested constructor arguments without creating the objects.

`ReflectionParameter::getDefaultValue()` creates a fresh object on each call. For a method parameter, PHP can report a constructor exception at the `new` expression and put the actual throw line in a `[constant expression]` trace entry. A free function lacks that extra frame. Kin supports direct user constructors with positional and named defaults. Nested user constructor calls and autoloading missing classes in these expressions remain unsupported.

`getDocComment()` returns the original bytes or `false`. PHP recognizes `/** text */` but ignores `/**text */`. In `/** first */ public $a, $b, /** third */ $c;` only `$a` and `$c` have documentation. Kin keeps doc comments separate from attributes, including comments on closures inside an attribute argument.

`ReflectionParameter` prints a constant default by name, even if the constant is undefined. A parameter declared `iterable` prints as `Traversable|array` in this description, although casting its `ReflectionNamedType` to a string gives `iterable`.

Class, method, property, class constant and enum reflectors can autoload class names passed as strings. A throwing loader reaches `ReflectionMethod` callers directly. `ReflectionProperty` wraps the same failure in a `ReflectionException` and keeps the loader exception in `getPrevious()`. The deprecated `new ReflectionMethod('Late::run')` can use an autoloader registered by its own deprecation handler. Passing an explicit `null` as the second argument skips the deprecation.

[`ReflectionClass`](reflection.blood) accepts an object or a class name. `ReflectionObject` keeps the instance alive and sees dynamic fields added or removed after construction. Calling its constructor again replaces the inspected instance. `Error` and `Exception` both store the source line, but only `Exception` declares a default for it. Queries cover canonical names, namespaces, parents, modifiers, instantiability, cloning, instance and subclass checks, interfaces and direct trait imports and aliases. `newInstance()` and `newInstanceArgs()` call public user constructors, including inherited ones. The array form preserves named arguments and references. `newInstanceWithoutConstructor()` skips even private constructors on user classes. Promoted parameter defaults stay unapplied, but destructors still run. Most internal constructors remain unsupported.

[`newLazyGhost()` and `newLazyProxy()`](lazy.blood) defer user callbacks until code touches stored properties, clones the object or calls `initializeLazyObject()`. A ghost keeps its identity; a proxy forwards property reads and writes to a separate object. A throwing ghost initializer retries with fresh defaults. A throwing proxy factory leaves its writes visible even while reflection calls those fields lazy. Reading another untouched field retries the factory. `markLazyObjectAsInitialized()` skips the callback entirely. A class with no stored fields never becomes lazy.

`var_dump()` alone does not wake an object, but reading a field inside `__debugInfo()` can. Array casts and `get_mangled_object_vars()` expose only live values. `get_object_vars()`, `foreach` and `var_export()` can run the initializer. Comparing two distinct lazy objects of the same class with `==` initializes the right side first; `>` reverses that order and `===` initializes neither.

Dumping a ghost before initialization builds its property table. If the initializer then adds a dynamic property, PHP copies the declared values into that table. Later writes to declared fields can leave the table stale. With `public int $x=1` and an initializer that sets `$o->extra=2` before `$o->x=3`, `$o->x` reads 3 while `json_encode($o)` reports `{"x":1,"extra":2}`. Without the initial dump both report 3.

An initializer that clears the last variable holding its object and throws can produce two different exceptions. With trace arguments enabled, the exception holds the object alive. With `zend.exception_ignore_args=1`, PHP can throw `Lazy object was released during initialization` and keep the original exception as its previous exception.

`ReflectionClass::SKIP_INITIALIZATION_ON_SERIALIZE` lets `serialize()` use just the live fields. It doesn't suppress reads inside `__sleep()` or `__serialize()`, and it has no effect on `json_encode()`. Without the flag, `__sleep()` runs before initialization, then PHP fetches the fields it named. `__serialize()` can supply the entire payload without touching storage. Kin resumes nested encoders after callbacks without replaying earlier elements.

`resetAsLazyGhost()` and `resetAsLazyProxy()` keep the object's identity, detach typed property references and remove dynamic fields. A direct reset normally calls the old destructor first. `SKIP_DESTRUCTOR` bypasses it. Calling `get_object_vars()` before reset can leave a stale count in the serialized header even when the body is empty. Kin preserves this PHP 8.5.7 behavior. Resets during active iteration, indirect destructor calls and some nested proxy operations remain incomplete.

`ReflectionProperty::skipLazyInitialization()` exposes a field's default. `setRawValueWithoutLazyInitialization()` supplies a value instead. Skipping the last stored field cancels the initializer. Use `isLazy()` to inspect a field without waking the object. In PHP 8.5.7 a fresh reflector's `isInitialized()` can run the initializer. Reuse that reflector on another ghost of the same class and its [cached offset](https://github.com/php/php-src/blob/php-8.5.7/ext/reflection/php_reflection.c#L6339-L6351) can report `false` without running anything.

Computed calls like `$p->$method()` and callbacks like `$p->getName(...)` use the same reflector queries as literal calls. Only the latter creates a visible closure. `get_class_methods()` lists PHP 8.5.7 methods on reflector classes, including methods Kin cannot yet execute. Dynamic `invokeArgs()` and builtin parameter signatures remain unsupported.

[`getAttributes()`](reflection_attributes.blood) reads attributes on classes, user functions, concrete methods, closures, parameters, properties and constants. Name filters work even if the attribute class does not exist. `IS_INSTANCEOF` requires the filter type to exist. `getArguments()` resolves constants on demand. Rebinding a closure changes what `self::` means for attributes on the closure and its parameters. A custom attribute on a promoted parameter appears on both targets, but `SensitiveParameter` stays on the parameter. `newInstance()` validates user attribute flags, targets and repetition before calling the constructor. Kin also reflects the built-in attribute markers, including the one on `Attribute` itself and `AllowDynamicProperties` on `stdClass`.

`#[DelayedTargetValidation]` lets an attribute appear on the wrong declaration. `#[NoDiscard]` on a class then fails only when reflection tries to construct the attribute. Repeating it still fails at compile time. Valid uses still take effect, including `#[Deprecated]` on property getters and setters. Hook attributes use the method target and are visible through `getHook()->getAttributes()`.

Direct construction and `ReflectionAttribute::newInstance()` share the built-in attribute constructors. Calling `Deprecated::__construct()` twice fails even if its first call set `message` to null. `Attribute::$flags` stays writable. A type error during reflected construction points to the attribute declaration, with the `newInstance()` call one frame below it.

PHP removed the `E_STRICT` error level but kept its constant. Reading it emits a deprecation notice. Reflection returns 2048 quietly and exposes `since` before `message` in the attribute arguments, the reverse of the object's property order.

PHP discards defaults before the last required parameter, even for [named calls](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/required_param_after_optional_named_args.phpt). In `function f(int $x = null, $y)`, reflection reports that `$x` accepts null but has no default. PHP warns about implicit nullability instead of the lost default.

[`getParameters()`](reflection_parameters.blood) returns parameter reflectors for user functions, methods and closures. Each one keeps the closure alive. Queries cover names, positions, types, references and defaults. A variadic parameter is optional but has no default value. `new ReflectionParameter('f', 0)` looks up a position, while `'0'` looks up a name. Builtin signatures and `new` defaults remain outside this slice.

`getDeclaringFunction()` returns a `ReflectionMethod` for a closure with class scope, even if the class does not list that method. On a first-class callable for a private method, this reflector reports both public and private visibility. The original method stays private.

`new ReflectionMethod($f, '__invoke')` keeps the signature of a user closure without keeping `$f` alive. PHP reports an internal method. An optional parameter loses access to its default. `invokeArgs($g, ['x' => 3])` can use `$f`'s parameter name to run `$g`'s body. Kin handles fixed names here; variadic forwarding between different signatures is incomplete.

`(new ReflectionClass($f))->getMethod('__invoke')` describes an empty signature, even if `$f` requires arguments. Substitute `ReflectionObject` and PHP reports the actual parameters. The class lookup creates a temporary closure, visible as a gap in the [reflection object's ID](https://github.com/php/php-src/blob/php-8.5.7/ext/reflection/tests/bug52057.phpt).

Native closures can keep their defaults. Reflecting `iterator_to_array(...)` through `__invoke` still exposes `true` for `$preserve_keys`. Kin uses the [native signatures](function_inventory.blood) for these snapshots. The two iterator consumers accept arrays through a closure. Traversable objects still require a direct call or a direct pipe stage.

An attribute can survive the trip from a function to `Closure::__invoke` and become invalid along the way. A function-only attribute still appears in `getAttributes()`, but `getTarget()` now says method. Calling `newInstance()` rejects it. PHP also keeps native `Deprecated` and `SensitiveParameter` metadata when it builds the closure.

`getDefaultValueConstantName()` reports the name before lookup. In namespace `Demo`, the default `PHP_INT_MAX` reports `Demo\PHP_INT_MAX` even if PHP uses the global value. Asking for the name of a missing constant also succeeds.

The deprecated `ReflectionParameter` checks can give two positive answers for the same parameter. For `A|array`, `getClass()` returns a reflector for `A` and `isArray()` returns true. For `int|array`, `isArray()` returns false.

For a missing method handled by `__callStatic`, `A::missing(...)` exposes `mixed ...$arguments` and accepts named arguments. `Closure::fromCallable('A::missing')` reports zero parameters and rejects named arguments. Both pass positional arguments to the same method.

[`ReflectionFunction`](reflection_functions.blood) inspects user signatures, generator flags, closure bindings and captured variables. `getClosure()` keeps the original closure identity but creates a fresh closure for a function name. Even after `unset($x)`, reflection can write through a closure's `use (&$x)` capture. A dump of that same closure hides the reference when no other owner remains. Builtin metadata is partial.

Laravel’s `ReflectionClosure` extends `ReflectionFunction`. Eloquent uses it to inspect captures and the called class while guarding `toArray()` and `toJson()` against recursion. Kin supports inherited function metadata, overrides and parent constructor calls. Skipping that constructor leaves two distinct failures: `getName()` reports a missing reflection object, while `$name` reports an uninitialized property on `ReflectionFunctionAbstract`. Invoking a function through a subclass remains outside this comparison.

An anonymous closure has no namespace even when its name includes a qualified enclosing method. A first-class callable for a named function keeps that function's namespace. Binding a builtin like `strlen(...)` to an object changes the called class but leaves `getClosureThis()` null.

`get_defined_functions()` and `function_exists()` describe the pinned CLI's 718 internal functions. The [inventory generator](tests/function_inventory.php) records their registration order and signatures without copying implementations. Kin can reflect those signatures but only call a subset. `get_extension_funcs('Zend')` returns Core's functions even though `extension_loaded('Zend')` is false. A loaded extension with no functions, such as Reflection, returns false from `get_extension_funcs()` too.

`--disable-functions strlen` removes the builtin from the request inventory and lets a script [declare its own `strlen`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug79382.phpt). This models PHP lookup, not a security boundary. PHP refuses to disable `exit` or `die`. With `disable_functions=exit,strlen,die`, the first warning names `exit,strlen,die()` and the second names `die()`. The PHPT runner accepts comma-separated registered names up to 512 bytes and excludes combinations with `SKIPIF`.

`get_cfg_var()` reads startup settings, including the [CLI defaults](https://github.com/php/php-src/blob/php-8.5.7/sapi/cli/php_cli.c#L116-L121). `ini_set()` cannot change that snapshot. PHP 8.5 removed `disable_classes`, yet with `disable_classes=Exception` the snapshot still says `Exception`, `ini_get()` returns false and `new Exception` works. Kin does not read host INI files. The PHPT runner accepts one level of alphanumeric array entries for unregistered settings. `items[1]=a` makes `get_cfg_var('items')` return `[1=>'a']`, while asking for `'items[1]'` returns false.

The PHPT runner accepts `memory_limit` settings from `8M` through `128M`. Kin tracks the configured value, changes and restores. It does not enforce Zend's allocation budget. The serialization fixture checks output under PHP's 16M limit, not equivalent memory use in Blood.

`get_defined_constants()` lists 548 [reference CLI constants](tests/constant_inventory.php) before user declarations. Its last four builtins belong to Core even though most Core constants come first. Grouping by extension moves them back to the first group. The build date and installation settings describe the reference build. `PHP_BINARY` uses Linux's `/proc/self/exe` for Kin rather than the path to the PHP oracle.

An optional internal parameter can have **no default value**. `array_keys()` treats an omitted filter differently from an explicit `null`. Its second parameter reports `isOptional()` as true, `isDefaultValueAvailable()` as false and prints `= <default>`. The default permissions for `mkdir()` print as `0777` even though `getDefaultValue()` returns the integer 511.

For supported internal functions, file and line queries return `false`. A user function has source locations instead. For a multiline arrow function the closing expression determines the end line and the location of a failed return type check.

A [duplicate function](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/function_redecl.phpt) fails before the first statement runs. PHP compares names without regard to ASCII case but prints the second spelling and the line of the first `function` keyword. A conditional definition waits until its branch executes.

`getStaticVariables()` on a function or method shows `null` before a dynamic initializer runs. While the function holds a reference to its static, changing the returned array can change the live local. Once the static is the only remaining owner, a new query returns a copy.

A `final static` property can still change. A subclass can write the inherited value, but redeclaring the field fails. Kin checks static and instance fields together for changes to visibility, storage and type.

[`ReflectionProperty`](property_reflectors.blood) reports modifiers, mangled names, defaults and initialization state. It reads and writes ordinary instance and static fields. On a child class, `getProperty('ParentName::x')` can select a parent's private slot even if the child also declares `x`. The two slots can hold different values on the same object.

`getHooks()` returns `ReflectionMethod` objects that `ReflectionClass::getMethods()` leaves out. A protected property's getter reports public visibility, while a private property's getter reports private visibility. `getHook(PropertyHookType::Get)` selects a specific implementation, so invoking a parent's getter on a child bypasses the child's override.

`getValue()` and `setValue()` call the object's hooks. `getRawValue()` and `setRawValue()` bypass them. A virtual property reports initialized even though it has no backing storage. Raw access can put a hook in the error trace without executing its body. Kin supports `setRawValueWithoutLazyInitialization()` on ordinary objects. Lazy objects and most internal property metadata remain unsupported.

`setValue()` can write a field on an unrelated object even though `getValue()` refuses to read it. PHP uses the destination's type, with weak conversion even under `strict_types=1`. Calling `setAccessible(false)` emits a deprecation in PHP 8.5 and leaves access unchanged.

[`ReflectionMethod`](reflection_methods.blood) inspects user methods, including modifiers, declaring classes, reference returns, parameter counts and basic prototypes. Abstract methods retain their doc comments, attributes and the line of the closing semicolon. A named lookup finds a parent's private method even when `getMethods()` omits it. Generated enum methods report internal status and a `UnitEnum` or `BackedEnum` prototype. Kin can inspect the constructors of its reflection classes, but cannot invoke them through `ReflectionMethod`. Most other internal methods and complex prototype conflicts remain outside this slice.

[`invoke()`](reflection_invoke.blood) calls user functions, closures and methods with positional arguments. For an inherited static method, `invoke(null)` uses the lookup class for `static::class`, while `getClosure()` binds the declaring class. `invokeArgs()` accepts positional and named array entries. A reference parameter can write back through an explicit reference in the array. For an integer enum, `invokeArgs(null, ['value' => '3'])` on `from` coerces the string even in a strict file. Calling the same method through `getClosure()` respects the caller's strictness.

[`getDefaultProperties()`](reflection_properties.blood) returns declared values, while `getStaticProperties()` reads live cells. Reflected writes apply weak scalar conversion even in a strict file. `hasMethod()` sees a private method inherited from a parent, but `hasProperty()` hides the parent's private properties.

[`class_implements`](reflection_interfaces.blood) and `getInterfaceNames()` preserve PHP's ordering. If a parent implements A and B, an empty subclass reports B then A. Explicitly implementing A again restores the parent's order. `class_parents()` walks from the nearest parent outward. `class_uses()` lists only traits used directly.

[`ReflectionConstant`](reflection_constants.blood) keeps the spelling passed to its constructor in `name`. `getName()` returns the declared spelling without the leading backslash. `getValue()` reads deprecated constants quietly. A failed redeclaration leaves both the original value and its attributes intact. String formatting remains unsupported.

[`ReflectionExtension`](reflection_extension.blood) describes the pinned PHP CLI's module names, versions, dependencies, classes and functions. `Error` belongs to Core, but `AssertionError` belongs to standard. `getFunctions()` returns an empty array when the module has no functions, where `get_extension_funcs()` returns false. A listed class or function need not be executable in Kin. Module INI entries and `info()` remain unsupported. Kin recognizes JSON constants independently of the JSON codec.

Kin recognizes the date extension's classes, interfaces and exception hierarchy. It rejects lazy creation for `DateTime` and its subclasses, even through multiple generations of user classes. `stdClass` is exempt from the internal class restriction.

[`DateTime::createFromTimestamp` and its immutable counterpart](instants.blood) support signed seconds, fractional rounding, formatting, timestamp and microsecond reads, cloning, comparisons and debug output. Their timezone is a fixed offset (`+00:00`), so `format('T')` returns `GMT+0000`.

Both [date constructors](date_input.blood) accept `@` timestamps and four-digit `YYYY-MM-DD` dates with optional time, up to six fractional digits and a numeric `±HH:MM` offset, `Z` or `UTC`. PHP keeps `Z`, `UTC` and `+00:00` distinct even when the dates compare equal. Relative dates, regional timezone rules, general parse diagnostics and subclass factories remain unsupported.

`DateTimeZone` supports UTC, Z and fixed offsets, including `+0545` and `-03:00:30`. A zone in the input string overrides the constructor's timezone argument. `getTimezone()` returns a fresh object. `getName()` and the `e` token preserve offset seconds, while `P` and `p` omit them.

Selected [timezone abbreviations](date_input.blood) carry a fixed offset and daylight flag. `EDT` means UTC−04:00 even in January. `GMT+5` means UTC+05:00, but `gmt+5` in a date string keeps GMT and ignores the second zone. `new DateTimeZone('gmt+5')` throws instead.

`date_get_last_errors()` and both `getLastErrors()` methods share the latest date construction warnings. `strtotime()` leaves them alone. PHP counts two warnings for `2023-02-29 24:00:00` but returns only one message: the date warning overwrites the time warning at the same byte position. Kin covers date and time overflow and duplicate zones within the supported grammar.

`2024-02-31` rolls over to March 2 with a warning. `2024-02-32` fails at the final digit instead. For bare `YYYY-MM-DD` strings with a month above 12 or day above 31, the constructors throw `DateMalformedStringException` and the procedural factories return `false`.

[`createFromFormat`](date_format_input.blood) and the two procedural factories read numeric dates, English months and weekdays, day-of-year fields, 12- and 24-hour times, fractions, timestamps and supported zones. Supply a complete date and time or use `!` or `|` to avoid clock-dependent defaults. `!` resets fields already read, while `|` fills only the missing ones. `+` turns trailing data into a warning. General error recovery and formats that require the current time remain outside this slice.

An inherited `createFromFormat()` initializes the called subclass and its property defaults without running its constructor. Carbon also checks the source files of inherited methods before serializing dates. [The Eloquent probe](laravel_tests.py) freezes Carbon on either side of leap-day midnight, saves and reloads a model, then checks that `touch()` changes only the update timestamp. It soft-deletes the record, finds it with `onlyTrashed()`, restores it and finally deletes it permanently.

For ISO dates, `modify()` keeps the receiver’s zone even when given another offset. Omitting the clock preserves the original time down to the microsecond.

A weekday can move the date. PHP reads Monday, January 1, 2024 at 24:00 as Tuesday, January 2, then moves forward to the next Monday, January 8.

`setTimezone()` preserves the timestamp and fractional second. Kin also supports `date_timezone_get`, `date_timezone_set`, `timezone_open` and the procedural name, offset, location and transition queries for these zones. Only UTC has location and transition records. Its transition list contains the state at the start of the requested range, even if the end comes first.

Array casts, JSON, dumps and exports show `date`, `timezone_type` and `timezone` without creating those properties. A subclass can store a different value under the same public name. `serialize` and `__serialize` put the three date fields first, ahead of other subclass properties.

`unserialize`, `__unserialize` and `__set_state` restore dates in the supported zones, including signed years at both ends of the 64-bit timestamp range. PHP skips reference-valued subclass properties during restoration even when it serialized the reference. Ordinary properties survive the round trip.

The parser accepts signed years with four to twelve digits and ISO week dates like `2020-W01-0`. PHP takes weekday zero to mean the Sunday before Monday of week one. That puts this date in **2019**, on December 29. Month and day zero also roll back: `0000-00-00` becomes `-0001-11-30`.

`date_create`, `date_create_immutable` and `strtotime` share this parser. It also reads `YYYY-MM`, ordinal dates like `2024.060`, and `MM/DD/YY` or `MM/DD/YYYY` with compact times like `0045`. `date_format`, `date_offset_get` and `date_timestamp_get` read either kind of object. `date_timestamp_set` takes only a mutable date.

`createFromMutable`, `createFromImmutable` and `createFromInterface` copy the instant. `setTimestamp` clears microseconds, while `setMicrosecond` preserves the second. Both setters return the original `DateTime` or a new `DateTimeImmutable`. PHP 8.5 warns when an immutable result goes unused, even when the call then throws `DateRangeError`. An explicit `(void)` cast suppresses only the warning.

`setDate`, `setISODate`, `setTime` and their procedural equivalents normalize out-of-range components in local time. Unlike `setMicrosecond(-1)`, `setTime(0, 0, 0, -1)` rolls back to 23:59:59.999999 on the preceding day.

The [UTC calendar](calendar.blood) reads the system clock for `time()`, `new DateTimeImmutable('now')`, omitted timestamps and missing `mktime` or `gmmktime` components. An explicit `strtotime('now', -123)` returns −123. Kin accepts only UTC as the default timezone and bounds supplied calendar components to ±10¹². Tests compare stable observations rather than expecting two processes to read the same microsecond. PHP can report a 29-day February in a non-leap year: `L` narrows the year to 32 bits, but `t` uses the full year.

`getdate($t)` preserves the full timestamp at key `0`. `localtime($t)` counts years from 1900 and months from zero. `idate('U', $t)` returns a signed 32-bit integer even on 64-bit PHP. A result of −1 doubles as the error signal for an unknown format token, so both −1 and 4294967295 produce a warning and `false`.

Three [date extension tests](https://github.com/php/php-src/tree/php-8.5.7/ext/date/tests) check the format constants on `DateTimeInterface`, `DateTime` and `DateTimeImmutable`. The RFC7231 format always prints the letters GMT, regardless of the timezone. PHP 8.5 deprecates it. Reading `DateTime::RFC7231` warns about `DateTimeInterface`, where PHP declared the constant. Reflection can inspect the value and its `Deprecated` attribute without producing the warning.

[`DateTime::diff`](intervals.blood) and `date_diff` distinguish elapsed days from calendar components. January 31 to March 1, 2023 gives 29 days. Reverse the arguments and PHP reports one month and one day, still 29 elapsed days. The absolute flag clears the sign without recomputing those components. Kin formats intervals from UTC and fixed-offset differences. This does not model daylight-saving transitions.

`new DateInterval('P1W2D')` has `d = 9`, but `days` is false and `%a` prints `(unknown)`. PHP only computes that total when comparing two dates. Kin accepts ordered duration units, including repeated `P` groups. In `P1M1W/P2M2D`, the second month count replaces the first while the days add up. Calendar endpoints and recurrence rules remain outside this parser.

The Laravel `--kernel` probes also construct `CarbonInterval` with a negative duration and fractional seconds. Native `DateInterval` rejects `PT2.125S`. Carbon catches that exception, calls `parent::__construct('PT0S')` on the same object and fills its fields itself. Loading Carbon also requires resolving `CarbonInterface::ONE_DAY_WORDS` inside a nested constant array. Kin can autoload the first deferred array operand, without looking past a prior expression that could throw.

`add` and `sub` normalize the day after moving to the target month. Add a month to January 31, 2023 and PHP lands on March 3. Subtract that month and you get February 3. `DateTimeImmutable` returns a copy; `DateTime`, `date_add` and `date_sub` update the original.

The [relative date parser](relative_dates.blood) supports signed units, `ago`, named weekdays, week and month boundaries, noon and midnight in `modify`, `date_modify`, `strtotime` and date construction. On a Saturday afternoon, `next weekday` lands on Monday at midnight while `1 weekday` preserves the afternoon time. This subset does not cover arbitrary combinations of relative and absolute dates.

[`ReflectionClassConstant`](reflection_constants.blood) exposes the declaring class, modifiers, enum case status, deprecation, type and value. `getConstants(0)` selects nothing but can still throw if an initializer fails. `getReflectionConstant('Good')->getValue()` can succeed on the same class because it resolves only the named constant. Printing the reflector shows the type and value. Inherited constants keep their declaring class: `ReflectionEnum::IS_FINAL` belongs to `ReflectionClass`.

`ReflectionEnum` lists cases in declaration order and excludes constants that alias them. A case reflector can return its singleton or backing value without validating the entire enum. Two cases can both return `1` through reflection before a direct case read rejects the duplicate. Printing the reflector lists cases separately from constants and includes the readonly `name` property. Only backed enums also expose `value`.

PHP refuses to extend any enum, yet `ReflectionEnum::isFinal()` returns false for its built-in enums and true for user enums. Kin checks case identity through reflection and serialization for `RoundingMode`, `Random\IntervalBoundary`, `PropertyHookType`, `Uri\UriComparisonMode` and `Uri\WhatWg\UrlValidationErrorType`.

`ReflectionEnumBackedCase::getValue()` returns the enum object, even when the case has a scalar backing value. Inspect the method itself and PHP names `ReflectionEnumUnitCase` as its declaring class and `ReflectionClassConstant` as its prototype. The override declares `UnitEnum` where the prototype has a tentative `mixed` return type. Use `getBackingValue()` for the scalar.

`ReflectionMethod` exposes the nine `Generator` methods and their declared return types. The five iteration methods have `Iterator` prototypes. A reflected `send` appears between the generator function and `ReflectionMethod::invokeArgs` in `debug_backtrace()`. The generator sees the value even when the caller passes it by name.

[`ReflectionFiber`](reflection_fiber.blood) can inspect the current fiber or a suspended one. The trace starts with `getTrace()` inside the running fiber and `Fiber::suspend()` outside it. Neither trace includes the caller of `start()`. After termination `getFiber()` still works, but `getCallable()` throws. Inspecting a running parent from its child remains unsupported.

[`ReflectionGenerator`](reflection_generator.blood) follows `yield from` to the executing child for `getExecutingGenerator()` and the innermost trace frame. `getFunction()` and `getExecutingLine()` describe the original generator. After it closes, PHP still accepts a new reflector and reports the function, but asking for the line throws. All seven upstream generator reflection programs match the pinned CLI directly. Four disagree with their file or whitespace expectations on stdin, so only three count above.

[`ReflectionReference`](reflection_reference.blood) inspects the actual key. `$a['0']` can read integer key zero while `ReflectionReference::fromArrayElement($a, '0')` throws `Array key not found`. A wrapper keeps the alias alive. Its ID alone does not. Kin assigns each inspected reference 20 opaque bytes using `getentropy` on first `getId()` and compares identity and length against PHP, never the random bytes across processes.

Once the last alias and wrapper disappear, a different reference can get the **same ID**. [PHP 8.5.7 derives it from the reference address and a secret](https://github.com/php/php-src/blob/php-8.5.7/ext/reflection/php_reflection.c#L7173-L7187), so it can repeat when the allocator reuses that address. Kin does not reproduce allocator-dependent ID reuse.

[`random_bytes`](entropy.blood) uses the same OS source in chunks of at most 256 bytes. Kin refuses requests above 1 MiB or a failed OS read. The suite includes four `settype` tests where an error handler writes random data that the conversion then replaces. It excludes two others where PHP prints that random data.

`random_int` samples the inclusive interval, even from `PHP_INT_MIN` to `PHP_INT_MAX`. Kin masks OS randomness to the required number of bits and retries values beyond the last offset. Tests compare bounds, types and diagnostics. They cannot expect two independent draws to match.

[`rand` and `mt_rand`](twister.blood) share a separate, non-cryptographic sequence. Seeding either alias resets both. `rand(20, 10)` swaps the endpoints while `mt_rand(20, 10)` throws. Eight more random extension programs cover ranges, seeded output and the deprecated PHP variant. Kin uses OS entropy for unseeded calls and compares the actual sequence only when the test supplies a seed.

Two `Random\Engine\Xoshiro256StarStar` objects compare equal even with different seeds. `var_dump` shows four state words, but an array cast returns an empty array. [Kin](engines.blood) copies the sequence on clone and saves it across serialization. `Random\Engine\Secure` draws from the OS and [refuses cloning](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/clone/clone_with_010.phpt). Three additional [random engine tests](https://github.com/php/php-src/tree/php-8.5.7/ext/random/tests/02_engine) cover seeds, serialized bytes and rejection of all-zero state. The 10,000-draw reference program exceeds Kin’s instruction budget and stays outside the count.

Each `Random\Engine\Mt19937` has its own sequence. The constructor prepares all 624 words before the first draw. After draw 624, the saved cursor reads 624. Only the next draw replaces the block and moves the cursor to 1. Two more official programs check [the serialized state](https://github.com/php/php-src/blob/php-8.5.7/ext/random/tests/02_engine/mt19937_serialize.phpt) and invalid modes.

`Random\Engine\PcgOneseq128XslRr64` accepts a 16-byte seed. PHP reads the high half first, but reads each half in little-endian order. [Kin](pcg.blood) composes jumps by doubling the distance at each step, so `jump(PHP_INT_MAX)` takes only 63 rounds. Two official programs check PCG seeding and serialization. A third checks [malformed snapshots of all three deterministic engines](https://github.com/php/php-src/blob/php-8.5.7/ext/random/tests/02_engine/all_serialize_error.phpt).

[Randomizer](randomizer.blood) shares its engine with the caller. Asking for one byte discards the rest of the engine word. Calling `__unserialize()` with the object's own snapshot fails: the outer exception reports invalid data and `getPrevious()` exposes the readonly property error. Five [official tests](https://github.com/php/php-src/tree/php-8.5.7/ext/random/tests/03_randomizer) cover serialization and a full 32-bit interval. Kin supports `nextInt`, `nextFloat`, `getInt` and `getBytes` with native engines.

With [PHP-defined engines](user_engine.blood), `nextInt` uses one short result, `nextFloat` fills eight bytes and `getBytes` joins chunks. Each call contributes at most eight bytes. Return the whole alphabet twice and ask for eleven bytes: [PHP gives you `abcdefghABC` if the second alphabet is uppercase](https://github.com/php/php-src/blob/php-8.5.7/ext/random/tests/03_randomizer/methods/getBytes_expansion.phpt). Four official cases cover chunk lengths, reference returns, exceptions and exit.

`getInt` assembles four bytes for spans up to 4,294,967,295 and eight for wider spans. `getFloat` always assembles eight. Surplus bytes never carry into the next attempt. With a one-byte engine, rejecting 51 wide draws takes 408 callbacks before PHP reports failure in 50 attempts. Four more official cases cover both widths, [extreme float ranges](https://github.com/php/php-src/blob/php-8.5.7/ext/random/tests/03_randomizer/methods/getFloat_extreme_range.phpt) and opposite signs.

[`getFloat`](random_interval.blood) uses [Goualard’s equally spaced grid](https://doi.org/10.1145/3503512) for all four endpoint choices. Even when only one float qualifies, PHP takes a full 64-bit draw. If neither endpoint qualifies and there is no float between them, it throws before drawing. The upstream `getFloat_error` program also prints a nondeterministic choice between two floats, so Kin uses seeded comparisons instead. Legacy Mt19937 scales `getInt` through a float but uses ordinary integer draws for shuffling.

`getBytesFromString` switches algorithms at 257 input bytes. With 256 choices PHP uses every byte of the engine word. With 257 it draws a new integer for each output byte. Kin also shuffles arrays and bytes and samples array keys. Three more official programs cover [agreement with array_rand](https://github.com/php/php-src/blob/php-8.5.7/ext/random/tests/03_randomizer/compatibility_array_rand.phpt) and argument errors. `pickArrayKeys` reports 50 attempts on the 51st consecutive duplicate. Kin refuses a single-key search after 1,024 consecutive holes.

PHP-defined engines can supply bytes for `shuffleBytes` and `getBytesFromString`. In weak typing mode, if `generate()` throws during `getBytesFromString(42, "7")`, the trace shows `getBytesFromString('42', '7')`. PHP replaces the first argument with its string conversion but leaves the length as the caller supplied it.

`get_class_vars(Random\Randomizer::class)` lists `engine` as `null`, even though the property has no default. `ReflectionClass::getDefaultProperties()` leaves it out. The reflected property is public, protected for writes and readonly. The `getFloat` boundary default resolves to the same `Random\IntervalBoundary::ClosedOpen` case as a direct lookup.

`shuffleArray` and `pickArrayKeys` retain their input across PHP engine callbacks. Unsetting the caller’s variable leaves the shuffle intact, while updating a referenced element changes the result. Three official cases exercise [all-zero bytes](https://github.com/php/php-src/blob/php-8.5.7/ext/random/tests/03_randomizer/engine_unsafe_nul.phpt), all-one bits and empty strings. An engine that always returns zeros can shuffle 123 elements but fails when asked to pick ten of their keys.

`array_rand`, `shuffle` and `str_shuffle` draw from the global sequence. Asking for every key of a multi-element array consumes no draws: PHP picks the smaller of the requested and excluded sets and returns the chosen keys in their original order. `shuffle` renumbers keys, while `str_shuffle` moves individual bytes, even inside a UTF-8 character.

[`highlight_string`](highlight.blood) keeps whitespace in the previous token’s color. A heredoc label and its body use different colors, and a tab becomes four spaces regardless of column. Kin supports the five `highlight.*` settings, UTF-8 input, simple interpolation and up to 1 MiB of rendered HTML. The PHPT runner accepts six-digit hex colors. `ini_restore()` silently leaves a changed color in place. Kin merges equal colors by value. PHP compares string identity, so separately computed copies can produce extra spans. Complex nested expressions and token-by-token output callbacks remain outside this subset.

`highlight_file()` and its alias `show_source()` read supplied files and empty memory streams. PHP applies its include policy even though highlighting never executes the code. With the default settings, `file_get_contents('data:,x')` reads `x` while `highlight_file('data:,x')` issues three warnings and returns `false`.

`php_strip_whitespace()` uses the same scanner. It removes comments without inserting spaces, so `return/**/1;` becomes `return1;`. After a heredoc, PHP reads one more token and adds a newline. The output need not mean the same thing as the input.

`[7]` and `[rand(7, 7)]` can give different answers to `isset($a[0.5])`. If a handler clears `$a` during the conversion warning, the literal survives in the compiled program. The runtime array needs another owner to survive the probe. Kin models this distinction for float offsets in `isset`, `empty`, `??` and direct `array_key_exists` calls.

[`ReflectionType`](reflection_types.blood) describes property, setter, class constant and method return types. `?iterable` stays a named type, while `iterable|string` expands to `Traversable|array|string`. Two named type objects for `int` and `string` compare equal with `==`. Use `getName()` to tell them apart.

Kin and PHP print the same bytes for `traits004`, `traits005`, `ReflectionClass_getDefaultProperties_001`, `ReflectionClass_hasMethod_001`, `ReflectionMethod_invokeArgs_error3`, `ReflectionProperty_constructor_error`, `ReflectionProperty_getValue_error` and `ReflectionProperty_setValue_error` in the reflection extension. Whitespace differs from the literal expectations, so none of these count toward the total.

[Bitwise operators](bitwise.blood) include `&`, `|`, `^`, `~`, `<<`, `>>` and the binary operators' compound assignments as statements. `chr` and `ord` work on bytes. The tests cover every byte, negative shifts, counts at and beyond 64 bits, and PHP 8.5 deprecations.

PHP 8.5 pipes (`|>`) evaluate stages left to right through the [callable dispatcher](closures.blood). A stage takes the previous value as its only argument. It cannot pass that argument by reference, even when the pipeline starts with a variable.

PHP accepts `42 |> (fn($x) => $x)` but rejects the same arrow without parentheses before executing the script. The diagnostic points at the input, even when the arrow starts several lines later. Direct `iterator_count(...)` and `iterator_to_array(...)` stages use the [iterator loop](iterators.blood), so counting visits every yield while collecting can overwrite duplicate keys.

Anonymous classes support constructor arguments, inheritance, interfaces and traits. Each declaration has one identity across repeated executions. `get_class` includes a NUL byte and a source suffix that `var_dump` hides. [Type checks](coercion.blood) such as `is_null`, `is_int`, `is_scalar` and `is_object` work directly and as first-class callables.

PHP checks a `callable` parameter in the receiving function’s scope. An instance method can accept `'self::secret'` for its own private method. Forwarding that same string to a global function with a `callable` parameter fails. A `string|callable` parameter accepts the string without checking the method or warning about `self`.

Union declarations like `int|float` and `Text|string|null` prefer exact matches before weak conversions. Kin supports `true`, `false` and `null` as literal types. `A&B` requires both interfaces, while `(A&B)|null` also allows null. Parameters, returns and instance properties check these constraints. Invalid declarations and relative class names inside unions remain incomplete.

[Shared references](typed_refs.blood) track which typed instance properties still point to the same cell. A write through an alias must satisfy all of them with the same value. Cloning an object can keep a restriction alive after the original object disappears. See [the differential tests](object_tests.py) for 54 combinations of types, binding order and write destination.

In weak mode, `$o->n /= 0` throws and can still change an `int` property from 7 to 0. An untyped property keeps 7. Strict mode keeps 7 in both cases, but a strict write through an alias to the typed property throws a `TypeError` with the division error attached as its previous exception. Kin checks direct properties and variable aliases. Nested offsets and hooked properties remain gaps.

Reading a fresh `public int $x;` throws even if the class defines `__get`. Calling `unset($o->x)` first lets `__get` run. PHP still checks the returned value against `int`. Kin compares both paths in weak and strict code, including after cloning. Direct writes to string properties can call `__toString`; coercion through nested offsets and references remains incomplete.

[Constants](constants.blood) cover top-level `const`, `define`, `defined` and `constant`. [Initializers](defaults.blood) accept nested arrays, unpacking, scalar arithmetic, shifts and bitwise `&`, `^` and `|`. Addition binds before shifts, so an enum case with `1 << 2 + 1` has value 8. A default of `6/0 + MISSING` throws for division by zero before looking up the constant. Supply the argument and PHP skips that calculation entirely.

`public int &$x` in a constructor binds the property to the caller's variable. The property constrains writes through that variable until the last alias to the object goes away. A child can redeclare the property while inheriting the constructor: `isPromoted()` then reports true for the parameter and false for the property. Kin checks 17 of 18 [constructor promotion tests](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/ctor_promotion). Class reflector text still differs.

An omitted parameter such as `public Item $item = new Item(3)` constructs a fresh object before promotion. Explicit `null` counts as supplied and still has to pass the type check. Kin handles nested constructor calls, named arguments and selected comparisons and concatenations in these defaults. A property or class constant initialized directly with `new` fails at compile time.

Constructor parentheses change the meaning of `new Factory::$kind`. Without `()`, PHP uses the field as a class name. In `new Factory()::$kind`, PHP constructs a `Factory` and reads the field. The suite covers all 12 Zend tests in `new_without_parentheses`, including immediate offset probes on anonymous objects.

Constant expressions can unpack arrays but reject traversable objects. In `const X = [...self::I]`, an earlier `const I = 1` stops compilation. Move `I` below `X` and reading `X` throws a catchable error instead. General constant expressions, forward dependencies and validation remain incomplete.

In a parameter default, `+ -0.0` keeps the minus sign. Define `const ZERO = -0.0` and `+ZERO` loses it. PHP [multiplies a literal by one](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_compile.c#L10068-L10074) but [adds zero when it resolves a deferred plus](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_ast.c#L801-L817). The same distinction makes `+[]` fail with `array * int` in ordinary code and `int + array` in a default. Kin also evaluates `-`, `!` and `~` in these initializers.

[Typed class constants](class_constants.blood) check literal types before execution and named values on resolution. Subclasses can narrow a constant's type unless the declaration is `final`. Kin also checks visibility and selected conflicts between trait constants. Trait comparisons still use initializer spelling, so equivalent expressions can disagree.

An [autoload callback](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/constants/gh10709_2.phpt) can construct a second `B` while resolving `A::C` for the first `B`. PHP gives both objects the same number if the inner one dies before the outer one gets its handle. Kin resolves a direct class constant lookup in the first deferred initializer before allocating the object. Later dependencies, inherited defaults and arbitrary expressions still need work.

When a property default concatenates a stringable global constant, successful construction usually leaves a string for the next instance. [Recursive autoloading](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/constants/gh10709_3.phpt) can make PHP call `__toString()` twice. The inner object gets a value, then the suspended outer expression resumes and can throw. Kin handles this for direct instance property concatenations.

For an instance property, `ReflectionProperty::getDefaultValue()` evaluates just that field and can return a different string on every call. `get_class_vars()` initializes even private defaults that it cannot show the caller. After that, the same reflector returns the cached string. `ReflectionClass::getDefaultProperties()` and ordinary construction also initialize the defaults.

For a static property, PHP keeps the expression separate from the live value. A first call to `getDefaultProperties()` can run `__toString()` twice for one field: once to initialize the live value and again to populate the result. Subsequent calls repeat only the second conversion. Kin handles direct static names and these lists for the declaring class.

Even [overwriting a static property](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/autoload/bug78868.phpt) can trigger an autoloader. If its default is `B::Y`, PHP looks up `B` before it stores the new value. Kin handles this lookup on direct access and on `ReflectionProperty::getValue()` and `setValue()`. A loader can change the variable naming the field without redirecting the original access.

For [an omitted argument](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/autoload/bug42798.phpt) like `function f(string $x = B::Y)`, the loader sees `f()` on the stack. Passing a value skips the lookup. If `B::Y` is the integer `9`, a weak caller gets the string `"9"` and a strict caller gets a `TypeError`, even though neither supplied that integer.

Computed names work in expressions and class defaults. With `$key = 'class'`, `Example::{$key}` returns the declared class name, but `Example::{'class'}` looks for an ordinary constant and throws. Kin recognizes quoted literals and their concatenations here, not every expression PHP can fold.

`Missing::{keyName()}` calls `keyName()` before trying to load `Missing`. Set `$class = 'Missing'` and write `$class::{keyName()}` instead, and a failed class lookup prevents `keyName()` from running. PHP also uses every byte of a computed constant name for lookup but stops at the first NUL when printing the missing name.

[Enums](enums.blood) share case objects across direct reads, aliases, defaults, `cases()`, `from()` and `tryFrom()`. The case list is a fresh array each time. The object tests compare 72 weak and strict lookup combinations and check that invalid declarations fail. Reflection, serialization, general backing expressions and indirect calls to built-in enum methods remain incomplete.

[Property hooks](hooks.blood) support block and arrow bodies, explicit setter parameters, inherited accessors, direct backing access and positional calls to parent hooks. Trait hooks use the consuming class's private scope. Promoted setters run in parameter order before the constructor body. Kin checks `final` on whole properties and individual accessors, and `#[Override]` on getters and setters only. The object tests check 42 combinations of reads, `isset` and `empty` on base and derived instances.

For `$obj->items[] = 5`, a by-value getter returning an array blocks the append. A getter returning an `ArrayAccess` object lets `offsetSet(null, 5)` run without calling the property setter. Kin also handles direct offset reads on a method result and `unset` on an offset of the returned object.

[Property contracts](contracts.blood) distinguish getter, setter and bidirectional requirements in interfaces and abstract classes. The tests check 44 declaration combinations, including cases that must fail. Sibling classes can share protected access through a common property declaration. Compound assignments such as `return $a->x += 1;` can use inherited getters.

Reference getters (`&get`) can expose a backing slot or a separate private property to aliases, reference arguments and `foreach`. Iteration calls visible getters and skips virtual write-only properties. Nested indirect writes, chained reference getters and some multi-level contracts remain incomplete.

[Property writes](readonly.blood) check `private(set)`, `protected(set)` and `public(set)` independently of read visibility. The object tests compare 54 combinations of setter scope, readonly status, caller and operation. Kin supports constructor promotion, implicit readonly slots in named and anonymous classes, nested writes, references and reinitialization during cloning. Reflection, serialization and some compound operations on objects remain outside this slice.

The [class parser](classes.blood) accepts named classes, single inheritance, scalar and array constants, instance properties with defaults, promoted constructor parameters and methods. [Method lookup](dispatch.blood) distinguishes public, protected and private access, instance and static calls, `self`, `parent` and `static`. The [object runtime](objects.blood) supports `stdClass`, `instanceof`, class and interface type hints, `clone`, `__clone`, `get_class`, `get_parent_class`, `is_object` and `spl_object_id`.

PHP reserves keywords by context. `C::CLASS` gives the class name, `C::class()` calls a method, and `const CLASS = 1` inside the class is fatal. A method can be named `echo` where a global function cannot. `readonly()` is legal even at global scope.

`echo 'before'; (1 + 1)::class;` never prints `before`. PHP folds the addition at compile time and rejects the integer. Change the second operand to `'1x'` and PHP prints `before`, warns about the numeric string, then throws a `TypeError`. Kin checks up to 128 instructions of scalar arithmetic, comparisons and concatenation for this distinction.

[Contracts](contracts.blood) cover multiple inherited interfaces, abstract methods, final classes and methods, and selected parameter and return type rules. Kin tries registered loaders for a missing parent, then traits, then interfaces. The class stays hidden during those callbacks. [Trait composition](traits.blood) supports nested uses, aliases, visibility changes, `as final`, `insteadof`, instance properties and scalar constants. Trait definitions must still appear earlier in the source. Validation remains incomplete for conflicts, overrides, variance and references to typed properties. Most built-in interfaces remain unsupported.

Overriding a method can load classes that an ordinary type check leaves alone. Kin looks up unresolved parameter types before return types when it needs ancestry to check an override. A class can even return its own subclass while that subclass is waiting for the parent to load. Kin checks all six [class-order examples](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/variance/class_order_autoload1.phpt) and nine corresponding failures.

A loader exception normally lets the caller retry a declaration. If another class already used the pending class to prove an override is legal, PHP can no longer undo the declaration. Kin reproduces the fatal error for both [parent](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/variance/loading_exception1.phpt) and [interface](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/variance/loading_exception2.phpt) lookups.

An exception while loading a method signature can also be fatal [even when the loader defines the requested class](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exceptions/exception_during_variance_autoload_2.phpt). PHP includes the requested class in the trace even if the loader declares no parameters. Kin keeps these extra arguments available to `func_get_args()` and backtraces.

[Override checks](contracts.blood) compare `#[Override]` on methods and properties, including promoted fields, with visible ancestor declarations. An abstract constructor counts, but an ordinary parent constructor doesn't. This is a targeted check, not general attribute or reflection support.

PHP accepts `#[MissingTag(UNKNOWN)] class A {}` even when neither name exists. Instantiating `A` does not instantiate its attributes. Kin retains attributes for every property and class constant in a grouped declaration. A trait's imported members resolve `self::` in the consuming class. Inherited members keep the declaring class's scope.

[`#[NoDiscard]`](discard.blood) warns on unused standalone calls to user functions, methods and closures. Assigning the result or explicitly discarding it with `(void)` suppresses the warning. Kin checks invalid declarations and routes warnings to `E_USER_WARNING` handlers. Native attributes, reflection and arbitrary attribute expressions remain incomplete.

`#[Deprecated]` raises `E_USER_DEPRECATED` on supported calls, direct trait uses and reads of global constants, class constants and enum cases. Kin resolves message and version arguments at use time. A deprecation handler can prevent a second `NoDiscard` warning by throwing. Reflection, nested handler traces and initializer caching with active handlers remain incomplete.

PHP warns before entering a deprecated function. A backtrace inside the error handler shows the caller but skips the deprecated function. For a deprecated exception handler the warning comes from `Unknown` on line zero, even when the original exception has a source location.

When checking an override of `DateTime::createFromFormat`, PHP can autoload both a parameter and a return class. If neither exists it names the parameter class first. An incompatible scalar parameter settles the check immediately, without trying to load the return class.

[Class relationships](relationships.blood) distinguish `is_a` from `is_subclass_of` for objects and names, including inherited interfaces. Only `is_subclass_of` accepts a class name by default. When strings are allowed, both can autoload the first argument, never the comparison target. `class_alias`, `class_uses`, `class_parents` and `class_implements` also try registered loaders unless explicitly disabled.

`class_alias` registers a second name at runtime. Construction, type checks, static calls and member inspection use the original class. `Alias::class` retains the source spelling. `get_declared_traits()` lists top-level traits with their declared spelling, then runtime trait aliases in lowercase. Alias resolution in inherited constants, trait composition and variance checks remains partial.

[Class defaults](class_vars.blood) use declaration values even after writes to static properties. `get_class_vars` reports uninitialized typed properties as null and skips virtual properties without invoking getters.

[Member inspection](member_exists.blood) distinguishes class names from objects in `method_exists`, checks declared and dynamic properties without running getters in `property_exists`, and filters `get_class_methods` by caller scope. These functions, `get_class_vars` and `get_parent_class` can autoload unknown names. `get_parent_class` returns the spelling from the parent declaration even if the child uses a different case or an alias. Internal class metadata is partial.

`#[AllowDynamicProperties]` suppresses creation deprecations on named and anonymous classes, their descendants and clones. It does not suppress undefined-property warnings. A compound update can leave a new property set to `null` even when the arithmetic throws. General attribute reflection and delayed validation remain unsupported.

Calls returning objects can be write targets. `pick($box)->items[] = 9` and `$box->get()->n++` evaluate the receiver once. A returned closure still rejects dynamic properties. Static property errors use the declared class spelling, including when a string names an internal class.

[Static properties](static_properties.blood) share storage by declaration. Kin resolves `self`, `parent`, `static`, class strings and objects, including typed writes, quiet reads, nested offsets and asymmetric setters. A subclass that uses the same trait again gets separate static properties. Rebinding a typed static property transfers its constraint to the new variable. The old alias can now hold a different type. Default and redeclaration checks remain incomplete.

Calling a static method directly on a trait triggers a deprecation before argument evaluation. Even when `__callStatic` would handle a missing method, a throwing error handler can stop the call. The same call through a class using the trait runs without the warning.

At `PHP_INT_MAX`, incrementing a static `int` property with `++` reports an overflow. Using `+= 1` reports an attempted float assignment. Both leave the integer intact. Reference diagnostics show `class@anonymous` even though `get_class()` returns the full name including a NUL byte and source location.

PHP counts fixed parameters when checking magic methods, including abstract and interface declarations. `__get(...$args)` fails at compile time, while `__get($name, ...$args)` receives an empty array after the name. The fixed parameter cannot be passed by reference.

If the last statement is `new A;`, the destructor’s backtrace names that line. Change it to `$a = new A;` and the object survives until shutdown, so PHP reports `[internal function]`. When a function returns and releases a local object, the trace points to the line that called the function.

`debug_zval_dump($x)` adds an owner while it inspects the object. Passing `$x` twice adds two owners before either dump. Assigning `$alias =& $x` adds none. Kin reports counts for selected ordinary objects, enum cases, weak references and lazy objects. It hides the payload of `SensitiveParameterValue`. General string and array counts, custom debug views and complex call frames remain incomplete.

In [a child destructor](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/unset/unset_prop_recursion.phpt), `var_dump` can report two properties and print only one. Inspecting the parent before `unset` builds a property table. PHP clears the value first and updates the table count after the children finish running their destructors.

[Object lifetime](lifetime.blood) covers `__destruct` at last release and request shutdown, including selected cycles and resurrection. [Magic dispatch](magic.blood) handles `__get`, `__set`, `__isset`, `__unset`, `__call`, `__callStatic`, `__invoke`, `__toString`, `Stringable` and direct `__debugInfo` views in `var_dump` and `print_r`. Use `isset` and `empty` with a single variable path. Literal-key writes to `$GLOBALS` let hooks replace a global binding. Nested overloaded paths, debug views inside arrays, serialization and export hooks, and cleanup during exception unwinding remain incomplete or unsupported.

The [expression parser](expressions.blood) accepts simple literals, nested arrays with explicit keys, references and unpacking, variable offsets, integer string offsets, parentheses, array union or integer addition (`+`), and strict comparisons (`===`, `!==`). Try `var_dump(array_keys([5 => 'a'] + [5 => 'b', 9 => 'c']));` and compare it with `var_dump(array_keys([...[5 => 'a'], ...[5 => 'b', 9 => 'c']]));`. Union keeps keys 5 and 9. Unpacking produces 0, 1 and 2. Other supported forms include `echo`, `print_r`, `array_values`, `array_reverse`, `__LINE__`, `PHP_EOL` and literal `hex2bin` calls.

[Request termination](exit.blood) supports `exit` and `die` as statements, expressions and first-class callables. Integer statuses reach the CLI as a low byte. Strings print without changing the current status. Successful termination skips `finally` but still runs shutdown callbacks and destructors. Argument unpacking, custom error handlers during conversion and nested cleanup remain incomplete.

[Labels](labels.blood) belong to the current function or script. A `goto` can enter a `catch` without binding its exception variable. The associated `finally` still runs. Jumps cannot enter a loop or switch, or cross a `finally` boundary directly.

[Exceptions](exceptions.blood) support `throw` expressions, nested `try`, multiple catches, `catch (A|B)` without a variable, and `finally` across returns and loop exits. Kin distinguishes `Exception` from `Error`, catches both via `Throwable`, and preserves the original location and formatted trace across rethrows.

Exception constructors run property setters in PHP order. If a `code` setter throws, the new message remains but the previous exception, severity and location have not changed yet. A separate PHP 8.5.7 quirk affects `Error` subclasses with property hooks: passing a previous exception can create a public `previous` property while `getPrevious()` still returns null.

Uncaught exceptions run an overridden `__toString()` before PHP reads the final location. With an empty filename and line −1, `ErrorException` shows `:-1` above the trace and `Unknown on line 4294967295` below it. The last line uses an unsigned 32-bit number. Lazy message objects and custom property hooks on exception fields remain incomplete.

[Backtraces](backtrace.blood) expose frames through `debug_backtrace`, `debug_print_backtrace` and `Throwable::getTrace()`. A trace copies scalar argument values at capture time, even for references, but retains object identity. Direct debug calls accept positional options and a depth limit. `#[SensitiveParameter]` wraps trace arguments, including variadics, in `SensitiveParameterValue`. Debug output hides the payload, but `getValue()` and `get_mangled_object_vars()` can retrieve it. Some built-in errors still store only formatted text, so `getTrace()` on those errors is unsupported. Exact exception dumps remain incomplete.

Masking belongs to one call frame. If a function passes a sensitive array to `array_chunk($data, 0)`, the `ValueError` trace contains the original array in the `array_chunk` frame and a wrapper in the caller. Even the presence of a frame can depend on syntax: `count(9)` throws without a `count` frame, while `count(value: 9)` includes one.

[Assertions](assertions.blood) run with the pinned CLI's enabled assertions. A direct `assert(false)` generates a description. Calling `$check = assert(...); $check(false);` leaves the message empty. Kin follows operator precedence and folds literal concatenation even in skipped branches: `assert(false && (1 . 2))` reports `assert(false && '12')`. In interpolated strings PHP prints `$x[1]` as `{$x[1]}` but `$x[01]` as `{$x['01']}`. Kin formats tokens, so complex declarations can still differ from PHP's syntax tree printer. Passing a throwable as the description preserves its identity and original trace.

`intdiv` divides signed integers directly. On the pinned 64-bit CLI, `intdiv(PHP_INT_MAX, 3)` is 170 larger than `(int)(PHP_INT_MAX / 3)` because `/` rounds the quotient to a float before the cast.

[Minimum and maximum](comparison.blood) preserve the winning value's type. PHP's direct `min(1, 1.0)` returns the second argument, a float. `min([1, 1.0])`, `min(...[1, 1.0])` and a first-class callable keep the integer. Arrays and variadic calls also compare operands in opposite orders, which matters for arrays with different keys. Kin supports positional array unpacking here, but not unpacked named arguments or iterators.

[Scalar math](math.blood) covers `pi`, `abs`, `ceil`, `floor`, finite and NaN checks, trigonometry, exponentials, logarithms, `sqrt`, `hypot`, `fmod` and `fpow`. Kin uses the host math library for the same floating-point rounding as the pinned CLI. `fpow(0, -2)` returns infinity without the deprecation that `pow(0, -2)` emits. The upstream `fpow` test also exercises [byte padding](byte_transform.blood): `str_pad` repeats the pattern independently on each side and puts the odd byte on the right. Kin caps padded output at 1 MiB.

Under `strict_types=1`, `call_user_func('sin', '2')` throws a `TypeError`, but `call_user_func('sin', ...['2'])` accepts the numeric string. The unpacked call runs through an internal wrapper. In a failing `call_user_func('log', ...['base'=>4])`, the wrapper trace keeps the key `base` and the inner trace shows `[null, 4]`.

[Error handling](errors.blood) covers selected engine diagnostics, `trigger_error`, `error_reporting`, `@`, `error_get_last`, `error_clear_last`, and setting, getting and restoring error and exception handlers. Handlers can retain captured variables and object-method pairs. Some diagnostic ordering still differs from PHP.

Inside an error handler, `get_error_handler()` returns null. PHP temporarily hides the running callback. A handler installed inside it can receive a nested warning. Restoring that replacement before returning brings the outer handler back for the next warning. Leaving the replacement installed makes it take over, even if the outer callback throws.

For an empty array, `$a[1] /= 0` normally warns, inserts a null element and throws. If the warning handler saves a copy of `$a` in a global, PHP abandons the update and returns null without dividing. `++$a[1]` in the same situation returns 1 even though the array stays empty.

During `$a[$k] = $x` with `$k = 1.5`, PHP warns about losing precision. If the handler changes both variables, the write uses the original index 1 and the new value of `$x`. Using `$x + 0` instead freezes that value before the warning.

PHP saves the live error mask for [each `@` expression](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_vm_def.h#L7705-L7748). With warnings enabled, `@error_reporting(0)` restores the previous mask but leaves `ini_get('error_reporting')` at `"0"`. Enabling warnings inside the expression cancels restoration. Generators share the live mask with their caller. Fibers save it on suspension and read the shared INI text when they start, so `ini_set('error_reporting', '010')` gives the caller 10 and a fresh Fiber 8.

Shutdown callbacks retain positional arguments, including arrays by value and objects by identity. Even in a `strict_types=1` file, PHP calls a shutdown function with weak scalar coercion. Kin supports user functions, closures, method pairs, magic dispatch and selected builtins including `var_dump`, `strlen` and `explode`. Named arguments, references and other internal functions remain incomplete.

Register `strlen` without a string and PHP reports the error at `[no active file]:0` when the request ends. An exception handler can catch it and let the next shutdown callback run. An uncaught error skips the rest of the queue, but destructors still run.

PHP validates the message before warning about `E_USER_ERROR`. In weak mode `user_error(5, "256")` converts both inputs, but the fatal trace shows `user_error('5', '256')`. A shutdown callback can read that call and its arguments in `error_get_last()['trace']` even when the mask hides the fatal error. An uncaught exception instead puts the stack in `message`. A deprecation handler can throw before the fatal error runs.

[Closures](closures.blood) support `use`, `use (&$x)`, arrow functions, `Closure::getCurrent()`, selected forms of `bind`, `bindTo` and `call`, and first-class callables such as `$object->method(...)` and `$class::$method(...)`. Try `$x = 1; $f = fn() => [$x, $GLOBALS['x']]; $x = 9; var_dump($f());`. The arrow captures `1` but reads `9` from the global table. `global $x, $y` binds local names to global cells. `$GLOBALS` reads and writes require literal keys. `unset($GLOBALS[$key])` also accepts computed strings.

PHP checks a closure's `use` list for duplicate names, `$this` and auto-globals before checking for collisions with parameters. Even `isset($this)` prevents a bound closure from dropping its receiver with `bindTo(null)`. A reference to `$this` inside a nested closure alone does not.

PHP 8.5 accepts `static function () { ... }` as a [property initializer](defaults.blood), class constant or parameter default. A property default shares the same closure across instances, including its static locals. Each omitted argument creates a fresh closure. A direct constant initializer rejects a `use` list, a non-static closure or even a static arrow function. Nested initializers and attributes remain partial.

First-class callables such as `strlen(...)` and `self::method(...)` follow the same identity rules. Two properties declared with `strlen(...)` get different closures, even though each property shares its closure across instances. PHP accepts `const F = ('strlen')(...);` but rejects `const N = 'strlen'; const F = (N)(...);` before executing any statements. Kin checks the expression form before lookup and resolves private methods in the declaring class. Autoloading remains unsupported.

`is_callable($v, true, $name)` accepts even an empty string as callable syntax. An ordinary object still needs an invocation method. PHP writes a name even on failure: a plain `stdClass` gives `stdClass::__invoke`, and a malformed array gives `Array`. Kin checks actual callability against its supported callback targets when syntax-only mode is off.

Syntax-only checks skip autoloading. An ordinary `is_callable` probe can run a loader and writes the callback name even when the loader throws. The array functions check their callbacks before visiting the first item, so [even an empty array](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/callable_param_exception_leak.phpt) can trigger autoloading.

PHP rejects `$x?->foo->bar(...)` before running the program. The nullsafe operator is on the receiver of the callable. In `$x?->foo($x->bar(...))`, the callable is an argument instead. When `$x` is null, PHP skips the entire argument and returns null.

With `declare(strict_types=1); $f=fn(int $x)=>$x;`, `$f('2')` throws but `$f->__invoke('2')` returns the integer `2`. The explicit method adds an internal caller. Its backtrace shows the original string while the closure frame shows the converted integer. Kin masks sensitive parameters in both frames.

An anonymous function can declare `self` and `parent` outside a class. Kin resolves these types against the closure's bound scope when checking arguments and results. For example, `$f = function(): self { return $this; };` can run as `$f->call(new A)` and then `$f->call(new B)` for unrelated user classes.

Inside a named function outside a class, `0 instanceof self` returns false. Replace `0` with a parameter and PHP rejects the function during compilation, even if nobody calls it. A [closure](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/self_instanceof_outside_class.phpt) can still acquire a class scope, so PHP waits until it sees an object before resolving `self`.

Static locals accept runtime expressions. A failed initializer can retry, and recursive calls keep the first completed value. Trait aliases have independent cells. Closure cloning and debug views of complex initializers remain partial. Static locals are distinct from [static class properties](static_properties.blood).

PHP can call `__toString()` to measure [an object's byte length](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/strlen.phpt). Inside that method, `debug_print_backtrace()` shows `strlen` if you called it through a variable. A direct `strlen($object)` skips that frame. Kin preserves the difference and rejects the object without calling its method under `strict_types=1`.

[Increment and decrement](strings.blood) distinguish numeric strings from byte strings, preserve postfix values and report PHP 8.5 warnings and deprecations. `str_increment` and `str_decrement` accept ASCII letters and digits. Overloaded properties and writes during error handlers remain incomplete.

Keyword `and`, `xor` and `or` bind below assignment and `print`. Only `xor` always evaluates both operands. `bin2hex` encodes arbitrary bytes.

Each [array](arrays.blood) has an internal pointer independent of `foreach`. `key`, `current` and `pos` read it. `reset`, `end`, `prev` and `next` move it. `array_shift` and `array_pop` remove a value and reset the pointer. `array_first`, `array_last`, `array_key_first` and `array_key_last` read endpoints without moving it. Complex by-reference expressions and some mutations during iteration remain unsupported.

The deprecated pointer functions on ordinary objects walk even private and protected properties. With an uninitialized first property, `$first = reset($o)` skips ahead to fetch a value. `reset($o);` leaves the pointer on the uninitialized slot. A subsequent `next($o)` can therefore return different values. Internal objects and custom property handlers remain incomplete.

`array_pop([1])` throws an error. If `f()` returns that same array, `array_pop(f())` issues a notice and returns `1`. If `f()` returns a reference, PHP pops the original array without a notice. Kin preserves the distinction for array edits, cursor movement and walks.

Reading an [undefined nested array](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/undefined_multidimensional_array.phpt) warns at each offset even if the program discards the result. Writing `$a[][2]->field = 3` creates the intermediate array and a null slot before the property assignment throws. Catching the error leaves `$a` equal to `[[2 => null]]`.

With `$a = [false]`, writing `$a[0][1] = 5` triggers a deprecation. The handler sees `[[]]`. If it throws, the catch block sees `[[1 => 5]]`. If it [replaces the entire array](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/falsetoarray_002.phpt), PHP drops the pending write before checking the final key. Kin handles direct writes and nested ones through literal integer and string keys.

[Array insertion](insertion.blood) distinguishes appending from rebuilding. `array_push` keeps earlier appends if a later one hits an occupied key. `array_unshift` renumbers integer keys and rewinds even with no values to insert. `array_splice` keeps string keys on both sides of the cut but discards replacement keys. Direct calls can unpack positional arrays after the destination. Traversable and named unpacking remain unsupported here.

`array_multisort` uses each column to break ties in the columns before it. It keeps string keys and renumbers integer keys from zero. Afterward, an append uses the total row count, even if only one key is an integer. Column values can come from unpacked arrays or explicit references in `call_user_func_array`.

With `SORT_STRING`, `sort()` and `array_multisort()` both throw on a `stdClass` comparison. Catch the error and look at the array: `sort()` has already moved the object as if it were an empty string and renumbered the keys. `array_multisort()` leaves the input alone. A column that never breaks a tie needs no conversions. Kin still rejects comparisons that would invoke `__toString()`.

`array_walk` and `array_walk_recursive` visit live slots. A callback can change an element through its first reference parameter. The recursive walk descends into arrays, passes nested objects as leaves and detects cycles on the active path. Walking an ordinary object directly exposes its stored properties, including private and protected names with NUL prefixes. PHP 8.5.7 even lets the callback increment an initialized readonly integer through that reference. Property types still apply, but getters and setters do not run.

The first argument also depends on how the caller produced it. `array_walk([1, 2], $callback)` throws, while `array_walk(range(1, 2), $callback)` emits a notice and visits both values. A function returning by reference lets the callback change the original array without a notice.

[Sorting](sorting.blood) covers `sort`, `rsort`, `asort`, `arsort`, `ksort`, `krsort`, `natsort` and `natcasesort`. Ties keep insertion order in either direction. PHP can report `5 < "11"`, `"11" < "2a"` and `"2a" < 5` at the same time, so which pairs the algorithm compares matters. Large mixed inputs can still diverge. Locale comparisons assume the C locale.

[Single-array string sorts](string_sort.blood) call `__toString()` on each comparison. Sorting objects labelled `b`, `a`, `c` calls them in the order `bacabc`. If a conversion throws, PHP stops calling user code but finishes reordering the array. Kin does not support replacing the input during conversion or running these hooks in `array_multisort` or SPL methods.

`array_is_list` checks the order of live keys. `array_key_exists` and `key_exists` distinguish absent entries from stored nulls. `array_search` and `in_array` use the runtime's strict and loose comparisons. The four lookup functions accept named arguments in direct calls. Unpacking, named callback arguments and objects that run user code during comparison remain incomplete.

`array_sum` and `array_product` use the arithmetic operators' numeric conversions and overflow behavior. They accept numeric prefixes with a warning. Extension objects with custom numeric conversions are outside the prototype.

[`array_column`](columns.blood) reads arrays, visible properties, getters and overloaded fields. It skips missing columns, keeps null values and appends rows with missing index keys. Direct named calls work. Unpacking and conversion of `array_column` itself to a callable remain unsupported.

[`array_slice`, `array_chunk` and `array_reverse`](windows.blood) count live entries and support `preserve_keys`. `array_keys` accepts loose and strict filters. These functions and `array_values` work in direct calls, first-class callables and `array_map`. Reading the entire `$GLOBALS` table is still unsupported.

`array_values` can keep the current pointer of a packed list. Deleting the last element can force a fresh list even when the remaining keys still start at zero and have no gaps. PHP also treats `&$this` as a detached reference: assigning through it leaves the receiver intact. Slicing `[&$this]` unwraps that reference, so a later `call_user_func_array` can warn about passing a value.

[Array operations](array_sets.blood) support `array_merge`, `array_replace`, `array_diff` and `array_intersect`, including the `_key` and `_assoc` variants. Value comparisons use string spellings, so `false` matches null but not zero. Conversion through `__toString` inside these operations remains unsupported.

`array_merge_recursive` appends numeric keys and collects colliding string values. `array_replace_recursive` descends only when both values are arrays. With `$x = [1]; $a = ['k' => &$x];`, PHP 8.5.7 throws `Recursion detected` for `array_replace_recursive($a, $a)` even though the input has no cycle. Adding `$y =& $x` makes the same call succeed. Kin reproduces that alternating behavior for shared references. It limits recursive work to 65,536 visited or copied entries and 128 active table IDs.

[Duplicate removal](sorting.blood) keeps the first key for each distinct value. With `[5 => 'A', 6 => 'a', 20 => 'a']`, `array_unique` and `array_unique` with `SORT_REGULAR` both keep keys 5 and 6. Append another item and the new keys differ: 7 for the default string comparison, 21 for regular comparison. The former builds a new array while the latter removes duplicates from a copy. Object string conversion is supported on the default path only.

[Building keys from values](rekey.blood) follows two rules. `array_flip` and `array_count_values` warn and skip anything except integers and strings. `array_combine` and `array_fill_keys` stringify non-integers, including objects with `__toString`. `false` becomes the empty string here, although `$a[false]` writes key zero. Nested conversions inside `array_map` remain unsupported.

[Padding and filling](padding.blood) add at most 65,536 elements per call. `array_pad` renumbers integer keys only when it adds elements. `array_change_key_case` keeps the first position and the last value when two keys collide. Appending past an occupied `PHP_INT_MAX` key throws an `Error`.

[Reference assignments](typed_refs.blood) can produce values inside expressions. In `$a[] =& f()`, a function returning by value runs even if the append fails. Only a successful destination lookup produces the notice about assigning by reference. PHP then writes through an existing alias instead of detaching it.

`substr` uses the same bounds as `array_slice` but counts bytes, even inside a UTF-8 character. `isset($a, $b[$i++],)` skips the increment if `$a` is missing or null. PHP accepts that trailing comma in `isset` and `unset` but rejects it in `empty` before running the script.

[`strtr`](replacement.blood) picks the longest matching key and never searches its replacement text. With one entry it converts the value to a string once, even if the key is absent from a nonempty subject. With multiple entries it converts the winning value on each match. Kin caps the multi-key scan at 16,777,216 estimated byte comparisons.

[Mail encodings](byte_transform.blood) include quoted-printable and uuencode. `quoted_printable_decode("a=00b")` returns three bytes, while `quoted_printable_decode("a\0b")` stops after `a`. `convert_uudecode()` ignores everything after a short line, even without a terminator. Its named parameter is `$string`, but its invalid-input warning calls it `$data`.

`crc32()` counts embedded null bytes. On the 64-bit target its result stays positive even when bit 31 is set: `crc32('123456789')` returns 3421780262.

[Byte spans](byte_search.blood) use literal sets of bytes. `strspn('abc', 'a..z')` returns 1 because the mask contains only `a`, `.` and `z`. `strcspn` counts bytes before the first match and `strpbrk` returns the matching suffix, including a leading NUL if that was the first match.

Unpacking can change an exception trace. `strpos(42, [])` rejects the needle and shows `int(42)` as the first argument. `strpos(...[42, []])` reports the same error but shows `string(2) "42"`. The direct shortcut converts a temporary while the unpacked call converts the argument itself.

[Byte searches](byte_search.blood) cover `strpos`, `stripos`, `strrpos`, `strripos`, `strstr`, `stristr`, `strchr`, `strrchr`, `substr_count` and the three `str_*` containment, prefix and suffix checks. On our x86-64 PHP build, `strripos("\xffA", "\xff")` returns false while `strripos("\xffA", "\xffa")` returns 0. [PHP's one-byte shortcut](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/string.c#L2056-L2083) stores the folded needle in a signed `char`. We check the one- and two-byte paths with all 256 initial bytes.

[`sscanf`](scan_fields.blood) scans bytes into an array or into caller variables. In `sscanf('12 abc', '%*d %s', $word)` the `*` discards `12`, but the return value still counts both matches. A failed conversion leaves its output variable alone. Kin limits positional fields to 4,096 slots.

`fscanf` uses the same scanner for in-memory streams. It reads a line before validating the format. `%z` consumes the whole line and throws a `ValueError`, but the same invalid format at end of stream returns `false`.

`substr_compare('', 'x', PHP_INT_MAX, 0)` returns `0`. With no bytes to compare, PHP skips the offset check. Change the length to `1` and the same call throws a `ValueError`. A negative offset past the start clamps to byte zero.

[String comparisons](byte_comparison.blood) cover `strcmp`, `strncmp`, `strnatcmp` and their case-insensitive counterparts. Natural order treats `02` and `2` as equal but puts `v02` before `v2`. The [base conversions](bitwise.blood) `decbin`, `decoct` and `dechex` render negative integers as unsigned 64-bit patterns.

[Splitting and joining](string_parts.blood) operate on bytes. `explode` retains empty fields and accepts negative limits. Kin caps results at 100,000 fields or 1 MiB of joined text. `implode` and `join` convert each element in order, including objects with `__toString` even under strict types. Weak string parameters, including separators, can also invoke `__toString`. Conversion of objects inside an `array_map` builtin callback and named arguments through a variable callable remain outside this slice.

[Byte transforms](byte_transform.blood) cover `str_split`, `chunk_split`, `str_repeat`, `strrev`, `trim`, `ltrim`, `rtrim` and `chop`. An empty input gives `str_split` zero fields but `chunk_split` one separator. The tests check all 256 byte values against trim masks, `str_rot13`, `ucfirst`, `lcfirst` and `ucwords`. PHP checks the previous **output** byte for word boundaries. `ucwords('aaaa', 'a')` returns `AaAa`, while `ucwords('aaaa', 'A')` returns `AAAA`.

`count_chars()` counts bytes, including NUL, in all five modes. `str_word_count()` treats hyphens differently at the edges of the input: `'-'` has zero words, while `' - '` has one. `wordwrap()` recognizes existing separators, with a wrinkle when cutting long words: `wordwrap('xa', 1, 'a', true)` returns `'xaa'`. The final `a` counts as text, so PHP inserts another `a` before it.

[`strip_tags()`](markup.blood) accepts tag names as an array or a string of tags. Allowing `b` keeps `<B title='a<b>c'>` as `<B title='abc'>`. PHP drops the angle brackets inside the quotes but preserves the attribute. Never use this as an HTML sanitizer. `nl2br()` inserts one break before either CRLF or LFCR and keeps both original bytes.

`levenshtein()` works on bytes and accepts negative edit costs. Even identical inputs can have a negative distance: `levenshtein('a', 'a', -1, 1, -1)` returns `-2`. Kin limits the product of the input lengths to one million and stores only one row of costs.

`similar_text('bafoobar', 'barfoo')` scores 5, while swapping the arguments scores 3. Both `foo` and `bar` tie for longest match. PHP picks the first one in the first argument, then looks for more matches on either side. Kin limits the combined search to one million byte pairs and writes the percentage through the optional third argument.

`strtok()` keeps a snapshot across calls. After `strtok('a:', ':')`, two more calls with `':'` quietly return false. Start with `'a::'` instead and the second follow-up warns that tokenization never started. Skipping the extra separator cleared PHP’s saved input. `soundex()` skips punctuation without resetting the previous sound: `b-b` gives `B000`, while `bhb` gives `B100`.

[Slash functions](slashes.blood) include `addslashes`, `stripslashes`, `addcslashes`, `stripcslashes` and `quotemeta`. `stripcslashes(addcslashes('n', 'n'))` produces a newline. PHP escapes the letter as `\n`, then reads it as a control character. A trailing backslash survives `stripcslashes` but disappears in `stripslashes`. Kin caps escaped output at 1 MiB.

[`array_map`](map.blood) accepts user callbacks, selected built-ins and null. A single input keeps its keys. Multiple arrays pair by position and pad shorter inputs with null. The prototype limits the number of input columns times the longest column's slot count to one million for mapped rows. [Array scans](scan.blood) support `array_filter` with either key mode, `array_reduce` with an optional initial value, and early exits for `array_find`, `array_find_key`, `array_any` and `array_all`. Direct calls accept named inputs. Invalid method diagnostics and internal callbacks remain incomplete.

`array_udiff_assoc` and `array_uintersect_assoc` call the comparator only for matching keys. Both accept just one array and a callback. PHP validates the callback, never calls it and returns every entry, even for the difference.

[`array_udiff` and `array_uintersect`](value_set.blood) sort each input before checking the next one. Give PHP `[3, 1]`, `false` and a comparator and the comparator runs before PHP rejects `false`. Even a single array can trigger comparisons. The result retains the first array’s original order and keys.

With `strcasecmp`, both `A` and `a` match a single `a` in the second array. `array_diff_ukey` removes both, but `array_intersect_ukey` keeps only `A`: the intersection consumes the match while the difference searches again for each key.

`array_diff_uassoc` and `array_intersect_uassoc` compare keys with a callback, then compare matching values as strings. Kin supports scalar values and arrays here. Object conversion remains unsupported.

`array_udiff_uassoc` and `array_uintersect_uassoc` take separate value and key callbacks. Intersect three copies of `[7 => 42]` in PHP 8.5.7 and the callbacks see `key(7,7)`, `value(42,42)`, `value(7,7)`, `value(42,42)`. After the first match, PHP still has the value callback selected when it compares the third array’s key.

In UTF-8 source, the [lexer](source.blood) accepts high bytes in identifiers, including `$🐘`. Names keep their original bytes. A precomposed `é` and an `e` followed by a combining acute accent name two different variables. Class lookup folds ASCII letters only: `École` matches `ÉCOLE` but differs from `école`.

The [upstream UTF-8 test](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/strings/utf8.phpt) contains a literal Latin-1 byte. Kin accepts non-UTF-8 bytes in complete single- and double-quoted strings in an otherwise ASCII main script. This path excludes interpolated strings and binary identifiers. `utf8_encode` assumes ISO-8859-1, and `utf8_decode` replaces both a valid euro sign and an incomplete multibyte sequence with `?`. PHP has deprecated both functions since 8.2.

[Quoted strings](quoted.blood) support multiline literals, single- and double-quote escapes, octal and hexadecimal bytes, Unicode code point escapes and `.=`. Double quotes interpolate `$a[key]`, `$o->x` and braced calls like `{$f('abc')}`. In a string, `${key}` reads `$key`, while `${key }` evaluates the constant `key` and uses its value as a variable name. The two forms emit different deprecations. `{${key}}` performs the indirect lookup without a deprecation.

[Heredoc and nowdoc](heredoc.blood) use the closing marker to strip indentation. Heredocs interpolate variables and decode escapes. Nowdocs preserve both literally. Kin accepts UTF-8 labels and counts CR, LF and CRLF as one line break each. It preserves the original bytes between body lines and drops the break immediately before the marker. Nested documents can reuse the outer label and choose their own indentation. Kin limits nested interpolation to 32 levels and still lacks some malformed expression diagnostics.

[Numeric literals](numbers.blood) support binary, octal (both `077` and `0o77`), decimal and hexadecimal integers, decimal fractions and exponents, and underscores between digits. The scanner treats `09` as invalid octal but `09e0` as decimal. PHP reports `0b2` as an unexpected identifier `b2` and `0b102` as an unexpected integer `2`. Kin checks these diagnostics in calls, arrays, returns and constant declarations. Other parser contexts remain partial.

When a function takes a reference, passing a [method that returns a reference](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug39944.phpt) lets it edit the original property. A value-returning user function supplies a detached copy with a notice. Calling through `call_user_func` instead passes values and warns, even for variables that already have aliases. After a positional user callback, Kin accepts named and unpacked arguments. Even `call_user_func('change', ...['b' => &$v])` leaves `$v` alone.

Inside a strict namespace, `call_user_func('strlen', false)` returns 0 when the name falls back to the global function. PHP calls the target through a weak internal frame. Spelling it `\call_user_func('strlen', false)` or importing the function directly skips that frame and throws `TypeError`. Kin keeps the original arguments in the wrapper trace even when the callback converts them.

Two calls to `strlen('abc')` in the same namespace can disagree. If a function called the builtin before a nested declaration installed a local `strlen`, that call site keeps using the builtin. A fresh call sees the local function. Kin caches the first successful lookup for braced conditional declarations in the same source unit. A missing function throws before its arguments run and leaves the lookup open for another attempt.

`use function Lib\change as strlen;` [disables global fallback](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/use_function/no_global_fallback2.phpt) for that alias. If `Lib\change` is missing, even `STRLEN(print 5)` throws without printing. The same call can succeed after a conditional declaration runs.

Inside `namespace Foo`, [calling `Foo\Bar()`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/namespaces/ns_026.phpt) looks for `Foo\Foo\Bar()`. The leading slash in `\Foo\Bar()` changes which function runs. Neither qualified call falls back to `Bar()`.

`forward_static_call` keeps the caller's late-bound class when forwarding to an ancestor. The positional form requires class scope, while `forward_static_call_array` works at top level too. Both array forwarders renumber integer keys before `__call` and preserve explicit references. Kin does not yet accept unpacked or named arguments to the non-array form.

PHP evaluates `side()` in `strlen(text: side())` before rejecting the unknown name. Kin checks names after evaluating each argument for selected direct builtins.

`new`, `class_exists`, `interface_exists`, `trait_exists` and `enum_exists` can run [registered SPL callbacks](autoload.blood) that declare types in the same program. The four probes accept `autoload: false`. A lookup suppresses recursive requests for the same name until it returns or throws. Kin supports explicit `spl_autoload_call`, registration, listing and removal for selected user callbacks. It does not search the filesystem or load Composer packages.

Static calls, class constants and static properties can also trigger a loader. `C::class` alone does not. In `C::$v = rhs()` PHP calls `rhs()` before loading `C`. With `$class = 'C'`, `$class::$v = rhs()` loads `C` first. Kin follows both orders. Dependencies inside constant initializers remain incomplete.

[`call_user_func_array`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/named_params/call_user_func_array.phpt) treats integer keys as positional arguments in insertion order and string keys as names. A reference parameter can write back through an explicit alias in the array. Without one, PHP warns and passes a copy. The similar-looking `f(...$args)` can create an alias itself. Kin covers user functions, methods, closures, magic dispatch and selected internal functions.

Dynamic calls support user functions and selected forms of `call_user_func`, `strlen`, `count`, `strtolower` and `strtoupper`. A null receiver in a `?->` chain skips argument evaluation. Direct [closure dumps](closure_debug.blood) show parameters, captures, receivers and static locals. `is_callable` accepts `callable_name: $name` for closures and strings. Reflection, nested debug views, most internal callbacks, binding restrictions and invalid argument diagnostics remain incomplete.

[Branch expressions](branches.blood) include strict `match`, grouped arms, `UnhandledMatchError`, ternaries, `??` and `??=`. In `A::$$s ??= ($s='b')`, PHP can check `$a` and write `$b` when `$s` starts as `'a'`. Braces alone keep the variable live. A function call inside the braces runs once and saves its result. Nested `ArrayAccess` writes fetch intermediate receivers again after the right side runs. Kin limits nested offset assignments with `??=` to 64 levels.

On stdin, `__FILE__` is `Standard input code`, but `__DIR__` is the physical working directory. Kin reads the path bytes with `getcwd` at compilation and rejects `__DIR__` if the directory cannot be resolved in 4,096 bytes. Magic constant names ignore ASCII case.

The CLI skips a leading `#!` line but counts its bytes in `__COMPILER_HALT_OFFSET__`. A top-level `__halt_compiler();` ends the UTF-8 source. The ignored trailer can contain arbitrary bytes within the same 1 MiB input limit. Each included file has its own offset, even when the script loads it twice. In global scope PHP's optimized `defined('__COMPILER_HALT_OFFSET__')` returns false even when `defined($name)` with that same string returns true. Kin distinguishes direct literals from variables, but does not fold all constant expressions into literals.

[`define`, `defined` and `constant`](constants.blood) accept named arguments, first-class calls and weak `Stringable` conversions. The third argument to `define` still accepts a boolean, but passing true warns and leaves names case-sensitive. Even with `strict_types=1`, a direct `defined(1)` in global scope looks for the string `"1"`. Passing the same integer in a variable throws `TypeError`.

`defined('C::X')` and `constant('C::X')` can autoload `C`. If the loader registers an alias, PHP uses the alias in errors about private or missing constants. Kin preserves that spelling. Calling `constant` as a mapped builtin does not yet load missing classes.

[Destructuring](destructure.blood) evaluates the source before computed keys and destinations, reads each nested parent once and calls `ArrayAccess::offsetGet` with the original key. If `replace` expects a reference, `replace(list($x) = $a)` fails after assigning `$x`. Adding `&` in `list(&$x)` lets `replace` overwrite the entire source array.

[`pack` and `unpack`](packing.blood) handle integer and floating-point byte order, padded strings, hex digits and cursor movement on the pinned little-endian platform. `unpack('C/C', 'AB')` returns only `[1 => 66]`: each slash starts numbering again. `C2` keeps both bytes. Kin limits output to 1 MiB of string data and 4,096 unpacked fields. String conversion hooks for packed values remain unsupported.

[`hex2bin`](byte_transform.blood) evaluates computed arguments at runtime. Odd length takes precedence over invalid characters: `hex2bin('z')` warns about length, while `hex2bin('zz')` warns about the digits. Both return false.

`get_html_translation_table()` returns five entries by default. For HTML 4.01 with both quotes enabled, a nonzero table selector returns 253 entries in UTF-8 and 101 in ISO-8859-1. Single-byte tables follow encoded byte order. The euro sign is byte `80` in Windows-1252 and `A4` in ISO-8859-15. In ISO-8859-1 it has no byte, so `html_entity_decode` leaves `&euro;` intact.

With `ENT_QUOTES | ENT_XHTML`, [`htmlspecialchars`](html.blood) writes `&apos;` for an apostrophe but `htmlentities` writes `&#039;`. Kin covers HTML 4.01, XML and XHTML references in UTF-8, ISO-8859-1, ISO-8859-5, ISO-8859-15, Windows-1251, Windows-1252, CP866, KOI8-R and MacRoman. PHP leaves `&#127;` intact in MacRoman even under XML rules, where Windows-1251 returns byte `7F`. The runner accepts these `default_charset` values and checks an empty `output_handler` against the pinned CLI.

`ENT_DISALLOWED` substitutes U+FFFD in UTF-8 and the text `&#xFFFD;` in single-byte encodings. MacRoman leaves controls unmapped in the full entity table, so `htmlentities` passes a NUL through while `htmlspecialchars` replaces it.

For Big5, Big5-HKSCS, GB2312, Shift_JIS and EUC-JP, Kin follows PHP’s limited HTML support. `htmlentities` raises a notice on nonempty input, checks byte sequences and escapes only the basic characters. `html_entity_decode` leaves `&#92;` intact for Shift_JIS and EUC-JP because PHP treats byte `5C` as a yen sign in these encodings. This is not a general transcoder.

With `ENT_HTML5`, PHP encodes `fj` as `&fjlig;` even in Windows-1252, but only decodes the pair in UTF-8. [The table generator](html5_data.py) takes 2,125 named character references from Python’s standard HTML5 data and checks PHP 8.5.7’s preferred spelling for each of 1,511 sequences. Kin searches the checked-in data in Blood. The upstream `html_entity_decode_html5` loop exceeds Kin’s execution budget and is excluded from the count.

[`parse_str`](query.blood) replaces the output variable with a new array. PHP turns `a.b[c.d]` into `$result['a_b']['c.d']`: only the outer key loses its dot. A decoded NUL ends a name but survives inside a value. Kin uses the CLI defaults of 1,000 input variables and 64 nesting levels. The fixture runner also accepts quoted `arg_separator.input` settings made of `&`, `;` and `/`.

`http_build_query` walks arrays and visible stored properties, skipping nulls, streams and recursive edges. Passing a backed enum directly raises a `TypeError`, while wrapping it in an array encodes its backing value. Both RFC 1738 and RFC 3986 modes leave the numeric prefix untouched. Kin uses an explicit stack and does not emulate PHP's native stack limit.

[`parse_url`](url_parts.blood) splits bytes without resolving the host or decoding escapes. `host:80` gives host `host` and port 80. Add `?` and PHP instead returns scheme `host`, path `80` and an empty query. The runner pins the upstream `urls.inc` input list and compares all eight component selectors as well as the combined result.

[`ip2long`, `long2ip`, `inet_pton` and `inet_ntop`](ip.blood) convert addresses without opening sockets. On the pinned 64-bit Linux CLI, `ip2long('255.255.255.255')` returns 4294967295. `long2ip()` reads just the low 32 bits, so both −1 and 4294967295 produce the same address. A leading zero in `192.0.02.1` makes it invalid.

[`file`, `file_get_contents`, `readfile` and `fopen`](data_urls.blood) read inline `data:` URLs and the exact names of supplied files. The main file contains the original stdin bytes, including any binary trailer after `__halt_compiler()`. Kin never opens a filesystem path or network URL. For `data:` URLs it decodes percent escapes or Base64 before applying offsets and lengths. An unescaped `+` becomes a space in plain data.

`readfile` and `fpassthru` send bytes through output buffers and return the byte count. With an output callback threshold of one byte, an 8,193-byte memory stream produces writes of 8,192 and one. PHP can map a regular file instead. Kin models that single write for supplied files at 4 KiB page boundaries on the pinned Linux target. A handler that changes the cursor or size during a pending transfer is unsupported.

`file()` with `FILE_SKIP_EMPTY_LINES` keeps blank lines because the newline itself counts as content. Add `FILE_IGNORE_NEW_LINES` to strip LF or CRLF before PHP checks for empty lines. A lone CR remains part of the line.

`fopen` accepts `r`, `rb` and `rt` for source bytes and data URLs. `fread`, `fgets`, `fgetc`, `ftell`, `feof`, `rewind`, `fseek` and `stream_get_contents` share a cursor across aliases. Reading exactly the last byte leaves `feof` false until a read asks for more. A successful seek clears it. Kin supports `SEEK_SET`, `SEEK_CUR` and `SEEK_END` for nonnegative destinations. `fclose` invalidates all aliases, but `get_resource_id` still returns the original number.

`php://memory`, `php://temp` and `tmpfile()` all stay in memory under Kin’s cumulative 1 MiB request limit. Truncating `Hello` to two bytes leaves `ftell()` at five on all three. The wrappers write the next byte at position two. `tmpfile()` writes at five, leaving three zero bytes in between. It also skips the default context, so the first `tmpfile()` in a fresh CLI request gets ID 4 instead of 5. `stream_context_get_default()` creates that context on demand.

[`Stream contexts`](stream_contexts.blood) store scalar and null options. Passing one to `fopen('php://memory', 'w', context: $c)` skips default creation, but inspecting the stream creates a separate empty context. PHP applies options in order, so a malformed wrapper leaves earlier writes intact. Replacing a notification callback with an invalid one removes the old callback before throwing. Kin handles registration and inspection of named functions and static methods. Object callbacks, network notifications and compound option values remain unsupported.

`get_resources()` exposes the extra memory stream behind `php://temp`. Keep a snapshot and close the wrapper: both entries now report `Unknown`.

[`stream_get_meta_data`](data_urls.blood) reports buffered bytes, not bytes remaining in a stream. Read four bytes from `php://memory` with `fread` and the buffer stays empty. Read the same four bytes with `fgets` through a newline and the next line can already be buffered. `php://temp` omits `eof`, `blocked` and `timed_out`. Kin declines metadata for `tmpfile()` because PHP generates a random path. Stored stream URIs count toward the 1 MiB budget.

`stream_set_chunk_size` returns the previous size. On `php://temp` it changes the inner stream, leaving the outer line reader at 8 KiB. On `php://memory`, enabling read buffering with `stream_set_read_buffer($f, 17)` uses the chunk size, even though the call supplies 17. A zero turns buffering off for `fread`, but `fgets` can still read ahead.

The stream inventories describe PHP’s pinned CLI. Kin never opens network connections. [`stream_is_local`](https://github.com/php/php-src/blob/php-8.5.7/main/streams/streams.c#L2003-L2037) checks the wrapper, so `data:,x` counts as remote. The pinned CLI lacks an HTTPS wrapper: `https://example.invalid` warns and falls back to a local path. Lock and terminal probes model the harness’s pipes and supplied streams.

`stream_wrapper_register` accepts an already declared class even if it has no methods. Restoring a replaced built-in wrapper moves it to the end of `stream_get_wrappers()`. Kin tracks registration, removal, restoration and `STREAM_IS_URL` per request. `fopen` on custom wrappers remains unsupported.

`stream_filter_register` accepts a nonexistent class without invoking an autoloader. Filter names are case-sensitive and can include null bytes. Kin tracks names and classes, implements direct calls on `php_user_filter` and checks subclass method signatures. Reflection leaves the first two arguments of `filter` untyped, but the native method requires resources.

`stream_bucket_new()` stores the original byte count in `datalen` and `dataLength`. Assigning a shorter string to `data` changes neither count. Both lengths are independently writable despite the [readonly annotations](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.stub.php#L59-L72). Kin supports standalone buckets and rejects a bucket handle passed as a brigade.

An empty subclass of `php_user_filter` leaves input unprocessed. On nonempty input PHP warns, then `file_get_contents()` returns an empty string, `file()` returns an empty array and `readfile()` returns −1. Kin handles one inherited read filter over supplied files or inline data, including dotted wildcards. [Including the main script through that filter](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/include_fail_during_read.phpt) fails before compilation. `include_once` recognizes the file before reading it and succeeds silently.

PHP still creates the filter before that `include_once` check. If a [property default references an undefined constant](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/filters/object_init_failure_2.phpt), PHP reports two attachment warnings before the caller catches the error. A matching user error handler suppresses both warnings without running while the exception is pending.

If `example.read.*` and `example.*` point to different missing classes, opening `example.read.text` warns about the **more specific class twice**. PHP [tries both factories](https://github.com/php/php-src/blob/php-8.5.7/main/streams/filter.c#L226-L258), but [each one starts the class search over](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.c#L270-L300). Without an autoloader, Kin reproduces these warnings for direct attachment and filter URLs. A throwing handler prevents `readfile()` from emitting the underlying bytes.

Kin can prepend, append and remove `string.rot13`, `string.toupper` and `string.tolower` on memory, temporary, supplied input and CLI output streams. A filter on `php://stdout` changes writes through that handle, leaving `echo` alone. On a read/write stream, [PHP installs two filters by default](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/streamsfuncs.c#L1222-L1276) and returns just the write handle. Removing it leaves the read filter active. Appending a read filter transforms bytes already waiting in the buffer. Prepending or removing a filter leaves those bytes alone.

That buffer also feeds `fgetcsv`, including quoted fields that cross line breaks. Unlike registration, [filter lookup](https://github.com/php/php-src/blob/php-8.5.7/main/streams/filter.c#L227-L230) stops at the first null byte. A handler that throws during mode conversion prevents attachment.

[Appending a PHP reader](https://github.com/php/php-src/blob/php-8.5.7/main/streams/filter.c#L304-L378) can call `filter()` before `stream_filter_append()` returns. The callback sees the unread bytes and a consumed count of zero. A normal read supplies `null` instead. If the first callback rejects the buffer, PHP keeps the original bytes and never creates the writer. Prepending skips that first callback.

If the reader returns `PSFS_FEED_ME` without taking the first bucket, PHP warns but [reuses the same storage](https://github.com/php/php-src/blob/php-8.5.7/main/streams/streams.c#L546-L643). Read `abcde` in three-byte chunks. The second fill overwrites `ab` with `de`, so the next callback sees `dec` and `de`. Passing both along gives `decde`.

When `stream_filter_append()` or `stream_filter_prepend()` creates a `php_user_filter` subclass, [PHP skips `__construct()`](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.c#L302-L339). `onCreate()` sees the requested name and parameters, but `$this->stream` is still null. Returning `false` rejects the filter and can trigger wildcard retries.

The class need not extend `php_user_filter`. Kin also accepts ordinary classes with public `filtername` and `params` properties and a four-argument `filter()` taking the counter by reference. [PHP supplies the stream](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.c#L150-L178) even to a private property, but skips an uninitialized `public mixed $stream;`. Assigning `null` in `onCreate()` makes that same property receive the stream. An initialized `int` property instead raises a `TypeError` before the callback runs.

Throwing from `onCreate()` can **leave the filter attached**. On a read/write memory stream, PHP allocates both objects but skips the second callback while the exception is pending. Catching it leaves a filter handle in `get_resources('stream filter')`. The inherited `filter()` rejects nonempty input with a warning and [sets EOF even with unread bytes](https://github.com/php/php-src/blob/php-8.5.7/main/streams/streams.c#L643-L648). Kin supports a single such attachment on a `php://memory` stream without waiting buffered bytes.

`stream_get_contents()`, `fread()`, `fgetc()` and `fgets()` can run a chain of PHP-defined readers on a memory stream or a [supplied read-only file](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/filters/read.phpt). Attach the readers before reading. [Removing the middle reader](https://github.com/php/php-src/blob/php-8.5.7/main/streams/filter.c#L420-L440) sends its last buckets through the remaining readers downstream. Only the removed reader sees `$closing = true`. At EOF every reader that runs sees `true`.

PHP [moves a bucket that is already in a queue](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.c#L433-L449). Cloning the PHP object still shares the bucket handle, so appending the clone can change the original entry’s position and bytes. Kin limits buffered output to 1 MiB and refuses nested filter operations.

On `php://memory`, a PHP write filter can turn `ab` into `[ab]`. If the filter reports consuming two bytes, [`fwrite()` returns 2](https://github.com/php/php-src/blob/php-8.5.7/main/streams/streams.c#L1224-L1294) and `ftell()` returns 4. If the filter leaves the counter alone, `fwrite()` returns 0 even though the same four bytes arrived. In a chain, only the first writer gets a counter starting at zero. Later writers get `null`, and changing it has no effect on the return value. Removing a `STREAM_FILTER_ALL` handle removes the writer and leaves its paired reader attached. Kin supports chains of PHP callbacks separately from native filters.

The same filter on [CLI stdout](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/streams/user_streams_consumed_bug.phpt) sends four bytes but `ftell()` reports 3 because a pipe starts at −1. A filter attached directly to `STDOUT` or `STDERR` survives until shutdown even if the script keeps neither handle. Kin also runs write callbacks on `php://stdout`, `php://stderr` and `php://output`.

Kin runs [`onClose()`](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.c#L110-L123) at `fclose()`, when the last stream reference disappears, or at request shutdown. Keeping the filter handle alone does not keep its stream open. With a filter on both directions, the read hook can still see the write handle during `fclose()`. At shutdown PHP invalidates newer resource handles first, so neither hook sees a live filter handle.

`fpassthru()` and `stream_copy_to_stream()` transfer PHP-filtered output in 8 KiB blocks, even when the filter receives smaller input buckets. Kin can copy from a PHP-defined read filter into a memory stream with or without a PHP write filter, or directly to [standard output](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/filters/bug73586.phpt) or standard error. Direct writes bypass PHP output buffers.

Copy to `php://output` instead and a one-byte output handler sees the first 8,192 bytes with the source at 8,192 and the destination still at zero. PHP advances the destination when the handler returns. If the handler throws, PHP can still copy bytes the filter already produced. A new input bucket then [fails before the filter runs](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/user_filters.c#L157-L177).

Copying from memory into a PHP write filter [retries any input the filter did not count](https://github.com/php/php-src/blob/php-8.5.7/main/streams/streams.c#L1795-L1828). A filter that forwards each bucket but reports at most two bytes consumed sees `abcde`, then `cde`, then `e`. The copy returns 5 while the destination contains nine bytes, `abcdecdee`. Reporting zero stops the copy with `false` and leaves any bytes already written in place.

`stream_get_line()` can return `false` before EOF. With a pass-through PHP filter, a two-byte chunk and input `abc,xyz`, asking for ten bytes up to `,` leaves `ab` buffered. PHP considers one chunk enough for a refill. Trying again returns `false` at position zero. Reading the rest with `stream_get_contents()` still returns all seven bytes.

Kin also supports [Base64 and quoted-printable conversion filters](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/filters/convert.phpt). Unlike `quoted_printable_encode()`, the default filter turns CRLF into `=0D=0A`. A line length of at least four enables wrapping. Base64 wraps between quartets, so a width of seven gives four characters per line.

PHP creates separate read and write filters. Passing an array as the line separator to a Base64 encoder warns twice when both directions are enabled, even before any I/O. The Base64 decoder ignores that option. An explicit `null` instead of an options array fails, whereas omitting the argument works. Kin refuses object separators.

The [quoted-printable stream decoder](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/filters.c#L952-L958) accepts lowercase hex but uses the uppercase offset. `=4a` becomes `j` while `=4A` becomes `J`. The standalone `quoted_printable_decode()` returns `J` for both. The stream decoder keeps a partial escape across reads and writes, even through `fflush()`.

Base64 reads and writes keep independent incomplete groups. A failed read can leave valid bytes in the buffer. With four-byte input chunks, `fread($s, 4)` on `QUJD=` through `convert.base64-decode` warns and returns `false`. The next read returns `ABC`. With the default chunk size, PHP rejects all five bytes together.

Removing a Base64 encoder flushes its pending group through later filters. On a memory stream containing `abcd`, read `Y` and then remove the read encoder. PHP returns `WJjjZA==` next, with an extra `j`. [PHP resets the read position](https://github.com/php/php-src/blob/php-8.5.7/main/streams/filter.c#L455-L468) before subtracting it from the buffer length, leaving the previous suffix in place.

The same thing happens with a PHP-defined read filter. Uppercase `abcdefg`, read `ABC`, then remove a filter that emits `!` when closing. With the default chunk size PHP returns `DEFGEFG!`. With two-byte chunks only `D` remains buffered, so PHP returns `DD!efg`. A failed flush warns and leaves the filter attached.

Appending `convert.base64-decode` can [fail before the first filtered read](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/filters/filter_errors_convert_base64_decode.phpt). If the remaining bytes are already buffered and contain invalid padding, PHP warns twice and leaves them readable. Prepending skips the waiting bytes.

Kin supports these read filters in `php://filter` URLs over data, memory, temporary streams and absolute supplied paths. The [PHP wrapper](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/php_fopen_wrapper.c#L339-L383) opens the inner stream before looking up filters. `php://filter/resource=data:,ab` returns `ab` but also warns twice because PHP looks for a filter named `resource=data:,ab`. `php://filter//resource=data:,ab` returns the same bytes quietly. URL filters have no separate resource handles. Kin limits the filter list to 4,096 bytes and refuses nested filter URLs.

`fopen()` also accepts a single PHP-defined URL filter without a destructor. For `php://stdout`, `php://stderr` and `php://output`, Kin supports that callback or a chain of byte transforms in the URL. A `w+` memory URL creates separate read and write objects. When `onCreate()` returns `false`, PHP warns twice for that direction but still opens the stream. Both warnings run before the next direction starts. Throwing from either the factory or a warning handler cancels the open.

On [temporary and data streams](https://github.com/php/php-src/blob/php-8.5.7/main/streams/memory.c#L381-L396), the read callback gets 8,191 bytes with `$closing=true`. At exactly 8,192 bytes it gets `$closing=false`, then a separate empty closing call. A memory stream sends that empty call even for short input.

The [`consumed` filter](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/filters.c#L1620-L1637) counts whole buckets. With two-byte chunks, reading `a` from `abcdef` and removing the read filter leaves `cdef`. Its closing seek also clears EOF. Kin refuses closing reads that combine it with `dechunk` or a conversion filter.

The [`dechunk` filter](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/filters/chunked_001.phpt) accepts bare LF as well as CRLF. A bad delimiter passes through the offending byte and everything after it. A zero chunk discards the rest, even if the script rewinds the underlying stream. On writes, `fwrite()` counts the encoded bytes it consumed while `ftell()` advances by the decoded length.

`file_get_contents()` seeks in encoded bytes but limits the decoded result. Kin also decodes partial reads through `fread`, `fgetc`, `fgets`, `fgetcsv`, `stream_get_line` and `stream_get_contents`. `stream_copy_to_stream` and `fpassthru` count decoded bytes. Output callbacks see the position after each 8 KiB transfer. Kin refuses seeks and writes with unread decoded data.

For literal local wrapper URLs, Kin handles failed opens, [callback exceptions](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exception_stream_wrapper.phpt) and plain text. PHP opens a URL again on the second `include_once`, sets the buffer mode and closes it without another read. Even if setting the mode throws on the first attempt, the URL appears in `get_included_files()`.

PHP asks `stream_eof()` after a successful wrapper read but keeps reading even if it returns true. A positive `stream_stat()` size stops the include at that byte count. An empty read ends it even if `stream_eof()` returns false. Omit the method and PHP warns “Assuming EOF” but fails the include. Kin buffers up to 1 MiB across at most 256 reads and emits the text after close. It refuses PHP opening tags, shebangs and replacement paths.

For an explicitly absent file, Kin can search an `include_path` made of local user wrappers whose `url_stat()` fails or [throws](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exceptions/exception_during_include_stat.phpt). PHP searches twice on an `include_once` miss. Each probe creates a fresh wrapper, sets its context to null before construction and runs its destructor even if the constructor throws. A missing method warns after destruction. Returning `true` counts as a miss, but even an empty array indicates success. Kin refuses successful stat results rather than opening a file.

Kin answers `filesize`, `filetype`, `file_exists`, `is_file`, `is_dir`, `is_link` and `is_readable` for exact supplied paths. It also models failed metadata lookups for explicitly absent paths and remote `file://` hosts. `file_exists` fails quietly, `stat` warns “stat failed” and `filetype` warns “Lstat failed”. Unknown local paths and host-specific details like timestamps remain unsupported. No lookup reads the host filesystem.

For a supplied file, `file:///` and `file://localhost/` URLs work with `fopen`, `file_get_contents` and `filesize`. `stream_get_meta_data` preserves the original spelling, including the case of the scheme. `realpath` returns false for that same URL. Unregistering the file wrapper causes an explicit URL to produce one more warning than a plain absolute path.

`opendir` accepts absolute parent directories of supplied files. Kin tracks `rewinddir`, `closedir` and stream metadata without listing the host directory. [PHP retains the last directory](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/dir.c#L130-L174) after `unset($handle)`. Calling `closedir()` without an argument still closes it, with a deprecation notice. `fclose($handle)` warns and leaves it open.

Those parent directories also support `file_exists`, `filetype`, `is_dir` and `is_file`. Kin reproduces `opendir` and `scandir` failures on supplied files and explicitly absent paths, plus `readdir` errors on invalid handles. A supplied file proves its parent exists, but says nothing about its siblings.

After `--source-name`, use `--directory-order config app.php,..,.,auth.php` only when the bundle contains the entire directory. The caller supplies the raw filesystem order, including `.` and `..` wherever they occur. Kin requires every direct child exactly once and at least one supplied descendant. Without a listing, `scandir`, `readdir` and `Directory::read` refuse to guess. On Linux PHP 8.5.7 each successful read advances `ftell()` by [4,097 bytes](https://github.com/php/php-src/blob/php-8.5.7/main/php_streams.h#L109-L112). `rewinddir()` resets the cursor but leaves that counter alone.

`dir()` returns a `Directory` with the original path and a readonly handle. Its `rewind()` and `close()` methods operate on that same stream. [Reflection reports that Directory is instantiable](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/directory/DirectoryClass_reflection_create_instance_no_construct.phpt), even though `new Directory` throws. Skipping the constructor leaves both properties uninitialized, so `read()` reports an altered stream.

For a bare supplied filename, `stream_resolve_include_path` searches the include path and then the caller's directory. `fopen` with `use_include_path: true` also tries the current directory on a miss. That fallback leaves the bare name in the stream's `uri`. A successful lookup instead records the resolved absolute path, even for a local file URL.

`stream_get_line` consumes the delimiter only when it fits entirely inside the length limit. `stream_copy_to_stream` copies between distinct buffers. An offset of zero keeps the current position, unlike `stream_get_contents`. A data URL also accepts `r+`, `rb+` and `r+b`. PHP rejects `fwrite` on it but lets `ftruncate` shorten its decoded buffer.

[CSV](csv.blood) uses the same quoted-field reader for `str_getcsv` and `fgetcsv`. The length argument limits the first read. An open quote can make `fgetcsv` read past that limit to finish the record. Kin preserves unfinished fields across PHP read filter callbacks, up to 1 MiB per record. `fputcsv` can write a row even when `__toString()` throws: the failed field is empty, and later scalar fields still reach the stream before `catch` runs.

Kin models `STDIN`, `STDOUT` and `STDERR` as resource values, without opening or closing host streams. An explicit cast to string produces `Resource id #2` for `STDOUT`, but passing it to `strlen` throws. `serialize` writes integer zero and `var_export` writes `NULL`.

Writes to `STDOUT` and `php://stdout` bypass output buffering and leave headers unsent. `php://output` writes through the active buffer like `echo`. `STDERR` and `php://stderr` go to the diagnostic stream. Kin models the pipes used by the harness: `ftell(STDOUT)` returns `false` before a write and `0` after one byte. A terminal or regular file can behave differently. Kin collects the bytes until the request finishes, so `fflush` cannot drive an interactive session.

PHP rejects writes through `?->` before execution, even inside `if (false)`. Passing the result to a reference parameter instead raises a catchable `Error` at the call. And [iterating by reference](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/nullsafe_operator/023.phpt) is legal: `foreach ($o?->items as &$v)` works on a copy of the array, but entries already shared by reference still point to their original cells.

[`range`](ranges.blood) accepts integer, floating-point and byte endpoints, optional steps and named arguments. The prototype stops at 4,096 elements. `str_repeat` limits its output to 1 MiB. Direct `pow` calls use the exponentiation operator and `gettype` reports PHP's legacy type names.

[Conversions](conversions.blood) include `get_debug_type`, `boolval`, `strval`, `floatval`, `doubleval`, `intval` with an optional base, and `settype` through references. `fdiv(0, 0)` produces `NAN`. When a [warning handler replaces that number with null](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_coercion/settype/settype_array_nan_with_error_handler.phpt), `settype($v, 'array')` wraps the replacement as `[null]`. A string conversion instead finishes with the original number and produces `"NAN"`.

[`printf`, `sprintf`, `vprintf` and `vsprintf`](format.blood) handle strings, bytes, integers and [floating-point fields](decimal_fields.blood), including numbered widths and precisions. Kin rounds the exact binary value to at most 53 decimal places. `sprintf('%.2x', 31)` produces an empty string, while `sprintf('%.2d', 31)` produces `31`. Zero padding with a plus sign turns positive infinity into `+NF` for `%+08f`. Output is capped at 1 MiB.

`%s` invokes `__toString` for each occurrence. If that method increments `$x` from 1 to 2 and returns `T`, `sprintf('%s:%d', $obj, $x)` gives `T:2`. Putting the same format in a variable gives `T:1`. Kin models the direct shortcut for simple literal `%s`, `%d` and `%%` formats with exactly the expected arguments.

[`str_replace` and `str_ireplace`](replacement.blood) preserve subject keys and count replacements across successive passes. Replacing `a` with `b` and then `b` with `c` in `aba` gives `ccc` and a count of five. The prototype caps intermediate strings and total output at 1 MiB. Dynamic named calls remain incomplete.

[`substr_replace`](replacement.blood) pairs array inputs by iteration order and preserves the subject keys. With `['abc']`, replacement `'X'` and offset `1`, a length of `null` or `[]` gives `['aX']`. A length of `[null]` gives `['aXbc']`: the element converts to zero, so the replacement deletes nothing. Kin caps the combined result at 1 MiB.

[`print_r`](dump.blood) returns `true` after printing or a byte string when asked to capture the display. Output from a top-level `__debugInfo` method stays outside that string. Even discarding the string can change later comparisons: PHP builds a property table when it inspects an object, changing how it orders uninitialized fields.

[`var_export`](export.blood) prints or returns PHP source for scalars, arrays, objects and enum cases. It runs getters on the outer object and warns on recursive references. Nested getters remain unsupported. The export limit is 1 MiB and 256 levels. An export can contain two identical keys when a parent and child each declare a private property with the same name.

[`json_encode`](json.blood) covers scalars, arrays, public properties, enum cases, UTF-8 handling, numeric strings and pretty printing. `JSON_THROW_ON_ERROR` leaves `json_last_error()` unchanged even on success. `JSON_PARTIAL_OUTPUT_ON_ERROR` takes priority and updates the error instead. A `JsonSerializable` callback can return `$this` to select public fields, but `[$this]` causes recursion. Direct calls and single-array `array_map` calls run nested property getters. JSON, `get_object_vars` and `var_export` show an uninitialized backed setter as `null`, while an array cast skips it.

Inside a getter invoked by `json_encode()`, `var_dump($this)` can print `*RECURSION*` even without a cycle. PHP guards the object while reading its hooked properties. `jsonSerialize()` has a separate guard, so it can dump its own receiver. Mapping `json_encode` or `serialize` over one array keeps both internal calls in the hook's backtrace.

[`json_decode` and `json_validate`](json_reader.blood) share a parser bounded to 1 MiB and 256 nested containers. Validation skips object construction. A key beginning with `\u0000` passes validation and works in an associative array, but decoding it as a `stdClass` property fails. Kin checks 76 [JSON extension programs](https://github.com/php/php-src/tree/php-8.5.7/ext/json/tests).

An unterminated JSON string reports a control character error, even when it contains only letters. End it with a backslash and the error changes to syntax. PHP scans an unexpected string before rejecting its position, so even `0"\ud800"` reports an unpaired surrogate.

[`serialize`](serialize.blood) encodes scalars, binary strings, arrays, ordinary stored properties and enum cases. Repeated objects use `r` and take a position in the stream. References use `R` and do not advance that counter. Each call runs nested `__serialize()` hooks once per object, including when a hook returns the object itself inside its data. Without that hook, `__sleep()` can select properties. An inherited `__sleep()` resolves private names against the runtime class.

[`unserialize`](unserialize.blood) reads scalars, binary strings, arrays, ordinary objects, enum cases and both reference forms. A reference to an overwritten key sees its replacement. Even a child of the discarded value can still be referenced later in the stream. PHP resolves enum cases even with `allowed_classes` set to `false`. The decoder checks byte offsets and `max_depth`. Both directions are bounded to 1 MiB and 256 levels. Use trusted examples only.

Object restoration skips the constructor. `__unserialize()` receives an array instead of automatic property writes and takes precedence over `__wakeup()`. Nested hooks run inside out. PHP queues a hook after the last declared value, even if the closing brace is missing and `unserialize()` returns `false`. When mapping `unserialize` over one array of strings, Kin finishes each string's hooks before starting the next one.

Legacy `Serializable` classes can return raw bytes, including embedded braces and NULs. Returning `null` serializes every occurrence as `N;` with one callback. Modern `__serialize()` takes priority when writing, but a legacy `C` record still calls `unserialize(string $data)` before deferred wakeups. Kin queues these callbacks after parsing, so it cannot yet reproduce side effects during parsing or share reference numbers with nested calls.

For ordinary objects, a stream can replace a readonly field twice, but property types still constrain later writes through references. Unknown or filtered classes become `__PHP_Incomplete_Class` objects. A cast reveals the original class name and stored fields, even though direct property access warns. Serializing the placeholder puts the original name back in the header.

Even `$o->x ?? 4` can warn when `$o` is incomplete. In contrast, `$o->x++` and `$o->x[1] += 2` throw `Error` without a preliminary read warning, so a warning handler cannot intercept the write.

Syntax outside this grammar can produce an experimental error (exit 2). Unsupported runtime combinations can still trap or return incorrect results. There is no extension loading, automatic cycle collection, resource support or complete number formatting. Dead slot indices remain allocated until the request ends. Do not run applications or untrusted scripts with this prototype.

## License

[MIT](LICENSE) covers the original code and documentation in this repository. This is an independent project, unaffiliated with the PHP Group or Anomaly. We do not redistribute the PHP source, upstream tests, Rust implementation or compiler binaries. The separate [PHP](https://github.com/php/php-src/blob/php-8.5.7/LICENSE) and [Blood](https://github.com/anomalyco/blood/blob/v0.0.19/LICENSE) downloads retain their own licenses.
