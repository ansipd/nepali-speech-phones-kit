// nspc/core/_pure_neural_kernel.c
// =====================================================================
// Zero-dependency C11 SIMD inference kernel for the NSPC Pure Neural
// End-to-End Devanagari Conformer G2P (`NSPC_PN1`).
//
// Build:
//   gcc -O3 -march=native -ffast-math -shared -fPIC \
//       nspc/core/_pure_neural_kernel.c -lm -o nspc/core/_pure_neural_kernel.so
// =====================================================================

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LN_EPS 1e-5f
#define C_SW 3
#define C_VA 2
#define C_NAS 2
#define C_ALT 5

typedef struct {
    float *ln1_g, *ln1_b;
    float *wq, *bq, *wk, *bk, *wv, *bv, *wo, *bo;
    float *rel_bias;
    float *ln2_g, *ln2_b;
    float *w_dw, *b_dw, *w_pw, *b_pw;
    float *ln3_g, *ln3_b;
    float *w1, *b1, *w2, *b2;
} PnBlock;

typedef struct {
    int version, vocab, max_pos, f_in, D, H, DH, DFF, n_layers, k_conv, pad_conv, max_rel, rel_buckets;
    int bi_buckets, tri_buckets;
    int is_int8;
    float *buf;
    size_t total_params;

    float *e_char, *e_bi_l, *e_bi_r, *e_tri, *e_pos_s, *e_pos_e;
    float *w_feat, *b_feat;
    float *w_stem, *b_stem;
    float *ln0_g, *ln0_b;
    PnBlock *blk;
    float *lnf_g, *lnf_b;
    float *w_sw, *b_sw;
    float *w_va, *b_va;
    float *w_nas, *b_nas;
    float *w_alt, *b_alt;
} PnNet;

static inline int hash_bi_c(int a, int b, int buckets) {
    uint32_t h = (uint32_t)(a * 131 + b) * 2654435761u;
    return (int)((h >> 22) & (uint32_t)(buckets - 1));
}
static inline int hash_tri_c(int a, int b, int c, int buckets) {
    uint32_t h = (uint32_t)((a * 131 + b) * 131 + c) * 2654435761u;
    return (int)((h >> 21) & (uint32_t)(buckets - 1));
}

static inline float gelu_f(float x) {
    const float c = 0.7978845608f;
    float u = c * (x + 0.044715f * x * x * x);
    return 0.5f * x * (1.0f + tanhf(u));
}

static inline int rel_bucket(int i, int j, int max_rel) {
    int d = j - i;
    if (d < -max_rel) d = -max_rel;
    if (d > max_rel) d = max_rel;
    return d + max_rel;
}

static void ln_fwd(const float *X, const float *g, const float *b, float *Y, int L, int D) {
    float invD = 1.0f / (float)D;
    for (int t = 0; t < L; ++t) {
        const float *x = X + t * D;
        float mu = 0.0f;
        for (int c = 0; c < D; ++c) mu += x[c];
        mu *= invD;
        float var = 0.0f;
        for (int c = 0; c < D; ++c) {
            float d = x[c] - mu;
            var += d * d;
        }
        float is = 1.0f / sqrtf(var * invD + LN_EPS);
        float *y = Y + t * D;
        for (int c = 0; c < D; ++c) y[c] = (x[c] - mu) * is * g[c] + b[c];
    }
}

static void lin_fwd(const float *X, const float *W, const float *b, float *Y,
                    int L, int in_d, int out_d) {
    for (int t = 0; t < L; ++t) {
        const float *x = X + t * in_d;
        float *y = Y + t * out_d;
        for (int o = 0; o < out_d; ++o) y[o] = b[o];
        for (int i = 0; i < in_d; ++i) {
            float xi = x[i];
            const float *wi = W + i * out_d;
            for (int o = 0; o < out_d; ++o) y[o] += xi * wi[o];
        }
    }
}

