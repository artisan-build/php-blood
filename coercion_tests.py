"""Compare ordered operand pairs, including cases where both directions return 1."""

from itertools import product

from harness import FLAGS, PHP, run
from source_tests import compare_source

VALUES = [
    'null', 'false', 'true', '0', '1', '-1', '42', '-0.0', '1.5', '42.0',
    'INF', '-INF', 'NAN', "''", "'0'", "'00'", "'0e123'", "'0E456'", "'+42.0E0'",
    "' 42 '", "'42abc'", "'abc'", "'1.5'", "'.5'", "'1.'", "'1e'", "'INF'", "'NAN'",
    "hex2bin('3100ff')", "hex2bin('203432090a0d0b0c')", '[]', '[0]', "['0']",
    "['k'=>[1]]", "['k'=>['1']]", '[1,2]', '[1=>2,0=>1]', '[1=>3,0=>0]',
    '9007199254740993', '9007199254740992', 'PHP_INT_MAX', 'PHP_INT_MIN',
    "'9223372036854775807'", "'9223372036854775808'", "'9223372036854775809'",
    "'-9223372036854775809'", "'1e500'", "'2e500'", "'0e214987142012'",
]
OPS = ['==', '!=', '<>', '===', '!==', '<', '<=', '>', '>=', '<=>']


def comparisons():
    expressions = ','.join(f'$a {op} $b' for op in OPS)
    for left in VALUES:
        source = f"<?php $a={left}; foreach ([{','.join(VALUES)}] as $b) var_dump({expressions});".encode()
        ref = run([PHP, *FLAGS, '-d', 'display_errors=stderr'], source)
        actual = run(['./php_blood', '--php'], source)
        if ref[0] or ref[2] or actual != ref:
            for right in VALUES:
                probe = f'<?php $a={left}; $b={right}; var_dump({expressions});'
                compare_source(f'{left} vs {right}', probe.encode())
            raise SystemExit(f'iteration mismatch for {left}: {actual[0]}, {actual[2]!r}')
    print(f'{len(VALUES)**2} ordered pairs matched across {len(OPS)} operators')


def declarations():
    types = ['int', 'float', 'bool', 'string', 'array', 'mixed']
    cases = product([0, 1], types, VALUES, ['argument', 'return'])
    failures = 0
    for count, (strict, hint, value, position) in enumerate(cases, 1):
        signature = f'({hint} $x)' if position == 'argument' else f'($x): {hint}'
        source = f'''<?php declare(strict_types={strict});
            function f{signature} {{return $x;}}
            var_dump(f({value}));'''.encode()
        ref = run([PHP, *FLAGS, '-d', 'display_errors=stderr'], source)
        actual = run(['./php_blood', '--php'], source)
        if ref[0] == 255 and b'Uncaught TypeError:' in ref[2]:
            failures += 1
        elif ref[0]:
            raise SystemExit(f'Unexpected reference failure: {source!r}: {ref!r}')
        if actual != ref:
            raise SystemExit(f'{source!r}: PHP {ref!r}, Blood {actual!r}')
    print(f'{count} typed calls matched, including {failures} TypeErrors')


def union_declarations():
    hints = ['int|float', 'float|int', 'int|bool', 'float|string', 'string|int',
             'array|false|null', 'true|int', 'null', 'int|float|bool', 'false', 'bool|string', 'int|null']
    for strict, hint, position in product([0, 1], hints, ['argument', 'return']):
        signature = f'({hint} $x)' if position == 'argument' else f'($x): {hint}'
        source = f'''<?php declare(strict_types={strict});
            function f{signature} {{return $x;}}
            foreach ([{','.join(VALUES)}] as $v) {{
                try {{ var_dump(f($v)); }} catch (TypeError $e) {{ echo $e->getMessage(), PHP_EOL; }}
            }}'''.encode()
        compare_source(f'{hint} {position} strict={strict}', source)
    print(f'{4 * len(hints) * len(VALUES)} union and literal type checks passed')


def bitwise():
    compare_source('operand order in type errors', b'''<?php
        $o = new stdClass;
        try { 2 * $o; } catch (TypeError $e) { echo $e->getMessage(), PHP_EOL; }
        try { 2 + $o; } catch (TypeError $e) { echo $e->getMessage(), PHP_EOL; }
        try { 2 | $o; } catch (TypeError $e) { echo $e->getMessage(), PHP_EOL; }
    ''')
    values = ['PHP_INT_MIN', 'PHP_INT_MAX', '-1', '0', '1', '2', '63', '64', '65',
              'false', 'true', 'null', '1.75', "'125'", "'10.2'", "'2x'", "'ABC'",
              "hex2bin('ff0061')", '[]', 'new stdClass', 'INF', 'NAN']
    ops = ['<<', '>>', '|', '&', '^']
    for op in ops:
        source = f'''<?php $values = [{','.join(values)}];
            foreach ($values as $a) foreach ($values as $b) {{
                try {{ var_dump($a {op} $b); }} catch (Throwable $e) {{ echo $e->getMessage(), PHP_EOL; }}
            }}'''.encode()
        compare_source(f'bitwise {op}', source)
    compare_source('bitwise complement', f'''<?php foreach ([{','.join(values)}] as $v) {{
        try {{ var_dump(~$v); }} catch (Throwable $e) {{ echo $e->getMessage(), PHP_EOL; }}
    }}'''.encode())
    print(f'{len(ops)*len(values)**2} binary and {len(values)} unary bitwise comparisons passed')


def diagnostics(name, source, status=0):
    for mode, args in [('stderr', []), ('1', ['--inline'])]:
        reference = run([PHP, *FLAGS, '-d', 'display_errors=' + mode], source)
        actual = run(['./php_blood', '--php', *args], source)
        if reference[0] != status or actual != reference:
            raise SystemExit(f'{name} ({mode}): PHP {reference!r}, Blood {actual!r}')
    print('PASS', name)


def documents():
    for quote, indent, newline, body in product(['', '"', "'"], ['', '  ', '\t'], ['\n', '\r\n', '\r'],
            ['', 'DOC_2', '$x and {$x}', r'''\"'\n\x41\$x''', 'end\\', '  extra']):
        source = newline.join(['<?php', '$x="Kin";', f'var_dump(<<<{quote}DOC{quote}',
                               indent+body, '', indent+'last', indent+'DOC, __LINE__);'])
        compare_source(f'document {quote!r} {indent!r} {newline!r} {body!r}', source.encode())
    diagnostics('mixed line endings and non-ASCII marker',
                '<?php\rvar_dump(<<<終\r  終字\r\n \r  $missing\n  終, __LINE__);'.encode())
    for quote, prefix in product(['', "'"], [' ', '\t', '  first\n', '  first\n\t', '']):
        source = f'<?php\necho "before";echo <<<{quote}E{quote}\n{prefix}$x\n  E;'
        diagnostics(f'indentation {quote!r} {prefix!r}', source.encode(), 255)
    for body in ['', 'text', '$x\n', 'one\ntwo\n']:
        diagnostics(f'unterminated {body!r}', ('<?php echo <<<E\n'+body).encode(), 255)
    compare_source('indentation before escapes and interpolation', b'''<?php
$x="one\\ntwo";
var_dump(<<<E
  $x
  \\tend
  E);
''')


