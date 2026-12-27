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
    compare_source('a namespace fallback adds a weak callback frame to a strict call', br'''<?php
        declare(strict_types=1); namespace N;
        function f(string $arg){debug_print_backtrace();}
        call_user_func('N\f',false);
        try{\call_user_func('N\f',false);}catch(\TypeError $e){echo $e->getMessage();}
        try{call_user_func('strlen',[]);}catch(\TypeError $e){echo $e->getTraceAsString();}''')
    compare_source('a borrowed receiver changes the reason closure creation failed', b'''<?php
        class C {private function f(){}}
        class D extends C {function test(){try{Closure::fromCallable('C::f');}
            catch(TypeError $e){echo $e->getMessage(),$e->getTraceAsString();}}}
        (new D)->test();try{Closure::fromCallable('C::f');}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('native date closures retain their original receiver after call', b'''<?php
        $a=new DateTimeImmutable('@12'); $b=new DateTimeImmutable('@34');
        $f=$a->format(...); unset($a);
        var_dump($f->call($b, 'U'), $f('U'), array_map($f, ['U','s']));''')
    diagnostics('native date failures keep the intermediate closure frame', b'''<?php
        $f=(new DateTime('@12'))->setTimestamp(...);
        $f->call(new DateTime('@34'), []);''', 255)
    diagnostics('callable types use the receiving method scope and receiver', b'''<?php
        function plain(callable $v) {echo 'plain';}
        class C {
            private function secret() {}
            function take(callable $v) {
                try {plain($v);} catch (TypeError $e) {echo $e->getMessage();}
            }
            function give(): callable {return 'self::secret';}
            function either(string|callable $s) {echo $s;}
        }
        $c = new C;
        $f = $c->take(...);
        $f($c->give());
        $c->either('self::secret');
        register_shutdown_function($f, 'C::secret');''')
    diagnostics('the last required parameter cancels defaults but not implicit nullability', b'''<?php
        function f($a = new stdClass,
            int $b = null, $c, &$d, $e = 3) {}
        foreach ((new ReflectionFunction('f'))->getParameters() as $p) {
            var_dump($p->isOptional(), $p->allowsNull(), $p->isDefaultValueAvailable());
        }
        $x = 1;
        try { f(c: 2, d: $x); } catch (Error $e) { echo $e->getMessage(); }''')
    diagnostics('allocation failures can precede constructor argument evaluation', b'''<?php
        foreach (['Closure','Generator','FiberError','Throwable','ReflectionType'] as $name) {
            try {new $name(print 'arg');} catch (Error $e) {echo $e->getMessage(),$e->getTraceAsString();}
        }
        $r=new ReflectionClass(FiberError::class);
        foreach ([[5=>1,7=>2],['a'=>1]] as $args) {
            try {$r->newInstanceArgs($args);} catch (Error $e) {echo $e->getMessage();var_dump($e->getTrace());}
        }''')
    diagnostics('private invocation handler and explicit method differ', b'''<?php
        class Base {private function __invoke($x){return [static::class,$x];}}
        class Child extends Base {}
        $c=new Child;
        var_dump(is_callable($c),is_callable([$c,'__invoke']),$c(x:2),($c(...))(3));
        try {$c->__invoke(4);} catch(Error $e){echo $e->getMessage();}''')
    diagnostics('silencing a fiber switch does not silence the other stack', b'''<?php
        function pauseQuietly(){trigger_error('hidden');Fiber::suspend();trigger_error('still hidden');}
        $f=new Fiber(function(){trigger_error('inside');@pauseQuietly();trigger_error('back');});
        @$f->start();trigger_error('outside');@$f->resume();''')
    compare_source('nested fiber leaves its caller running', b'''<?php
        $f=new Fiber(function(){
            $parent=Fiber::getCurrent();
            $child=new Fiber(function()use($parent){
                var_dump($parent->isRunning(),$parent->isSuspended(),Fiber::getCurrent()===$parent);
                Fiber::suspend(3);
            });
            var_dump($child->start(),$child->isSuspended(),$child->resume());
        });
        var_dump($f->start(),$f->isTerminated());''')
    compare_source('Fiber signatures agree with named suspension and resumption', b'''<?php
        $class=new ReflectionClass(Fiber::class);
        foreach($class->getMethods() as $m) { echo $m; var_dump($m->isStatic()); }
        $f=new Fiber(callback:fn()=>Fiber::suspend(value:8));
        var_dump($f->start(),$f->resume(...['value'=>4]),$f->getReturn());
        try{$f->resume(value:5);}catch(FiberError $e){var_dump($e->getTrace());}''')
    compare_source('fiber start preserves named keys while callback arguments use declaration order', b'''<?php
        $f=new Fiber(function($a=1,$b=2,...$rest){
            var_dump(debug_backtrace(0)); Fiber::suspend(); return [func_get_args(),$rest];
        });
        $f->start(...['b'=>8,'z'=>3]); $f->resume(); var_dump($f->getReturn());
        foreach([['b'=>3],['unknown'=>1]] as $args){
            $f=new Fiber(function($a,$b){});
            try{$f->start(...$args);}catch(Throwable $e){echo $e->getTraceAsString();}
            var_dump($f->isStarted(),$f->isTerminated());
        }''')
    compare_source('resuming at another depth restores handlers and extra arguments', b'''<?php
        function pauseHere(){try{Fiber::suspend();}catch(Exception $e){echo $e->getMessage();}}
        function inject($f){$f->throw(new Exception('injected'));}
        $f=new Fiber(function(int $n){pauseHere();return func_get_args();});
        $f->start('2',4,9);inject($f);var_dump($f->getReturn());''')
    diagnostics('an exception in a resumed fiber names its latest caller', b'''<?php
        $f=new Fiber(function($x){Fiber::suspend();throw new Exception($x);});
        $f->start('first');$f->resume(7);''', status=255)
    environments()
    compare_source('a first-class weak factory reuses wrappers without keeping objects alive', b'''<?php
        $factory = WeakReference::create(...); $a = new stdClass; $b = new stdClass;
        $refs = array_map($factory, [$a,$b,$a]);
        var_dump($factory(object:$a) === $refs[0], $refs[0] === $refs[2], $refs[1]->get() === $b);
        unset($a,$b); var_dump($refs[0]->get(), $refs[1]->get());''')
    compare_source('weak factory errors keep the array_map frame', b'''<?php
        try { array_map(WeakReference::create(...), [new stdClass, 4]); }
        catch (TypeError $e) { echo $e->getMessage(), $e->getTraceAsString(); }''')
    compare_source('a method attribute keeps the declaring scope but releases its receiver', b'''<?php
        class A {private const K=4; #[Tag(self::K)] public function f(){}}
        class B extends A {} $obj=new B;$w=WeakReference::create($obj);
        $attr=(new ReflectionFunction($obj->f(...)))->getAttributes()[0];unset($obj);
        var_dump($w->get(),$attr->getTarget(),$attr->getArguments());''')
    compare_source('computed methods allocate a handle only for an explicit callable', b'''<?php
        function f($x){} $p=new ReflectionParameter('f',0);$n='getDeclaringFunction';
        var_dump($p->$n());$n='GETname';$g=$p->$n(...);unset($p);
        var_dump($g,$g(),(new ReflectionFunction($g))->getExtensionName());''')
    compare_source('reflector method lookup agrees with callback validation', b'''<?php
        $p=new ReflectionParameter(fn($x)=>$x,0);
        foreach(['getName','ISOPTIONAL','missing'] as $n){
            var_dump(method_exists($p,$n),is_callable([$p,$n]));
            try{var_dump($p->$n());}catch(Error $e){echo $e->getMessage();}
        }''')
    compare_source('invoke metadata outlives its closure and dispatches to a new receiver', b'''<?php
        $f=static function(int $x=5){};$w=WeakReference::create($f);
        $r=new ReflectionMethod($f,'__invoke');$p=$r->getParameters()[0];unset($f,$r);
        $r=$p->getDeclaringFunction();$i=6;$g=fn($y)=>$i+$y;
        var_dump($w->get(),$r->isInternal(),$r->isStatic(),$p->isOptional(),$p->isDefaultValueAvailable());
        var_dump($r->getClosure($g)===$g,$r->invoke($g,4),$r->invokeArgs($g,['x'=>3]));
        try{$r->invokeArgs($g,['y'=>4]);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('a private method callable adds public visibility to its declaring reflector', b'''<?php
        class A {private function f(int $x){} function make(){return $this->f(...);}}
        class B extends A {} $f=(new B)->make();$w=WeakReference::create($f);
        $p=new ReflectionParameter($f,0);unset($f);$r=$p->getDeclaringFunction();unset($p);
        var_dump($r->class,$r->name,$r->isPublic(),$r->isPrivate(),$r->getModifiers(),
            $r->getClosureCalledClass()->name,$w->get()!==null);
        unset($r);var_dump($w->get());''')
    compare_source('declaring function retains the original closure and its captures', b'''<?php
        $n=3;$f=function($x)use(&$n){return $n+=$x;};
        $p=(new ReflectionFunction($f))->getParameters()[0];$r=$p->getDeclaringFunction();
        unset($p);var_dump($r->getClosure()===$f,$r->invoke(4),$n);''')
    compare_source('magic callable syntax changes the signature and named arguments', b'''<?php
        class A {static function __callStatic($name,$args){var_dump($args);}}
        foreach([A::missing(...),Closure::fromCallable('A::missing')] as $f){
            $r=new ReflectionFunction($f);
            var_dump($f,$r->isVariadic(),$r->getNumberOfParameters(),$r->isInternal());
            $f(1,2);try{$f(key:3);}catch(Error $e){echo $e->getMessage();}
        }''')
    compare_source('legacy parameter checks separate classes from builtin types', b'''<?php
        class A {} class B {}
        function f(A|array $a,A|B|array $b,int|array $c,A|callable $d,iterable $e,Traversable|array $f){}
        foreach((new ReflectionFunction('f'))->getParameters() as $p){
            var_dump(@$p->isArray(),@$p->isCallable(),@$p->getClass()?->name);
        }''')
    compare_source('reflection names constants before lookup or fallback', br'''<?php
        namespace Lib {CONST MiXeD=4;}
        namespace N {use CoNsT Lib\MiXeD;
            class A {Const Key=2; function f($a=MiXeD,$b=self::Key,$c=Missing,$d=self::{'Key'}){}}
            foreach((new \ReflectionMethod(A::class,'f'))->getParameters() as $p){
                var_dump($p->getDefaultValueConstantName());
                if($p->name!='c'){var_dump($p->getDefaultValue());}
            }
        }''')
    compare_source('parameter names differ from offsets and function names ignore case', b'''<?php
        function demo(&$x,...$rest){} class A {private function f($arg){}}
        $p=new ReflectionParameter('DEMO',0);var_dump($p->name,$p->isPassedByReference());
        foreach(['0','X','rest',-1] as $key){try{$p->__construct('demo',$key);}
            catch(Throwable $e){echo $e->getMessage();}var_dump($p->name);}
        $p->__construct([new A,'F'],'arg');var_dump($p->getDeclaringClass()->name,$p->getPosition());''')
    compare_source('each reflected parameter keeps the closure alive', b'''<?php
        $f=function(?int &$x=null,...$rest){};$weak=WeakReference::create($f);
        $params=(new ReflectionFunction($f))->getParameters();unset($f);
        var_dump($weak->get()!==null,$params[0]->getType()->getName(),
            $params[0]->allowsNull(),$params[0]->getDefaultValue(),$params[0]->canBePassedByValue());
        unset($params[0]);var_dump($weak->get()!==null,$params[1]->isOptional(),
            $params[1]->isDefaultValueAvailable());unset($params);var_dump($weak->get()===null);''')
    compare_source('method parameter defaults use the declaring class', b'''<?php
        class A {const K=3; function f(array $a=[self::K]){}}
        class B extends A {const K=5;}
        $p=(new ReflectionMethod(B::class,'f'))->getParameters()[0];
        $a=$p->getDefaultValue();$a[]=4;var_dump($p->getDefaultValue(),$p->getDeclaringClass()->name);''')
    compare_source('bound functions and builtins disagree about the receiver', b'''<?php
        class A {} function f() {} $a=new A;
        foreach ([f(...),strlen(...)] as $fn) {
            $r=new ReflectionFunction($fn->bindTo($a));
            var_dump($r->getClosureThis(),$r->getClosureScopeClass()?->name,
                $r->getClosureCalledClass()?->name);
        }''')
    compare_source('invokeArgs reorders names and forwards explicit references', b'''<?php
        function f(&$x,$y=1,...$extra){$x+=$y;return [$extra,func_get_args()];}
        $r=new ReflectionFunction('f');$a=3;$args=['y'=>4,'x'=>&$a,'z'=>8];
        var_dump($r->invokeArgs($args),$a,$args);
        try{$r->invokeArgs(['x'=>&$a,5]);}catch(Error $e){var_dump($e->getMessage(),$e->getTrace());}''')
    compare_source('inherited static method binds different classes on invoke and getClosure', b'''<?php
        class A {static function f(){return static::class;}} class B extends A {}
        $r=new ReflectionMethod(B::class,'f');$f=$r->getClosure();var_dump($r->invoke(null),$f());''',
        b'string(1) "B"\nstring(1) "A"\n')
    compare_source('reflection preserves the outer argument and weakly converts the inner one', b'''<?php
        declare(strict_types=1);$x=2;
        $r=new ReflectionFunction(function(int $i)use(&$x){$x+=$i;return debug_backtrace();});
        var_dump($r->invoke('3'),$x);''')
    compare_source('missing receiver fails before evaluating a property assignment', b'''<?php
        function rhs(){echo 'rhs';return 1;}
        try{$this->x=rhs();}catch(Error $e){echo $e->getMessage();}
        var_dump(isset($this),empty($this));''')
    compare_source('multiline arrow return errors point at the expression end', b'''<?php
        $f=fn():int=>
            [];
        $r=new ReflectionFunction($f);var_dump($r->getStartLine(),$r->getEndLine());
        try{$f();}catch(TypeError $e){var_dump($e->getLine(),$e->getMessage());}''')
    compare_source('reflection skips trailing generator and parameter metadata', b'''<?php
        function demo(
            #[SensitiveParameter] $v
        ) {yield $v;
        }
        foreach(['demo','STRLEN','array_map','iterator_count'] as $name){
            $r=new ReflectionFunction($name);var_dump($r->getExtensionName(),$r->getEndLine());}''')
    compare_source('reflected statics expose live aliases only while shared', b'''<?php
        function init(){echo "init";return 3;}
        function demo(){static $s=init();$r=new ReflectionFunction('demo');
            $a=$r->getStaticVariables();$a['s']=9;var_dump($s);}
        $r=new ReflectionFunction(demo(...));var_dump($r->getStaticVariables());demo();
        $a=$r->getStaticVariables();$a['s']=11;var_dump($r->getStaticVariables());''')
    compare_source('a reference into a returned array reaches the original cell', b'''<?php
        function wrap(&$x){return [&$x];}$x=5;$a=&wrap($x)[0];$a=7;var_dump($x);''')
    compare_source('nested reference arguments distinguish a live result from a copy', br'''<?php
        function &live(){global $data;return $data;}
        function change(&$n){$n++;}
        $data=[['n'=>1]];$f=change(...);
        change(live()[0]['n']);$f(n:live()[0]['n']);$f(array_values($data)[0]['n']);
        echo $data[0]['n'];''', b'3')
    compare_source('reflection exposes the sole surviving reference and copies value captures', b'''<?php
        $x=2;$y=3;$f=function()use(&$x,$y){return [$x,$y];};unset($x,$y);var_dump($f);
        $r=new ReflectionFunction($f);$vars=$r->getClosureUsedVariables();$vars['x']=9;$vars['y']=8;
        var_dump($f(),$r->getClosure()===$f);''')
    compare_source('a reflector retains its closure until released or collected', b'''<?php
        $f=fn()=>1;$w=WeakReference::create($f);$r=new ReflectionFunction($f);unset($f);
        var_dump($w->get()===$r->getClosure());unset($r);var_dump($w->get());
        $f=function()use(&$r){};$r=new ReflectionFunction($f);$w=WeakReference::create($f);
        unset($r,$f);var_dump(gc_collect_cycles(),$w->get());''')
    compare_source('named functions create fresh closures and expose their signatures', b'''<?php
        function Demo(int $x,$y=1,...$z):?int{return $x;}$r=new ReflectionFunction('demo');
        var_dump($r->getClosure()===$r->getClosure(),$r->name,$r->getNumberOfRequiredParameters(),
            $r->getNumberOfParameters(),(string)$r->getReturnType());''')
    locals_php = ''.join(f'$x{i}={i};' for i in range(51))
    compare_source('full local frame keeps receiver, closure and dynamic variables separate',
                   ('''<?php class A {public $v=99;function run(){return function(){''' + locals_php + '''
                       $name='extra';$$name=83;
                       var_dump($this->v,$x25,$x26,$x27,$x28,$x50,$$name,Closure::getCurrent() instanceof Closure);
                   };}} $f=(new A)->run();$f();''').encode())
    compare_source('class defaults share closures, parameter defaults do not', b'''<?php
        class A {const X=static function(){}; public $f=static function(){static $i=0;echo ++$i;};}
        function make($x=static function(){}){return $x;}
        $a=new A;$b=new A;($a->f)();($b->f)();
        var_dump(A::X===A::X,$a->f===$b->f,make()===make());''', b'12bool(true)\nbool(true)\nbool(false)\n')
    compare_source('callable identity follows the declaration site', b'''<?php
        class A {const X=strlen(...); public $f=strlen(...); public $g=strlen(...);}
        function make($x=strlen(...)){return $x;}
        $a=new A;$b=new A;
        var_dump(A::X===A::X,$a->f===$b->f,$a->f===$a->g,make()===make());''',
        b'bool(true)\nbool(true)\nbool(false)\nbool(false)\n')
    diagnostics('static arrow is not a constant closure', b'<?php echo 1;const X=static fn()=>1;', 255)
    compare_source('syntax checks preserve spelling and invalid callback names', br'''<?php
        class A {private function hidden(){} static function s(){}}
        foreach(['',"bad\0name",[new A,'hidden'],[1=>'S',0=>'a'],["\xff","x\0"],
                 [false,'f'],new stdClass,42,null] as $v){
            foreach([false,true] as $flag) var_dump(is_callable($v,$flag,$n),$n);
        }''')
    compare_source('callback probes write the name after a throwing loader and skip syntax-only loads', b'''<?php
        $name = 'before';
        spl_autoload_register(function($class) use (&$name) {
            echo $class, $name;
            if ($class === 'Broken') { throw new Exception('failed'); }
            if ($class === 'Worker') { class Worker { static function run($v) { return $v + 1; } } }
        });
        var_dump(is_callable('Absent::run', true));
        try { is_callable(['Broken','run'], false, $name); } catch (Exception $e) { echo $name; }
        var_dump(array_map(['Worker','run'], [2,5]), is_callable('Worker::run'));
    ''')
    compare_source('callback lookup uses the declaring scope and current receiver', b'''<?php
        class A {function f(){echo get_class($this);} function run(){
            foreach(['A::f',['B','f']] as $v){if(is_callable(value:$v,callable_name:$n))call_user_func($n);else echo 'no';}
        }} class B extends A{} (new B)->run();''', b'Bno')
    diagnostics('syntax flag type', b'<?php declare(strict_types=1);is_callable("strlen",1,$name);', 255)
    for call in ['$f("2")', '$f->__INVOKE("2")', '[$f,"__invoke"]("2")',
                 'call_user_func([$f,"__invoke"],"2")', 'call_user_func_array([$f,"__invoke"],["2"])']:
        diagnostics('strict call through '+call, ('''<?php declare(strict_types=1);
            $f=function(int $x){$x++;var_dump(debug_backtrace(0));};
            try {'''+call+''';} catch (TypeError $e) {echo $e->getMessage();}''').encode())
    diagnostics('invoke masks both frames and respects trace limits', b'''<?php
        $f=function(#[SensitiveParameter] $v){var_dump(debug_backtrace(0,1),debug_backtrace(0));};
        $f->__invoke('private');''')
    diagnostics('explicit invoke type error', b'<?php $f=fn(int $i)=>$i;$f->__invoke([]);', 255)
    for capture in ['$this', '&$_GET', '$x,\n&$x', '$y,\n$x', '$x,\n$x']:
        diagnostics('invalid capture '+capture, f'<?php\n$f=function(\n$x\n) use (\n{capture}\n){{}};'.encode(), 255)
    diagnostics('undefined capture reports the variable line', b'''<?php
        $f=function() use (
            $missing,
            &$created
        ){};''')
    for expr in ['isset($this)', '$this', 'fn()=>$this', 'function(){return $this;}']:
        diagnostics('unbind '+expr, ('''<?php class A {function f(){return function(){return '''+expr+''';};}}
            $f=(new A)->f(); var_dump($f->bindTo(null)===null);''').encode())
    diagnostics('scope lookup and case-sensitive static sentinel', br'''<?php
        class A{} class_alias('A','OtherName'); $f=fn()=>self::class;
        foreach(['othername','\a','Static','exception',123,false] as $scope){
            $g=$f->bindTo(null,$scope);if($g)echo $g();
        }''')
    compare_source('resolve types each time a closure is bound', b'''<?php
        class A{} class B extends A{} class C extends B{}
        $f=function(parent $x):self {return $this;};
        var_dump($f->call(new B,new A),$f->call(new C,new B));
        $g=fn():self|int=>3; var_dump($g());''')
    for body in ['$f=fn():self=>1; $f();', '$f=fn():self=>new stdClass; $f();',
                 '$f=fn():static=>new stdClass; $f();', '$f=fn(parent $x)=>1; $f(new stdClass);',
                 'class A{} $f=function():parent{return $this;}; $f->call(new A);',
                 'class A{} $f=fn(self $x):self=>$x; $f->call(new A,new stdClass);',
                 'class A{} $f=fn():self=>1; $f->bindTo(null,A::class)();',
                 'function f(){function g():self{}}']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    compare_source('find rereads a referenced value after the predicate', b'''<?php
        $v=1;$a=[&$v,2];$found=array_find($a,function($x)use(&$v){echo $x;$v=9;return $x===1;});
        $v=4;echo $found,$a[0];''', b'194')
    compare_source('filter retains references, holes and string keys', b'''<?php
        $v=2;$a=['x'=>&$v,5=>1,6=>0,7=>'0',8=>3];unset($a[5]);
        $b=array_filter($a);$b['x']=7;var_dump($a,$v,$b,array_filter($a,fn($k)=>$k===6,ARRAY_FILTER_USE_KEY),
            array_filter($a,fn($v,$k)=>$v&&$k!==8,ARRAY_FILTER_USE_BOTH));''')
    compare_source('sort callback order across the partition boundary', b'''<?php
        $a=[8,5,7,5,1,4,2,9,3,4,0,2,6,8,5,3,7];$copy=$a;
        uasort($a,function($x,$y){echo $x,':',$y,';';return $x<=>$y;});var_dump($a,$copy);''')
    compare_source('a throwing comparator still replaces the input', b'''<?php
        $a=[7=>3,2=>1,0=>2];$copy=$a;
        try{usort($a,function($x,$y){static $n=0;if(++$n==3)throw new Exception;return $x<=>$y;});}
        catch(Exception $e){var_dump($a,$copy);}''')
    compare_source('SPL unlocks after both native and PHP comparator failures', b'''<?php
        $x=new ArrayIterator([3,1,2]);
        try{$x->uasort('strlen');}catch(Throwable $e){echo $e->getMessage();}
        $x[1]=4;
        try{$x->uksort(function($a,$b)use($x){$x[]=9;return 0;});}
        catch(Error $e){echo $e->getMessage();}
        $x[]=5;var_dump($x);''')
    compare_source('ordinary methods named uasort still dispatch normally', b'''<?php
        class Custom {function uasort($x){return $x+1;}}
        class Child extends ArrayObject {function uasort(callable $callback): true {echo 'child';return true;}}
        var_dump((new Custom)->uasort(2),(new Child)->uasort('strcmp'));''')
    diagnostics('false repeats the comparison with swapped keys', b'''<?php
        $a=[2=>'a',4=>'b',1=>'c'];
        uksort($a,function($x,$y){echo $x,$y;return $x>$y;});var_dump($a);''')
    compare_source('named inputs and omitted callback', b'''<?php
        var_dump(array_map(array:[1,2],callback:fn($v)=>2*$v),array_filter([0,1],mode:2),
            array_reduce(initial:10,array:[1,2],callback:fn($sum,$v)=>$sum-$v));''')
    for op in ['array_find','array_find_key','array_all','array_any']:
        compare_source(op+' stops at the decisive key', ('''<?php
            function f($v,$k){echo $k;return $v;}
            foreach([[],['x'=>0,3=>1,'y'=>0],[1,1,0,1],[0,0]] as $a)var_dump('''+op+'''($a,'f'));''').encode())
    compare_source('reduction carries arrays and skips empty inputs', b'''<?php
        $f=fn($a,$x)=>[...$a,$x];var_dump(array_reduce([], $f),array_reduce([], $f, 2),
            array_reduce([1,2],$f,[0]));''')
    for body in ['array_any([],null);','array_filter(1);','array_reduce(array:[],initial:2);',
                 'array_filter([],null,[]);','array_all([]);','array_find_key([1],"strlen");',
                 'function f($x){throw new Exception("stop");}array_filter([1],"f");']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    compare_source('one input keeps keys, two zip by position and pad with null', b'''<?php
        $a=['x'=>2,5=>3,7=>4];unset($a[5]);$b=[7=>9,'x'=>8,6];
        var_dump(array_map(null,$a),array_map(fn($n)=>2*$n,$a),array_map(null,$a,$b),
            array_map(fn($x,$y)=>[$x,$y],$a,$b),array_map(null,[],[]));''')
    compare_source('map calls weakly even when the caller is strict', b'''<?php declare(strict_types=1);
        function f(int $x){return $x+1;}
        try{f('7');}catch(TypeError $e){echo 'strict';}
        echo array_map('f',['7'])[0],array_map('strlen',[12])[0];''', b'strict82')
    compare_source('nested map and generator callbacks', b'''<?php
        function g($n){yield $n;}
        $offset=3;$a=array_map(fn($row)=>array_map(fn($x)=>$x+$offset,$row),[[1,2],[3]]);
        foreach(array_map('g',$a) as $g)var_dump($g->current());''')
    diagnostics('map reference warnings depend on the input cell', b'''<?php
        function f(&$n){return ++$n;} $n=2;$a=[1,&$n];var_dump(array_map('f',$a),$a,$n);''')
    for body in ['array_map(null,[],4);', 'array_map("missing",[]);', 'array_map(...["array"=>[1]]);',
                 'array_map("strlen",[1],[2]);', 'function f(int $i){}array_map("f",["bad"]);',
                 'function f($x){if($x)array_map("f",[0]);else throw new Exception("err");}array_map("f",[1]);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    diagnostics('capture conflicts with a static even in dead code', b'''<?php
        echo 'unreachable'; $a=1;
        $f=function()use(&$a){if(false){static $a;}};''', 255)
    diagnostics('duplicate static in one scope', b'''<?php
        function f(){static $a=1; static $a=2;}''', 255)
    compare_source('global alias and static object survive rebinding', b'''<?php
        function f(){global $a,$b;static $x=new stdClass;$a=$x;$b++;}
        $b=0; f();$a->n=5;unset($a);f();echo $a->n,$b;''', b'52')
    compare_source('null completes initialization independently in two fresh closures', b'''<?php
        function init(){echo 'i';return null;}
        $f=function(){static $x=init();var_dump($x);};
        $g=clone $f;$f();$f();$g();$g();$h=clone $g;$h();''', b'iNULL\nNULL\niNULL\nNULL\niNULL\n')
    compare_source('trait aliases split counters, inherited methods share them', b'''<?php
        trait T {static function f(){static $n=0;echo ++$n;}}
        class A {use T {f as g;}} class B extends A {}
        A::f(); B::f(); A::g(); B::g(); A::f();''', b'12123')
    compare_source('pipe snapshots before resolving the callable', b'''<?php
        function choose(&$v){$v=99;return fn($x)=>$x;}
        $v=1; echo $v |> choose($v), ':', $v;
        $v=1; echo ':', choose($v)($v);''', b'1:99:99')
    compare_source('pipe evaluates offsets and receivers once', b'''<?php
        class A {function take(){echo 'a';return 3;}}
        $v=[4]; $i=0; $o=new A; $twice=fn($x)=>2*$x;
        $v[$i++] |> $twice |> var_dump(...); $o->take() |> $twice |> var_dump(...); echo $i;''',
        b'int(8)\naint(6)\n1')
    compare_source('pipe cannot supply a reference', b'''<?php
        function change(&$x){$x++;} $v=4;
        try{$v |> change(...);}catch(Error $e){echo $e->getMessage();}echo $v;''')
    compare_source('pipe skips remaining stages after throw', b'''<?php
        function later(){echo 'unexpected';return var_dump(...);}
        try {3 |> (fn($x)=>throw new Exception('stop')) |> later();}
        catch(Exception $e){echo $e->getMessage();}''', b'stop')
    compare_source('pipe between concatenation and comparison', b'''<?php
        var_dump('a'.'bc' |> strlen(...) === 3, 123 |> strlen(...));''', b'bool(true)\nint(3)\n')
    diagnostics('an ungrouped arrow points to the pipe input before execution', b'''<?php echo 'before';
        (
            42
        )
        |> static fn($v) => $v;''', 255)
    compare_source('iterator stages distinguish yielded values from distinct keys', b'''<?php
        function items(){yield 'x'=>1; yield 'x'=>2;}
        var_dump(items() |> iterator_count(...), items() |> iterator_to_array(...) |> iterator_count(...));''',
        b'int(2)\nint(1)\n')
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
    compare_source('class and object callbacks see different private methods', b'''<?php
        class A {private static function f(){echo 'a';} function run(){
            $this->f(); B::f();call_user_func(['B','f']);['B','f']();B::f(...)();
            call_user_func([$this,'f']); $this->f(...)();}}
        class B extends A {public static function f(){echo 'b';}} (new B)->run();''', b'abbbbaa')
    compare_source('dynamic class and method are resolved at acquisition', b'''<?php
        class A {static function f(){echo 'A';}} class B {static function g(){echo 'B';}}
        $class='A';$method='f';$f=$class::$method(...);$class='B';$method='g';$f();$class::$method();''', b'AB')
    compare_source('constant literal name and runtime dynamic method', b'''<?php
        const F = ('strlen')(...); class A {static function f(){echo 'yes';}}
        $method='f'; $call=A::$method(...); echo (F)('abc'); $call(); A::$method();''', b'3yesyes')
    for target in ['$class::method', 'A::$method', '(NAME)', '("A::method")', 'T::missing']:
        diagnostics('constant callable '+target, ('''<?php echo 'started';
            const NAME='strlen'; trait T{} class A {static function method(){}}
            const F =\n''' + target + '(...);').encode(), 255)
    for declaration in ['function f(\n$x=Missing::f(...)){}\nf();',
                        'class A{const Closure X=Missing::f(...);}\nvar_dump(A::X);',
                        'class A{public $x=parent::f(...);}\nnew A;']:
        diagnostics(declaration, ('<?php ' + declaration).encode(), 255)
    diagnostics('trait callable reports the declared spelling', b'''<?php
        trait T {static function run(){}} const F = t::RUN(...);''')
    diagnostics('parentheses preserve the nullsafe receiver of a method callable',
                b'<?php echo 1; if(false){($x?->foo)->bar(...);}', 255)
    diagnostics('attribute placeholder is not argument unpacking',
                b'<?php #[NoDiscard(...)]\nfunction x(){}', 255)
    compare_source('nullsafe chain skips acquisition and argument side effects', b'''<?php
        class A {public $v=4; function take($x){return $this;}}
        $n=1;foreach([null,new A,null] as $x){var_dump($x?->take($n++)->v,$n);}''')
    compare_source('debug view before and after a call', b'''<?php
        $x=2;$y=3;$f=function(&$a,$b=1)use(&$x,$y){static $count=4;$count++;$x++;};
        var_dump($f);$f($y);var_dump($f);unset($x);print_r($f);''')
    compare_source('method, builtin and magic callback names', b'''<?php
        class A {function m($x){} function __call($n,$args){}}
        $a=new A;var_dump($a->m(...),$a->missing(...),count(...),strlen(...));
        $f=fn()=>1;var_dump(is_callable($f,false,$name),$name);''')
    compare_source('reference argument and returned alias', b'''<?php
        function bump(&$n){$n++;} $inc=bump(...); $x=2; $inc($x);
        $f=function &() use (&$x){return $x;}; $alias=&$f(); $alias++; echo $x;''', b'4')
    compare_source('forward a live return to direct, named and dynamic arguments', b'''<?php
        class Box{public int $n=1;function &get(){return $this->n;}function bump(&$n){$n++;}}
        function change(&$arg){$arg+=3;} function value($x){$x=0;}
        $b=new Box;$get=$b->get(...);$inc=$b->bump(...);$copy=value(...);
        change($b->get());$inc($get());$b->bump(n:$get());$copy($b->get());echo $b->n;''', b'6')
    diagnostics('value returns receive a notice and a detached argument', b'''<?php
        function change(&$n){echo ++$n;} function get(){return 2;}
        $f=change(...);change(get());$f(get());change(n:get());''')
    compare_source('dynamic count argument updates its caller', b'''<?php
        $f=str_replace(...);var_dump($f('a','b','aba',$count),$count);''')
    compare_source('named callback arguments bind the count after reordering', b'''<?php
        $a=['count'=>&$n,'search'=>'a','replace'=>'b','subject'=>'aaa'];
        var_dump(call_user_func_array(args:$a,callback:'str_replace'),$n,$a);''')
    diagnostics('magic array callbacks renumber positional keys and keep explicit references', b'''<?php
        class A { function __call($name,$args){$args[0]++;$args['k']++;} }
        $x=42;$y=10; $a=[8=>&$x,'k'=>&$y];
        call_user_func_array([new A,'change'],$a);var_dump($x,$y,$a);''')
    diagnostics('forwarded array calls retain a compatible called class even through inheritance', b'''<?php
        class A { static function who(){echo get_called_class();} }
        class B extends A { static function go(){
            call_user_func_array('A::who',[]); forward_static_call_array('A::who',[]);
            forward_static_call_array('D::who',[]);
        }}
        class C extends B {} class D extends A {} C::go(); forward_static_call_array('B::who',[]);''')
    diagnostics('unpacking can create a reference but an array callback cannot', b'''<?php
        function change(&$v){$v++;} $a=[1];$b=[1];
        change(...$a);call_user_func_array('change',$b);var_dump($a,$b);''')
    diagnostics('named callback forwarding detaches even explicit references', b'''<?php
        function change(&$a=1,&$b=2,&...$rest){$b++;var_dump($a,$b,$rest);}
        $v=2;call_user_func('change',b:$v,a:3,x:4,y:5);
        call_user_func('change',...['b'=>&$v]);var_dump($v);
        call_user_func_array('change',['b'=>&$v]);var_dump($v);''')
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
