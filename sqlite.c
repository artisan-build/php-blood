#include <sqlite3.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

size_t kin_sqlite_version(uint8_t *out, size_t cap) {
    const char *version = sqlite3_libversion();
    size_t n = strlen(version);
    if (n > cap) return 0;
    memcpy(out, version, n);
    return n;
}

// Only accept the operations needed by the in-memory query builder. In
// particular, ATTACH (including VACUUM INTO) and temp schemas fail.
static int authorize(void *ctx, int op, const char *a, const char *b,
                     const char *schema, const char *trigger) {
    if (trigger || (schema && strcmp(schema, "main"))) return SQLITE_DENY;
    switch (op) {
        case SQLITE_PRAGMA:
            return a && !sqlite3_stricmp(a, "foreign_keys") ? SQLITE_OK : SQLITE_DENY;
        case SQLITE_CREATE_TABLE: case SQLITE_CREATE_INDEX: case SQLITE_DROP_TABLE:
            *(int *)ctx = op;
            return SQLITE_OK;
        case SQLITE_REINDEX:
            // SQLite populates a new index through the REINDEX action.
            return *(int *)ctx == SQLITE_CREATE_INDEX ? SQLITE_OK : SQLITE_DENY;
        case SQLITE_INSERT: case SQLITE_UPDATE: case SQLITE_DELETE:
            // Schema changes also issue internal writes. Keep the DDL action
            // once seen, even when DROP deletes rows from the table.
            if (!*(int *)ctx) *(int *)ctx = op;
            return SQLITE_OK;
        case SQLITE_SELECT: case SQLITE_READ:
            return SQLITE_OK;
        case SQLITE_FUNCTION:
            if (b && (!sqlite3_stricmp(b, "count") || !sqlite3_stricmp(b, "typeof") ||
                      !sqlite3_stricmp(b, "json_extract") || !sqlite3_stricmp(b, "json_type") ||
                      !sqlite3_stricmp(b, "json_array_length") || !sqlite3_stricmp(b, "json_patch") ||
                      !sqlite3_stricmp(b, "json") || !sqlite3_stricmp(b, "ifnull") ||
                      !sqlite3_stricmp(b, "sum") || !sqlite3_stricmp(b, "avg") || !sqlite3_stricmp(b, "max") ||
                      !sqlite3_stricmp(b, "min"))) return SQLITE_OK;
    }
    return SQLITE_DENY;
}

static int stop(void *budget) { return --*(int *)budget <= 0; }