def quoted_strings():
    diagnostics('space switches from a variable to a constant naming a variable', br'''<?php
        const key = 'other'; $key = 'direct'; $other = 'indirect';
        echo "${key}|${key }|{${key}}";
    ''')
    diagnostics('braced call with independent document indentation', br'''<?php
        $f = 'substr';
        var_dump(<<<END
            {$f(<<<'END'
  before
  END, 2, 3)}
            END, __LINE__);
    ''')
    diagnostics('identifiers use original bytes', '''<?php
        $é = 1; $e\u0301 = 2; $🐘 = ['鍵' => 3];
        echo "$é $e\u0301 $🐘[鍵]";
        class École { public $名 = 4; }
        $élève = new ÉCOLE;
        var_dump("{$élève->名}", class_exists('école'));
    '''.encode())
    diagnostics('qualified UTF-8 names', r'''<?php
        namespace 庫;
        const 値 = 5;
        function 読む($引数 = 値) { return $引数; }
        var_dump(読む(), \庫\読む(引数: 6));
    '''.encode())
    for fmt in ['\\%03o', '\\x%02x', '\\X%02X']:
        literal = ''.join(fmt % n for n in range(256))
        compare_source(fmt, f'<?php echo "{literal}";'.encode(), bytes(range(256)))
    compare_source('Unicode escape boundaries including surrogates', br'''<?php
        var_dump("\u{0}\u{7f}\u{80}\u{7ff}\u{800}\u{d800}\u{ffff}\u{10000}\u{10ffff}");''')
    diagnostics('quotes, unknown escapes and multiline strings', br'''<?php
        var_dump('single\n\t\x30\'\\', "\n\r\t\v\e\f\"\\\$\q\xZ\x1g\1234", "$1 $!");
        var_dump("line one
line two",__LINE__);''')
    diagnostics('octal overflow before execution', br'''<?php
        echo 'before';if(false){echo "\777";}var_dump("\400");''')
    for escape in [br'\u{}', br'\u{ff', br'\u{xyz}', br'\u{110000}', br'\u{FFFFFFFFFFFF}']:
        diagnostics(str(escape), b'<?php echo 1; echo "'+escape+b'";', 255)
    compare_source('braces, keys, suffixes and escaped dollars', br'''<?php
        $a=['name'=>'Kin', 'nest'=>['v'=>7]]; $key='name';$s='abc';$o=new stdClass;$o->x='yes';
        var_dump("$a[name] {$a['name']} $a[$key] {$a['nest']['v']} $s[-1] {$s}z $o->x {$o->x} \$s");''')
    compare_source('leading zero in a simple interpolated key', br'''<?php
        $a=['01'=>'string',1=>'integer'];$s='abc';var_dump("$a[01] $a[1] $s[01]");''')
    compare_source('self concatenation, alias and property stringification', br'''<?php
        class A { public $x='start'; function __toString(){return '!';} }
        $a=new A; $s=false; $r=&$s; var_dump($s.=$s,$r,$a->x.=$a,$a);''')


def number_literals():
    magnitudes = [0, 7, 15, 255, 2**53+1, 2**63-1, 2**63, 2**63+1, 2**64-1, 2**80+2**27+1]
    for fmt in ['_d', '#_x', '#_b', '#_o']:
        literals = [sign + format(n, fmt) for n in magnitudes for sign in ['', '-']]
        diagnostics(fmt, f"<?php var_dump({','.join(literals)});".encode())
    diagnostics('mantissas and defaults', b'''<?php
        const A=0XDE_AD; function f($v=0O7_5) {return $v;}
        var_dump(A,f(),0777,0_1,09.0,09e0,.1_2,1.e+0_2,-0.0,0B101,1e500,PHP_INT_MIN,-9223372036854775808);''')
    for literal in ['09', '0_8', '1__2', '0x_FF', '1e_2', '1._0', '0b1_']:
        diagnostics(literal, f"<?php echo 'unreachable';\nvar_dump({literal});".encode(), 255)
    for literal, context in product(['0o89', '0b102', '0x1.2', '1e+', '1'+'a'*34],
                                    ['echo {};', 'return {};', 'f(1, {});', 'const C=[{}];']):
        diagnostics(context.format(literal), ('<?php '+context.format(literal)).encode(), 255)
    diagnostics('adjacent operators', b'<?php var_dump(1and true, 0or false, 1instanceof stdClass);')


def powers():
    values = ['PHP_INT_MIN', 'PHP_INT_MAX', '-3', '-2', '-1', '-0.0', '0', '1', '2', '3',
              '41', '63', '64', 'false', 'true', 'null', '0.5', '1.75', "'2'", "'2x'",
              "'abc'", '[]', 'new stdClass', 'INF', '-INF', 'NAN']
    for expr in ['+$a', '-$a', '$a ** $b']:
        inner = 'foreach ($values as $b)' if '$b' in expr else ''
        compare_source(expr, f'''<?php $values=[{','.join(values)}];
            foreach ($values as $a) {inner} {{
                try {{ var_dump({expr}); }} catch (Throwable $e) {{ echo $e->getMessage(), PHP_EOL; }}
            }}'''.encode())
    diagnostics('power precedence and signed zero', b'''<?php
        var_dump(-2**2,(-2)**2,2**3**2,2**-2**2,~2**3,(int)2.5**2,(-2)**63,-2**63);
        var_dump(@0**-1,(-0.0)**-3,(-46)**45,(-46.0)**45,20047612231936.0**4);
        $a=2; $b=&$a; var_dump($a**=3**2,$b);''')


def string_steps():
    for op in ['++$x', '--$x', '$x++', '$x--', 'str_increment($x)', 'str_decrement($x)']:
        diagnostics(op, f'''<?php foreach ([true,false,null,1,-1,PHP_INT_MIN,PHP_INT_MAX,0.1,INF,NAN,
            '', '-4','zZ','0',' 9','9 ','1e2','0A','0!','!9','A0',[],new stdClass] as $x) {{
            try {{ $a={op}; var_dump($a,$x); }} catch(Throwable $e) {{ echo $e->getMessage(),PHP_EOL; }}
        }}'''.encode())
    compare_source('string carry and borrow via first-class functions', b'''<?php
        $up=str_increment(...); $down=str_decrement(...);
        foreach (['Z9','9Z','zZ','Zz','1e2','A0','1a0'] as $x) var_dump($up($x),$down($x));''')


