"""Exercise real receiver dispatch separately from class declaration parsing."""

from itertools import product

from coercion_tests import diagnostics
from source_tests import compare_source, mismatch


def dispatch():
    compare_source('exception return types narrow through Throwable and Stringable', b'''<?php
        interface Base { function problem(): Stringable; }
        interface More extends Base { function problem(): Throwable; }
        class Child implements More { function problem(): TypeError { return new TypeError; } }
        echo get_class((new Child)->problem());''')
    diagnostics('implicit string conversion warns before entering a deprecated method', b'''<?php
        class Text { #[Deprecated] function __toString(): string { echo "entered"; return "text"; } }
        echo (string)new Text;
        set_error_handler(function($level,$message){throw new Exception($message);});
        try { echo (string)new Text; } catch (Exception $e) { echo $e->getMessage(); }''')
    compare_source('only intermediate isset steps can use a lone magic getter', b'''<?php
        class A {function __get($n){echo $n;return $this;}}
        $x=new A;
        var_dump(isset($x->a->b),empty($x->a->b),($x->a->b??null)===$x);''')
    diagnostics('nested getters run after calls but before reading a bare assignment value', b'''<?php
        class A {
            function __get($name){ global $v; $v=99; echo 'get'; return $this; }
            function __set($name,$value){ var_dump($name,$value); }
        }
        function f(){echo 'call'; return 6;}
        $x=new A; $v=3; var_dump($x->a->b=$v); $x->a->b=f();''')
    compare_source('each offset can supply the next ArrayAccess receiver', b'''<?php
        class Bag implements ArrayAccess {
            function offsetExists($key):bool { return true; }
            function offsetGet($key):mixed { echo $key; return $key==='config' ? new Bag : ['ok']; }
            function offsetSet($key,$value):void {}
            function offsetUnset($key):void {}
        }
        $app=new Bag; $apps=[$app];
        var_dump($app['config']['view.paths'], $apps[0]['config']['view.paths'][0]);
        $set=function(&$v){$v=42;}; $a=[[1]]; $set($a[0][0]); $set($b[2][3]); var_dump($a,$b);''')
    compare_source('property offsets dispatch writes without detaching ordinary arrays', b'''<?php
        class Bag implements ArrayAccess {
            function offsetExists($key):bool { return true; }
            function offsetGet($key):mixed { global $v; $v=9; echo $key; return $this; }
            function offsetSet($key,$value):void { var_dump($key,$value); }
            function offsetUnset($key):void {}
        }
        class Holder {
            private $bag;
            function write($bag) {
                global $v; $v=2; $this->bag=$bag;
                var_dump($this->bag['config']['db']=$v);
                if (is_array($bag)) var_dump($bag,$this->bag);
            }
        }
        $h=new Holder; $h->write(new Bag); $h->write([]);''')
    diagnostics('quiet reads keep the original receiver and key through offsetExists', b'''<?php
        class A implements ArrayAccess {
            function offsetExists($n):bool { global $obj,$key; $obj=null; $key='new'; return $n==='old'; }
            function offsetGet($n):mixed { echo $n; return 42; }
            function offsetSet($n,$v):void {}
            function offsetUnset($n):void {}
            function __destruct(){ echo 'released'; }
        }
        $obj=new A; $key='old'; var_dump($obj[$key]??12,$key);
        $obj=new A; $key='missing'; var_dump(empty($obj[$key]),$key);
        $a=[0,1]; var_dump(empty($a[1.2]),$a[1.2]??12);''')
    diagnostics('a fixed array reference expression detaches from the prior alias', b'''<?php
        $a=new SplFixedArray(1); $a[0]=2; $old=8; $x=&$old;
        var_dump($x=&$a[0]); $x=5; var_dump($a[0],$x,$old);
        $a[0]=new stdClass; $x=&$a[0]; $x->n=7; $x=null; var_dump($a[0]);''')
    diagnostics('destructors can change a reference result but not a value return', b'''<?php
        class A { function __destruct(){global $a; $a=null;} }
        function f(){return 1;}
        $a=new A; $b=2; var_dump($a=&$b,$b);
        unset($a); $a=new A; var_dump($a=&f(),$a);''')
    diagnostics('an instance slot can shadow static storage without changing it', b'''<?php
        class A { public static $x=10; }
        $a=new A;
        $a->x+=2;
        var_dump(isset($a->x),empty($a->x),$a->x??0,$a->x,A::$x);
        unset($a->x);var_dump(A::$x);''')
    compare_source('only writes through aliases wrap a throwing string conversion', b'''<?php
        class S { function __toString() { throw new Exception('original'); } }
        class C { public static string $v = 'old'; public static $alias; }
        $ref =& C::$v; C::$alias =& $ref;
        try { C::$v = new S; } catch (Throwable $e) { echo $e; }
        try { $ref = new S; } catch (Throwable $e) { echo $e; }
        try { C::$alias = new S; } catch (Throwable $e) { echo $e; }
        var_dump(C::$v);''')
    compare_source('property aliases load child first and preserve declared names', b'''<?php
        class X {}
        spl_autoload_register(function($name) { echo $name; class_alias(X::class, $name); });
        class A { public Left|int $v; }
        class B extends A { public Right|int $v; }
        $b = new B; $b->v = new X;
        echo (new ReflectionProperty(B::class, 'v'))->getType();''')
    diagnostics('scalar mismatch prevents property autoload before execution', b'''<?php
        echo "unreachable";
        spl_autoload_register(function($name) { echo $name; });
        class A { public static X $v; }
        class B extends A { public static ?Y $v; }''', 255)
    compare_source('date exception ancestry and indirect internal lazy restrictions', b'''<?php
        class A extends DateMalformedStringException{}class B extends A{}
        $r=new ReflectionClass(B::class);
        try{$r->newLazyGhost(fn()=>null);}catch(Error $e){echo $e->getMessage();}
        try{throw new B('bad');}catch(DateException $e){var_dump($e->getMessage(),class_parents($e));}
        foreach(['datetimeimmutable','DatePeriod','DateTimeInterface'] as $name){
            $r=new ReflectionClass($name);var_dump($r->getName(),$r->getInterfaceNames(),$r->getExtensionName());}''')
    compare_source('a discarded reflection result dies before its temporary receiver', b'''<?php
        class C{public $x;}
        (new ReflectionClass(C::class))->getProperty('x');
        $a=new C;$b=new C;echo spl_object_id($a),spl_object_id($b);''', b'12')
    compare_source('an observed property table keeps its count after a lazy reset', b'''<?php
        class C{public int $x=3;}$r=new ReflectionClass(C::class);
        foreach([false,true] as $observe){$o=new C;if($observe)get_object_vars($o);
            $r->resetAsLazyGhost($o,fn()=>null,ReflectionClass::SKIP_INITIALIZATION_ON_SERIALIZE);
            var_dump($o,serialize($o));}''')
    compare_source('JSON detects recursion through proxy storage while serialize numbers the wrapper', b'''<?php
        class C{public $x;}$r=new ReflectionClass(C::class);
        $o=$r->newLazyProxy(function()use(&$o){$x=new C;$x->x=$o;return $x;});
        var_dump(json_encode($o,512),json_last_error(),serialize($o));''')
    compare_source('nested encoders resume without replaying callbacks', b'''<?php
        class A implements JsonSerializable{
            function jsonSerialize():mixed{echo 'J';return 1;}
            function __serialize():array{echo 'S';return [1];}}
        class C{public int $x=3;function __sleep(){echo 'names';return ['x'];}}
        $r=new ReflectionClass(C::class);
        $a=$r->newLazyGhost(function($o){echo 'G';$o->x=5;});
        $b=$r->newLazyProxy(function(){echo 'P';return new C;},ReflectionClass::SKIP_INITIALIZATION_ON_SERIALIZE);
        var_dump(serialize([new A,$a,$b,$a]),json_encode([new A,$b,$a]));''')
    compare_source('mapped encoders keep the internal frame and resume on the next key', b'''<?php
        class Item implements JsonSerializable {
            public $n=0;
            function jsonSerialize():mixed { debug_print_backtrace(); return ++$this->n; }
            function __serialize():array { debug_print_backtrace(); return [++$this->n]; }
        }
        $a=new Item; $rows=['first'=>[$a,$a], 'next'=>$a];
        var_dump(array_map('json_encode',$rows),array_map(serialize(...),$rows));''')
    compare_source('JSON protects hooked objects but not the custom serializer itself', b'''<?php
        class Item implements JsonSerializable {
            function jsonSerialize():mixed { global $root; var_dump($this,$root); return 3; }
        }
        class Box { public $value; public $other { get { var_dump($this); return 1; } } }
        $root=new Box; $root->value=new Item;
        var_dump(array_map('json_encode',[$root]),$root);''')
    compare_source('a recursion marker does not build the guarded property table', b'''<?php
        class Child implements JsonSerializable {
            function jsonSerialize():mixed { global $root; var_dump($root); return 1; }
        }
        class Box { public $child; }
        $root=new Box; $root->child=new Child;
        echo json_encode($root), json_encode($root);
        get_object_vars($root); echo json_encode($root);''')
    compare_source('failed factories leave visible values in still-lazy slots', b'''<?php
        class C{public int $x=2;public $y;}
        $r=new ReflectionClass(C::class);$p=$r->getProperty('x');$n=0;
        $o=$r->newLazyProxy(function($o)use(&$n){var_dump($o);if(!$n++){$o->x=9;throw new Exception;}return new C;});
        try{echo $o->y;}catch(Exception $e){}
        var_dump($o,$p->isLazy($o),$o->x,$r->isUninitializedLazyObject($o));
        var_dump($o->y,$o->x,$n);''')
    for op in ('==', '>', '==='):
        compare_source(f'lazy comparison order {op}', b'''<?php
            class C{public $x=1;}$r=new ReflectionClass(C::class);
            $a=$r->newLazyGhost(function($o){echo 'A';$o->x=3;});
            $b=$r->newLazyProxy(function(){echo 'B';return new C;});
            var_dump($a ''' + op.encode() + b''' $b);''')
    compare_source('a cached property offset bypasses the lazy initialization handler', b'''<?php
        class C{public $x=2;public $y;}
        $r=new ReflectionClass(C::class);$p=$r->getProperty('x');
        $a=$r->newLazyGhost(function(){echo "first";});
        $b=$r->newLazyGhost(function(){echo "second";});
        var_dump($p->isInitialized($a),$p->isInitialized($b),$p->isLazy($b));
        $q=$r->getProperty('x');var_dump($q->isInitialized($b),$p->isLazy($b));''')
    compare_source('a proxy wrapper has no stored value after its factory returns', b'''<?php
        class C{public int $x=2;public $y;}
        $r=new ReflectionClass(C::class);$p=$r->getProperty('x');$o=$r->newLazyProxy(fn()=>new C);
        var_dump($p->isInitialized($o),$p->isInitialized($o),$p->getValue($o),$p->isLazy($o));''')
    compare_source('a reflected write can finish on the proxy after conversion starts the factory', b'''<?php
        class C{public string $x='first';public $y='second';}
        class V{function __construct(public $o){}function __toString(){return $this->o->y;}}
        $r=new ReflectionClass(C::class);$p=$r->getProperty('x');$o=$r->newLazyProxy(fn()=>new C);
        $p->setRawValueWithoutLazyInitialization($o,new V($o));$real=$r->initializeLazyObject($o);
        var_dump($o->x,$real->x,$p->getValue($o),$p->getRawValue($o));
        $o->x='third';var_dump($o->x,$real->x);''')
    compare_source('isLazy follows a proxy when its real instance becomes lazy again', b'''<?php
        class C{public int $x;}
        $r=new ReflectionClass(C::class);$real=new C;$o=$r->newLazyProxy(fn()=>$real);
        $r->initializeLazyObject($o);$p=$r->getProperty('x');var_dump($p->isLazy($o));
        $r->resetAsLazyProxy($real,fn()=>new C);var_dump($p->isLazy($o));
        $r->initializeLazyObject($real);var_dump($p->isLazy($o));''')
    compare_source('a failed ghost rolls back its properties but keeps captured state', b'''<?php
        class C{public int $x=4;}
        $r=new ReflectionClass(C::class);$n=0;
        $o=$r->newLazyGhost(function($o)use(&$n){echo $o->x;$o->x=5;if(!$n++)throw new Exception;});
        try{echo $o->x;}catch(Exception $e){var_dump($o);}
        var_dump($o->x,$n,$r->getLazyInitializer($o));
        $v=&$o->x;try{$v=[];}catch(TypeError $e){echo $e->getMessage();}var_dump($o);''')
    compare_source('the proxy and real instance share writes but not identity', b'''<?php
        class C{public int $x=1;}
        $r=new ReflectionClass(C::class);$o=$r->newLazyProxy(fn()=>new C);
        $o->x=3;$real=$r->initializeLazyObject($o);var_dump($real===$o,$real->x);
        $real->x=9;var_dump($o->x,$r->markLazyObjectAsInitialized($o)===$real);''')
    compare_source('recursive walks initialize the proxy once and update its real array', b'''<?php
        class C{public $x=[4,7];}
        $r=new ReflectionClass(C::class);$p=$r->newLazyProxy(function(){echo 'init';return new C;});
        array_walk_recursive($p,function(&$v,$k){$v+=$k+1;});
        var_dump($r->initializeLazyObject($p)->x);''')
    compare_source('an inherited magic method sees the proxy class while protected access names it', b'''<?php
        class A{protected $x;function __set($k,$v){echo $this::class;}}
        class B extends A{}$r=new ReflectionClass(B::class);$p=$r->newLazyProxy(fn()=>new A);
        $r->initializeLazyObject($p);$p->y=2;
        try{echo $p->x;}catch(Error $e){echo $e->getMessage();}''')
    compare_source('a class without stored fields never becomes lazy', b'''<?php
        class C{function __destruct(){echo "released";}}
        $r=new ReflectionClass(C::class);$o=$r->newLazyGhost(fn()=>print "initialized");
        var_dump($r->isUninitializedLazyObject($o),$r->getLazyInitializer($o));unset($o);''')
    compare_source('magic arity excludes a trailing variadic parameter', b'''<?php
        class C {
            public function __get(string $name,...$rest){var_dump($rest);return $name;}
            public function __set($name,$value,...$rest){var_dump($name,$value,$rest);}
            public function __isset($name):false{return false;}
            public function __call($name,iterable $args){var_dump($args);}
        }
        $o=new C;echo $o->x;$o->y=3;var_dump(isset($o->z));$o->foo(4);''')
    diagnostics('a variadic parameter cannot replace a fixed magic parameter',
                b'<?php class C{function __get(...$args){}}', 255)
    compare_source('JSON projects an uninitialized backed setter as null without storing it', b'''<?php
        class C{public int $plain;public int $backed{set=>$value;}public int $virtual{set{}}}
        $o=new C;var_dump(json_encode($o),get_object_vars($o),var_export($o,true),$o,(array)$o);
        foreach($o as $key=>$value){var_dump($key,$value);}''')
    compare_source('nested JSON getters guard only the active path', b'''<?php
        class C{public $n=0;public $a=1{get{if(!$this->n++){var_dump(json_encode($this),json_last_error());}
            return $this->a+3;}}public $x{get=>42;}}
        $o=new C;var_dump(json_encode([$o,$o]),json_last_error());''')
    diagnostics('named existence probes distinguish classes, interfaces, traits and enums', b'''<?php
        class A{} interface I{} trait T{} enum E{}
        $probe=class_exists(...);
        var_dump($probe(autoload:false,class:'E'),interface_exists(interface:'I',autoload:false),
            trait_exists(autoload:false,trait:'T'),enum_exists(enum:'A'),class_exists(class:'I'));
        try{class_exists('A',autoload:[]);}catch(TypeError $e){echo $e->getMessage();}''')
    diagnostics('specialized calls evaluate the invalid named argument before throwing', b'''<?php
        function side(){echo 'side'; return 'x';}
        try{strlen(text:side());}catch(Error $e){echo $e->getMessage();}
        try{ord('a',character:side());}catch(Error $e){echo $e->getMessage();}
        var_dump(chr(codepoint:65),array_first(array:[3,4]),is_int(value:4));''')
    diagnostics('SPL seek counts live offsets and negative seeks preserve the cursor', b'''<?php
        $i=new ArrayIterator([3,4,5]);unset($i[0]);
        foreach(['1',-1,0,2] as $n){
            try{$i->seek($n);}catch(OutOfBoundsException $e){echo $e->getMessage();}
            var_dump($i->key(),$i->current());
        }''')
    diagnostics('SPL seek skips hidden properties and append rejects object storage', b'''<?php
        class Box {private $a=0;public $b=1;public int $c;public $d=2;}
        $i=new ArrayIterator(new Box);$i->seek(1);var_dump($i->key());
        $i->append(3);''', 255)
    diagnostics('SPL foreach reserves a handle before releasing a temporary aggregate', b'''<?php
        class Items implements IteratorAggregate {
            public function getIterator(): Traversable {return new ArrayIterator([1]);}
        }
        foreach (new Items as $v) { $inside=new stdClass; break; }
        $after=new stdClass; $next=new stdClass;
        var_dump($inside,$after,$next);
        foreach (new ArrayIterator([]) as $v) {}
        var_dump(new stdClass,new stdClass);''')
    diagnostics('SPL direct and indirect loop references disagree on property types', b'''<?php
        class Box { public string $a='x'; }
        $x=new Box;$y=new Box;
        foreach(new ArrayIterator($x) as &$v)$v=7;
        foreach(new ArrayObject($y) as &$w)$w=7;
        var_dump($x,$y);''')
    diagnostics('SPL distinguishes an omitted offset from an explicit null', b'''<?php
        class D extends ArrayIterator {
            function offsetGet($key=12): mixed {var_dump($key,func_num_args());return [];}
        }
        foreach([new D,new ArrayObject] as $o){$o[][1]=2;$o[null][1]=3;var_dump($o);}''')
    diagnostics('SPL object offsets see declared null and skip uninitialized properties', b'''<?php
        class Box { public $a=null; public int $b; private $c=1; }
        $o=new Box;$s=new ArrayObject($o);
        var_dump(isset($s['a']),isset($s['b']),count($s),iterator_to_array($s),$s->getArrayCopy());''')
    diagnostics('SPL sorting keeps the cursor position and separates exported storage', b'''<?php
        $a=new ArrayObject([3,1,2]);$data=$a->__serialize();$i=$a->getIterator();$i->next();
        $i->asort();var_dump($i->key(),$i->current(),$data[1],$a->getArrayCopy());''')
    diagnostics('SPL exported storage follows appends until the caller writes', b'''<?php
        $a=new ArrayObject([1]);$data=$a->__serialize();$a[]=2;var_dump($data[1]);
        $data[1][]=3;$a[]=4;var_dump($data[1],$a->getArrayCopy());
        $a->__unserialize($data);$a[]=5;var_dump($data[1]);''')
    diagnostics('SPL failed iterator selection keeps new storage and old iterator', b'''<?php
        class Items extends ArrayIterator {}
        $a=new ArrayObject([1],0,'items');
        try{$a->__unserialize([2,[7],[],'Missing']);}catch(Throwable $e){echo $e->getMessage();}
        var_dump($a->__serialize(),(clone $a)->getIteratorClass());''')
    diagnostics('SPL loop releases its hidden handle after the custom view', b'''<?php
        class Items extends ArrayIterator {
            function __construct(){echo 'constructor';}
            function current():mixed{return parent::current()+1;}
            function __destruct(){echo spl_object_id($this);}
        }
        $a=new ArrayObject([1,2],0,Items::class);
        foreach($a as $v){echo $v,spl_object_id(new stdClass);break;}
        echo spl_object_id(new stdClass);''')
    diagnostics('storage restoration keeps valid pairs before a bad key', b'''<?php
        $s=new SplObjectStorage;$a=new stdClass;$s[$a]=1;
        try{$s->__unserialize([[$a,2,3,4],[]]);}catch(UnexpectedValueException $e){echo $e->getMessage();}
        var_dump($s[$a],$s->__serialize());''')
    diagnostics('storage keys and metadata can point back to their container', b'''<?php
        $s=new SplObjectStorage;$s[$s]=$s;$a=new stdClass;$s[$a]=$a;
        [$copy,$key]=unserialize(serialize([$s,$a]));
        var_dump($copy[$copy]===$copy,$copy[$key]===$key);''')
    diagnostics('storage clones keep keys alive but separate their info', b'''<?php
        $s=new SplObjectStorage; $a=new stdClass; $w=WeakReference::create($a);
        $s[$a]=1; $copy=clone $s; $copy->setInfo(8); var_dump($s[$a],$copy[$a]);
        unset($a,$s); var_dump($w->get()); unset($copy); var_dump($w->get());''')
    diagnostics('storage bulk operations reset the key independently of current', b'''<?php
        $s=new SplObjectStorage; $t=new SplObjectStorage; $a=new stdClass; $b=new stdClass;
        $s[$a]=1; $s[$b]=2; $t[$b]=3; $s->next(); var_dump($s->addAll($t),$s->key(),$s->getInfo());
        foreach($s as $k=>$o){var_dump($k,$o,$s->getInfo());}''')
    diagnostics('storage calls bind named arguments and keep the original seek trace', b'''<?php
        $s=new SplObjectStorage; $a=new stdClass; $set=$s->offsetSet(...);
        $set(info:[2,3],object:$a); $snapshot=$s->__debugInfo();
        $get=new ReflectionMethod($s,'offsetGet');
        var_dump($get->invokeArgs($s,['object'=>$a]),$s->count(COUNT_RECURSIVE));
        $s->setInfo(4); var_dump($snapshot,$s->addAll($s),$s[$a]);
        try {$s->seek(offset:'2');} catch (OutOfBoundsException $e) {echo $e->getTraceAsString();}
        try {$s->offsetSet(info:7);} catch (ArgumentCountError $e) {echo $e->getMessage();}''')
    diagnostics('storage compares keys by identity and info loosely regardless of order', b'''<?php
        class Bag extends SplObjectStorage {}
        $s=new SplObjectStorage; $t=new SplObjectStorage; $a=new stdClass; $b=new stdClass;
        $s[$a]=1; $s[$b]=2; $t[$b]=2; $t[$a]='1'; var_dump($s==$t);
        unset($t[$a]); $t[clone $a]=1; var_dump($s==$t);
        $bag=new Bag; var_dump($bag==$bag, $bag==clone $bag);''')
    diagnostics('storage seeking from the end only restores validity on rewind', b'''<?php
        $s=new SplObjectStorage; $s[new stdClass]=1; $s[new stdClass]=2;
        $s->next(); $s->next(); $s->seek(1); var_dump($s->key(),$s->valid(),$s->getInfo());
        $s->next(); $s->next(); $s->seek(1); var_dump($s->key(),$s->valid(),$s->getInfo());''')
    diagnostics('internal storage pairs do not inflate cycle counts', b'''<?php
        $s=new SplObjectStorage; $s[$s]=1; unset($s); var_dump(gc_collect_cycles());''')
    diagnostics('only runtime class keys resolve the canonical name', b'''<?php
        class Example {} class_alias('Example','Other'); $c='other'; $k='CLASS'; $prefix='cl';
        var_dump(Other::{$k}, $c::{$prefix.'ass'}, example::{strtolower($k)});
        try {var_dump(Other::{'cl'.'ass'});} catch(Error $e){echo $e->getMessage();}''')
    diagnostics('class lookup precedes computed key type checks', b'''<?php
        class Example { const X=self::{[]}; }
        try {var_dump(Missing::{42});} catch(Error $e){echo $e->getMessage();}
        try {var_dump(Example::X);} catch(TypeError $e){echo $e->getMessage();}''')
    diagnostics('ignored define flag still warns and keeps case significant', b'''<?php
        var_dump(define("T",4,true),defined("t"),constant("T"));''', 0)
    diagnostics('define trace retains the original third argument', b'''<?php
        define("C::N",1,"yes");''', 255)
    compare_source('class attributes defer constructor and constant resolution', b'''<?php
        #[Attribute] class Tag {function __construct(){echo 'called';}}
        #[Tag(MISSING), Tag(value: Unknown::X), MissingTag] class A {}
        echo (new A) instanceof A;''', b'1')
    diagnostics('anonymous class checks internal attribute targets', b'''<?php
        $x = new #[NoDiscard] class {};''', 255)
    for target in ['$o->missing', 'A::missing', '$bound', '$static']:
        diagnostics('magic argument keys '+target, ('''<?php
            class A {
                function __call($name,$args){var_dump($name,$args);}
                static function __callStatic($name,$args){var_dump($name,$args);}
            }
            $o=new A; $bound=$o->missing(...); $static=A::missing(...);
            '''+target+'(1,...[7=>2,"args"=>3],name:4);').encode())
    diagnostics('constructor parentheses bind after a dynamic class path', b'''<?php
        class Item {function __construct(public $v){}}
        class Factory {public static $kind=Item::class;public $name=Item::class;}
        $f=new Factory; $classes=[Item::class];
        var_dump(new $f->name(1),new $classes[0](2),new Factory::$kind(3),new Factory()::$kind);''')
    diagnostics('no constructor still checks unpacked arguments', b'''<?php
        foreach([[1],['x'=>1],3] as $args){
            try{var_dump(new stdClass(...$args));}catch(Throwable $e){echo $e->getMessage();}
        }''')
    diagnostics('object defaults run on omission, including named gaps, before promotion', b'''<?php
        class Item {function __construct(public $n=1){echo 'new';}}
        class Box {function __construct(public ?Item $v=new Item(n:3), public $b=0){echo func_num_args();}}
        $x=new Box; $y=new Box(b:2); $z=new Box(null);
        ++$x->v->n; var_dump($x,$y,$z);''')
    compare_source('failed nested construction releases arguments before reusing receiver IDs', b'''<?php
        class C {function __construct(...$args){} function __destruct(){echo 'unexpected';}}
        class Leaf {function __destruct(){echo spl_object_id($this),':',spl_object_id(new stdClass),';';}}
        try{new C(new Leaf,new C(new Leaf,new Leaf,[]+0));}catch(Throwable $e){echo spl_object_id($e);}
        $items=[new stdClass,new stdClass,new stdClass];var_dump($items);''')
    diagnostics('a failed constructor prevents the body and later defaults', b'''<?php
        class Fail {function __construct(){throw new Exception('stop');}}
        class Later {function __construct(){echo 'later';}}
        function f($x=new Fail,$y=new Later){echo 'body';}
        try{f();}catch(Exception $e){echo $e->getMessage();}f(null);''')
    diagnostics('empty dump argument error is catchable', b'''<?php
        try{var_dump();}catch(ArgumentCountError $e){echo $e->getMessage();}''')
    diagnostics('default arithmetic binds before concatenation', b'''<?php
        class A {const I=12; const J=self::I-3-2; public $x="a" . self::J+1 . "z";
            public static $map=[self::J+2=>[self::J-2]];}
        var_dump(A::J,(new A)->x,A::$map);''')
    diagnostics('only omitted arguments resolve default operands', b'''<?php
        function f($x=MISSING-1,$y=PHP_INT_MAX+1,$z=PHP_INT_MIN-1){var_dump($x,$y,$z);}
        f(5); try{f();}catch(Error $e){echo $e->getMessage();}''')
    diagnostics('static integer overflow follows the active type source', b'''<?php
        class A {public static int $i=PHP_INT_MIN; public static int|float $n=PHP_INT_MAX;}
        $ref=&A::$i;
        try {--A::$i;} catch(TypeError $e){echo $e->getMessage();}
        try {A::$i-=1;} catch(TypeError $e){echo $e->getMessage();}
        var_dump($ref,A::$n++,A::$n);''')
    diagnostics('anonymous reference diagnostics hide the internal suffix', b'''<?php
        $o=new class {public int $x=1;}; $r=&$o->x;
        try {$r=[];} catch(TypeError $e){echo $e->getMessage();}
        var_dump($o->x,get_class($o));''')
    for target in ['$this', '$this=>$v', '&$this', 'list($this)', 'list()', '[$k]=>$v', '&$k=>$v']:
        diagnostics('invalid foreach target '+target, f'<?php echo 1;foreach([] as {target}){{}}'.encode(), 255)
    diagnostics('cannot unset this even in an uncalled method', b'<?php class A {function f(){unset($this);}}', 255)
    diagnostics('earlier scalar is rejected before execution', b'''<?php echo 'before';
        class A {const I=1; const X=[...self::I];}''', 255)
    diagnostics('forward scalar fails only when unpacked', b'''<?php echo 'before';
        class A {const X=[...self::I]; const I=1;}
        try {var_dump(A::X);} catch(Error $e){echo $e->getMessage();}''')
    diagnostics('constant unpack rejects a traversable even when ordinary unpack accepts it', b'''<?php
        var_dump([...new ArrayObject([1])]);
        const X = [...new ArrayObject([1])];''', 255)
    compare_source('unpacked defaults renumber integers and replace string keys in place', b'''<?php
        const A=[7=>1,'x'=>[2],-4=>3];
        function f($x=['x'=>0,...A,...[5]]){$x['x'][]=7;var_dump($x);}
        f(); f(); var_dump(A);''')
    diagnostics('legacy payloads count bytes and keep repeated object identity', br'''<?php
        class A implements Serializable {
            public $x;
            function serialize(){return "a}\0\xff";}
            function unserialize($s){$this->x=$s;}
        }
        $a=new A;var_dump($s=serialize([$a,$a]));$v=unserialize($s);
        var_dump($v[0]===$v[1],bin2hex($v[0]->x));''')
    diagnostics('legacy unserialize precedes earlier siblings waiting for wakeup', b'''<?php
        class A implements Serializable {
            function serialize(){return 'data';}
            function unserialize($s){echo $s;}
        }
        class B {function __wakeup(){echo 'wake';}}
        unserialize(serialize([new B,new A]));''')
    diagnostics('legacy null results suppress duplicate calls and invalid results throw', b'''<?php
        class A implements Serializable {
            function serialize(){echo "call";return null;}
            function unserialize($s){}
        }
        class B extends A{function serialize(){return 2;}}
        $a=new A;var_dump(serialize([$a,$a]));
        try{serialize(new B);}catch(Exception $e){echo $e->getMessage();}''')
    diagnostics('custom restoration beats wakeup and preserves self identity', b'''<?php
        class A {function __wakeup(){echo 'wrong';}
            function __unserialize(array $data){var_dump($this===$data['x']);}}
        var_dump(unserialize('O:1:"A":1:{s:1:"x";r:1;}'));''')
    compare_source('mapped restoration runs nested hooks before advancing to the next string', b'''<?php
        class A {function __wakeup(){debug_print_backtrace();}}
        class B {function __unserialize(array $data){echo 'B';}}
        var_dump(array_map(unserialize(...), ['k'=>'O:1:"B":1:{i:0;O:1:"A":0:{}}','i:7;']));''')
    diagnostics('a missing closing brace still schedules a complete payload', b'''<?php
        class A {function __unserialize(array $data){var_dump($data);}}
        var_dump(unserialize('O:1:"A":1:{s:1:"x";i:5;'));''')
    diagnostics('a throwing wakeup suppresses the remaining hooks and destructors', b'''<?php
        class A {function __destruct(){echo 'D';}function __wakeup(){echo 'H';throw new Exception('x');}}
        try{unserialize('a:2:{i:0;O:1:"A":0:{}i:1;O:1:"A":0:{}}');}catch(Exception $e){echo $e;}''')
    diagnostics('a filtered object keeps private bytes but blocks property access', b'''<?php
        class A {private $x=1; protected $y=2; public $z=3;}
        $a=unserialize(serialize(new A),['allowed_classes'=>false]);
        var_dump($a, get_object_vars($a), isset($a->z), property_exists($a,'z'));
        try{$a->f();}catch(Error $e){echo $e->getMessage();}
        var_dump(unserialize(serialize($a)));''', 0)
    compare_source('object restoration bypasses constructors and keeps private slots distinct', b'''<?php
        class A {private $x=1; function __construct(){echo "once";}}
        class B extends A {private $x=2; public int $n=3; public $alias;}
        $o=new B; $o->alias=&$o->n;
        $b=unserialize(serialize([$o,$o]), ['allowed_classes'=>['b']]);
        $b[0]->alias=9; var_dump($b[1],$b[0]===$b[1]);
        try{$b[1]->alias=[];}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('class filters allow enum cases and only R shares a writable slot', b'''<?php
        enum E:string {case A='a';case B='b';}
        $a=unserialize('a:4:{i:0;E:3:"E:A";i:1;r:2;i:2;R:3;i:3;r:3;}', ['allowed_classes'=>false]);
        $a[2]=E::B; var_dump($a,$a[3]===E::A,serialize($a));''')
    compare_source('unserialize references follow overwritten slots and survive detached parents', br'''<?php
        $a=unserialize('a:3:{i:0;i:1;i:0;i:3;i:1;R:2;}');
        var_dump($a); $a[1]=7; var_dump($a);
        var_dump(unserialize('a:3:{i:0;a:1:{i:0;i:2;}i:0;N;i:1;R:3;}'));
        $x="a\0\xff"; $b=unserialize(data:serialize([&$x, [&$x], INF, -0.0]));
        $b[1][0].='!'; var_dump($b,unserialize('a:1:{i:0;R:1;}'));''')
    diagnostics('unserialize counts nonempty levels and reports byte offsets', b'''<?php
        foreach (['a:1:{i:0;a:0:{}}','a:1:{i:0;a:1:{i:0;N;}}','s:5:"x";','N;tail','a:1:{i:0;R:2;}'] as $s) {
            var_dump(unserialize($s,['max_depth'=>1]));
        }''', 0)
    diagnostics('sleep selects the runtime private slot and truncates warning names at NUL', br'''<?php
        class A {private $x=1; function __sleep(){return ['x',"\0B\0x"];}}
        class B extends A {private $x=2;}
        echo serialize(new B);''', 0)
    compare_source('nested serializer can detach the array being visited', b'''<?php
        class A {function __serialize(){global $a; unset($a->b); echo 'once'; return [$this];}}
        $a=new stdClass; $o=new A; $a->b=[$o,2,$o]; echo serialize($a); var_dump($a);''')
    compare_source('exception resumes outside the serializer', b'''<?php
        class A {function __serialize(){throw new Exception('failed');}}
        try{serialize([new A]);}catch(Throwable $e){echo $e;} echo serialize([42]);''')
    compare_source('serialized identities, private names and recursive aliases', b'''<?php
        class A {private $x=1; protected $y=2; public int $uninitialized; public $self;}
        enum E {case One;}
        $a=new A; $a->self=$a; $x=7; $list=[]; $list[]=&$list;
        echo serialize(value:[$a,$a,&$x,&$x,E::One,E::One,$list,"a\\0\\xff"]);
        var_dump(array_map('serialize',[null,false,1,-0.0,1e20,NAN,INF]));''')
    diagnostics('anonymous serialization trace', b'<?php serialize(new class{});', 255)
    compare_source('an exhausted generator retains its last key and value', b'''<?php
        function gen($a,$b){yield $a=>$b; return 17;}
        $a=new stdClass; $b=new stdClass; $x=WeakReference::create($a); $y=WeakReference::create($b);
        $g=gen($a,$b); unset($a,$b); $g->next();
        var_dump($g->key(),$g->current(),$g->getReturn(),$x->get(),$y->get());
        unset($g); var_dump($x->get(),$y->get());''')
    compare_source('a suspended frame owns a collectible self-reference', b'''<?php
        function gen(&$g){try{yield 1;}finally{echo 'closed';}}
        $g=gen($g); $w=WeakReference::create($g); $g->valid(); var_dump(gc_collect_cycles());
        unset($g); var_dump(gc_collect_cycles(),$w->get(),gc_collect_cycles());''')
    compare_source('recursion markers hide references only on the active path', b'''<?php
        $a=new stdClass; $b=[]; $c=new stdClass;
        $a->self=&$a; $a->child=&$b; $b[]=&$a; $a->other=&$c;
        var_dump($a,$b);''')
    compare_source('disabling automatic GC leaves explicit collection available', b'''<?php
        $k='zend.enable_gc'; gc_disable(); $a=[]; $a[]=&$a; unset($a);
        var_dump(ini_get($k),gc_enabled(),gc_collect_cycles(),gc_enabled());
        ini_set($k,'yes'); var_dump(gc_enabled(),ini_get($k));
        ini_restore($k); var_dump(gc_enabled(),ini_get($k));''')
    compare_source('each explicit collection runs at most two waves of destructors', b'''<?php
        class Chain {
            public $self;
            function __construct(public $n){$this->self=$this;}
            function __destruct(){echo $this->n; if($this->n)new Chain($this->n-1);}
        }
        new Chain(3);
        for($i=0;$i<4;$i++)var_dump(gc_collect_cycles());''')
    compare_source('a resurrected cycle counts only on its second collection', b'''<?php
        class A {public $x; function __destruct(){global $saved; $saved=$this;}}
        $o=new A; $o->x=$o; unset($o); var_dump(gc_collect_cycles(),$saved);
        unset($saved); var_dump(gc_collect_cycles(),gc_collect_cycles());''')
    compare_source('comparison operands die in opcode order before the result is printed', b'''<?php
        class T {function __construct(public $n){} function __destruct(){echo $this->n;}}
        var_dump((new T(1)) == (new T(2)));
        var_dump((new T(3)) > (new T(4)));''')
    compare_source('a throwing destructor cannot reuse the expiring key handle', b'''<?php
        $m=new WeakMap; $k=new stdClass;
        $m[$k]=new class{function __destruct(){var_dump(new stdClass); throw new Exception('failed');}};
        try{unset($k);}catch(Exception $e){echo $e->getMessage();} var_dump(new stdClass);''')
    compare_source('a WeakMap replacement detaches an existing reference', b'''<?php
        $m=new WeakMap; $a=new stdClass; $b=new stdClass; $m[$a]=10; $m[$b]=20;
        foreach($m as $k=>&$v){$v++;} var_dump($m);
        $m[$b]=30; var_dump($v,$m[$b]); unset($a,$b); var_dump(count($m));
        unset($k); var_dump(count($m),$v);''')
    compare_source('weak target survives resurrection but not handle reuse', b'''<?php
        class A {function __destruct(){global $w,$saved; $saved=$w->get(); var_dump($saved===$this);}}
        $a=new A; $w=WeakReference::create(object:$a);
        var_dump($w===WeakReference::create($a)); unset($a); var_dump($w->get());
        unset($saved); $b=new stdClass; var_dump($w->get(), $b);
        var_dump(WeakReference::create(new stdClass)->get());''')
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


def typed_references():
    diagnostics('failed compound assignments can reset weakly typed properties', b'''<?php
        class Box { public int $a=7; public string $b='abc'; public $c=7; }
        $o=new Box; $alias=&$o->b;
        try{$o->a/=0;}catch(Throwable $e){echo $e->getMessage();}
        try{$alias-=1;}catch(Throwable $e){echo $e->getMessage();}
        try{$o->c/=0;}catch(Throwable $e){echo $e->getMessage();}
        var_dump($o,$alias);''')
    diagnostics('failed compound assignments through strict nullable aliases chain errors', b'''<?php
        declare(strict_types=1); class Box { public ?int $a=7; }
        $o=new Box;try{$o->a/=0;}catch(Throwable $e){echo $e;}
        $alias=&$o->a;try{$alias/=0;}catch(Throwable $e){echo $e;}
        var_dump($alias);''')
    for left, right, reverse, target in product(['?int', '?string', '?float'], ['?int', '?string', '?float'],
                                               [False, True], ['$r', '$o->a', '$o->b']):
        first, second = 'ba' if reverse else 'ab'
        compare_source(f'{left} {right} {first} {target}', f'''<?php
            class T{{public {left} $a; public {right} $b;}}
            $o=new T;$r=null;$o->{first}=&$r;$o->{second}=&$r;
            foreach([4,'5',6.0,null,[],false,'bad'] as $v){{
                try{{var_dump({target}=$v);}}catch(TypeError $e){{echo $e->getMessage();}}
                var_dump($r,$v);
            }}
            unset($o->{first});$r=7;var_dump($r);unset($o);$r=[];var_dump($r);'''.encode())
    compare_source('array auto-initialization respects every source', b'''<?php
        class Box{public ?int $i=null;public array $a;} $o=new Box;$r=&$o->i;
        try{$r[]=1;}catch(TypeError $e){echo $e->getMessage();}
        try{$o->i[]=1;}catch(TypeError $e){echo $e->getMessage();}
        $o->a[]=1;var_dump($o->a,$r);''')
    compare_source('reference follows a clone after rebind', b'''<?php
        class Box{public int $x=1;} $o=new Box;$r=&$o->x;$p=clone $o;$n='2';$o->x=&$n;
        try{$r='bad';}catch(TypeError $e){echo $e->getMessage();}
        var_dump($p->x,$n);unset($p);$r='free';var_dump($r,$o->x);''')
    compare_source('typed properties constrain reference arguments', b'''<?php
        class Box{public int $x=1;public int $y;} $o=new Box;
        function f(string &$v){} $g=function(int &$v){$v='7';};$g($o->x);
        try{f($o->x);}catch(TypeError $e){echo $e->getMessage();}
        try{$r=&$o->y;}catch(Error $e){echo $e->getMessage();}var_dump($o);''')


def property_hooks():
    for value, operation, subclass in product(['null', 'false', '0', '"0"', '1', '[]', '"yes"'],
                                              ['isset($a->x)', 'empty($a->x)', '$a->x'], ['A', 'B']):
        compare_source(f'hook {subclass} {operation} {value}', f'''<?php
            class A{{public $x {{ get {{echo __METHOD__;return {value};}} }} }}
            class B extends A{{public $x {{set {{echo __METHOD__;}}}}}}
            $a=new {subclass};var_dump({operation});'''.encode())
    compare_source('unreachable read creates writable storage', b'''<?php
        class C{public int $x {get {if(false)return $this->x;return 99;}}}
        $a=new C;$a->x=42;var_dump($a->x,$a);''',
        b'int(99)\nobject(C)#1 (1) {\n  ["x"]=>\n  int(42)\n}\n')
    compare_source('virtual getter has no implicit setter', b'''<?php
        class C{public int $x {get {return 99;}}} $a=new C;
        try{$a->x=42;}catch(Error $e){echo $e->getMessage();}''', b'Property C::$x is read-only')
    compare_source('assignment keeps the original argument', b'''<?php
        class A{public int $x {set=> $value+1;}}$a=new A;var_dump($a->x="3",$a->x);''',
        b'string(1) "3"\nint(4)\n')
    compare_source('failed setter argument releases the hook frame', b'''<?php
        class A{public int $x {set=> $value+1;get=> $this->x+1;}}$a=new A;
        try{$a->x=[];}catch(TypeError $e){echo $e->getMessage();$a->x=3;}echo $a->x;''')
    for body in ['public $x {get {} get {}}', 'public $x=2 {get=>1;}']:
        diagnostics(body, ('<?php class A{' + body + '}').encode(), 255)


def parent_hooks():
    for declaration, argument in product([';', '{set {$this->x=$value;}}'], ['"3"', '[]', '4,5', '']):
        compare_source(f'parent setter {declaration} with ({argument})', f'''<?php
            class A{{public int $x {declaration}}}
            class B extends A{{public int $x {{set {{var_dump(parent::$x::set({argument}));}}}}}}
            $b=new B;try{{$b->x=2;}}catch(Throwable $e){{echo $e->getMessage();}}var_dump($b);'''.encode())
    compare_source('parent hook and child share backing storage', b'''<?php
        class A{public int $x {set {$this->x=$value+1;} get {return $this->x+1;}}}
        class B extends A{public int $x{set {var_dump(parent::$x::set($value));} get=>parent::$x::get()+1;}}
        $b=new B;$b->x=2;var_dump($b->x);''', b'NULL\nint(5)\n')
    compare_source('explicit parent getter sees extra arguments', b'''<?php
        class A{public int $x {get{var_dump(func_get_args());return 1;}}}
        class B extends A{public int $x {get=>parent::$x::get(2,3);}}$b=new B;var_dump($b->x);''')
    for body in ['class A{public $x{set {}}}class B extends A{public $x{#[Override] get=>42;}}',
                 'class A{private $x;}class B extends A{public $x{#[Override] set=>1;}}',
                 'class A{public $foo{set {parent::$foo::get();}}}',
                 'class A{public $foo{get=>parent::$bar::get();}}',
                 'class A{public $foo{get=>parent::${"bar"}::GeT();}}',
                 'class A{function f(){return parent::$foo::get();}}', 'var_dump(parent::$foo::get());']:
        diagnostics(body, ('<?php '+body).encode(), 255)


def reference_getters():
    diagnostics('quiet generator reads report deprecation once without starting the body', b'''<?php
        class A {public $x {#[Deprecated] get {echo "started"; yield 8;}}}
        $a=new A;var_dump(empty($a->x), ($a->x ?? null) instanceof Generator);''')
    declarations = ['public $x {get {echo "G";return $this->y;}}',
                    'public $x {&get {echo "G";return $this->y;}}',
                    'public $x=3 {final &get {echo "G";return $this->x;}}',
                    'public int $x {&get=> $this->y;}', 'public $x {&get=>42;}']
    operations = ['$r=&$a->x;$r=7;', 'foreach($a as $k=>&$v){echo $k;$v=8;}',
                  'foreach($a as $k=>$v){echo $k;$v=8;}', '$f=function(&$v){$v=9;};$f($a->x);',
                  'var_dump(isset($a->x),empty($a->x));',
                  'var_dump($a->x);$r=&$a->x;$r="oops";var_dump($a->x);']
    for declaration, operation in product(declarations, operations):
        diagnostics(f'{declaration} {operation}', f'''<?php
            class A {{private $y="2"; {declaration} }} class B extends A {{}}
            $a=new B;try {{{operation}}} catch(Throwable $e){{echo $e->getMessage();}}
            var_dump($a);'''.encode())
    compare_source('iterator resumes after getter adds a dynamic field', b'''<?php
        class A extends stdClass { public $x=1 {&get {echo 'get';$this->y=4;return $this->x;}} }
        $a=new A;foreach($a as $k=>&$v){echo $k;$v+=2;}unset($v);var_dump($a);''')
    compare_source('virtual getter bypasses setter on alias writes', b'''<?php
        class A {private $y; public $x {&get=>$this->y;set{$this->y=$value*2;}}}
        $a=new A;$a->x=4;var_dump($a->x);$r=&$a->x;$r=5;var_dump($a->x);''')
    for parent, source in [('', '$this->x'), ('public $x;', '$this->y')]:
        diagnostics('backed reference getter with setter', f'''<?php
            class P {{{parent}}}
            class A extends P {{
                public $x {{&get=>{source};set{{}}}}
            }}'''.encode(), 255)


def final_properties():
    for parent in ['final public $x;', 'public final $x {get=>1;}',
                   'function __construct(final $x){}', 'function __construct(private final $x){}',
                   'function __construct(public final $x {set => $value;}){}']:
        for child in ['public $x;', 'public $x {get=>2;}', 'function __construct(public $x){}']:
            diagnostics(f'{parent} blocks {child}', f'''<?php
                class A {{ {parent} }} class B extends A {{}}
                class C extends B {{ {child} }}'''.encode(), 255)
    for parent, child in product(['get=>1;', 'set{}'], repeat=2):
        diagnostics(f'final {parent} with {child}', f'''<?php
            class A {{public $x {{final {parent}}}}}
            class B extends A {{public $x {{{child}}}}}
            $b=new B; $b->x=3; var_dump($b->x);'''.encode(), 255 if parent == child else 0)
    for body in ['class A {final private $x;}', 'class A {final final $x;}',
                 'class A {private $x {final get=>1;}}', 'interface A {final public $x {get;}}',
                 'abstract class A {abstract public $x {final get;}}',
                 'abstract class A {abstract final public $x {get;}}',
                 'trait T {final public $x;} class A {use T;} class B extends A {public $x;}',
                 'trait T {public $x {final get=>1;}} class A {use T;} class B extends A {public $x {get=>2;}}']:
        diagnostics(body, ('<?php\n'+body).encode(), 255)
    compare_source('promoted attributes have separate targets and resolve arguments on demand', b'''<?php
        class A {function __construct(#[SensitiveParameter,Tag(LATER),tag(b:2)] public $x){}}
        $p=new ReflectionParameter(['A','__construct'],0);$f=new ReflectionProperty('A','x');
        $params=$p->getAttributes();$fields=$f->getAttributes();define('LATER',5);
        foreach([$params,$fields] as $list){foreach($list as $a){
            var_dump($a->name,$a->getTarget(),$a->isRepeated(),$a->getArguments());
        }}''')
    compare_source('attribute filtering loads types only when requested', b'''<?php
        interface I{} class Tag implements I{} #[Tag,Missing] class A{}
        $r=new ReflectionClass('A');var_dump($r->getAttributes('missing'));
        var_dump($r->getAttributes('I',ReflectionAttribute::IS_INSTANCEOF));
        try{$r->getAttributes('Missing',2);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('attribute construction loads the class after exact filtering', b'''<?php
        #[Tag(name:'kin')] class A{}
        spl_autoload_register(function($name){
            $frame=debug_backtrace()[1];var_dump($name,$frame['class'],$frame['function'],$frame['args']);
            #[Attribute] class Tag{function __construct(public string $name){}}
        });
        $tag=(new ReflectionClass(A::class))->getAttributes('Tag')[0];
        var_dump($tag->getArguments(),$tag->newInstance()->name,$tag->newInstance()->name);''')
    compare_source('a missing attribute chains the loader exception', b'''<?php
        #[Missing] class A{}
        spl_autoload_register(function($name){throw new Exception($name);});
        try{(new ReflectionClass(A::class))->getAttributes()[0]->newInstance();}
        catch(Error $e){var_dump($e->getMessage(),$e->getPrevious()->getMessage(),$e->getTrace()[0]['function']);}''')
    compare_source('subtype filters load the interface even without attributes', b'''<?php
        function f($x){}
        spl_autoload_register(function($name){
            $frame=debug_backtrace()[1];var_dump($name,$frame['class'],$frame['function'],$frame['args']);
            interface Tag{}
        });
        $r=new ReflectionFunction('f');var_dump($r->getAttributes('Tag'));
        var_dump($r->getAttributes('Tag',ReflectionAttribute::IS_INSTANCEOF));''')
    compare_source('inherited constructor promotes its parameter even after a field redeclaration', b'''<?php
        class A {function __construct(public int $x=4){}}
        class B extends A {public int $x;}
        foreach(['A','B'] as $class){
            $p=new ReflectionParameter([$class,'__construct'],0);$f=new ReflectionProperty($class,'x');
            var_dump($p->isPromoted(),$p->getDefaultValue(),$f->isPromoted(),$f->hasDefaultValue());
        }''')
    compare_source('a promoted reference enforces its type until the object dies', b'''<?php
        class A {function __construct(public int &$x){}}
        $x=1;$a=new A($x);$a->x=9;var_dump($x);
        try{$x='bad';}catch(TypeError $e){echo $e->getMessage();}
        unset($a);$x='free';var_dump($x);''')
    compare_source('private final promotion and implicit public promotion', b'''<?php
        class A {function __construct(final private $x, final $y){}}
        $a=new A(3,4);$a->y=7;var_dump($a);''')
    compare_source('final getter permits inherited storage and another setter', b'''<?php
        class A {public $x {final get=>42;}}
        class B extends A {public $x=3;}
        class C extends B {public $x {set=>$value*2;}}
        $c=new C;$c->x=4;var_dump($c->x,$c);''')


def protected_prototypes():
    for declaration, caller in product(['', 'private $x=1;', 'protected $x=1;'],
                                       ['Base', 'Child', 'Sibling', 'Outside']):
        body = '''static function change($a){
            foreach($a as $k=>$v) var_dump($k,$v);
            try {var_dump($a->x += 2);} catch(Error $e){echo $e->getMessage();}
        }'''
        classes = ''.join(f'class {name} {parent} {{ {field} {body if name == caller else ""} }}'
                          for name, parent, field in [('Base', '', declaration),
                              ('Child', 'extends Base', 'protected $x=3;'),
                              ('Sibling', 'extends Base', ''), ('Outside', '', '')])
        compare_source(f'{caller} with base {declaration}',
                       f'<?php {classes} $a=new Child; {caller}::change($a); var_dump($a);'.encode())
    for declaration in ['', 'private int $x=2;', 'public protected(set) int $x=3;']:
        compare_source(f'sibling reference with base {declaration}', f'''<?php
            class P {{ {declaration} }} class A extends P {{public protected(set) int $x=1;}}
            class B extends P {{static function f($a){{
                try {{$r=&$a->x; $r=5;}} catch(Error $e){{echo $e->getMessage();}}
            }}}} $a=new A; B::f($a); var_dump($a->x);'''.encode())
    compare_source('inherited getter hides the compound write', b'''<?php
        class P { public mixed $foo { get => 42; } }
        class A extends P { public protected(set) mixed $foo=1; }
        class B extends P { static function f($a){return $a->foo+=1;} }
        $a=new A;var_dump(B::f($a),$a->foo,$a);''')
    compare_source('compound index evaluated once', b'''<?php
        $i=0;$a=[2,4];$b=3;var_dump($a[$i++] += $b *= 2,$a,$i,$b);''')
    diagnostics('compound warning and typed result', b'''<?php
        class A {public int $x=1;} $a=new A;var_dump($missing+=1,$a->x+=1.5,$a);''')


def hook_contracts():
    # The same property may satisfy only one direction of a contract.
    for declaration, valid in [('', []), ('public int $x;', ['get;', 'set;', 'get;set;', '&get;']),
                               ('public int|string $x;', ['set;']), ('public readonly int $x;', ['get;', '&get;']),
                               ('public private(set) int $x;', ['get;', '&get;']), ('public int $x{get=>1;}', ['get;']),
                               ('public int $x{set{}}', ['set;']), ('public int $x{set=> $value;}', ['get;', 'set;', 'get;set;', '&get;']),
                               ('public string $x;', []), ('public $x;', []), ('private int $x;', [])]:
        for ops in ['get;', 'set;', 'get;set;', '&get;']:
            source = f'<?php interface I{{public int $x{{{ops}}}}}class B implements I{{{declaration}}}'
            diagnostics(f'{ops} implemented by {declaration}', source.encode(), 0 if ops in valid else 255)
    compare_source('interface getter accepts a narrower return and Override', b'''<?php
        interface I{public int|string $x{get;}}class B implements I{public int $x{#[Override] get=>1;}}
        var_dump((new B)->x);''', b'int(1)\n')
    for declaration in ['public readonly int $x;', 'public private(set) int $x;',
                        'public int $x {set=> $value;}', 'public int $x;']:
        compare_source(f'actual reference through {declaration}', f'''<?php
            interface I{{public int $x{{&get;}}}}class A implements I{{{declaration}
                function __construct(){{$this->x=1;}}}}
            $a=new A;try{{$r=&$a->x;$r=2;}}catch(Error $e){{echo $e->getMessage();}}var_dump($a->x);'''.encode())
    for body in ['class A{public $x{get;}}', 'abstract class A{abstract public $x{get=>1;}}',
                 'interface I{public $x{get=>1;}}', 'interface I{public $x;}', 'abstract class A{abstract private $x{get;}}',
                 'interface I{public int $x{get;}}class A{public string $x;}class B extends A implements I{}',
                 'abstract class A{abstract public int $x{get;set=> $value;}}class B extends A{}']:
        diagnostics(body, ('<?php '+body).encode(), 255)


def composed_hooks():
    compare_source('promoted hooks see prior writes but leave parameters alone', b'''<?php
        class A{function __construct(public int $x=1{set{$this->x=$value+10;}},
            public int $y=2{set=> $value+$this->x;}){var_dump($x,$y,$this->x,$this->y);}}new A;''',
        b'int(1)\nint(2)\nint(11)\nint(13)\n')
    compare_source('later promoted parameter default is not yet stored', b'''<?php
        class A{function __construct(public int $y=2{set=> $value+$this->x;},
            public int $x=1{set=> $value+10;}){}}try{new A;}catch(Error $e){echo $e->getMessage();}''',
        b'Typed property A::$x must not be accessed before initialization')
    compare_source('nested trait hook keeps lexical name and adopts private scope', b'''<?php
        trait T{public $x{get{var_dump(__CLASS__,__METHOD__,__FUNCTION__,__TRAIT__,__PROPERTY__);return $this->y;}}}
        trait U{use T;}class A{use U;private $y=3;}class B{use U;private $y=4;}
        var_dump((new A)->x,(new B)->x);''')
    compare_source('dynamic method names reach __call literally', b'''<?php
        class A{public $x{get=>2;} function __call($m,$args){var_dump($m,$args);}}
        $a=new A;$a->{'$x::get'}(1);var_dump($a->{'x'});''')
    for body in ['trait T{public $x{get=>1;}}class A{use T;public $x;}',
                 'trait T{public $x;}class A{use T;public $x{get=>1;}}',
                 'trait T{public $x{get=>1;}}trait U{public $x{get=>1;}}class A{use T,U;}',
                 'class A{public readonly int $x {get=>1;}}',
                 'class A{function __construct(public readonly int $x {get=>1;}){}}']:
        diagnostics(body, ('<?php '+body).encode(), 255)


def setters():
    for visibility, locked, scope, operation in product(
            ['private', 'protected', 'public'], ['', 'readonly'], ['outside', 'child', 'owner'],
            ['$o->x=1;', 'unset($o->x);', '$r=&$o->x; $r=3;']):
        action = operation if scope == 'outside' else f'$o->{scope}($o);'
        compare_source(f'{visibility}(set) {locked} {scope} {operation}', f'''<?php
            class A{{public {visibility}(set) {locked} int $x;function owner($o){{{operation}}}}}
            class B extends A{{function child($o){{{operation}}}}}
            $o=new B;try{{{action}}}catch(Error $e){{echo $e->getMessage();}}var_dump($o);'''.encode())
    compare_source('foreach reference and direct reference use different checks', b'''<?php
        class A{public private(set) int $x=1;} $a=new A;
        try{$r=&$a->x;}catch(Error $e){echo $e->getMessage(),PHP_EOL;}
        foreach($a as &$r){$r=5;}unset($r);var_dump($a->x);''',
        b'Cannot indirectly modify private(set) property A::$x from global scope\nint(5)\n')
    for body in ['class A{public private(set) $x;}', 'class A{private protected(set) int $x;}',
                 'class A{private(set) protected(set) int $x;}',
                 'class A{public private(set) int $x;}class B extends A{public int $x;}',
                 'class A{public protected(set) int $x;}class B extends A{public private(set) int $x;}',
                 'class A{public int $x;}class B extends A{public protected(set) int $x;}']:
        diagnostics(body, ('<?php ' + body).encode(), 255)


def readonly():
    diagnostics('readonly step errors keep the operand failure as the previous exception', b'''<?php
        class Box { function __construct(public readonly mixed $item){} }
        $a=new Box(new stdClass);$b=new Box([]);
        try{$a->item++;}catch(Throwable $e){echo $e;}
        try{--$b->item;}catch(Throwable $e){echo $e;}
        try{$a->item+=1;}catch(Throwable $e){var_dump($e->getMessage(),$e->getPrevious());}''')
    compare_source('unpacked and first-class clone apply updates after the hook', b'''<?php
        class C {public int $n=1; function __clone(){$this->n++;}}
        $x=new C; $copy=clone(...); $args=['withProperties'=>['n'=>'7'],'object'=>$x];
        var_dump(clone(...$args), $copy(...$args), call_user_func_array($copy,$args), $x);
        try {$copy($x,['n'=>[]]);} catch (Throwable $e) {echo $e;}''')
    compare_source('only positional clone omits the internal trace frame', b'''<?php
        class C {function __clone(){debug_print_backtrace();}}
        $x=new C; clone($x); clone(object:$x); clone($x,[]);
        $copy=clone(...); $copy($x); array_map($copy,[$x]);''')
    compare_source('parentheses choose which object receives __clone', b'''<?php
        class Item {function __clone(){echo 'item';}}
        class Box {public $v; function __construct(){$this->v=new Item;}
            function __clone(){echo 'box';} function __destruct(){echo 'drop';}}
        $a=clone (new Box)->v; echo ':'; $b=(clone (new Box))->v; echo '!';''',
        b'dropitem:boxdropdrop!')
    compare_source('clone snapshots its updates and assigns weakly even in strict mode', b'''<?php
        declare(strict_types=1);
        class X { function __construct(public public(set) readonly int $n){}
            function __clone(){ global $updates; $updates=null; $this->n=2; } }
        $x=new X(1); $updates=['n'=>'3']; $y=clone(withProperties:$updates,object:$x);
        var_dump($x->n,$y->n,$updates);''')
    compare_source('only a nonempty update list leaves untouched readonly offsets writable once', b'''<?php
        class X {public $a; function __construct(public public(set) readonly int $n){} }
        $x=new X(1);
        foreach ([clone $x, clone($x,[]), clone($x,['a'=>0]), clone($x,['n'=>2])] as $y) {
            foreach ([3,4] as $value) {try {$y->n=$value;} catch(Error $e){echo 'locked';} var_dump($y->n);}
        }''')
    compare_source('a failed clone hook leaves readonly permission on an escaped clone', b'''<?php
        class X { function __construct(public public(set) readonly int $n){}
            public int $a { set { global $escaped; $escaped=$this; throw new Exception; } } }
        $x=new X(1); try {clone($x,['a'=>4]);} catch(Exception $e) {}
        try {$escaped->n=2;} catch(Error $e) {echo $e->getMessage();} var_dump($escaped->n);''')
    diagnostics('clone property type failure includes both arguments', b'''<?php
        class X {public int $n=1;} clone(new X,['n'=>[]]);''', 255)
    compare_source('readonly object references detach on replacement', b'''<?php
        class Box{function __construct(public readonly object $value){}}
        function change(&$v){$v->n++;$v=new stdClass;}
        $b=new Box(new stdClass);$r=&$b->value;$r->n=4;$r=new stdClass;
        change($b->value);var_dump($b->value->n,$r===$b->value);''', b'int(5)\nbool(false)\n')
    compare_source('only a successful clone write consumes the allowance', b'''<?php
        final readonly class C{function __construct(public int $x){}
            function set($v){$this->x=$v;}
            function __clone(){try{$this->set('bad');}catch(TypeError $e){echo $e->getMessage();}
                $this->set(2);try{$this->set(3);}catch(Error $e){echo $e->getMessage();}}}
        $a=new C(1);$b=clone $a;try{$a->__clone();}catch(Error $e){echo $e->getMessage();}
        var_dump($a->x,$b->x);''')
    compare_source('readonly initialization uses protected setter scope', b'''<?php
        class Base{public readonly int $x;}class Child extends Base{function init(){$this->x=3;}}
        $o=new Child;try{$o->x=2;}catch(Error $e){echo $e->getMessage();}
        $o->init();try{$o->init();}catch(Error $e){echo $e->getMessage();}var_dump($o->x);''')
    for body in ['class A{public readonly $x;}', 'class A{public readonly int $x=1;}',
                 'class A{readonly readonly int $x;}', 'class A{readonly function f(){}}',
                 'class A{readonly const X=1;}', 'class A{public readonly static int $x;}',
                 'class A{public readonly int $x;}class B extends A{public int $x;}',
                 'class A{public int $x;}class B extends A{public readonly int $x;}',
                 'readonly class A{}class B extends A{}', 'class A{}readonly class B extends A{}',
                 'trait T{public int $x;}readonly class A{use T;}']:
        diagnostics(body, ('<?php ' + body).encode(), 255)


def enums():
    diagnostics('trace distinguishes cases from ordinary objects', b'''<?php
        enum E:int {case X=1;}
        function fail($x,$y) {throw new Exception;}
        fail(E::X,new stdClass);''', 255)
    for body in ['interface I{} class A implements I,i{}', 'interface I{} interface J extends I,I{}',
                 'abstract class A {abstract function f() {}}', 'interface I {function f() {}}',
                 'class A {static\npublic\nstatic function f() {}}', 'class A {public static const X=1;}',
                 'class A {abstract const X=1;}']:
        diagnostics(body, ('<?php ' + body).encode(), 255)
    for strict, (kind, value), method, arg in product(
            [0, 1], [('int', '1'), ('string', "'1'")], ['from', 'tryFrom'],
            ['1', '1.5', "'1'", "'01'", "'bad'", 'true', 'false', 'null', '[]']):
        diagnostics(f'enum {strict} {kind} {method}({arg})', f'''<?php declare(strict_types={strict});
            enum E:{kind}{{case A={value};}}
            try{{var_dump(E::{method}({arg}));}}catch(Throwable $e){{echo get_class($e),$e->getMessage();}}'''.encode())
    compare_source('duplicate backing values survive listing but fail lookup', b'''<?php
        enum E:int{case A=1; case B=1;}
        $a=E::cases();var_dump($a[0]->value,$a[1]->value,$a[0] === $a[1]);
        try{var_dump(E::A);}catch(Error $e){echo $e->getMessage();}
        try{var_dump(E::tryFrom(1));}catch(Error $e){echo $e->getMessage();}
        var_dump(E::cases()[1] === $a[1]);''')
    compare_source('internal enums share case objects without the final flag', br'''<?php
        enum User {case A;}
        foreach([User::class,RoundingMode::class,Random\IntervalBoundary::class,PropertyHookType::class,
                 Uri\UriComparisonMode::class,Uri\WhatWg\UrlValidationErrorType::class] as $name){
            $r=new ReflectionEnum($name);
            var_dump($r->isFinal(),$r->getModifiers(),$r->getInterfaceNames(),$r->isBacked());
            foreach($name::cases() as $case){
                var_dump($case->name,$case===$r->getCase($case->name)->getValue(),unserialize(serialize($case))===$case);
            }
        }
        var_dump(RoundingMode::HalfOdd->cases(),(new ReflectionFunction(Random\IntervalBoundary::cases(...)))->getExtensionName());''')
    compare_source('unit handles follow access, backed handles follow declaration', b'''<?php
        enum U{case A;case B;} enum E:int{case A=1;case B=2;}
        var_dump(spl_object_id(U::B),spl_object_id(U::A),spl_object_id(E::B),spl_object_id(E::A));
        var_dump(enum_exists('u'),class_exists('E'),interface_exists('UnitEnum'),E::B===E::FROM(2));
        $a=E::cases();unset($a[0]);var_dump(E::cases()[0]===constant('E::A'));
        try{foreach(E::A as &$v){}}catch(Error $e){echo $e->getMessage();}''')
    for body in ['enum E{case X=1;}', 'enum E:int{case X;}', 'enum E{public $x;}',
                 'enum E{function __get($name){}}', 'enum E{function cases(){}}',
                 'enum E implements UnitEnum{}', 'class E implements UnitEnum{}',
                 'enum E{case X;case X;}', 'enum E{}class C extends E{}']:
        diagnostics(body, ('<?php ' + body).encode(), 255)


def class_constants():
    for hint, value in product(['int', 'float', 'int|string', '?array', 'true', 'mixed'],
                               ['1', '2.5', "'3'", 'false', 'true', 'null', '[1,2]']):
        compare_source(f'delayed {hint} from {value}', f'''<?php
            class T{{public const {hint} X=INPUT; const OTHER=5;}}
            define('INPUT',{value});var_dump(T::OTHER, defined('T::MISSING'));
            try{{var_dump(defined('T::X'));}}catch(Throwable $e){{echo $e->getMessage();}}
            try{{var_dump(T::X);}}catch(Throwable $e){{echo $e->getMessage();}}
            try{{new T;}}catch(Throwable $e){{echo $e->getMessage();}}'''.encode())
    compare_source('identical trait constant and multiple declarations', b'''<?php
        trait T{const int A=1;}class X{use T;const int A=1,B=2;}
        var_dump(X::A,X::B);''')
    compare_source('narrow static union and use inherited parent type', b'''<?php
        class A{const static|int X=0;}class B extends A{const int X=1;}
        class C extends B{const parent Y=OBJ;}define('OBJ',new B);var_dump(C::X,C::Y);''')
    for name, body in {
        'literal before echo': 'echo 1; class T{const int A="42";}',
        'callable constant': 'class T{const callable A="strlen";}',
        'final interface constant': 'interface I{final const X=0;}class T implements I{const X=1;}',
        'constant visibility': 'class P{protected const X=1;}class Q extends P{private const X=2;}',
        'widened constant': 'class P{const int X=1;}class Q extends P{const int|string X=1;}',
        'missing constant type': 'class P{const mixed X=1;}class Q extends P{const X=1;}',
        'late static promise': 'class P{const static|int X=1;}class Q extends P{const self|int X=1;}',
        'trait constant conflict': 'trait T{const int C=1;}trait U{const int C=2;}class Q{use T,U;}',
        'duplicate constant': 'class T{const int A=1,A=2;}',
    }.items():
        diagnostics(name, ('<?php\n'+body).encode(), 255)


def intersections():
    for source in ['class A{function f():static|self{return 1;}} class B extends A{} (new B)->f();',
                   'class T{function f():?self{return 1;}} (new T)->f();',
                   'function f(int|float $x=null){}f([]);', 'function f(\n A&B $x=null){} f(1);',
                   'class A{function __construct(public int $x=null){}}',
                   'function f($a,\n int $b,\n bool $c){} f(1,[],true);',
                   'class P{function f():A{}}class Q extends P{function f():B{}}',
                   'class P{function f():A{}}class Q extends P{function f():int{}}']:
        diagnostics(source, ('<?php ' + source).encode(), 255)
    prelude = b'''<?php interface A{} interface B{} class Both implements A,B{}
        class Left implements A{} class Right implements B{} class Other{} '''
    for hint in ['A&B', '(A&B)|null', 'Other|(B&A)', '(A&B)|int']:
        compare_source(hint, prelude + f'''
            function take({hint} $v){{return $v;}} function give($v): {hint} {{return $v;}}
            class Box{{public {hint} $x;}} $b=new Box;
            foreach([new Both,new Left,new Right,new Other,null,'12'] as $v){{
                try{{var_dump(take($v)===$v);}}catch(TypeError $e){{echo $e->getMessage();}}
                try{{var_dump(give($v)===$v);}}catch(TypeError $e){{echo $e->getMessage();}}
                try{{$b->x=$v;var_dump($b->x===$v);}}catch(TypeError $e){{echo $e->getMessage();}}
            }}'''.encode())
    compare_source('intersection followed by reference', prelude + b'''
        function replace(A&B &$x){$x=new Left;} $x=new Both;replace($x);echo $x::class;''', b'Left')
    compare_source('invariant spelling and private redeclaration', prelude + b'''
        class P{public A&B $x;private A $y;function __construct(int $x){}}
        class Q extends P{public B&A $x;public B $y;function __construct(string $x){}}
        $q=new Q('x');$q->x=new Both;echo $q->x::class;''', b'Both')
    for name, body in {
        'property widening': 'class P{public A&B $x;}class Q extends P{public A $x;}',
        'property narrowing': 'class P{public A $x;}class Q extends P{public A&B $x;}',
        'parameter narrowing': 'class P{function f(A $x){}}class Q extends P{function f(A&B $x){}}',
        'return widening': 'class P{function f(): A&B{}}class Q extends P{function f(): A{}}',
        'interface widening': 'interface P{function f(): A&B;}interface Q extends P{function f(): A;}',
        'extra DNF arm': 'class P{function f(): (A&B)|null{}}class Q extends P{function f(): (A&B)|Other|null{}}',
    }.items():
        diagnostics(name, prelude + body.encode(), 255)


def composition():
    diagnostics('anonymous interface failure lists only three missing methods', b'''<?php
        interface I { function a(); function b(); function c(); function d(); }
        new class implements I {};''', 255)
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

    for parents, method, status in [('Wrap, Narrow', '', 0), ('Narrow, Wrap', '', 255),
                                    ('Narrow, Wrap', 'function Apply($v);', 0)]:
        diagnostics(f'inherited signatures {parents} {method}', f'''<?php
            interface Wide {{ function apply($v); }}
            interface Wrap extends Wide {{}}
            interface Narrow {{ function APPLY(int $v); }}
            interface Combined extends {parents} {{ {method} }} echo 'ok';'''.encode(), status)
    diagnostics('literal array scope fails before execution',
                b'<?php echo "before"; var_dump([1,2]::class);', 255)
    diagnostics('variable array scope fails at runtime',
                b'<?php $a=[1,2]; echo "before"; var_dump($a::class);', 255)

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
    compare_source('declared traits preserve spelling but aliases use lowercase lookup keys', b'''<?php
        var_dump(get_declared_traits()); trait First {} trait Second {} class A {}
        class_alias(First::class, 'MixedCase'); class_alias(A::class, 'Other');
        var_dump(get_declared_traits(),function_exists('get_declared_traits'));''')
    compare_source('the first path to a shared trait method sets finality', b'''<?php
        trait T {function f(){}}
        trait L {use T {f as final;}} trait R {use T;}
        class A {use L,R;} class B {use R,L;}
        var_dump((new ReflectionMethod(A::class,'f'))->isFinal(),(new ReflectionMethod(B::class,'f'))->isFinal());''')
    compare_source('a later trait supplies both the alias body and its attributes', b'''<?php
        class A {use T { f as other; }}
        var_dump((new A)->other(),(new ReflectionMethod(A::class,'other'))->getAttributes()[0]->getName());
        trait T {#[Example] function f(){return [__CLASS__,__TRAIT__];}}''')
    compare_source('trait alias keeps lexical names', b'''<?php
        trait T { function f(){var_dump(__TRAIT__,__CLASS__,__METHOD__,__FUNCTION__,static::class);} }
        class A {use T {f as other;}} class B extends A {} (new B)->other();''')
    compare_source('trait constants belong to the consuming class', br'''<?php
        trait Example {const N=42;} class A {use Example; const M=self::N;}
        var_dump(\defined('Example::N'),A::N,A::M);
        try {echo example::N;} catch(Error $e) {echo $e->getMessage();}
        try {echo \constant('example::N');} catch(Error $e) {echo $e->getMessage();}''')
    compare_source('a visibility modifier turns reserved modifiers into aliases', b'''<?php
        trait T {function f(){return 1;}}
        class A {use T {f as public static; f as public abstract;}}
        var_dump(get_class_methods('A'));''')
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


def lifetime():
    prefix = b'''<?php class X {
        public $p;
        function __construct(public $n) {}
        function __destruct() {echo $this->n;}
    } '''
    cases = product(['', '$c=$a;', '$c=$b;', '$c=&$b;', '$c=clone $a;', '$a->p=$b;',
                     '$b->p=$b;', '$c=[$a,$b];'],
                    ['', 'unset($a);', 'unset($b);', 'unset($a,$b);', '$a=new X(3);', '$b=new X(3);'])
    for count, (share, drop) in enumerate(cases, 1):
        source = prefix + f'$a=new X(1);$b=new X(2);{share}{drop}echo 0;'.encode()
        if error := mismatch(f'lifetime-{count}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{count} destructor comparisons passed')
    for alias, order in [(b'$c=$b;', b'21'), (b'$c=&$b;', b'12')]:
        compare_source('discarded alias changes shutdown order',
                       prefix + b'$a=new X(1);$b=new X(2);' + alias + b'unset($c);', order)
    compare_source('calling a destructor explicitly does not cancel it',
                   prefix + b'$a=new X(1);$a->__destruct();echo 0;', b'101')
    compare_source('locals and nested array cleanup', prefix + b'''
        function go(){ $a=new X(1);$b=new X(2); } go(); echo 0;
        $x=[new X(3),new X(4)];unset($x);echo 5;''', b'120345')
    compare_source('resurrection only runs the destructor once', b'''<?php
        class X {function __destruct(){echo 'D';$GLOBALS['saved']=$this;}}
        $x=new X;unset($x);echo spl_object_id($saved);unset($saved);echo 'E';''', b'D1E')
    diagnostics('fatal before global shutdown', prefix + b'$a=new X(1); $a->missing();', 255)
    diagnostics('private destructor at shutdown', b'<?php class X{private function __destruct(){}}$x=new X;')
    diagnostics('private destructor on unset', b'<?php class X{private function __destruct(){}}$x=new X;unset($x);', 255)


def magic():
    for strict, result, clone in product([0, 1], ['7', "'7'", "'bad'", 'null'], ['', '$o=clone $o;']):
        compare_source(f'unset getter {strict} {result} {clone}', f'''<?php declare(strict_types={strict});
            class T{{public int $x;function __get($n){{echo 'G';return {result};}}
                function __isset($n){{echo 'I';return true;}} function __unset($n){{echo 'U';}}}}
            class B extends T{{}} $o=new B;
            try{{var_dump($o->x);}}catch(Error $e){{echo $e->getMessage();}}
            unset($o->x);{clone}unset($o->x);var_dump(isset($o->x));
            try{{var_dump($o->x);}}catch(Error $e){{echo $e->getMessage();}}
            $o->x=1;var_dump($o->x);'''.encode())
    compare_source('property coercion keeps the source and prefers an exact match', b'''<?php
        class S{function __toString(){echo 'C';return '42';}}
        class T{public string $x;public S|string $y;} $o=new T;$s=new S;
        var_dump($o->x=$s,$o->x,$s instanceof S);$o->y=$s;var_dump($o->y===$s);''')
    compare_source('throwing string conversion leaves the old value intact', b'''<?php
        class S{function __toString(){throw new Exception('stop');}}
        class T{public string $x='old';} $o=new T;try{$o->x=new S;}catch(Exception $e){echo $e->getMessage();}
        var_dump($o->x);''')
    diagnostics('unset creates only missing intermediate dynamic properties', b'''<?php
        class A { public ?array $typed; }
        $a=new A; unset($a->direct, $a->nested[1], $a->typed[1]); var_dump($a);''')
    compare_source('property overloading and visibility', b'''<?php
        class Box {
            private $hidden=3; private array $items=[];
            function __get(string $name): mixed {echo 'G',$name;return $this->items[$name];}
            function __set(string $name, int $value): void {echo 'S',$name;$this->items[$name]=$value;}
            function __isset($name): bool {echo 'I',$name;return isset($this->items[$name]);}
            function __unset($name): void {echo 'U',$name;unset($this->items[$name]);}
        }
        $x=new Box; $x->hidden='4'; $x->zero=0;
        var_dump($x->hidden,isset($x->zero),empty($x->zero),empty($x->absent));
        unset($x->hidden);var_dump(isset($x->hidden),$x);''')
    compare_source('one read and one write per increment', b'''<?php
        class A{function __get($n){echo 'G';return 4;}function __set($n,$v){echo 'S',$v;}}
        $a=new A;var_dump($a->x++,++$a->y);$a->z+=3;''')
    diagnostics('recursion guard is per property', b'''<?php
        class X {function __get($key){echo $key;if($key==='a')return $this->b;return $this->$key;}}
        $x=new X;var_dump($x->a);''')
    compare_source('inherited magic calls preserve spelling and scope', b'''<?php
        class A {private function hidden(){}
            function __call($name,$args){return [__METHOD__,$name,$args];}
            static function __callStatic($name,$args){return [static::class,$name,$args];}
            function __invoke(int $x){return $x+2;}}
        class B extends A {} $b=new B; var_dump($b->hidden(),$b->NoSuch(1,'abc'),B::NoSuch(4),$b('3'));''')
    diagnostics('string conversion resumes in argument order', b'''<?php
        class X {function __construct(public $s){} function __toString(){echo $this->s;return $this->s;}}
        $x=new X('x'); $y=new X('xyx'); $f='strrev';
        var_dump(trim($y,$x),strpos($y,$x),explode($x,$y),implode($x,[1,2]),$f($y));
        var_dump(trim(null,$x),$x,$y);
        try {trim([], $x);} catch(TypeError $e){echo $e->getMessage();}''')
    diagnostics('join observes references at conversion time', b'''<?php declare(strict_types=1);
        class X {function __toString(){global $n; ++$n; echo 'C'; return implode('', ['X',$n]);}}
        $n=1; $x=new X; $a=[&$n,$x,&$n,$x,&$n];
        var_dump(implode('-', $a), $n, join([$x,[],false,$x]), $a[1]===$x);
        var_dump(implode(':',[new Exception('E'),$x]));''')
    for expr in ['trim(123,$x)', 'trim(123,characters:$x)', 'rtrim(123,$x)', 'strpos(123,$x)', 'explode(1,$x)',
                 'implode("-",[1,$x,2])', 'join([$x])']:
        diagnostics(expr, b'''<?php
            class X {function __toString(){throw new Exception('stop');}}
            function f($x){''' + expr.encode() + b''';} f(new X);''', 255)
    diagnostics('strict builtin skips Stringable', b'''<?php declare(strict_types=1);
        class X {function __toString(){echo 'unexpected';return 'x';}}
        trim(new X);''', 255)
    compare_source('only direct strlen omits its frame during string conversion', br'''<?php
        class X {function __toString(){debug_print_backtrace();return "a\0Z";}}
        $x=new X; $length='strlen';
        var_dump(strlen($x),$length($x),strtoupper($x),bin2hex($x));
        try {str_increment(false);} catch(ValueError $e){echo $e->getTraceAsString();}''')
    compare_source('instanceof resolves relative names against the bound scope', b'''<?php
        class A {} class B extends A {}
        function folded(){return 0 instanceof self;}
        $f=function($x){return [$x instanceof Self,$x instanceof PARENT,$x instanceof static];};
        var_dump(folded(),$f->call(new B,new A),$f->call(new B,new B));
        try{$f->call(new A,new B);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('implicit Stringable and weak argument conversion', b'''<?php
        class X {function __toString(){return 123;}}
        function f(string $s, Stringable $x){var_dump($s,$x instanceof Stringable);}
        $x=new X;echo $x,'a'.$x;var_dump((string)$x,interface_exists('Stringable'));f($x,$x);var_dump($x);
        var_dump($x=='123',$x==='123','120'<=>$x,$x>'124');''')
    compare_source('debug view leaves real properties intact', b'''<?php
        class A {private $secret=3;function __debugInfo(){return ['safe'=>42,7];}}
        $x=new A; var_dump($x); print_r($x); var_dump((array)$x);''')
    diagnostics('null debug view', b'<?php class C{function __debugInfo(){return null;}}var_dump(new C);')
    diagnostics('empty view prints even when the deprecation handler throws', b'''<?php
        class C {function __debugInfo(){return null;}}
        set_error_handler(function(){echo 'handler';throw new Exception;});
        try {print_r(new C);} catch(Throwable $e){echo 'caught';}''')
    for body in [
        'class X{function __toString(){return [];}} echo new X;',
        'class X{function __set($n,int $v){}} $x=new X;$x->p=[];',
        'class X{function __get(){}}', 'class X{function __get(int $n){}}',
        'class X{function __callStatic($name,$args){}}', 'class X{function __destruct():void{}}',
        'class X{function __isset($n):int{}}', 'class X implements Stringable{}',
        'class X{} $x=new X;$x();',
    ]:
        diagnostics(body, ('<?php\n'+body).encode(), 255)


def iterators():
    compare_source('clones share storage but start at the first key', b'''<?php
        $a=['a'=>1,4=>2];$i=new ArrayIterator($a);$i->next();$c=clone $i;$d=clone $c;
        $d->append(3);var_dump($i->key(),$c->key(),$d,count($i),$a);
        unset($i,$c);foreach($d as $k=>&$v){$v+=10;echo $k,$d->current();}
        var_dump($d->getArrayCopy(),(array)$d,$d->valid(),$d->key());''')
    compare_source('seek below zero preserves position, past the end exhausts it', b'''<?php
        $i=new ArrayIterator([3,4]);$i->next();
        foreach([-1,2] as $n)try{$i->seek($n);}catch(OutOfBoundsException $e){var_dump($i->key());}
        $i->append(5);var_dump($i->current());foreach($i as $v){echo $v;$i->next();}''',
        b'int(1)\nNULL\nint(5)\n35')
    aggregate = b'''<?php class A implements IteratorAggregate {
        function getIterator():Traversable{echo 'G';return new ArrayIterator([1,2]);}
        function __destruct(){echo 'D';'''
    compare_source('aggregate dies before the first item', aggregate + b'''} }
        foreach(new A as $v)echo $v;echo 'E';''', b'GD12E')
    compare_source('throwing destructor prevents a nonempty loop', aggregate + b'''throw new Exception;} }
        try{foreach(new A as $v)echo $v;}catch(Exception $e){echo 'E';}''', b'GDE')
    iterator = b'''<?php
        class I implements Iterator {
            public $n=0;
            function rewind():void{echo 'R';$this->n=0;}
            function valid():bool{echo 'V';return $this->n<2;}
            function current():mixed{echo 'C';return 3+$this->n;}
            function key():mixed{echo 'K';return 'k'.$this->n;}
            function next():void{echo 'N';$this->n++;}
        }'''
    compare_source('iterator_count skips both key and current', iterator + b'''
        $i=new I;echo iterator_count($i);echo count(iterator_to_array($i,preserve_keys:false));''',
        b'RVNVNV2RVCNVCNV2')
    compare_source('unpacking reads the value before the argument name', iterator + b'''
        class A {function run($k1,$k0){echo $k1,$k0;}}(new A)->run(...new I);''', b'RVCKNVCKNV43')
    diagnostics('traversable reference warnings use parameter positions', b'''<?php
        function g(){yield 'b'=>2;yield 'a'=>1;yield 'x'=>3;yield 'y'=>4;}
        function f(&$a,&$b,&...$tail){var_dump($a,$b,$tail);}f(...g());''')
    diagnostics('reference variadic with positional and named items', b'''<?php
        function g(){yield 1;yield 2;yield 'x'=>3;yield 'y'=>4;}
        function f(&...$args){var_dump($args);}f(...g());''')
    for body in ['var_dump(...[]);', 'var_dump(3,...[1,"a"=>2]);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    compare_source('numeric string keys collide when collected but append when spread', iterator + b'''
        class N extends I{function key():mixed{return "3";}}
        $i=new N;var_dump(iterator_to_array($i),[8,...$i]);
        $a=new ArrayIterator(['x'=>4,5=>3]);var_dump(['x'=>1,...$a],iterator_count($a),$a->valid());''')
    compare_source('bad spread keys throw only when fetched', iterator + b'''
        class B extends I{function key():mixed{return false;}}
        $i=new B;try{var_dump([...$i]);}catch(Error $e){echo $e->getMessage();}
        var_dump(iterator_to_array($i,false));''')
    compare_source('variable spread errors are catchable', b'''<?php $a=42;
        try{var_dump([...$a]);}catch(Error $e){echo $e->getMessage();}''')
    for body in ['echo 1;try{var_dump([...42]);}catch(Error $e){echo 2;}',
                 'iterator_count(1);','iterator_to_array([],[]);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    compare_source('iterator skips key without a key destination', iterator + b'''
        $i=new I;foreach($i as $v)echo $v;foreach($i as $k=>$v){echo $k,$v;break;}''',
        b'RVC3NVC4NVRVCKk03')
    compare_source('key exceptions preserve both loop variables', iterator + b'''
        class F extends I {function key():mixed{echo 'K';throw new Exception;}}
        $k=7;$v=8;try{foreach(new F as $k=>$v){}}catch(Exception $e){echo $k,$v;}''', b'RVCK78')
    compare_source('aggregate hands traversal to a separate iterator', iterator + b'''
        interface Items extends IteratorAggregate {}
        class A implements Items, Countable {
            function getIterator():Traversable{echo 'G';return new I;}
            function count($size=2):int{return $size;}
        }
        function walk(iterable $a){foreach($a as $k=>$v)echo $k,$v;}
        $a=new A;walk($a);$c=count(...);var_dump($a instanceof Traversable,is_iterable($a),is_countable($a),count($a),$c($a));
        try{foreach($a as &$v){}}catch(Error $e){echo $e->getMessage();}''')
    compare_source('aggregate cannot return itself', b'''<?php
        class A implements IteratorAggregate{function getIterator():Traversable{return $this;}}
        try{foreach(new A as $x){}}catch(Exception $e){echo $e->getMessage();}''')
    diagnostics('count return type notice', b'<?php class A implements Countable {function count(){return 2;}}echo count(new A);')
    diagnostics('a tentative void contract still permits a result', b'''<?php
        class X implements SplObserver {function update(object $s): int{return 42;}}
        var_dump((new X)->update(new stdClass));''')
    compare_source('observer parameters can widen and returns can narrow', b'''<?php
        class X implements SplObserver {function update(object $x): never {throw new Exception;}}
        var_dump(new X instanceof SplObserver, get_class_methods(SplSubject::class));''')
    for body in ['Iterator{}', 'Iterator,IteratorAggregate{}', 'Traversable{}', 'Countable{}',
                 'SplSubject{}', 'SplObserver{}', 'SplObserver{function update(&$s):void{}}',
                 'SplObserver{#[ReturnTypeWillChange] function update(int $s){}}',
                 'Countable{private function count():int{return 1;}}',
                 'Countable{static function count():int{return 1;}}',
                 'Countable{function count($n):int{return 1;}}']:
        diagnostics(body, ('<?php class A implements '+body).encode(), 255)


if __name__ == '__main__':
    diagnostics('discarding reset skips the fetch of the first initialized property', b'''<?php
        class C { public int $a; private $b = 2; protected $c = 3; }
        $o = new C;
        reset($o);
        var_dump(next($o), key($o));
        $first = reset($o);
        var_dump($first, next($o), key($o));''')
    compare_source('write through a call result without repeating the call', b'''<?php
        class Box { public $n=1,$data=[]; function get(){echo 'g';return $this;} }
        function pick($b){echo 'p';return $b;}
        $b=new Box;$f=fn()=>$b;$key='n';
        $b->get()->data[]=9;
        var_dump(pick($b)->$key+=2,$f()->n++,$b->get()->data[1]??=4,$b);''')
    for key in ['$$s', '${$s}', '${pick($s)}']:
        compare_source('static property name across ??= '+key, ('''<?php
            function pick($s){echo $s;return $s;} class A{public static $a;public static $b;}
            $s='a'; A::''' + key + ''' ??= ($s='b'); var_dump(A::$a,A::$b);
            $r=&A::$$s;$r=42;var_dump(isset(A::$$s),A::$b);''').encode())
    compare_source('coalesce through a method reference and separate copied arrays', b'''<?php
        class A{public $x=[];function &get(){echo 'get';return $this->x;}}
        $a=new A;$a->get()[0] ??= [1];$b=$a->x;$b[0][1] ??= 2;var_dump($a->x,$b);''')
    diagnostics('append has no readable offset even in a dead branch', b'<?php if(false){$a[] ??= 1;}', 255)
    diagnostics('missing static name warns twice', b'<?php class A{} A::$$missing ??= 1;', 255)
    diagnostics('unset only warns for the intermediate null offset', b'''<?php
        const K=null; $k=null; $a=[''=>[''=>1]];
        unset($a[$k][K]);var_dump($a);unset($a[$k]);var_dump($a);''')
    for parent, child in [('public static final int', 'public int'), ('public static int', 'public int'),
                          ('public int', 'public static int'), ('public static int', 'public static string'),
                          ('protected static int', 'public static private(set) int')]:
        diagnostics(f'property override {parent} to {child}',
                    f'<?php class A{{{parent} $x;}}class B extends A{{{child} $x;}}'.encode(), 255)
    compare_source('a final static field remains writable through its subclass', b'''<?php
        trait T{public static final int $x=1;}class A{use T;}class B extends A{}
        B::$x=7;var_dump(A::$x,(new ReflectionProperty(B::class,'x'))->isFinal());''')
    diagnostics('static property errors use the declared spelling', b'''<?php
        class Example{} foreach(['eXAMPLE','stdclass','NoSuchClass'] as $class){
            try{echo $class::$missing;}catch(Error $e){echo $e->getMessage();}
        }''')
    compare_source('discarding print_r can change object ordering', b'''<?php
        class C{public int $x;} $a=new C;$b=new C;$b->x=1;
        var_dump($a<=>$b,$a<$b);print_r($a,true);var_dump($a<=>$b,$a<$b);''')
    compare_source('capture excludes debug callback output', br'''<?php
        class X{function __debugInfo(){echo 'side';return ['fake'=>"a\0b"];}}
        $x=new X;var_dump(print_r(return:true,value:$x),print_r($x));
        $p=print_r(...);var_dump($p(fn($a)=>$a,true));
        var_dump(array_map('print_r',[1,2],[true,false]));''')
    diagnostics('invalid print_r return flag', b'<?php print_r(1,[]);', 255)
    compare_source('substring lengths distinguish missing entries from null elements', br'''<?php
        class R {function __toString(){global $later;$later='changed';return 'X';}}
        $later='old';$replace=[new R,&$later];$f=substr_replace(...);
        var_dump($f(['a'=>'abc',7=>'def'],$replace,1,[null]));
        var_dump(substr_replace(length:null,offset:1,string:['abc'],replace:'X'));
        var_dump($f("a\0b",'!',PHP_INT_MIN,PHP_INT_MAX));''')
    compare_source('replacement order, sparse keys and live references', br'''<?php
        class X{function __toString(){global $y;$y='z';return 'a';}}
        $y='b';var_dump(str_replace([new X,&$y],['b','!'],'abz',$n),$n);
        var_dump(str_replace(['a','b'],['b','c'],'aba',$n),$n);
        $s=[-2=>"aA\0a",3=>'deleted','k'=>'aaa'];unset($s[3]);
        var_dump(str_ireplace(count:$n,subject:$s,replace:['Z'],search:['aa',"\0"]),$n,$s);''')
    for call in ['str_replace(1,[],2)', 'str_replace(1,[],2,$n)', 'str_ireplace(1,[],2)',
                 'str_replace(subject:2,search:1,replace:[])']:
        diagnostics('replacement trace '+call, ('<?php '+call+';').encode(), 255)
    compare_source('export runs getters and preserves duplicate private names', br'''<?php
        class A {private $x=2; public $y { get {echo 'read'; return 4;} }}
        class B extends A {private $x=3; public int $missing;}
        $a=["a\0"=>"\0'\xff\\"];
        foreach([new B,[$a,$a],new stdClass,new ArrayObject([1,'a'=>2]),new ArrayIterator([3])] as $v)
            var_dump(var_export(return:true,value:$v));''')
    diagnostics('throwing export getter', b'''<?php
        class A {public $x {get {throw new Exception;}}} var_export(new A,true);''', 255)
    diagnostics('recursive export cuts only the back edge', b'''<?php
        $a=[1];$a[]=&$a;var_dump(var_export($a,true));''')
    for body in ['$o?->p = 1;', '$o?->p += 1;', '$o?->p ??= 1;', '++$o?->p;', '$o?->p--;',
                 'unset($o?->p->q);', '$alias =& $o?->p;', 'function &read($o){return $o?->p;}',
                 'foreach ([1] as $o?->p) {}']:
        diagnostics('unreachable nullsafe write '+body, ('<?php echo "before"; if(false){\n'+body+'}').encode(), 255)
    for body in ['function change(&$arg){} change(arg:$o?->p);',
                 'class C{function change(&$arg){}} $c=new C;$c->change($o?->p);']:
        diagnostics('nullsafe reference argument '+body, ('<?php $o=null; '+body).encode(), 255)
    compare_source('runtime aliases preserve lexical spelling and share state', br'''<?php
        class A { public static $n=1; static function name(){return static::class;} }
        var_dump(class_exists('B')); class_alias('A','B'); class_alias('b','Second');
        B::$n++; $x=new Second; $name='\B';
        function accept(B $obj):Second{return $obj;}
        var_dump(B::class, $x::class, B::name(), A::$n, accept($x)===$x, $x instanceof $name,
            method_exists('Second','name'),property_exists('B','n'),get_class_vars('B'));''')
    compare_source('alias in parent and interface positions', b'''<?php
        class A{} interface I{} class_alias('A','B'); class_alias('I','J');
        class C extends B implements J {} $x=new C;
        var_dump($x instanceof I, $x instanceof J, get_parent_class($x), is_subclass_of('C','A'),
            is_subclass_of('C','B'),is_subclass_of('C','J'), is_subclass_of('B','A'));''')
    diagnostics('reserved names include the last namespace component', br'''<?php class_alias('stdClass','Foo\Int');''', 255)
    diagnostics('no implicit class at global scope', b'<?php get_class();', 255)
    diagnostics('no implicit parent at global scope', b'<?php var_dump(get_parent_class());')
    diagnostics('implicit parent uses the spelling of the declaration', b'''<?php
        class Original {} class Child extends original {function name(){var_dump(get_parent_class());}}
        (new Child)->name();''')
    compare_source('parent lookup keeps the requested class across autoload', br'''<?php
        class Original {} $name='\Child';
        spl_autoload_register(function($n){global $name; var_dump($n); $name=null; class Child extends original {}});
        var_dump(get_parent_class($name),$name,get_parent_class(new Child));''')
    for strict in (b'0', b'1'):
        compare_source('omitted class constant argument uses caller strictness '+strict.decode(),
                       b'<?php declare(strict_types='+strict+b''');
            spl_autoload_register(function($name){debug_print_backtrace();class B{const Y=9;}});
            function f(string $x=B::Y,$y=4){var_dump($x,$y);}
            f('given');
            try{f(y:7);}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('failed property writes leave their intermediate offsets in place', b'''<?php
        try { $a[][2]->field=3; } catch(Error $e) { echo $e->getMessage(); }
        var_dump($a);
        $obj=new stdClass;$a=[[$obj]];$a[0][0]->field=4;var_dump($obj);''')
    compare_source('static access freezes the field name before loading the default', b'''<?php
        class A { static $x=B::Y; static $y=3; }
        $field='x';$owner='A';
        spl_autoload_register(function($c){global $field,$owner;$field='y';$owner='Other';class B{const Y=9;}});
        var_dump($owner::$$field,$owner,$field);''')
    compare_source('reflection warns before loading the default it will overwrite', b'''<?php
        class A {static $x=B::Y;}
        spl_autoload_register(function($c){debug_print_backtrace();class B{const Y=9;}});
        $p=new ReflectionProperty(A::class,'x');$p->setValue(3);var_dump($p->getValue());''')
    compare_source('initializer autoload preserves the requested class and retries after an exception', b'''<?php
        class Target { public static $v = Source::VALUE; } $name='Target';
        spl_autoload_register(function($n){global $name; echo $n; $name='stdClass';
            static $first=true; if($first){$first=false; throw new Exception('first');}
            class Source {const VALUE=17;}});
        try {new Target;} catch(Exception $e){echo $e->getMessage();}
        $name='Target'; var_dump(new $name,Target::$v,$name);''')
    compare_source('array object iterators follow exchanged storage but clones keep their own', b'''<?php
        $a=new ArrayObject([1,2]);$b=clone $a;$i=$a->getIterator();$i->next();
        $old=$a->exchangeArray([7,8]);$i[0]=9;var_dump($old,$b,$i->current(),$a);
        unset($a);var_dump($i->getArrayCopy());''')
    compare_source('SPL subclasses keep property and storage views separate', b'''<?php
        class Items extends ArrayIterator {
            public $label='outside';
            function __construct(){parent::__construct(['label'=>'inside']);}
            function offsetGet(mixed $offset):mixed{return 'override';}
        }
        $a=new Items; $b=clone $a; $b[]=5;
        var_dump($a['label'],get_object_vars($a),(array)$a,json_encode($a),iterator_to_array($a));''')
    compare_source('inherited SPL flags respect shadowing', b'''<?php
        class A extends ArrayObject {const int STD_PROP_LIST=7;} class B extends A {}
        var_dump(B::ARRAY_AS_PROPS,B::STD_PROP_LIST,constant('B::STD_PROP_LIST'),defined('B::ARRAY_AS_PROPS'));''')
    diagnostics('an integer value alone cannot replace a typed SPL flag', b'''<?php
        class A extends ArrayObject {
            const STD_PROP_LIST=7;
        }''', 255)
    compare_source('SPL flags change projections independently from property access', b'''<?php
        class C extends ArrayObject {public $name='field';function __get($n){return 'magic';}}
        $x=new C(['name'=>'item','value'=>3],2);$view=$x->getIterator();$y=clone $x;
        $x->setFlags(65539);$x->value++;
        var_dump($x->name,$x->value,$x->getFlags(),$y->getFlags(),$view->getFlags(),
            (array)$x,json_encode($x),$x->getArrayCopy(),$view->value,$y->value);''')
    compare_source('SPL offset membership includes null while isset excludes it', b'''<?php
        $a=new ArrayObject(['x'=>null]);$a[null]=2;$a->offsetSet(null,3);
        var_dump($a->offsetExists('x'),isset($a['x']),count($a),(array)$a,
            defined('ArrayObject::STD_PROP_LIST'),constant('ArrayIterator::ARRAY_AS_PROPS'));''')
    compare_source('removing the current offset advances SPL iteration twice', b'''<?php
        foreach([new ArrayObject([1,2,3,4]),new ArrayIterator([1,2,3,4])] as $a){
            foreach($a as $k=>$v){echo $k;unset($a[$k]);}var_dump($a);}''')
    for ref in ['', '&']:
        access = f'''<?php
        class Box implements ArrayAccess {{
            public $n=2;
            function {ref}offsetGet($k): mixed {{echo 'get';var_dump($k);return $this->n;}}
            function offsetSet($k,$v): void {{echo 'set';var_dump($k,$v);$this->n=$v;}}
            function offsetExists($k): bool {{echo 'exists';var_dump($k);return $k!==false;}}
            function offsetUnset($k): void {{echo 'unset';var_dump($k);}}
        }} $a=new Box;
        '''
        diagnostics('offset after getter or method '+ref, (access+'''
            class Holder {
                public $box;
                public $view {get {echo 'view';return $this->box;}}
                function __get($name){echo $name;return $this->box;}
                function read(){echo 'read';return $this->box;}
            }
            $h=new Holder; $h->box=$a;
            var_dump($h->box['07'], $h->missing[false], $h->read()[null]);
            $h->view[]=5; unset($h->missing['07']); var_dump($a->n);
        ''').encode())
        for action in ["var_dump($a[1]++, ++$a[1]); $a[1]+=1;", "$r=&$a[1]; $r=7;",
                       "$f=function(&$v){$v=9;}; $f($a[1]);", "$a[]=3; unset($a['5']); $a[]+=2;",
                       "var_dump(isset($a['3']), empty($a[false]), $a['3']??8, $a[false]??8);",
                       "$a[new stdClass]=4; var_dump($a[[]], $a[null], $a[1.5]);"]:
            diagnostics('ArrayAccess '+ref+action, (access+action+'var_dump($a->n);').encode())
    for method in ['', 'function offsetSet(){}', 'function offsetGet(int $x): mixed{}']:
        diagnostics('ArrayAccess contract '+method, ('<?php class A implements ArrayAccess {'+method+'}').encode(), 255)
    for ref, operation in product(['', '&'], ['$r=&$a->list; $r[]=2;', '$a->list[]=2;',
            '$a->list[1]=2;', 'unset($a->list[0]);', '$r=2; $a->list=&$r;']):
        diagnostics('indirect '+ref+operation, f'''<?php
            class A {{private $data=[1]; function {ref}__get($key) {{echo 'read';return $this->data;}}
                function __set($key,$value) {{echo 'write';}}}}
            $a=new A; try {{{operation}}}catch(Error $e){{echo $e->getMessage();}} var_dump($a);'''.encode())
    compare_source('a child can add a reference return through a trait alias', b'''<?php
        class A {function get():int {return 0;}}
        trait T {private int $n=1; public function &slot():int{return $this->n;}}
        class B extends A {use T {slot as get;}}
        $b=new B; $r=&$b->get(); $r=8; $copy=$b->slot(); $copy=9; echo $b->get();''', b'8')
    compare_source('return a live array element and static local', b'''<?php
        class A {private $x=[1]; function &slot(){return $this->x[0];}
            static function &counter(){static $n=2; return $n;}}
        $a=new A; $r=&$a->slot(); $s=&A::counter(); $r=4; $s=7; echo $a->slot(),A::counter();''', b'47')
    diagnostics('binding a value result issues a notice', b'''<?php
        class A {function get(){return 1;}} $a=new A; $r=&$a->get();var_dump($r);''')
    for body in ['interface I{function &f();}class A implements I{function f(){}}',
                 'class A{final function &f(){}}class B extends A{function &f(){}}',
                 'class A{function &f():int{}}class B extends A{function &f():string{}}']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    iterators()
    compare_source('anonymous classes use source location, not allocation order', b'''<?php
        function make(){return new class {private $n=1;function who(){var_dump(__CLASS__,__METHOD__);}};}
        $other=new class{}; $a=make(); $b=make(); $a->who();
        var_dump($a,$a==$b,$a===$b,$a==$other,$a::class,$other::class);print_r($a);''')
    compare_source('anonymous class numbers are hexadecimal', b'<?php '+b'var_dump((new class{})::class);'*17)
    compare_source('nested constructor allocation order', b'''<?php
        $x=new class(new class{}) {function __construct($v){var_dump($v::class,$this::class);}};''')
    compare_source('nested interface and trait belong to the inner class', b'''<?php
        interface I{function foo();} trait T{function foo(){echo 4;}}
        class Outer {function make(){return new class implements I{use T;};}}
        $o=new Outer; $i=$o->make(); var_dump($o instanceof I,$i instanceof I); $i->foo();''',
        b'bool(false)\nbool(true)\n4')
    for kind in 'null bool int integer long float double numeric string array object scalar iterable countable'.split():
        compare_source('predicate '+kind, f'''<?php $f=is_{kind}(...);var_dump($f);
            foreach([null,false,42,2.5,'0','abc',[],new class{{}}] as $v){{var_dump(is_{kind}($v),$f($v));}}'''.encode())
    compare_source('object foreach is live even by value', b'''<?php
        $a=[1,2]; $o=(object)$a;
        foreach($a as $v){echo $v;if($v===1)$a[]=3;} echo ':';
        foreach($o as $v){echo $v;if($v===1)$o->extra=3;}''', b'12:123')
    compare_source('numeric keys become string properties and back', b'''<?php
        $o=(object)[1,2,'01'=>3,-4=>5];
        foreach($o as $k=>&$v){var_dump($k);$v++;} unset($v); var_dump((array)$o);''')
    compare_source('casts share references but separate nested array writes', b'''<?php
        $x=1;$a=['x'=>&$x,'y'=>[3]];$o=(object)$a;$o->x=2;$o->y[0]=5;
        $b=(array)$o;$b['x']=8;var_dump($x,$a,$o,$b);''')
    compare_source('null, scalar and object identity', b'''<?php
        $o=(object)false;var_dump((object)null,$o,$o===(object)$o,(object)'abc',(object)3.5);''')
    diagnostics('NaN object conversion', b'<?php var_dump((object)NAN);')
    lifetime()
    magic()
    typed_references()
    class_constants()
    enums()
    readonly()
    setters()
    property_hooks()
    parent_hooks()
    composed_hooks()
    hook_contracts()
    protected_prototypes()
    final_properties()
    reference_getters()
    intersections()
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
    compare_source('objects, class names and allow_string defaults', b'''<?php
        interface I{} trait T{} class A implements I{use T;} class B extends A{}
        foreach([new B,'B','A','I','T','Missing'] as $x){
            foreach(['B','A','I','T','Missing'] as $y){
                var_dump(is_a($x,$y),is_subclass_of($x,$y),is_a($x,$y,true),is_subclass_of($x,$y,false));
            }
        }''')
    compare_source('internal class and interface ancestry', b'''<?php
        foreach(['Generator','ArrayIterator','BackedEnum','RuntimeException','Exception','Throwable','Iterator'] as $x){
            foreach(['Iterator','Traversable','Countable','UnitEnum','Stringable','Throwable','Exception'] as $y){
                var_dump(is_subclass_of($x,$y));
            }
        }''')
    compare_source('class defaults ignore live statics and instance writes', b'''<?php
        class A {public $p=1;public static $s=2;public int $t;public static int $u;public $q=42;}
        class B extends A {public $z=3;public static $a=4;public $p=99;}
        $b=new B; $b->p=0; B::$s=50; var_dump(get_class_vars('B'),get_object_vars($b),B::$s);''')
    compare_source('class defaults use string conversion and enum slots', b'''<?php
        class A {public float $x=1;public function __toString(){return 'A';}}
        enum E:int{case A=1;} var_dump(get_class_vars(new A),get_class_vars('E'));''')
    compare_source('override on an abstract constructor and promoted property', b'''<?php
        abstract class A {public int $i; abstract function __construct(int $i);}
        class B extends A {#[Override] function __construct(#[Override] public int $i){}}
        var_dump((new B(42))->i);''')
    compare_source('trait aliases preserve spelling and omit visibility changes', b'''<?php
        trait Foo{function Bar(){} function Baz(){}} trait Nested{use Foo;}
        class A{use fOO{fOo::bAr as x; Bar as y; Baz as private;}}
        class B extends A{use Nested;} class C{use Foo,Foo;}
        foreach(['A','B','C'] as $name){$r=new ReflectionClass($name);
            var_dump($r->getTraitNames(),$r->getTraits(),$r->getTraitAliases());}''')
    compare_source('reflected type names are invisible to loose object comparison', b'''<?php
        class A{const int C=1; public string $b;public function f():?self{}}
        $r=new ReflectionClass('A');$x=$r->getReflectionConstant('C')->getType();$y=$r->getProperty('b')->getType();
        var_dump($x==$y,$x===$y,$x->getName(),$y->getName(),$x->isBuiltin());
        $t=$r->getMethod('f')->getReturnType();var_dump((string)$t,$t->allowsNull(),$t->isBuiltin());
        try{serialize($t);}catch(Exception $e){echo $e->getMessage();}''')
    compare_source('type lists preserve intersection arms and expand iterable only in unions', b'''<?php
        class A{public (X&Y)|int|null $x; public ?iterable $y;public iterable|string $z;}
        foreach((new ReflectionClass('A'))->getProperties() as $p){$t=$p->getType();
            var_dump((string)$t,$t->allowsNull());
            if($t instanceof ReflectionUnionType)foreach($t->getTypes() as $arm)var_dump($arm,(string)$arm);}''')
    compare_source('extension ownership follows registration rather than the exception hierarchy', b'''<?php
        $r=new ReflectionExtension('STANDARD');
        try{$r->__construct('missing');}catch(ReflectionException $e){echo $e->getMessage();}
        var_dump($r->getClasses()['AssertionError']->getExtensionName());
        foreach(['Error','ReflectionException','InvalidArgumentException'] as $name)
            var_dump((new ReflectionClass($name))->getExtension());
        enum E{case A;}var_dump((new ReflectionFunction(E::cases(...)))->getExtensionName());''')
    compare_source('native attributes distinguish a function from its invoke method', b'''<?php
        $m=(new ReflectionObject(assert_options(...)))->getMethod('__invoke');
        foreach([$m,new ReflectionFunction('assert_options'),new ReflectionFunction('date_sunset')] as $r){
            $a=$r->getAttributes(Deprecated::class)[0];
            var_dump($r->isDeprecated(),$a->getTarget(),$a->getArguments(),$a->newInstance());echo $a;
        }
        foreach((new ReflectionFunction('hash_equals'))->getParameters() as $p){
            $a=$p->getAttributes()[0];var_dump($a->getTarget(),$a->newInstance());
        }''')
    compare_source('invoke attributes adopt the method target after the closure dies', b'''<?php
        #[Attribute(Attribute::TARGET_FUNCTION)] class F {}
        #[F] function f(){} $r=new ReflectionMethod(f(...),'__invoke');
        $a=$r->getAttributes()[0];var_dump($a->getTarget());
        try{$a->newInstance();}catch(Error $e){echo $e->getMessage();}''')
    compare_source('native closure dumps use registered parameter names and references', b'''<?php
        $name='die';var_dump(die(...),$name(...),hash_equals(...),parse_str(...),array_multisort(...));
        try{$name([]);}catch(TypeError $e){echo $e;}''')
    compare_source('native invoke snapshots keep defaults after the closure dies', b'''<?php
        $f = (new ReflectionFunction('iterator_to_array'))->getClosure();
        var_dump($f(['key'=>42], false));
        $m = new ReflectionMethod($f, '__invoke'); unset($f);
        $p = $m->getParameters()[1]; unset($m);
        var_dump($p->isDefaultValueAvailable(), $p->getDefaultValue());
        echo $p->getDeclaringFunction();''')
    compare_source('generator reflection distinguishes the suspended caller from the executing child', b'''<?php
        class A{function stream($x){yield from child($x);}}
        function child($x){$x++;yield $x;}
        $g=(new A)->stream(4);$r=new ReflectionGenerator($g);
        var_dump($r->isClosed(),$r->getThis(),$r->getExecutingGenerator()===$g);
        foreach($g as $v){var_dump($r->getTrace(),$r->getTrace(2),$r->getExecutingGenerator());}
        var_dump($r->isClosed(),$r->getFunction());
        try{$r->getExecutingLine();}catch(ReflectionException $e){echo $e;}''')
    compare_source('a nested closure can inspect its running generator chain', b'''<?php
        $g=(function()use(&$g){$r=new ReflectionGenerator($g);
            yield from (function()use($r){
                var_dump($r->getTrace(),$r->getExecutingLine(),$r->getExecutingFile());yield;
            })();
        })();$g->valid();''')
    compare_source('reference wrappers retain the alias but their opaque IDs do not', b'''<?php
        $x=7;$a=[&$x];$r=ReflectionReference::fromArrayElement(key:0,array:$a);
        $id=$r->getId();unset($x);var_dump(strlen($id),$a['0']);
        try{ReflectionReference::fromArrayElement($a,'0');}catch(ReflectionException $e){echo $e;}
        var_dump($id===ReflectionReference::fromArrayElement($a,0)->getId());
        unset($r);var_dump(ReflectionReference::fromArrayElement($a,0));''')
    compare_source('enum property defaults retain their source operators in reflection', b'''<?php
        enum Key:int{case Code=17;}
        function f($name=Key::Code?->name,$number=Key::Code->value){}
        $f=new ReflectionFunction('f');echo $f;
        foreach($f->getParameters() as $p)var_dump($p->isDefaultValueConstant(),$p->getDefaultValue());''')
    compare_source('omitted property defaults construct before rejecting an ordinary object', b'''<?php
        class Message{function __construct(){echo "create";}function __get($k){echo "read";}}
        function f($v=(new Message)?->text){echo $v;}
        f('override');for($i=0;$i<2;$i++)try{f();}catch(Error $e){echo $e->getMessage();}''')
    compare_source('enum reflection coerces a named value but its closure uses caller strictness', b'''<?php
        declare(strict_types=1);enum E:int{case A=3;}
        $m=new ReflectionMethod(E::class,'from');$f=$m->getClosure();
        var_dump($m->invokeArgs(null,['value'=>'3'])===$f(value:3));
        try{$f('3');}catch(TypeError $e){echo $e;}
        try{$m->invoke(null,'4');}catch(ValueError $e){echo $e;}''')
    compare_source('enum methods report internal prototypes and an enum declaring class', b'''<?php
        enum E:int{case A=1; function f(){}}
        foreach((new ReflectionClass(E::class))->getMethods() as $m){
            var_dump($m->name,$m->getModifiers(),$m->isInternal(),$m->getDeclaringClass(),(string)$m->getReturnType());
            if($m->hasPrototype())var_dump($m->getPrototype());}''')
    compare_source('reflection reads duplicate backing values without validating the lookup map', b'''<?php
        enum E:int{case A=1;case B=1;}
        foreach((new ReflectionEnum(E::class))->getCases() as $c)var_dump($c->getBackingValue());
        try{var_dump(E::A);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('raw property errors trace the skipped hook with the original argument', b'''<?php
        declare(strict_types=1);class A{public int $x{get=>throw new Exception();set{echo 'called';}}}
        class B extends A{} $o=new B;$r=new ReflectionProperty(A::class,'x');
        try{$r->getRawValue($o);}catch(Error $e){echo $e;}
        try{$r->setRawValue($o,'42');}catch(Error $e){echo $e;}''')
    compare_source('reflected hook visibility and backing storage survive conversion to a closure', b'''<?php
        class C {protected int $x=2 {get=>$this->x+1;} private int $y=5 {get=>$this->y+1;}}
        $o=new C;
        foreach(['x','y'] as $name){$p=new ReflectionProperty(C::class,$name);
            $m=$p->getHook(PropertyHookType::from('get'));$f=$m->getClosure($o);
            var_dump($m->getModifiers(),$f(),$p->hasHook(PropertyHookType::Set));}''')
    compare_source('a property reflector can write an unrelated object but cannot read it', b'''<?php
        declare(strict_types=1);class A{private int $x;}class B{public string $x;}
        $b=new B;$p=new ReflectionProperty('A','x');$p->setValue($b,42);var_dump($b->x);
        try{$p->getValue($b);}catch(ReflectionException $e){echo $e->getMessage();}''')
    compare_source('reflection checks a named property before its aliases', b'''<?php
        declare(strict_types=1);class A{public int $x=1;public static int $s=2;public readonly int $r;}
        $a=new A;$x=&$a->x;$s=&A::$s;
        foreach(['x','s','r'] as $name){$p=new ReflectionProperty(A::class,$name);
            $p->setValue($a,'3');try{$p->setValue($a,[]);}catch(Error $e){echo $e->getMessage();}}
        var_dump($x,$s,$a->r);
        try{(new ReflectionClass('A'))->setStaticPropertyValue('s',[]);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('built-in markers expose their targets and stdClass allows dynamic fields', b'''<?php
        #[Attribute(flags:1|128)]class Tag{}
        foreach(['Tag','stdClass','Override','Deprecated','SensitiveParameter'] as $name){
            $a=(new ReflectionClass($name))->getAttributes()[0];
            var_dump($a->name,$a->getTarget(),$a->getArguments(),$a->newInstance());}''')
    compare_source('only the namespace folds case and warnings retain the declaration spelling', br'''<?php
        namespace MixedCase { #[\Deprecated('old')] const Key = 42; }
        namespace { var_dump(\mixedcase\Key,constant('MIXEDCASE\Key'),defined('mixedcase\key'));
            var_dump(define('MixedCASE\Key',1),define('mixedcase\key',2),\MixedCase\key); }''')
    compare_source('trait defaults remember their lexical scope after composition', br'''<?php
        namespace Demo; trait T {function f($x=__METHOD__,$y=__FUNCTION__,$z=__TRAIT__){var_dump($x,$y,$z);}}
        class C{use T;} (new C)->f();''')
    compare_source('constant reflectors preserve lookup spelling and read deprecated values quietly', br'''<?php
        namespace MixedCase { #[\Deprecated] const Key = [42]; }
        namespace { $r=new ReflectionConstant('\\mixedcase\\Key');
            var_dump($r->name,$r->getName(),$r->getValue(),$r->getAttributes()[0]->getTarget());
            $r->__construct('true');var_dump($r->name,$r->getName(),$r->getValue(),$r->getAttributes()); }''')
    compare_source('delayed target errors surface only when the attribute is instantiated', b'''<?php
        #[DelayedTargetValidation, Attribute] trait T{}
        #[NoDiscard, DelayedTargetValidation] class C{}
        foreach(['T','C'] as $class)foreach((new ReflectionClass($class))->getAttributes() as $a){
            echo $a->getName();try{$a->newInstance();}catch(Error $e){echo $e->getMessage();}}''')
    compare_source('internal attribute constructors bind names and report both failure locations', b'''<?php
        #[Deprecated(since:[])] function f(){}
        $r=new ReflectionFunction('f');
        try{$r->getAttributes()[0]->newInstance();}catch(TypeError $e){var_dump($e->getLine(),$e->getTrace());}
        var_dump(new Deprecated(since:2,message:42),new NoDiscard(message:false),new Attribute(flags:3));''')
    compare_source('date formats have distinct class and global deprecation targets', b'''<?php
        foreach([new ReflectionConstant('DATE_RFC7231'),new ReflectionClassConstant(DateTime::class,'RFC7231'),
                 new ReflectionConstant('SUNFUNCS_RET_STRING')] as $r){
            $a=$r->getAttributes('Deprecated')[0];
            var_dump($r->isDeprecated(),$r->getValue(),$a->getTarget(),$a->getArguments(),$a->newInstance());
        }
        var_dump((new ReflectionExtension('date'))->getConstants(),(new ReflectionClass('DateTimeZone'))->getConstants());
        $c=new ReflectionClassConstant('DateTimeImmutable','ATOM');
        var_dump($c->getType()->getName(),$c->getDeclaringClass()->getName(),DatePeriod::INCLUDE_END_DATE);''')
    compare_source('E_STRICT keeps named arguments in a different order than its readonly fields', b'''<?php
        $r=new ReflectionConstant('E_STRICT');$a=$r->getAttributes('Deprecated')[0];
        var_dump($r->isDeprecated(),$r->getValue(),$a->getTarget(),$a->getArguments(),$a->newInstance());
        #[NoDiscard(42)] function f(){return 1;}
        var_dump((new ReflectionFunction('f'))->getAttributes()[0]->newInstance());''')
    for separator in (b' ', b'\n'):
        diagnostics('attribute callable trace at '+repr(separator), br'''<?php namespace N;
            #[Tag(missing(...))] class C{}''' + separator +
            br'''(new \ReflectionClass(C::class))->getAttributes()[0]->getArguments();''', 255)
    compare_source('attribute construction uses the declaration line and named arguments', b'''<?php
        #[Attribute] class Tag{function __construct(public int $x,public $y=4){var_dump(debug_backtrace(2));}}
        #[Tag(y:9,x:'2')] class A{}
        $a=(new ReflectionClass('A'))->getAttributes()[0];
        var_dump($a->newInstance());''')
    compare_source('attribute construction checks strict types at the declaration', b'''<?php
        declare(strict_types=1);
        #[Attribute] class Tag{function __construct(int $x){}}
        #[Tag('2')] class A{}
        try{(new ReflectionClass('A'))->getAttributes()[0]->newInstance();}
        catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('reflection destroys a rejected instance but not one whose constructor threw', b'''<?php
        class A{private function __construct(){} function __destruct(){echo 'A';}}
        class B{function __construct(){throw new Exception;} function __destruct(){echo 'B';}}
        foreach(['A','B'] as $c){try{(new ReflectionClass($c))->newInstance();}
            catch(Throwable $e){echo get_class($e);}}''')
    compare_source('reflected constructor traces keep names before argument binding', b'''<?php
        class Pair { function __construct($a=1, $b=2, ...$more) {
            var_dump(func_get_args(), debug_backtrace()[1]['args']);
        }}
        $r = new ReflectionClass(Pair::class);
        $r->newInstance(b: 4, extra: 5);
        try { $r->newInstance(6, a: 7); } catch (Error $e) { var_dump($e->getTrace()[0]['args']); }''')
    compare_source('reflected constructors bind named references in the inherited scope', b'''<?php
        class A{function __construct(public int $x,&$n){$n+=$x;echo static::class;}}
        class B extends A{} $n=2; $r=new ReflectionClass('B');
        var_dump($r->newInstanceArgs(['n'=>&$n,'x'=>'3']),$n);''')
    compare_source('skipping a private constructor still schedules its destructor', b'''<?php
        class A{private function __construct(public int $x=17){echo 'ctor';}
            function __destruct(){var_dump(isset($this->x));}}
        $o=(new ReflectionClass(A::class))->newInstanceWithoutConstructor();unset($o);echo 'done';''')
    compare_source('object reflection follows dynamic fields until the receiver changes', b'''<?php
        $o=new stdClass; $w=WeakReference::create($o); $r=new ReflectionObject($o);
        $o->x=null; var_dump($r->hasProperty('x'),$r->getProperty('x')->isDynamic());
        unset($o->x); $o->y=5; unset($o);
        var_dump($r->hasProperty('x'),$r->getProperties(1),$w->get());
        $r->__construct(new stdClass); var_dump($w->get(),$r->getProperties());''')
    compare_source('property filters preserve interleaved declarations and trait imports', b'''<?php
        trait T{public $same; protected static $t; public $last;}
        class A{use T;public static $a;public $same;private static $b;public readonly int $r;}
        $rc=new ReflectionClass(A::class);
        foreach($rc->getProperties() as $p)var_dump($p->name,$p->getModifiers());
        var_dump($rc->getProperties(ReflectionProperty::IS_PROTECTED_SET));''')
    compare_source('qualified private lookup bypasses a public field of the same name', b'''<?php
        class A{private $x=1;} class B extends A{public $x=2;public ?int $n;}
        $b=new B;$rc=new ReflectionClass($b);
        var_dump($rc->getProperty('A::x')->getValue($b),$rc->getProperty('x')->getValue($b));
        $p=$rc->getProperty('n');var_dump($p->hasDefaultValue(),$p->getDefaultValue());''')
    compare_source('private lookup retains the requested scope but lists omit the method', b'''<?php
        class A{private function Hidden(){}} class B extends A{}
        $r=new ReflectionClass('B'); $m=$r->getMethod('hidden');
        var_dump($r->getMethods(),$m->class,$m->name,$m->getDeclaringClass()->name);
        try{$m->getPrototype();}catch(ReflectionException $e){echo $e->getMessage();}''')
    compare_source('prototypes distinguish redeclared interfaces from overrides', b'''<?php
        interface I{function f();} interface J extends I{function f();}
        class A implements J{function f(){}} class B extends A{function f(){}}
        foreach(['J','A','B'] as $class){$m=new ReflectionMethod($class,'f');
            if($m->hasPrototype())var_dump($m->getPrototype()->class);else echo 'none';}''')
    compare_source('reflected static writes through an alias coerce even in strict files', b'''<?php
        declare(strict_types=1);
        class A{public static int $n=1; private function hidden(){} private $p;}
        class B extends A{public static $alias; public static int $uninitialized; public $instance=3;}
        B::$alias=&A::$n; $r=new ReflectionClass('B');
        $r->setStaticPropertyValue('alias','5');
        var_dump(A::$n,$r->getStaticProperties(),$r->getDefaultProperties(),
            $r->getStaticPropertyValue('uninitialized',42),$r->hasMethod('hidden'),$r->hasProperty('p'));
        try{$r->setStaticPropertyValue('n',[]);}catch(TypeError $e){echo $e->getMessage();}
        try{A::$n='6';}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('an empty subclass reverses inherited interfaces but an explicit list preserves them', b'''<?php
        interface A{} interface B{} interface C extends A,B{} interface D{}
        class ParentClass implements C,D{} class EmptyChild extends ParentClass{}
        class ExplicitChild extends ParentClass implements D{} class GrandChild extends EmptyChild{}
        $parents=class_parents(...);
        foreach(['ParentClass','EmptyChild','ExplicitChild','GrandChild'] as $name){
            var_dump(class_implements($name),(new ReflectionClass($name))->getInterfaceNames(),
                $parents(autoload:false,object_or_class:$name));}''')
    compare_source('constant value queries resolve unrelated initializers, metadata stays lazy', b'''<?php
        class D{const Good=[1];const Bad=UNDEFINED_NAME;}
        $r=new ReflectionClass(D::class);
        var_dump($r->hasConstant('Good'),$r->getReflectionConstant('Good')->getValue());
        try{$r->getConstant('Good');}catch(Error $e){echo $e->getMessage();}
        try{$r->getConstants(0);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('constant reflection keeps declaring class and filters by any matching bit', b'''<?php
        class A{private const H=1;final protected const int X=2;}
        class B extends A{public const Y=3;}
        $r=new ReflectionClass('B');$c=new ReflectionClassConstant(new B, 'X');
        var_dump($r->getConstants(33),$r->hasConstant('H'),$c->class,$c->getModifiers(),
            $c->isFinal(),$c->isProtected(),$c->hasType(),$c->getValue());''')
    compare_source('reflection distinguishes implicit and explicit abstraction', b'''<?php
        interface EmptyContract{} interface Contract{function f();}
        trait T{abstract private function f();} abstract class A{} final readonly class B{}
        class_alias('Contract','AliasName');
        foreach(['EmptyContract','aliasname','T','A','B'] as $n){
            $r=new ReflectionClass($n);var_dump($r->name,$r->isAbstract(),$r->getModifiers(),$r->isTrait(),$r->isReadOnly());
        }''')
    compare_source('class visibility before and after linking', b'''<?php
        function inspectNames(){foreach(['Plain','Child','Forward','UsesT','Contract','Text','E'] as $n) var_dump(class_exists($n));}
        inspectNames();
        class Plain{} class Child extends Plain{} class Forward extends Later{} class Later{}
        trait T{} class UsesT{use T;} interface I{} class Contract implements I{}
        class Text{function __toString(){return '';}} enum E{}
        inspectNames();''')
    compare_source('conditional class hides skipped methods and failed imports', b'''<?php
        if(false){class A{function f(){return 1;}}}
        try {class A{use Countable;}} catch(Error $e){echo $e->getMessage();}
        var_dump(class_exists('A'));
        if(true){class A{function f(){return 2;}}} var_dump((new A)->f());''')
    compare_source('function installs class and trait on first call', b'''<?php
        function install(){trait T{function f(){return 5;}} class C{use T;}}
        var_dump(trait_exists('T'),class_exists('C')); install();
        var_dump(get_declared_traits(),(new C)->f());''')
    compare_source('abstract trait requirement and inherited interface', b'''<?php
        trait T {abstract function f();} interface I {public int $p {get;}}
        class A implements I {use T; #[Override] function F(){return 2;} #[Override] public int $p=1;}
        $a=new A; var_dump($a->f(),$a->p);''')
    compare_source('visibility turns final into an alias', b'''<?php
        trait T {function f(){echo 'T';}} class A {use T {f as public final;}}
        class B extends A {function f(){echo 'B';}} var_dump(get_class_methods('B')); (new B)->final();''')
    diagnostics('private final method only warns', b'''<?php
        class A {final private function f(){}} class B extends A {function f(){echo 'B';}} (new B)->f();''')
    compare_source('inherited private methods depend on the subject and scope', b'''<?php
        class A {private function f(){} protected function g(){} function h(){var_dump(get_class_methods($this));}}
        class B extends A {function i(){}} $b=new B;
        var_dump(method_exists(B::class,'f'),method_exists($b,'F'),get_class_methods($b)); $b->h();''')
    diagnostics('failed arithmetic leaves a null dynamic property', b'''<?php
        class T{} $t=new T;
        try{$t->x += [];}catch(Throwable $e){echo $e->getMessage();}
        var_dump($t,isset($t->x),property_exists($t,'x'));''')
    diagnostics('dynamic permission survives inheritance and cloning', br'''<?php
        #[\AllowDynamicProperties()] class A{} class B extends A{}
        $b=new B; $b->x=1; $c=clone $b; $c->y=2;
        $a=new #[AllowDynamicProperties] class{}; $a->x=1;
        var_dump($b,$c,$a->x);''')
    diagnostics('recreating a removed property warns again', b'''<?php
        class A{} $a=new A; $a->x=1; unset($a->x); $a->x=2; var_dump($a);''')
    compare_source('declared and dynamic property existence without reading getters', b'''<?php
        class A {public int $x; public int $v {get{echo 'read';return 1;}} public static $s;}
        $a=new A; unset($a->x); $b=new stdClass; $b->x=null;
        var_dump(property_exists($a,'x'),property_exists($a,'v'),property_exists('A','s'),property_exists($b,'x'));
        unset($b->x); var_dump(property_exists($b,'x'));''')
    compare_source('synthetic methods and visible methods', b'''<?php
        enum E:int {case A=1; function g(){}} $f=fn()=>0;
        var_dump(get_class_methods(E::class),method_exists($f,'__construct'),method_exists('Closure','__invoke'),get_class_methods($f));''')
    compare_source('reusing a trait splits a shared static', b'''<?php
        trait T {public static $n=1;} class A {use T;}
        class B extends A {use T;} class C extends A {}
        B::$n=2; C::$n=3; var_dump(A::$n,B::$n,C::$n);''')
    compare_source('inherited static shares until redeclared', b'''<?php
        class A {public static int $n=1; public static function read(){return [self::$n,static::$n];}}
        class B extends A {} class C extends B {public static int $n=9;}
        B::$n+=3; $c=new C; $name='B'; var_dump(A::$n,B::$n++,++$c::$n,C::read(),$name::$n);''')
    compare_source('failed nested static default releases partial arrays', b'''<?php
        class X{public static $a=[1,[2,self::MISSING]];}
        try{var_dump(X::$a);}catch(Error $e){echo $e->getMessage();}''')
    compare_source('static defaults widen integers but reject numeric string constants', b'''<?php
        const TEXT="42"; class A{public static float $n=2;} class B{public static int $n=TEXT;}
        var_dump(A::$n); try{var_dump(B::$n);}catch(TypeError $e){echo $e->getMessage();}''')
    compare_source('static array defaults resolve constants in their declaring class', b'''<?php
        class A{const K=7;const STR="a";public static array $a=[self::K=>[self::STR."b"=>self::class]];}
        class B extends A{const K=3;} $before=B::$a; B::$a[]=2;var_dump($before,A::$a);
        B::$a[8]++; B::$a[9]??=3; unset(A::$a[7]);var_dump(B::$a,isset(A::$a[7]),empty(A::$a[9]));''')
    compare_source('static offset assignment evaluates RHS before checking setter', b'''<?php
        class A{public private(set) static array $a=[1];} function f(){echo "f";return 1;}
        try{A::$a[]=f();}catch(Error $e){echo $e->getMessage();}var_dump(A::$a);''')
    compare_source('static quiet access and coerced assignment result', b'''<?php
        class A {public static int $n;} var_dump(isset(A::$n),empty(A::$n),A::$n??3,A::$n??='4',A::$n);''')
    compare_source('visible getters versus mangled storage', b'''<?php
        class A {public $a=4; protected $b=3; private $c=1; public int $d;
            public int $e {get{echo 'get';return $this->a;}}
            public int $f=2 {get=> $this->f+1;} }
        $a=new A; $x=&$a->a; $v=get_object_vars($a); $x=8;
        var_dump($v,get_mangled_object_vars($a),get_object_vars((object)[1,2]),get_mangled_object_vars(fn()=>1));''')
    compare_source('object view preserves references returned by getters', b'''<?php
        class A {public int $v {set {}} public int $n=2; public int $p {&get=> $this->n;}}
        $a=new A; $r=get_object_vars($a); $r['p']=3; var_dump($a->n,$r);''')
    diagnostics('dynamic properties and numeric conversion', b'''<?php
        class A {} $a=new A; $a->x=1; var_dump($a->y, (int)$a, (float)$a, $a==1, $a<=>2);''')
    for name, body in {
        'invalid class target': 'is_a(1,[]);',
        'invalid string flag': 'is_subclass_of(1,"X",[]);',
        'missing class target': 'is_a(1);',
        'unknown class defaults': 'get_class_vars("unknown");',
        'invalid class defaults subject': 'get_class_vars(new stdClass);',
        'unresolved class default': 'class A{public $x=UNDEF;}get_class_vars(A::class);',
        'override concrete constructor': 'class A{function __construct(){}}class B extends A{#[Override]\nfunction __construct(){}}',
        'override concrete trait': 'trait T{function f(){}}class A{use T;#[Override] function f(){}}',
        'override private parent': 'class A{private function f(){}}trait T{#[Override]\nfunction f(){}}class B extends A{use T;}',
        'override missing promoted field': 'class A{\nfunction __construct(#[Override] public int $x){}}',
        'override anonymous field': 'interface I{} $a=new class implements I{\n#[Override] public $x;};',
        'final method case': 'class A{final function f(){}} class B extends A{} class C extends B{\nfunction F(){}}',
        'private final constructor': 'class A{final private function __construct(){}}class B extends A{function __construct(){}}',
        'final interface method': 'interface A{final function f();}',
        'abstract final method': 'abstract class A{abstract final function f();}',
        'final trait alias': 'trait T{function f(){}}class A{use T{f as final g;}}class B extends A{function g(){}}',
        'final trait import': 'trait T{function f(){}}class A{use T{f as final;}}class B extends A{function f(){}}',
        'nested final method': 'trait T{final function f(){}}trait U{use T;}class A{use U;}class B extends A{function f(){}}',
        'unknown class methods': 'get_class_methods("missing");',
        'invalid method subject': 'method_exists(1,"x");',
        'invalid property name': 'property_exists("a", []);',
        'static trait conflict': 'trait A{public static $n=1;}trait B{public static $n=2;}class C{use A,B;}',
        'instance then static': 'trait A{public $n;}trait B{public static $n;}class C{use A,B;}',
        'static then instance': 'trait A{public static $n;}trait B{public $n;}class C{use A,B;}',
        'abstract class owes only private trait methods': 'trait T{abstract private function f();abstract public function g();abstract private function h();}abstract class C{use T;}',
        'abstract forwarding checks signature': 'trait T{abstract private function f(int $x);}abstract class C{use T;abstract protected function f(string $x);}',
        'trait via class alias': 'class Original{} class_alias("Original","AliasName"); echo "before"; class C{use AliasName;}',
        'builtin as trait': 'trait T{use countable;}',
        'self as trait': 'class C{use C;}',
        'later class binds ahead of enum': 'enum Foo{}\nclass fOo{}',
        'trait name before alias resolution': 'namespace X; use Other\\T as A; interface I { use\n A, B; }',
        'reserved name uses declaration line': 'final\nclass\nINT {}',
        'keyword uses identifier line': 'enum\nSTATIC {}',
        'unknown reflected name': 'new ReflectionClass("Missing");',
        'reflected instance requires object': '(new ReflectionClass("stdClass"))->isInstance(1);',
        'private reflected constructor': 'class A{private function __construct(){}} (new ReflectionClass("A"))->newInstance();',
        'reflection name is read-only': '$r=new ReflectionClass("stdClass"); $r->name="A";',
        'static visibility': 'class A {private static $n;} class B extends A {} echo B::$n;',
        'static unset': 'class A {public static $n;} unset(A::$n);',
        'static type error': 'class A {public static int $n;} A::$n="bad";',
        'object view input': 'get_object_vars(1);',
        'raw view input': 'get_mangled_object_vars(null);',
        'object view getter trace': 'class A {public int $x {get{throw new Exception;}}} get_object_vars(new A);',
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
