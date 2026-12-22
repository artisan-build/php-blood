"""Exercise real receiver dispatch separately from class declaration parsing."""

from itertools import product

from coercion_tests import diagnostics
from source_tests import compare_source, mismatch


def dispatch():
    cases = product(['A', 'B', 'C'], ['public', 'protected', 'private'],
                    [False, True], [False, True], ['1', "'7'", '-2'])
    for count, (child, access, override, ctor, value) in enumerate(cases, 1):
        method = 'public function step() {return $this->n+10;}' if override else ''
        init = 'function __construct($x) {parent::__construct($x+2);}' if ctor else ''
        source = f'''<?php
            class A {{
                function __construct(protected int $n) {{}}
                {access} function step() {{return $this->n+1;}}
                function run() {{return $this->step();}}
            }}
            class B extends A {{ {method} {init} }}
            class C extends B {{ public function step() {{return $this->n+100;}} }}
            function check(A $a): A {{var_dump($a->RUN()); return $a;}}
            $x=new {child}({value}); var_dump(check($x)===$x, $x, $x instanceof B);'''.encode()
        if error := mismatch(f'dispatch-{count}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{count} dispatch comparisons passed')


def composition():
    cases = product(['interface', 'abstract class', 'trait'], ['public', 'protected', 'private'],
                    ['', 'static'], ['', 'static'], ['int', 'string'])
    for count, (kind, access, required, actual, hint) in enumerate(cases, 1):
        abstract = '' if kind == 'interface' else 'abstract'
        base = {'interface': 'implements I', 'abstract class': 'extends I', 'trait': ''}[kind]
        use = 'use I;' if kind == 'trait' else ''
        source = f'''<?php
            {kind} I {{ {abstract} public {required} function f(int $x): int; }}
            class C {base} {{ {use}
                {access} {actual} function f({hint} $x): int {{return 42;}}
            }}
            echo 'ok';'''.encode()
        valid = (kind == 'trait' or access == 'public') and required == actual and hint == 'int'
        diagnostics(f'{kind} contract {count}', source, 0 if valid else 255)
    print(f'{count} composition comparisons passed')

    compare_source('interface diamond, abstract base and clone', b'''<?php
        interface Root { const N=7; function work(int $x): int; }
        interface Left extends Root {} interface Right extends Root {}
        interface Both extends Left, Right {} interface Other {}
        abstract class Base implements Both, Other { abstract protected function value(): int;
            function work($x): int {return $this->value()+$x;} }
        final class Child extends Base {protected function value(): int {return self::N;}}
        function go(Root $a): Right {return clone $a;}
        $c=go(new Child); var_dump($c->work(3), $c instanceof left, $c instanceof Other,
            $c instanceof Root, get_parent_class($c), interface_exists('ROOT'), class_exists('Root'));''')
    compare_source('trait alias keeps lexical names', b'''<?php
        trait T { function f(){var_dump(__TRAIT__,__CLASS__,__METHOD__,__FUNCTION__,static::class);} }
        class A {use T {f as other;}} class B extends A {} (new B)->other();''')
    compare_source('public trait requirement with private implementation', b'''<?php
        trait T {abstract public function f(); function call(){return $this->f();}}
        class C {use T; private function f(){return 42;}} var_dump((new C)->call());''')
    compare_source('trait precedence and separate property slots', b'''<?php
        trait T {private int $n=2; function f(){return ++$this->n;}}
        trait U {function f(){return 11;}} trait V {use U;}
        class A {function f(){return 3;}}
        class B extends A {use T,V {T::f insteadof V; V::f as other;}}
        class C extends A {use T {f as original;} function f(){return 9;}}
        $b=new B; $c=new C; var_dump($b->f(),$b->f(),$b->other(),$c->f(),$c->original(),$b instanceof T);''')
    compare_source('contravariant argument and covariant return', b'''<?php
        interface Animal {} class Cat implements Animal {}
        interface I {function take(Cat $x): Animal;}
        class C implements I {function take(Animal $x): Cat {return $x;}}
        $c=new C; var_dump($c->take(new Cat));''')
    for name, body in {
        'interface instance': 'interface I{} new I;',
        'trait instance': 'trait T{} new T;',
        'abstract instance': 'abstract class A{} new A;',
        'abstract call': 'abstract class A{abstract static function f();} A::f();',
        'final parent': 'final class A{} class B extends A{}',
        'unresolved interface': 'class A implements Missing{}',
        'unresolved trait': 'class A{use Missing;}',
        'wrong kind': 'class A{} class B implements A{}',
        'two requirements': 'interface I{function f();function g();} class C implements I{}',
        'missing inherited method': 'abstract class A{abstract function f();} class B extends A{}',
        'missing trait method': 'trait T{abstract function f();} class C{use T;}',
        'missing alias': 'trait T{} class C{use T{f as g;}}',
        'optional to required': 'interface I{function f(int $x=3);} class C implements I{function f(int $x){}}',
        'method collision': 'trait T{function f(){}} trait U{function f(){}} class C{use T,U;}',
        'property collision': 'trait T{public $x=2;} class C{use T;public $x=3;}',
        'alias ambiguity': 'trait T{function f(){}} trait U{function f(){}} class C{use T,U{f as g;}}',
    }.items():
        diagnostics(name, ('<?php\n' + body).encode(), 255)