if __name__ == '__main__':
    diagnostics('array mutators distinguish a call result from a reference and a literal', b'''<?php
        function copyOf() {global $a; return $a;}
        function &live() {global $a; return $a;}
        $a = [1,2,3];
        var_dump(array_pop(copyOf()), $a, array_pop(live()), $a, array_pop(($a)), $a);
        try {array_pop([1]);} catch (Error $e) {echo $e->getMessage();}''')
    diagnostics('binary floats preserve negative zero and round at single precision', b'''<?php
        var_dump(bin2hex(pack('GE',-0.0,-0.0)),unpack('Gsingle/Ewide',pack('GE',16777217,16777217)));''')
    diagnostics('runtime hex checks length before digits and accepts computed arguments', b'''<?php
        $f=hex2bin(...);$a='0';var_dump($f(string:$a.'f'),hex2bin('z'),hex2bin('zz'));
        if(false)hex2bin('bad');''')
    diagnostics('binary fields distinguish byte order, signed reads and repeated keys', br'''<?php
        $s=pack('nVJ',0x1234,0x89abcdef,-2);
        var_dump(bin2hex($s),unpack('nshort/Vword/Jwide',$s),unpack('C/C',$s,1),
            unpack('c*byte',"\xff\x80\x01"),unpack('H3one/h3two',$s));''')
    diagnostics('packing seeks and invalid digits preserve the warning order', br'''<?php
        var_dump(pack('C2X2@2',1,2),pack('H*','zaq'),pack('h5','1ab'));
        try {pack('C2',1);} catch(ValueError $e){echo $e->getMessage();}
        try {unpack('C','abc',-1);} catch(ValueError $e){echo $e->getMessage();}''')
    diagnostics('nonzero table selectors request all representable entities', b'''<?php
        $a=get_html_translation_table(table:-1,encoding:'ISO-8859-1');
        $b=get_html_translation_table(HTML_ENTITIES);
        var_dump(count($a),count($b),$a[chr(169)],array_slice($b,0,6),get_html_translation_table());''')
    diagnostics('XHTML distinguishes the two apostrophe encoders', br'''<?php
        $flags = ENT_QUOTES | ENT_XHTML;
        var_dump(htmlentities("'", $flags), htmlspecialchars("'", $flags),
            html_entity_decode('&apos;&#039;&amp;lt;', $flags));''')
    diagnostics('invalid UTF-8 consumes a partial character before the next starter', br'''<?php
        $s="A\xe1\xffB\xed\xa0\x80<\xc0\x80";
        var_dump(htmlspecialchars($s),htmlspecialchars($s,ENT_IGNORE),htmlspecialchars($s,ENT_QUOTES));''')
    diagnostics('data streams decode bytes before slicing', br'''<?php
        var_dump(file_get_contents('data:text/plain,a+b%2B%00%FF',offset:-3,length:2),
            file_get_contents('data://text/plain;base64,YQ=='),file_get_contents("data:,\xff"),
            file_get_contents('data:;base64,!!'),file_get_contents('data:,a',offset:-2));''')
    diagnostics('stream aliases share the position and only a short read sees EOF', br'''<?php
        file_get_contents('data:,first');
        $a=fopen('data:;base64,QQBC','rb'); $b=$a; $c=fopen('data:,ABC','r');
        var_dump($a,$c,fread($a,3),ftell($b),feof($a),ftell($c),fread($b,1),feof($a));
        var_dump(rewind($a),feof($b),stream_get_contents($b,offset:1),ftell($a));
        try { fread($a,0); } catch (Throwable $e) { echo $e; }''')
    diagnostics('closing a stream invalidates every alias but preserves its number', br'''<?php
        $a=fopen('data:,abc','rb'); $b=$a;
        var_dump(fread($a,5),feof($b),fseek($b,-2,SEEK_END),feof($a),ftell($a),fread($b,1));
        var_dump(fseek($a,offset:-1,whence:SEEK_CUR),ftell($b),fclose($a));
        var_dump($b,get_resource_id($b),get_resource_type($b),gettype($b),get_debug_type($b),is_resource($b));
        try { fread($b,[]); } catch (TypeError $e) { echo $e; }
        try { fclose($b); } catch (TypeError $e) { echo $e; }''')
    for context in ['STDOUT', '3']:
        diagnostics('invalid stream context '+context,
                    f'<?php file_get_contents("data:,abc",context:{context});'.encode(), 255)
    diagnostics('URL alphabets and strict base64 padding', br'''<?php
        $s="a b+~%\0\xff"; var_dump(urlencode($s),rawurlencode($s),urldecode('%2B+%xx'),rawurldecode('%2B+%xx'));
        foreach(['YQ','YQ=','YQ==','YQ===','Y=Q',"Y Q\n=="] as $s) var_dump(base64_decode($s),base64_decode($s,true));''')
    diagnostics('stream identity, explicit casts and numeric prefix comparisons', b'''<?php
        foreach ([STDIN,STDOUT,STDERR] as $v) {
            var_dump($v,is_resource($v),is_scalar($v),gettype($v),get_debug_type($v),
                get_resource_id(resource:$v),get_resource_type($v),(int)$v,(string)$v,
                $v==='2',$v=='2tail','2tail'<=>$v,serialize($v),var_export($v,true),print_r($v,true));
        }''')
    for expr in ['strlen(STDIN)', 'get_resource_type(1)', 'get_resource_id(null)', '$v=STDOUT; $v++']:
        diagnostics(expr, f'<?php {expr};'.encode(), 255)
    compare_source('formatted bytes, positions and signed padding', br'''<?php
        var_dump(sprintf('%2$s:%s:%1$s', "a\0b",'xyz'),sprintf("%'#6.2s", "\xff\0x"));
        var_dump(vsprintf('%*.*s',['width'=>6,2,'abcd']),printf('%%:%04d:%c',-4,256));
        foreach([0,-1,PHP_INT_MIN,PHP_INT_MAX] as $n){
            var_dump(sprintf('%+06d:%u:%x:%X:%o:%b',$n,$n,$n,$n,$n,$n));
            var_dump(sprintf('%.2d:%.2x:%5.2b:%-05u',$n,$n,$n,$n));
        }''')
    compare_source('literal sprintf reads variables later than a dynamic format', br'''<?php
        class T { function __toString(){ global $x; $x++; return 'T'; } }
        $t=new T; $f='%s:%d'; $x=1; var_dump(sprintf('%s:%d',$t,$x));
        $x=1; var_dump(sprintf($f,$t,$x)); $x=1; var_dump(sprintf('%s:%d',$t,$x,0));
        $x=1; var_dump(sprintf('%s:%s:%s',$t,$x,$x++));''')
    compare_source('each conversion freezes its own width and rereads later references', br'''<?php
        class T { function __toString(){ global $x; echo $x++; return sprintf('%02d',$x); } }
        $x=3; $t=new T; var_dump(vsprintf('%1$*2$s:%2$d:%1$*2$s',[$t,&$x]));''')
    diagnostics('printf finishes with empty fields while an exception is pending', br'''<?php
        class T { function __toString(){ echo 'cast'; throw new Exception('stop'); } }
        $t=new T;
        try { printf('before%5safter%s!', $t, $t); } catch (Throwable $e) { echo $e->getMessage(); }
        try { printf('%s%q', $t, 2); } catch (ValueError $e) { echo $e->getMessage(), $e->getPrevious()->getMessage(); }''')
    compare_source('version constants and limits of the target CLI', b'''<?php
        var_dump(PHP_VERSION, PHP_VERSION_ID, PHP_MAJOR_VERSION, PHP_MINOR_VERSION, PHP_RELEASE_VERSION,
            PHP_EXTRA_VERSION, PHP_INT_SIZE, PHP_FLOAT_DIG, PHP_FLOAT_MIN, PHP_FLOAT_MAX, PHP_FLOAT_EPSILON);''')
    compare_source('version labels use prefixes and numeric runs saturate', br'''<?php
        $versions=['','1','1.0','1.0.0','1.0preview','1.0pl','1.0a b','1.0apple','1.0!b','1.0.!b',
                   '1.0dev','1.0foo','1.0RC12','1.0rc2',"1.0\0rc",'1.9223372036854775807','1.9223372036854775808'];
        foreach ($versions as $a) foreach ($versions as $b) echo version_compare($a,$b,null),';';
        var_dump(version_compare(version2:'1.0pl',version1:'1.0',operator:'lt'));''')
    diagnostics('version operator names are case sensitive', b'<?php version_compare(1,2,"LT");', 255)
    diagnostics('decimal rounding, signs and numbered stars', br'''<?php
        foreach ([-0.0, -0.04, 0.125, 2.5, 3.5, 9.9999, 0.00009999, 1e-310, 1e308, INF, -INF, NAN] as $x) {
            var_dump(sprintf('%+08f:%.0E:%.2g:%+08H', $x, $x, $x, $x));
            var_dump(vsprintf('%1$*2$.*3$F:%1$.*4$h', [$x, 10, 2, -1]));
        }
        var_dump(sprintf('%.53f:%.54e', 0.1, 0.1));''')
    for call in ['sprintf("%q",1)', 'printf("prefix %s:%d",1)', 'vsprintf("%s",[])',
                 'sprintf("%.*s",-1,"abc")', 'vprintf("%*s",["3","abc"])', 'sprintf("%",1)']:
        diagnostics(call, ('<?php '+call+';').encode(), 255)
    diagnostics('append dimensions bind reference arguments', b'''<?php
        function fill(&$v){$v=7;}
        class C {function put(&$v){$v=8;}function take($v){}}
        $c=new C; $c->put($a[]); fill($a[][2]); $a[][]=3; $a[][1][]=4; $c->put(v:$a[]);
        try{$c->take($a[]);}catch(Error $e){echo $e->getMessage();}
        try{$c->take(v:$a[]);}catch(Error $e){echo $e->getMessage();}
        var_dump($a);''')
    diagnostics('forward argument mode delays an append read until runtime', b'''<?php
        $a=[]; echo 'before';
        try { take($a[1][]); } catch (Error $e) { echo $e->getMessage(); }
        function take($x) {}''')
    diagnostics('known value parameter rejects append during compilation', b'''<?php
        function take($x) {}
        $a=[]; echo 'before';
        try { take($a[1][]); } catch (Error $e) { echo $e->getMessage(); }''', 255)
    for expr in ['unset($a[][0])', '$a[] ??= 1', 'empty($a[0][])']:
        diagnostics(expr, ('<?php echo "before"; if(false){'+expr+';}').encode(), 255)
    diagnostics('base prefixes and overflow', br'''<?php
        foreach ([0, 1, 2, 8, 10, 16, 36, 37, 4294967298] as $base) {
            foreach (["1e3", "0b-11", "0b 11", "-0b11", "0b0b11", "0x-11", "0o77", "077",
                      "-8000000000000000", "FFFFFFFFFFFFFFFF", "\t+Z\0z"] as $s) var_dump(intval($s,$base));
        }''')
    diagnostics('conversion names and aliases', b'''<?php
        class T {function __toString(){return "INTEGER";}}
        $v="42x"; $r=&$v; var_dump(settype(type:new T, var:$v),$r,get_debug_type($r));
        var_dump(get_debug_type(new class extends T {}),get_debug_type(false),boolval("0"),
                 floatval("2.5x"),doubleval(true),strval(new T),fdiv(1,-0.0),fdiv(-1,0));''')
    diagnostics('minimum ties depend on the call site', b'''<?php
        $f=min(...);$a=[1,1.0];
        var_dump(min(1,1.0),max(1,1.0),min($a),min(...$a),$f(1,1.0),call_user_func_array('min',$a));
        var_dump(min(1,'1'),min(1,'1',2),max([1=>1],[2=>2]),max(...[[1=>1],[2=>2]]));
        var_dump(max(1,NAN),max([1,NAN]),max(...[1,NAN]),max(...[PHP_INT_MAX,NAN]),min(NAN,PHP_INT_MAX));''')
    for call in ['min()', 'max([])', 'min(new stdClass)', 'max(1,values:2)', 'min(extra:1)']:
        diagnostics(call, ('<?php try{'+call+';}catch(Throwable $e){echo $e;}').encode())
    diagnostics('signed zero, overflow and logarithm bases', b'''<?php
        var_dump(abs(PHP_INT_MIN),abs('-3'),abs('-3.0'),ceil(-0.25),floor(-0.0),sqrt(-1),fmod(1,0));
        var_dump(log(5,1),log(5,10),log(5)/log(10),atan2(y:-1,x:2),hypot(3,4));
        try{log('5',0);}catch(ValueError $e){echo $e;}
        var_dump(array_map(sqrt(...),[-1,0,3]),array_map('abs',[-1,'2',3]));''')
    diagnostics('padding checks values only when the string grows', b'''<?php
        var_dump(str_pad('x',8,'ab',STR_PAD_BOTH),str_pad('xy',2,'',99),
                 str_pad('x',5,pad_type:STR_PAD_LEFT),str_pad("\\x00",6,"\\xff\\x00",STR_PAD_BOTH));
        try{str_pad('x',2,'',99);}catch(ValueError $e){echo $e;}
        try{str_pad('x',2,'x',99);}catch(ValueError $e){echo $e;}''')
    diagnostics('integer division keeps the original arguments and low bits', b'''<?php
        var_dump(intdiv(PHP_INT_MAX,3),(int)(PHP_INT_MAX/3));
        try{intdiv(num2:0,num1:"5");}catch(Throwable $e){echo $e;}
        try{intdiv(1.5,[]);}catch(Throwable $e){var_dump($e->getTrace());}''')
    for call in ['settype($x,123)', 'settype($x,null)', 'settype($x,"binary")', 'settype($x,"resource")',
                 'settype(42,"int")', 'strval(new stdClass)', 'strval(value:new stdClass)', 'fdiv(1,[])']:
        diagnostics(call, ('<?php $x=1;'+call+';').encode(), 255)
    diagnostics('walks keep the active reference but isolate value parameters', b'''<?php
        $a=[1,2];$original=$a;$copies=[];
        array_walk($a,function($v)use(&$a){$v++;var_dump($a);});
        array_walk($a,function(&$v)use(&$copies,&$a){$copies[]=$a;$v++;});
        var_dump($a,$original,$copies);
        array_walk($a,function(&$v)use(&$a){if($v==2)$a=[4,5,6];echo $v;});
        array_walk($a,function(&$v,$k)use(&$a){if(!$k){unset($a[1]);$a[]=9;}$v++;});
        var_dump($a);''')
    diagnostics('walks bypass hooks and readonly setters but retain property types', b'''<?php
        class C { public int $p=42 {get{echo "GET";return $this->p;}set{echo "SET";$this->p=$value;}}
            private int $q=1; protected int $r=2; public int $uninitialized;
            public readonly int $x; function __construct(){$this->x=1;} }
        $c=new C;array_walk($c,function(&$v,$k){var_dump($k);$v++;});var_dump((array)$c);
        try{array_walk($c,function(&$v){$v="oops";});}catch(TypeError $e){echo $e->getMessage();}''')
    diagnostics('recursive walks separate nested copies and preserve aliases', b'''<?php
        $x=5;$a=[[1],['v'=>&$x],[],new stdClass];$b=$a;
        array_walk_recursive(array:$a,callback:function(&$v,$k,$d){if(is_int($v))$v+=$d;},arg:3);
        var_dump($a,$b,$x);''')
    diagnostics('walk distinguishes returned references, temporaries and unpacked cells', b'''<?php
        function &items(){global $a;return $a;}
        $a=[1];$inc=function(&$v){$v++;};array_walk(items(),$inc);
        $args=[$a,$inc];$copy=$args;array_walk(...$args);var_dump($a,$args[0],$copy[0]);
        array_walk(
            range(1,2),
            'var_dump');''')
    diagnostics('walk rejects literals', b'<?php array_walk([1],"var_dump");', 255)
    diagnostics('walk invalidated by callback', b'<?php $a=[1];array_walk($a,function($v)use(&$a){$a=null;});', 255)
    diagnostics('recursive walk cycle', b'<?php $a=[];$a[]=&$a;array_walk_recursive($a,"var_dump");', 255)
    diagnostics('multisort preserves string keys but counts them on append', b'''<?php
        $a=['x'=>2,5=>1,'y'=>3];$b=[10,11,12];$original=$b;
        array_multisort($a,$b);$a[]=4;var_dump($a,$b,$original);
        $columns=[[2,1,2],['a','b','c'],SORT_DESC];$copy=$columns;
        array_multisort(...$columns);var_dump($columns,$copy);
        $f=array_multisort(...);$f($b,SORT_DESC);var_dump($b);''')
    for call in ['sort($missing)', 'natsort()', 'ksort($a,1,2)', 'sort($a,[])',
                 'array_multisort($a,[1])', 'array_multisort($a,7)', 'array_multisort(1)']:
        diagnostics(call, ('<?php $a=[];'+call+';').encode(), 255)
    for call in ['strcmp(1,[])', 'strncmp(1,2,-1)', 'strnatcmp(1,[])', 'strnatcasecmp("a")', 'dechex([])']:
        diagnostics(call, ('<?php '+call+';').encode(), 255)
    for call in ['array_push()', 'array_push([],2)', 'array_push($GLOBALS,1)', 'array_push($a,x:3)',
                 'array_unshift($missing,1)', 'array_splice($a)', 'array_splice($a,"1",[])']:
        diagnostics(call, ('<?php $a=[];'+call+';').encode(), 255)
    for call in ['array_pad([],PHP_INT_MIN,0)', 'array_pad([1],3)', 'array_fill(1,-1,0)',
                 'array_fill(PHP_INT_MAX,2,0)', 'array_fill("a",4,2)', 'array_change_key_case([],[])']:
        diagnostics(call, ('<?php '+call+';').encode(), 255)
    diagnostics('fractional lengths', b'<?php var_dump(array_pad([1],2.5,null),array_fill(1,1.2,2));')
    diagnostics('unique values preserve different append keys and cursors', b'''<?php
        $a=[5=>'A',6=>'a',20=>'a'];next($a);
        foreach([SORT_STRING,SORT_REGULAR,SORT_NUMERIC,SORT_STRING|SORT_FLAG_CASE] as $flags){
            $b=array_unique($a,$flags);$b[]='c';var_dump(key($b),$b);
        }
        $x=1;$a=[&$x,1,'1',2];$b=array_unique($a);$x++;var_dump($b);''')
    diagnostics('unique values compare converted bytes and retain the first object', b'''<?php
        class Text {function __toString(){echo 'called';return "a\\0b";}}
        var_dump(array_unique([new Text,"a\\0b","a",new Text]),array_unique([new stdClass]));
        try{array_unique([new stdClass,1]);}catch(Throwable $e){echo $e;}''')
    diagnostics('regular uniqueness partitions equal mixed values without a stable tie break', b'''<?php
        $a=['a1','01',11,11,'01',1,true,2,1.0,1.0,'a01','a1',true,true,-0.0,-0.0,'a'];
        var_dump(array_unique($a,SORT_REGULAR));asort($a);var_dump($a);''')
    for call in ['array_combine([1],[])', 'array_combine([],3)', 'array_fill_keys(1,2)',
                 'array_count_values(1)', 'array_flip()', 'array_combine([new stdClass],[1])']:
        diagnostics(call, ('<?php '+call+';').encode(), 255)
    diagnostics('only combine and fill stringify array keys', b'''<?php
        $a=[true,false,1.5,null,[]]; var_dump(array_flip($a),array_count_values($a),
            array_combine($a,[1,2,3,4,5]),array_fill_keys($a,6));''')
    for source in [b'<?php ?>\n\n<?php declare(strict_types=1);', b'<?php declare(strict_types=true);',
                   b'<?php declare(strict_types="1");', b'<?php if(true): ?>unfinished',
                   b'<?php while(false):', b'<?php declare(strict_types=1);declare(strict_types=0);function f(int $a){}f("1");']:
        diagnostics(source.decode(), source, 255)
    for body in [r'use B\Foo; class Foo {}', r'class Foo {} use B\Foo;',
                 r'use function B\x; function x() {}', r'function x() {} use function B\x;',
                 r'use const B\C; const C=1;', 'const\n First=1,\n TrUe=2;', 'const false=0;']:
        diagnostics(body, ('<?php namespace A; '+body).encode(), 255)
    diagnostics('two bracketed namespaces cannot nest', b'<?php namespace A { namespace B {} }', 255)
    diagnostics('dirname preserves different arguments in direct and named traces', b'''<?php
        try { dirname(true,"0"); } catch (ValueError $e) { echo $e; }
        try { dirname(path:true,levels:"0"); } catch (ValueError $e) { echo $e; }''')
    compare_source('path flags prefer present fields and distinguish a trailing dot', br'''<?php
        foreach (["file", "file.", ".env", "a\0b/file.ext"] as $p) {
            var_dump(dirname($p),pathinfo($p),pathinfo($p,PATHINFO_EXTENSION|PATHINFO_FILENAME));
        }''')
    compare_source('byte ranges, numeric endpoints and rounding', b'''<?php
        var_dump(range('1','3'),range('1','03'),range('1','3',0.5),range('a','f',2.0),
            range(end:1,start:5,step:-2),range(0,0.3,.1),range(4.5,4.2,.1),range(1,0,.1),
            range(PHP_INT_MAX-3,PHP_INT_MAX,2),range(PHP_INT_MIN+3,PHP_INT_MIN,2));
        foreach([null,false,1,2.5,'x',[],new stdClass] as $v) echo gettype($v),';';''')
    diagnostics('range warnings leave caller inputs unchanged', b'''<?php
        $a='ab';$b=true;$c='1';var_dump(range($a,$b,$c),$a,$b,$c,range('a','3',.5),range('',2));''')
    for body in ['range(0,2,PHP_INT_MIN);','range(1,2,"0");','range(start:1,step:3);','range(-INF,0);',
                 'range(1,NAN);','range(1,2,INF);','range(1,null,-2);','range(true,3.0,-2);',
                 'range(1,2,[]);','declare(strict_types=1);range(false,1);','pow([],1);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    diagnostics('column index casts and exhausted integer keys', b'''<?php
        foreach([null,false,true,3.1,'01','2',-3,PHP_INT_MAX] as $k)
            var_dump(array_column([['v'=>7,'id'=>$k],['v'=>8]],'v','id'));''')
    for body in ['array_column([[1,[]]],0,1);','array_column([],[]);','array_column(array:[],index_key:"k");',
                 'declare(strict_types=1);array_column([],false);',
                 'class C{public $x{get{throw new Exception;}}}array_column([new C],"x");',
                 'class C{function __toString(){throw new Exception;}}array_column([],new C);',
                 'class C{function __isset($k){return true;}function __get($k){throw new Exception;}}array_column([new C],"x");']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    diagnostics('nullable and weak array bounds', b'''<?php
        var_dump(array_slice([1,2],null,null,null),array_chunk([1,2],'1'),array_reverse([1],null));''')
    for body in ['array_keys([],strict:true);','array_slice([],preserve_keys:true);','array_slice([],0,[]);',
                 'array_chunk([],0);','array_chunk([],1,[]);','array_values(1);','array_reverse([],true,1);',
                 'declare(strict_types=1);array_slice([],"1");']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    diagnostics('array arithmetic with mixed values', ('''<?php
        foreach (['''+','.join(VALUES)+''',new stdClass] as $v) {
            var_dump(array_sum([3,$v]), array_product([3,$v]),array_product([2.5,$v]));
        }''').encode())
    compare_source('totals as callbacks, named calls and overflow', b'''<?php
        $f=array_product(...);$a=[PHP_INT_MAX,2,-3];
        var_dump(array_sum(array:$a),$f($a),array_map('array_sum',[[1,2],[],[4.5]]));''')
    for body in ['array_sum();','array_product(null);','array_sum([],[]);','$f=array_sum(...);$f(false);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    diagnostics('cycle warning per path', b'<?php $a=[1];$a[]=&$a;var_dump(sizeof([$a,$a],1),count($a,1));')
    diagnostics('nullable count mode', b'<?php var_dump(count([],null));')
    for body in ['count(mode:1);', 'count();', 'count(null,2);', 'count(false);', 'sizeof([],"junk");',
                 'declare(strict_types=1);count([],true);', 'function f(){count(value:null);} f();',
                 '$f=sizeof(...);$f(false);']:
        diagnostics(body, ('<?php '+body).encode(), 255)
    string_steps()
    powers()
    number_literals()
    documents()
    quoted_strings()
    comparisons()
    declarations()
    union_declarations()
    bitwise()
    compare_source('comparison, bitwise, shift and concatenation precedence', b'''<?php
        var_dump(2 & 2 == 2, (2 & 2) == 2, 4 | 3 ^ 2 & 1, 2 << 2 + 1, 'a' . 8 >> 1);''')
    compare_source('all byte values survive direct and first-class calls', b'''<?php
        $read = ord(...); $write = chr(...);
        for ($i=0; $i<256; ++$i) var_dump(ord(chr($i)), $read($write($i)));''')
    diagnostics('byte boundaries, empty and multibyte strings', b'''<?php
        var_dump(chr(-1), chr(256), ord(''), ord('AB'), ord(hex2bin('c3a9')));
        var_dump(chr(null), ord(null), chr('60.5'));''')
    diagnostics('compound shift preserves the previous value after a throw', b'''<?php
        $n='45345some'; $n <<= 3;
        try { $n >>= -1; } catch (ArithmeticError $e) { echo $e->getMessage(); }
        var_dump($n);''')
    compare_source('named string casts follow parameter order and retain references', b'''<?php
        class Word { function __construct(public $s) {} function __toString(){echo $this->s; return $this->s;} }
        function take(string &$a, string $b, string ...$rest) {
            var_dump(func_num_args(), $a, $b, $rest); $a = 'changed';
        }
        $x = new Word('x'); $y = new Word('y');
        $args = ['b' => $y, 'a' => &$x, 'extra' => $y];
        take(...$args); var_dump($x, $y, $args);''')
    compare_source('exact union arm wins before __toString', b'''<?php
        class Text { function __toString() { echo 'converted'; return 'hello'; } }
        function preserve(string|Text $value) { return $value; }
        function convert(int|string $value) { return $value; }
        $v = new Text; var_dump(preserve($v) === $v, convert($v));''')
    compare_source('union accepts a callable or a false sentinel', b'''<?php
        function f(callable|false $v): false|callable { return $v; }
        $g = fn($n) => $n+1; var_dump(f($g)(2), f(false));''')
    diagnostics('switch warnings precede execution even in unreachable arms', b'''<?php
        echo 'start';
        switch (1) { case 1: echo 'once'; continue; default: echo 'never'; }
        while (false) { switch (0) { case 0: continue; } }
        switch (2) { case 1: while (false) { continue 2; } default; echo 'end'; }''')
    diagnostics('quiet string offsets use distinct integer rules', b'''<?php
        $s='a0c';
        foreach (['01','1x',' 1 ','+1','1.0',null,true,false,[],new stdClass,1.5,10e120,NAN,INF,-1,-4] as $k) {
            var_dump(isset($s[$k]),empty($s[$k]));
            try {var_dump($s[$k] ?? 'missing');} catch(TypeError $e){echo $e->getMessage();}
        }''')
    diagnostics('string offset conversions and repeated indexing', b'''<?php
        $s = 'abc';
        foreach (['01', '1x', '+1', ' 1 ', '1.1', null, true, [], 1.3] as $k) {
            try { var_dump($s[$k]); } catch (TypeError $e) { echo $e->getMessage(); }
        }
        var_dump($s[-1][0], $s[1][1]);''')
    diagnostics('byte writes pad with spaces and return only the assigned byte', b'''<?php
        $s = 'abc'; $alias =& $s; $copy = $s;
        var_dump($alias[5] = 'xy', $s, $copy, $s[-1] = hex2bin('ff00'), $s);
        var_dump($s[-7] = 'z', $s);
        try { $s[0] = ''; } catch (Error $e) { echo $e->getMessage(); }
        try { $s[] = 'x'; } catch (Error $e) { echo $e->getMessage(); }''')
    for expr in ['false && (unset) 1', '1 || (UnSeT) $v', 'null and [...42]', 'true or (unset) 1']:
        diagnostics('compiler skips '+expr, f'<?php echo 9; {expr};'.encode())
    for expr in ['false && ( ReAL ) 1', 'if(false){echo (unset) 1;}', '$v=false;$v && (unset) 1',
                 'echo (unset)\n1', 'class A {const X=(unset) 1;}', 'echo (unset)', 'echo (unset) (real) 1']:
        diagnostics('removed cast '+expr, f'<?php echo 9; {expr};'.encode(), 255)
    diagnostics('cast spelling inside strings and comments', b'''<?php
        const real=42;echo (real /* comment */);echo '(unset)'; /* (real) */''')
    for value in VALUES + ["'2.5px'", "'  -.5e2abc'", "'+'", "'0x20'", "'000123'", "'-0'",
                           '1e-5', '1e16', '1e17', '1.2345678901234567', '1e20']:
        diagnostics(f'casts of {value}', f'''<?php $x={value};
            var_dump((int)$x, (float)$x, (bool)$x, (string)$x, (array)$x, is_numeric($x));'''.encode())
    diagnostics('arithmetic conversions', b'''<?php
        foreach ([null,true,false,4,3.5,' 2 ', '1.5', '2e2', '7px'] as $x) {
            var_dump($x+2, 1-$x, $x*2, $x/2, $x%2);
        }''')
    compare_source('array comparison skips deleted keys', b'''<?php
        $x=[1,2,3]; unset($x[1]); $y=[2=>'3', 0=>1]; var_dump($x==$y, $x===$y, $x<=>$y);''')
    compare_source('concatenation precedence', b"<?php var_dump('a' . 1+2, '2' . 3 == 23);")
    for args in ['', '1', '[],7', '[],3', "[],3,'1'", "['this'=>1]", "[],0,'p',1"]:
        diagnostics('invalid extract '+args, f'<?php extract({args});'.encode(), 255)
    diagnostics('compact ignores absent this but warns on absent locals', b'''<?php
        var_dump(compact('this','absent',[42,[true]],null,new stdClass));''')
    diagnostics('recursive compact trace', b'<?php $x=[];$x[]=&$x;compact($x);', 255)
    diagnostics('empty compact trace', b'<?php compact();', 255)
    diagnostics('a quiet target can have a noisy name', b'''<?php
        var_dump(isset($$missing),empty($$missing),$$missing ?? 1);
        $n='x'; var_dump($$n,$GLOBALS[$n]);''')
    diagnostics('weak reference and return', b'''<?php
        function f(int &$i, float $j, bool $b): string {var_dump($i,$j,$b); return $i+$j;}
        $x='2.5'; var_dump(f($x,'3','0'),$x);''')
    diagnostics('reference checked before and after finally', b'''<?php
        function &f(&$x):int {try{return $x;}catch(TypeError $e){echo 'caught';$x=3;return $x;}
            finally{var_dump($x);$x='2';}}
        $x='1'; $y=&f($x); var_dump($x,$y); $y=7; var_dump($x);
        $z=[]; var_dump(f($z),$z);''')
    diagnostics('temporary survives cleanup without becoming an alias', b'''<?php
        function &f():int {try{return 1;}finally{echo 'finally';}} var_dump(f());''')
    diagnostics('failed return still creates an offset', b'''<?php
        function &f(&$a):int{return $a[1];} $a=[];
        try {f($a);}catch(Throwable $e){echo $e->getMessage();}var_dump($a);''')
    diagnostics('typed property prevents return coercion', b'''<?php
        class A {public string $x='1';} function &f($o):int{return $o->x;}
        $o=new A; try {$r=&f($o);} catch(TypeError $e){echo $e->getMessage();}var_dump($o->x);''')
    diagnostics('undefined typed reference', b'<?php function &f():int{return $x;} $y=&f();', 255)
    diagnostics('compile time deprecations', b'''<?php
        echo 'first'; if(false) var_dump((integer)2, (binary)2, (double)2, (boolean)2);
        function f(int $x=null): ?int {return $x;} var_dump(f(), f(null), f('2'));''')
    diagnostics('precision loss', b'''<?php
        var_dump('2.5'%2, 3.5%2, '2.5px'%2, PHP_INT_MAX+1, PHP_INT_MIN / -1, PHP_INT_MIN % -1);''')
    for expr in ['1/0', '1%0', "'abc'+1", '[]-1', "'23px'/0", 'true+[]']:
        diagnostics(expr, f"<?php echo 'before';\nvar_dump({expr}); echo 'after';".encode(), 255)
    diagnostics('isset stops before computing the next key', b'''<?php
        $a=[false,null,3]; $i=0; $name='a';
        var_dump(isset($missing,$a[$i++],),$i);
        var_dump(isset($$name,$GLOBALS['a'],$a[$i++],$a[$i++],$a[$i++],),$i);
        var_dump(isset($a[0],$a[2],)); unset($a[0],$a[2],); var_dump($a);''')
    for call in ['empty($x,)', 'isset()', 'unset()', 'isset($x,,)', 'unset(,)',
                 'unknown(1,\n,other())', 'var_dump(1,,)']:
        diagnostics(call, f"<?php echo 'before';\n{call};".encode(), 255)
    diagnostics('substr byte windows', br'''<?php
        $s="\x00\xc3\xa9\xff";
        foreach ([PHP_INT_MIN,-5,-4,-1,0,1,4,5,PHP_INT_MAX] as $i) {
            foreach ([PHP_INT_MIN,-5,-1,0,1,4,PHP_INT_MAX,null] as $n) {
                var_dump(bin2hex(substr(length:$n,string:$s,offset:$i,)));
            }
        }
        var_dump(substr(null,null,2.5),array_map(substr(...),[123,'ab'],[1,-1]));''')
    for call in ['substr(length:2)', 'substr("x",0,[])', 'substr(1,2,3,4)', 'substr("hi",,1)']:
        diagnostics(call, f'<?php {call};'.encode(), 255)
    diagnostics('strict substr', b'<?php declare(strict_types=1); substr(123,0);', 255)
    diagnostics('single-byte reverse folding and original spelling', br'''<?php
        for ($i=0;$i<256;$i++) {
            $b=chr($i); $s=$b.'A';
            var_dump(strripos($s,$b),strripos($s,$b.'a'),stripos($s,$b));
        }
        var_dump(stristr('aBcD','bc'),strchr('ababa','ba',before_needle:true),
            strrchr("ab\0cd",''),strrchr('ababa','ab'),strstr('ab','',true));''')
    diagnostics('forward and reverse search boundaries', br'''<?php
        foreach (["ababa","aBAbA","\xFF\x00a\x00A","aaaaa"] as $s) {
            foreach (["","a","AbA","aba","aa","\x00a","\xff","\xdf"] as $n) {
                for ($i=-5;$i<=5;$i++) {
                    var_dump(strpos($s,$n,$i),strrpos($s,$n,$i),stripos($s,$n,$i),strripos($s,$n,$i));
                }
            }
        }
        var_dump(substr_count('ababa','aba',length:5),array_map(strrpos(...),['ababa'],['aba']));''')
    compare_source('preg_quote escapes NUL and only the first byte of a delimiter', br'''<?php
        $s="\0a/#:\\-!{}";var_dump(preg_quote($s),preg_quote(delimiter:'/a',str:$s));
        var_dump(preg_quote($s,null),DIRECTORY_SEPARATOR,PATH_SEPARATOR);''')
    compare_source('quoted printable distinguishes raw and escaped NUL and soft breaks', br'''<?php
        var_dump(quoted_printable_decode("a=00b\0c"),quoted_printable_decode("a= \t\r\nb=  x="));
        var_dump(quoted_printable_encode(str_repeat('a',69)."\xc4\x85 \r\n \n"));''')
    compare_source('uuencode pads a short final line and ignores trailing input on decode', br'''<?php
        $s=str_repeat("\0X\xff",15).'Z';$wire=convert_uuencode(string:$s);
        var_dump($wire,convert_uudecode(string:substr($wire,0,-3).'ignored'));''')
    compare_source('strtr converts one entry eagerly and several per longest match', b'''<?php
        class R { public $n=0; function __toString(){return (string)++$this->n;} }
        $r=new R;
        var_dump(strtr('xx',['a'=>$r]),$r->n,strtr('aaaa',['a'=>'x','aa'=>$r]),$r->n);
        var_dump(strtr('ab','aba','123'),strtr('ab',['a'=>'b','b'=>'c']));''')
    compare_source('span masks use literal bytes and clamp both ends', br'''<?php
        var_dump(strspn('abc','a..z',length:PHP_INT_MAX),strpbrk("a\0b","\0"));
        foreach ([PHP_INT_MIN,-1,0,PHP_INT_MAX] as $offset) {
            var_dump(strcspn('abc','', $offset, PHP_INT_MIN),strspn('abc','abc',$offset,PHP_INT_MAX));
        }''')
    for call in ['str_contains("x")', 'strpos("x","",PHP_INT_MIN)', 'strrpos("x","x",2)',
                 'substr_count("a","",2)', 'substr_count("a","a",1,PHP_INT_MAX)',
                 'substr_count("a","a",1,PHP_INT_MIN)']:
        diagnostics(call, f'<?php {call};'.encode(), 255)
    diagnostics('legacy interpolation warns before execution', br'''<?php
        echo 'start'; $s=['key'=>'yes']; $x='test'; echo "${x}z${s['key']}\${x}";
        echo <<<TXT
        ${x}
        TXT;
        ''')
    diagnostics('word boundaries use the previous output byte', br'''<?php
        foreach(['a','A','a..e','z..a','..',"\0"] as $sep) {
            var_dump(ucwords(separators:$sep,string:"aaaa abcdaef\0b"));
        }
        var_dump(ucwords('', '..'),array_map(ucfirst(...),['abc','bcd']));''')
    diagnostics('slash handling over the entire byte range', br'''<?php
        $s=implode('',array_map(chr(...),range(0,255)));
        var_dump(addslashes($s),stripslashes(addslashes($s)),quotemeta($s));
        $escaped=addcslashes(characters:"\0..\xff",string:$s);
        var_dump($escaped,stripcslashes($escaped),stripcslashes(addcslashes('n','n')));
        foreach(['a\\','\X41','\xFz','\400\777\08\0','\x','\e\a\b\f\n\r\t\v'] as $x) {
            var_dump(stripslashes($x),stripcslashes($x));
        }''')
    diagnostics('byte transforms', br'''<?php
        foreach (['',"a\0\xffbc",'abcdef'] as $s) {
            foreach ([1,2,3,PHP_INT_MAX] as $width) {
                var_dump(str_split($s,$width),chunk_split($s,$width,"\0!"));
            }
            var_dump(strrev($s),chunk_split($s,separator:'|'));
        }
        var_dump(str_repeat('',PHP_INT_MAX),str_repeat(times:'2',string:123));
        var_dump(trim("\0\v\fX\f\v\0"),trim('.za.X.az.','z..a'),chop('.a.','..'));
        foreach (range(0,255) as $i) {
            $s=chr($i).'!'.chr($i);
            var_dump(lcfirst($s),ucfirst($s),ucwords($s.'abc'),str_rot13($s));
            var_dump(ltrim($s,"\0..\x7f"),rtrim($s,"\x80..\xff"),trim($s));
        }''')
    for call in ['str_repeat(123,-1)', 'str_split("",0)', 'chunk_split("x",PHP_INT_MIN)',
                 'declare(strict_types=1); strrev(1)']:
        diagnostics(call, f'<?php {call};'.encode(), 255)
    diagnostics('static value return preserves old aliases', b'''<?php
        class A{public static $a=1;} function f(){return 9;}
        $r=&A::$a; A::$a=&f(); var_dump($r,A::$a);''')
    diagnostics('a value return writes through an existing alias', b'''<?php
        function f(){echo 'called';return 42;}
        $a=[];$b=7;$c=&$b;var_dump($a[]=&$b,$b=&f(),$b,$c,$a);
        $a=[PHP_INT_MAX=>1];try{var_dump($a[]=&f());}catch(Error $e){echo $e->getMessage();}
        $fn=fn()=>8;var_dump($b=&$fn(),$c);''')
    diagnostics('reference expressions snapshot their results', b'''<?php
        class C{public $n=2;function &ref(){return $this->n;}function val(){return 5;}}
        $o=new C;$a=[];$copy=($a[]=&$o->n);$o->n++;var_dump($copy,$a);
        var_dump($x=&$o->ref());$x++;var_dump($x=&$o->val(),$o->n,$a);''')
    diagnostics('binary fields and limits', br'''<?php
        foreach ([PHP_INT_MIN,-3,-2,-1,0,1,2,3,PHP_INT_MAX] as $n) {
            var_dump(explode('aa','aaaaa',$n), explode('::','::x::::',$n), explode(',', '', $n));
            $sep="\0\xff";
            var_dump(implode($sep,explode($sep,"x\0\xffy\0\xff",$n)));
        }
        $f='implode'; $a=[1,2];
        var_dump(join($a,null), $f($a,null), implode($a,array:null), implode(':',[false,null,1.5,[]]));''')
    for call in ['implode([1,2],null)', 'join(1)', 'join(null)', 'implode(1)', 'implode(null)',
                 '$f="implode"; $f(1)', 'explode(null,123)', 'explode("", "x")', 'join([new stdClass])']:
        diagnostics(call, f'<?php {call};'.encode(), 255)
    diagnostics('recursive replacement alternates on shared references', b'''<?php
        $x=[1];$a=['k'=>&$x];$aliases=[];
        for($i=0;$i<6;$i++){
            try{var_dump(array_replace_recursive($a,$a));}catch(Error $e){echo $e->getMessage();}
            $aliases[]=&$x;
        }
        var_dump($a,$x);''')
    diagnostics('recursive collisions preserve plain null but cast referenced null', b'''<?php
        $x=null;$left=['a'=>null,'b'=>&$x,'c'=>[7=>1],'d'=>(object)['k'=>1]];
        $right=['a'=>2,'b'=>2,'c'=>[4=>3],'d'=>(object)['k'=>2]];
        var_dump(array_merge_recursive($left,$right),array_replace_recursive($left,$right),$left);''')
    for call in ['array_diff([],1)', 'array_merge(1)', 'array_replace()', 'array_merge(a:[1])',
                 'array_replace_recursive(other:[])','array_merge_recursive([],1)', 'array_replace(other:[])',
                 'array_diff(foo:[])', 'array_diff_key(foo:[1],array:[1],b:[3])',
                 'array_diff([],a:[],a:[])', 'array_intersect([],123)']:
        diagnostics(call, f'<?php {call};'.encode(), 255)
    diagnostics('invalid second argument', b'''<?php
        function f(int $i, ?string $x) {}
        f('2', []);''', 255)
    diagnostics('missing typed return', b'''<?php function f(): ?int {
        } f();''', 255)
    diagnostics('nested invalid return', b'''<?php
        function foo(string $x): int {
            return $x;
        }
        function bar() {foo('x');} bar();''', 255)
    diagnostics('trace arguments', b'''<?php
        function f($x,$a,$b,$c,$d,$e,$f,$g,$h) {return 1/0;}
        f('01234567890123456789', false, true, null, 0.0, 1.2345678901234567, NAN, INF, "a'b",hex2bin('010a00ff5c'));''', 255)
