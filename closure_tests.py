"""Exercise escaped environments, receiver lifetimes and callable conversion."""

from itertools import product

from coercion_tests import diagnostics
from source_tests import compare_source, mismatch


def environments():
    cases = product(['', '&'], ['', '&'], [0, 7, -3], ['clone $f', '$f', '$f->bindTo(null)'])
    for n, (left, right, initial, duplicate) in enumerate(cases, 1):
        source = f'''<?php
            $x = {initial}; $y = 4;
            $f = function($i) use ({left}$x, {right}$y) {{ $x += $i; $y--; return [$x,$y]; }};
            $g = {duplicate}; $x = 12; $y = 13;
            var_dump($f(2),$g(-1),$f(4),$x,$y,$f==$g,$f===$g);'''.encode()
        if error := mismatch(f'environment {n}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{n} environment comparisons passed')


if __name__ == '__main__':
    environments()
    compare_source('nested arrow snapshots', b'''<?php
        $n=3; $f=fn($x)=>fn($y)=>$n+$x+$y; $n=99; $g=$f(4); unset($f); echo $g(5);''', b'12')
    compare_source('global lookup stays live in arrows', b'''<?php
        $x=1;$f=fn()=>[$x,$GLOBALS['x']];$x=9;var_dump($f());''')
    compare_source('static storage follows closure identity', b'''<?php
        $f=function(){static $n=0;return ++$n;};echo $f();$g=clone $f;$h=$f->bindTo(null);
        echo $g(),$h(),$f();class A{}echo $f->call(new A),$f();
        function x(){static $i=0;return ++$i;} $a=x(...);$b=x(...);echo x(),$a(),$b();''', b'122234123')
    compare_source('private capture cells are not properties', b'''<?php
        $n=3; $f=fn()=>$n; $a=(array)$f;var_dump($a[0]===$f);
        try{$f->n=new stdClass;}catch(Error $e){echo $e->getMessage();}echo $f();''')
    compare_source('escaping recursive function', b'''<?php
        function make():callable { $f=function($n) use (&$f) {if($n<2)return 1;return $n*$f($n-1);};return $f; }
        function run(callable $f){return $f(5);} echo run(make());''', b'120')
    compare_source('conversion identity and equality', b'''<?php
        function inc($x){return $x+1;} function factory(){return fn($x)=>$x+1;}
        $a=inc(...); $b=inc(...); $c=factory();
        var_dump($a==$b,$a===$b,$a(...)===$a,Closure::fromCallable($a)===$a,
            $c==factory(),$c==clone $c,$c(...)===$c);''')
    compare_source('private method retains receiver', b'''<?php
        class A {private function f(){echo 3;} function get(){return $this->f(...);} function __destruct(){echo 4;}}
        $a=new A; $f=$a->get(); unset($a); echo 2; $f(); unset($f); echo 5;''', b'2345')
    compare_source('late static method and invokable', b'''<?php
        class A {static function who(){return static::class;} function __invoke($n){return $n+1;}}
        class B extends A {} $x=new B; $y=$x(...); $z=B::who(...);
        var_dump($y(4),$z(),is_callable($x),is_callable([$x,'missing']),call_user_func([$x,'who']));''')
    compare_source('reference argument and returned alias', b'''<?php
        function bump(&$n){$n++;} $inc=bump(...); $x=2; $inc($x);
        $f=function &() use (&$x){return $x;}; $alias=&$f(); $alias++; echo $x;''', b'4')
    compare_source('rebind private scope and shared state', b'''<?php
        class A {function __construct(private $n){}}
        $x=1; $f=function($i)use(&$x){$x++;return $this->n+$i+$x;};
        $a=new A(10);$b=new A(100);$g=$f->bindTo($a,A::class);$h=Closure::bind($g,$b,$b);
        var_dump($g(3),$g->call($b,4),$g(5),$h(6),$x);''')
    diagnostics('static closure rejects receiver', b'''<?php
        class A {} $a=new A; $f=static fn()=>1;var_dump($f->bindTo($a),$f->call($a));''')
    compare_source('array callable and captured __invoke', b'''<?php
        $n=10; $f=fn($x)=>$n+$x; $g=[$f,'__invoke']; $h=Closure::fromCallable($g);
        var_dump($g(4),$h(3),$f->__invoke(2),call_user_func($g,1));''')
    compare_source('builtins and magic fallback', b'''<?php
        class A {function __call($name,$args){return [$name,$args];}}
        $a=new A; $m=$a->Missing(...); $s=strlen(...); $t='strtoupper';
        var_dump($m(1,2),$s(hex2bin('ff00')),$t('aB'),count(...)([1,2,3]));''')
    compare_source('captured handlers outlive variables', b'''<?php
        $n=1;$f=function($level,$msg)use(&$n){$n++;echo $msg;};set_error_handler($f);
        var_dump(get_error_handler()===$f); unset($f); trigger_error('x'); restore_error_handler();
        register_shutdown_function(function()use(&$n){echo $n;});$n++;''')
    compare_source('exception across closure boundary', b'''<?php
        $f=fn($x)=>throw new Exception($x);try{$f('oops');}catch(Exception $e){echo $e->getMessage(),$e->getTraceAsString();}''')
