#include <fnmatch.h>
#include <locale.h>
#include <stdint.h>

// PHP uses libc with request-specific character classification. Never change
// the process locale or interpret the filename as a filesystem path.
int32_t kin_fnmatch(const char *pattern, const char *filename, int32_t flags, int32_t utf8) {
    locale_t locale = newlocale(LC_CTYPE_MASK, utf8 ? "C.UTF-8" : "C", (locale_t)0);
    if (!locale) return -1;
    locale_t previous = uselocale(locale);
    int result = -1;
    if (previous) {
        result = fnmatch(pattern, filename, flags) == 0;
        uselocale(previous);
    }
    freelocale(locale);
    return result;
}
