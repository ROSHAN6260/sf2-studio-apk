
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static inline uint8_t clamp8(int v) {
    return (uint8_t)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

/* =========================================================================
 * UNCOMPRESSED FORMATS -> RGBA8888 (row-order as stored in raw bytes)
 * ========================================================================= */
void dec_rgb565(const uint8_t *src, int w, int h, uint8_t *dst) {
    int n = w * h;
    for (int i = 0; i < n; i++) {
        uint16_t v = (uint16_t)(src[i * 2] | (src[i * 2 + 1] << 8));
        uint8_t r = (uint8_t)((v >> 11) & 31);
        uint8_t g = (uint8_t)((v >> 5) & 63);
        uint8_t b = (uint8_t)(v & 31);
        dst[i * 4 + 0] = (uint8_t)((r << 3) | (r >> 2));
        dst[i * 4 + 1] = (uint8_t)((g << 2) | (g >> 4));
        dst[i * 4 + 2] = (uint8_t)((b << 3) | (b >> 2));
        dst[i * 4 + 3] = 255;
    }
}

void dec_rgba4444(const uint8_t *src, int w, int h, uint8_t *dst) {
    int n = w * h;
    for (int i = 0; i < n; i++) {
        uint16_t v = (uint16_t)(src[i * 2] | (src[i * 2 + 1] << 8));
        uint8_t r = (uint8_t)((v >> 12) & 15);
        uint8_t g = (uint8_t)((v >> 8) & 15);
        uint8_t b = (uint8_t)((v >> 4) & 15);
        uint8_t a = (uint8_t)(v & 15);
        dst[i * 4 + 0] = (uint8_t)((r << 4) | r);
        dst[i * 4 + 1] = (uint8_t)((g << 4) | g);
        dst[i * 4 + 2] = (uint8_t)((b << 4) | b);
        dst[i * 4 + 3] = (uint8_t)((a << 4) | a);
    }
}

void dec_argb4444(const uint8_t *src, int w, int h, uint8_t *dst) {
    int n = w * h;
    for (int i = 0; i < n; i++) {
        uint16_t v = (uint16_t)(src[i * 2] | (src[i * 2 + 1] << 8));
        uint8_t a = (uint8_t)((v >> 12) & 15);
        uint8_t r = (uint8_t)((v >> 8) & 15);
        uint8_t g = (uint8_t)((v >> 4) & 15);
        uint8_t b = (uint8_t)(v & 15);
        dst[i * 4 + 0] = (uint8_t)((r << 4) | r);
        dst[i * 4 + 1] = (uint8_t)((g << 4) | g);
        dst[i * 4 + 2] = (uint8_t)((b << 4) | b);
        dst[i * 4 + 3] = (uint8_t)((a << 4) | a);
    }
}

/* =========================================================================
 * DXT1 (BC1) & DXT5 (BC3)
 * ========================================================================= */
static void decode_bc1_block(const uint8_t *blk, uint8_t out[16][4], int has_alpha_mode) {
    uint16_t c0 = (uint16_t)(blk[0] | (blk[1] << 8));
    uint16_t c1 = (uint16_t)(blk[2] | (blk[3] << 8));
    uint8_t col[4][4];
    col[0][0] = (uint8_t)(((c0 >> 11) & 31) * 255 / 31);
    col[0][1] = (uint8_t)(((c0 >> 5) & 63) * 255 / 63);
    col[0][2] = (uint8_t)((c0 & 31) * 255 / 31);
    col[0][3] = 255;
    col[1][0] = (uint8_t)(((c1 >> 11) & 31) * 255 / 31);
    col[1][1] = (uint8_t)(((c1 >> 5) & 63) * 255 / 63);
    col[1][2] = (uint8_t)((c1 & 31) * 255 / 31);
    col[1][3] = 255;

    if (!has_alpha_mode || c0 > c1) {
        for (int c = 0; c < 3; c++) {
            col[2][c] = (uint8_t)((2 * col[0][c] + col[1][c]) / 3);
            col[3][c] = (uint8_t)((col[0][c] + 2 * col[1][c]) / 3);
        }
        col[2][3] = 255;
        col[3][3] = 255;
    } else {
        for (int c = 0; c < 3; c++) {
            col[2][c] = (uint8_t)((col[0][c] + col[1][c]) / 2);
            col[3][c] = 0;
        }
        col[2][3] = 255;
        col[3][3] = 0;
    }

    uint32_t idx = (uint32_t)blk[4] | ((uint32_t)blk[5] << 8) | ((uint32_t)blk[6] << 16) | ((uint32_t)blk[7] << 24);
    for (int i = 0; i < 16; i++) {
        uint32_t k = (idx >> (i * 2)) & 3;
        out[i][0] = col[k][0];
        out[i][1] = col[k][1];
        out[i][2] = col[k][2];
        out[i][3] = col[k][3];
    }
}

void dec_bc1(const uint8_t *src, int w, int h, uint8_t *dst) {
    int bx_cnt = (w + 3) / 4, by_cnt = (h + 3) / 4;
    uint8_t blk_rgba[16][4];
    for (int by = 0; by < by_cnt; by++) {
        for (int bx = 0; bx < bx_cnt; bx++) {
            decode_bc1_block(src + (by * bx_cnt + bx) * 8, blk_rgba, 1);
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py;
                if (y >= h) continue;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px;
                    if (x >= w) continue;
                    memcpy(dst + (y * w + x) * 4, blk_rgba[py * 4 + px], 4);
                }
            }
        }
    }
}