void *nspc_pn_load(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    char magic[8];
    if (fread(magic, 1, 8, f) != 8) { fclose(f); return NULL; }
    int is_v2 = 0;
    if (memcmp(magic, "NSPC_PN2", 8) == 0) is_v2 = 1;
    else if (memcmp(magic, "NSPC_PN1", 8) != 0) { fclose(f); return NULL; }

    uint32_t hdr[14] = {0};
    size_t hdr_n = is_v2 ? 14 : 12;
    if (fread(hdr, sizeof(uint32_t), hdr_n, f) != hdr_n) {
        fclose(f);
        return NULL;
    }
    PnNet *net = (PnNet *)calloc(1, sizeof(PnNet));
    if (!net) { fclose(f); return NULL; }
    net->version     = (int)hdr[0];
    net->vocab       = (int)hdr[1];
    net->max_pos     = (int)hdr[2];
    net->f_in        = (int)hdr[3];
    net->D           = (int)hdr[4];
    net->H           = (int)hdr[5];
    net->DH          = net->D / net->H;
    net->DFF         = (int)hdr[6];
    net->n_layers    = (int)hdr[7];
    net->k_conv      = (int)hdr[8];
    net->pad_conv    = net->k_conv / 2;
    net->max_rel     = (int)hdr[9];
    net->rel_buckets = 2 * net->max_rel + 1;
    net->is_int8     = (int)hdr[10];
    uint32_t n_tensors = hdr[11];
    net->bi_buckets  = is_v2 ? (int)hdr[12] : 0;
    net->tri_buckets = is_v2 ? (int)hdr[13] : 0;

    // First pass: sum tensor sizes (store temporary pointers)
    long data_start = ftell(f);
    size_t total = 0;
    for (uint32_t i = 0; i < n_tensors; ++i) {
        uint8_t is_q = 0;
        uint32_t sz = 0;
        if (fread(&is_q, 1, 1, f) != 1 || fread(&sz, 4, 1, f) != 1) {
            fclose(f); free(net); return NULL;
        }
        total += sz;
        if (is_q) fseek(f, 4 + (long)sz, SEEK_CUR);
        else fseek(f, (long)(sz * sizeof(float)), SEEK_CUR);
    }

    net->total_params = total;
    net->buf = (float *)malloc(total * sizeof(float));
    net->blk = (PnBlock *)calloc((size_t)net->n_layers, sizeof(PnBlock));
    if (!net->buf || !net->blk) {
        fclose(f); free(net->buf); free(net->blk); free(net); return NULL;
    }

    fseek(f, data_start, SEEK_SET);
    float **ptrs = (float **)malloc(n_tensors * sizeof(float *));
    size_t off = 0;
    for (uint32_t i = 0; i < n_tensors; ++i) {
        uint8_t is_q = 0;
        uint32_t sz = 0;
        if (fread(&is_q, 1, 1, f) != 1 || fread(&sz, 4, 1, f) != 1) {
            fclose(f); free(ptrs); free(net->buf); free(net->blk); free(net); return NULL;
        }
        float *dst = net->buf + off;
        ptrs[i] = dst;
        if (is_q) {
            float scale = 1.0f;
            if (fread(&scale, 4, 1, f) != 1) {
                fclose(f); free(ptrs); free(net->buf); free(net->blk); free(net); return NULL;
            }
            int8_t *q = (int8_t *)malloc(sz);
            if (!q || fread(q, 1, sz, f) != sz) {
                free(q); fclose(f); free(ptrs); free(net->buf); free(net->blk); free(net); return NULL;
            }
            for (uint32_t k = 0; k < sz; ++k) dst[k] = (float)q[k] * scale;
            free(q);
        } else {
            if (fread(dst, sizeof(float), sz, f) != sz) {
                fclose(f); free(ptrs); free(net->buf); free(net->blk); free(net); return NULL;
            }
        }
        off += sz;
    }
    fclose(f);

    uint32_t ti = 0;
    net->e_char  = ptrs[ti++];
    if (net->bi_buckets > 0) {
        net->e_bi_l = ptrs[ti++];
        net->e_bi_r = ptrs[ti++];
        net->e_tri  = ptrs[ti++];
    }
    net->e_pos_s = ptrs[ti++];
    net->e_pos_e = ptrs[ti++];
    net->w_feat  = ptrs[ti++];
    net->b_feat  = ptrs[ti++];
    net->w_stem  = ptrs[ti++];
    net->b_stem  = ptrs[ti++];
    net->ln0_g   = ptrs[ti++];
    net->ln0_b   = ptrs[ti++];
    for (int l = 0; l < net->n_layers; ++l) {
        PnBlock *b = &net->blk[l];
        b->ln1_g    = ptrs[ti++];
        b->ln1_b    = ptrs[ti++];
        b->wq       = ptrs[ti++];
        b->bq       = ptrs[ti++];
        b->wk       = ptrs[ti++];
        b->bk       = ptrs[ti++];
        b->wv       = ptrs[ti++];
        b->bv       = ptrs[ti++];
        b->wo       = ptrs[ti++];
        b->bo       = ptrs[ti++];
        b->rel_bias = ptrs[ti++];
        b->ln2_g    = ptrs[ti++];
        b->ln2_b    = ptrs[ti++];
        b->w_dw     = ptrs[ti++];
        b->b_dw     = ptrs[ti++];
        b->w_pw     = ptrs[ti++];
        b->b_pw     = ptrs[ti++];
        b->ln3_g    = ptrs[ti++];
        b->ln3_b    = ptrs[ti++];
        b->w1       = ptrs[ti++];
        b->b1       = ptrs[ti++];
        b->w2       = ptrs[ti++];
        b->b2       = ptrs[ti++];
    }
    net->lnf_g = ptrs[ti++];
    net->lnf_b = ptrs[ti++];
    net->w_sw  = ptrs[ti++];
    net->b_sw  = ptrs[ti++];
    net->w_va  = ptrs[ti++];
    net->b_va  = ptrs[ti++];
    net->w_nas = ptrs[ti++];
    net->b_nas = ptrs[ti++];
    net->w_alt = ptrs[ti++];
    net->b_alt = ptrs[ti++];
    free(ptrs);
    return (void *)net;
}