// One prepared statement per call. The VM owns the database image, never a
// native handle. Keep the image length, last row ID and change count across
// calls. Return row bytes, or a negative constraint message length. Zero
// rejects unsupported operations without exposing them as catchable errors.
int64_t kin_sqlite(const char *sql, size_t len, const char *args, size_t size,
                   uint8_t *image, size_t cap, int64_t *state, size_t count,
                   uint8_t *out, size_t limit) {
    sqlite3 *db = NULL;
    sqlite3_stmt *stmt = NULL;
    int64_t result = 0;
    int budget = 1000, action = 0, foreign_keys;
    if (!len || len > 16384 || memchr(sql, 0, len) || size > 65536 ||
        count != 4 || state[0] < 0 || (size_t)state[0] > cap || !limit) return 0;
    if (sqlite3_open(":memory:", &db) != SQLITE_OK) goto done;
    if (sqlite3_exec(db, "PRAGMA temp_store=MEMORY", NULL, NULL, NULL)) goto done;
    if (sqlite3_deserialize(db, "main", image, state[0], cap, 0)) goto done;
    if (sqlite3_db_config(db, SQLITE_DBCONFIG_ENABLE_FKEY, (int)state[3], &foreign_keys)) goto done;
    sqlite3_set_last_insert_rowid(db, state[1]);
    sqlite3_limit(db, SQLITE_LIMIT_LENGTH, 65536);
    sqlite3_limit(db, SQLITE_LIMIT_COLUMN, 64);
    sqlite3_limit(db, SQLITE_LIMIT_VARIABLE_NUMBER, 256);
    sqlite3_limit(db, SQLITE_LIMIT_ATTACHED, 0);
    sqlite3_limit(db, SQLITE_LIMIT_EXPR_DEPTH, 64);
    sqlite3_limit(db, SQLITE_LIMIT_VDBE_OP, 10000);
    sqlite3_progress_handler(db, 100, stop, &budget);
    if (sqlite3_set_authorizer(db, authorize, &action)) goto done;
    const char *tail;
    if (sqlite3_prepare_v3(db, sql, (int)len, SQLITE_PREPARE_NO_VTAB, &stmt, &tail) ||
        !stmt || tail != sql + len) goto done;
    // SQLite assigns one slot per distinct name, regardless of how often
    // it occurs. Let its parser distinguish placeholders from SQL literals.
    int slots = sqlite3_bind_parameter_count(stmt);
    uint8_t bound[257] = {0};
    for (int n = 0; n < slots; n++) {
        if (!size) goto done;
        const char *end = memchr(args, 0, size);
        if (!end || end == args) goto done;
        int i = *args == ':' ? sqlite3_bind_parameter_index(stmt, args) : (int)strtol(args, NULL, 10);
        if (i < 1 || i > slots || i > 256 || bound[i]) goto done;
        bound[i] = 1;
        size -= end + 1 - args;
        args = end + 1;
        end = memchr(args, 0, size);
        if (!end || end == args) goto done;
        int rc;
        switch (*args) {
            case 'i': rc = sqlite3_bind_int64(stmt, i, strtoll(args + 1, NULL, 10)); break;
            case 's': rc = sqlite3_bind_text(stmt, i, args + 1, (int)(end-args-1), SQLITE_STATIC); break;
            case 'n': rc = sqlite3_bind_null(stmt, i); break;
            default: goto done;
        }
        if (rc) goto done;
        size -= end + 1 - args;
        args = end + 1;
    }
    if (size) goto done;
    int cols = sqlite3_column_count(stmt), rows = 0, rc;
    int dml = action == SQLITE_INSERT || action == SQLITE_UPDATE || action == SQLITE_DELETE;
    size_t pos = 1;
    out[0] = (uint8_t)cols;
    while ((rc = sqlite3_step(stmt)) == SQLITE_ROW) {
        // RETURNING uses the same bounded row buffer as SELECT.
        if (++rows > 256 || !cols || (!dml && !sqlite3_stmt_readonly(stmt))) goto done;
        for (int i = 0; i < cols; i++) {
            const char *key = sqlite3_column_name(stmt, i);
            int type = sqlite3_column_type(stmt, i);
            if (!key || type == SQLITE_BLOB) goto done;
            if (type == SQLITE_FLOAT) {
                // SQLite's text conversion can lose low bits of a double.
                double value = sqlite3_column_double(stmt, i);
                uint64_t bits;
                memcpy(&bits, &value, sizeof bits);
                int n = snprintf((char *)out + pos, limit - pos, "%s%cd%" PRIu64, key, 0, bits);
                if (n < 0 || (size_t)n >= limit - pos) goto done;
                pos += (size_t)n + 1;
                continue;
            }
            const unsigned char *v = type == SQLITE_NULL ? (const unsigned char *)"" : sqlite3_column_text(stmt, i);
            size_t n = sqlite3_column_bytes(stmt, i), k = strlen(key);
            if (!v || memchr(v, 0, n) || k + n + 3 > limit - pos) goto done;
            memcpy(out+pos, key, k+1); pos += k+1;
            out[pos++] = type == SQLITE_INTEGER ? 'i' : type == SQLITE_NULL ? 'n' : 's';
            memcpy(out+pos, v, n+1); pos += n+1;
        }
    }
    if (rc == SQLITE_CONSTRAINT) {
        const char *message = sqlite3_errmsg(db);
        size_t n = strlen(message);
        if (!n || n > limit) goto done;
        memcpy(out, message, n);
        result = -(int64_t)n;
    } else if (rc == SQLITE_DONE) result = pos;
    else goto done;
    sqlite3_int64 length = 0;
    sqlite3_serialize(db, "main", &length, SQLITE_SERIALIZE_NOCOPY);
    if (length < 0 || (size_t)length > cap) { result = 0; goto done; }
    if (sqlite3_db_config(db, SQLITE_DBCONFIG_ENABLE_FKEY, -1, &foreign_keys)) { result = 0; goto done; }
    state[3] = foreign_keys;
    state[0] = length;
    state[1] = sqlite3_last_insert_rowid(db);
    // DROP IF EXISTS on a missing table requests no action at all.
    if (dml) state[2] = sqlite3_changes(db);
done:
    sqlite3_finalize(stmt);
    sqlite3_close(db);
    return result;
}