void dec_bc3(const uint8_t *src, int w, int h, uint8_t *dst) {
    int bx_cnt = (w + 3) / 4, by_cnt = (h + 3) / 4;
    uint8_t blk_rgba[16][4];
    for (int by = 0; by < by_cnt; by++) {
        for (int bx = 0; bx < bx_cnt; bx++) {
            const uint8_t *b = src + (by * bx_cnt + bx) * 16;
            uint8_t a[8];
            a[0] = b[0];
            a[1] = b[1];
            if (a[0] > a[1]) {
                for (int i = 1; i <= 6; i++) a[i + 1] = (uint8_t)(((7 - i) * a[0] + i * a[1]) / 7);
            } else {
                for (int i = 1; i <= 4; i++) a[i + 1] = (uint8_t)(((5 - i) * a[0] + i * a[1]) / 5);
                a[6] = 0;
                a[7] = 255;
            }
            uint64_t abits = 0;
            for (int i = 0; i < 6; i++) abits |= ((uint64_t)b[2 + i]) << (8 * i);
            decode_bc1_block(b + 8, blk_rgba, 0);
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py;
                if (y >= h) continue;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px;
                    if (x >= w) continue;
                    int idx = py * 4 + px;
                    uint8_t *p = dst + (y * w + x) * 4;
                    p[0] = blk_rgba[idx][0];
                    p[1] = blk_rgba[idx][1];
                    p[2] = blk_rgba[idx][2];
                    p[3] = a[(abits >> (idx * 3)) & 7];
                }
            }
        }
    }
}

/* =========================================================================
 * ETC1 & ETC2 (RGB, RGBA1 punchthrough, RGBA8 with EAC alpha)
 * ========================================================================= */
static const int ETC_MOD[8][4] = {
    {  2,   8,  -2,   -8},
    {  5,  17,  -5,  -17},
    {  9,  29,  -9,  -29},
    { 13,  42, -13,  -42},
    { 18,  60, -18,  -60},
    { 24,  80, -24,  -80},
    { 33, 106, -33, -106},
    { 47, 183, -47, -183}
};
static const int ETC2_DIST[8] = {3, 6, 11, 16, 23, 32, 41, 64};
static const int EAC_MOD[16][8] = {
    {-3,-6,-9,-15, 2, 5, 8,14}, {-3,-7,-10,-13, 2, 6, 9,12},
    {-2,-5,-8,-13, 1, 4, 7,12}, {-2,-4,-6,-13, 1, 3, 5,12},
    {-3,-6,-8,-12, 2, 5, 7,11}, {-3,-7,-9,-11, 2, 6, 8,10},
    {-4,-7,-8,-11, 3, 6, 7,10}, {-3,-5,-8,-11, 2, 4, 7,10},
    {-2,-6,-8,-10, 1, 5, 7, 9}, {-2,-5,-8,-10, 1, 4, 7, 9},
    {-2,-4,-8,-10, 1, 3, 7, 9}, {-2,-5,-7,-10, 1, 4, 6, 9},
    {-3,-4,-7,-10, 2, 3, 6, 9}, {-1,-2,-3,-10, 0, 1, 2, 9},
    {-4,-6,-8,-9,  3, 5, 7, 8}, {-3,-5,-7,-9,  2, 4, 6, 8}
};

