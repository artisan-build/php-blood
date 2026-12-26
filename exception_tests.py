"""Compare control transfers and diagnostics with the pinned PHP CLI."""

from itertools import product

from coercion_tests import diagnostics
from source_tests import compare_source, mismatch


def transfers():
    diagnostics('HTML errors override stderr but hidden warnings still update the last error', b'''<?php
        ini_set('error_prepend_string', '[');
        ini_set('error_append_string', ']');
        ini_set('display_errors', 'stderr');
        echo $first;
        ini_set('html_errors', true);
        echo $second;
        ini_set('display_errors', 0);
        echo $hidden;
        var_dump(error_get_last());
        ini_restore('html_errors');
        ini_restore('display_errors');
        echo $last;''')
    diagnostics('HTML fatal error escapes exception text and replaces malformed UTF-8', br'''<?php
        ini_set('html_errors', true);
        throw new Exception("<a> & \" \xff");''', 255)
    diagnostics('assertion fatal bailout bypasses the exception handler', b'''<?php
        @assert_options(3, 1);
        set_exception_handler(function($e) { echo 'handled'; });
        register_shutdown_function(function() { echo 'shutdown'; });
        try { assert(false); } finally { echo 'finally'; }''', 255)
    diagnostics('a hidden eval compile failure survives into shutdown with its trace', b'''<?php
        function broken($n) { eval('class C { function f() { $a[]; } }'); }
        register_shutdown_function(function(){var_dump(class_exists('C',false),error_get_last());});
        error_reporting(0);
        try {broken(7);} finally {echo 'finally';}''', 255)
    compare_source('unreached eval does not publish a failed declaration', b'''<?php
        $run=false; if($run)eval('class C { function f() { $a[]; } }');
        var_dump(class_exists('C',false));''')
    diagnostics('number_format fills named gaps but keeps the original precision in traces', b'''<?php
        try { number_format(num: [], thousands_separator: '|'); } catch (TypeError $e) { echo $e; }
        try { number_format('1', '2', 3, []); } catch (TypeError $e) { echo $e; }''')
    diagnostics('early static signature rejects a named literal offset before entry', b'''<?php
        class C{static function take(&$x){}}
        try{C::take(x:[1][0]);}catch(Error $e){echo 'caught';}''', 255)
    compare_source('dynamic named literal offset fails inside the call site', b'''<?php
        function take(&$x){} $f='take';
        try{$f(x:[1][0]);}catch(Error $e){echo $e->getMessage();}''', b'Cannot use temporary expression in write context')
    diagnostics('known reference parameter rejects optimized argument access before entry', b'''<?php
        function take(&$x){} function go(){try{take(func_get_args()[0]);}catch(Error $e){echo 'caught';}}
        echo 'entered'; go(1);''', 255)
    diagnostics('getopt initializes the rest index and attempts the final write even after rejection', b'''<?php
        class Options { public array $index = []; }
        $o = new Options;
        try { getopt('a', [], $o->index); } catch (TypeError $e) { echo $e, $e->getPrevious()->getMessage(); }
        try { getopt('a', [new stdClass], $index); } catch (Error $e) { var_dump($index, $e->getTrace()); }''')
    compare_source('recursive equality guards the first operand after PHP orders the slots', b'''<?php
        function cycle(){global $a;return $a;}
        $a=[&$a];$b=[[]];$list=[$b];
        var_dump($b===$a,$a===[[],0],$a===$a);
        try {var_dump($a===$b);} catch(Error $e) {echo $e->getMessage();}
        try {var_dump($list[0]==cycle());} catch(Error $e) {echo $e->getMessage();}
        var_dump($b<=>$a);''')
    compare_source('a conversion handler sees an empty array but throwing still stores the key', b'''<?php
        $a=[false];
        set_error_handler(function(){var_dump($GLOBALS['a']);throw new Exception;});
        try{$a[0][1]=5;}catch(Exception $e){var_dump($a);}''')
    compare_source('key conversion freezes the offset before reading a bare right operand', b'''<?php
        $a=[];$k=1.5;$x=3;
        set_error_handler(function()use(&$k,&$x){$k=9;++$x;});
        var_dump($a[$k]=$x,$a);
        $k=2.5;
        var_dump($a[$k]=$x+0,$a);''')
    compare_source('retaining the array in a warning handler can cancel even division by zero', b'''<?php
        $a=[];
        set_error_handler(function()use(&$a){$GLOBALS['snapshot']=$a;});
        var_dump($a[1]/=0,++$a[2],$a,$snapshot);
        restore_error_handler();
        try {@$a[3]/=0;} catch(DivisionByZeroError $e) {var_dump($a);}''')
    compare_source('restoring the last handler inside itself leaves a visible but inactive callable', b'''<?php
        function h($n){echo $n;restore_error_handler();}
        foreach ([false,true] as $withNull) {
            if ($withNull) set_error_handler(null,E_USER_WARNING);
            set_error_handler('h');trigger_error('first');
            var_dump(get_error_handler());trigger_error('second',E_USER_WARNING);
            var_dump(get_error_handler(),restore_error_handler(),get_error_handler());
        }''')
    compare_source('a replacement survives the throwing handler that installed it', b'''<?php
        function inner(){var_dump(get_error_handler());}
        set_error_handler(function(){
            var_dump(set_error_handler('inner'));
            trigger_error('nested');throw new Exception;
        });
        try {trigger_error('outer');} catch(Exception $e) {var_dump(get_error_handler());}
        restore_error_handler();var_dump(get_error_handler());''')
    compare_source('compiled variable updates finish while a missing symbol lookup stops', b'''<?php
        set_error_handler(function(){throw new Exception('warning');});
        try {$x+=3;} catch(Exception $e) {var_dump($x);}
        try {${'y'}++;} catch(Exception $e) {var_dump($y);}
        $name='z';
        try {$$name+=3;} catch(Exception $e) {var_dump(array_key_exists('z',$GLOBALS));}
        try {$a/=0;} catch(Throwable $e) {var_dump($a,get_class($e),$e->getPrevious()->getMessage());}
        try {$b+='1a';} catch(Exception $e) {var_dump($b,error_get_last());}''')
    compare_source('string offset rejection waits for the warning handler', b'''<?php
        $x = 'abc';
        foreach ([true, false] as $throws) {
            set_error_handler(function($n, $m) use ($throws) {
                echo $m;
                if ($throws) throw new Exception;
            });
            try { $x['1x']++; } catch (Throwable $e) { var_dump(get_class($e), $x); }
            restore_error_handler();
        }''')
    compare_source('a throwing step handler can replace a string but not null or false', b'''<?php
        set_error_handler(function(){$GLOBALS['x']=10;throw new Exception;});
        foreach ([null,false,'a'] as $x) {
            try {$GLOBALS['x']--;} catch(Exception $e) {var_dump($x);}
        }''')
    diagnostics('a second definition keeps its spelling but cites the first function keyword', b'''<?php
        namespace Sample;
        function
        First() {}
        echo 'unreachable';
        function FIRST(&$x) {}''', 255)
    diagnostics('an alias cannot bypass the Throwable implementation rule', b'''<?php
        interface Problem extends Throwable {}
        class_alias(Problem::class, 'AliasProblem');
        class Failure implements AliasProblem {}''', 255)
    compare_source('an Exception subclass may implement an extended Throwable interface', b'''<?php
        interface Problem extends Throwable {}
        class Failure extends Exception implements Problem {}
        var_dump(new Failure instanceof Problem, is_subclass_of(Problem::class, Stringable::class));''')
    compare_source('local eval shares references but has its own lexical names', b'''<?php
        class C { function f(&$n){
            $trace=eval('$n++; var_dump(__CLASS__,self::class,__METHOD__); return debug_backtrace(2);');
            var_dump(__METHOD__,$trace);
        }}
        $n=4;(new C)->f($n);var_dump($n);''')
    for kind in ('ParseError', 'CompileError', 'Child'):
        diagnostics('uncaught compiler diagnostic '+kind, br'''<?php
            class Child extends ParseError {}
            register_shutdown_function(function(){var_dump(error_get_last());});
            throw new '''+kind.encode()+br'''("a\0b");''', 255)
    compare_source('handlers report native calls and restore eval origins', b'''<?php
        set_error_handler(function($level,$message,$file,$line){
            var_dump($file,$line,debug_backtrace(),debug_backtrace(2,1));
            return false;
        });
        eval('trigger_error("note", E_USER_WARNING);');
        var_dump(error_get_last());ini_parse_quantity("2MB");''')
    compare_source('folded eval uses the closing line of its concatenation', b'''<?php
        var_dump(eval(
            'return __FILE__;'
        ),eval(
            'return __FILE__;' . ''
        ),eval(('return ' . 'debug_backtrace(2);'
        )
        ));
        $code='return __FILE__;';var_dump(eval($code));''')
    compare_source('empty eval differs from whitespace and leaves no included file', b'''<?php
        var_dump(eval(''),eval(' '),eval('return 42;'),get_included_files());
        eval('function f(){return debug_backtrace();} var_dump(f());');''')
    compare_source('a static call can return empty code or throw before eval', b'''<?php
        class Factory {
            static function source($fail) { if ($fail) throw new Exception('stopped'); return ''; }
            static function run($fail) { return eval(self::source($fail)); }
        }
        var_dump(Factory::run(false));
        try { Factory::run(true); } catch (Exception $e) { echo $e->getMessage(); }''')
    compare_source('eval binds declarations after a throwing compile warning but not a cast warning', b'''<?php
        set_error_handler(function($n,$m,$file,$line){
            var_dump($file,$line,class_exists('A',false));debug_print_backtrace();throw new Exception;
        });
        if(false)eval('class Hidden{private function __invoke(){}}');
        try{eval('class A{private function __invoke(){}} echo "body";');}catch(Exception $e){}
        try{eval('echo (integer)1;function f(){}');}catch(Exception $e){}
        var_dump(class_exists('A',false),function_exists('f'));''')
    compare_source('eval failures wait for execution and do not publish declarations', b'''<?php
        if(false) eval('break;');
        try { eval('function hidden(){} echo 1; }'); }
        catch(ParseError $e){echo $e;}
        var_dump(function_exists('hidden'));''')
    diagnostics('eval reports compile errors before running its first statement',
                b'''<?php echo "before";eval('echo 1; break;');''', 255)
    diagnostics('user notices retain binary messages through handler fallback', br'''<?php
        set_error_handler(function($n,$m){var_dump($m);return false;});
        trigger_error("a\0b\xff");var_dump(error_get_last());
        ini_parse_quantity("0\xff");ini_parse_quantity("0\0");''')
    diagnostics('binary user fatal reaches shutdown intact', br'''<?php
        register_shutdown_function(function(){var_dump(error_get_last());});
        trigger_error("a\xff\0b", E_USER_ERROR);''', 255)
    diagnostics('binary exception messages reach shutdown with the full chain', br'''<?php
        register_shutdown_function(function(){var_dump(error_get_last());});
        throw new TypeError("a\0, called in b", 0, new Exception("\xff"));''', 255)
    compare_source('missing class errors preserve bytes up to the first NUL', br'''<?php
        foreach (["\xff", "A\0B"] as $name) {
            try { $name::X; } catch (Error $e) { var_dump($e->getMessage()); }
            try { $name::f(); } catch (Error $e) { var_dump($e->getMessage()); }
        }''')
    diagnostics('folding a scalar class receiver prevents earlier output',
                b'<?php echo "before"; (1 / 2)::class;', 255)
    diagnostics('a numeric warning keeps the class receiver at runtime',
                b'<?php echo "before"; (1 + "2x")\n::class;', 255)
    compare_source('class names accept literal concatenation', b'<?php var_dump(("Alpha" . "Beta")::class);')
    diagnostics('invalid relative catch type points to the first union member', b'''<?php
        try {} catch (
            Exception |
            parent $ex) {}''', 255)
    diagnostics('a named strlen call assigns its value through an existing alias', b'''<?php
        $v=42;$r=&$v;
        $r=&strlen(string: 'abc');
        var_dump($r,$v);''')
    for source in ['gen()', '$g']:
        keep = '$g=gen();' if source == '$g' else ''
        diagnostics(f'generator cleanup before or after uncaught error: {source}', f'''<?php
            function gen() {{try {{yield 1;}} finally {{throw new Exception("cleanup");}}}}
            {keep}foreach ({source} as $v) {{throw new Exception("body");}}'''.encode(), 255)
    diagnostics('named variadic references use the pack position without a label', b'''<?php
        function collect($first, &...$rest) {}
        $x = 1;
        try { collect(0, $x, 2); } catch (Error $e) { echo $e->getMessage(); }
        try { collect(0, $x, extra: 2); } catch (Error $e) { echo $e->getMessage(); }''')
    diagnostics('duplicate default stops label checks before switch bodies', b'''<?php
        switch (1) {
            default: continue;
            default
            ; break;
            case 2; break;
        }''', 255)
    diagnostics('direct reference rejects a literal offset before execution', b'''<?php
        echo 'before';
        function change(&$v) { $v = 1; }
        try { change([2][0]); } catch (Error $e) { echo 'caught'; }''', 255)
    diagnostics('a nullsafe probe skips the entire offset chain and its side effects', b'''<?php
        class A { function values(){return [[0]];} }
        foreach ([null,new A] as $a) {
            $i=0;var_dump(isset($a?->values()[$i++][0]),empty($a?->values()[$i++][0]),$i);
        }
        var_dump(isset(error_get_last()['trace']),empty(1+2),isset(($missing)));''')
    diagnostics('an offset update holds its key across a deprecation handler', b'''<?php
        $a=[10,20,30]; $k=1.5;
        set_error_handler(function($level,$msg) use (&$k) {echo $msg; $k=2;});
        var_dump($a[$k]++, $k, $a);
        $k=null; $a[$k]+=2; var_dump($k, $a);''')
    diagnostics('only an array normalizes the offset key', b'''<?php
        foreach ([false,null,1,[]] as $v) {
            var_dump($v[null]);try{var_dump($v[[]]);}catch(TypeError $e){echo $e->getMessage();}
        }''')
    diagnostics('a fatal trace survives clearing the last error through a saved copy', b'''<?php
        error_reporting(0);
        register_shutdown_function(function(){
            $a=error_get_last();$a['trace'][0]['line']=7;var_dump(error_get_last());
            error_clear_last();var_dump(error_get_last(),$a);
        });
        function f($x){user_error(5,'256');}f(8);''', 255)
    diagnostics('shutdown sees the uncaught exception even with diagnostics disabled', b'''<?php
        error_reporting(0);register_shutdown_function(function(){var_dump(error_get_last());});
        function f($x){throw new Exception($x);} f('stop');echo 'unreachable';''', 255)
    diagnostics('E_ERROR alone does not display E_USER_ERROR', b'''<?php
        error_reporting(E_ERROR);register_shutdown_function(function(){echo error_get_last()['type'];});
        trigger_error('stop',E_USER_ERROR);echo 'unreachable';''', 255)
    diagnostics('the live mask can outlast its INI value after suppression', b'''<?php
        @error_reporting(0);var_dump(error_reporting(),ini_get('error_reporting'));
        error_reporting(4294967298);var_dump(error_reporting(),ini_get('error_reporting'));
        ini_restore('error_reporting');var_dump(error_reporting(),ini_get('error_reporting'));''')
    diagnostics('a Fiber reads the INI mask at start and preserves its own live mask', b'''<?php
        $f=new Fiber(function(){var_dump(error_reporting());error_reporting(2);
            @Fiber::suspend();var_dump(error_reporting(),ini_get('error_reporting'));});
        ini_set('error_reporting','010');@$f->start();var_dump(error_reporting(),ini_get('error_reporting'));
        error_reporting(0);$f->resume();var_dump(error_reporting());''')
    diagnostics('tick callbacks can inspect a Fiber but cannot resume it through a helper', b'''<?php
        $f=new Fiber(function(){Fiber::suspend();return 42;});$f->start();
        function attempt($f){var_dump($f->isSuspended());try{$f->resume();}
            catch(FiberError $e){echo $e->getMessage();}}
        register_tick_function(function()use($f){attempt($f);});
        declare(ticks=1){echo 'tick';}$f->resume();var_dump($f->getReturn());''')
    diagnostics('fiber stack size accepts zero and keeps it after a rejected update', b'''<?php
        $n='fiber.stack_size';var_dump(ini_set($n,'0'),ini_set($n,'-2K'),ini_get($n));
        ini_restore($n);var_dump(ini_get($n));''')
    diagnostics('a suspended generator shares the live mask until an unfinished @ unwinds', b'''<?php
        function f(){try{@(yield 1);}finally{var_dump(error_reporting());}}
        $g=f();$g->current();var_dump(error_reporting());unset($g);var_dump(error_reporting());
        $g=f();@$g->current();$g->next();var_dump(error_reporting());''')
    diagnostics('CLI redirects preserve 201, authentication overrides it and late status changes warn', b'''<?php
        $initial=http_response_code(201);header('Location: /a');$created=http_response_code();
        header('WWW-Authenticate: Basic');$auth=http_response_code();header('Location: /b');
        var_dump($initial,$created,$auth,http_response_code(),headers_list());
        var_dump(http_response_code(500),headers_sent($same,$same),$same);''')
    diagnostics('header callback writes reuse the chunk that caused the flush', b'''<?php
        ob_start(null,2);header_register_callback(function(){echo 'H';});
        echo 'body';ob_end_flush();var_dump(headers_sent($f,$l),$f,$l);''')
    diagnostics('a throwing header callback preserves all dump arguments', b'''<?php
        header_register_callback(function(){echo 'header';throw new Exception;});
        try{var_dump(42,'body');}catch(Exception $e){echo $e;}''')
    diagnostics('INI quantities preserve raw values and use the last multiplier', b'''<?php
        foreach (['0b11K','-0o11','0x2m','09','1MB','2.5m','9223372036854775808','-9223372036854775808'] as $q) {
            var_dump(ini_parse_quantity($q));
        }
        $i=0;
        foreach (['off','0x10','-1'] as $q) {
            var_dump(ini_set('zend.assertions',$q),ini_get('zend.assertions'),assert(++$i),$i);
        }''')
    diagnostics('disabled direct assertions skip argument side effects, callbacks do not', b'''<?php
        $i=0; $name='assert'; $callback=assert(...);
        var_dump(ini_set('zend.assertions',0));
        var_dump(assert(++$i),$i,$name(++$i),$i,$callback(++$i),$i);
        ini_restore('zend.assertions');
        var_dump(assert(++$i),$i,php_sapi_name(),PHP_SAPI);''')
    diagnostics('unrelated hook changes the previous slot only on Error', b'''<?php
        class A extends Error {}
        class B extends Error { public int $x { get => 1; } }
        class C extends Exception { public int $x { get => 1; } }
        foreach ([A::class, B::class, C::class] as $name) {
            $prior = new Exception;
            $e = new $name('message', 2, $prior);
            var_dump($e->getPrevious() === $prior, isset($e->previous));
        }''')
    compare_source('location setters run before and during construction', b'''<?php
        class E extends ErrorException {
            protected string $file { set { debug_print_backtrace(); $this->file = $value; } }
            protected int $line { set { debug_print_backtrace(); $this->line = $value; } }
        }
        $e = new E('bad', 1, 2, 'other');
        var_dump($e->getFile(), $e->getLine());''')
    compare_source('exception arguments are captured early but shortened at display time', b'''<?php
        function capture($value) { return new Exception(); }
        $limit = 'zend.exception_string_param_max_len';
        $hide = 'zend.exception_ignore_args';
        $first = capture('abcdef');
        var_dump(ini_set($limit, '02bytes'), ini_get($limit), ini_set($hide, 'yes'));
        $second = capture('abcdef');
        echo $first->getTraceAsString();
        ini_restore($limit);
        ini_restore($hide);
        echo $first->getTraceAsString(), $second->getTraceAsString();''')
    compare_source('failed catch binding crosses finally without chaining the caught exception', b'''<?php
        class C { public int $v = 1; }
        $c = new C; $x =& $c->v;
        try {
            try { throw new Exception('original'); }
            catch (Exception $x) { echo 'caught'; }
            catch (TypeError) { echo 'sibling'; }
            finally { echo 'cleanup'; }
        } catch (TypeError $e) { var_dump($x, $e->getPrevious(), $e->getLine()); }''')
    for arm in [b'self', b'parent', b'static']:
        diagnostics(f'redundant iterable union with {arm!r}',
                    b'<?php class P {} class C extends P {function f(): object|iterable|' + arm + b' {}}', 255)
    for call in [b'accept([])', b'produce()']:
        diagnostics(f'anonymous class diagnostic for {call!r}', b'''<?php
            $o = new class extends stdClass {
                function accept(self|string $x) {}
                function produce(): self|string { return new stdClass; }
            };
            $o->''' + call + b';', 255)
    for arg in [b'false', b'object: false']:
        diagnostics(f'get_class frame for {arg!r}', b'<?php get_class(' + arg + b');', 255)
    diagnostics('arity captures each argument before the next', b'<?php $a=1; func_num_args($a, $a=2);', 255)
    diagnostics('single argument builtin preserves earlier trace values', b'<?php $a=1; strlen($a, $a=2);', 255)
    diagnostics('later throw precedes argument count validation',
                b'<?php strlen(1, 2, throw new Exception("third"));', 255)
    diagnostics('invalid object id argument', b'<?php spl_object_id([]);', 255)
    diagnostics('temporary argument dies before the outer call unless a trace retains it', b'''<?php
        class X { function __destruct() { echo "drop"; } }
        var_dump(is_object(new X));
        try { array_first(new X); } catch (TypeError $e) { echo "caught"; }
        echo "end";''')
    diagnostics('unknown name still evaluates its argument',
                b'<?php function side(){echo 1;} get_class(wrong:side());', 255)
    for scope in [b'self', b'parent']:
        diagnostics(f'global constant resolves {scope!r}', b'<?php echo 1; const X=' + scope + b'::class;', 255)
    diagnostics('invalid call before execution', b'<?php echo 1; const X=unknown(1);', 255)
    for gap in [b' ', b'\n']:
        diagnostics(f'constant expression trace with separator {gap!r}',
                    b'<?php class A {const X=self::MISSING;}' + gap + b'echo A::X;', 255)
    for expr in [b'MISSING', b'[PHP_VERSION,\n MISSING]']:
        diagnostics(f'inherited property default {expr!r}',
                    b'<?php class A {public $x=' + expr + b';}\nclass B extends A {}\nnew B;', 255)
    bodies = ['echo 1;', 'return 2;', 'throw new RuntimeException("x");', 'echo 1/0;', 'throw 4;']
    handlers = ['Exception', 'ArithmeticError', 'LogicException|Error', 'Throwable']
    endings = ['echo 3;', 'return 4;', 'throw new LogicException("z");']
    for count, (body, handler, ending) in enumerate(product(bodies, handlers, endings), 1):
        source = f'''<?php
            function f() {{
                try {{ {body} }} catch ({handler} $e) {{echo get_class($e); return 5;}}
                finally {{ {ending} }}
                return 6;
            }}
            try {{var_dump(f());}} catch (Throwable $e) {{
                echo get_class($e), $e->getMessage();
                if ($e->getPrevious()) echo get_class($e->getPrevious());
            }} finally {{echo 7;}}'''.encode()
        if error := mismatch(f'transfer-{count}', source):
            raise SystemExit(f'{error}\n{source}')
    print(f'{count} exception transfers passed')


