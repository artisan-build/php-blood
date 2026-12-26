#include <libxml/HTMLparser.h>
#include <libxml/xmlsave.h>
#include <stdint.h>
#include <string.h>

// Copy a bounded preorder snapshot. No libxml pointer crosses the FFI call.
struct snapshot {
    uint8_t *bytes;
    size_t size, used, nodes;
};

static int field(struct snapshot *s, const xmlChar *text) {
    size_t len = text ? xmlStrlen(text) : 0;
    if (len >= s->size - s->used) return 0;
    if (len) memcpy(s->bytes + s->used, text, len);
    s->used += len;
    s->bytes[s->used++] = 0;
    return 1;
}

static int nodes(struct snapshot *s, xmlNodePtr node, unsigned depth) {
    for (; node; node = node->next) {
        if (depth > 32 || ++s->nodes > 512) return 0;
        const xmlChar *name = node->name;
        switch (node->type) {
            case XML_TEXT_NODE: name = BAD_CAST "#text"; break;
            case XML_COMMENT_NODE: name = BAD_CAST "#comment"; break;
            case XML_CDATA_SECTION_NODE: name = BAD_CAST "#cdata-section"; break;
            case XML_ELEMENT_NODE: case XML_PI_NODE: case XML_DTD_NODE: break;
            default: return 0;
        }
        xmlChar header[] = {depth, node->type, 0};
        if (!field(s, header) || !field(s, name)) return 0;
        xmlChar *value = node->type == XML_DTD_NODE ? NULL : xmlNodeGetContent(node);
        int ok = field(s, value);
        xmlFree(value);
        if (!ok) return 0;
        if (node->type == XML_ELEMENT_NODE) {
            for (xmlAttrPtr a = node->properties; a; a = a->next) {
                xmlChar *v = xmlNodeListGetString(node->doc, a->children, 1);
                ok = field(s, a->name) && field(s, v);
                xmlFree(v);
                if (!ok) return 0;
            }
        }
        if (!field(s, NULL)) return 0;
        if (node->type == XML_ELEMENT_NODE && !nodes(s, node->children, depth + 1)) return 0;
    }
    return 1;
}

int32_t kin_html(const uint8_t *input, size_t len, int64_t flags, uint8_t *out, size_t cap) {
    // Legacy DOMDocument::loadHTML, never XML, file input or external DTD loading.
    const int allowed = HTML_PARSE_NODEFDTD | HTML_PARSE_NOERROR | HTML_PARSE_NOWARNING |
                        HTML_PARSE_NOBLANKS | HTML_PARSE_NONET | HTML_PARSE_COMPACT | XML_SAVE_NO_DECL;
    if (!len || len > 65536 || memchr(input, 0, len) || (flags & ~allowed)) return 0;
    htmlParserCtxtPtr ctx = htmlNewParserCtxt();
    if (!ctx) return 0;
    int options = flags | HTML_PARSE_NONET | HTML_PARSE_NOERROR | HTML_PARSE_NOWARNING;
    htmlDocPtr doc = htmlCtxtReadMemory(ctx, (const char *)input, (int)len, NULL, NULL, options);
    struct snapshot s = {out, cap, 0, 0};
    int ok = doc && !ctx->lastError.code && nodes(&s, doc->children, 1);
    xmlFreeDoc(doc);
    htmlFreeParserCtxt(ctx);
    return ok ? (int32_t)s.used : 0;
}