static inline int ext4(int v) { return (v << 4) | v; }
static inline int ext5(int v) { return (v << 3) | (v >> 2); }
static inline int ext6(int v) { return (v << 2) | (v >> 4); }
static inline int ext7(int v) { return (v << 1) | (v >> 6); }
static inline int sext3(int v) { return (v & 4) ? (v - 8) : v; }

static void decode_etc_color_block(const uint8_t *b, uint8_t out[16][4], int is_etc2, int punchthrough) {
    uint32_t hi = ((uint32_t)b[0] << 24) | ((uint32_t)b[1] << 16) | ((uint32_t)b[2] << 8) | b[3];
    uint32_t lo = ((uint32_t)b[4] << 24) | ((uint32_t)b[5] << 16) | ((uint32_t)b[6] << 8) | b[7];
    int diff = (hi >> 1) & 1;
    int flip = hi & 1;

    int r1 = (hi >> 27) & 31, dr = sext3((hi >> 24) & 7);
    int g1 = (hi >> 19) & 31, dg = sext3((hi >> 16) & 7);
    int b1 = (hi >> 11) & 31, db = sext3((hi >> 8) & 7);
    int r2 = r1 + dr, g2 = g1 + dg, b2 = b1 + db;

    if (is_etc2 && (diff || punchthrough)) {
        if (r2 < 0 || r2 > 31) {
            /* T mode */
            int R1 = (((hi >> 27) & 3) << 2) | ((hi >> 24) & 3);
            int G1 = (hi >> 20) & 15, B1 = (hi >> 16) & 15;
            int R2 = (hi >> 12) & 15, G2 = (hi >> 8) & 15, B2 = (hi >> 4) & 15;
            int di = (((hi >> 2) & 3) << 1) | (hi & 1);
            int d = ETC2_DIST[di];
            uint8_t pal[4][4] = {
                {(uint8_t)ext4(R1), (uint8_t)ext4(G1), (uint8_t)ext4(B1), 255},
                {clamp8(ext4(R2) + d), clamp8(ext4(G2) + d), clamp8(ext4(B2) + d), 255},
                {(uint8_t)ext4(R2), (uint8_t)ext4(G2), (uint8_t)ext4(B2), 255},
                {clamp8(ext4(R2) - d), clamp8(ext4(G2) - d), clamp8(ext4(B2) - d), 255}
            };
            if (punchthrough && !diff) { pal[2][0] = pal[2][1] = pal[2][2] = pal[2][3] = 0; }
            for (int i = 0; i < 16; i++) {
                int x = i >> 2, y = i & 3;
                int pidx = (((lo >> (i + 16)) & 1) << 1) | ((lo >> i) & 1);
                memcpy(out[y * 4 + x], pal[pidx], 4);
            }
            return;
        }
        if (g2 < 0 || g2 > 31) {
            /* H mode */
            int R1 = (hi >> 23) & 15;
            int G1 = (((hi >> 20) & 7) << 1) | ((hi >> 19) & 1);
            int B1 = (((hi >> 15) & 1) << 3) | ((hi >> 12) & 7);
            int R2 = (hi >> 8) & 15, G2 = (hi >> 4) & 15, B2 = hi & 15;
            int c1 = (R1 << 8) | (G1 << 4) | B1;
            int c2 = (R2 << 8) | (G2 << 4) | B2;
            int da = (((hi >> 11) & 1) << 2) | (((hi >> 2) & 1) << 1) | (c1 >= c2 ? 1 : 0);
            int d = ETC2_DIST[da];
            uint8_t pal[4][4] = {
                {clamp8(ext4(R1) + d), clamp8(ext4(G1) + d), clamp8(ext4(B1) + d), 255},
                {clamp8(ext4(R1) - d), clamp8(ext4(G1) - d), clamp8(ext4(B1) - d), 255},
                {clamp8(ext4(R2) + d), clamp8(ext4(G2) + d), clamp8(ext4(B2) + d), 255},
                {clamp8(ext4(R2) - d), clamp8(ext4(G2) - d), clamp8(ext4(B2) - d), 255}
            };
            if (punchthrough && !diff) { pal[2][0] = pal[2][1] = pal[2][2] = pal[2][3] = 0; }
            for (int i = 0; i < 16; i++) {
                int x = i >> 2, y = i & 3;
                int pidx = (((lo >> (i + 16)) & 1) << 1) | ((lo >> i) & 1);
                memcpy(out[y * 4 + x], pal[pidx], 4);
            }
            return;
        }
        if (b2 < 0 || b2 > 31) {
            /* Planar mode */
            int RO = ext6((hi >> 25) & 63);
            int GO = ext7((((hi >> 24) & 1) << 6) | ((hi >> 17) & 63));
            int BO = ext6((((hi >> 16) & 1) << 5) | (((hi >> 11) & 3) << 3) | ((hi >> 7) & 7));
            int RH = ext6((((hi >> 2) & 31) << 1) | (hi & 1));
            int GH = ext7((lo >> 25) & 127);
            int BH = ext6((lo >> 19) & 63);
            int RV = ext6((lo >> 13) & 63);
            int GV = ext7((lo >> 6) & 127);
            int BV = ext6(lo & 63);
            for (int y = 0; y < 4; y++) {
                for (int x = 0; x < 4; x++) {
                    uint8_t *p = out[y * 4 + x];
                    p[0] = clamp8((x * (RH - RO) + y * (RV - RO) + 4 * RO + 2) >> 2);
                    p[1] = clamp8((x * (GH - GO) + y * (GV - GO) + 4 * GO + 2) >> 2);
                    p[2] = clamp8((x * (BH - BO) + y * (BV - BO) + 4 * BO + 2) >> 2);
                    p[3] = 255;
                }
            }
            return;
        }
    }

    int br[2], bg[2], bb[2];
    if (diff || punchthrough) {
        br[0] = ext5(r1); bg[0] = ext5(g1); bb[0] = ext5(b1);
        br[1] = ext5(r2 & 31); bg[1] = ext5(g2 & 31); bb[1] = ext5(b2 & 31);
    } else {
        br[0] = ext4((hi >> 28) & 15); br[1] = ext4((hi >> 24) & 15);
        bg[0] = ext4((hi >> 20) & 15); bg[1] = ext4((hi >> 16) & 15);
        bb[0] = ext4((hi >> 12) & 15); bb[1] = ext4((hi >> 8) & 15);
    }
    int cw[2] = { (int)((hi >> 5) & 7), (int)((hi >> 2) & 7) };
    static const int idx_map[4] = {0, 1, 2, 3};
    for (int i = 0; i < 16; i++) {
        int x = i >> 2, y = i & 3;
        int sub = flip ? (y >= 2 ? 1 : 0) : (x >= 2 ? 1 : 0);
        int msb = (lo >> (i + 16)) & 1;
        int lsb = (lo >> i) & 1;
        int pidx = (msb << 1) | lsb;
        uint8_t *p = out[y * 4 + x];
        if (punchthrough && !diff) {
            if (pidx == 2) {
                p[0] = p[1] = p[2] = p[3] = 0;
                continue;
            }
            int m = (pidx == 0) ? 0 : (pidx == 1 ? ETC_MOD[cw[sub]][1] : ETC_MOD[cw[sub]][3]);
            p[0] = clamp8(br[sub] + m);
            p[1] = clamp8(bg[sub] + m);
            p[2] = clamp8(bb[sub] + m);
            p[3] = 255;
        } else {
            int m = ETC_MOD[cw[sub]][idx_map[pidx]];
            p[0] = clamp8(br[sub] + m);
            p[1] = clamp8(bg[sub] + m);
            p[2] = clamp8(bb[sub] + m);
            p[3] = 255;
        }
    }
}