void nspc_pn_free(void *handle) {
    if (!handle) return;
    PnNet *net = (PnNet *)handle;
    free(net->buf);
    free(net->blk);
    free(net);
}

int nspc_pn_forward(void *handle, int L, const int32_t *char_ids, const float *feats,
                    float *out_sw, float *out_va, float *out_nas, float *out_alt) {
    if (!handle || L <= 0 || L > 64) return -1;
    PnNet *net = (PnNet *)handle;
    const int D = net->D;
    const int H = net->H;
    const int DH = net->DH;
    const int DFF = net->DFF;
    const int K = net->k_conv;
    const int PAD = net->pad_conv;
    const float inv_sqrt_dh = 1.0f / sqrtf((float)DH);

    // Stack-friendly contiguous scratch allocation
    size_t need = (size_t)(L * D * 8 + L * DFF + L * L);
    float *ws = (float *)malloc(need * sizeof(float));
    if (!ws) return -2;

    float *x_cur = ws;
    float *x_tmp = x_cur + L * D;
    float *ln_y  = x_tmp + L * D;
    float *Q     = ln_y  + L * D;
    float *Kmat  = Q     + L * D;
    float *Vmat  = Kmat  + L * D;
    float *ctx   = Vmat  + L * D;
    float *extra = ctx   + L * D;
    float *ffn_h = extra + L * D;
    float *att   = ffn_h + L * DFF;

    // 1. Embeddings + pure feature projection
    lin_fwd(feats, net->w_feat, net->b_feat, x_cur, L, net->f_in, D);
    for (int t = 0; t < L; ++t) {
        int cid = char_ids[t];
        if (cid < 0 || cid >= net->vocab) cid = 1;
        int ps = (t < net->max_pos) ? t : (net->max_pos - 1);
        int pe = (L - 1 - t < net->max_pos) ? (L - 1 - t) : (net->max_pos - 1);
        const float *ec = net->e_char + cid * D;
        const float *es = net->e_pos_s + ps * D;
        const float *ee = net->e_pos_e + pe * D;
        float *x = x_cur + t * D;
        if (net->bi_buckets > 0) {
            int c_prev = (t > 0) ? char_ids[t - 1] : 0;
            if (c_prev < 0 || c_prev >= net->vocab) c_prev = 1;
            int c_next = (t + 1 < L) ? char_ids[t + 1] : 0;
            if (c_next < 0 || c_next >= net->vocab) c_next = 1;
            int bl = hash_bi_c(c_prev, cid, net->bi_buckets);
            int br = hash_bi_c(cid, c_next, net->bi_buckets);
            int tr = hash_tri_c(c_prev, cid, c_next, net->tri_buckets);
            const float *ebl = net->e_bi_l + bl * D;
            const float *ebr = net->e_bi_r + br * D;
            const float *etr = net->e_tri  + tr * D;
            for (int c = 0; c < D; ++c) x[c] += ec[c] + 0.5f * (ebl[c] + ebr[c] + etr[c]) + es[c] + ee[c];
        } else {
            for (int c = 0; c < D; ++c) x[c] += ec[c] + es[c] + ee[c];
        }
    }

    // 2. Stem Conv1D + GELU + Residual + LN0
    for (int t = 0; t < L; ++t) {
        float *y = x_tmp + t * D;
        for (int o = 0; o < D; ++o) y[o] = net->b_stem[o];
        for (int k = 0; k < K; ++k) {
            int ti = t + k - PAD;
            if (ti < 0 || ti >= L) continue;
            const float *x = x_cur + ti * D;
            const float *wk = net->w_stem + k * D * D;
            for (int i = 0; i < D; ++i) {
                float xi = x[i];
                const float *wki = wk + i * D;
                for (int o = 0; o < D; ++o) y[o] += xi * wki[o];
            }
        }
        const float *xe = x_cur + t * D;
        for (int o = 0; o < D; ++o) y[o] = xe[o] + gelu_f(y[o]);
    }
    ln_fwd(x_tmp, net->ln0_g, net->ln0_b, x_cur, L, D);

    // 3. Conformer blocks
    for (int l = 0; l < net->n_layers; ++l) {
        const PnBlock *b = &net->blk[l];

        // 3a. MHA + Relative Position Bias
        ln_fwd(x_cur, b->ln1_g, b->ln1_b, ln_y, L, D);
        lin_fwd(ln_y, b->wq, b->bq, Q, L, D, D);
        lin_fwd(ln_y, b->wk, b->bk, Kmat, L, D, D);
        lin_fwd(ln_y, b->wv, b->bv, Vmat, L, D, D);

        for (int h = 0; h < H; ++h) {
            int hoff = h * DH;
            const float *rbh = b->rel_bias + h * net->rel_buckets;
            for (int i = 0; i < L; ++i) {
                const float *qi = Q + i * D + hoff;
                float mx = -1e30f;
                for (int j = 0; j < L; ++j) {
                    const float *kj = Kmat + j * D + hoff;
                    float s = 0.0f;
                    for (int d = 0; d < DH; ++d) s += qi[d] * kj[d];
                    s = s * inv_sqrt_dh + rbh[rel_bucket(i, j, net->max_rel)];
                    att[j] = s;
                    if (s > mx) mx = s;
                }
                float esum = 0.0f;
                for (int j = 0; j < L; ++j) {
                    att[j] = expf(att[j] - mx);
                    esum += att[j];
                }
                float inv_e = 1.0f / esum;
                for (int j = 0; j < L; ++j) att[j] *= inv_e;
                float *ci = ctx + i * D + hoff;
                for (int d = 0; d < DH; ++d) ci[d] = 0.0f;
                for (int j = 0; j < L; ++j) {
                    float w = att[j];
                    const float *vj = Vmat + j * D + hoff;
                    for (int d = 0; d < DH; ++d) ci[d] += w * vj[d];
                }
            }
        }
        lin_fwd(ctx, b->wo, b->bo, extra, L, D, D);
        for (int i = 0; i < L * D; ++i) x_cur[i] += extra[i];

        // 3b. Depthwise Conv + GELU + Pointwise
        ln_fwd(x_cur, b->ln2_g, b->ln2_b, ln_y, L, D);
        for (int t = 0; t < L; ++t) {
            float *dp = x_tmp + t * D;
            for (int c = 0; c < D; ++c) dp[c] = b->b_dw[c];
            for (int k = 0; k < K; ++k) {
                int ti = t + k - PAD;
                if (ti < 0 || ti >= L) continue;
                const float *xi = ln_y + ti * D;
                const float *wk = b->w_dw + k * D;
                for (int c = 0; c < D; ++c) dp[c] += xi[c] * wk[c];
            }
            for (int c = 0; c < D; ++c) dp[c] = gelu_f(dp[c]);
        }
        lin_fwd(x_tmp, b->w_pw, b->b_pw, extra, L, D, D);
        for (int i = 0; i < L * D; ++i) x_cur[i] += extra[i];

        // 3c. FFN
        ln_fwd(x_cur, b->ln3_g, b->ln3_b, ln_y, L, D);
        lin_fwd(ln_y, b->w1, b->b1, ffn_h, L, D, DFF);
        for (int i = 0; i < L * DFF; ++i) ffn_h[i] = gelu_f(ffn_h[i]);
        lin_fwd(ffn_h, b->w2, b->b2, extra, L, DFF, D);
        for (int i = 0; i < L * D; ++i) x_cur[i] += extra[i];
    }

    // 4. Final LN + 4 Heads
    ln_fwd(x_cur, net->lnf_g, net->lnf_b, ln_y, L, D);
    lin_fwd(ln_y, net->w_sw,  net->b_sw,  out_sw,  L, D, C_SW);
    lin_fwd(ln_y, net->w_va,  net->b_va,  out_va,  L, D, C_VA);
    lin_fwd(ln_y, net->w_nas, net->b_nas, out_nas, L, D, C_NAS);
    lin_fwd(ln_y, net->w_alt, net->b_alt, out_alt, L, D, C_ALT);

    free(ws);
    return 0;
}
