// Keep PCRE2 pointers on this side of the Blood ABI. The caller owns every
// slice. Only byte offsets, capture names and compiler diagnostics cross back.
#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>
#include <string.h>

int32_t kin_match(const uint8_t *pattern, size_t length, const uint8_t *text, size_t size,
                  const uint8_t *mods, size_t count, size_t start, size_t remaining, int32_t skip_empty,
                  size_t backtrack, size_t depth,
                  size_t *spans, size_t slots, uint8_t *names, size_t capacity) {
    uint32_t options = 0, extra = 0;
    for (size_t i = 0; i < count; i++) {
        switch (mods[i]) {
            case 'i': options |= PCRE2_CASELESS; break;
            case 'm': options |= PCRE2_MULTILINE; break;
            case 's': options |= PCRE2_DOTALL; break;
            case 'x': options |= PCRE2_EXTENDED; break;
            case 'A': options |= PCRE2_ANCHORED; break;
            case 'D': options |= PCRE2_DOLLAR_ENDONLY; break;
            case 'U': options |= PCRE2_UNGREEDY; break;
            case 'u': options |= PCRE2_UTF | PCRE2_UCP; break;
            case 'J': options |= PCRE2_DUPNAMES; break;
            case 'n': options |= PCRE2_NO_AUTO_CAPTURE; break;
            case 'r': extra |= PCRE2_EXTRA_CASELESS_RESTRICT; break;
        }
    }
    if (slots < 2 || capacity < 256) return -1001;
    pcre2_compile_context *cc = pcre2_compile_context_create(NULL);
    if (!cc) return -1001;
    pcre2_set_compile_extra_options(cc, extra);
    int error;
    pcre2_code *code = pcre2_compile(length ? pattern : (PCRE2_SPTR)"", length,
                                     options, &error, spans, cc);
    pcre2_compile_context_free(cc);
    if (!code) {
        int n = pcre2_get_error_message(error, names, capacity);
        if (n < 0) return -1001;
        spans[1] = n;
        return -1000;
    }
    int result = -1001;
    pcre2_match_data *data = NULL;
    pcre2_match_context *mc = NULL;
    uint32_t groups, entries, width;
    PCRE2_SPTR table;
    pcre2_pattern_info(code, PCRE2_INFO_CAPTURECOUNT, &groups);
    pcre2_pattern_info(code, PCRE2_INFO_NAMECOUNT, &entries);
    if (groups >= 512 || groups + 1 > capacity / 128) goto done;
    size_t mark_at = (groups + 1) * 128;
    if (entries) {
        pcre2_pattern_info(code, PCRE2_INFO_NAMEENTRYSIZE, &width);
        pcre2_pattern_info(code, PCRE2_INFO_NAMETABLE, &table);
        for (uint32_t i = 0; i < entries; i++, table += width) {
            size_t index = (table[0] << 8) | table[1];
            size_t len = strlen((const char *)table + 2);
            if (index > groups || len >= 128) goto done;
            memcpy(names + index * 128, table + 2, len);
        }
    }
    data = pcre2_match_data_create_from_pattern(code, NULL);
    mc = pcre2_match_context_create(NULL);
    if (!data || !mc) goto done;
    if (backtrack > 1000000 || depth > 100000) goto done;
    pcre2_set_match_limit(mc, backtrack);
    pcre2_set_depth_limit(mc, depth);
    pcre2_set_heap_limit(mc, 8192);
    // Header: groups including match zero, then number of matches. Each row
    // records the participating group count, mark index and byte ranges.
    spans[0] = groups + 1;
    spans[1] = 0;
    size_t next = 2, stride = 2 + 2 * (groups + 1);
    uint32_t retry = 0;
    pcre2_pattern_info(code, PCRE2_INFO_ALLOPTIONS, &options);
    size_t previous = start;
    result = -1;
    while (remaining) {
        result = pcre2_match(code, size ? text : (PCRE2_SPTR)"", size, start, retry, data, mc);
        if (result == PCRE2_ERROR_NOMATCH && retry && start < size) {
            // After an empty match, try a nonempty alternative at the same
            // byte before advancing one code point.
            start++;
            if (options & PCRE2_UTF) while (start < size && (text[start] & 0xc0) == 0x80) start++;
            retry = 0;
            continue;
        }
        if (result <= 0) break;
        if (stride > slots - next) { result = -1001; break; }
        const size_t *offsets = pcre2_get_ovector_pointer(data);
        spans[next] = result;
        spans[next + 1] = 0;
        memcpy(spans + next + 2, offsets, 2 * result * sizeof(size_t));
        PCRE2_SPTR mark = pcre2_get_mark(data);
        if (mark) {
            size_t len = mark[-1];
            if (len + 1 > capacity - mark_at) { result = -1001; break; }
            spans[next + 1] = mark_at;
            memcpy(names + mark_at, mark, len);
            mark_at += len + 1;
        }
        spans[1]++;
        if (!skip_empty || offsets[0] != previous) remaining--;
        previous = offsets[1];
        if (offsets[0] == size && offsets[1] == size) break;
        next += stride;
        start = offsets[1];
        retry = offsets[0] == start ? PCRE2_NOTEMPTY_ATSTART | PCRE2_ANCHORED : 0;
    }
done:
    pcre2_match_context_free(mc);
    pcre2_match_data_free(data);
    pcre2_code_free(code);
    return result;
}