static void decode_eac_alpha_block(const uint8_t *b, uint8_t out_a[16]) {
    int base = b[0];
    int mult = (b[1] >> 4) & 15;
    int tbl = b[1] & 15;
    uint64_t bits = 0;
    for (int i = 0; i < 6; i++) bits = (bits << 8) | b[2 + i];
    for (int i = 0; i < 16; i++) {
        int x = i >> 2, y = i & 3;
        int code = (int)((bits >> (45 - i * 3)) & 7);
        int mod = EAC_MOD[tbl][code];
        int val = base + mod * (mult == 0 ? 1 : mult);
        out_a[y * 4 + x] = clamp8(val);
    }
}

void dec_etc1(const uint8_t *src, int w, int h, uint8_t *dst) {
    int bx_cnt = (w + 3) / 4, by_cnt = (h + 3) / 4;
    uint8_t blk[16][4];
    for (int by = 0; by < by_cnt; by++) {
        for (int bx = 0; bx < bx_cnt; bx++) {
            decode_etc_color_block(src + (by * bx_cnt + bx) * 8, blk, 0, 0);
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py; if (y >= h) continue;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px; if (x >= w) continue;
                    memcpy(dst + (y * w + x) * 4, blk[py * 4 + px], 4);
                }
            }
        }
    }
}

