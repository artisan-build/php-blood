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


if __name__ == '__main__':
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
