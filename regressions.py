"""Small reductions and controls kept outside the frozen denominators."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from subprocess import PIPE, Popen
from tempfile import TemporaryDirectory

from formatted_tests import check_fixture
from harness import ARCHIVE, check, parse_fixture, read_fixture, run
from source_tests import survey


def fixture_controls():
    # Two interpreters cannot print the same PID. Check the upstream FILE
    # against the actual child, rather than accepting an arbitrary integer.
    _, source, expected, _ = read_fixture(ARCHIVE / 'ext/standard/tests/general_functions/getmypid_basic.phpt')
    with Popen(['./php_blood', '--php'], stdin=PIPE, stdout=PIPE, stderr=PIPE) as child:
        stdout, stderr = child.communicate(source, timeout=10)
        if child.returncode or stderr or stdout.strip() != expected.strip().replace(b'%d', str(child.pid).encode()):
            raise SystemExit('getmypid did not identify the running interpreter')
    optional = b'''<?php var_dump(function_exists('iconv_substr'), interface_exists('SessionHandlerInterface'),
                                  class_exists('DOMDocument'), defined('LIBXML_NOERROR'), function_exists('token_get_all'),
                                  function_exists('openssl_encrypt'), extension_loaded('openssl'));'''
    if run(['./php_blood', '--php'], optional) != (0, b'bool(false)\n' * 7, b''):
        raise SystemExit('Optional application extensions leaked into the default CLI')
    hashes = br'''<?php echo hash('xxh128', 'v2/views/home.blade.php'),
        hash('XXH128', "a\x00b", true, ['seed'=>-1]);'''
    key = b'155e95feca91f035de5b074dd0b45007' + bytes.fromhex('166fb51e8b43cca4657ae23ae06768e6')
    if run(['./php_blood', '--php'], hashes) != (0, key, b''):
        raise SystemExit('Blade cache key or seeded binary xxh128 byte order differs')
    file_hash = br'''<?php echo hash_file('XXH128', 'data:,a%00b', true, ['seed'=>-1]);
        try { hash_file('md5', "a\0b"); } catch (ValueError $e) { echo $e->getMessage(); }'''
    diagnostic = b'hash_file(): Argument #1 ($algo) must not contain any null bytes'
    if run(['./php_blood', '--php'], file_hash) != (0, key[32:] + diagnostic, b''):
        raise SystemExit('File hash bytes or PHP’s filename error attribution differ')
    hmac = br'''<?php echo hash_hmac('SHA256', "a\0b", "k\0y", binary:true);
        try { hash_hmac('xxh128', '', 'fixture'); }
        catch (ValueError $e) { echo get_class($e->getTrace()[0]['args'][2]); }'''
    mac = bytes.fromhex('20b3a393e9f0e606ae91954f1f871ebd5cd9c3a8f26e7b22beaed26ab4891891')
    if run(['./php_blood', '--php'], hmac) != (0, mac + b'SensitiveParameterValue', b''):
        raise SystemExit('Binary HMAC or sensitive key trace differs')
    cbc = br'''<?php $tag = 'old'; $cipher = 'aes-256-cbc';
        $iv = str_repeat('i', openssl_cipher_iv_length($cipher));
        echo openssl_encrypt('1234567890abcdef', $cipher, str_repeat('ab', 16), 0, $iv, $tag);
        var_dump($tag);'''
    if run(['./php_blood', '--php', '--openssl'], cbc) != (0, b'4GgmUNr+qBrr6+p8vMENh4Xm2rlAokbJsLcn3b98pcM=NULL\n', b''):
        raise SystemExit('CBC padding or output tag differs')
    tokenizer = ['./php_blood', '--php', '--tokenizer']
    tokens = br'''<?php
        echo token_name(T_PAAMAYIM_NEKUDOTAYIM), ':', token_name(259), "\n";
        foreach (["a<?php echo 1;?>\r\nb", "<?php @if(\")", "<?php @if(')"] as $s)
            echo json_encode(token_get_all($s)), "\n";'''
    expected = br'''T_DOUBLE_COLON:UNKNOWN
[[267,"a",1],[394,"<?php ",1],[291,"echo",1],[397," ",1],[260,"1",1],";",[396,"?>\r\n",1],[267,"b",2]]
[[394,"<?php ",1],"@",[287,"if",1],"(","\"",[268,")",1]]
[[394,"<?php ",1],"@",[287,"if",1],"(",[268,"')",1]]
'''
    if run(tokenizer, tokens) != (0, expected, b''):
        raise SystemExit('Template boundaries or incomplete directive tokens differ')
    if run(tokenizer, b'<?php token_get_all(\'<?php echo `cmd`;\');')[0] != 2:
        raise SystemExit('Refusing a partial token stream must release its intermediate values')
    dom = ['./php_blood', '--php', '--dom-html']
    markup = '''<?php
        $d = new DOMDocument;
        $d->loadHTML('<SPAN CLASS=blue>é&amp;&#233;<!--skip--><b>B</b></SPAN>');
        $s = $d->getElementsByTagName('span')->item(0);
        echo $d->getElementsByTagName('SPAN')->length, ':', $s->getAttribute('class'), ':', $s->nodeValue;
        foreach ($s->childNodes as $n) echo ':', $n->nodeName;
        echo $s->childNodes->item(0)->nextSibling->nextSibling === $d->getElementsByTagName('b')->item(0);
        $d->loadHTML('<?xml encoding="UTF-8"><p>é</p>', LIBXML_HTML_NODEFDTD | LIBXML_NOBLANKS);
        echo ':', $d->getElementsByTagName('body')->item(0)->nodeValue, ':', count($d->getElementsByTagName('span'));'''
    if run(dom, markup.encode()) != (0, '0:blue:Ã©&éB:#text:#comment:b1:é:0'.encode(), b''):
        raise SystemExit('Legacy HTML encoding, case, sibling identity or document replacement differs')
    for value in [b'str_repeat("<br>",513)', b'str_repeat("<div>",34)', br'"a\0b"', b'"<p>x</p>", -1']:
        if run(dom, b'<?php $d=new DOMDocument; $d->loadHTML(' + value + b');')[0] != 2:
            raise SystemExit('Out-of-scope HTML must not yield a partial document')
    extensions = ['./php_blood', '--php', '--iconv', '--session-interfaces']
    conversion = br'''<?php var_dump(iconv('UTF-8', 'UTF-8//IGNORE', "a\xffb"),
                                  @iconv('UTF-8', 'UTF-8//IGNORE', "a\xc2"));'''
    if run(extensions, conversion) != (0, b'string(2) "ab"\nbool(false)\n', b''):
        raise SystemExit('iconv must distinguish illegal bytes from an incomplete final sequence')
    pdo = ['./php_blood', '--php', '--pdo-constants']
    if run(pdo, b'<?php echo PDO::FETCH_OBJ, ":", PDO::FETCH_GROUP | PDO::FETCH_ASSOC;') != (0, b'5:34', b''):
        raise SystemExit('Incorrect PDO fetch modes')
    if run(pdo, b'<?php class Db extends PDO {} new Db("sqlite::memory:");')[0] != 2:
        raise SystemExit('PDO metadata must not supply a working connection')
    sqlite = ['./php_blood', '--php', '--pdo-sqlite']
    factory = br'''<?php
        $db = PDO::connect('sqlite::memory:', null, null, [PDO::ATTR_STRINGIFY_FETCHES=>false]);
        echo get_class(new PDO('sqlite::memory:')), ':', get_class($db), ':', $db instanceof PDO;'''
    if run(sqlite, factory) != (0, br'PDO:Pdo\Sqlite:1', b''):
        raise SystemExit('PDO::connect must return the driver subclass, unlike new PDO')
    if run(sqlite, b'<?php PDO::connect("sqlite::memory:",null,null,[PDO::ATTR_STRINGIFY_FETCHES=>true]);')[0] != 2:
        raise SystemExit('Unsupported PDO options must not silently change fetch types')
    query = br'''<?php
        $a = new PDO('sqlite::memory:'); $b = new PDO('sqlite::memory:');
        foreach ([$a,$b] as $db) $db->prepare('create table t (id integer, name text)')->execute();
        $insert = $a->prepare('insert into t values (?,?)');
        $insert->bindValue(2,"O'Reilly"); $insert->bindValue(1,7,PDO::PARAM_INT); $insert->execute();
        $insert->bindValue(1,-3,PDO::PARAM_INT); $insert->bindValue(2,null); $insert->execute();
        foreach ([$a,$b] as $db) {
            $s=$db->prepare('select *,typeof(?) as kind from t order by id');
            $s->bindValue(1,7); $s->setFetchMode(PDO::FETCH_OBJ); $s->execute();
            echo json_encode($s->fetchAll()), json_encode($s->fetchAll());
        }'''
    expected = b'''[{"id":-3,"name":null,"kind":"text"},{"id":7,"name":"O'Reilly","kind":"text"}][][][]'''
    if run(sqlite, query) != (0, expected, b''):
        raise SystemExit('SQLite database isolation, binding types or cursor exhaustion differs')
    named = br'''<?php $db=new PDO('sqlite::memory:');
        $s=$db->prepare("select :v, ':v', :id, :v as again, typeof(:id)");
        $s->bindValue('id',3,PDO::PARAM_INT); $s->bindValue(':v','old'); $s->bindValue('v','new');
        $s->execute(); echo json_encode($s->fetchAll(PDO::FETCH_NUM));'''
    if run(sqlite, named) != (0, b'[["new",":v",3,"new","integer"]]', b''):
        raise SystemExit('Named bindings must share a slot across spellings and leave quoted markers alone')
    direct = br'''<?php $db=new PDO('sqlite::memory:');
        $db->exec('create table t(x real)');
        var_dump($db->exec('insert into t values(1.0000000000000002),(-0.125) returning x'),$db->exec('select x from t'));
        echo serialize($db->query('select x from t',PDO::FETCH_COLUMN,0)->fetchAll());'''
    if run(sqlite, direct) != (0, b'int(2)\nint(2)\na:2:{i:0;d:1.0000000000000002;i:1;d:-0.125;}', b''):
        raise SystemExit('SQLite exec reports the connection change count and query preserves double precision')
    counts = br'''<?php
        $db = new PDO('sqlite::memory:');
        foreach (['create table t(id integer primary key)', 'insert into t values(3),(9)',
                  'select * from t where id=0', 'select * from t', 'create table other(id)',
                  'update t set id=id where id=0', 'delete from t', 'drop table t', 'drop table if exists t'] as $sql) {
            $stmt = $db->prepare($sql); $stmt->execute();
            echo json_encode([$stmt->rowCount(), $db->lastInsertId('unrelated')]);
        }'''
    if run(sqlite, counts) != (0, b'[0,"0"][2,"9"][2,"9"][0,"9"][2,"9"][0,"9"][2,"9"][2,"9"][2,"9"]', b''):
        raise SystemExit('SQLite empty result counts or last insert ID differs')
    returning = br'''<?php $db=new PDO('sqlite::memory:');
        $db->prepare('create table t(id integer primary key, n text unique)')->execute();
        foreach (["insert into t(n) values ('a'),('b') returning id,n",
                  "insert or ignore into t(n) values ('a') returning id",
                  "update t set n='c' where id=2 returning n", "delete from t where id=1 returning id",
                  "select * from t"] as $sql) {
            $s=$db->prepare($sql); $s->execute();
            echo json_encode([$s->rowCount(),$db->lastInsertId(),$s->fetchAll(PDO::FETCH_NUM)]);
        }'''
    if run(sqlite, returning) != (0, b'[0,"2",[[1,"a"],[2,"b"]]][0,"2",[]][0,"2",[["c"]]][0,"2",[[1]]][0,"2",[[2,"c"]]]', b''):
        raise SystemExit('SQLite RETURNING must deliver rows and persist writes independently of rowCount')
    if run(sqlite, b'<?php new PDO("sqlite:other.db");')[0] != 2:
        raise SystemExit('Only private in-memory SQLite databases are allowed')
    indexed = br'''<?php $db = new PDO('sqlite::memory:');
        $db->prepare('create table t (n integer)')->execute();
        $db->prepare('insert into t values (5),(9)')->execute();
        $db->prepare('create unique index idx on t(n)')->execute();
        $s = $db->prepare('select n from t indexed by idx order by n desc');
        $s->execute(); echo json_encode($s->fetchAll(PDO::FETCH_NUM));'''
    if run(sqlite, indexed) != (0, b'[[9],[5]]', b''):
        raise SystemExit('Creating an index must populate it with existing rows')
    if run(sqlite, indexed + b'$db->prepare("reindex idx")->execute();')[0] != 2:
        raise SystemExit('Index creation permission must end with the statement')
    foreign = br'''<?php $db=new PDO('sqlite::memory:'); $other=new PDO('sqlite::memory:');
        $db->exec('pragma foreign_keys=on');
        $db->exec('create table p(id integer primary key)');
        $db->exec('create table c(pid integer references p(id) on delete cascade)');
        $db->exec('insert into p values(3)'); $db->exec('insert into c values(3),(3)');
        $db->beginTransaction(); $db->exec('pragma foreign_keys=off');
        echo $other->query('pragma foreign_keys')->fetchColumn(), $db->exec('delete from p');
        echo $db->query('select count(*) from c')->fetchColumn(); $db->rollBack();
        echo $db->query('select count(*) from c')->fetchColumn();'''
    if run(sqlite, foreign) != (0, b'0102', b''):
        raise SystemExit('SQLite must isolate foreign key settings and roll back cascaded deletes')
    rollback = br'''<?php $db = new PDO('sqlite::memory:');
        $db->prepare('create table t(id integer primary key)')->execute();
        $db->beginTransaction();
        $db->prepare('insert into t values(7)')->execute();
        $db->exec('SAVEPOINT a');
        $db->prepare('insert into t values(9),(12)')->execute();
        $n = $db->exec('ROLLBACK TO SAVEPOINT A');
        $s = $db->prepare('select id from t'); $s->execute();
        echo json_encode([$n,$db->lastInsertId(),$db->inTransaction(),$s->fetchAll(3)]);
        $db->rollBack(); $s->execute();
        echo json_encode([$s->rowCount(),$db->lastInsertId(),$db->inTransaction(),$s->fetchAll(3)]);'''
    if run(sqlite, rollback) != (0, b'[2,"12",true,[[7]]][2,"12",false,[]]', b''):
        raise SystemExit('SQLite rollback must restore rows without rewinding connection counters')
    retry = br'''<?php $db=new PDO('sqlite::memory:');
        $db->prepare('create table t(id integer primary key)')->execute();
        $s=$db->prepare('insert into t values(?)');
        foreach ([7,7,9] as $id) {
            $s->bindValue(1,$id,1);
            try { $s->execute(); } catch (PDOException $e) {
                echo json_encode([$e->getCode(),$e->errorInfo,$e->getTrace()[0]['function']]);
            }
            echo json_encode([$s->errorCode(),$s->rowCount(),$db->lastInsertId()]);
        }'''
    expected = (b'["00000",1,"7"]["23000",["23000",19,"UNIQUE constraint failed: t.id"],"execute"]'
                b'["23000",1,"7"]["00000",1,"9"]')
    if run(sqlite, retry) != (0, expected, b''):
        raise SystemExit('A failed execution keeps the prior row count, and a successful retry clears SQLSTATE')
    cursor = br'''<?php $db=new PDO('sqlite::memory:');
        $s=$db->prepare('select 2 as id,null as v union all select 4,0 union all select 9,8');
        $s->setFetchMode(PDO::FETCH_COLUMN,1); $s->execute();
        try { $s->fetchColumn(2); } catch (ValueError $e) { echo $e->getMessage(); }
        echo json_encode([$s->fetch(),$s->fetchAll(),$s->fetchColumn(2)]);
        $s->execute(); echo json_encode([$s->fetchColumn(1),$s->fetchAll(PDO::FETCH_COLUMN)]);
        $s->execute(); $s->closeCursor(); echo json_encode([$s->columnCount(),$s->fetch()]);'''
    if run(sqlite, cursor) != (0, b'Invalid column index[0,[8],false][null,[4,9]][2,false]', b''):
        raise SystemExit('PDO fetch methods must share one position even when column selection fails')
    quote = br'''<?php $db=PDO::connect('sqlite::memory:');
        echo $db->quote("\xffO'Reilly",PDO::PARAM_INT);
        try { $db->quote("a\0b",PDO::PARAM_LOB); }
        catch (PDOException $e) { echo json_encode([$e->getCode(),$e->errorInfo,$e->getMessage()]); }'''
    expected = b"'\xffO''Reilly'" + b'[0,null,"SQLite PDO::quote does not support null bytes"]'
    if run(sqlite, quote) != (0, expected, b''):
        raise SystemExit('SQLite quoting must preserve non-UTF-8 bytes but reject NUL even for LOBs')
    selectors = br'''<?php $db=new PDO('sqlite::memory:');
        $s=$db->prepare("select json_extract(?, '$[0]'), json_extract(?, '$[1]'), json_type(?, '$[2]'), json_type(?, '$[3]')");
        for ($i=1;$i<=4;$i++) $s->bindValue($i, '[42,"42",null]');
        $s->execute(); echo json_encode($s->fetchAll(PDO::FETCH_NUM));'''
    if run(sqlite, selectors) != (0, b'[[42,"42","null",null]]', b''):
        raise SystemExit('SQLite JSON selectors must distinguish numbers, strings, explicit null and missing keys')
    for sql in [b"attach ':memory:' as other", b'pragma database_list', b'select 1;select 2',
                b"select json_set('{}', '$.a', 1)",
                b"select load_extension('unused')", b'begin', b'create virtual table idx using fts5(t)']:
        for call in [b'prepare("%s")->execute()', b'query("%s")', b'exec("%s")']:
            if sql == b'begin' and call.startswith(b'exec'):
                continue  # Explicit transaction commands are supported through exec.
            if run(sqlite, b'<?php $db=new PDO("sqlite::memory:"); $db->' + call % sql + b';')[0] != 2:
                raise SystemExit(f'Out-of-scope SQLite operation accepted: {call % sql!r}')
    source = br'''<?php
        class Id implements SessionIdInterface { public function create_sid(): string { return 'id'; } }
        $s = "a\xc3\xa9\xf0\x9f\x8c\x8aZ";
        var_dump(new Id instanceof SessionIdInterface, iconv_strlen($s), iconv_substr($s,-3,-1),
                 @iconv_substr("a\xff",0,1), iconv_strlen("\xf8\x88\x80\x80\x80"));'''
    if run(extensions, source) != (0, 'bool(true)\nint(4)\nstring(6) "é🌊"\nbool(false)\nint(1)\n'.encode(), b''):
        raise SystemExit('Session interface or iconv character boundaries differ from the application CLI')
    # A generated class map can exceed Linux's per-argument limit.
    main = b'<?php echo strlen(file_get_contents(__FILE__)), ":"; require __DIR__."/one.php";'
    one = b'<?php /*' + b'x' * 140000 + b'*/ require __DIR__."/two.php";'
    two = b'<?php echo "ok";'
    bundle = ['./php_blood', '--php', '--bundle', str(len(main)), '--inline',
              '--source-unit', 'one.php', str(len(one)), '--source-unit', 'two.php', str(len(two)),
              '--source-name', '/app/artisan']
    if run(bundle, main + one + two) != (0, f'{len(main)}:ok'.encode(), b''):
        raise SystemExit('Bundled sources lost their file boundaries')
    for payload in [main + one + two[:-1], main + one + two + b'x', main[:-1]]:
        if run(bundle, payload)[0] != 2:
            raise SystemExit('Accepted an incomplete or overlong source bundle')
    for mode, ordinary, candidates, expected in [
        ('--bundle', 64, 64, 0), ('--bundle', 65, 0, 2), ('--bundle', 1, 65, 2),
        ('--application-bundle', 64, 512, 0), ('--application-bundle', 65, 0, 2),
        ('--application-bundle', 1, 576, 0), ('--application-bundle', 1, 577, 2),
    ]:
        command = ['./php_blood', '--php', mode, '13']
        for i in range(ordinary):
            command.extend(['--source-unit', f'{i}.php', '0'])
        for i in range(candidates):
            command.extend(['--loader-unit', '0.php', f'c{i}.php', '0'])
        if run(command, b'<?php echo 1;')[0] != expected:
            raise SystemExit('Incorrect bundle group limit')
        if ordinary + candidates == 576:
            for i in range(64):
                command.extend(['--loader-unit', '1.php', f'd{i}.php', '0'])
            if run(command, b'<?php echo 1;')[0] != 0:
                raise SystemExit('Rejected a second loader at the manifest limit')
            if run(command + ['--loader-unit', '1.php', 'extra.php', '0'], b'<?php echo 1;')[0] != 2:
                raise SystemExit('Accepted an extra candidate from a second loader above the manifest limit')
            if run(command + ['--source-name', '/app/main.php', '--asset', 'extra', '0'], b'<?php echo 1;')[0] != 2:
                raise SystemExit('Assets must share the manifest entry limit')
    # The loop now spends one instruction per temporary cleanup group.
    for mode, iterations, succeeds in [('--bundle', 10000, False), ('--application-bundle', 75000, True),
                                       ('--application-bundle', 80000, False)]:
        loop = f'<?php for ($i=0;$i<{iterations};$i++) {{}} echo $i;'.encode()
        expected = (0, str(iterations).encode(), b'') if succeeds else (2, b'', b'Prototype execution limit on line 1\n')
        if run(['./php_blood', '--php', mode, str(len(loop))], loop) != expected:
            raise SystemExit('Incorrect bundle execution limit')
    application = ['./php_blood', '--php', '--application-bundle', '13', '--source-unit', 'pad.php']
    size = 6 * 1024 * 1024 - 13 - len('pad.php')
    payload = b'<?php echo 1;' + b' ' * size
    if run(application + [str(size)], payload) != (0, b'1', b''):
        raise SystemExit('Rejected an application bundle at the byte limit')
    if run(application + [str(size), '--', 'x'], payload)[0] != 2:
        raise SystemExit('Script arguments must also count against the application budget')
    read = b'''<?php foreach(new DirectoryIterator(__DIR__.'/res') as $f)
        if ($f->isFile()) echo $f->getBasename(), ':', file_get_contents($f->getPathname());'''
    assets = ['./php_blood', '--php', '--application-bundle', str(len(read)), '--source-name', '/app/index.php']
    files = ['--asset', 'res/data', '3', '--asset', 'res/bin/tool', '1']
    listing = ['--directory-order', 'res', 'bin,.,data,..']
    if run(assets + files + listing, read + b'\xff\0a\x80') != (0, b'data:\xff\0a', b''):
        raise SystemExit('Binary assets must preserve bytes and participate in directory listings')
    patterns = b'''<?php echo json_encode([glob('/app/res/*', GLOB_MARK),
        glob('/app/res/[bd]*', GLOB_NOSORT), glob('/app/res/???', GLOB_ONLYDIR),
        glob('/app/res/*.php', GLOB_NOCHECK)], JSON_UNESCAPED_SLASHES);'''
    listed = assets[:3] + [str(len(patterns)), *assets[4:], *files, '--directory-order', 'res', 'data,.,bin,..']
    expected = b'[["/app/res/bin/","/app/res/data"],["/app/res/data","/app/res/bin"],["/app/res/bin"],["/app/res/*.php"]]'
    if run(listed, patterns + b'abcd') != (0, expected, b''):
        raise SystemExit('Wildcard glob must distinguish sorted matches from supplied directory order')
    for directory, status in [('bin', 0), ('unknown', 2), ('data', 2), ('../..', 2)]:
        source = f'''<?php echo file_get_contents(__DIR__.'/res/{directory}/..//data');'''.encode()
        result = run(assets[:3] + [str(len(source)), *assets[4:], *files], source + b'abcd')
        if result[:2] != (status, b'abc' if status == 0 else b''):
            raise SystemExit('Stream reads may traverse only supplied directories within the bundle')
    times = b'''<?php var_dump(filemtime(__FILE__), filemtime(__DIR__.'/res/bin/../data'), filemtime(__DIR__.'/res//data'));'''
    dated = assets[:3] + [str(len(times)), *assets[4:], *files, '--mtime', 'index.php', '0']
    if run(dated + ['--mtime', 'res/data', '-3'], times + b'abcd') != (0, b'int(0)\nint(-3)\nint(-3)\n', b''):
        raise SystemExit('Supplied modification times must preserve zero and pre-epoch seconds')
    update = b'''<?php $f=__DIR__.'/res/data'; var_dump(touch($f, 0, 12), filemtime($f)); echo file_get_contents($f);'''
    touch = assets[:3] + [str(len(update)), *assets[4:], *files]
    if run(touch + ['--mtime', 'res/data', '-3'], update + b'abcd') != (0, b'bool(true)\nint(0)\nabc', b''):
        raise SystemExit('touch must update only the supplied modification time and preserve the contents')
    if run(touch, update + b'abcd')[0] != 2:
        raise SystemExit('touch must refuse files without explicit timestamp metadata')
    scratch = ['--scratch-directory', 'cache', '18']
    writable = b'''<?php $dir=__DIR__.'/cache'; var_dump(is_writable($dir), is_writeable($dir), is_writable($dir.'/new'));'''
    if run(assets[:3] + [str(len(writable)), *assets[4:], *scratch], writable) != (0, b'bool(true)\nbool(true)\nbool(false)\n', b''):
        raise SystemExit('A writable scratch directory does not make a missing child writable')
    write = br'''<?php $dir=__DIR__.'/cache'; $p=tempnam($dir, 'dir/'.str_repeat('a',70));
        echo strlen(basename($p)), ':', file_put_contents($p,"a\0b");
        rename($p, $dir.'/file'); var_dump(file_exists($p)); echo file_get_contents($dir.'/file');'''
    if run(assets[:3] + [str(len(write)), *assets[4:], *scratch], write) != (0, b'82:3bool(false)\na\0b', b''):
        raise SystemExit('Scratch rename must preserve bytes and remove the old name')
    for target in ('/res/data', '/cache/../index.php', '/cache/sub/file'):
        attempt = f'''<?php $p=tempnam(__DIR__.'/cache','test'); rename($p,__DIR__.'{target}');'''.encode()
        if run(assets[:3] + [str(len(attempt)), *assets[4:], *files, *scratch], attempt + b'abcd')[0] != 2:
            raise SystemExit('Scratch rename escaped its directory or overwrote a supplied asset')
    for extra in [[], ['--mtime', 'index.php', '2'], ['--mtime', 'missing', '0'], ['--mtime', 'res/data', '2.5']]:
        if run(dated + extra, times + b'abcd')[0] != 2:
            raise SystemExit('Missing, duplicate or malformed file metadata must not invent a timestamp')
    for name in ['../data', 'index.php', 'res/data', 'res//data']:
        if run(assets + files + ['--asset', name, '0'], read + b'abcd')[0] != 2:
            raise SystemExit('Accepted an invalid asset path or duplicate')
    include = b'<?php require __DIR__."/data.php";'
    if run(assets[:3] + [str(len(include)), *assets[4:], '--asset', 'data.php', '13'], include + b'<?php echo 1;')[:2] != (2, b''):
        raise SystemExit('An asset became executable source')
    render = '<?php function show($view,$data){extract($data);include __DIR__."/../views/$view.php";}'
    views = ['./php_blood', '--php', '--source-unit', 'src/render.php', render,
             '--loader-unit', 'src/render.php', 'views/line.php', '<b><?= $title ?></b>',
             '--source-unit', 'views/other.php', 'outside', '--source-name', '/app/main.php']
    page = b'''<?php require __DIR__."/src/render.php"; show('line',['title'=>'Hello']);'''
    if run(views, page) != (0, b'<b>Hello</b>', b''):
        raise SystemExit('A relative view include lost the calling scope')
    if run(views, page.replace(b"'line'", b"'other'"))[:2] != (2, b''):
        raise SystemExit('A computed view escaped its loader group')
    loader = '<?php class Loader { static function load() { require __DIR__."/target.php"; } }'
    source = b'''<?php require __DIR__."/loader.php";
        var_dump(class_exists("Target", false));
        Loader::load();
        var_dump(class_exists("Target", false));'''
    if run(['./php_blood', '--php', '--source-unit', 'loader.php', loader,
            '--source-unit', 'target.php', '<?php class Target {}',
            '--source-name', '/app/main.php'], source) != (0, b'bool(false)\nbool(true)\n', b''):
        raise SystemExit('Loading a class exposed declarations inside its methods too early')
    entry = '<?php require_once __DIR__."/../../lib/init.php";'
    front = ['./php_blood', '--php', '--source-unit', 'web/sub/index.php', entry,
             '--source-unit', 'lib/init.php', '<?php echo __FILE__;', '--source-name', '/app/start.php']
    source = b'<?php require __DIR__."/web/sub/index.php"; require_once __DIR__."/lib/init.php";'
    if run(front, source) != (0, b'/app/lib/init.php', b''):
        raise SystemExit('Parent-relative requires did not share the canonical file identity')
    if run(front, b'<?php echo realpath(__DIR__."/web/sub/"), ":", realpath(__DIR__."/web/../lib");') != (0, b'/app/web/sub:/app/lib', b''):
        raise SystemExit('Failed to resolve a directory proved by a bundled file')
    if run(front, b'<?php echo realpath(__DIR__."/we");')[0] != 2:
        raise SystemExit('Accepted a partial directory name as a supplied ancestor')
    info = b'''<?php class ConfigPath extends SplFileInfo {
        function __construct($name) { parent::__construct($name); }
        function getFilename(): string { return '['.parent::getFilename().']'; }
    }
    $file = new ConfigPath('/app/lib/init.php///'); $copy = clone $file;
    $file->__construct('/root.php');
    echo $file->getPath(), $file->getFilename(), $file->getBasename('.php'), ':',
         $copy, ':', $copy->getExtension(), ':', $copy->getRealPath();'''
    if run(front, info) != (0, b'[/root.php]root:/app/lib/init.php:php:/app/lib/init.php', b''):
        raise SystemExit('SplFileInfo lost the root slash, subclass override or cloned pathname')
    if run(front, b'<?php echo (new SplFileInfo("/etc/passwd"))->isFile();')[0] != 2:
        raise SystemExit('SplFileInfo answered a filesystem query outside the supplied bundle')
    listing = b'''<?php $d = dir('/app/web'); $h = $d->handle;
        echo $d->read(), ':', readdir($h), ':', ftell($h), ':';
        $d->rewind(); echo ftell($h), ':', $d->read(), ':', implode(',', scandir('/app/web'));
        $d->close();'''
    if run(front + ['--directory-order', 'web', 'sub,..,.'], listing) != (0, b'sub:..:8194:8194:sub:.,..,sub', b''):
        raise SystemExit('Directory reads lost the supplied order, shared cursor or stream position')
    cursor = b'''<?php $it = new RecursiveDirectoryIterator('/app/web', FilesystemIterator::SKIP_DOTS);
        foreach ($it as $key => $file) echo $key, ':', $it, ':', (int)$it->hasChildren();
        echo ':', $file, ':', (int)$it->valid();'''
    if run(front + ['--directory-order', 'web', '.,sub,..'], cursor) != (0, b'/app/web/sub:sub:1:/app/web/sub:0', b''):
        raise SystemExit('Directory cursor did not preserve the file snapshot after exhaustion')
    alias = cursor.replace(b'/app/web', b'/app/lib/../web') + b'echo ":", $file->getRealPath();'
    if run(front + ['--directory-order', 'web', '.,sub,..'], alias) != (
            0, b'/app/lib/../web/sub:sub:1:/app/lib/../web/sub:0:/app/web/sub', b''):
        raise SystemExit('Directory iterator confused the supplied spelling with the resolved path')
    if run(front + ['--directory-order', 'web', '.,sub,..'], alias.replace(b'/lib/', b'/unknown/'))[0] != 2:
        raise SystemExit('Directory iterator traversed an unknown parent')
    for extra in [[], ['--directory-order', 'web', '.,..'], ['--directory-order', 'web', 'sub,sub,.'],
                  ['--directory-order', 'web', '.,..,sub,unknown']]:
        if run(front + extra, listing)[0] != 2:
            raise SystemExit('Accepted an unverified directory listing')
    front[4] = entry.replace('../../', '../../../')
    if run(front, source)[0] != 2:
        raise SystemExit('Accepted a parent step above the supplied root')
    choice = ['./php_blood', '--php', '--source-unit', 'old.php', '<?php echo "old"; return 2;',
              '--source-unit', 'new.php', '<?php echo "new"; return 5;', '--source-name', '/app/start.php']
    source = b'''<?php foreach ([8.1, 8.3, 8.1] as $v) {
        $result = require_once $v < 8.2 ? __DIR__.'/old.php' : __DIR__.'/new.php';
        var_dump($result);
    }'''
    if run(choice, source) != (0, b'oldint(2)\nnewint(5)\nbool(true)\n', b''):
        raise SystemExit('Conditional require_once lost the selected file or its return value')
    loader = '<?php return static function ($file) { return require_once $file; };'
    command = ['./php_blood', '--php', '--source-unit', 'lib/load.php', loader,
               '--loader-unit', 'lib/load.php', 'unused.php', '<?php echo "wrong";',
               '--loader-unit', 'lib/load.php', 'target.php', '<?php echo __FILE__; return 42;',
               '--source-unit', 'private.php', '<?php echo "private";',
               '--missing-unit', 'absent.php',
               '--source-name', '/app/main.php']
    checks = b'<?php var_dump(file_exists(__DIR__."/lib/../absent.php"), is_file(__DIR__."/lib/../target.php"));'
    if run(command, checks) != (0, b'bool(false)\nbool(true)\n', b''):
        raise SystemExit('PSR-4 file probes did not follow supplied directory parents')
    if run(command, checks.replace(b'absent.php', b'unknown.php'))[0] != 2:
        raise SystemExit('Unknown PSR-4 candidates must not count as absent')
    glob = b'''<?php echo json_encode([
        glob('/app/lib', GLOB_ONLYDIR | GLOB_MARK), glob('/app/target.php', GLOB_ONLYDIR),
        glob('/app/absent.php', GLOB_NOCHECK), glob('/app/absent.php', GLOB_NOCHECK | GLOB_ONLYDIR)
    ], JSON_UNESCAPED_SLASHES);'''
    if run(command, glob) != (0, b'[["/app/lib/"],[],["/app/absent.php"],[]]', b''):
        raise SystemExit('Literal glob lost directory filtering or missing-path fallback')
    for pattern in (b'unknown', b'lib/*'):
        if run(command, glob.replace(b'absent.php', pattern))[0] != 2:
            raise SystemExit('A partial manifest cannot answer unknown glob patterns')
    read = b'''<?php set_error_handler(function ($level, $message) { echo $message, "\\n"; });
        var_dump(@file_get_contents(__DIR__."/absent.php"));'''
    warning = b'file_get_contents(/app/absent.php): Failed to open stream: No such file or directory\n'
    if run(command, read) != (0, warning + b'bool(false)\n', b''):
        raise SystemExit('A suppressed missing read still reaches the PHP error handler')
    if run(command, read.replace(b'absent.php', b'unknown.php'))[0] != 2:
        raise SystemExit('Suppression must not permit an unlisted read')
    paths = checks.replace(b'file_exists', b'realpath').replace(b'is_file', b'realpath')
    if run(command, paths) != (0, b'bool(false)\nstring(15) "/app/target.php"\n', b''):
        raise SystemExit('The route path must resolve only through known directories')
    start = b'<?php $load=require __DIR__."/lib/load.php";'
    source = start + b'var_dump($load("/app/lib/../target.php"), $load("/app/target.php"));'
    if run(command, source) != (0, b'/app/target.phpint(42)\nbool(true)\n', b''):
        raise SystemExit('Loader lost the selected file, return value or canonical once identity')
    joined = command.copy()
    joined[4] = loader.replace('require_once $file', 'include __DIR__."/../".$file.".php"')
    if run(joined, start + b'var_dump($load("target"));') != (0, b'/app/target.phpint(42)\n', b''):
        raise SystemExit('Concatenated loader did not resolve its own directory')
    if run(joined, start + b'$load("private");')[0] != 2:
        raise SystemExit('Concatenated loader accessed a file outside its candidates')
    for path in ['private.php', '../app/target.php', 'unknown/../target.php', 'target.php/.']:
        status, output, _ = run(command, start + f'$load("/app/{path}");'.encode())
        if status != 2 or output:
            raise SystemExit(f'Unexpected loader access: {path}')
    library = '''<?php if (true) { class Example {} }
        function attempt($n) {
            again: $n instanceof Example ? print("ok") : print("retry");
            if (!$n) { $n = new Example; goto again; }
        }
        function optional() { missing_extension(); }'''
    command = ['./php_blood', '--php', '--source-unit', 'load.php',
               '<?php class Loader { static function load($file) { require $file; } }',
               '--loader-unit', 'load.php', 'library.php', library, '--source-name', '/app/main.php']
    start = b'<?php require __DIR__."/load.php"; Loader::load(__DIR__."/library.php");'
    if run(command, start + b'attempt(null);') != (0, b'retryok', b''):
        raise SystemExit('A loader method leaked its class scope or broke a function-local jump')
    if run(command, start + b'optional();')[0] != 2:
        raise SystemExit('Executed a library call without a supplied implementation')
    dynamic = b'''<?php class Factory { static function source() { return 'echo 42;'; } }
        eval(Factory::source());'''
    if run(['./php_blood', '--php'], dynamic)[:2] != (2, b''):
        raise SystemExit('Executed unlinked code returned by a static method')
    guarded = b'''<?php class Paths { const ROOT = '/app/'; }
        function source() { echo 'called:'; return ''; }
        var_dump(include_once Paths::ROOT.'main.php', eval(source()));'''
    if run(['./php_blood', '--php', '--source-name', '/app/main.php'], guarded) != (0, b'called:bool(true)\nbool(false)\n', b''):
        raise SystemExit('Computed include_once and empty eval must evaluate their operands once')
    if run(['./php_blood', '--php'], b"<?php eval(var_export(27, true).';');")[:2] != (2, b''):
        raise SystemExit('Executed an unlinked expression returned by a function')
    command = ['./php_blood', '--php', '--source-unit', 'load.php',
               '<?php spl_autoload_register(function($c){echo $c; $file=__DIR__."/".$c.".php";require $file;});',
               '--loader-unit', 'load.php', 'C.php', '<?php class C {use T;}',
               '--loader-unit', 'load.php', 'T.php', '<?php trait T {use U; function go(){return $this->leaf();}}',
               '--loader-unit', 'load.php', 'U.php', '<?php trait U {use V;}',
               '--loader-unit', 'load.php', 'V.php', '<?php trait V {use W;}',
               '--loader-unit', 'load.php', 'W.php', '<?php trait W {public $x=5; function leaf(){return $this->x;}}',
               '--source-name', '/app/main.php']
    source = b'<?php require __DIR__."/load.php";var_dump(trait_exists("T",false));echo (new C)->go();'
    if run(command, source) != (0, b'bool(false)\nCTUVW5', b''):
        raise SystemExit('Nested traits must load in order and supply both fields and methods')
    command = ['./php_blood', '--php', '--variables-order', 'EGPCS', '--env', 'KIN', 'yes',
               '--source-unit', 'load.php', '<?php class Load { static $file="/app/env.php"; static function run(){require static::$file;} }',
               '--loader-unit', 'load.php', 'env.php', '<?php function neverCalled() { return $_ENV; }',
               '--loader-unit', 'load.php', 'other.php', '<?php echo $_REQUEST;', '--source-name', '/app/main.php']
    source = b'''<?php require __DIR__."/load.php"; var_dump(isset($GLOBALS['_ENV'])); Load::run();
        var_dump($GLOBALS['_ENV']['KIN'], isset($GLOBALS['_REQUEST']));'''
    if run(command, source) != (0, b'bool(false)\nstring(3) "yes"\nbool(false)\n', b''):
        raise SystemExit('An included function must activate lazy globals only in the selected file')
    # The CLI without mbstring calls both little-endian encodings UTF-32LE.
    script = '\ufeff<?php echo 42;'.encode('utf-16-le')
    diagnostic = b'\nFatal error: Could not convert the script from the detected encoding "UTF-32LE" to a compatible encoding in Unknown on line 0\n'
    if check_fixture(Path('bom.phpt'), (b'EXPECT', script, diagnostic, {b'zend.multibyte': 1, b'error_reporting': -1})) != 'pass':
        raise SystemExit('UTF-16LE source diagnostic changed')
    source = b'<?php $dir=__DIR__; $alias=&$dir; $alias.="/elsewhere"; require($dir."/helper.inc");'
    status, output, _ = run(['./php_blood', '--php', '--source-unit', 'helper.inc', '<?php echo 1;',
                             '--source-name', '/example/main.php'], source)
    if status != 2 or output:
        raise SystemExit('A changed directory prefix reached a supplied helper')
    for name, expected in [('main.php', 0), ('other.php', 2)]:
        source = f'<?php $path="/example/{name}";var_dump(require_once $path);'.encode()
        status, output, _ = run(['./php_blood', '--php', '--source-name', '/example/main.php'], source)
        if status != expected or output != (b'bool(true)\n' if expected == 0 else b''):
            raise SystemExit(f'Incorrect dynamic require_once handling for {name}')
    path = ARCHIVE / 'Zend/tests/exit/bug79948.phpt'
    for name in [b'../bug79948.inc', b'/tmp/bug79948.inc', b'php://stdin', b'other.inc']:
        if parse_fixture(path.read_bytes().replace(b'{PWD}/bug79948.inc', name), path) is not None:
            raise SystemExit(f'Accepted unreviewed startup file: {name!r}')
    for name in ['012', '012_register_argc_argv_disabled', 'bug29971']:
        path = ARCHIVE / f'tests/basic/{name}.phpt'
        parts = read_fixture(path)
        if not parts or check_fixture(path, parts) != 'pass':
            raise SystemExit(f'Failed CLI superglobal fixture: {path}')
    for number, kind in [(11, b'EXPECT'), (12, b'EXPECTF'), (13, b'EXPECTREGEX')]:
        path = ARCHIVE / f'tests/run-test/test{number:03}.phpt'
        parts = read_fixture(path)
        if not parts or parts[0] != kind or check_fixture(path, parts) != 'pass':
            raise SystemExit(f'Failed external expectation: {path}')
    path = ARCHIVE / 'Zend/tests/php_tag_only.phpt'
    if read_fixture(path) != (b'EXPECT', b'<?php', b'', None):
        raise SystemExit('External program gained a trailing newline')
    for name in [b'../php_tag_only.inc', b'other.inc', b'php_tag_only.inc\nextra']:
        if parse_fixture(path.read_bytes().replace(b'php_tag_only.inc', name), path) is not None:
            raise SystemExit('Accepted an unreviewed external file')
    title = b'--TEST--\r\nmetadata\r\n'
    reason = b'--XFAIL--\nKnown difference\n'
    sample = b'--FILE--\n<?php echo 7;\n--EXPECTF--\n'
    for data, verdict in [(sample + b'8', 'disputed'), (reason + sample + b'8', 'xfail'),
                          (reason + sample + b'%d', 'xpass'), (reason + sample + b'%r(%r', 'disputed')]:
        if check_fixture(Path('known.phpt'), parse_fixture(title + data)) != verdict:
            raise SystemExit(f'Expected {verdict} for {data!r}')
    gc = title + b'''--INI--
zend.enable_gc=off
--FILE--
<?php
$a=[]; $a[]=&$a; unset($a);
function enableAndChoose() { gc_enable(); return 'protected'; }
$b=[]; $b[]=&$b;
var_dump(gc_status()[enableAndChoose()]);
gc_disable(); unset($b);
var_dump(gc_status()['protected']);
var_dump(gc_enabled(), gc_collect_cycles(), gc_collect_cycles());
--EXPECT--
bool(true)
bool(false)
bool(false)
int(1)
int(0)
'''
    if check_fixture(Path('gc.phpt'), parse_fixture(gc)) != 'pass':
        raise SystemExit('GC must track only cycles still reachable at first enable')
    restore = title + b'''--INI--
assert.warning=0
error_reporting=0
--FILE--
<?php
@assert_options(4, 0);
set_error_handler(function($level, $message) { echo $message; });
ini_restore('assert.warning');
ini_restore('assert.warning');
--EXPECT--
ini_restore(): assert.warning INI setting is deprecated
'''
    if check_fixture(Path('restore.phpt'), parse_fixture(restore)) != 'pass':
        raise SystemExit('Only the first restore after an assertion flag write runs the INI hook')
    body = b'--FILE--\r\n<?php echo "x";\r\n--EXPECT--\r\nx\x00\r\n'
    for invalid in [b'LD_PRELOAD=x', b'PHPRC=x', b'SKIP_PRELOAD=1', b'TZ=x', b'FOO=a\nFOO=b', b'FOO=a\0b', b'FOO']:
        if parse_fixture(title + b'--ENV--\n' + invalid + b'\n' + body):
            raise SystemExit('Accepted unsafe or ambiguous PHPT environment')
    env = title + b'''--ENV--
TEST_VALUE=a=b
BAR=
FOO=0
--FILE--
<?php
putenv('TEST_VALUE=changed');
var_dump($_ENV['TEST_VALUE'], $_SERVER['TEST_VALUE'], getenv('TEST_VALUE'), getenv('BAR'), getenv('FOO'));
--EXPECT--
string(3) "a=b"
string(3) "a=b"
string(7) "changed"
bool(false)
string(1) "0"
'''
    if check_fixture(Path('env.phpt'), parse_fixture(env)) != 'pass':
        raise SystemExit('Environment snapshots changed after putenv')
    for invalid in [b'"two words"', b'a;b', b'$(echo x)', b'one\ntwo', b'a\0b', b'*', b'--ARGS--\na']:
        if parse_fixture(title + b'--ARGS--\n' + invalid + b'\n' + body):
            raise SystemExit('Accepted unsupported PHPT argument syntax')
    args = title + b'''--ARGS--
-aa --name=test -- --inline
--FILE--
<?php
echo $argc, ':', $argv[4], ':';
$argv = [];
$opts = getopt('a', ['name:'], $i);
echo count($opts['a']), ':', $opts['name'], ':', $i;
--EXPECT--
5:--inline:2:test:4
'''
    if check_fixture(Path('cli.phpt'), parse_fixture(args)) != 'pass':
        raise SystemExit('Script arguments were lost or interpreted as interpreter options')
    invocation = b'''<?php echo $argv[0], ':', $_SERVER['argv'][0], ':', $_SERVER['PHP_SELF'], ':',
        $_SERVER['SCRIPT_NAME'], ':', $_SERVER['SCRIPT_FILENAME'], ':', $_SERVER['PATH_TRANSLATED'], ':', __FILE__;'''
    cli = ['./php_blood', '--php', '--register-args', '--source-name', '/app/bin/task', '--script-name']
    if run(cli + ['bin/task'], invocation) != (0, b'bin/task:' * 6 + b'/app/bin/task', b''):
        raise SystemExit('CLI invocation spelling changed the resolved source path')
    if run(cli + ['ask'], invocation)[0] != 2:
        raise SystemExit('Accepted a partial path component as the CLI invocation')
    metadata = b'--DESCRIPTION--\ntext\n--CREDITS--\nname\n--INI--\nprecision = 14\nserialize_precision=-1\nzend.assertions=1\ndate.timezone=UTC\nallow_url_fopen=1\nopcache.save_comments=1\n'
    if parse_fixture(title + metadata + body) != (b'EXPECT', b'<?php echo "x";\r\n', b'x\x00\r\n', None):
        raise SystemExit('PHPT metadata changed source or expectation bytes')
    threshold = title + b'''--INI--
# CLI caching stays off
 ; explicit threshold
opcache.jit_hot_func=2
--FILE--
<?php $k='opcache.jit_hot_func'; var_dump(ini_get($k), get_cfg_var($k), ini_set($k, 3), ini_get($k));
--EXPECT--
string(1) "2"
string(1) "2"
bool(false)
string(1) "2"
'''
    if check_fixture(Path('threshold.phpt'), parse_fixture(threshold)) != 'pass':
        raise SystemExit('Inactive JIT threshold lost its startup setting')
    cli_cache = title + b'''--INI--
opcache.enable_cli=1
--FILE--
<?php $k='opcache.enable_cli'; var_dump(ini_get($k), get_cfg_var($k), ini_set($k, 0), ini_get($k));
--EXPECT--
string(1) "1"
string(1) "1"
bool(false)
string(1) "1"
'''
    if check_fixture(Path('cli_cache.phpt'), parse_fixture(cli_cache)) != 'pass':
        raise SystemExit('Lost read-only CLI cache setting')
    memory = title + b'''--INI--
memory_limit=16M
--FILE--
<?php $k='memory_limit'; var_dump(ini_set($k, '32M'), ini_get($k), get_cfg_var($k), ini_restore($k), ini_get($k));
--EXPECT--
string(3) "16M"
string(3) "32M"
string(3) "16M"
NULL
string(3) "16M"
'''
    if check_fixture(Path('memory.phpt'), parse_fixture(memory)) != 'pass':
        raise SystemExit('Lost the distinction between configured and live memory limits')
    for mask, result in [(b'-1', b'-1'), (b'0x7FFEBFFF & ~0x400', b'0')]:
        cached = title + b'''--EXTENSIONS--
opcache
--INI--
opcache.enable=1
opcache.enable_cli=1
opcache.optimization_level=''' + mask + b'''
--FILE--
<?php echo basename(__FILE__), ':', ini_get('opcache.enable'), ':', ini_get('opcache.file_update_protection'), ':', get_cfg_var('opcache.optimization_level');
--EXPECT--
cached.php:1:0:''' + result
        if check_fixture(Path('cached.phpt'), parse_fixture(cached)) != 'pass':
            raise SystemExit('Lost file-backed cache settings')
    for invalid in [b'-1', b'256', b'02', b'2;foo', b'2\n#extension=foo', b'2\n;bad=value']:
        if parse_fixture(threshold.replace(b'func=2', b'func=' + invalid)) is not None:
            raise SystemExit('Accepted ambiguous JIT threshold or comment')
    eof = b'--FILEEOF--\n<?php\r\necho "x"; ?> \t\r\n\n--EXPECT--\nx \t\r\n'
    marker = b'--WHITESPACE_SENSITIVE--\n'
    palette = title + b'''--INI--
highlight.default=#dd0000
highlight.keyword=#dd0000
--FILE--
<?php
ini_set('highlight.comment','red');
ini_restore('highlight.comment');
var_dump(ini_get('highlight.comment'));
highlight_string('<?php echo 1;');
--EXPECT--
string(3) "red"
<pre><code style="color: #000000"><span style="color: #dd0000">&lt;?php echo 1;</span></code></pre>
'''
    if check_fixture(Path('palette.phpt'), parse_fixture(palette)) != 'pass':
        raise SystemExit('Highlighting lost a startup color or split identical spans')
    for color in [b'#dd000', b'red', b'#DD0000;comment']:
        if parse_fixture(title + b'--INI--\nhighlight.string=' + color + b'\n' + body) is not None:
            raise SystemExit('Accepted an invalid PHPT highlight color')
    if parse_fixture(title + marker + eof) != (b'EXPECT', b'<?php\r\necho "x"; ?> \t', b'x \t\r\n', None):
        raise SystemExit('FILEEOF changed interior whitespace, trailing blanks or expected bytes')
    for extra in [b'--FILE--\n', b'--FILEEOF--\n', marker * 2, marker + b'bad\n', b'--FILE_EXTERNAL--\nx.php\n']:
        if parse_fixture(title + extra + eof) is not None:
            raise SystemExit('Accepted conflicting PHPT sections')
    for invalid in [b'1', b'340', b'00', b'08191', b'8191;foo', b'65535', b'8191\nerror_reporting=4095', b'E_ALL ^ E_ERROR', b'E_ALL;foo', b'8191\x00']:
        if parse_fixture(title + b'--INI--\nerror_reporting=' + invalid + b'\n' + body) is not None:
            raise SystemExit(f'Accepted unsafe or unsupported reporting mask: {invalid!r}')
    for name in [b'fatal_error_backtraces', b'ignore_repeated_errors', b'ignore_repeated_source', b'short_open_tag', b'zend.multibyte']:
        for invalid in [b'2', b'on;foo', b'0\n' + name + b'=1', b'Off\x00']:
            if parse_fixture(title + b'--INI--\n' + name + b'=' + invalid + b'\n' + body) is not None:
                raise SystemExit(f'Accepted unsupported {name!r} setting: {invalid!r}')
    for invalid in [b'ignore_args=2', b'ignore_args=on;foo', b'ignore_args=0\nzend.exception_ignore_args=1',
                    b'string_param_max_len=-1', b'string_param_max_len=1000001', b'string_param_max_len=01',
                    b'string_param_max_len=0\x00', b'string_param_max_len=0\nzend.exception_string_param_max_len=15']:
        if parse_fixture(title + b'--INI--\nzend.exception_' + invalid + b'\n' + body) is not None:
            raise SystemExit(f'Accepted unsupported trace setting: {invalid!r}')
    guard = b'--SKIPIF--\r\n<?php if (PHP_INT_SIZE != 8) die("skip 64-bit only"); ?>\r\n'
    braced = b"--SKIPIF--\n<?php\nif (PHP_INT_SIZE === 4) { die('SKIP: 64 bit test'); }\n?>\n"
    windows = braced.replace(b'PHP_INT_SIZE === 4', b'substr(PHP_OS, 0, 3) == "WIN"')
    preload = braced.replace(b'PHP_INT_SIZE === 4', b'getenv("SKIP_PRELOAD")')
    function = braced.replace(b'PHP_INT_SIZE === 4', b'!function_exists("STRLEN")')
    method = braced.replace(b'PHP_INT_SIZE === 4', b"!method_exists('ReflectionClass', 'newLazyGhost')")
    constant = braced.replace(b'PHP_INT_SIZE === 4', b"defined('ZEND_VERIFY_TYPE_INFERENCE')")
    extension = braced.replace(b'PHP_INT_SIZE === 4', b'extension_loaded("mbstring")')
    minimum = braced.replace(b'PHP_INT_SIZE === 4', b"version_compare(PHP_VERSION, '8.5.7', '<')")
    disabled = b'--INI--\ndisable_functions=strlen\n'
    startup = title + b'''--INI--
disable_functions=exit,strlen,die
--FILE--
<?php
$i=0;
try { strlen($i++); } catch (Error $e) { echo $e->getMessage(), ":", $i; }
var_dump(headers_sent());
--EXPECT--
Warning: Cannot disable function exit,strlen,die() in Unknown on line 0

Warning: Cannot disable function die() in Unknown on line 0
Call to undefined function strlen():0bool(true)
'''
    if check_fixture(Path('startup.phpt'), parse_fixture(startup)) != 'pass':
        raise SystemExit('Startup warnings or disabled call argument timing changed')
    config = title + b'''--INI--
disable_classes=Exception
precision=6
--FILE--
<?php
ini_set('precision', '3');
var_dump(get_cfg_var('precision'), ini_get('precision'));
var_dump(get_cfg_var('disable_classes'), ini_get('disable_classes'), class_exists('Exception'));
--EXPECT--
string(1) "6"
string(1) "3"
string(9) "Exception"
bool(false)
bool(true)
'''
    if check_fixture(Path('config.phpt'), parse_fixture(config)) != 'pass':
        raise SystemExit('Startup configuration changed during the request')
    for entry in [b'extension[a]=x', b'precision[a]=1', b'foo[0]=${HOME}', b'foo[a][b]=3', b'foo[0]=on']:
        if parse_fixture(config.replace(b'disable_classes=Exception', entry)) is not None:
            raise SystemExit('Accepted active or malformed configuration array')
    for value in [b'1', b'On', b'Exception;other', b'${HOME}', b'A' * 513]:
        if parse_fixture(config.replace(b'disable_classes=Exception', b'disable_classes=' + value)) is not None:
            raise SystemExit('Accepted unsafe disable_classes directive')
    for section in [function + disabled, disabled + function, disabled.replace(b'strlen', b'unknown_kin_function'),
                    disabled.replace(b'strlen', b'strlen;foo'), disabled.replace(b'strlen', b'strlen,' * 80 + b'exit')]:
        if parse_fixture(title + section + body) is not None:
            raise SystemExit('Accepted an unchecked disabled function list or a stale function guard')
    maximum = braced.replace(b'PHP_INT_SIZE === 4', b'PHP_INT_MAX !== 9223372036854775807')
    shifted = b'--SKIPIF--\n<?php if ((1 << 31) < 0) print "skip 64_bit only"; ?>\n'
    utf8 = b'''--SKIPIF--
<?php if (@preg_match('/./u', '') === false) die('skip no utf8'); ?>
'''
    filters = b'--SKIPIF--\n<?php $filters=stream_get_filters(); if (!in_array("dechunk", $filters)) die("skip unavailable"); ?>\n'
    extensions = b'--EXTENSIONS--\r\nstandard\r\nspl\r\n'
    module = b'--EXTENSIONS--\nzend_test\n'
    quantity = b'--INI--\nzend_test.quantity_value=2K\n'
    for section in [quantity, module + function, module + quantity.replace(b'2K', b'2;bad'),
                    module + b'not_loaded\n', module + b'zend_test\n', b'--INI--\nzend_test.replace_zend_execute_ex=1\n',
                    module + b'--INI--\nopcache.jit=tracing\n', module + b'--INI--\nzend_test.replace_zend_execute_ex=2\n',
                    module + module, module.replace(b'zend_test', b'../zend_test.so')]:
        if parse_fixture(title + section + body) is not None:
            raise SystemExit('Accepted an unsafe zend_test prerequisite')
    probe = b'''--FILE--
<?php var_dump(extension_loaded('zend_test'), function_exists('zend_test_zend_ini_parse_quantity'), ini_get('zend_test.quantity_value'));
--EXPECT--
'''
    for section, expected in [(b'', b'bool(false)\n' * 3), (module + quantity, b'bool(true)\nbool(true)\nstring(2) "2K"\n')]:
        if check_fixture(Path('module.phpt'), parse_fixture(title + section + probe + expected)) != 'pass':
            raise SystemExit('zend_test leaked across fixture boundaries')
    attachments = title + module + b'''--FILE--
<?php
$k = new stdClass;
$r = WeakReference::create($k);
var_dump(zend_weakmap_attach($k, $k), zend_weakmap_attach($k, null));
unset($k);
gc_collect_cycles();
var_dump($r->get() === null, zend_weakmap_remove($r->get()), $r->get() === null);
--EXPECT--
bool(true)
bool(false)
bool(false)
bool(true)
bool(true)
'''
    if check_fixture(Path('attachments.phpt'), parse_fixture(attachments)) != 'pass':
        raise SystemExit('zend_test weak attachments lost their request-wide value root')
    mb = b'--EXTENSIONS--\nmbstring\n'
    for section in [mb + function, mb + b'mbstring\n', b'--INI--\nzend.script_encoding=Shift_JIS\n',
                    mb + b'--INI--\ninternal_encoding=arbitrary\n']:
        if parse_fixture(title + section + body) is not None:
            raise SystemExit('Unsafe mbstring prerequisite')
    for section, code, expected in [
        (mb + b'--INI--\nzend.multibyte=1\n', script + '?>'.encode('utf-16-le'), b'42?'),
        (mb + b'--INI--\nzend.multibyte=1\ninternal_encoding=UTF-8\n',
         '<?php declare(encoding="SJIS"); echo "ﾊ表";'.encode('shift_jis'), 'ﾊ表'.encode()),
        (mb, b'<?php var_dump(mb_parse_str("",$a),mb_parse_str("x=%FF%E2%82",$a)); echo $a["x"];', b'bool(false)\nbool(true)\n??'),
        (mb, '<?php echo mb_strimwidth("漢A🙂BC",1,4,"…"), "|", mb_strimwidth("abc",0,1,"...");'.encode(),
         'A🙂…|...'.encode()),
        (mb, '<?php echo mb_strwidth("漢A🙂"), "|", mb_strwidth("漢A🙂", "ASCII");'.encode(), b'5|8'),
        (b'', b'<?php if (!function_exists("mb_strwidth")) { function mb_strwidth($s) { return strlen($s); } } echo mb_strwidth("abc");', b'3'),
        (b'', b'<?php var_dump(extension_loaded("mbstring"),function_exists("mb_parse_str"));', b'bool(false)\nbool(false)'),
    ]:
        fixture = title + section + b'--FILE--\n' + code + b'\n--EXPECT--\n' + expected
        if check_fixture(Path('mb.phpt'), parse_fixture(fixture)) != 'pass':
            raise SystemExit('Incorrect isolated mbstring behavior')
    for section in [guard, braced, windows, preload, function, method, constant, extension, minimum, maximum, shifted, utf8, filters, guard.replace(b'!=', b'<'), extensions, extensions + guard]:
        if parse_fixture(title + section + metadata + body) != parse_fixture(title + body):
            raise SystemExit('Prerequisite changed the fixture')
    for invalid in [extensions * 2, b'--EXTENSIONS--\n', extensions + b'not_loaded\n',
                    extensions + b'core\n', extensions + b'Zend OPcache\n', extensions + b'SPL\n',
                    extensions + b'../standard\n', extensions + b'<?php exit; ?>\n']:
        if parse_fixture(title + invalid + body) is not None:
            raise SystemExit(f'Accepted invalid extension requirements: {invalid!r}')
    for invalid in [guard + guard, guard.replace(b'8', b'4'), guard.replace(b'!=', b'=='),
                    filters.replace(b'dechunk', b'unknown_kin_filter'), filters.replace(b'!', b''),
                    filters.replace(b'?>', b'echo 1; ?>'), filters + b'--INI--\ndisable_functions=stream_get_filters\n',
                    utf8.replace(b'/./u', b'/x/u'), utf8.replace(b'false', b'false || true'),
                    utf8.replace(b'?>', b'echo 1; ?>'), utf8 + b'--INI--\ndisable_functions=preg_match\n',
                    function.replace(b'STRLEN', b'unknown_kin_function'), function.replace(b'!', b''),
                    method.replace(b'newLazyGhost', b'missing'), method.replace(b'!', b''),
                    constant.replace(b'ZEND_VERIFY_TYPE_INFERENCE', b'PHP_VERSION'), constant.replace(b'?>', b'echo 1; ?>'),
                    extension.replace(b'mbstring', b'standard'), extension.replace(b'extension_loaded', b'!extension_loaded'),
                    method.replace(b'newLazyGhost', b"newLazyGhost') || true || ('x"),
                    minimum.replace(b'8.5.7', b'8.5.8'), minimum.replace(b'8.5.7', b'8.5.7dev'),
                    minimum.replace(b"'<'", b"'<='"), minimum.replace(b'?>', b'echo 1; ?>'),
                    function.replace(b'STRLEN', b'STRLEN") || true || ("x'), function.replace(b'?>', b'echo 1; ?>'),
                    maximum.replace(b'5807', b'5806'), shifted.replace(b'< 0', b'> 0'),
                    shifted.replace(b'31', b'63'), shifted.replace(b';', b'; echo 1;'),
                    shifted.replace(b'print', b'die'), shifted.replace(b'only"', b'only")'),
                    preload.replace(b'SKIP_PRELOAD', b'PATH'), preload.replace(b'getenv', b'!getenv'),
                    preload.replace(b'getenv', b'other'), preload.replace(b'?>', b'echo 1; ?>'),
                    windows.replace(b'==', b'!='), windows.replace(b'WIN', b'Lin'), windows.replace(b'3)', b'3) || true'),
                    guard.replace(b'!=', b'<='), guard.replace(b'!= 8', b'< 9'),
                    guard.replace(b'?>', b'echo 1; ?>'), guard + b'<?php exit; ?>\n',
                    braced.replace(b'}', b''), braced.replace(b'=== 4', b'=== 4 || true')]:
        if parse_fixture(title + invalid + body) is not None:
            raise SystemExit(f'Accepted unsafe or inapplicable guard: {invalid!r}')
    for digits in [-1, 0, 12, 1075]:
        fixture = parse_fixture(title + f'--INI--\nprecision={digits}\n'.encode() + body)
        if not fixture or fixture[3] != {b'precision': digits}:
            raise SystemExit(f'Lost PHPT precision: {digits}')
    for section in [b'--INI--\nopcache.optimization_level=-2', b'--INI--\nopcache.optimization_level=0;foo',
                    b'--INI--\nmemory_limit=-1', b'--INI--\nmemory_limit=129M', b'--INI--\nmemory_limit=7M',
                    b'--INI--\nopcache.enable_cli=2', b'--INI--\nopcache.enable_cli=1;foo',
                    b'--INI--\narg_separator.output=;', b'--INI--\narg_separator.output=&amp;',
                    b'--INI--\npcre.jit=1', b'--INI--\npcre.recursion_limit=100001', b'--INI--\npcre.backtrack_limit=1000001',
                    b'--INI--\npcre.recursion_limit=1;foo', b'--INI--\npcre.backtrack_limit=-1',
                    b'--INI--\nallow_url_fopen=0', b'--INI--\nprecision=-2', b'--INI--\nprecision=1076',
                    b'--INI--\nprecision=01', b'--INI--\nprecision=1;foo', b'--INI--\nserialize_precision=-2', b'--INI--\nprecision=14\nauto_prepend_file=x',
                    b'--INI--\ndate.timezone=Europe/London', b'--INI--\nzend.assertions=2', b'--INI--\nzend.assertions=1\nzend.assertions=0',
                    b'--INI--\nopcache.save_comments=0', b'--INI--\nzend.assertions=-1;foo', b'--SKIPIF--', b'--CLEAN--', b'--CREDITS--\n--CREDITS--']:
        if parse_fixture(title + section + b'\n' + body) is not None:
            raise SystemExit(f'Accepted unsupported PHPT section: {section!r}')


def survey_controls():
    with TemporaryDirectory(dir='.tools') as directory:
        root = Path(directory)
        cases = [('EXPECT', '42'), ('EXPECTF', '%d'), ('EXPECTREGEX', '[0-9]+'),
                 ('EXPECTHEADERS', '42'), ('EXPECT', '43'), ('EXPECT', '42\n')]
        for index, (kind, pattern) in enumerate(cases):
            path = root / f'{index}.phpt'
            path.write_bytes(f'--TEST--\nnumber\n--FILE--\n<?php echo 42;\n--{kind}--\n{pattern}'.encode())
        (root / 'source name.phpt').write_bytes(b'''--TEST--
Source identity must not rewrite user strings
--FILE--
<?php echo __FILE__, "|", __DIR__, "|Standard input code";
--EXPECTF--
%ssource name.php|%s|Standard input code
''')
        (root / 'precision.phpt').write_bytes(b'''--TEST--
Restoring precision returns to the fixture baseline, including for string comparisons
--INI--
precision=2
serialize_precision=0
--FILE--
<?php $x=1.75; echo $x, ':', ini_set('precision', 14), ':', $x <=> '1.75abc';
ini_restore('precision'); echo ':', $x <=> '1.75abc', ':', (string) -INF, ':', serialize($x);
echo ':', json_encode($x), ':', var_export($x, true), ':'; var_dump($x);
ini_alter('serialize_precision', -1); echo serialize($x); ini_restore('serialize_precision'); echo serialize($x);
--EXPECT--
1.8:2:-1:1:-I:d:2.0E+0;:2.0e+0:2.0:float(2)
d:1.75;d:2.0E+0;
''')
        (root / 'mask.phpt').write_bytes(b'''--TEST--
Apply the mask before compiling and preserve the source name
--INI--
error_reporting = 8191
--FILE--
<?php function f(int $a = null) {} echo __FILE__, ':', error_reporting();
--EXPECTF--
%smask.php:8191
''')
        (root / 'silent.phpt').write_bytes(b'''--TEST--
A hidden fatal still stops execution and runs shutdown callbacks
--INI--
error_reporting=0
--FILE--
<?php register_shutdown_function(function(){echo error_get_last()['type'];});
echo 'before'; throw new Exception; echo 'after';
--EXPECT--
before1
''')
        (root / 'fatal.phpt').write_bytes(b'''--TEST--
Explicit On overrides the upstream runner default
--INI--
fatal_error_backtraces=On
error_reporting=8191
--FILE--
<?php trigger_error('stop', E_USER_ERROR);
--EXPECTF--
Fatal error: stop in %s on line 1
Stack trace:
#0 %s(1): trigger_error('stop', 256)
#1 {main}
''')
        (root / 'off.phpt').write_bytes(b'''--TEST--
Off uses an empty INI string and suppresses the structured trace
--INI--
fatal_error_backtraces=Off
error_reporting=0
--FILE--
<?php register_shutdown_function(function(){$last=error_get_last();var_dump(ini_get('fatal_error_backtraces'),isset($last['trace']));});
trigger_error('stop', E_USER_ERROR);
--EXPECT--
string(0) ""
bool(false)
''')
        (root / 'frames.phpt').write_bytes(b'''--TEST--
Hide exception arguments while limiting explicit debug output
--INI--
zend.exception_ignore_args=On
error_reporting=8191
zend.exception_string_param_max_len=2
--FILE--
<?php
function f($s) {
    debug_print_backtrace();
    try { array_keys(42); } catch (Throwable $e) {
        foreach ($e->getTrace() as $frame) var_dump(isset($frame['args']));
    }
}
f('abcd');
--EXPECTF--
#0 %sframes.php(8): f('ab...')
bool(false)
bool(false)
''')
        output = StringIO()
        with redirect_stdout(output):
            status = survey(root)
        if status != 1 or not output.getvalue().endswith('11 passed, 0 failed, 1 excluded, 1 disputed\n'):
            raise SystemExit(output.getvalue())


def regressions():
    # Reduced from order-0017, order-1394 and order-1713. The initial storage
    # boundary is visible even when no entries survive from the original array.
    for index in [1, 7, 8]:
        yield f'packed-{index}', [
            'array a', f'set a/i{index} i9', f'unset a/i{index}',
            'set a/i0 i1', 'set a/+ i2', 'keys a',
        ]
    yield 'missing-unset', ['array a', 'unset a/i10', 'set a/+ i3', 'keys a']
    yield 'null-unset', ['array a', 'set a/n t', 'unset a/n', 'keys a']


if __name__ == '__main__':
    fixture_controls()
    survey_controls()
    for name, ops in regressions():
        for mode in ['stderr', 'inline']:
            if check(name, ops, mode)[0] != 'pass':
                raise SystemExit(1)
    print('Regression controls passed')