if __name__ == '__main__':
    composition()
    dispatch()
    compare_source('inherited static factories and constants', b'''<?php
        class A { const X=2; static function make(): static {return new static;}
            public static function val(){return [static::X,self::X,__CLASS__,__METHOD__,__FUNCTION__];} }
        class B extends A {const X=3;}
        var_dump(B::make(), B::val());''')
    compare_source('private slots and lexical scope', b'''<?php
        class A {private $x=1; function a(){return $this->x;}}
        class B extends A {private $x=2; protected $z; function b(){return $this->x;}}
        $b=new B; var_dump($b->a(), $b->b(), $b, (array)$b); print_r($b);''')
    compare_source('copy, clone, references and nested handles', b'''<?php
        class Box {public $n=2, $obj, $link; public array $a=[]; function __clone(){ $this->n++; }}
        $x=new Box; $x->obj=new stdClass; $x->obj->n=1; $x->a[]=2; $i=7; $x->link=&$i;
        $y=$x; $z=clone $x; $z->obj->n++; $z->link++; $z->a[0]=8;
        var_dump($x===$y, $x===$z, $x==$z, $i, $x, $z);''')
    compare_source('class names and chained calls', b'''<?php
        class A { function add(): self {$this->n++; return $this;} public $n=0;
            function names(){return [self::class,static::class,get_class($this),get_parent_class($this)];} }
        class B extends A {function names(){return [parent::class, parent::names()];}}
        $b=new b; var_dump($b->add()->add()->n, $b->names(), $b instanceof a, is_object($b));''')
    compare_source('uninitialized slots and handle reuse', b'''<?php
        class A {public int $n; public $a=2;} $a=new A; $b=clone $a;
        var_dump($a==$b, $b===$a); $b->n=7; var_dump($a<=>$b,$b<=>$a);
        var_dump([$a]); var_dump($a<=>$b,$b<=>$a);
        unset($a->a); $a->a=5; unset($b); $c=new A; var_dump(spl_object_id($c),$a);''')
    diagnostics('dynamic properties and numeric conversion', b'''<?php
        class A {} $a=new A; $a->x=1; var_dump($a->y, (int)$a, (float)$a, $a==1, $a<=>2);''')
    for name, body in {
        'private constructor': 'class A{private function __construct(){}} new A;',
        'protected static call': 'class A{protected function f(){}} A::f();',
        'non-static method': 'class A{public function f(){}} A::f();',
        'protected property': 'class A{protected $x;} class B extends A{} $a=new B;echo $a->x;',
        'private method': 'class A{private function f(){}} class B extends A{function b(){ $this->f(); }} (new B)->b();',
        'uninitialized read': 'class A{public int $x;} $a=new A;var_dump($a->x);',
        'method type error': 'class A{function f(int $i){}} (new A)->f(new stdClass);',
        'property type error': 'class A{public int $x;} $a=new A; $a->x=[];',
        'undefined method': 'class A{} (new A)->missing();',
        'missing class': 'new Absent;',
    }.items():
        diagnostics(name, ('<?php\n' + body).encode(), 255)
