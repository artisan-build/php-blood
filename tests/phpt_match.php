<?php
// Oracle only. The length prefix separates arbitrary binary patterns and output.
$size = (int) fgets(STDIN);
$bytes = stream_get_contents(STDIN);
$expected = str_replace("\r\n", "\n", trim(substr($bytes, 0, $size)));
$output = str_replace("\r\n", "\n", trim(substr($bytes, $size)));

if ($argv[1] === 'EXPECT') {
    exit($expected === $output ? 0 : 1);
}

if ($argv[1] === 'EXPECTF') {
    // Quote literal spans, leaving paired %r regions as capturing groups.
    // An unmatched opening marker belongs to the final literal span.
    $spans = explode('%r', $expected);
    if (count($spans) % 2 === 0) {
        $tail = array_pop($spans);
        $spans[array_key_last($spans)] .= '%r' . $tail;
    }
    foreach ($spans as $i => $span) {
        $spans[$i] = $i % 2 ? '(' . $span . ')' : preg_quote($span, '/');
    }
    $expected = strtr(implode('', $spans), [
        '%s' => '[^\r\n]+', '%S' => '[^\r\n]*', '%d' => '\d+', '%i' => '[+-]?\d+',
        '%x' => '[a-fA-F0-9]+', '%e' => preg_quote(DIRECTORY_SEPARATOR, '/'),
        '%c' => '.', '%0' => '\x00', '%w' => '\s*', '%a' => '.+?', '%A' => '.*?',
        '%f' => '[+-]?(?:\d+|(?=\.\d))(?:\.\d+)?(?:[Ee][+-]?\d+)?',
    ]);
} elseif ($argv[1] !== 'EXPECTREGEX') {
    exit(2);
}

// Match the pinned run-tests.php delimiter, anchors and dot-all mode.
exit(match (preg_match('/^' . $expected . '$/s', $output)) {
    1 => 0, 0 => 1, false => 2,
});
