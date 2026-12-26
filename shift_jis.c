#include <iconv.h>
#include <stdint.h>

// Ask libc only for the fixed JIS repertoire. No source bytes cross the FFI.
int32_t kin_sjis(uint64_t *table, size_t length) {
    if (length != 65536) return 0;
    iconv_t codec = iconv_open("UTF-32LE", "SHIFT_JIS");
    if (codec == (iconv_t)-1) return 0;
    for (unsigned lead = 0x81; lead <= 0xef; lead++) {
        if (lead > 0x9f && lead < 0xe0) continue;
        for (unsigned trail = 0x40; trail <= 0xfc; trail++) {
            char pair[2] = {(char)lead, (char)trail};
            uint32_t scalar = 0;
            char *in = pair, *out = (char *)&scalar;
            size_t left = sizeof pair, room = sizeof scalar;
            if (iconv(codec, &in, &left, &out, &room) != (size_t)-1 && !left && !room && scalar < 65536)
                table[lead * 256 + trail] = scalar;
        }
    }
    iconv_close(codec);
    return 1;
}
