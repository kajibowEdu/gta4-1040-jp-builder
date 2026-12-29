// GTAIV_1040_JapaneseFont.cpp
// SPDX-License-Identifier: MIT  (part of gta4-1040-jp-builder, see LICENSE)
// Self-contained ASI plugin for GTA IV PC 1.0.4.0 (8-bit CFont engine)
// Renders 2-byte encoded Japanese glyphs (0xC0..0xE3 + 0x80..0xBF -> codes 0x0080..0x0947)
// directly from official Rockstar "font4" texture inside fonts.wtd (fonts_j.wtd).

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdarg>

namespace {

// ============================================================================
// Logging
// ============================================================================
static FILE* g_logFile = nullptr;

static void Log(const char* fmt, ...) {
    if (!g_logFile) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(g_logFile, fmt, ap);
    fprintf(g_logFile, "\n");
    fflush(g_logFile);
    va_end(ap);
}

// ============================================================================
// GTA IV 1.0.4.0 Engine Structures & Addresses (relative to 0x00400000)
// ============================================================================
#pragma pack(push, 1)
struct CRect {
    float left;   // bottom_left.x
    float bottom; // bottom_left.y
    float right;  // top_right.x
    float top;    // top_right.y
};

struct TokenStruct1040 {
    int32_t  f0[4];        // +0x00
    char     f10[4][32];   // +0x10 (stride 0x20)
    uint8_t  a90[4];       // +0x90 (checked as uint32_t != 0)
};
static_assert(sizeof(TokenStruct1040) == 0x94, "TokenStruct1040 size mismatch");

struct CFontRenderState1040 {
    uint8_t  pad00[0x0C];
    float    fScaleX;          // +0x0C (0x00EA227C)
    float    fScaleY;          // +0x10 (0x00EA2280)
    float    fBlipScaleX;      // +0x14 (0x00EA2284)
    uint32_t color;            // +0x18 (0x00EA2288)
    float    fExtraSpaceWidth; // +0x1C (0x00EA228C)
    uint32_t nAlignment;       // +0x20 (0x00EA2290)
    uint8_t  bUseColor;        // +0x24 (0x00EA2294)
    uint8_t  nExtraWidthIndex; // +0x25 (0x00EA2295)
    uint8_t  bProportional;    // +0x26 (0x00EA2296)
    uint8_t  pad27[2];
    uint8_t  nFont;            // +0x29 (0x00EA2299)
    uint8_t  pad2A[2];
    float    fEdgeSize;        // +0x2C (0x00EA229C)
    int32_t  TokenType;        // +0x30 (0x00EA22A0)
};
static_assert(sizeof(CFontRenderState1040) == 0x34, "CFontRenderState1040 size mismatch");
#pragma pack(pop)

static constexpr uint32_t kFontDataStride   = 0x250;
static constexpr uint32_t kFontDetailStride = 0x44;

// Function pointer typedefs
using FnHashString_t             = uint32_t(__cdecl*)(const char* str, uint32_t seed);
using FnDictGetElement_t         = void*(__thiscall*)(void* pDict, uint32_t hash);
using FnGraphicsSetRenderState_t = void(__cdecl*)(void* texture, int arg4);
using FnFontFlushBuffer_t        = void(__cdecl*)(int fontId);
using FnFontGetRenderIndex_t     = int(__cdecl*)();
using FnFontGetCharSizeNormal_t  = float(__cdecl*)(uint8_t ch_minus_0x20);
using FnFontRender2DPrimitive_t  = void(__cdecl*)(const CRect* screenRect, const CRect* texRect, uint32_t color, bool buffered);
using FnFontSkipSpaces_t         = const char*(__cdecl*)(const char* str);
using FnFontParseToken_t         = int(__cdecl*)(const char* str, char* outTokenStr, TokenStruct1040* outTokenData);
using FnFontAddTokenStrWidth_t   = void(__cdecl*)(const char* tokenStr, float* pWidth, int renderIndex);

static uintptr_t g_base = 0;

static inline uintptr_t RVA(uint32_t va) {
    return g_base + (va - 0x00400000u);
}

static FnHashString_t             fnHashString             = nullptr;
static FnDictGetElement_t         fnDictGetElement         = nullptr;
static FnGraphicsSetRenderState_t fnGraphicsSetRenderState = nullptr;
static FnFontFlushBuffer_t        fnFontFlushBuffer        = nullptr;
static FnFontGetRenderIndex_t     fnFontGetRenderIndex     = nullptr;
static FnFontGetCharSizeNormal_t  fnFontGetCharSizeNormal  = nullptr;
static FnFontRender2DPrimitive_t  fnFontRender2DPrimitive  = nullptr;
static FnFontSkipSpaces_t         fnFontSkipSpaces         = nullptr;
static FnFontParseToken_t         fnFontParseToken         = nullptr;
static FnFontAddTokenStrWidth_t   fnFontAddTokenStrWidth   = nullptr;

static uint8_t*              pFontDatas       = nullptr; // 0x01009300
static uint8_t*              pFontDetails     = nullptr; // 0x0100EB30
static CFontRenderState1040* pFontRenderState = nullptr; // 0x00EA2270
static float*                pFontResolutionX = nullptr; // 0x00EA22A4
static float*                pFontBlipWidth   = nullptr; // 0x010089FC
static float*                pFontButtonWidths = nullptr; // 0x01009DF4 (indexed directly by token_type 0x100..0x12B)

static uintptr_t g_addrRenderResumeNormal = 0; // 0x007F7B5B
static uintptr_t g_addrRenderLoopNext     = 0; // 0x007F7CAF

static void* g_jpFontTex = nullptr;
static uint32_t g_jpDrawCount = 0;

// ============================================================================
// Japanese Font Metrics (official font4: 2048x2048, 49 cols, 41x41 cells)
// ============================================================================
static constexpr float kTexSize         = 2048.0f;
static constexpr float kCellPitch       = 41.0f;
static constexpr uint32_t kCols         = 49u;
static constexpr float kUvInset         = 0.5f;   // avoid DXT1 bleed across cell borders
static constexpr float kJpAdvanceWidth  = 29.0f;  // virtual units on 512 width
static constexpr float kJpQuadWidth     = 31.0f;  // drawn glyph quad width on 512 width
static constexpr float kJpCharHeightMul = 0.06558f;

// ============================================================================
// 2-byte JP Encoding Helpers
//   code in [0x0080..0x0947] -> idx = code - 0x80 (0..2247)
//   b0 = 0xC0 + (idx >> 6)  [0xC0..0xE3]
//   b1 = 0x80 + (idx & 0x3F)[0x80..0xBF]
// ============================================================================
static inline bool IsJPLead(uint8_t b) {
    return b >= 0xC0u && b <= 0xE3u;
}

static inline bool IsJPTrail(uint8_t b) {
    return b >= 0x80u && b <= 0xBFu;
}

static inline bool IsJPCharAt(const char* p) {
    return IsJPLead(static_cast<uint8_t>(p[0])) && IsJPTrail(static_cast<uint8_t>(p[1]));
}

static inline uint32_t DecodeJPCode(const uint8_t* p) {
    uint32_t idx = (static_cast<uint32_t>(p[0] - 0xC0u) << 6) | static_cast<uint32_t>(p[1] - 0x80u);
    return idx + 0x80u;
}

// Kinsoku (line-start forbidden Japanese punctuation)
static inline bool IsJPKinsokuAt(const char* p) {
    if (!IsJPCharAt(p)) return false;
    uint32_t code = DecodeJPCode(reinterpret_cast<const uint8_t*>(p));
    switch (code) {
        case 0x0090u: // …
        case 0x0095u: // ≫
        case 0x009Au: // 、
        case 0x009Bu: // 。
        case 0x009Eu: // 」
        case 0x00A0u: // 』
        case 0x0947u: // ～
        // small kana and the long vowel mark (codes from data/glyph_map.tsv;
        // ぃ ゎ ヮ have no glyph in font4)
        case 0x00A1u: // ぁ
        case 0x00A4u: // ぅ
        case 0x00A6u: // ぇ
        case 0x00A8u: // ぉ
        case 0x00C1u: // っ
        case 0x00E1u: // ゃ
        case 0x00E3u: // ゅ
        case 0x00E5u: // ょ
        case 0x00EFu: // ァ
        case 0x00F1u: // ィ
        case 0x00F3u: // ゥ
        case 0x00F5u: // ェ
        case 0x00F7u: // ォ
        case 0x0110u: // ッ
        case 0x0130u: // ャ
        case 0x0132u: // ュ
        case 0x0134u: // ョ
        case 0x013Eu: // ヵ
        case 0x013Fu: // ヶ
        case 0x0141u: // ー
            return true;
        default:
            return false;
    }
}

static inline float GetFontSpaceBetween(uint8_t nFont, uint8_t nExtraIdx) {
    if (nFont > 2) nFont = 0;
    if (nExtraIdx > 4) nExtraIdx = 0;
    return *reinterpret_cast<const float*>(pFontDatas + nFont * kFontDataStride + 0x204 + nExtraIdx * 4);
}

static inline void* GetFontTexture(uint8_t nFont) {
    if (nFont > 2) nFont = 0;
    return *reinterpret_cast<void* const*>(pFontDatas + nFont * kFontDataStride + 0x238);
}

static float GetJPCharacterSizeNormal() {
    int idx = fnFontGetRenderIndex();
    const uint8_t* det = pFontDetails + idx * kFontDetailStride;
    float fScaleX    = *reinterpret_cast<const float*>(det + 0x04);
    uint8_t nFont    = *(det + 0x28);
    uint8_t nExtra   = *(det + 0x29);
    float fEdgeSize2 = *reinterpret_cast<const float*>(det + 0x34);
    float extra      = GetFontSpaceBetween(nFont, nExtra);
    return ((kJpAdvanceWidth + extra) / (*pFontResolutionX) + fEdgeSize2) * fScaleX;
}

// Short Japanese runs are one word (any alignment).
// ProcessString starts the first line with offset (x - wrapLeft) for alignments 1/2/3
// (0x007F89C1..0x007F8A48), so only (wrapRight - x) is usable on that line. The phone soft
// keys are drawn left-aligned at x = right edge - string width, which leaves room for exactly
// the whole label; when every Japanese char is its own word, the 2nd char wraps to wrapLeft
// ("戻" + "る" at the far left).
//
// Rules (Hook_SkipWord and Hook_GetStringWidth(!getAll) both use JPWordChars()):
//  (A) Only at the real start of a Japanese run: a run of at most kJpShortRunMax chars
//      (ended by a space, '~', NUL or any non-Japanese byte) is one word, like an English
//      word. Inside a longer run we are never at a run start, so its last 6 chars do not
//      become one word (v1.0.7 counted from the current position: "フ" + "ァウスティン").
//  (B) A whole text that is a single Japanese run of at most kJpLabelMax chars (optionally
//      after leading ~tokens~), e.g. a contact name "ファウスティン" / "リトル・ジェイコブ",
//      is one word. Only the text start qualifies, so the end of a subtitle is unaffected.
//  Otherwise Japanese wraps per char with kinsoku, as before.
//
// Memory safety: the only callers of SkipWord / GetStringWidth are ProcessString
// (0x007F88F0, hooked at entry) and GetMaxWordWidth (0x007F8830, hooked). Both record the
// text range [g_textStart, g_textEnd] before walking it. We look back at p[-2] / p[-1] only
// when g_textStart + 2 <= p <= g_textEnd, i.e. inside that NUL-terminated text. Outside it
// (e.g. ProcessString's own stack buffer after a line break) we read nothing behind p and use
// g_midRunPtr, the last pointer SkipWord returned inside a Japanese run.
static constexpr uint32_t kJpShortRunMax = 6u;
static constexpr uint32_t kJpLabelMax    = 10u;

static const char* g_textStart  = nullptr;  // text being walked by ProcessString / GetMaxWordWidth
static const char* g_textEnd    = nullptr;  // its terminating NUL
static const char* g_labelStart = nullptr;  // g_textStart after leading ~tokens~
static const char* g_midRunPtr  = nullptr;  // last SkipWord result that is inside a JP run

static void __cdecl OnTextStart(const char* s) {
    g_textStart = s;
    g_textEnd = s;
    g_labelStart = s;
    if (!s) return;
    const char* e = s;
    while (*e != '\0') ++e;
    g_textEnd = e;
    const char* q = s;
    while (*q == '~') {                       // skip leading ~tokens~ (forward reads only)
        ++q;
        while (*q != '\0' && *q != '~') ++q;
        if (*q != '~') return;                // unterminated token: no label start
        ++q;
    }
    g_labelStart = q;
}

// True when p is inside a Japanese run (the char before p is Japanese).
static inline bool IsInsideJPRun(const char* p) {
    if (g_textStart && p >= g_textStart + 2 && p <= g_textEnd) {
        // Lead bytes (0xC0..0xE3) and trail bytes (0x80..0xBF) do not overlap, so a trail
        // byte at p[-1] preceded by a lead byte is always one whole Japanese char.
        return IsJPLead(static_cast<uint8_t>(p[-2])) && IsJPTrail(static_cast<uint8_t>(p[-1]));
    }
    if (g_textStart && p >= g_textStart && p <= g_textEnd) {
        return false;                         // first char of the known text
    }
    return p == g_midRunPtr;
}

// Number of consecutive Japanese chars at p, counting at most limit + 1.
static inline uint32_t CountJPRun(const char* p, uint32_t limit) {
    uint32_t n = 0;
    while (n <= limit && IsJPCharAt(p)) {
        ++n;
        p += 2;
    }
    return n;
}

// p points at a Japanese char that starts a word. Returns how many Japanese chars form one
// word under rules (A)/(B), or 0 to wrap per char (with kinsoku).
static uint32_t JPWordChars(const char* p) {
    if (IsInsideJPRun(p)) return 0;
    if (p == g_labelStart) {
        uint32_t n = CountJPRun(p, kJpLabelMax);
        if (n <= kJpLabelMax && p[n * 2] == '\0') return n;      // (B) whole short label
    }
    uint32_t run = CountJPRun(p, kJpShortRunMax);
    return (run <= kJpShortRunMax) ? run : 0u;                    // (A) short run
}

// Hook 8 (entry of CFont::ProcessString 0x007F88F0): record the text, then run the
// replaced "sub esp, 588h" and continue at 0x007F88F6. The text is the 3rd argument
// ([esp+0Ch] at entry). eax/ecx/edx are not inputs (eax is loaded at +6, ecx/edx later).
static uintptr_t g_addrProcessStringResume = 0; // 0x007F88F6

__declspec(naked) static void Naked_ProcessString_Entry() {
    __asm {
        mov eax, dword ptr [esp + 0x0C]
        push eax
        call OnTextStart
        add esp, 4
        sub esp, 0x588
        jmp dword ptr [g_addrProcessStringResume]
    }
}

static float GetJPCharacterSizeDrawing(bool useExtra) {
    float extra = useExtra ? GetFontSpaceBetween(pFontRenderState->nFont, pFontRenderState->nExtraWidthIndex) : 0.0f;
    return ((kJpAdvanceWidth + extra) / (*pFontResolutionX) + pFontRenderState->fEdgeSize) * pFontRenderState->fScaleX;
}

// ============================================================================
// Hook 1: Capture "font4" texture when fonts.wtd is loaded
// ============================================================================
static void* __fastcall Hook_LoadFontTexture(void* pDict, void* /*edx*/, uint32_t hash) {
    void* res = fnDictGetElement(pDict, hash);
    if (pDict) {
        uint32_t h4 = fnHashString("font4", 0);
        void* tex4 = fnDictGetElement(pDict, h4);
        if (tex4) {
            g_jpFontTex = tex4;
            Log("Captured font4 texture: %p (pDict=%p, origHash=0x%08X, origTex=%p)", tex4, pDict, hash, res);
        } else {
            Log("WARNING: font4 not found in fonts.wtd (pDict=%p, h4=0x%08X)", pDict, h4);
        }
    }
    return res;
}

// ============================================================================
// Hook 2: Draw a 2-byte Japanese glyph inside RenderSingleBuffer
// ============================================================================
static void __cdecl DrawJPCharStep(float* pX, float y, const uint8_t* p) {
    float x = *pX;
    uint32_t code = DecodeJPCode(p);
    float advanceW = GetJPCharacterSizeDrawing(true);

    // Clip checks matching Font_PrintChar (0x007F305C..0x007F30B5)
    bool inBounds = (y >= -0.06558f && y <= 1.0f);
    if (inBounds && pFontRenderState->fScaleX > 0.0f) {
        if (-(advanceW / pFontRenderState->fScaleX) > x || x > 1.0f) {
            inBounds = false;
        }
    }

    // 0x0099 = full-width ideographic space (U+3000): advance only
    if (inBounds && code != 0x0099u && code >= 0x0080u && code <= 0x0947u && g_jpFontTex) {
        uint32_t slot = code - 32u;
        uint32_t row  = slot / kCols;
        uint32_t col  = slot % kCols;

        CRect texRect;
        texRect.left   = (static_cast<float>(col) * kCellPitch + kUvInset) / kTexSize;
        texRect.top    = (static_cast<float>(row) * kCellPitch + kUvInset) / kTexSize;
        texRect.right  = (static_cast<float>(col + 1u) * kCellPitch - kUvInset) / kTexSize;
        texRect.bottom = (static_cast<float>(row + 1u) * kCellPitch - kUvInset) / kTexSize;

        float quadW = (kJpQuadWidth / (*pFontResolutionX) + pFontRenderState->fEdgeSize) * pFontRenderState->fScaleX;
        float quadH = pFontRenderState->fScaleY * kJpCharHeightMul;

        CRect screenRect;
        screenRect.left   = x;
        screenRect.bottom = y + quadH;
        screenRect.right  = x + quadW;
        screenRect.top    = y;

        // Flush any pending buffered ASCII quads so painter's order is preserved
        fnFontFlushBuffer(-1);
        fnGraphicsSetRenderState(g_jpFontTex, 1);
        fnFontRender2DPrimitive(&screenRect, &texRect, pFontRenderState->color, false);

        // Restore active font texture for subsequent ASCII chars
        void* origTex = GetFontTexture(pFontRenderState->nFont);
        if (origTex) {
            fnGraphicsSetRenderState(origTex, 1);
        }

        ++g_jpDrawCount;
        if (g_jpDrawCount == 1) {
            Log("First JP glyph drawn! code=0x%04X (row=%u col=%u) x=%.4f y=%.4f w=%.4f h=%.4f color=0x%08X nFont=%u",
                code, row, col, x, y, quadW, quadH, pFontRenderState->color, pFontRenderState->nFont);
        }
    }

    *pX = x + advanceW;
}

__declspec(naked) static void Naked_RenderSingleBuffer_Hook() {
    __asm {
        push eax
        push ecx
        push edx

        mov al, byte ptr [esi]
        cmp al, 0xC0
        jb normal_path
        cmp al, 0xE3
        ja normal_path
        mov cl, byte ptr [esi + 1]
        cmp cl, 0x80
        jb normal_path
        cmp cl, 0xBF
        ja normal_path

        mov eax, dword ptr [pFontRenderState]
        cmp dword ptr [eax + 0x30], 0
        jne normal_path
        cmp dword ptr [g_jpFontTex], 0
        je normal_path

        ; Stack now: [esp+0x18] = x, [esp+0x1C] = y
        push esi                        ; +4 -> x at +0x1C, y at +0x20
        push dword ptr [esp + 0x20]     ; +4 -> x at +0x20 (push y)
        lea eax, [esp + 0x20]           ; &x
        push eax                        ; push &x
        call DrawJPCharStep
        add esp, 12

        pop edx
        pop ecx
        pop eax
        add esi, 2
        jmp dword ptr [g_addrRenderLoopNext]

    normal_path:
        pop edx
        pop ecx
        pop eax
        mov al, byte ptr [esi]
        fld dword ptr [esp + 0x10]
        jmp dword ptr [g_addrRenderResumeNormal]
    }
}

// ============================================================================
// Hook 3: Font_SkipWord (0x007F23B0)
// ============================================================================
static const char* __cdecl Hook_SkipWord(const char* str) {
    if (!str) return nullptr;
    const char* begin = str;
    const char* cur   = str;

    while (true) {
        uint8_t c = static_cast<uint8_t>(*cur);
        if (c == 0 || c == ' ' || c == '~') {
            break;
        }
        if (IsJPCharAt(cur)) {
            if (cur == begin) {
                uint32_t words = JPWordChars(cur);
                if (words != 0) {
                    return cur + words * 2;   // whole short run / label is one word
                }
                cur += 2;
            }
            break;
        }
        ++cur;
    }

    // Keep trailing Japanese kinsoku punctuation attached to the preceding word/char
    if (cur > begin) {
        while (IsJPKinsokuAt(cur)) {
            cur += 2;
        }
        // Remember that the next word starts inside a Japanese run (pointer only, no read)
        if (cur - begin >= 2 && IsJPCharAt(cur) &&
            IsJPLead(static_cast<uint8_t>(cur[-2])) && IsJPTrail(static_cast<uint8_t>(cur[-1]))) {
            g_midRunPtr = cur;
        }
    }
    return cur;
}

// ============================================================================
// Hook 4: Font_GetStringWidth (0x007F7CF0)
// ============================================================================
static float __cdecl Hook_GetStringWidth(const char* str, bool getAll) {
    if (!str) return 0.0f;

    float currentWidth = 0.0f;
    float maxWidth     = 0.0f;
    bool  hadChar      = false;

    int renderIdx = fnFontGetRenderIndex();
    const uint8_t* det = pFontDetails + renderIdx * kFontDetailStride;
    float blipScaleX = *reinterpret_cast<const float*>(det + 0x0C);

    while (true) {
        uint8_t c = static_cast<uint8_t>(*str);
        if (c == 0) {
            break;
        }
        if (c == ' ') {
            if (!getAll) break;
            currentWidth += fnFontGetCharSizeNormal(0);
            ++str;
            continue;
        }
        if (c == '~') {
            if (hadChar && !getAll) break;

            char tokenString[64];
            tokenString[0] = '\0';
            TokenStruct1040 tokenData;
            std::memset(&tokenData, 0, sizeof(tokenData));

            ++str;
            int tokenType = fnFontParseToken(str, tokenString, &tokenData);

            uint32_t f90 = *reinterpret_cast<const uint32_t*>(tokenData.a90);
            if (f90 != 0) {
                for (int i = 0; i < 4; ++i) {
                    if (tokenData.a90[i] == 1) {
                        currentWidth += pFontButtonWidths[tokenData.f0[i]] * blipScaleX;
                    } else if (tokenData.a90[i] == 2) {
                        fnFontAddTokenStrWidth(tokenData.f10[i], &currentWidth, renderIdx);
                    }
                }
            } else {
                if (tokenType >= 0x100 && tokenType <= 0x12B) {
                    currentWidth += pFontButtonWidths[tokenType] * blipScaleX;
                } else {
                    size_t tlen = std::strlen(tokenString);
                    if (tlen > 0 && tlen <= 63) {
                        fnFontAddTokenStrWidth(tokenString, &currentWidth, renderIdx);
                    }
                }
            }

            if (tokenType >= 1000) {
                currentWidth += (*pFontBlipWidth) * blipScaleX;
            }

            while (*str != '\0' && *str != '~') {
                if (*str == 'n') {
                    if (currentWidth > maxWidth) maxWidth = currentWidth;
                    currentWidth = 0.0f;
                }
                ++str;
            }
            if (*str == '~') {
                ++str;
            }

            // Match ProcessString (ProcessToken + SkipWord):
            // if next is end/space/another '~', stop here when !getAll;
            // otherwise continue to measure the immediately following word or 1 JP char.
            if (!getAll && (*str == '\0' || *str == ' ' || *str == '~')) {
                break;
            }
            continue;
        }

        if (IsJPCharAt(str)) {
            if (hadChar && !getAll) break;
            if (!getAll) {
                // Same rule as Hook_SkipWord (JPWordChars)
                uint32_t words = JPWordChars(str);
                if (words != 0) {
                    for (uint32_t i = 0; i < words; ++i) {
                        currentWidth += GetJPCharacterSizeNormal();
                    }
                    hadChar = true;
                    str += words * 2;
                    break;
                }
            }
            currentWidth += GetJPCharacterSizeNormal();
            hadChar = true;
            str += 2;
            while (IsJPKinsokuAt(str)) {
                currentWidth += GetJPCharacterSizeNormal();
                str += 2;
            }
            if (!getAll) break;
            continue;
        }

        // Standard ASCII character
        currentWidth += fnFontGetCharSizeNormal(static_cast<uint8_t>(c - 0x20));
        hadChar = true;
        ++str;

        if (!getAll && IsJPKinsokuAt(str)) {
            while (IsJPKinsokuAt(str)) {
                currentWidth += GetJPCharacterSizeNormal();
                str += 2;
            }
            break;
        }
    }

    return (currentWidth > maxWidth) ? currentWidth : maxWidth;
}

// ============================================================================
// Hook 5: Font_GetMaxWordWidth (0x007F8830)
// ============================================================================
static float __cdecl Hook_GetMaxWordWidth(const char* text) {
    if (!text) return 0.0f;
    OnTextStart(text);
    float maxWordWidth = 0.0f;

    while (*text != '\0') {
        float w = Hook_GetStringWidth(text, false);
        if (w > maxWordWidth) maxWordWidth = w;

        const char* next = Hook_SkipWord(text);
        if (next == text) {
            if (*text == '~') {
                ++next;
                while (*next != '\0' && *next != '~') ++next;
                if (*next == '~') ++next;
                next = Hook_SkipWord(next);
            } else {
                ++next;
            }
        }
        text = fnFontSkipSpaces(next);
    }
    return maxWordWidth;
}

// ============================================================================
// Hook 6: Font_StrCpyUpper (0x007F1CF0)
//   char* __cdecl (char* dst, const char* src): copy + uppercase, used by the
//   pause-map area name (0x004829C9), key names and a few compares. The game
//   subtracts 0x20 from a-z and from every byte >= 0xE0 (cp1252), or from
//   a-z / 0xAE..0xCD in Russian mode (byte at 0x010059EC == 'r'). That turns
//   the 2-byte Japanese lead bytes 0xE0..0xE3 into 0xC0..0xC3 (another glyph,
//   e.g. the second-to-last kanji of the airport area name). Outside Russian
//   mode, copy a valid Japanese pair unchanged; everything else is identical.
// ============================================================================
static const uint8_t* pFontLanguageCode = nullptr; // 0x010059EC

static char* __cdecl UpperCopyJP(char* dst, const char* src, bool russian) {
    char* d = dst;
    const char* s = src;
    while (*s != '\0') {
        if (!russian && IsJPCharAt(s)) {
            d[0] = s[0];
            d[1] = s[1];
            d += 2;
            s += 2;
            continue;
        }
        uint8_t c = static_cast<uint8_t>(*s);
        bool up;
        if (russian) {
            up = (c >= 'a' && c <= 'z') || (c >= 0xAEu && c <= 0xCDu);
        } else {
            up = (c >= 'a' && c <= 'z') || (c >= 0xE0u);
        }
        *d++ = static_cast<char>(up ? static_cast<uint8_t>(c - 0x20u) : c);
        ++s;
    }
    *d = '\0';
    return dst;
}

static char* __cdecl Hook_StrCpyUpper(char* dst, const char* src) {
    return UpperCopyJP(dst, src, pFontLanguageCode && *pFontLanguageCode == 'r');
}

// ============================================================================
// Patching Helpers
// ============================================================================
static bool WritePatch(uintptr_t addr, const void* bytes, size_t len) {
    DWORD oldProt = 0;
    if (!VirtualProtect(reinterpret_cast<void*>(addr), len, PAGE_EXECUTE_READWRITE, &oldProt)) {
        return false;
    }
    std::memcpy(reinterpret_cast<void*>(addr), bytes, len);
    VirtualProtect(reinterpret_cast<void*>(addr), len, oldProt, &oldProt);
    FlushInstructionCache(GetCurrentProcess(), reinterpret_cast<void*>(addr), len);
    return true;
}

static bool MakeJMP(uintptr_t from, uintptr_t to, size_t nopTail = 0) {
    uint8_t buf[16];
    buf[0] = 0xE9;
    int32_t rel = static_cast<int32_t>(to - (from + 5));
    std::memcpy(buf + 1, &rel, 4);
    for (size_t i = 0; i < nopTail; ++i) buf[5 + i] = 0x90;
    return WritePatch(from, buf, 5 + nopTail);
}

static bool MakeCALL(uintptr_t from, uintptr_t to) {
    uint8_t buf[5];
    buf[0] = 0xE8;
    int32_t rel = static_cast<int32_t>(to - (from + 5));
    std::memcpy(buf + 1, &rel, 4);
    return WritePatch(from, buf, 5);
}

static bool CheckBytes(uintptr_t addr, const uint8_t* expected, size_t len) {
    return std::memcmp(reinterpret_cast<const void*>(addr), expected, len) == 0;
}

// A 4-byte absolute address inside the code (an entry of the PE .reloc table).
// The loader rebases it when GTAIV.exe is not loaded at 0x00400000 (ASLR), so
// compare it with the rebased value instead of fixed bytes.
static bool CheckAbs32(uintptr_t addr, uint32_t va) {
    uint32_t v = 0;
    std::memcpy(&v, reinterpret_cast<const void*>(addr), 4);
    return v == static_cast<uint32_t>(RVA(va));
}

// Verify GTAIV.exe 1.0.4.0 instruction signatures before patching.
// Checked against the 1.0.4.0 .reloc table: the only relocated bytes inside
// these ranges are the 4 bytes at 0x007F1D02 (address 0x010059EC). The next
// relocation after 0x007F88F0 is at 0x007F88F7, past the 6 patched bytes.
static bool VerifySignatures() {
    static const uint8_t sigSkipWord[]  = { 0x8B, 0x44, 0x24, 0x04, 0x85, 0xC0 };
    static const uint8_t sigRenderBuf[] = { 0x8A, 0x06, 0xD9, 0x44, 0x24, 0x10 };
    static const uint8_t sigLoadTex1[]  = { 0xE8, 0xAA, 0x9D, 0xC3, 0xFF };
    static const uint8_t sigLoadTex2[]  = { 0xE8, 0xAA, 0x98, 0xC3, 0xFF };
    static const uint8_t sigGetStrW[]   = { 0x81, 0xEC, 0x64, 0x08, 0x00, 0x00 };
    static const uint8_t sigGetMaxW[]   = { 0x51, 0x56, 0x8B, 0x74, 0x24, 0x0C };
    // 0x007F1CF0: mov eax,[esp+4]; push esi; mov esi,[esp+0Ch]; cmp byte [esi],0;
    //             mov edx,eax; jz +40h; cmp byte [0x010059EC],72h
    static const uint8_t sigStrUpperA[] = { 0x8B, 0x44, 0x24, 0x04, 0x56, 0x8B, 0x74, 0x24, 0x0C,
                                            0x80, 0x3E, 0x00, 0x8B, 0xD0, 0x74, 0x40,
                                            0x80, 0x3D };            // +0x00..+0x11
    static const uint8_t sigStrUpperB[] = { 0x72 };                  // +0x16 (imm8 'r')
    // 0x007F88F0 (ProcessString): sub esp, 588h; mov eax, [...]
    static const uint8_t sigProcStr[]   = { 0x81, 0xEC, 0x88, 0x05, 0x00, 0x00, 0xA1 };

    return CheckBytes(RVA(0x007F23B0), sigSkipWord, sizeof(sigSkipWord)) &&
           CheckBytes(RVA(0x007F7B55), sigRenderBuf, sizeof(sigRenderBuf)) &&
           CheckBytes(RVA(0x007F53D1), sigLoadTex1, sizeof(sigLoadTex1)) &&
           CheckBytes(RVA(0x007F58D1), sigLoadTex2, sizeof(sigLoadTex2)) &&
           CheckBytes(RVA(0x007F7CF0), sigGetStrW, sizeof(sigGetStrW)) &&
           CheckBytes(RVA(0x007F8830), sigGetMaxW, sizeof(sigGetMaxW)) &&
           CheckBytes(RVA(0x007F1CF0), sigStrUpperA, sizeof(sigStrUpperA)) &&
           CheckAbs32(RVA(0x007F1D02), 0x010059ECu) &&             // +0x12 (relocated)
           CheckBytes(RVA(0x007F1D06), sigStrUpperB, sizeof(sigStrUpperB)) &&
           CheckBytes(RVA(0x007F88F0), sigProcStr, sizeof(sigProcStr));
}
// END_SIGNATURES

static void InitPlugin() {
    g_logFile = std::fopen("jp_font_1040.log", "w");
    g_base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    Log("GTAIV_1040_JapaneseFont initializing... module base = 0x%08X", static_cast<uint32_t>(g_base));

    if (!VerifySignatures()) {
        Log("ERROR: Signature mismatch! Not GTAIV.exe 1.0.4.0 or already patched. Aborting.");
        return;
    }

    // Bind game functions & globals
    fnHashString             = reinterpret_cast<FnHashString_t>(RVA(0x0045A300));
    fnDictGetElement         = reinterpret_cast<FnDictGetElement_t>(RVA(0x0042F180));
    fnGraphicsSetRenderState = reinterpret_cast<FnGraphicsSetRenderState_t>(RVA(0x007AAD90));
    fnFontFlushBuffer        = reinterpret_cast<FnFontFlushBuffer_t>(RVA(0x007F2080));
    fnFontGetRenderIndex     = reinterpret_cast<FnFontGetRenderIndex_t>(RVA(0x007F2660));
    fnFontGetCharSizeNormal  = reinterpret_cast<FnFontGetCharSizeNormal_t>(RVA(0x007F2690));
    fnFontRender2DPrimitive  = reinterpret_cast<FnFontRender2DPrimitive_t>(RVA(0x007F2F60));
    fnFontSkipSpaces         = reinterpret_cast<FnFontSkipSpaces_t>(RVA(0x007F23E0));
    fnFontParseToken         = reinterpret_cast<FnFontParseToken_t>(RVA(0x007F5B00));
    fnFontAddTokenStrWidth   = reinterpret_cast<FnFontAddTokenStrWidth_t>(RVA(0x007F35B0));

    pFontDatas        = reinterpret_cast<uint8_t*>(RVA(0x01009300));
    pFontDetails      = reinterpret_cast<uint8_t*>(RVA(0x0100EB30));
    pFontRenderState  = reinterpret_cast<CFontRenderState1040*>(RVA(0x00EA2270));
    pFontResolutionX  = reinterpret_cast<float*>(RVA(0x00EA22A4));
    pFontBlipWidth    = reinterpret_cast<float*>(RVA(0x010089FC));
    pFontButtonWidths = reinterpret_cast<float*>(RVA(0x01009DF4));
    pFontLanguageCode = reinterpret_cast<const uint8_t*>(RVA(0x010059EC));

    g_addrRenderResumeNormal = RVA(0x007F7B5B);
    g_addrRenderLoopNext     = RVA(0x007F7CAF);
    g_addrProcessStringResume = RVA(0x007F88F6);

    // Install hooks
    bool ok = true;
    ok &= MakeCALL(RVA(0x007F53D1), reinterpret_cast<uintptr_t>(&Hook_LoadFontTexture));
    ok &= MakeCALL(RVA(0x007F58D1), reinterpret_cast<uintptr_t>(&Hook_LoadFontTexture));
    ok &= MakeJMP(RVA(0x007F7B55), reinterpret_cast<uintptr_t>(&Naked_RenderSingleBuffer_Hook), 1);
    ok &= MakeJMP(RVA(0x007F23B0), reinterpret_cast<uintptr_t>(&Hook_SkipWord));
    ok &= MakeJMP(RVA(0x007F7CF0), reinterpret_cast<uintptr_t>(&Hook_GetStringWidth));
    ok &= MakeJMP(RVA(0x007F8830), reinterpret_cast<uintptr_t>(&Hook_GetMaxWordWidth));
    ok &= MakeJMP(RVA(0x007F1CF0), reinterpret_cast<uintptr_t>(&Hook_StrCpyUpper));
    ok &= MakeJMP(RVA(0x007F88F0), reinterpret_cast<uintptr_t>(&Naked_ProcessString_Entry), 1);

    Log("All 8 hooks installed: ok=%d", ok ? 1 : 0);
}

} // namespace

BOOL WINAPI DllMain(HINSTANCE hinstDLL, DWORD fdwReason, LPVOID /*lpvReserved*/) {
    if (fdwReason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hinstDLL);
        InitPlugin();
    } else if (fdwReason == DLL_PROCESS_DETACH) {
        if (g_logFile) {
            Log("Detaching. Total JP glyphs drawn: %u", g_jpDrawCount);
            std::fclose(g_logFile);
            g_logFile = nullptr;
        }
    }
    return TRUE;
}
