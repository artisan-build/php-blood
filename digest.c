#include <openssl/evp.h>
#include <stdint.h>
#include <string.h>
#include <xxhash.h>

// Laravel uses PHP's canonical (big-endian) xxh128 bytes for Blade cache names.
int32_t kin_xxh128(const uint8_t *data, size_t length, int64_t seed, uint8_t *output, size_t capacity) {
    XXH128_canonical_t bytes;
    if (capacity != sizeof bytes.digest) return 0;
    XXH128_canonicalFromHash(&bytes, XXH3_128bits_withSeed(data, length, (XXH64_hash_t)seed));
    memcpy(output, bytes.digest, capacity);
    return 1;
}

// PHP's legacy string functions always have a fixed output size. Keep both
// the algorithm selection and the writable extent independent of PHP input.
int32_t kin_digest(const uint8_t *data, size_t length, uint8_t *output, size_t capacity) {
    if (capacity != 16 && capacity != 20) return 0;
    const char *name = capacity == 16 ? "MD5" : "SHA1";
    size_t written = 0;
    return EVP_Q_digest(NULL, name, NULL, data, length, output, &written) && written == capacity;
}
