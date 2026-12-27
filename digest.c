#include <crypt.h>
#include <openssl/crypto.h>
#include <openssl/evp.h>
#include <stdint.h>
#include <string.h>
#include <xxhash.h>

int32_t kin_hash_equals(const uint8_t *a, size_t n, const uint8_t *b, size_t m) {
    return n == m && (!n || CRYPTO_memcmp(a, b, n) == 0);
}

// A zero cost means verify. Never pass an arbitrary algorithm or an
// unbounded work factor from the input through to libxcrypt.
int32_t kin_bcrypt(const uint8_t *input, size_t n, int32_t cost, uint8_t *hash, size_t len) {
    if (len != 60) return -1;
    char setting[CRYPT_GENSALT_OUTPUT_SIZE];
    if (cost) {
        if (cost < 4 || cost > 12 || !crypt_gensalt_rn("$2y$", cost, NULL, 0, setting, sizeof setting)) return -1;
    } else {
        if ((memcmp(hash, "$2y$", 4) && memcmp(hash, "$2a$", 4) && memcmp(hash, "$2b$", 4)) ||
            hash[6] != '$' || hash[4] < '0' || hash[4] > '9' ||
            hash[5] < '0' || hash[5] > '9' || memchr(hash, 0, len)) return 0;
        if (10 * (hash[4] - '0') + hash[5] - '0' > 12) return -1;
        memcpy(setting, hash, 29);
        setting[29] = 0;
    }
    char password[73] = {0};
    if (n) memcpy(password, input, n < 72 ? n : 72);
    struct crypt_data state = {0};
    char *result = crypt_rn(password, setting, &state, sizeof state);
    int ok = result && strlen(result) == len;
    if (ok && cost) memcpy(hash, result, len);
    else if (ok) ok = CRYPTO_memcmp(hash, result, len) == 0;
    OPENSSL_cleanse(password, sizeof password);
    OPENSSL_cleanse(&state, sizeof state);
    return !ok && cost ? -1 : ok;
}

int32_t kin_cbc(int32_t encrypt, const uint8_t *data, size_t length, const uint8_t *key, size_t key_length,
                const uint8_t *iv, size_t iv_length, uint8_t *output, size_t capacity) {
    if (length > 1048576 || capacity < length + 16 || iv_length != 16) return -1;
    if (key_length != 16 && key_length != 32) return -1;
    const EVP_CIPHER *cipher = key_length == 16 ? EVP_aes_128_cbc() : EVP_aes_256_cbc();
    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    if (!ctx) return -1;
    int written = 0, tail = 0;
    int ok = EVP_CipherInit_ex(ctx, cipher, NULL, key, iv, encrypt) &&
             EVP_CipherUpdate(ctx, output, &written, data, (int)length) &&
             EVP_CipherFinal_ex(ctx, output + written, &tail);
    EVP_CIPHER_CTX_free(ctx);
    return ok ? written + tail : -1;
}

int32_t kin_hmac(const uint8_t *data, size_t length, const uint8_t *key, size_t key_length,
                 uint8_t *output, size_t capacity) {
    const char *name;
    switch (capacity) {
        case 16: name = "MD5"; break;
        case 20: name = "SHA1"; break;
        case 32: name = "SHA256"; break;
        case 64: name = "SHA512"; break;
        default: return 0;
    }
    // OpenSSL distinguishes an empty key from a missing key.
    if (!key_length) key = (const uint8_t *)"";
    size_t written = 0;
    return EVP_Q_mac(NULL, "HMAC", NULL, name, NULL, key, key_length, data, length,
                     output, capacity, &written) != NULL && written == capacity;
}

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