if __name__ == '__main__':
    diagnostics('message conversions run newest first but print oldest first', b'''<?php
        class M {
            function __construct(public $n) {}
            function __toString() {echo $this->n; return "message".$this->n;}
        }
        class E extends Exception {
            function __construct($n, $prev = null) {
                parent::__construct('', 0, $prev);
                $this->message = new M($n);
            }
        }
        $e = new E(2, new E(1));
        var_dump($e->getMessage()); echo $e;''')
    compare_source('direct CLI writes bypass buffering and leave headers unsent', br'''<?php
        header_register_callback(function(){echo 'header';fwrite(STDOUT,'!');});
        ob_start();echo 'pending';$before=ftell(STDOUT);fwrite(STDOUT,"A\0B",2);
        $sent=headers_sent();$after=ftell(STDOUT);$output=fopen('php://output','wb');
        fputs($output,'more');$saved=ob_get_clean();var_dump($before,$sent,$after,$saved,ftell($output));
        ob_start();echo 'end';fputcsv(STDOUT,['a,b',2],escape:'');ob_end_flush();''')
    compare_source('stream copies to stderr share bytes but not cursor positions', b'''<?php
        $f=fopen('php://stderr','w');$r=fopen('data:,abc','r');
        var_dump(stream_copy_to_stream($r,$f),fwrite(STDERR,'!'),ftell($f),ftell(STDERR),fclose($f));''')
    compare_source('output phases and dump boundaries survive nested flushes', br'''<?php
        ob_start(function($s,$phase){fwrite(STDERR,"$phase:$s;");return "[$s]";},3);
        ob_start(function($s,$phase){fwrite(STDERR,"$phase:$s;");return "<$s>";});
        echo 'x';ob_clean();echo 'y';ob_flush();echo "a\0b";var_dump(ob_get_flush());''')
    compare_source('throwing during a string dump preserves the complete dump', b'''<?php
        ob_start(function($s){fwrite(STDOUT,"[$s]");throw new Exception;},1);
        try{var_dump("abc");}catch(Throwable){echo "caught";}''')
    diagnostics('a forbidden flush discards buffers but preserves direct writes and the caller', b'''<?php
        function f($s){fwrite(STDOUT,'direct');ob_flush();}
        echo 'sent';ob_start();echo 'outer';ob_start('f');echo 'inner';ob_end_clean();''', 255)
    diagnostics('buffer status includes its own inline deprecation', b'''<?php
        ob_start();echo 'A';$used=ob_get_status(null)['buffer_used'];
        $text=ob_get_clean();var_dump($used,strlen($text));''')
    diagnostics('shutdown discards inline diagnostics when the final handler throws', b'''<?php
        echo 'sent';ob_start();echo 'outer';ob_start('strtoupper');echo 'inner';''', 255)
    diagnostics('shutdown exception handler sees the still active buffer', b'''<?php
        set_exception_handler(function($e){fwrite(STDOUT,ob_get_contents());echo 'caught';});
        ob_start(function($s){throw new Exception;});echo 'body';''')
    diagnostics('exit trace keeps its own argument apart from pending output', b'''<?php
        ob_start(function($s){throw new Exception;},3);echo 'a';
        try{exit('bc');}catch(Throwable $e){echo $e;}''')
    diagnostics('chunk thresholds flush complete writes through parents', b'''<?php
        ob_start(); ob_start(null,5); echo 'a'; ob_start(null,3); echo 'bc';
        $before=ob_get_status(true); echo 'de'; $after=ob_get_status(true);
        echo 'x'; ob_flush(); $manual=ob_get_status(true); ob_end_clean();
        $pending=ob_get_clean(); $sent=ob_get_clean(); var_dump($before,$after,$manual,$pending,$sent);''')
    diagnostics('aligned chunk capacity and negative sizes', b'''<?php
        ob_start(null,-1); ob_start(null,4096); echo str_repeat('x',4096);
        $status=ob_get_status(true); ob_end_clean(); ob_end_clean(); var_dump($status);''')
    diagnostics('bad buffer size keeps the handler argument in the trace', b'<?php ob_start(null,[]);', 255)
    diagnostics('invalid buffer flags', b'<?php ob_start(null,0,[]);', 255)
    diagnostics('failed removal returns the bytes before both notices', b'''<?php
        ob_start(); ob_start(null,0,PHP_OUTPUT_HANDLER_CLEANABLE | PHP_OUTPUT_HANDLER_FLUSHABLE);
        echo 'first'; $snapshot=ob_get_clean(); $level=ob_get_level(); ob_clean();
        echo 'second'; $sent=ob_get_flush(); ob_flush(); var_dump($snapshot,$sent,$level,ob_get_status());''')
    diagnostics('removable alone allows ending but not flushing or cleaning', b'''<?php
        ob_start(null,0,PHP_OUTPUT_HANDLER_REMOVABLE | PHP_OUTPUT_HANDLER_STARTED | PHP_OUTPUT_HANDLER_DISABLED);
        echo 'kept'; $flags=ob_get_status()['flags']; $flush=ob_flush(); $clean=ob_clean();
        var_dump(ob_get_clean(),$flags,$flush,$clean,ob_get_level());''')
    diagnostics('chunk threshold ignores manual flush permissions', b'''<?php
        ob_start(null,2,0); echo 'abc'; var_dump(ob_get_length(),ob_get_status()['flags']);''')
    diagnostics('buffer status follows nested growth, flush and clean', b'''<?php
        var_dump(ob_list_handlers(),ob_get_status(true));
        ob_start(); echo str_repeat('x',16383); $before=ob_get_status();
        ob_start(); echo 'a'; $names=ob_list_handlers(); $both=ob_get_status(true);
        ob_flush(); $flushed=ob_get_status(true); ob_end_clean(); ob_clean();
        $clean=ob_get_status(); echo str_repeat('z',50000); $large=ob_get_status();
        ob_end_clean(); var_dump($before,$names,$both,$flushed,$clean,$large);''')
    diagnostics('buffer status strict argument', b'<?php declare(strict_types=1);ob_get_status(1);', 255)
    diagnostics('nested output captures bytes and flushes into the parent', br'''<?php
        echo 'before'; ob_start(); echo "a\0"; ob_start(); echo 'keep'; ob_flush();
        echo 'drop'; ob_clean(); echo 'b'; $copy=ob_get_contents(); echo 'c';
        $length=ob_get_length(); $child=ob_get_flush(); $parent=ob_get_clean();
        var_dump($copy,$length,$child,$parent,ob_get_level());''')
    diagnostics('only inline diagnostics enter the buffer', b'''<?php
        ob_start(); echo 'start'; trigger_error('inside'); var_dump(ob_get_clean());
        ob_start(); echo 'discard'; ob_end_clean(); ob_start(); echo 'keep'; ob_end_flush();''')
    diagnostics('no buffer has different notices for clean and flush', b'''<?php
        var_dump(ob_get_level(),ob_get_length(),ob_get_contents(),ob_get_clean(),ob_get_flush(),
                 ob_flush(),ob_clean(),ob_end_clean(),ob_end_flush());''')
    diagnostics('open buffers survive through shutdown', b'''<?php
        register_shutdown_function(function(){echo ob_get_level();});
        echo 'outer'; ob_start(); echo 'middle'; ob_start(); exit('inner');''')
    diagnostics('destructor distinguishes caller cleanup, last statement and shutdown', b'''<?php
        class A { function __destruct() { debug_print_backtrace(); } }
        function f() { $local = new A; }
        f();
        $keep = new A;
        new A;''')
    diagnostics('string sorting commits failed conversions only for in-place sorts', b'''<?php
        $a = [9 => 'z', 4 => new stdClass, 3 => 'a']; $b = $a;
        try { sort($a, SORT_STRING); } catch (Error $e) { var_dump($a); }
        try { array_multisort($b, SORT_STRING); } catch (Error $e) { var_dump($b); }
        $keys = [3, 1, 2];
        array_multisort($keys, $b, SORT_STRING);
        var_dump($b);
        $items = [[], 'z', 'a'];
        sort($items, SORT_STRING);''')
    diagnostics('handled native shutdown errors allow later callbacks', b'''<?php
        set_exception_handler(function($e){echo $e->getFile(),$e->getLine(),$e->getTraceAsString();});
        register_shutdown_function('strlen', []);
        register_shutdown_function('var_dump', 'after');''')
    diagnostics('uncaught shutdown errors skip later callbacks but retain destructors', b'''<?php
        class Cleanup {function __destruct(){echo 'destruct';}}
        $x = new Cleanup;
        register_shutdown_function(fn() => throw new Exception('stop'));
        register_shutdown_function('var_dump', 'unexpected');''', 255)
    diagnostics('shutdown snapshots arrays and retains live objects', b'''<?php
        $a=[1];$o=new stdClass;$o->x=2;
        register_shutdown_function(function($a,$o){var_dump($a,$o->x);},$a,$o);
        $a[]=3;$o->x=4;unset($a,$o);exit(7);''', 7)
    diagnostics('lookup interrupts argument evaluation and chains the original exception', b'''<?php
        function side(){echo 'unexpected';return [];}
        class C {static function ok(){} static function run(){
            set_error_handler(function(){throw new Exception('prior');});
            try {call_user_func_array('self::ok',side());}
            catch(TypeError $e){echo $e->getMessage(),$e->getPrevious()->getMessage();}
        }} C::run();''')
    diagnostics('shutdown binds weakly and appends new callbacks', b'''<?php declare(strict_types=1);
        function lastOne($v=9){echo $v;}
        register_shutdown_function(function(int ...$a){$a[]=5;var_dump($a,func_get_args());
            register_shutdown_function('lastOne');},'42',true);
        register_shutdown_function('lastOne',7);''')
    diagnostics('assertion strings distinguish interpolation from explicit concatenation', br'''<?php
        try{assert(false && "{$x}[] $x[01] $x[1] {$x['1']} {$x->f()}\x7f");}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && ("" . $x . "a"));}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && "{$x}\x7f\x00\n\xff");}catch(AssertionError $e){echo $e->getMessage();}''')
    diagnostics('assertions fold literal concatenation before execution', br'''<?php
        try{assert(false && (0xff . (2 . 'z')));}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && 1 . 2 + 3);}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && (1_000 + 0b101));}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && "a\xff\x00b");}catch(AssertionError $e){var_dump($e->getMessage(),$e->getTrace());}''')
    diagnostics('assertion groups follow precedence and associativity', b'''<?php
        try{assert(false && (1+2)*3+(1+2));}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && (1**2)**3+1**(2**3));}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && (float)2+(bool)false+(string)1);}catch(AssertionError $e){echo $e->getMessage();}
        try{assert(false && (1+2));}catch(AssertionError $e){echo $e->getMessage();}''')
    diagnostics('assertion text is generated only for direct calls', b'''<?php
        $a=assert(...); $n=2;
        try{assert($n+1===4);}catch(AssertionError $e){var_dump($e->getMessage(),$e->getTrace());}
        try{$a(false);}catch(AssertionError $e){var_dump($e->getMessage(),$e->getTrace());}
        try{assert(false,null);}catch(AssertionError $e){var_dump($e->getMessage(),$e->getTrace());}''')
    diagnostics('assert evaluates descriptions and throws the original object', b'''<?php
        class Text{function __toString(){echo 'converted';return 'abc';}}
        var_dump(assert(true,new Text));$failure=new LogicException('bad');
        try{assert(0,$failure);}catch(LogicException $e){var_dump($e===$failure,$e->getTrace());}
        try{assert(true,[]);}catch(TypeError $e){echo $e;}
        try{assert(false,123);}catch(AssertionError $e){echo $e;}''')
    diagnostics('assertion message truncates binary data but trace does not', b'''<?php
        try{assert(false,hex2bin('ff0062'));}catch(AssertionError $e){var_dump($e->getMessage(),$e->getTrace());}''')
    diagnostics('uncaught assertion', b'<?php function f($x){assert($x > 0);} f(0);', 255)
    diagnostics('naming the argument adds a count frame', b'''<?php
        try{count(9);}catch(Throwable $e){var_dump($e->getTrace());}
        try{count(value:9);}catch(Throwable $e){var_dump($e->getTrace());}
        try{count(9,0);}catch(Throwable $e){var_dump($e->getTrace());}''')
    diagnostics('sensitivity is local to the declaring frame', b'''<?php
        function checkIt(#[SensitiveParameter] $p){
            try{array_chunk($p,0);}catch(Throwable $e){return $e;}
        }
        $e=checkIt(['sample']);var_dump($e->getTrace(),$e->getTraceAsString());''')
    diagnostics('converted builtin argument survives a later failure', b'''<?php
        try{explode(123,[]);}catch(Throwable $e){var_dump($e->getTrace());}''')
    diagnostics('sensitive slots mask only their own arguments', b'''<?php
        function f(#[SensitiveParameter] $a,$b,#[SensitiveParameter] ...$rest){
            $a++;debug_print_backtrace();$trace=(new Exception)->getTrace();
            $args=$trace[0]['args'];var_dump($args,$args[0]->getValue(),$args['x']->getValue());
        } f(1,'visible',3,x:4);
        $g=fn(#[SensitiveParameter] $x)=>debug_backtrace();var_dump($g('hidden',42));''')
    diagnostics('sensitive values hide debug output but retain the input', b'''<?php
        $v=new SensitiveParameterValue('sample');var_dump($v,(array)$v,$v->__debugInfo());
        print_r($v);var_export([$v]);var_dump($v->getValue(),get_mangled_object_vars($v));''')
    diagnostics('sensitive type failure', b'<?php function f(#[SensitiveParameter] string $x){}f([]);', 255)
    diagnostics('sensitive wrapper rejects dynamic properties', b'<?php $v=new SensitiveParameterValue(1);$v->x=1;', 255)
    diagnostics('exception arguments freeze scalars but keep object identity', b'''<?php
        function capture(&$n,$o){$n++;$e=new Exception;$n++;$o->x++;return $e;}
        $n=2;$o=new stdClass;$o->x=5;$e=capture($n,$o);$trace=$e->getTrace();
        $trace[0]['args'][0]=12;var_dump($n,$e->getTrace(),$e->getTraceAsString());''')
    diagnostics('trace depth, receiver and argument flags', b'''<?php
        class C {function f($v){var_dump(debug_backtrace(),debug_backtrace(0,1),
            debug_backtrace(DEBUG_BACKTRACE_IGNORE_ARGS|DEBUG_BACKTRACE_PROVIDE_OBJECT),
            debug_backtrace(0,-1));debug_print_backtrace(DEBUG_BACKTRACE_IGNORE_ARGS,1);}}
        function run(){$c=new C;$c->f(42);}run();''')
    diagnostics('trace options reject arrays', b'<?php debug_backtrace([]);', 255)
    diagnostics('a literal fails at the reference call, after prior output',
                b'<?php $a = [1]; var_dump($a);\nfunction f(&$x) {} f(3);', 255)
    diagnostics('bare break stops the script before var_dump', b'<?php $a = [1]; var_dump($a);\nbreak;', 255)
    for op, level in product(['break', 'continue'], ['0', '2', '-1', '1.5', '"2"', '$x', '1+1']):
        body = f'while(false){{{op} {level};}}'
        diagnostics(body, ('<?php echo 1;\n'+body).encode(), 255)
    for body in ['function f(){break;}', 'while(false){try{}finally{continue;}}',
                 'while(false){try{}finally{while(false){break 2;}}}']:
        diagnostics(body, ('<?php echo 1;\n'+body).encode(), 255)
    compare_source('JSON callbacks observe earlier errors and unwind without wrapping exceptions', b'''<?php
        class C implements JsonSerializable {
            function jsonSerialize(): mixed {
                var_dump(json_last_error());json_decode('?');throw new Exception('stop');
            }
        }
        foreach([0,512,4194304,4194816] as $flags){
            json_encode(INF);
            try{json_encode([new C],$flags);}catch(Exception $e){echo $e;var_dump(json_last_error());}
        }''')
    compare_source('Nonfinite numbers allow later JSON callbacks but bad UTF-8 stops them', b'''<?php
        class C implements JsonSerializable {function jsonSerialize():mixed{echo 'called';return 1;}}
        foreach([INF,chr(255)] as $v){var_dump(json_encode([$v,new C]),json_last_error());}''')
    compare_source('JSON property names depend on the destination, even for valid JSON', br'''<?php
        $s='{"\u0000key":1}';
        var_dump(json_validate($s),json_decode($s),json_last_error(),json_decode($s,flags:JSON_OBJECT_AS_ARRAY));
        var_dump(json_decode('{"first":{},"second":{}}'));
        var_dump(json_validate('',depth:0),json_last_error());
        try{json_validate('1',flags:JSON_INVALID_UTF8_SUBSTITUTE);}catch(ValueError $e){echo $e->getMessage();}
        var_dump(json_last_error());''')
    compare_source('JSON throwing calls preserve the last error unless partial output wins', b'''<?php
        enum Unit{case A;}enum Backed:string{case A='01';}
        json_encode(INF);
        var_dump(json_encode(Backed::A, JSON_THROW_ON_ERROR),json_last_error());
        try{json_encode(Unit::A, JSON_THROW_ON_ERROR);}catch(JsonException $e){var_dump($e->getCode(),json_last_error());}
        var_dump(json_encode([Unit::A,STDIN],JSON_PARTIAL_OUTPUT_ON_ERROR|JSON_THROW_ON_ERROR),json_last_error_msg());
        var_dump(json_encode(value:[[1]],depth:1),json_last_error());''')
    compare_source('Error has a live line but only Exception declares a default', b'''<?php
        foreach ([new Error, new Exception, new ErrorException] as $e) {
            $r=new ReflectionObject($e); $p=$r->getProperty('line');
            var_dump($p->class,$p->hasDefaultValue(),$p->getValue($e),$r->getDefaultProperties());
        }''')
    compare_source('for lists keep references and skip unused reads', b'''<?php
        for($x,$i=&$a,$i=1;false,$i<4;$i++,$y){if($a==2)continue (0x1);echo $a;}''', b'13')
    compare_source('break stays inside finally', b'<?php try{echo 1;}finally{while(true){break;}echo 2;}', b'12')
    for body in ['goto M; m:', 'goto a; function f(){a:}', 'function f(){goto a;} a:',
                 'while(false){goto a;} while(false){a:}', 'goto a; switch(1){case 1:a:break;}',
                 'try{}finally{goto a;} a:', 'goto a; try{}finally{a:}', 'a: a:']:
        diagnostics(body, ('<?php echo "before";\n'+body).encode(), 255)
    compare_source('jump into catch skips binding but still runs finally', b'''<?php
        GOTO c; try {echo 1;} catch(Exception $e){c:var_dump(isset($e));} finally {echo 2;}''',
        b'bool(false)\n2')
    compare_source('jump frees iterator before entering another try', b'''<?php
        class A {function __destruct(){echo 1;}}
        foreach([new A] as $a){$a=null; goto x;} try{x:echo 2;}finally{echo 3;}''', b'123')
    diagnostics('constant warning messages can point at each other', b'''<?php
        #[Deprecated(B)] const A='a'; #[Deprecated(A)] const B='b';
        echo A,B; var_dump(defined('A'), constant('B'));''')
    diagnostics('class initializer warns once, inherited reads warn twice', b'''<?php
        class C { #[Deprecated] const A='a';
            #[Deprecated] const B=self::A; }
        class D extends C {} echo D::B,constant('D::B');''')
    diagnostics('invalid constant message points at the read', b'''<?php
        class C { #[Deprecated([])] const A=1; }
        echo C::A;''', 255)
    diagnostics('attribute on multiple global constants', b'<?php #[Deprecated] const A=1,B=2;', 255)
    diagnostics('deprecation survives void and assignment', b'''<?php
        #[Deprecated(since: '0', message: '0'), NoDiscard] function old(){return 3;}
        $x=old(); (void) old(); old(); echo $x;''')
    diagnostics('throwing on deprecation cancels the discard warning', b'''<?php
        #[NoDiscard] #[Deprecated] function f(){echo 'body';}
        set_error_handler(function($n,$m){echo $m;throw new Exception;});
        try{f();}catch(Throwable $e){echo 'caught';}''')
    diagnostics('invalid version traces the default message', b'''<?php
        #[Deprecated(since:[])] function f(){}
        f();''', 255)
    diagnostics('deprecated exception handler has no active file', b'''<?php
        #[Deprecated] function handle($e){echo $e->getMessage();}
        set_exception_handler('handle'); throw new Exception('caught');''')
    diagnostics('call warnings precede the callee in backtraces', b'''<?php
        set_error_handler(function(){debug_print_backtrace();});
        #[Deprecated] function f(){echo "entered";}
        function outer(){f();}
        outer(); register_shutdown_function('f');''')
    diagnostics('discard warns before execution', b'''<?php
        #[NoDiscard(message: 'important')] function f(){echo 'body';throw new Exception;}
        try { f(); } catch (Exception $e) {echo 'caught';}
        try { (void) f(); } catch (Exception $e) {echo 'caught';}
        #[NoDiscard] function gen(){yield 1;}
        gen();''')
    diagnostics('discard before type checking', b'''<?php
        #[NoDiscard] function f(int $n){}
        f([]);''', 255)
    diagnostics('discard validates the message only on demand', b'''<?php
        #[NoDiscard([])] function f(){echo 'body'; return 1;}
        $x=f(); (void) f();
        try {f();} catch (TypeError $e) {echo $e->getMessage();}''')
    for body in ['function f():?int {return;}', 'function f():mixed {return;}',
                 'function f():void {return (NULL);}', 'function f():never {if(false){return 1;}}',
                 'function f():void {yield 1;return 3;}', 'class A{function f():never{}} (new A)->f();',
                 '$f=fn():never=>1; $f();']:
        diagnostics(body, ('<?php echo "before";\n'+body).encode(), 255)
    compare_source('nested returns have independent contracts', b'''<?php
        function f():void {$g=fn()=>1; echo $g(); return;}
        function stop():never {throw new Error('x');}
        f(); try {stop();} catch(Error $e){echo $e->getMessage();}''', b'1x')
    for op, (arg, status) in product(['exit', 'die'], [
        ('', 0), ('-1', 255), ('257', 1), ('status: 7', 7), ('true', 1), ('null', 0),
        ('1.5', 1), ('"12"', 0), ('"a".chr(0)."b"', 0), ('[]', 255), ('1,2', 255),
    ]):
        diagnostics(f'{op}({arg})', f'<?php echo "A"; {op}({arg}); echo "B";'.encode(), status)
    diagnostics('strict exit rejects boolean', b'<?php declare(strict_types=1); exit(false);', 255)
    diagnostics('unpack exit status from a generator', b'''<?php
        function args(){yield 'status'=>258;} die(...args());''', 2)
    diagnostics('exit rejects a repeated status before stopping', b'''<?php
        try{exit(7,...['status'=>8]);}catch(Error $e){echo $e;}''', 0)
    diagnostics('exit resumes after the handler returns', b'''<?php
        set_error_handler(function(){echo 'H';});exit(...[3.75]);''', 3)
    compare_source('interrupted float exit prints the float before catch', b'''<?php
        set_error_handler(function(){echo 'H';throw new Exception;});
        try{die(status:3.75);}catch(Exception $e){echo 'C';}finally{echo 'F';}''', b'H3.75CF')
    diagnostics('inner exit wins status but outer float still prints', b'''<?php
        set_error_handler(function(){exit(9);});exit(3.75);''', 9)
    diagnostics('exit drains locals before shutdown but skips finally', b'''<?php
        class A {function __destruct(){echo 'D';}}
        function f() {$x=new A; try{exit(7);}finally{echo 'F';}}
        register_shutdown_function(function(){echo 'S';}); f();''', 7)
    diagnostics('string exit preserves status and stops later callbacks', b'''<?php
        register_shutdown_function(function(){echo 'S';exit('X');});
        register_shutdown_function(function(){echo 'T';}); exit(3);''', 3)
    diagnostics('exit from generator', b'<?php function g(){yield 1;exit(7);}foreach(g() as $v)echo $v;', 7)
    diagnostics('exit from internal callback', b'<?php array_map("exit", [7, 8]);', 7)
    compare_source('first class die converts an object', b'''<?php
        class A {function __toString(){return 'done';}} $f=die(...); $f(new A);''', b'done')
    compare_source('unpacked status dies before exit prints its string', b'''<?php
        class A {function __toString(){return 'S';} function __destruct(){echo 'D';}}
        exit(...[new A]);''', b'DS')
    diagnostics('dynamic die keeps its name in a string conversion trace', b'''<?php
        class A {function __toString(){throw new Exception;}}
        try{call_user_func_array('die',[new A]);}catch(Throwable $e){echo $e;}''', 0)
    compare_source('delegated keys do not advance the outer counter', b'''<?php
        function g(){yield 3=>1;yield from [10=>2,3=>3];yield 4;}
        foreach(g() as $k=>$v)echo $k,'/',$v,' ';''', b'3/1 10/2 3/3 4/4 ')
    compare_source('send, throw and return cross two delegations', b'''<?php
        function g(){try{$a=yield 1;yield $a;}catch(Throwable $e){yield $e->getMessage();}return 9;}
        function f($g){return yield from $g;}
        $g=f(f(g()));echo $g->send(7),$g->throw(new Exception('ok'));$g->next();echo $g->getReturn();''', b'7ok9')
    compare_source('first direct send through an indirectly primed relay', b'''<?php
        function leaf(){var_dump(yield 1); yield 2;}
        function relay($g){yield from $g;}
        $a=leaf(); $b=relay($a); $c=relay($b);
        var_dump($c->current(), $b->send(9)); $b->next(); var_dump($b->current());''')
    for method in [b'current()', b'send(42)']:
        compare_source(f'{method!r} recovers from an aborted shared generator', b'''<?php
            function leaf(){yield 1; throw new Exception;}
            function relay($g){try{yield from $g;}catch(ClosedGeneratorException $e){var_dump(yield 7);yield 8;}}
            $a=leaf(); $b=relay($a); $b->current();
            try{$a->next();}catch(Exception){}
            var_dump($b->''' + method + b''', $b->current());''')
    compare_source('a running generator can inspect its own yield', b'''<?php
        function g() { $g=yield 7=>1; var_dump($g->current(), $g->key(), $g->valid()); }
        $g=g(); $g->send($g);''')
    diagnostics('generator checks arity before priming', b'''<?php
        function g() { echo "entered"; yield 1; } g()->getReturn(1);''', 255)
    compare_source('closing a delegate runs inner finally first', b'''<?php
        function g(){try{yield 10;yield 20;}finally{echo 'i';}}
        function f(){try{yield from g();}finally{echo 'o';}}
        $g=f();echo $g->current();unset($g);''', b'10io')
    compare_source('delegate starts at current position and rejects a closed input', b'''<?php
        function g(){yield 1;yield 2;return 3;}
        function f($x){try{echo yield from $x;}catch(Error $e){echo $e->getMessage();}}
        $x=g();$x->next();foreach(f($x) as $v)echo $v;foreach(f($x) as $v)echo $v;''')
    diagnostics('a by-reference generator cannot delegate', b'<?php function &f(){yield from [];}', 255)
    compare_source('getReturn starts a generator with an unreachable yield', b'''<?php
        class C { function f():Generator|ArrayAccess|array {echo 'run';return 42;yield;} }
        $g=(new C)->f();echo 'before';echo $g->getReturn();''', b'beforerun42')
    compare_source('fresh send primes the generator and returns the second yield', b'''<?php
        function f(){echo 'A';$x=yield 10;echo $x;yield 20;return 30;}
        $g=f();echo 'B';echo $g->send(7);$g->next();echo $g->getReturn();''', b'BA72030')
    compare_source('throw into a suspended try, then into a closed generator', b'''<?php
        function f(){try{echo 's';yield 1;}catch(Exception $e){echo $e->getMessage();yield 2;}return 3;}
        $g=f();echo $g->throw(new Exception('E'));$g->next();
        try{$g->throw(new Exception('closed'));}catch(Exception $e){echo $e->getMessage();}
        echo $g->getReturn();''', b'sE2closed3')
    compare_source('interleaved generator locals and finally regions', b'''<?php
        function f($n){try{yield $n;yield ++$n;}finally{echo 'F',$n;}}
        $a=f(2);$b=f(7);echo $a->current(),$b->current();$a->next();unset($b);echo $a->current();unset($a);''', b'27F73F3')
    compare_source('generator aggregate yields through an implicit call', b'''<?php
        class A implements IteratorAggregate{function getIterator():Traversable{yield 'k'=>4;yield 2;}}
        var_dump([...new A]);''')
    for body in ['function f():int{yield 1;}', 'function f(){yield 1;}$g=f();$g->getReturn();',
                 'function f(){yield 1;}$g=f();$g->throw(new stdClass);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    transfers()
    diagnostics('nested functions cannot be installed twice', b'''<?php
        function install() {
            function nested() {}
        }
        install();
        try { install(); } catch (Throwable $e) { echo 'caught'; }''', 255)
    diagnostics('too few arguments show the partial frame', b'''<?php
        function f($x, $y) {}
        f(7);''', 255)
    diagnostics('missing required argument preserves earlier output',
                b'<?php $a = [1]; var_dump($a);\nfunction f($x) {} f();', 255)
    diagnostics('variadic type error uses the actual argument number', b'''<?php
        function f(int ...$items) {}
        f('1', 2, []);''', 255)
    diagnostics('variadic tail does not count as an optional fixed parameter',
                b'<?php function f($n, ...$rest) {} f();', 255)
    compare_source('cross-frame rethrow preserves identity and creation site', b'''<?php
        class Problem extends RuntimeException {}
        function make($x){return new Problem($x,42);}
        function go($e){try{throw $e;}catch(Exception $a){throw $a;}finally{echo 'F';}}
        $p=make('oops');try{go($p);}catch(LogicException){echo 'wrong';}catch(Throwable $e){
            var_dump($p===$e,$e instanceof Exception,$e->getMessage(),$e->getCode(),
                $e->getFile(),$e->getLine(),$e->getTraceAsString(),(string)$e);
        }''')
    compare_source('continue and break cross finally', b'''<?php
        for($i=0;$i<5;$i++){try{if($i==1)continue;if($i==3)break;echo $i;}finally{echo 'F';}}''', b'0FF2FF')
    compare_source('destructor throws while unwinding', b'''<?php
        class X {function __destruct(){throw new Exception('second');}}
        function f(){$x=new X;throw new Error('first');}
        try{f();}catch(Throwable $e){echo $e->getMessage(),$e->getPrevious()->getMessage();}''', b'secondfirst')
    compare_source('catch engine errors across frames', b'''<?php
        function f(int $n){return $n;}
        try{f([]);}catch(TypeError $e){echo $e->getMessage();}
        try{throw new stdClass;}catch(Error $e){echo $e->getMessage();}
        try{trigger_error('no',0);}catch(ValueError $e){echo $e->getMessage();}''')
    compare_source('TypeError formatting is a substring test', b'''<?php
        class Mine extends TypeError {}
        foreach([new TypeError('coffee, called in sick'),new Mine('coffee, called in sick'),
            new TypeError('coffee called in sick')] as $e){echo $e->getMessage(),PHP_EOL,$e,PHP_EOL;}''')
    compare_source('handler can throw even under suppression', b'''<?php
        set_error_handler(function($n,$s,$file,$line){echo error_reporting();throw new ErrorException($s,0,$n,$file,$line);});
        try{@trigger_error('quiet',E_USER_WARNING);}catch(ErrorException $e){
            var_dump($e->getMessage(),$e->getSeverity(),$e->getFile(),$e->getLine(),error_reporting(),error_get_last());
        }''')
    diagnostics('handler stack and strict false fallback', b'''<?php
        function a($n,$s){echo 'A',$n,$s;return 0;}
        function b($n,$s){echo 'B',$n,$s;return false;}
        var_dump(set_error_handler('a'),set_error_handler('b',E_USER_WARNING),get_error_handler());
        trigger_error('first');trigger_error('second',E_USER_WARNING);
        var_dump(restore_error_handler(),get_error_handler());error_clear_last();trigger_error('third');
        var_dump(error_get_last());restore_error_handler();@trigger_error('fourth');var_dump(error_get_last());''')
    diagnostics('reentrancy and reporting mask', b'''<?php
        function h($n,$s){echo $s;trigger_error('inner');}
        set_error_handler('h');$a=[];echo $a[5];restore_error_handler();
        $old=error_reporting(0);trigger_error('hidden');var_dump(error_get_last());error_reporting($old);''')
    diagnostics('a hidden notice can suppress a visible warning', b'''<?php
        ini_set('ignore_repeated_errors','1');
        @trigger_error('same');trigger_error('same',E_USER_WARNING);var_dump(error_get_last());
        ini_set('ignore_repeated_source','1');
        set_error_handler(function(){echo 'handled';return false;});
        trigger_error('same');error_clear_last();trigger_error('same');
        ini_restore('ignore_repeated_errors');trigger_error('same');var_dump(error_get_last());''')
    diagnostics('undefined variable and missing offset', b'''<?php
        var_dump($missing);echo $absent[0];var_dump(@$muted,error_get_last());''')
    diagnostics('property updates resume from the slot left by a handler', b'''<?php
        class Box {public $x;}
        foreach ([new Box,new stdClass] as $box) {
            unset($box->x);
            set_error_handler(function() use ($box) {$box->x=10;});
            var_dump($box->x++,$box->x);
            unset($box->x);
            var_dump($box->x,$box->x);
            restore_error_handler();
            unset($box->x);
            set_error_handler(function() use ($box) {$box->x=10;throw new Exception('stop');});
            try {$box->x+=2;} catch (Exception $e) {var_dump($box->x);}
            restore_error_handler();
        }''')
    diagnostics('undefined symbol updates wait for the warning handler', b'''<?php
        $n='x';
        set_error_handler(function(){var_dump(array_key_exists('x',$GLOBALS));$GLOBALS['x']=10;});
        $$n+=3;var_dump($x);unset($x);
        set_error_handler(function(){throw new Exception;});
        try{$GLOBALS[$n]++;}catch(Exception $e){var_dump(array_key_exists('x',$GLOBALS));}''')
    diagnostics('user fatal bypasses catch', b'''<?php
        function f(){trigger_error('bad',E_USER_ERROR);}
        try{f();}catch(Throwable $e){echo 'wrong';}''', 255)
    diagnostics('validate callbacks before storing them', b'''<?php
        class C { private static function hidden() {} }
        try {set_error_handler(['C','hidden']);} catch(TypeError $e){echo $e->getMessage();}
        try {set_exception_handler(null,1);} catch(ArgumentCountError $e){echo $e->getMessage();}
        var_dump(get_error_handler(),get_exception_handler());''')
    diagnostics('validate message before fatal deprecation and preserve raw level', b'''<?php
        try {trigger_error([],256);} catch(TypeError $e){echo $e->getMessage();}
        user_error(5,"256");''', 255)
    diagnostics('a throwing deprecation handler prevents the fatal', b'''<?php
        set_error_handler(function($n,$s){throw new Exception($s);},"8192");
        try {trigger_error("stop", "256");} catch(Exception $e){echo $e->getMessage();}
        echo "alive";''')
    diagnostics('handler receives both deprecation and user fatal', b'''<?php
        set_error_handler(function($n,$s){var_dump($n,$s,get_error_handler());});
        trigger_error('handled',E_USER_ERROR);echo 'after';''')
    diagnostics('failed reconstruction preserves the original fields', b'''<?php
        $old=new Exception('old',12);
        try {$old->__construct(123,'45',[]);} catch (TypeError $e) {
            echo $e->getMessage(),$e->getTraceAsString();
        }
        var_dump($old->getMessage(),$old->getCode());''')
    diagnostics('custom source location', b'''<?php
        throw new ErrorException('bad',0,2,'custom.php',75);''', 255)
    for location in ['"custom.php"', 'null,51', '"",-1', r'"a\0b",4294967298', r'"\0b",0']:
        diagnostics('exception location '+location, f'''<?php
            $e=new ErrorException('bad',0,2,{location});
            var_dump($e->getFile(),$e->getLine());throw $e;'''.encode(), 255)
    diagnostics('exception formatter can change the final location', b'''<?php
        class A extends Exception {function __toString():string {
            echo 'format';$this->file='custom';$this->line=3;return '';}}
        throw new A;''', 255)
    diagnostics('exception from formatter replaces original', b'''<?php
        class A extends Exception {function __toString():string {throw new Exception('nested');}}
        throw new A;''', 255)
    diagnostics('uncaught chain keeps both traces', b'''<?php
        function f($v){try{throw new Exception($v);}finally{throw new Error('second');}}
        f('first');''', 255)
    diagnostics('edited trace warns by key but numbers valid frames densely', b'''<?php
        $e = new Exception;
        (new ReflectionProperty($e, 'trace'))->setValue($e, [
            7 => null, ['line'=>42, 'file'=>'f'], 'str'=>false, ['args'=>null]
        ]);
        echo $e->getTraceAsString();''', 0)
    diagnostics('throwing an object created earlier', b'''<?php
        $e=new Exception('old');
        throw $e;''', 255)