void dec_etc2(const uint8_t *src, int w, int h, uint8_t *dst) {
    int bx_cnt = (w + 3) / 4, by_cnt = (h + 3) / 4;
    uint8_t blk[16][4];
    for (int by = 0; by < by_cnt; by++) {
        for (int bx = 0; bx < bx_cnt; bx++) {
            decode_etc_color_block(src + (by * bx_cnt + bx) * 8, blk, 1, 0);
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py; if (y >= h) continue;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px; if (x >= w) continue;
                    memcpy(dst + (y * w + x) * 4, blk[py * 4 + px], 4);
                }
            }
        }
    }
}

void dec_etc2a1(const uint8_t *src, int w, int h, uint8_t *dst) {
    int bx_cnt = (w + 3) / 4, by_cnt = (h + 3) / 4;
    uint8_t blk[16][4];
    for (int by = 0; by < by_cnt; by++) {
        for (int bx = 0; bx < bx_cnt; bx++) {
            decode_etc_color_block(src + (by * bx_cnt + bx) * 8, blk, 1, 1);
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py; if (y >= h) continue;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px; if (x >= w) continue;
                    memcpy(dst + (y * w + x) * 4, blk[py * 4 + px], 4);
                }
            }
        }
    }
}

void dec_etc2a8(const uint8_t *src, int w, int h, uint8_t *dst) {
    int bx_cnt = (w + 3) / 4, by_cnt = (h + 3) / 4;
    uint8_t blk[16][4];
    uint8_t alpha[16];
    for (int by = 0; by < by_cnt; by++) {
        for (int bx = 0; bx < bx_cnt; bx++) {
            const uint8_t *p = src + (by * bx_cnt + bx) * 16;
            decode_eac_alpha_block(p, alpha);
            decode_etc_color_block(p + 8, blk, 1, 0);
            for (int py = 0; py < 4; py++) {
                int y = by * 4 + py; if (y >= h) continue;
                for (int px = 0; px < 4; px++) {
                    int x = bx * 4 + px; if (x >= w) continue;
                    int idx = py * 4 + px;
                    uint8_t *d = dst + (y * w + x) * 4;
                    d[0] = blk[idx][0];
                    d[1] = blk[idx][1];
                    d[2] = blk[idx][2];
                    d[3] = alpha[idx];
                }
            }
        }
    }
}
