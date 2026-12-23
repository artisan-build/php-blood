# What went wrong first

The first curated run matched 97 of 100 cases. Two failures (`K08`, `O12`) had the right values but missed a PHP 8.5 deprecation. The third (`O06`) appended at zero after a string key and a negative integer key. PHP appended at `-2`. A string key takes up a position in the array but doesn't initialize its integer cursor.

Those fixes brought the curated run to 100/100. Then the first development run matched 7,997 of 8,000 programs. `order-0017`, `order-1394` and `order-1713` exposed a different mistake in our model of append.

## Deleting the only key doesn't erase its history

Run this on 64-bit PHP 8.5.7:

```php
<?php
foreach ([1, 7, 8] as $index) {
    $a = [];
    $a[$index] = 9;
    unset($a[$index]);
    $a[0] = 1;
    $a[] = 2;
    echo $index, ': ', implode(',', array_keys($a)), "\n";
}
```

```text
1: 0,1
7: 0,1
8: 0,9
```

All three arrays look identical just before the append. A rule like “take the greatest integer key ever written and add one” predicts `2`, `8` and `9`. A rule based on the current maximum predicts `1` three times. Neither works.

The difference is observable storage history. In this example the small indexes fit the initial packed array. Writing index zero after the deletion resets its append cursor. Starting at eight puts PHP on the mixed-array path, where writing zero leaves the old high-water mark in force. See [Zend's array implementation](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_hash.c) for the reference behavior.

Blood still stores entries in a linear vector. We track whether the sequence of writes would have kept PHP's packed representation, solely to reproduce the observable behavior. The [reduced tests](regressions.py) keep both sides of that boundary. They run in addition to the original seeds and do not inflate the frozen corpus score.

## When does a reference stop being shared?

Compare `python3 harness.py R13` and `python3 harness.py R14`. In both cases `$c` points at `$a[0]` when `$a` is copied to `$b`. In R13 the alias disappears before the first write. In R14 an append to `$b` forces separation while `$c` is still alive.

In R13 writing `$b[0]` leaves `$a[0]` at `7`. In R14 the same write changes `$a[0]` to `3`. Separation happens on the first write to the array, even if that write touches a different element. That is why the heap tracks references to each element separately from owners of the array.

## What the independent evaluation means

After fixing the append behavior, the first run on the reserved 2,000 seeds matched all 2,000. These seeds are new combinations from the same four generators, not a new language surface. Now that those results are public, future changes should treat them as regressions rather than unseen data.

The clean rerun on Debian 13 x86-64 (Blood 0.0.19, Clang 19, PHP 8.5.7 CLI, Python 3.13.5) matched **10,100/10,100** cases. All 100 RSS samples measured 1,516 KiB after warm-up. A separate AddressSanitizer build completed the same 11,000 requests with leak detection enabled and no reported errors. RSS and leak detection do not measure the exact live allocation count at each reset.

`make allocations` checks a stronger condition. The [test-only package](tests/alloc.blood.in) reads AddressSanitizer's live byte counter before the loop, while each result is still in use and after each request returns. All 11,000 requests increased the count while the result was live and returned to the original baseline afterward. Reading the counter **after** the last use of the result made the positive control fail: Blood can release the buffer before the closing brace. The ordinary executable has no sanitizer dependency.

## The same cases now run from PHP source

After the value model passed, we added a small PHP frontend. The same executable matched 10,100/10,100 cases via instructions and 10,100/10,100 via PHP source. The second run uses PHP's own `var_dump` instead of the harness's record format. The two runs share the same cases, so the second result checks translation and display, not another 10,100 distinct behaviors.

Three upstream tests provide a separate check against programs we did not generate. `python3 source_tests.py` reads their original file bodies from the pinned archive, passes each one unchanged to both executables and compares both results with the upstream expectations. All three matched:

| PHP 8.5.7 regression | What it caught or confirmed |
| --- | --- |
| [#69376](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug69376.phpt) | A self-reference survives the local return and copy. The original uses `print_r`, unlike our generated probe. |
| [#71539.5](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug71539_5.phpt) | In a reference assignment the right-hand element must exist before the nested destination is created. Getting this backward changes the order of the keys. |
| [#79364](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug79364.phpt) | After deleting both elements, each copy still appends at index two. |

These three were selected because they exercise the value model. They are not a random sample of the Zend suite. General syntax, automatic cycle collection, application support and performance parity remain unproven.

## A nested write changed its own input

We expanded the [selection](source_tests.py) by 23 programs. Before changing the grammar, six already matched, 16 stopped at the parser and one ran but printed the wrong value. That last case, [#72543.1](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug72543_1.phpt), exposed a runtime bug. The assignment `$arr[0][0] = $arr[0]` starts with a null element. Resolving the destination first turned that null into an array before we read it. PHP stores the original null.

We now read the value first and keep its storage alive until the write finishes. The same rule lets `$a = [$a]` capture the old array. Array literals build in temporary slots that disappear at the end of the statement. All 26 programs in that selection matched both PHP 8.5.7 and the upstream expected bytes.

## A later argument can change an earlier one

```php
function pair($x, $y) { return [$x, $y]; }
function bump(&$x) { $x++; return $x; }
$a = 1;
var_dump(pair($a, bump($a)));
```

Our first call stack produced `[2, 2]`. It waited until `pair` began to read both arguments. PHP captures the first value before `bump` runs, so the result is `[1, 2]`. The [compiler](control.blood) now looks up each parameter's passing mode before execution. It emits a copy or a reference where the argument appears. The [interpreter](vm.blood) transfers those captured cells into the callee's local slots. `var_dump` also waits until all arguments finish before printing anything.

The selection grew to 38 programs, including [nested `continue 2`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug44913.phpt), [a short-circuit condition inside `do…while`](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug80255.phpt) and [deleting and appending during reference iteration](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/gh13178_1.phpt). A separate [candidate](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/foreach/foreach_by_ref_repacking_insert.phpt) has a blank line before `<?php`. PHP prints that newline but the literal expectation omits it. We left it out of the passing count rather than trimming the output.

## One string, three conversion rules

```php
$x = '2px';
var_dump((int)$x); // int(2), silently
var_dump($x + 1);  // warning, then int(3)
var_dump($x == 2); // bool(false)
```

The [scanner](coercion.blood) records both the numeric prefix and whether it consumed the whole string apart from whitespace. Comparing two numbers after casting both sides would give the wrong answer here. Another trap: `['a'=>1] <=> ['b'=>1]` returns `1` **in both directions**. The [comparator](comparison.blood) looks up the left array's keys in the right array. A missing key stops the search. Reversing the operands and negating the result would disagree with PHP.

The [matrix](coercion_tests.py) checks 2,401 ordered pairs across ten operators. It also passes each value through six argument and return declarations in weak and strict mode. Of 1,176 calls, 574 should end in a `TypeError`. The [trace formatter](trace.blood) reads live parameter slots: if an earlier argument changed from `'2'` to `2` before a later argument failed, the trace must show `2` without quotes.

The selected set grew to 51 Zend programs, including [weak coercion through references](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/scalar_weak_reference.phpt) and [integer defaults for strict float parameters](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/scalar_float_with_integer_default_strict.phpt).

## Printing an object changes a later comparison

```php
class Box { public int $n; }
$a = new Box;
$b = new Box;
$b->n = 7;
var_dump($a <=> $b); // int(1)
var_dump($a);        // n is still uninitialized
var_dump($a <=> $b); // int(-1)
```

On the pinned PHP 8.5.7 CLI, removing the middle dump makes both comparisons return `1`. Inspecting either object builds a property table. [Zend takes a different comparison path](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_object_handlers.c#L2283) once that table exists. Our [runtime](objects.blood) records that change even when the object appears inside a dumped array. The [regression test](object_tests.py) compares both directions before and after inspection. This is why adding a debug print to a failing case can hide the failure.

The [dispatch tests](object_tests.py) vary which of three classes gets instantiated, whether the child overrides a method or constructor, the original method's visibility and the argument. All 108 combinations matched. A private call inside the parent stays bound to its own method, even when a child exposes a public method of the same name. A protected call can reach an override through a shared ancestor, as in [Zend's grandparent test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/inheritance/grandparent_prototype.phpt).

## A private method can satisfy a public trait requirement

```php
<?php
trait T {
    abstract public function f();
    function call() { return $this->f(); }
}
class C {
    use T;
    private function f() { return 42; }
}
var_dump((new C)->call());
```

PHP 8.5.7 and Kin both print `int(42)`. Move the public requirement to an interface and the class declaration fails. The trait still checks the signature. [Zend's source](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_inheritance.c#L2383-L2393) explains why it skips visibility: before PHP 8, traits could not declare private abstract methods. Code used protected requirements with private implementations. [Zend's own regression](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/traits/abstract_method_4.phpt) also covers public requirements.

An alias has three identities. Import `T::f` into `A` as `other`, then call `(new B)->other()` on a subclass. `__METHOD__` reports `T::f`, `__CLASS__` reports `A` and `static::class` reports `B`. [Kin](traits.blood) gives the alias its own call frame in `A` and jumps to the original body. The [tests](object_tests.py) exercise both quirks and compare 72 combinations of visibility, staticness, parameter types and declaration kind, including failures with diagnostics inline and on stderr.

## An alias you already unset can reverse shutdown order

```php
<?php
class X {
    function __construct(public $n) {}
    function __destruct() { echo $this->n; }
}
$a = new X(1);
$b = new X(2);
$c = $b;
unset($c);
```

PHP 8.5.7 and Kin print `21`. Change one line to `$c =& $b;` and both print `12`. By shutdown, `$c` is gone in both programs. What survives in the second program is the reference wrapper around `$b`.

[Zend walks global variables in reverse](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_execute_API.c#L210-L221) and drops direct, singly owned objects. It skips the reference wrapper. That lets `$a` go first. PHP then [walks the remaining objects in handle order](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_objects_API.c#L43-L60). Kin originally printed `21` in both cases because it only counted owners. The [shutdown pass](lifetime.blood) now checks whether the cell became a reference, even if only one name still points at it.

Calling `$a->__destruct()` yourself doesn't cancel automatic destruction. But if the automatic destructor saves `$this` in a global, dropping that saved object later **doesn't** trigger a second automatic call. Kin marks an object before entering the automatic destructor and keeps its properties and handle alive through the call. [Regression tests](object_tests.py) cover both cases.

## PHP adds two words when you print a TypeError

```php
<?php
$e = new TypeError('coffee, called in sick');
echo $e->getMessage(), PHP_EOL;
echo $e;
```

The first line says `coffee, called in sick`. The second starts `TypeError: coffee, called in sick and defined in Standard input code:2`. No function call failed. Nobody even threw the error.

We found this while catching an argument type error. Kin used to include `and defined` in the message because that matched the fatal diagnostic. But [Zend adds it when formatting the exception](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_exceptions.c#L740-L745) if the class is exactly `TypeError` or `ArgumentCountError` and the message contains `, called in `, spaces included. Remove the comma or use a subclass and the extra words disappear. [Kin tests all three cases](exception_tests.py).

`finally` can change what escapes a function. A return in `finally` replaces a pending exception. A throw in `finally` makes the original exception available via `getPrevious()`. A return by reference keeps the original cell alive even if `finally` rebinds the local variable. Compare Zend's [write through a reference](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/try/bug72215_1.phpt) with [rebinding the variable](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/try/bug72215_2.phpt). Kin originally returned a copy in both cases.

## Why a closure can compare unequal to its clone

```php
<?php
function inc($n) { return $n + 1; }
$a = inc(...);
$b = inc(...);
$c = fn($n) => $n + 1;
var_dump($a == $b, $a === $b, $c == clone $c, $c(...) === $c);
```

PHP 8.5.7 and Kin print `true`, `false`, `false`, `true`. The two wrappers point to the same named function, so they compare equal despite having separate identities. [Zend's comparison](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_closures.c#L446-L482) only compares distinct objects this way when both carry `ZEND_ACC_FAKE_CLOSURE`. A literal arrow lacks that flag. Converting an existing closure with `(...)` returns the same object.

Even a function wrapped this way can't ask for itself with `Closure::getCurrent()`. [Zend's recursion test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/closures/closure_get_current.phpt) succeeds inside a literal but catches `Current function is not a closure` inside `foo(...)()`. Kin holds the current literal in a frame slot so it survives until the call returns or throws.

The [capture tests](closure_tests.py) also distinguish three places a counter can live. A by-value capture starts over on each call. A reference shares changes with the outer variable. A static local persists across calls, but cloning the closure copies the counter at that instant. A named function shares its static with all its callable wrappers.

## Adding zero changes which arm wins

```php
$x = 0;
echo match ($x) { ++$x => 'first', 0 => 'zero', 1 => 'one' };
```

PHP 8.5.7 prints `first`. Reset `$x` and change only the subject to `$x + 0`. Now it prints `zero`. Both runs leave `$x` at 1. In the first, the increment changes the very slot that the comparison reads. In the second, the addition already saved a separate value. An array offset behaves like the addition.

[Zend compiles the subject once](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_compile.c#L6549-L6614), then evaluates each condition before comparing it with the subject. Evaluating once doesn't guarantee a snapshot. [Kin](branches.blood) keeps a bare variable live and saves the value of an offset. The [regression](source_tests.py) requires `firstzerozero` from both executables.

## A switch can warn before the first echo

```php
echo 'start';
while (false) {
    switch (0) { case 0: continue; }
}
```

PHP warns before `start`, even though the loop never runs. The switch counts as a level for `continue`. Targeting it acts like `break`. PHP suggests `continue 2` to reach the loop. [Kin resolves those levels](control.blood) before execution and checks both streams and inline ordering in the [diagnostic tests](coercion_tests.py).

The [switch matrix](source_tests.py) varies 12 subjects, four placements of `default` (including its absence) and four ways to leave the first case. The label functions print their arguments. That makes it possible to catch an interpreter that gets the final answer right but evaluates another label during fallthrough. All 192 programs also cross a `finally` block.

## A constant forgets a deleted key

```php
$a = [1, 12 => 2];
unset($a[12]);
define('SAVED', $a);
$b = SAVED;
$a[] = 3;
$b[] = 4;
var_dump($a, $b);
```

The next key is 13 in `$a` and 1 in `$b`. [Zend rebuilds the array](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_builtin_functions.c#L504-L551) from its surviving entries. Kin originally copied the next key along with them. [The new implementation](constants.blood) also follows references inside arrays but keeps objects intact. A constant can therefore hold both a snapshot of a variable and an object that still sees it change.

## A nested function outlives the call that created it

```php
function install() {
    function bump($n) { return ++$n; }
}
$n = 3;
try { bump(++$n); } catch (Error $e) { echo $e->getMessage(); }
install();
echo bump($n);
```

The first call fails before PHP increments `$n`. After `install()` returns, `bump` exists globally. Calling `install()` again produces a fatal redeclaration error that even `catch (Throwable)` cannot catch. The [diagnostic tests](exception_tests.py) check the previous declaration line and the active stack.

The [argument matrix](source_tests.py) compares five call forms, four parameter mutations and four argument counts. `func_get_args()` sees the current parameter values, including `null` after `unset`, but it omits defaults the caller never passed. An earlier snapshot keeps its own values even for a reference parameter.

## Changing two parameters changes only one reported argument

```php
function probe($first, ...$rest) {
    ++$first;
    ++$rest[0];
    $rest[] = 99;
    var_dump($rest, func_get_args(), func_num_args());
}
probe(1, 3);
```

`$rest` contains `[4, 99]`, but `func_get_args()` returns `[2, 3]`. PHP reads the current `$first` and the original extra argument. The count stays at two. With `&...$rest` and a variable holding `3`, the second argument changes to `4` too. The [48 comparisons](source_tests.py) also pass the same variable twice to catch accidental copies.

The caller sometimes needs the receiver's class to decide whether to pass a reference. In [Zend's trait example](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/traits/no_static_arg_binding.phpt), the trait declares a method that takes a value. The class replaces it with a method that takes a reference. Even `self::method($i)` inside the trait changes `$i`.

## PHP can tell how you spelled 42

Pass the strings `"42"`, `"42.0"` and `"42e0"` to a parameter declared `int|float` in weak mode. You get one integer and two floats. Reversing the declaration to `float|int` changes nothing. Add `string` to the union and all three keep their original spelling. PHP looks for an exact match first.

The [coercion tests](coercion_tests.py) exercise 12 declarations, 49 values, both strictness settings and both sides of a call. The 2,352 checks include caught error messages. The text matters: PHP displays `int|string` as `string|int` and `int|null` as `?int`.

## Removing two quotes turns 32 into 15

`"12" | "3"` returns the string `"32"`. PHP combines the first bytes, `0x31 | 0x33`, and keeps the unmatched `2`. Change the right operand to an integer and `"12" | 3` returns the integer `15`. The numeric string now becomes twelve. With two strings, only OR preserves the longer tail. AND and XOR stop at the shorter length.

The [bitwise checks](coercion_tests.py) compare 22 values in both positions across five operators, plus 22 complements. They compare the raw output, including bytes that aren't valid UTF-8. A separate loop round-trips every byte through `chr` and `ord` both directly and via first-class callables.

## PHP lists cases it refuses to look up

Declare `enum E:int { case A=1; case B=1; }`. In PHP 8.5.7, `E::cases()` returns two distinct objects. Both report `1` as their value. Reading `E::A` throws a duplicate-value error. Even `E::tryFrom(1)` throws: the lookup table itself is invalid. After catching the error, `E::cases()` still returns the same objects.

Zend [enumerates the constants directly](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_enum.c#L266-L288) and [checks for duplicates when building the lookup table](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_enum.c#L197-L264). Kin keeps the objects alive for the request and checks the backing values again on each lookup. This favors matching behavior over speed.

`--survey-enums` matched 53 of 152 files under `Zend/tests/enum`. Kin failed 24, the harness excluded 69 for unsupported sections and the reference CLI disagreed with six literal expectations.

## A reference can stop at a readonly property

When a readonly property holds an object, PHP accepts `$r =& $box->value`. Changing `$r->n` changes the object inside the box. Assigning a new object to `$r` leaves the original inside the box. With an integer in the property, taking the reference itself throws. Kin gives the caller a separate cell pointing to the same object, then tests both mutations.

Cloning grants each readonly property one successful replacement. A failed type check leaves that opportunity available. Calling `__clone()` directly grants none. [Zend clears the permission when the clone handler returns](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_objects.c#L268-L282). Kin ties it to the active clone frame and the new object's identity.

The two readonly surveys matched 24 of 63 programs. Kin failed four, the harness excluded 34 and the CLI disagreed with one literal expectation.

## A private setter and a public iterator disagree

With `public private(set) int $x = 1`, PHP 8.5.7 rejects `$r =& $a->x` outside the class. Yet `foreach ($a as &$r) { $r = 5; }` changes the same property to 5. Marking the property readonly changes that result: the loop throws before the body runs. Kin checks the direct and iteration paths separately.

`--survey-setters` matched 20 of 39 Zend files. One failed on reflection and 18 required other PHPT sections.

## A line that never runs makes a property writable

In PHP 8.5.7, `public int $x { get { return 99; } }` rejects `$a->x = 42`. Add `if (false) return $this->x;` before `return 99;` and the assignment succeeds. Reading `$a->x` still gives 99. Dumping `$a` shows 42. PHP decides whether to allocate storage by looking for a reference to the property in the hook body, before it executes any branches. [Kin tests both versions](object_tests.py).

`--survey-hooks` matched 96 of 211 [Zend programs](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/property_hooks). Kin failed 17, the harness excluded 94 and the CLI disagreed with four literal expectations. One of the four was `isset.phpt`, so the local tests check getter call counts and distinguish false from null independently.

## Writing out a setter changes what it returns

For a parent with `public int $x;`, calling `parent::$x::set("3")` inside the child setter returns the integer 3. Write out the apparently equivalent setter `set { $this->x = $value; }` on the parent and the call returns null. Both store 3. The implicit accessor also [rejects extra arguments](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/property_hooks/parent_superfluous_args.phpt) that the explicit setter accepts as a user function.

Three positive `#[Override]` programs initially matched even though the lexer discarded the attribute as a `#` comment. Kin now distinguishes `#[` from a comment. The [negative tests](object_tests.py) require an error when a getter claims to override a virtual setter or a setter claims to override a private property.

## Two constructor arguments, four values

Promote `$x = 1` and `$y = 2`. Give the first a setter that adds 10, and the second a setter that adds `$this->x`. By the time the constructor body runs, the parameters still hold 1 and 2, but the properties hold 11 and 13. Reversing the order would make the second setter read an uninitialized property. [The test](object_tests.py) checks all four values.

## A reference contract can still refuse a reference

PHP accepts `public readonly int $x;` as an implementation of `public int $x { &get; }`. After the constructor sets `$x` to 1, taking `$r =& $a->x` throws `Cannot indirectly modify readonly property A::$x`. A plain writable property accepts the same reference and lets the caller change it. The [contract tests](object_tests.py) check both the class declaration and the actual write.

## Adding one to 42 stores 43 but still reads 42

In [GH-19044](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/asymmetric_visibility/gh19044.phpt), the parent declares a getter that always returns 42. A child adds storage initialized to 1 and a protected setter. Its sibling can write through that setter because the parent declared the property. `return $a->foo += 1;` returns 43. Our [extended probe](object_tests.py) dumps the object and sees 43 in storage, while reading `$a->foo` still calls the inherited getter and returns 42. A private property of the same name in a common parent does not grant siblings protected access.

## A private final property depends on where you declare it

PHP 8.5.7 rejects `final private $x;` in a class body. Write `function __construct(final private $x) {}` instead and the class compiles, the constructor stores the argument privately, and a child declaring `public $x;` gets a fatal error. The [tests](object_tests.py) check both the successful construction and the failed redeclaration. Marking just a getter final leaves the child free to supply a setter. Marking the property final blocks the entire redeclaration.

## Two failed references, only one getter call

Give a getter the body `echo "G"; return 3;`. Taking `$r =& $a->x` prints `G` before PHP refuses the reference. Iterating with `foreach ($a as &$v)` refuses it without printing `G`. With `&get` both paths can expose the underlying slot. One [Zend test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/property_hooks/foreach_002.phpt) matched even when Kin skipped the getter and visited raw storage. The [extra probes](object_tests.py) make the getter print and add a field, so a loop that skips it now fails.

## A Unicode escape can produce invalid UTF-8

PHP 8.5.7 accepts `"\u{D800}"` and emits `ED A0 80`, three bytes that cannot appear together in valid UTF-8. It rejects `"\u{110000}"` before running the script. The [decoder](quoted.blood) writes bytes directly. [Tests](coercion_tests.py) check the boundaries and compare all 256 octal and hexadecimal escapes with the byte sequence from 0 to 255.

`--survey-concat` matched four of 14 [Zend programs](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/concat), including doubling a string to 33,554,432 bytes. Two failed on unsupported syntax and one exceeded the two-second limit while growing a string in 2,000 small steps. Six needed other sections and one disagreed with the reference CLI. The doubling test says little about repeated small appends.

## Incrementing 1e2 gives 101 or 1e3

Write `$x = '1e2';` and `++$x` returns `float(101)`. `str_increment('1e2')` returns the string `1e3`. The operator recognizes scientific notation, while the function advances the last digit. Carry can cross from digits to letters: `str_increment('Z9')` gives `AA0` and `str_increment('9Z')` gives `10A`.

The first implementation treated `++` as addition by one. That lost PHP's warnings on booleans and its deprecation for nonnumeric strings. The [Zend directory](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/in-de-crement) went from eight matches to 21. Five still fail and 13 need other PHPT sections. Five separate string function tests match; the polyfill fixture's literal expectation disagrees with our CLI over a trailing newline.

## Naming an argument puts count back in the trace

`count(null)` and `count(value: null)` throw the same `TypeError`. At top level the first trace goes straight to `#0 {main}`. The second starts with `count(NULL)` and ends with `#1 {main}`. PHP compiles the one positional argument to a dedicated instruction. Giving it a name or passing the default mode explicitly leaves a function call in the trace.

The [diagnostic tests](coercion_tests.py) check both forms, a missing first argument, strict mode and a first-class callable. The [upstream invalid mode test](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/array/count_invalid_mode.phpt) also checks that weak mode accepts both booleans. We exclude `count_basic.phpt`: the reference prints `Done` without the final newline in the literal expectation.

## An iterator can count values it cannot read

`iterator_count($it)` rewinds the iterator, checks `valid()` and calls `next()` until it runs out. Neither `current()` nor `key()` runs. With `iterator_to_array($it, false)`, PHP calls `current()` but still skips `key()`. An iterator that throws in `key()` can complete both operations, then throw when unpacked into `[...$it]`.

Unpacking also distinguishes literal and variable inputs. `try { $a = [...42]; }` fails before any statement runs. Move 42 into `$x` and the same `try` around `[...$x]` can catch the error. The [controls](object_tests.py) check the output before the failure as well as the error itself.

## An iterator can return a value that never reaches the loop

`foreach ($it as $v)` skips `key()` entirely. Add `$k =>` and PHP calls `current()` before `key()`, then assigns the loop variables. Throw from `key()` and the old `$k` and `$v` both survive. The [iterator tests](object_tests.py) distinguish this from assigning `$v` immediately after `current()` returns.

One [empty loop fixture](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/foreach/foreach_empty_loop_leak.phpt) initially printed the right answer for the wrong reason. A throwing destructor hid a missing `ArrayIterator` class. Implementing the class still left a timing bug: Kin ran a nonempty loop before the destructor threw. PHP destroys the temporary aggregate as soon as it hands off the iterator. Kin now releases it then, and we included the original fixture after checking both a nonempty loop and a destructor that returns normally.

## An ArrayIterator clone keeps the original alive

Start with `$a = new ArrayIterator([1, 2]); $a->next(); $b = clone $a;`. The original sees 2 and the clone sees 1. Now `$b->append(3)` makes `count($a)` return 3. Dump the clone and its private storage is the original iterator. Clone it again and the dump shows another layer. Kin uses that same chain so the cursors stay independent and the values stay shared.

## Naming the third argument changes the first

Set `$x = 1`. In PHP 8.5.7, `in_array($x, [$x = 2], true)` returns true. Reset `$x` to 1 and write `strict: true` instead of `true`. The answer becomes false. Both searches are strict. The direct positional call reads `$x` after the array is built. A named argument switches the call to a path that saves the first argument before the assignment.

Even aliases can differ. `array_key_exists($x, [2 => ($x = 2)])` returns true from the same starting value. `key_exists` returns false. Pass an invalid array key and the direct call complains about an offset, while the alias complains about argument number one. The [tests](source_tests.py) check those messages and compare 20 needles against 20 values in both strict and loose mode. The probes record this CLI build's behavior. Avoid relying on these side effects in application code.

## Appending to a copy can rewind the pointer

Move past the last item with `$a = [1, 2]; end($a); next($a);`. Now `$b = $a; $b[] = 3;` leaves `key($a)` at `NULL` but puts `key($b)` at `0`. Append `3` to `$a` as well and its key becomes `2`. The arrays now have equal contents and different pointers. PHP 8.5.7 resets an exhausted pointer when it separates a shared array. The original no longer needs a copy, so the new element lands under its pointer.

Four of 384 seven-step sequences initially differed from PHP. They exposed a second quirk: a sparse array can remember gaps even after switching to string or out-of-order keys. On `[2 => 2]`, move past the end and insert key `0`. The pointer stays invalid until two further appends. All 384 sequences matched after accounting for those gaps. [Zend bug 40705](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/foreach/bug40705.phpt) checks that `foreach` leaves the internal pointer alone.

## Changing a variable into an array offset changes xor

With `$x = true`, PHP 8.5.7 prints `bool(false)` for `var_dump($x xor ($x = false))`. Start with `$a = [true]` and `var_dump($a[0] xor ($a[0] = false))` prints `bool(true)`. The first expression reads the variable after the assignment. The second fetches the offset first. We saw the same difference with addition, so the [parser](expressions.blood) now shares that fetch rule with `match` and `switch`. These are observations about this PHP build, not a promise of evaluation order across versions.

[Zend bug 80184](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/bug80184.phpt) removes one closure per loop and calls it on the right of `and`. Assignment has to save the closure itself, not the boolean result. The runtime also has to keep the closure alive when the array drops its last reference.

The fixture reader now recognizes section names like [PHP's runner](https://github.com/php/php-src/blob/php-8.5.7/run-tests.php) instead of treating `-- Iteration 1 --` as a new section. That exposed three more failures across the indirect call and magic method surveys and one more CLI disagreement in closures. We still compare literal bytes, including trailing newlines.

## The innermost call initializes the static

In [Zend's recursive test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/static_variables/static_variables_recursive.phpt), twelve calls start initializing the same static variable. Only the deepest one finishes its initializer without calling the function again. It stores `Done 11`. Each outer initializer returns a different integer, but every call prints `Done 11`.

Kin checks for the cell twice: before evaluating the expression and again before storing the result. A thrown exception leaves no cell, so the next call retries. A successful null result counts as initialized. Trait aliases share instructions but need distinct cells, so named functions use both the method header and declaration address.

`--survey-statics` matched ten of thirteen files. Two require `eval`. The duplicate declaration case uses `EXPECTF` and matched separately against the CLI in both diagnostic modes.

## Parentheses change the type of −2⁶³

`-2**63` computes a positive power first. It overflows a signed integer, so negation produces a float. `(-2)**63` stays in range all the way to `PHP_INT_MIN`. PHP 8.5.7 reports that these results are equal with `==` and different with `===`. Kin checks each integer multiplication for overflow and switches to floating point only when necessary.

Unary signs also explain a surprising error: `-[]` reports `Unsupported operand types: array * int`. PHP treats the minus as multiplication by −1. The [arithmetic probes](coercion_tests.py) cover both signs over 26 values and all 676 ordered powers, including signed zero, numeric strings, arrays and objects.

One of 960 generated powers disagreed in the last digit: `(-46)**45`. We isolated it to `20047612231936.0**4` after the integer calculation overflowed. Blood's `f64.pow` rounded up one representable step relative to the reference CLI. Calling the same system `pow` as PHP matched all 960. The [manifest](package.blood) grants access to just that symbol. Results on other math libraries may differ.

## Changing the base can move the answer by 1,024

On the pinned 64-bit PHP 8.5.7 CLI these are two ways to write 2⁶³:

```php
<?php
$b = 0b1000_0000_0000_0000_0000_0000_0000_0000_0000_0000_0000_0000_0000_0000_0000_0000;
$h = 0x8000000000000000;
var_dump($h - $b, $h === $b); // float(1024), bool(false)
```

Both overflow a signed integer. Our first converter returned the same double for both. [Zend's binary converter](https://github.com/php/php-src/blob/php-8.5.7/Zend/zend_strtod.c#L4471-L4508) adds the ASCII code for each digit before subtracting 48. Those two operations round separately. The hexadecimal converter decodes each digit first. Kin now matches the difference, including in arithmetic.

`--survey-numbers` matched the one literal `EXPECT` in [numeric_literal_separator](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/numeric_literal_separator). All ten excluded `EXPECTF` programs also matched the CLI directly in both diagnostic modes. They don't count toward the literal suite.

## A heredoc can fail on line zero

Indent the closing marker by two spaces and put `$x` at the start of the first body line. PHP 8.5.7 reports invalid indentation in `[no active file] on line 0`. Add one space before `$x` and the indentation is still wrong, but PHP now names the input and the actual line. The same text in a nowdoc reports its real location either way. The [diagnostic controls](coercion_tests.py) check both error streams and exit status.

`--survey-heredoc` matched nine of 65 [Zend files](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/heredoc_nowdoc). The harness excluded 35 and the CLI disagreed with 21, including programs that require `nowdoc.inc`. That leaves no Blood mismatches among the nine eligible files, a narrow result. The separate tests cover 123 cases, including 108 combinations of delimiters, indentation, line endings and content.

## What the selection hides

The selected programs include 25 from the 95 files in `constants`. Another 25 failed, 39 needed unsupported sections and six disagreed with our CLI setup.

`--survey-types` covers all 496 files under `type_declarations`, including the intersection, DNF and union surveys. Kin matched 128, failed 58 and excluded 298 for unsupported sections. PHP disagreed with 12 literal expectations under our CLI setup. A declaration that should compile can pass even when the interpreter ignores its type. [Negative controls](object_tests.py) narrow an inherited parameter, widen a return and change a writable property's type in either direction. All must fail. Reordering `A&B` to `B&A` must succeed.

`defined('T::X')` can throw. Give an `int` constant the initializer `INPUT` and then define `INPUT` as a string. The name exists, but resolving it raises a `TypeError`. Reading an unrelated literal on the same class works. [The matrix](object_tests.py) compares 42 type and value pairs through `defined`, a direct read and `new T`. [Zend's repeated read](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/typed_class_constants_type_error2.phpt) checks that a failed lookup does not make the next one succeed.

The [typed reference case](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/intersection_types/typed_reference.phpt) exposed a missing check on the second property. Kin now checks both. Order matters even when the write fails: bind a null variable to `?string` then `?int` and assign `'bad'`. PHP reports inconsistent conversion between the two properties. Bind `?int` first and it names just that property. Both leave the variable null.

`--survey-anon` matches eight of 22 [anonymous class tests](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/anon). Four fail, nine need other sections and one disagrees with PHP under stdin. [Local cases](object_tests.py) compare full binary names through the hexadecimal transition from `$f` to `$10`. They also check that an interface implemented inside a factory method does not become an interface of the factory itself.

`--survey-named` matches ten of 33 [named parameter tests](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/named_params). Eleven fail and twelve need other sections. For `function f($a=10,$b=20,$c=30,...$rest)`, PHP reports three arguments for `f(c:3)` and zero for `f(extra:3)`. The first call fills skipped slots up to `$c`. The second stores the value under `extra` in `$rest` without adding a positional slot. We compare both explicit names and string keys unpacked from arrays.

`--survey-foreach` matches 24 of 58 [loop tests](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/foreach). Another 14 fail, 17 need other sections and three disagree with our CLI. One apparent match, `foreach_unset_globals`, only removed names that were absent. A local control with a live global exposed a no-op. Kin now removes the binding while preserving an alias and a same-named local. The control runs alongside the original fixture.

`--survey-pipe` matches 13 of 31 [pipe operator tests](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/pipe_operator). Six fail, including the generator example which calls `iterator_to_array` as a first-class callable. Twelve require unsupported PHPT sections. [Local comparisons](closure_tests.py) also check interruption, precedence and evaluation order. If `choose(&$v)` sets `$v` to 99 and returns an identity function, starting at 1 gives **1** for `$v |> choose($v)` and **99** for `choose($v)($v)`. The pipe reads its input before it evaluates the callable.

In `variadic`, nine matched, including [argument unpacking with coercion](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/variadic/bug80049.phpt), and 12 required other PHPT sections. In `arg_unpack`, twelve matched and two required other sections. [One test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/arg_unpack/many_args.phpt) passes 20,000 arguments. Kin captures the spreads in a dense array, so argument count does not depend on the number of variable slots.

`range('1','3')` returns three strings. `range('1','03')` returns three integers. A fractional step gives floats even with the original one-byte endpoints. Kin matched 300 combinations of endpoints and steps, including diagnostic traces. Eight [range fixtures](https://github.com/php/php-src/tree/php-8.5.7/ext/standard/tests/array/range) match, 21 need other sections and `range_bug71197` exceeds the prototype limit. The latter produces no output, so skipping the call would have hidden a failure.

With `$n = 'x'; $$n = ($n = 'y');`, PHP 8.5.7 leaves `$x` undefined and sets `$y` to `'y'`. Kin reads the simple name at the write, after the right side runs. A computed expression such as [the global import in this Zend test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/global_with_side_effect_name.phpt) must still run only once. Converting the result can run more than once: when `$$object ??= 4` creates a variable, PHP calls `__toString()` for the lookup and again for the write.

`${'1'} = 'hello'; $a = compact('1');` produces a string key `'1'`. `array_keys($a)` shows it, but `isset($a['1'])` looks for integer 1 and returns false. Four upstream compact tests match, including [recursive inputs](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/array/compact_variation1.phpt). Three require other PHPT sections.

`EXTR_PREFIX_IF_EXISTS` still creates missing variables. Given `$x = null` and no `$y`, importing `['x'=>1,'y'=>2]` with prefix `p` sets `$p_x` and `$y`. Kin compares all seven modes with and without references. Five [upstream extract tests](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/array/extract_typed_ref.phpt) match. The CLI disagrees with nine literal expectations and one file needs other sections.

`array_column` keeps a public null property but skips an uninitialized typed one. An overloaded property needs `__isset` to say yes before `__get` runs. The getter can then return null and still earn a place in the result. [The visibility test](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/array/array_column_property_visibility.phpt) is one of five exact matches. Two more files match the CLI but disagree with their literal expectations. One needs other sections.

`array_keys($a)` returns every key. `array_keys($a, null)` filters for values loosely equal to null. Try `array_keys($a, strict:true)` and PHP reports that the default value of `$filter_value` is unknown. Kin compares that error and trace in both output modes. [The array tests](source_tests.py) also cover 98 slice boundaries and key flags. Across the five upstream families, six files match, one needs the whole `$GLOBALS` table, six require other sections and 52 disagree with the CLI.

`array_product([3, []])` warns and returns 3. `array_product([3, 'x'])` also warns but returns 0. PHP skips the array and multiplies by zero for the string. With `'4x'` the warning changes and the product is 12. [The mixed-value comparison](coercion_tests.py) checks both diagnostic modes, including results after the warnings. Six upstream sum and product programs match, ten need other sections and six disagree with the CLI.

`array_find` can return a value that would fail its own predicate. Start with `$v=1; $a=[&$v,2];`. The callback receives 1 by value, changes `$v` to 9 and returns `$x===1`. PHP reads the winning slot again and returns 9. Changing `$v` to 4 afterward changes the array, but the result stays 9. [The regression](closure_tests.py) checks all three numbers. Nine upstream programs across the six scan functions match, two need other sections and nine disagree with the CLI.

`array_map` can call a function that would reject the same argument directly. With `declare(strict_types=1)`, calling `f('7')` when `f` requires an integer throws. `array_map('f', ['7'])` passes the integer 7. PHP's internal function makes that call. [The tests](closure_tests.py) distinguish the two calls and compare the extra internal frame on failure.

`--survey-map` checks all 24 `array_map*.phpt` files in the [standard array suite](https://github.com/php/php-src/tree/php-8.5.7/ext/standard/tests/array). Two match, one fails to parse, four require other sections and 17 disagree with the CLI. [The basic example](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/tests/array/array_map_basic.phpt) prints `Done` without the final newline in its expectation. Both interpreters agree on that output. We still exclude it.

Unpacking a generator directly into `f(...$args)` can give a different answer from collecting it first. Yield keys `8`, `8`, `'3'`, `'03'` in sequence. Both 8s contribute positional arguments, as does `'3'`. The leading zero keeps `'03'` a name. `count($args)` reports four, `func_num_args()` reports three. Insert `iterator_to_array` first and the repeated 8 overwrites the first value. The counts drop to three and two. [The comparison](source_tests.py) checks the values as well as the counts.

In `type_declarations/union_types`, nine matched and 38 required other sections. The parser once mistook `yield;` for a constant lookup. [The fixture](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_declarations/union_types/generator_return_multiple_classes.phpt) never called the method, so its output matched. We only included it after adding a [control](exception_tests.py) that calls a generator with the same return type.

Kin matched 13 programs from the `switch`, `offsets` and `class_name` directories. Another four failed, 22 needed unsupported sections and eight disagreed with our CLI setup. All ten literal `switch` cases matched, including [a function declared inside a case](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/switch/bug29944.phpt). The two remaining switch files require formatted expectations.

Across `indirect_function_call` and `call_user_functions`, four matched, ten failed and 19 needed other PHPT sections. For example, Kin still misses [indirect calls with empty class or method names](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/indirect_function_call/indirect_call_string_002.phpt).

The `match`, `coalesce`, `list` and `nullsafe_operator` surveys cover 153 files. Kin matched 50 and failed 24. Another 75 needed unsupported sections and four disagreed with our CLI setup. For example, [bug 81684](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/coalesce/bug81684.phpt) now initializes a missing global quietly, but [list_reference_007](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/list/list_reference_007.phpt) still needs `ArrayAccess`.

The three surveys `--survey-closures`, `--survey-arrows` and `--survey-callables` cover 209 files. Kin matched 57 and failed 30. The harness excluded 110 files with unsupported sections. PHP disagreed with 12 literal expectations under our stdin setup. For example, [first_class_callable_002](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/first_class_callable/first_class_callable_002.phpt) expects a trailing newline the program doesn't print. We don't count it.

Run `python3 source_tests.py --survey-try` and `--survey-exceptions` separately for all 174 files in [try](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/try) and [exceptions](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/exceptions).
Kin matched 57 and failed 21. The harness excluded 78 files with other PHPT sections. PHP disagreed with 18 literal expectations under our CLI setup.
Kin now handles [two throwing destructors in one operation](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/try/bug73337.phpt) and [an object-method pair as an exception handler](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/exceptions/exception_handler/exception_handler_003.phpt).

`python3 source_tests.py --survey-magic` checks all 157 files in [Zend/tests/magic_methods](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/magic_methods). Kin matched 38 and failed 39. Of those failures, 22 hit unsupported syntax. [bug47353](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/magic_methods/bug47353.phpt) exceeded the two-second limit. That destructor creates 3,000 objects. Another 73 files needed other PHPT sections and seven disagreed with our PHP CLI setup.

In [bug75420.1](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/magic_methods/bug75420.1.phpt), `__isset` changes the variable holding a property name from `"foo"` to `24`. The next `__get` still receives `"foo"` because the `??` expression already captured the name. Reading the variable afterward gives `24`.

`python3 source_tests.py --survey-traits` checks all 216 files in [Zend/tests/traits](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/traits). Kin matched 44 and failed 22. One failure, [GH-17728](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/traits/gh_17728.phpt), calls a static method directly on a trait. Kin reaches `__callStatic` instead of raising the deprecation that the handler converts to an exception. Another 117 files needed other PHPT sections and 33 disagreed with PHP under our CLI setup.

`python3 source_tests.py --survey-inheritance` checks all 70 files in [Zend/tests/inheritance](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/inheritance). Eighteen matched, nine hit unsupported syntax, one needed `Traversable`, 36 needed other PHPT sections and six disagreed with the literal expectation on our PHP CLI setup. [Bug 63468](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/inheritance/bug63468.phpt) exposed a lookup mistake. Inside the parent, `[$this, 'f']` can select the parent's private static method while `[Child::class, 'f']` selects the child's public one. Kin originally called the parent both times.

`python3 source_tests.py --survey-coercion` scans all 72 files under [Zend/tests/type_coercion](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/type_coercion). Seven matched, including [negative zero](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_coercion/float_to_int/negative_zero_check.phpt) and [an exception on a lossy conversion](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/type_coercion/float_to_int/union_int_string_type_arg_promote_exception.phpt). The parser rejected 21 programs. Another 39 use unsupported PHPT sections. For five, PHP itself disagreed with the literal expected bytes under our stdin setup. For example, `fopen(__FILE__, "r")` cannot open the input script by name. We keep those disagreements separate from Blood failures.

`python3 source_tests.py --survey-unpack` reports every file under [Zend/tests/array_unpack](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/array_unpack). The PHP CLI matched all seven literal expectations we could run. Blood matched six. `classes` still fails to parse. Five other files need formatted expectations (`EXPECTF`) and one needs a conditional skip (`SKIPIF`). We count those six separately because we did not execute them.

### A generator can start when you ask how it ended

`function f() { echo 'run'; return 42; yield; }` returns a generator without printing anything. PHP sees the unreachable `yield` during compilation. Calling `getReturn()` on that fresh object prints `run` and returns 42. A fresh `send(7)` also starts execution, but it runs to the first yield, supplies 7 there and returns the **second** yielded value. [Kin's tests](exception_tests.py) check the order of those effects and the exception handlers that survive suspension.

`--survey-generators` matched 78 [Zend programs](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/generators). Kin failed 36, including a timeout in `gc_running_generator`. Another 60 require other sections and PHP disagreed with ten literal expectations. [Early destruction](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/try/bug71604.phpt) runs both nested `finally` blocks without falling through to the statement after the outer `try`.

### Delegated keys leave the outer counter alone

`yield 3 => 'a'; yield from [10 => 'b', 3 => 'c']; yield 'd';` produces keys **3, 10, 3, 4**. The last automatic key follows the outer generator's own 3. A loop sees all four values. `iterator_to_array` keeps keys by default, so the second 3 overwrites the first value. Pass `false` to keep all four values instead.

[Two parents can share one generator](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/generators/bug70965.phpt). Advancing the child changes what each parent sees through `current()` even while the parents are suspended. Copying the value into each parent produced 1, 2, 1, 2, 1, 2. Sharing the output cell gives PHP's 1, 2, 3, 4, 5, 5. The last 5 remains visible after the child finishes.

## Putting a function name in a string changes the call

```php
namespace A {
    $f = 'strlen';
    var_dump(strlen('abc'), $f('abc'), \strlen('abc'));
}
namespace A {
    function strlen($s) { return 99; }
}
```

PHP 8.5.7 prints **99, 3, 3**. The direct call finds `A\strlen` in a later block. The string names the global function, just like the explicit leading backslash. Imports belong to one block, but functions belong to the whole namespace. Kin initially compiled the first call as a built-in and printed 3 three times.

Kin checks 63 literal and 13 formatted [namespace programs](https://github.com/php/php-src/tree/php-8.5.7/Zend/tests/namespaces). The [resolver](namespaces.blood) handles declarations in one source file, including grouped imports. It does not load files or autoload classes. Conditional function declarations can still change the right answer at runtime.

Two of those tests need `SplObserver` and `SplSubject`. PHP calls `SplObserver::update(SplSubject $subject): void` a tentative return type. An implementation can widen the parameter to `object`, declare `int` as its return type and return 42. PHP prints a deprecation and the caller gets 42. Narrowing the parameter to `int` stops compilation, even with `#[ReturnTypeWillChange]`.

## Increment skips the setter

Give an `ArrayAccess` object a getter that returns the integer 2 and a setter that saves the new value. `++$box[1]` evaluates to **3**, but PHP prints a notice and the stored value stays **2**. `$box[1] += 1` also evaluates to **3** and the stored value becomes **3**.

The increment operates on whatever `offsetGet()` handed back. It never calls `offsetSet()`. Return a reference from [the getter](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/ArrayAccess/bug64417.phpt) and the increment sticks. Compound assignment calls both methods either way.

Kin checks [direct offsets](array_access.blood), including string, array and object keys, references, appends, `isset`, `empty`, `??` and `unset`. Nested overloaded offsets remain outside this slice. The literal runner excludes `bug69955`: PHP's first output byte is a newline missing from the expectation, even though Kin reproduces it.

## Deleting every item leaves half of them behind

```php
$a = new ArrayObject([1, 2, 3, 4]);
foreach ($a as $k => $v) { unset($a[$k]); }
var_dump($a->getArrayCopy());
```

PHP leaves **1 => 2 and 3 => 4**. Deleting the current item moves the iterator to the next live entry, then `foreach` advances it again. Kin initially emptied the container. The [upstream example](https://github.com/php/php-src/blob/php-8.5.7/ext/spl/tests/ArrayObject/array_015.phpt) also deletes the *next* key first, so a fix that blindly skips every other element fails.

`ArrayObject::getIterator()` keeps a live view. Swap in a new array with `exchangeArray()` and the iterator reads from the replacement at its existing position. Clone the `ArrayObject` instead and its storage separates, except for elements still held by reference.

## An alias changes which arguments PHP accepts

```php
$f = 'implode';
var_dump(join([1, 2], null));           // string(2) "12"
var_dump($f([1, 2], null));             // string(2) "12"
var_dump(implode([1, 2], array: null)); // string(2) "12"
var_dump(implode([1, 2], null));        // TypeError
```

[PHP 8.5.7's ordinary implementation](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/string.c#L1042-L1119) treats a null second argument like an omitted array. The direct two-argument shortcut checks for a string separator first. The difference even reaches stack traces: `join(1)` shows `join('1')` after coercion, while `implode(1)` shows the original integer. Kin converts a private argument list so the trace reflects the call without rewriting the caller's variables.

## A broken trim range still removes periods

`trim('.za.X.az.', 'z..a')` warns that ranges must increase, then returns `X`. PHP already accepted the `z`. When [the mask parser](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/string.c#L475-L515) rejects the range, it consumes just the first period. The second becomes a literal, and `a` joins the mask too. A parser that rejects the entire range or silently swaps the endpoints would give a different result. Kin checks both the returned bytes and the warning.

## Naming the second argument changes the first in a trace

Give `trim` an integer and an object whose `__toString()` throws. The trace for `trim(123, $x)` shows `trim(123, Object(X))`. Name the second argument `characters: $x` and the trace shows `trim('123', Object(X))`. The [two-argument shortcut](https://github.com/php/php-src/blob/php-8.5.7/ext/standard/string.c#L660-L678) converts into temporary storage, while the ordinary call replaces its own argument. Kin keeps the caller's values separate from the converted inputs and resumes after each method returns. A diagnostic from an earlier conversion must appear only once.

## One variable contributes two numbers to one string

```php
class Tick {
    function __toString() { global $n; ++$n; return 'X'; }
}
$n = 1;
echo implode('-', [&$n, new Tick, &$n]);
```

PHP 8.5.7 prints `1-X-2`. The first field has already become text when `Tick` increments the variable. The last field still refers to it. Kin holds the partial output across the method call, then reads the next cell. Converting all objects first would give `2-X-2`, while copying all values first would give `1-X-1`.

## PHP warns about a return value before the function runs

`#[NoDiscard] function f(int $n) { return $n; }` followed by `f([]);` produces a warning about the ignored result **before** the argument type error. The body never runs. A [throwing warning handler](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/attributes/nodiscard/throwing_error_handler_001.phpt) can stop a valid call too.

Even the attribute's own message gets checked on demand. Declare `#[NoDiscard([])] function g() { return 1; }`. Both `$x = g();` and `(void) g();` work. Only `g();` asks for the warning and throws a `TypeError` because the message is an array.

## A trait can lose every method and still warn

Give two deprecated traits the same two methods. Use `insteadof` to pick the first trait for both. PHP 8.5.7 [warns about both traits](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/attributes/deprecated/traits/insteadof_unused_warnings.phpt) when it declares the class, before anyone creates an object. A subclass that inherits those methods gets no fresh warning. Kin checks direct `use` declarations rather than searching the surviving methods.

## A constant can write its own deprecation message

`#[Deprecated(OLD)] const OLD = 'use NEW';` looks circular. Reading `OLD` once produces [one notice](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/attributes/deprecated/constants/deprecated_constant_as_message_001.phpt): PHP reads the value for the message without warning again. But if two constants supply each other's messages, reading `A` warns about `B` first, then `A`. Kin tracks which messages it is resolving rather than turning off all notices during a lookup.

## A single zero byte can name a class

PHP accepts `class_alias('A', "\0")`. Put the same byte in `$name` and `new $name` finds `A`. The [Zend test](https://github.com/php/php-src/blob/php-8.5.7/Zend/tests/class_alias/class_alias_008.phpt) uses an abstract class, so the exception proves which class PHP found. `new $name` fails because `A` is abstract, not because the alias is invalid. Kin keeps the runtime alias table separate from the parser's rules for identifiers.
