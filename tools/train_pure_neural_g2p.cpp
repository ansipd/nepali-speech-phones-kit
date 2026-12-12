// tools/train_pure_neural_g2p.cpp
// =====================================================================
// Blazing-fast C++17 + OpenMP + SIMD trainer for the NSPC Pure Neural
// End-to-End Devanagari Conformer G2P (`NSPC_PN1`).
//
// ZERO phonological rules, ZERO rule priors, ZERO lexicon lookups!
//
// Architecture (`NSPC_PN1`):
//   - Char embedding (80 x D) + Dual Pos Embeddings (start & end, 48 x D)
//     + Pure Unicode orthographic feature projection (20 -> D)
//   - Stem Conv1D (k=K_CONV, D -> D) + GELU + Residual + LayerNorm
//   - N_LAYERS Conformer Blocks:
//       * Pre-LN Multi-Head Self-Attention with Learned Relative Position Bias
//         (offsets -8..+8 per head) + Residual + Dropout
//       * Pre-LN Depthwise Conv1D (k=K_CONV) + GELU + Pointwise (D->D) + Residual + Dropout
//       * Pre-LN FFN (D -> DFF -> D, GELU) + Residual + Dropout
//   - Final LayerNorm + 4 Multi-Class Pure Neural Phonetic Heads:
//       * schwa (3 classes: drop / 'a' / 'a~')
//       * va    (2 classes: 'b' / 'w')
//       * nasal (2 classes: oral / nasal '~')
//       * alt   (5 classes: context-dependent क्ष/ं/य/ए/ओ/ग/ण/ः)
//
// Build:
//   g++ -O3 -march=native -fopenmp -std=c++17 tools/train_pure_neural_g2p.cpp -o /tmp/train_pure_neural
// =====================================================================

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <string>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

#ifndef D_MODEL
#define D_MODEL 96
#endif
#ifndef H_HEADS
#define H_HEADS 4
#endif
#ifndef DFF_M
#define DFF_M 192
#endif
#ifndef N_LAYERS_M
#define N_LAYERS_M 4
#endif
#ifndef K_CONV_M
#define K_CONV_M 5
#endif
#ifndef F_IN_M
#define F_IN_M 32
#endif

constexpr int D = D_MODEL;
constexpr int H = H_HEADS;
constexpr int DH = D / H;
constexpr int DFF = DFF_M;
constexpr int N_LAYERS = N_LAYERS_M;
constexpr int K_CONV = K_CONV_M;
constexpr int PAD_CONV = K_CONV / 2;
constexpr int VOCAB = 80;
constexpr int BI_BUCKETS = 1024;
constexpr int TRI_BUCKETS = 2048;
constexpr int MAX_POS = 48;
constexpr int F_IN = F_IN_M;
constexpr int MAX_REL = 8;
constexpr int REL_BUCKETS = 2 * MAX_REL + 1;  // 17 (-8..+8)
constexpr int C_SW = 3;
constexpr int C_VA = 2;
constexpr int C_NAS = 2;
constexpr int C_ALT = 5;
constexpr float LN_EPS = 1e-5f;

static inline int hash_bi(int a, int b) {
    uint32_t h = static_cast<uint32_t>(a * 131 + b) * 2654435761u;
    return static_cast<int>((h >> 22) & (BI_BUCKETS - 1));
}
static inline int hash_tri(int a, int b, int c) {
    uint32_t h = static_cast<uint32_t>((a * 131 + b) * 131 + c) * 2654435761u;
    return static_cast<int>((h >> 21) & (TRI_BUCKETS - 1));
}

struct Sample {
    int L;
    float weight;
    std::vector<uint8_t> char_ids;
    std::vector<int8_t> sw_tgt;
    std::vector<int8_t> va_tgt;
    std::vector<int8_t> nas_tgt;
    std::vector<int8_t> alt_tgt;
    std::vector<float> feats;  // L * F_IN
};

static std::vector<Sample> load_dataset(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        std::cerr << "ERROR: cannot open " << path << "\n";
        std::exit(1);
    }
    char magic[10];
    f.read(magic, 10);
    if (std::memcmp(magic, "NSPC_PNDS1", 10) != 0) {
        std::cerr << "ERROR: bad magic in " << path << "\n";
        std::exit(1);
    }
    uint32_t n_rec = 0, n_feat = 0;
    f.read(reinterpret_cast<char*>(&n_rec), 4);
    f.read(reinterpret_cast<char*>(&n_feat), 4);
    if (n_feat != F_IN) {
        std::cerr << "ERROR: expected F_IN=" << F_IN << ", got " << n_feat << "\n";
        std::exit(1);
    }
    std::vector<Sample> out(n_rec);
    for (uint32_t i = 0; i < n_rec; ++i) {
        uint32_t L = 0;
        float w = 1.0f;
        f.read(reinterpret_cast<char*>(&L), 4);
        f.read(reinterpret_cast<char*>(&w), 4);
        out[i].L = static_cast<int>(L);
        out[i].weight = w;
        out[i].char_ids.resize(L);
        out[i].sw_tgt.resize(L);
        out[i].va_tgt.resize(L);
        out[i].nas_tgt.resize(L);
        out[i].alt_tgt.resize(L);
        out[i].feats.resize(L * F_IN);
        f.read(reinterpret_cast<char*>(out[i].char_ids.data()), L);
        f.read(reinterpret_cast<char*>(out[i].sw_tgt.data()), L);
        f.read(reinterpret_cast<char*>(out[i].va_tgt.data()), L);
        f.read(reinterpret_cast<char*>(out[i].nas_tgt.data()), L);
        f.read(reinterpret_cast<char*>(out[i].alt_tgt.data()), L);
        f.read(reinterpret_cast<char*>(out[i].feats.data()), L * F_IN * sizeof(float));
    }
    return out;
}

struct TensorRef {
    std::string name;
    size_t offset;
    size_t size;
    bool quantize;
};

struct BlockOffsets {
    size_t ln1_g, ln1_b;
    size_t wq, bq, wk, bk, wv, bv, wo, bo;
    size_t rel_bias;  // H * REL_BUCKETS
    size_t ln2_g, ln2_b;
    size_t w_dw, b_dw, w_pw, b_pw;
    size_t ln3_g, ln3_b;
    size_t w1, b1, w2, b2;
};

struct ModelLayout {
    size_t total_params = 0;
    std::vector<TensorRef> tensors;

    size_t e_char, e_bi_l, e_bi_r, e_tri, e_pos_s, e_pos_e;
    size_t w_feat, b_feat;
    size_t w_stem, b_stem;
    size_t ln0_g, ln0_b;
    BlockOffsets blk[N_LAYERS];
    size_t lnf_g, lnf_b;
    size_t w_sw, b_sw;
    size_t w_va, b_va;
    size_t w_nas, b_nas;
    size_t w_alt, b_alt;

    size_t add(const std::string& name, size_t sz, bool quant) {
        size_t off = total_params;
        tensors.push_back({name, off, sz, quant});
        total_params += sz;
        return off;
    }

    ModelLayout() {
        e_char  = add("e_char",  VOCAB * D, true);
        e_bi_l  = add("e_bi_l",  BI_BUCKETS * D, true);
        e_bi_r  = add("e_bi_r",  BI_BUCKETS * D, true);
        e_tri   = add("e_tri",   TRI_BUCKETS * D, true);
        e_pos_s = add("e_pos_s", MAX_POS * D, true);
        e_pos_e = add("e_pos_e", MAX_POS * D, true);
        w_feat  = add("w_feat",  F_IN * D, true);
        b_feat  = add("b_feat",  D, false);
        w_stem  = add("w_stem",  K_CONV * D * D, true);
        b_stem  = add("b_stem",  D, false);
        ln0_g   = add("ln0_g",   D, false);
        ln0_b   = add("ln0_b",   D, false);
        for (int l = 0; l < N_LAYERS; ++l) {
            std::string p = "L" + std::to_string(l) + "_";
            blk[l].ln1_g    = add(p + "ln1_g", D, false);
            blk[l].ln1_b    = add(p + "ln1_b", D, false);
            blk[l].wq       = add(p + "wq",    D * D, true);
            blk[l].bq       = add(p + "bq",    D, false);
            blk[l].wk       = add(p + "wk",    D * D, true);
            blk[l].bk       = add(p + "bk",    D, false);
            blk[l].wv       = add(p + "wv",    D * D, true);
            blk[l].bv       = add(p + "bv",    D, false);
            blk[l].wo       = add(p + "wo",    D * D, true);
            blk[l].bo       = add(p + "bo",    D, false);
            blk[l].rel_bias = add(p + "rel_b", H * REL_BUCKETS, false);

            blk[l].ln2_g = add(p + "ln2_g", D, false);
            blk[l].ln2_b = add(p + "ln2_b", D, false);
            blk[l].w_dw  = add(p + "w_dw",  K_CONV * D, true);
            blk[l].b_dw  = add(p + "b_dw",  D, false);
            blk[l].w_pw  = add(p + "w_pw",  D * D, true);
            blk[l].b_pw  = add(p + "b_pw",  D, false);

            blk[l].ln3_g = add(p + "ln3_g", D, false);
            blk[l].ln3_b = add(p + "ln3_b", D, false);
            blk[l].w1    = add(p + "w1",    D * DFF, true);
            blk[l].b1    = add(p + "b1",    DFF, false);
            blk[l].w2    = add(p + "w2",    DFF * D, true);
            blk[l].b2    = add(p + "b2",    D, false);
        }
        lnf_g = add("lnf_g", D, false);
        lnf_b = add("lnf_b", D, false);
        w_sw  = add("w_sw",  D * C_SW,  false);
        b_sw  = add("b_sw",  C_SW,      false);
        w_va  = add("w_va",  D * C_VA,  false);
        b_va  = add("b_va",  C_VA,      false);
        w_nas = add("w_nas", D * C_NAS, false);
        b_nas = add("b_nas", C_NAS,     false);
        w_alt = add("w_alt", D * C_ALT, false);
        b_alt = add("b_alt", C_ALT,     false);
    }
};

static inline float gelu_fwd(float x) {
    constexpr float c = 0.7978845608f;
    float u = c * (x + 0.044715f * x * x * x);
    return 0.5f * x * (1.0f + std::tanh(u));
}

static inline float gelu_bwd(float x) {
    constexpr float c = 0.7978845608f;
    float x2 = x * x;
    float u = c * (x + 0.044715f * x2 * x);
    float t = std::tanh(u);
    float du = c * (1.0f + 3.0f * 0.044715f * x2);
    return 0.5f * (1.0f + t) + 0.5f * x * (1.0f - t * t) * du;
}

static inline int rel_bucket(int i, int j) {
    int d = j - i;
    if (d < -MAX_REL) d = -MAX_REL;
    if (d > MAX_REL) d = MAX_REL;
    return d + MAX_REL;
}

static void linear_fwd(const float* X, const float* W, const float* b, float* Y,
                       int L, int in_d, int out_d) {
    for (int t = 0; t < L; ++t) {
        const float* x = X + t * in_d;
        float* y = Y + t * out_d;
        for (int o = 0; o < out_d; ++o) y[o] = b[o];
        for (int i = 0; i < in_d; ++i) {
            float xi = x[i];
            const float* wi = W + i * out_d;
            for (int o = 0; o < out_d; ++o) y[o] += xi * wi[o];
        }
    }
}

static void linear_bwd(const float* X, const float* W, const float* dY,
                       float* dX, float* dW, float* db,
                       int L, int in_d, int out_d, bool accum_dx) {
    if (!accum_dx && dX) std::memset(dX, 0, sizeof(float) * L * in_d);
    for (int t = 0; t < L; ++t) {
        const float* x = X + t * in_d;
        const float* dy = dY + t * out_d;
        for (int o = 0; o < out_d; ++o) db[o] += dy[o];
        for (int i = 0; i < in_d; ++i) {
            float xi = x[i];
            const float* wi = W + i * out_d;
            float* dwi = dW + i * out_d;
            float acc = 0.0f;
            for (int o = 0; o < out_d; ++o) {
                float dyo = dy[o];
                dwi[o] += xi * dyo;
                acc += wi[o] * dyo;
            }
            if (dX) dX[t * in_d + i] += acc;
        }
    }
}

static void layernorm_fwd(const float* X, const float* g, const float* b,
                          float* Y, float* xhat, float* inv_std, int L) {
    constexpr float invD = 1.0f / D;
    for (int t = 0; t < L; ++t) {
        const float* x = X + t * D;
        float mu = 0.0f;
        for (int c = 0; c < D; ++c) mu += x[c];
        mu *= invD;
        float var = 0.0f;
        for (int c = 0; c < D; ++c) {
            float d = x[c] - mu;
            var += d * d;
        }
        var *= invD;
        float is = 1.0f / std::sqrt(var + LN_EPS);
        inv_std[t] = is;
        float* xh = xhat + t * D;
        float* y = Y + t * D;
        for (int c = 0; c < D; ++c) {
            float v = (x[c] - mu) * is;
            xh[c] = v;
            y[c] = v * g[c] + b[c];
        }
    }
}

static void layernorm_bwd(const float* xhat, const float* inv_std,
                          const float* g, const float* dY,
                          float* dX, float* dg, float* db, int L, bool accum_dx) {
    constexpr float invD = 1.0f / D;
    for (int t = 0; t < L; ++t) {
        const float* xh = xhat + t * D;
        const float* dy = dY + t * D;
        float is = inv_std[t];
        float sum1 = 0.0f, sum2 = 0.0f;
        for (int c = 0; c < D; ++c) {
            dg[c] += dy[c] * xh[c];
            db[c] += dy[c];
            float gy = g[c] * dy[c];
            sum1 += gy;
            sum2 += gy * xh[c];
        }
        float* dx = dX + t * D;
        for (int c = 0; c < D; ++c) {
            float gy = g[c] * dy[c];
            float val = is * (gy - invD * (sum1 + xh[c] * sum2));
            if (accum_dx) dx[c] += val;
            else dx[c] = val;
        }
    }
}

struct BlockCache {
    std::vector<float> x_in;
    std::vector<float> ln1_y, ln1_xh, ln1_is;
    std::vector<float> Q, K, V, probs, ctx, mha_out, mha_mask;
    std::vector<float> x_mid1;
    std::vector<float> ln2_y, ln2_xh, ln2_is;
    std::vector<float> dw_pre, dw_act, pw_out, conv_mask;
    std::vector<float> x_mid2;
    std::vector<float> ln3_y, ln3_xh, ln3_is;
    std::vector<float> f1_pre, f1_act, f2_out, ffn_mask;
};

struct ForwardCache {
    int L = 0;
    std::vector<float> x_emb;
    std::vector<float> stem_pre, stem_act, stem_res;
    std::vector<float> ln0_y, ln0_xh, ln0_is;
    BlockCache blk[N_LAYERS];
    std::vector<float> x_last;
    std::vector<float> lnf_y, lnf_xh, lnf_is;
    std::vector<float> logit_sw;   // L * C_SW
    std::vector<float> logit_va;   // L * C_VA
    std::vector<float> logit_nas;  // L * C_NAS
    std::vector<float> logit_alt;  // L * C_ALT
    std::vector<float> emb_mask;   // L * D
    // Reusable backward scratch buffers (zero heap allocs per sample!)
    std::vector<float> d_sw, d_va, d_nas, d_alt;
    std::vector<float> d_lnf_y, dx, tmp1, tmp2, dQ, dK, dV, dF1_act, dF1_pre, dprob, d_xemb;
    std::vector<uint8_t> aug_cids;

    void resize(int len) {
        if (len == L) return;
        L = len;
        x_emb.resize(L * D);
        emb_mask.resize(L * D);
        stem_pre.resize(L * D);
        stem_act.resize(L * D);
        stem_res.resize(L * D);
        ln0_y.resize(L * D);
        ln0_xh.resize(L * D);
        ln0_is.resize(L);
        for (int l = 0; l < N_LAYERS; ++l) {
            auto& b = blk[l];
            b.x_in.resize(L * D);
            b.ln1_y.resize(L * D); b.ln1_xh.resize(L * D); b.ln1_is.resize(L);
            b.Q.resize(L * D); b.K.resize(L * D); b.V.resize(L * D);
            b.probs.resize(H * L * L);
            b.ctx.resize(L * D); b.mha_out.resize(L * D); b.mha_mask.resize(L * D);
            b.x_mid1.resize(L * D);
            b.ln2_y.resize(L * D); b.ln2_xh.resize(L * D); b.ln2_is.resize(L);
            b.dw_pre.resize(L * D); b.dw_act.resize(L * D); b.pw_out.resize(L * D); b.conv_mask.resize(L * D);
            b.x_mid2.resize(L * D);
            b.ln3_y.resize(L * D); b.ln3_xh.resize(L * D); b.ln3_is.resize(L);
            b.f1_pre.resize(L * DFF); b.f1_act.resize(L * DFF); b.f2_out.resize(L * D); b.ffn_mask.resize(L * D);
        }
        x_last.resize(L * D);
        lnf_y.resize(L * D); lnf_xh.resize(L * D); lnf_is.resize(L);
        logit_sw.resize(L * C_SW);
        logit_va.resize(L * C_VA);
        logit_nas.resize(L * C_NAS);
        logit_alt.resize(L * C_ALT);
        d_sw.resize(L * C_SW); d_va.resize(L * C_VA); d_nas.resize(L * C_NAS); d_alt.resize(L * C_ALT);
        d_lnf_y.resize(L * D); dx.resize(L * D); tmp1.resize(L * D); tmp2.resize(L * D);
        dQ.resize(L * D); dK.resize(L * D); dV.resize(L * D);
        dF1_act.resize(L * DFF); dF1_pre.resize(L * DFF);
        dprob.resize(L); d_xemb.resize(L * D);
        aug_cids.resize(L);
    }
};

static void apply_dropout(float* buf, float* mask, int n, float drop_p, std::mt19937* rng) {
    if (drop_p <= 0.0f || !rng) {
        std::fill(mask, mask + n, 1.0f);
        return;
    }
    float keep_p = 1.0f - drop_p;
    float scale = 1.0f / keep_p;
    uint32_t thresh = static_cast<uint32_t>(keep_p * 4294967295.0);
    for (int i = 0; i < n; ++i) {
        float m = ((*rng)() < thresh) ? scale : 0.0f;
        mask[i] = m;
        buf[i] *= m;
    }
}

// On-the-fly phonetically-identical Devanagari orthographic augmentation
// (ि=62 <-> ी=63, ु=64 <-> ू=65, श=47 <-> स=49). Zero label change!
static inline uint8_t maybe_augment_cid(uint8_t cid, float aug_p, std::mt19937* rng) {
    if (aug_p <= 0.0f || !rng) return cid;
    uint32_t th = static_cast<uint32_t>(aug_p * 4294967295.0);
    if ((*rng)() >= th) return cid;
    if (cid == 62) return 63;
    if (cid == 63) return 62;
    if (cid == 64) return 65;
    if (cid == 65) return 64;
    if (cid == 47) return 49;
    if (cid == 49) return 47;
    return cid;
}

static void forward_sample(const ModelLayout& lay, const float* P, const Sample& smp,
                           float drop_p, float emb_drop_p, float aug_p, std::mt19937* rng, ForwardCache& C) {
    const int L = smp.L;
    C.resize(L);

    // 1. Embeddings (char + directional bigrams + centered trigram + dual pos) + pure features
    linear_fwd(smp.feats.data(), P + lay.w_feat, P + lay.b_feat, C.x_emb.data(), L, F_IN, D);
    for (int t = 0; t < L; ++t) {
        uint8_t cid = maybe_augment_cid(smp.char_ids[t], aug_p, rng);
        if (cid >= VOCAB) cid = 1;
        C.aug_cids[t] = cid;
    }
    for (int t = 0; t < L; ++t) {
        int c_prev = (t > 0) ? C.aug_cids[t - 1] : 0;
        int c_cur  = C.aug_cids[t];
        int c_next = (t + 1 < L) ? C.aug_cids[t + 1] : 0;
        int bl = hash_bi(c_prev, c_cur);
        int br = hash_bi(c_cur, c_next);
        int tr = hash_tri(c_prev, c_cur, c_next);
        int ps = std::min(t, MAX_POS - 1);
        int pe = std::min(L - 1 - t, MAX_POS - 1);
        const float* ec  = P + lay.e_char  + c_cur * D;
        const float* ebl = P + lay.e_bi_l  + bl * D;
        const float* ebr = P + lay.e_bi_r  + br * D;
        const float* etr = P + lay.e_tri   + tr * D;
        const float* es  = P + lay.e_pos_s + ps * D;
        const float* ee  = P + lay.e_pos_e + pe * D;
        float* x = C.x_emb.data() + t * D;
        for (int c = 0; c < D; ++c) x[c] += ec[c] + 0.5f * (ebl[c] + ebr[c] + etr[c]) + es[c] + ee[c];
    }
    apply_dropout(C.x_emb.data(), C.emb_mask.data(), L * D, emb_drop_p, rng);

    // 2. Stem Conv1D(K_CONV, D->D) + GELU + Residual + LN0
    const float* w_stem = P + lay.w_stem;
    const float* b_stem = P + lay.b_stem;
    for (int t = 0; t < L; ++t) {
        float* yp = C.stem_pre.data() + t * D;
        for (int o = 0; o < D; ++o) yp[o] = b_stem[o];
        for (int k = 0; k < K_CONV; ++k) {
            int ti = t + k - PAD_CONV;
            if (ti < 0 || ti >= L) continue;
            const float* x = C.x_emb.data() + ti * D;
            const float* wk = w_stem + k * D * D;
            for (int i = 0; i < D; ++i) {
                float xi = x[i];
                const float* wki = wk + i * D;
                for (int o = 0; o < D; ++o) yp[o] += xi * wki[o];
            }
        }
        float* ya = C.stem_act.data() + t * D;
        float* yr = C.stem_res.data() + t * D;
        const float* xe = C.x_emb.data() + t * D;
        for (int o = 0; o < D; ++o) {
            ya[o] = gelu_fwd(yp[o]);
            yr[o] = xe[o] + ya[o];
        }
    }
    layernorm_fwd(C.stem_res.data(), P + lay.ln0_g, P + lay.ln0_b,
                  C.ln0_y.data(), C.ln0_xh.data(), C.ln0_is.data(), L);

    // 3. Conformer Blocks
    const float* cur_x = C.ln0_y.data();
    const float inv_sqrt_dh = 1.0f / std::sqrt(static_cast<float>(DH));

    for (int l = 0; l < N_LAYERS; ++l) {
        const auto& bo = lay.blk[l];
        auto& bc = C.blk[l];
        std::memcpy(bc.x_in.data(), cur_x, sizeof(float) * L * D);

        // 3a. Pre-LN MHA with Relative Position Bias
        layernorm_fwd(bc.x_in.data(), P + bo.ln1_g, P + bo.ln1_b,
                      bc.ln1_y.data(), bc.ln1_xh.data(), bc.ln1_is.data(), L);
        linear_fwd(bc.ln1_y.data(), P + bo.wq, P + bo.bq, bc.Q.data(), L, D, D);
        linear_fwd(bc.ln1_y.data(), P + bo.wk, P + bo.bk, bc.K.data(), L, D, D);
        linear_fwd(bc.ln1_y.data(), P + bo.wv, P + bo.bv, bc.V.data(), L, D, D);

        const float* rb = P + bo.rel_bias;
        for (int h = 0; h < H; ++h) {
            int hoff = h * DH;
            float* ph = bc.probs.data() + h * L * L;
            const float* rbh = rb + h * REL_BUCKETS;
            for (int i = 0; i < L; ++i) {
                const float* qi = bc.Q.data() + i * D + hoff;
                float* row = ph + i * L;
                float mx = -1e30f;
                for (int j = 0; j < L; ++j) {
                    const float* kj = bc.K.data() + j * D + hoff;
                    float s = 0.0f;
                    for (int d = 0; d < DH; ++d) s += qi[d] * kj[d];
                    s = s * inv_sqrt_dh + rbh[rel_bucket(i, j)];
                    row[j] = s;
                    if (s > mx) mx = s;
                }
                float esum = 0.0f;
                for (int j = 0; j < L; ++j) {
                    row[j] = std::exp(row[j] - mx);
                    esum += row[j];
                }
                float inv_e = 1.0f / esum;
                for (int j = 0; j < L; ++j) row[j] *= inv_e;

                float* ci = bc.ctx.data() + i * D + hoff;
                for (int d = 0; d < DH; ++d) ci[d] = 0.0f;
                for (int j = 0; j < L; ++j) {
                    float w = row[j];
                    const float* vj = bc.V.data() + j * D + hoff;
                    for (int d = 0; d < DH; ++d) ci[d] += w * vj[d];
                }
            }
        }
        linear_fwd(bc.ctx.data(), P + bo.wo, P + bo.bo, bc.mha_out.data(), L, D, D);
        apply_dropout(bc.mha_out.data(), bc.mha_mask.data(), L * D, drop_p, rng);
        for (int i = 0; i < L * D; ++i) bc.x_mid1[i] = bc.x_in[i] + bc.mha_out[i];

        // 3b. Pre-LN Depthwise Conv + GELU + Pointwise
        layernorm_fwd(bc.x_mid1.data(), P + bo.ln2_g, P + bo.ln2_b,
                      bc.ln2_y.data(), bc.ln2_xh.data(), bc.ln2_is.data(), L);
        const float* w_dw = P + bo.w_dw;
        const float* b_dw = P + bo.b_dw;
        for (int t = 0; t < L; ++t) {
            float* dp = bc.dw_pre.data() + t * D;
            float* da = bc.dw_act.data() + t * D;
            for (int c = 0; c < D; ++c) dp[c] = b_dw[c];
            for (int k = 0; k < K_CONV; ++k) {
                int ti = t + k - PAD_CONV;
                if (ti < 0 || ti >= L) continue;
                const float* xi = bc.ln2_y.data() + ti * D;
                const float* wk = w_dw + k * D;
                for (int c = 0; c < D; ++c) dp[c] += xi[c] * wk[c];
            }
            for (int c = 0; c < D; ++c) da[c] = gelu_fwd(dp[c]);
        }
        linear_fwd(bc.dw_act.data(), P + bo.w_pw, P + bo.b_pw, bc.pw_out.data(), L, D, D);
        apply_dropout(bc.pw_out.data(), bc.conv_mask.data(), L * D, drop_p, rng);
        for (int i = 0; i < L * D; ++i) bc.x_mid2[i] = bc.x_mid1[i] + bc.pw_out[i];

        // 3c. Pre-LN FFN
        layernorm_fwd(bc.x_mid2.data(), P + bo.ln3_g, P + bo.ln3_b,
                      bc.ln3_y.data(), bc.ln3_xh.data(), bc.ln3_is.data(), L);
        linear_fwd(bc.ln3_y.data(), P + bo.w1, P + bo.b1, bc.f1_pre.data(), L, D, DFF);
        for (int i = 0; i < L * DFF; ++i) bc.f1_act[i] = gelu_fwd(bc.f1_pre[i]);
        linear_fwd(bc.f1_act.data(), P + bo.w2, P + bo.b2, bc.f2_out.data(), L, DFF, D);
        apply_dropout(bc.f2_out.data(), bc.ffn_mask.data(), L * D, drop_p, rng);
        float* next_x = (l + 1 < N_LAYERS) ? C.blk[l + 1].x_in.data() : C.x_last.data();
        for (int i = 0; i < L * D; ++i) next_x[i] = bc.x_mid2[i] + bc.f2_out[i];
        cur_x = next_x;
    }

    // 4. Final LayerNorm + 4 Multi-Class Pure Neural Heads
    layernorm_fwd(C.x_last.data(), P + lay.lnf_g, P + lay.lnf_b,
                  C.lnf_y.data(), C.lnf_xh.data(), C.lnf_is.data(), L);
    linear_fwd(C.lnf_y.data(), P + lay.w_sw,  P + lay.b_sw,  C.logit_sw.data(),  L, D, C_SW);
    linear_fwd(C.lnf_y.data(), P + lay.w_va,  P + lay.b_va,  C.logit_va.data(),  L, D, C_VA);
    linear_fwd(C.lnf_y.data(), P + lay.w_nas, P + lay.b_nas, C.logit_nas.data(), L, D, C_NAS);
    linear_fwd(C.lnf_y.data(), P + lay.w_alt, P + lay.b_alt, C.logit_alt.data(), L, D, C_ALT);
}

// Multi-class cross-entropy with label smoothing + optional focal modulation
static float softmax_ce_bwd(const float* logits, int nc, int target,
                            float label_smooth, float scale_w, float* dlogits) {
    float mx = logits[0];
    for (int c = 1; c < nc; ++c) if (logits[c] > mx) mx = logits[c];
    float probs[8];
    float sum = 0.0f;
    for (int c = 0; c < nc; ++c) {
        probs[c] = std::exp(logits[c] - mx);
        sum += probs[c];
    }
    float inv_s = 1.0f / sum;
    for (int c = 0; c < nc; ++c) probs[c] *= inv_s;

    float eps_other = label_smooth / static_cast<float>(nc);
    float loss = 0.0f;
    for (int c = 0; c < nc; ++c) {
        float tc = (c == target) ? (1.0f - label_smooth + eps_other) : eps_other;
        loss -= tc * std::log(std::max(probs[c], 1e-12f));
        dlogits[c] = (probs[c] - tc) * scale_w;
    }
    return loss * scale_w;
}

static float backward_sample(const ModelLayout& lay, const float* P, const Sample& smp,
                             float label_smooth, ForwardCache& C, float* G,
                             float w_head_sw = 1.0f, float w_head_va = 1.35f,
                             float w_head_nas = 1.15f, float w_head_alt = 1.40f) {
    const int L = smp.L;
    float total_loss = 0.0f;
    int n_active = 0;
    for (int t = 0; t < L; ++t) {
        if (smp.sw_tgt[t] >= 0) n_active++;
        if (smp.va_tgt[t] >= 0) n_active++;
        if (smp.nas_tgt[t] >= 0) n_active++;
        if (smp.alt_tgt[t] >= 0) n_active++;
    }
    if (n_active == 0) return 0.0f;
    float base_scale = smp.weight / static_cast<float>(n_active);

    auto& d_sw = C.d_sw; std::fill(d_sw.begin(), d_sw.end(), 0.0f);
    auto& d_va = C.d_va; std::fill(d_va.begin(), d_va.end(), 0.0f);
    auto& d_nas = C.d_nas; std::fill(d_nas.begin(), d_nas.end(), 0.0f);
    auto& d_alt = C.d_alt; std::fill(d_alt.begin(), d_alt.end(), 0.0f);

    for (int t = 0; t < L; ++t) {
        if (smp.sw_tgt[t] >= 0) {
            total_loss += softmax_ce_bwd(C.logit_sw.data() + t * C_SW, C_SW,
                                         smp.sw_tgt[t], label_smooth,
                                         base_scale * w_head_sw, d_sw.data() + t * C_SW);
        }
        if (smp.va_tgt[t] >= 0) {
            total_loss += softmax_ce_bwd(C.logit_va.data() + t * C_VA, C_VA,
                                         smp.va_tgt[t], label_smooth,
                                         base_scale * w_head_va, d_va.data() + t * C_VA);
        }
        if (smp.nas_tgt[t] >= 0) {
            total_loss += softmax_ce_bwd(C.logit_nas.data() + t * C_NAS, C_NAS,
                                         smp.nas_tgt[t], label_smooth,
                                         base_scale * w_head_nas, d_nas.data() + t * C_NAS);
        }
        if (smp.alt_tgt[t] >= 0) {
            total_loss += softmax_ce_bwd(C.logit_alt.data() + t * C_ALT, C_ALT,
                                         smp.alt_tgt[t], label_smooth,
                                         base_scale * w_head_alt, d_alt.data() + t * C_ALT);
        }
    }

    auto& d_lnf_y = C.d_lnf_y; std::fill(d_lnf_y.begin(), d_lnf_y.end(), 0.0f);
    linear_bwd(C.lnf_y.data(), P + lay.w_sw,  d_sw.data(),  d_lnf_y.data(), G + lay.w_sw,  G + lay.b_sw,  L, D, C_SW,  true);
    linear_bwd(C.lnf_y.data(), P + lay.w_va,  d_va.data(),  d_lnf_y.data(), G + lay.w_va,  G + lay.b_va,  L, D, C_VA,  true);
    linear_bwd(C.lnf_y.data(), P + lay.w_nas, d_nas.data(), d_lnf_y.data(), G + lay.w_nas, G + lay.b_nas, L, D, C_NAS, true);
    linear_bwd(C.lnf_y.data(), P + lay.w_alt, d_alt.data(), d_lnf_y.data(), G + lay.w_alt, G + lay.b_alt, L, D, C_ALT, true);

    auto& dx = C.dx;
    layernorm_bwd(C.lnf_xh.data(), C.lnf_is.data(), P + lay.lnf_g, d_lnf_y.data(),
                  dx.data(), G + lay.lnf_g, G + lay.lnf_b, L, false);

    auto& tmp1 = C.tmp1; auto& tmp2 = C.tmp2;
    auto& dQ = C.dQ; auto& dK = C.dK; auto& dV = C.dV;
    auto& dF1_act = C.dF1_act; auto& dF1_pre = C.dF1_pre;
    auto& dprob = C.dprob;
    const float inv_sqrt_dh = 1.0f / std::sqrt(static_cast<float>(DH));

    for (int l = N_LAYERS - 1; l >= 0; --l) {
        const auto& bo = lay.blk[l];
        const auto& bc = C.blk[l];

        for (int i = 0; i < L * D; ++i) tmp1[i] = dx[i] * bc.ffn_mask[i];
        linear_bwd(bc.f1_act.data(), P + bo.w2, tmp1.data(), dF1_act.data(), G + bo.w2, G + bo.b2, L, DFF, D, false);
        for (int i = 0; i < L * DFF; ++i) dF1_pre[i] = dF1_act[i] * gelu_bwd(bc.f1_pre[i]);
        linear_bwd(bc.ln3_y.data(), P + bo.w1, dF1_pre.data(), tmp2.data(), G + bo.w1, G + bo.b1, L, D, DFF, false);
        layernorm_bwd(bc.ln3_xh.data(), bc.ln3_is.data(), P + bo.ln3_g, tmp2.data(),
                      dx.data(), G + bo.ln3_g, G + bo.ln3_b, L, true);

        for (int i = 0; i < L * D; ++i) tmp1[i] = dx[i] * bc.conv_mask[i];
        linear_bwd(bc.dw_act.data(), P + bo.w_pw, tmp1.data(), tmp2.data(), G + bo.w_pw, G + bo.b_pw, L, D, D, false);
        for (int i = 0; i < L * D; ++i) tmp2[i] *= gelu_bwd(bc.dw_pre[i]);

        std::fill(tmp1.begin(), tmp1.end(), 0.0f);
        float* gw_dw = G + bo.w_dw;
        float* gb_dw = G + bo.b_dw;
        const float* pw_dw = P + bo.w_dw;
        for (int t = 0; t < L; ++t) {
            const float* dy = tmp2.data() + t * D;
            for (int c = 0; c < D; ++c) gb_dw[c] += dy[c];
            for (int k = 0; k < K_CONV; ++k) {
                int ti = t + k - PAD_CONV;
                if (ti < 0 || ti >= L) continue;
                const float* xi = bc.ln2_y.data() + ti * D;
                float* dxi = tmp1.data() + ti * D;
                float* gwk = gw_dw + k * D;
                const float* pwk = pw_dw + k * D;
                for (int c = 0; c < D; ++c) {
                    gwk[c] += xi[c] * dy[c];
                    dxi[c] += pwk[c] * dy[c];
                }
            }
        }
        layernorm_bwd(bc.ln2_xh.data(), bc.ln2_is.data(), P + bo.ln2_g, tmp1.data(),
                      dx.data(), G + bo.ln2_g, G + bo.ln2_b, L, true);

        for (int i = 0; i < L * D; ++i) tmp1[i] = dx[i] * bc.mha_mask[i];
        linear_bwd(bc.ctx.data(), P + bo.wo, tmp1.data(), tmp2.data(), G + bo.wo, G + bo.bo, L, D, D, false);

        std::fill(dQ.begin(), dQ.end(), 0.0f);
        std::fill(dK.begin(), dK.end(), 0.0f);
        std::fill(dV.begin(), dV.end(), 0.0f);
        float* g_rb = G + bo.rel_bias;
        for (int h = 0; h < H; ++h) {
            int hoff = h * DH;
            const float* ph = bc.probs.data() + h * L * L;
            float* g_rbh = g_rb + h * REL_BUCKETS;
            for (int i = 0; i < L; ++i) {
                const float* dci = tmp2.data() + i * D + hoff;
                const float* row = ph + i * L;
                float dot_pw = 0.0f;
                for (int j = 0; j < L; ++j) {
                    float w = row[j];
                    const float* vj = bc.V.data() + j * D + hoff;
                    float* dvj = dV.data() + j * D + hoff;
                    float dp = 0.0f;
                    for (int d = 0; d < DH; ++d) {
                        dp += dci[d] * vj[d];
                        dvj[d] += w * dci[d];
                    }
                    dprob[j] = dp;
                    dot_pw += w * dp;
                }
                const float* qi = bc.Q.data() + i * D + hoff;
                float* dqi = dQ.data() + i * D + hoff;
                for (int j = 0; j < L; ++j) {
                    float dscore = row[j] * (dprob[j] - dot_pw);
                    g_rbh[rel_bucket(i, j)] += dscore;
                    float ds = dscore * inv_sqrt_dh;
                    const float* kj = bc.K.data() + j * D + hoff;
                    float* dkj = dK.data() + j * D + hoff;
                    for (int d = 0; d < DH; ++d) {
                        dqi[d] += ds * kj[d];
                        dkj[d] += ds * qi[d];
                    }
                }
            }
        }
        std::fill(tmp1.begin(), tmp1.end(), 0.0f);
        linear_bwd(bc.ln1_y.data(), P + bo.wq, dQ.data(), tmp1.data(), G + bo.wq, G + bo.bq, L, D, D, true);
        linear_bwd(bc.ln1_y.data(), P + bo.wk, dK.data(), tmp1.data(), G + bo.wk, G + bo.bk, L, D, D, true);
        linear_bwd(bc.ln1_y.data(), P + bo.wv, dV.data(), tmp1.data(), G + bo.wv, G + bo.bv, L, D, D, true);
        layernorm_bwd(bc.ln1_xh.data(), bc.ln1_is.data(), P + bo.ln1_g, tmp1.data(),
                      dx.data(), G + bo.ln1_g, G + bo.ln1_b, L, true);
    }

    layernorm_bwd(C.ln0_xh.data(), C.ln0_is.data(), P + lay.ln0_g, dx.data(),
                  tmp1.data(), G + lay.ln0_g, G + lay.ln0_b, L, false);

    auto& d_xemb = C.d_xemb;
    std::memcpy(d_xemb.data(), tmp1.data(), sizeof(float) * L * D);
    for (int i = 0; i < L * D; ++i) tmp2[i] = tmp1[i] * gelu_bwd(C.stem_pre[i]);

    const float* pw_stem = P + lay.w_stem;
    float* gw_stem = G + lay.w_stem;
    float* gb_stem = G + lay.b_stem;
    for (int t = 0; t < L; ++t) {
        const float* dy = tmp2.data() + t * D;
        for (int o = 0; o < D; ++o) gb_stem[o] += dy[o];
        for (int k = 0; k < K_CONV; ++k) {
            int ti = t + k - PAD_CONV;
            if (ti < 0 || ti >= L) continue;
            const float* x = C.x_emb.data() + ti * D;
            float* dxe = d_xemb.data() + ti * D;
            const float* pwk = pw_stem + k * D * D;
            float* gwk = gw_stem + k * D * D;
            for (int i = 0; i < D; ++i) {
                float xi = x[i];
                const float* pwki = pwk + i * D;
                float* gwki = gwk + i * D;
                float acc = 0.0f;
                for (int o = 0; o < D; ++o) {
                    float dyo = dy[o];
                    gwki[o] += xi * dyo;
                    acc += pwki[o] * dyo;
                }
                dxe[i] += acc;
            }
        }
    }

    for (int i = 0; i < L * D; ++i) d_xemb[i] *= C.emb_mask[i];

    linear_bwd(smp.feats.data(), P + lay.w_feat, d_xemb.data(), nullptr, G + lay.w_feat, G + lay.b_feat, L, F_IN, D, false);
    for (int t = 0; t < L; ++t) {
        int c_prev = (t > 0) ? C.aug_cids[t - 1] : 0;
        int c_cur  = C.aug_cids[t];
        int c_next = (t + 1 < L) ? C.aug_cids[t + 1] : 0;
        int bl = hash_bi(c_prev, c_cur);
        int br = hash_bi(c_cur, c_next);
        int tr = hash_tri(c_prev, c_cur, c_next);
        int ps = std::min(t, MAX_POS - 1);
        int pe = std::min(L - 1 - t, MAX_POS - 1);
        const float* dxe = d_xemb.data() + t * D;
        float* gec  = G + lay.e_char  + c_cur * D;
        float* gebl = G + lay.e_bi_l  + bl * D;
        float* gebr = G + lay.e_bi_r  + br * D;
        float* getr = G + lay.e_tri   + tr * D;
        float* ges  = G + lay.e_pos_s + ps * D;
        float* gee  = G + lay.e_pos_e + pe * D;
        for (int c = 0; c < D; ++c) {
            float g = dxe[c];
            float gh = 0.5f * g;
            gec[c]  += g;
            gebl[c] += gh;
            gebr[c] += gh;
            getr[c] += gh;
            ges[c]  += g;
            gee[c]  += g;
        }
    }

    return total_loss;
}

static void init_weights(const ModelLayout& lay, std::vector<float>& P, uint32_t seed) {
    P.assign(lay.total_params, 0.0f);
    std::mt19937 rng(seed);
    auto fill_norm = [&](size_t off, size_t sz, float std_dev) {
        std::normal_distribution<float> dist(0.0f, std_dev);
        for (size_t i = 0; i < sz; ++i) P[off + i] = dist(rng);
    };
    auto fill_val = [&](size_t off, size_t sz, float v) {
        for (size_t i = 0; i < sz; ++i) P[off + i] = v;
    };

    fill_norm(lay.e_char,  VOCAB * D, 0.04f);
    fill_norm(lay.e_bi_l,  BI_BUCKETS * D, 0.02f);
    fill_norm(lay.e_bi_r,  BI_BUCKETS * D, 0.02f);
    fill_norm(lay.e_tri,   TRI_BUCKETS * D, 0.02f);
    fill_norm(lay.e_pos_s, MAX_POS * D, 0.02f);
    fill_norm(lay.e_pos_e, MAX_POS * D, 0.02f);
    fill_norm(lay.w_feat,  F_IN * D, 1.0f / std::sqrt(static_cast<float>(F_IN)));
    fill_norm(lay.w_stem,  K_CONV * D * D, 1.0f / std::sqrt(static_cast<float>(K_CONV * D)));
    fill_val(lay.ln0_g, D, 1.0f);

    float res_scale = 1.0f / std::sqrt(static_cast<float>(3 * N_LAYERS));
    for (int l = 0; l < N_LAYERS; ++l) {
        const auto& b = lay.blk[l];
        fill_val(b.ln1_g, D, 1.0f);
        fill_norm(b.wq, D * D, 1.0f / std::sqrt(static_cast<float>(D)));
        fill_norm(b.wk, D * D, 1.0f / std::sqrt(static_cast<float>(D)));
        fill_norm(b.wv, D * D, 1.0f / std::sqrt(static_cast<float>(D)));
        fill_norm(b.wo, D * D, res_scale / std::sqrt(static_cast<float>(D)));

        fill_val(b.ln2_g, D, 1.0f);
        fill_norm(b.w_dw, K_CONV * D, 1.0f / std::sqrt(static_cast<float>(K_CONV)));
        fill_norm(b.w_pw, D * D, res_scale / std::sqrt(static_cast<float>(D)));

        fill_val(b.ln3_g, D, 1.0f);
        fill_norm(b.w1, D * DFF, 1.0f / std::sqrt(static_cast<float>(D)));
        fill_norm(b.w2, DFF * D, res_scale / std::sqrt(static_cast<float>(DFF)));
    }
    fill_val(lay.lnf_g, D, 1.0f);
    fill_norm(lay.w_sw,  D * C_SW,  0.04f);
    fill_norm(lay.w_va,  D * C_VA,  0.04f);
    fill_norm(lay.w_nas, D * C_NAS, 0.04f);
    fill_norm(lay.w_alt, D * C_ALT, 0.04f);
}

struct EvalMetrics {
    int total_words = 0;
    int exact_words = 0;
    int sw_ok = 0, sw_tot = 0;
    int va_ok = 0, va_tot = 0;
    int nas_ok = 0, nas_tot = 0;
    int alt_ok = 0, alt_tot = 0;
    double avg_loss = 0.0;
};

static inline int argmax_k(const float* v, int k) {
    int best = 0;
    for (int i = 1; i < k; ++i) if (v[i] > v[best]) best = i;
    return best;
}

static EvalMetrics evaluate(const ModelLayout& lay, const float* P, const std::vector<Sample>& ds) {
    EvalMetrics m;
    m.total_words = static_cast<int>(ds.size());
    double sum_loss = 0.0;
    int exact_words = 0, sw_ok = 0, sw_tot = 0, va_ok = 0, va_tot = 0;
    int nas_ok = 0, nas_tot = 0, alt_ok = 0, alt_tot = 0;

#pragma omp parallel reduction(+:sum_loss,exact_words,sw_ok,sw_tot,va_ok,va_tot,nas_ok,nas_tot,alt_ok,alt_tot)
    {
        ForwardCache C;
#pragma omp for schedule(static)
        for (size_t idx = 0; idx < ds.size(); ++idx) {
            const auto& smp = ds[idx];
            forward_sample(lay, P, smp, 0.0f, 0.0f, 0.0f, nullptr, C);
            bool w_ok = true;
            double wloss = 0.0;
            int nact = 0;
            float dummy[8];
            for (int t = 0; t < smp.L; ++t) {
                if (smp.sw_tgt[t] >= 0) {
                    sw_tot++; nact++;
                    int p = argmax_k(C.logit_sw.data() + t * C_SW, C_SW);
                    if (p == smp.sw_tgt[t]) sw_ok++; else w_ok = false;
                    wloss += softmax_ce_bwd(C.logit_sw.data() + t * C_SW, C_SW, smp.sw_tgt[t], 0.0f, 1.0f, dummy);
                }
                if (smp.va_tgt[t] >= 0) {
                    va_tot++; nact++;
                    int p = argmax_k(C.logit_va.data() + t * C_VA, C_VA);
                    if (p == smp.va_tgt[t]) va_ok++; else w_ok = false;
                    wloss += softmax_ce_bwd(C.logit_va.data() + t * C_VA, C_VA, smp.va_tgt[t], 0.0f, 1.0f, dummy);
                }
                if (smp.nas_tgt[t] >= 0) {
                    nas_tot++; nact++;
                    int p = argmax_k(C.logit_nas.data() + t * C_NAS, C_NAS);
                    if (p == smp.nas_tgt[t]) nas_ok++; else w_ok = false;
                    wloss += softmax_ce_bwd(C.logit_nas.data() + t * C_NAS, C_NAS, smp.nas_tgt[t], 0.0f, 1.0f, dummy);
                }
                if (smp.alt_tgt[t] >= 0) {
                    alt_tot++; nact++;
                    int p = argmax_k(C.logit_alt.data() + t * C_ALT, C_ALT);
                    if (p == smp.alt_tgt[t]) alt_ok++; else w_ok = false;
                    wloss += softmax_ce_bwd(C.logit_alt.data() + t * C_ALT, C_ALT, smp.alt_tgt[t], 0.0f, 1.0f, dummy);
                }
            }
            if (w_ok) exact_words++;
            if (nact > 0) sum_loss += wloss / nact;
        }
    }
    m.exact_words = exact_words;
    m.sw_ok = sw_ok; m.sw_tot = sw_tot;
    m.va_ok = va_ok; m.va_tot = va_tot;
    m.nas_ok = nas_ok; m.nas_tot = nas_tot;
    m.alt_ok = alt_ok; m.alt_tot = alt_tot;
    m.avg_loss = sum_loss / std::max(1, m.total_words);
    return m;
}

static void save_model(const std::string& path, const ModelLayout& lay,
                       const std::vector<float>& P, bool quant_int8) {
    std::ofstream f(path, std::ios::binary);
    if (!f) {
        std::cerr << "ERROR: cannot write " << path << "\n";
        std::exit(1);
    }
    f.write("NSPC_PN2", 8);
    uint32_t hdr[14] = {
        2u,                                // version
        static_cast<uint32_t>(VOCAB),
        static_cast<uint32_t>(MAX_POS),
        static_cast<uint32_t>(F_IN),
        static_cast<uint32_t>(D),
        static_cast<uint32_t>(H),
        static_cast<uint32_t>(DFF),
        static_cast<uint32_t>(N_LAYERS),
        static_cast<uint32_t>(K_CONV),
        static_cast<uint32_t>(MAX_REL),
        quant_int8 ? 1u : 0u,
        static_cast<uint32_t>(lay.tensors.size()),
        static_cast<uint32_t>(BI_BUCKETS),
        static_cast<uint32_t>(TRI_BUCKETS),
    };
    f.write(reinterpret_cast<const char*>(hdr), sizeof(hdr));
    for (const auto& tr : lay.tensors) {
        uint8_t is_q = (quant_int8 && tr.quantize) ? 1 : 0;
        uint32_t sz = static_cast<uint32_t>(tr.size);
        f.write(reinterpret_cast<const char*>(&is_q), 1);
        f.write(reinterpret_cast<const char*>(&sz), 4);
        const float* src = P.data() + tr.offset;
        if (is_q) {
            float mx = 0.0f;
            for (size_t i = 0; i < tr.size; ++i) mx = std::max(mx, std::abs(src[i]));
            float scale = (mx > 1e-8f) ? (mx / 127.0f) : 1.0f;
            f.write(reinterpret_cast<const char*>(&scale), 4);
            std::vector<int8_t> q(tr.size);
            float inv_s = 1.0f / scale;
            for (size_t i = 0; i < tr.size; ++i) {
                int v = static_cast<int>(std::lround(src[i] * inv_s));
                q[i] = static_cast<int8_t>(std::max(-127, std::min(127, v)));
            }
            f.write(reinterpret_cast<const char*>(q.data()), tr.size);
        } else {
            f.write(reinterpret_cast<const char*>(src), tr.size * sizeof(float));
        }
    }
}

static std::vector<float> simulate_int8_roundtrip(const ModelLayout& lay, const std::vector<float>& P) {
    std::vector<float> Q = P;
    for (const auto& tr : lay.tensors) {
        if (!tr.quantize) continue;
        float mx = 0.0f;
        for (size_t i = 0; i < tr.size; ++i) mx = std::max(mx, std::abs(P[tr.offset + i]));
        float scale = (mx > 1e-8f) ? (mx / 127.0f) : 1.0f;
        float inv_s = 1.0f / scale;
        for (size_t i = 0; i < tr.size; ++i) {
            int v = static_cast<int>(std::lround(P[tr.offset + i] * inv_s));
            v = std::max(-127, std::min(127, v));
            Q[tr.offset + i] = static_cast<float>(v) * scale;
        }
    }
    return Q;
}

static void load_model(const std::string& path, const ModelLayout& lay, std::vector<float>& P) {
    std::ifstream f(path, std::ios::binary);
    if (!f) { std::cerr << "ERROR: cannot open model " << path << "\n"; std::exit(1); }
    char magic[8];
    f.read(magic, 8);
    if (std::memcmp(magic, "NSPC_PN2", 8) != 0) { std::cerr << "ERROR: bad model magic\n"; std::exit(1); }
    uint32_t hdr[14];
    f.read(reinterpret_cast<char*>(hdr), sizeof(hdr));
    if (hdr[3] != F_IN || hdr[4] != D || hdr[5] != H || hdr[6] != DFF || hdr[7] != N_LAYERS || hdr[8] != K_CONV) {
        std::cerr << "ERROR: model hyperparam mismatch in " << path << "\n";
        std::exit(1);
    }
    P.assign(lay.total_params, 0.0f);
    for (const auto& tr : lay.tensors) {
        uint8_t is_q = 0;
        uint32_t sz = 0;
        f.read(reinterpret_cast<char*>(&is_q), 1);
        f.read(reinterpret_cast<char*>(&sz), 4);
        if (sz != tr.size) { std::cerr << "ERROR: tensor size mismatch\n"; std::exit(1); }
        float* dst = P.data() + tr.offset;
        if (is_q) {
            float scale = 1.0f;
            f.read(reinterpret_cast<char*>(&scale), 4);
            std::vector<int8_t> q(sz);
            f.read(reinterpret_cast<char*>(q.data()), sz);
            for (size_t i = 0; i < sz; ++i) dst[i] = static_cast<float>(q[i]) * scale;
        } else {
            f.read(reinterpret_cast<char*>(dst), sz * sizeof(float));
        }
    }
}

static void run_grad_check(const ModelLayout& lay, const Sample& smp) {
    std::vector<float> P, G(lay.total_params, 0.0f);
    init_weights(lay, P, 12345);
    ForwardCache C;
    forward_sample(lay, P.data(), smp, 0.0f, 0.0f, 0.0f, nullptr, C);
    backward_sample(lay, P.data(), smp, 0.02f, C, G.data());

    std::mt19937 rng(99);
    const float eps = 3e-3f;
    double max_rel = 0.0;
    int checked = 0;
    for (const auto& tr : lay.tensors) {
        size_t idx = tr.offset + (rng() % tr.size);
        if (tr.name == "e_char") idx = tr.offset + smp.char_ids[0] * D + (rng() % D);
        else if (tr.name == "e_bi_l") idx = tr.offset + hash_bi(0, smp.char_ids[0]) * D + (rng() % D);
        else if (tr.name == "e_bi_r") idx = tr.offset + hash_bi(smp.char_ids[0], smp.L > 1 ? smp.char_ids[1] : 0) * D + (rng() % D);
        else if (tr.name == "e_tri") idx = tr.offset + hash_tri(0, smp.char_ids[0], smp.L > 1 ? smp.char_ids[1] : 0) * D + (rng() % D);
        else if (tr.name == "e_pos_s") idx = tr.offset + (rng() % D);
        else if (tr.name == "e_pos_e") idx = tr.offset + (smp.L - 1) * D + (rng() % D);

        float orig = P[idx];
        std::vector<float> dummyG(lay.total_params, 0.0f);
        P[idx] = orig + eps;
        forward_sample(lay, P.data(), smp, 0.0f, 0.0f, 0.0f, nullptr, C);
        double lp = backward_sample(lay, P.data(), smp, 0.02f, C, dummyG.data());
        P[idx] = orig - eps;
        forward_sample(lay, P.data(), smp, 0.0f, 0.0f, 0.0f, nullptr, C);
        double lm = backward_sample(lay, P.data(), smp, 0.02f, C, dummyG.data());
        P[idx] = orig;

        double num = (lp - lm) / (2.0 * eps);
        double ana = G[idx];
        double denom = std::max({5e-3, std::abs(num), std::abs(ana)});
        double rel = std::abs(num - ana) / denom;
        if (rel > 2e-2) {
            std::printf("  MISMATCH %-12s idx=%zu num=%.6f ana=%.6f rel=%.4f\n",
                        tr.name.c_str(), idx - tr.offset, num, ana, rel);
        }
        if (rel > max_rel) max_rel = rel;
        checked++;
    }
    std::printf("GRAD CHECK (%d tensors): max_rel_err=%.6f %s\n",
                checked, max_rel, (max_rel < 2e-2 ? "PASS" : "FAIL"));
    if (max_rel >= 2e-2) std::exit(2);
}

int main(int argc, char** argv) {
    std::string train_path = "/tmp/nspc_pure_neural_data/train_aug_balanced.bin";
    std::string val_gold_path = "/tmp/nspc_pure_neural_data/val_gold.bin";
    std::string val_clean_path = "/tmp/nspc_pure_neural_data/val_clean.bin";
    std::string test_gold_path = "/tmp/nspc_pure_neural_data/test_gold.bin";
    std::string test_clean_path = "/tmp/nspc_pure_neural_data/test_clean.bin";
    std::string out_fp32 = "/tmp/pure_neural_fp32.bin";
    std::string out_int8 = "/tmp/pure_neural_int8.bin";
    std::string load_path = "";
    int epochs = 24;
    int batch_size = 64;
    float lr_max = 2.0e-3f;
    float lr_min = 3.0e-5f;
    float wd = 2.5e-2f;
    float dropout = 0.20f;
    float emb_drop = 0.10f;
    float aug_prob = 0.12f;
    float label_smooth = 0.025f;
    bool use_ema = true;
    bool do_grad_check = false;
    bool eval_test = false;
    uint32_t seed = 20261210;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--train" && i + 1 < argc) train_path = argv[++i];
        else if (a == "--val-gold" && i + 1 < argc) val_gold_path = argv[++i];
        else if (a == "--val-clean" && i + 1 < argc) val_clean_path = argv[++i];
        else if (a == "--test-gold" && i + 1 < argc) test_gold_path = argv[++i];
        else if (a == "--test-clean" && i + 1 < argc) test_clean_path = argv[++i];
        else if (a == "--out-fp32" && i + 1 < argc) out_fp32 = argv[++i];
        else if (a == "--out-int8" && i + 1 < argc) out_int8 = argv[++i];
        else if (a == "--load" && i + 1 < argc) load_path = argv[++i];
        else if (a == "--epochs" && i + 1 < argc) epochs = std::atoi(argv[++i]);
        else if (a == "--batch" && i + 1 < argc) batch_size = std::atoi(argv[++i]);
        else if (a == "--lr" && i + 1 < argc) lr_max = std::atof(argv[++i]);
        else if (a == "--lr-min" && i + 1 < argc) lr_min = std::atof(argv[++i]);
        else if (a == "--wd" && i + 1 < argc) wd = std::atof(argv[++i]);
        else if (a == "--dropout" && i + 1 < argc) dropout = std::atof(argv[++i]);
        else if (a == "--emb-drop" && i + 1 < argc) emb_drop = std::atof(argv[++i]);
        else if (a == "--aug-prob" && i + 1 < argc) aug_prob = std::atof(argv[++i]);
        else if (a == "--ls" && i + 1 < argc) label_smooth = std::atof(argv[++i]);
        else if (a == "--ema" && i + 1 < argc) use_ema = (std::atoi(argv[++i]) != 0);
        else if (a == "--seed" && i + 1 < argc) seed = static_cast<uint32_t>(std::atoi(argv[++i]));
        else if (a == "--grad-check") do_grad_check = true;
        else if (a == "--eval-test") eval_test = true;
    }

    ModelLayout lay;
    std::printf("NSPC-PureNeural v1: D=%d H=%d DFF=%d L=%d K=%d F=%d | params=%zu | ZERO_RULES\n",
                D, H, DFF, N_LAYERS, K_CONV, F_IN, lay.total_params);

    auto train_ds = load_dataset(train_path);
    auto vg_ds = load_dataset(val_gold_path);
    auto vc_ds = load_dataset(val_clean_path);
    std::printf("Loaded train=%zu, val_gold=%zu, val_clean=%zu\n",
                train_ds.size(), vg_ds.size(), vc_ds.size());

    if (do_grad_check) {
        size_t pick = 0;
        for (size_t i = 0; i < vc_ds.size(); ++i) {
            bool h_sw = false, h_va = false, h_nas = false, h_alt = false;
            for (int t = 0; t < vc_ds[i].L; ++t) {
                if (vc_ds[i].sw_tgt[t] >= 0) h_sw = true;
                if (vc_ds[i].va_tgt[t] >= 0) h_va = true;
                if (vc_ds[i].nas_tgt[t] >= 0) h_nas = true;
                if (vc_ds[i].alt_tgt[t] >= 0) h_alt = true;
            }
            if (h_sw && h_va && h_nas && h_alt) { pick = i; break; }
        }
        run_grad_check(lay, vc_ds[pick]);
        if (epochs == 0) return 0;
    }

    std::vector<float> P;
    if (!load_path.empty()) {
        load_model(load_path, lay, P);
        std::printf("Warm-started from %s\n", load_path.c_str());
    } else {
        init_weights(lay, P, seed);
    }
    std::vector<float> best_P = P;
    double best_score = -1e9;

    std::vector<uint8_t> wd_mask(lay.total_params, 0);
    for (const auto& tr : lay.tensors) {
        if (tr.quantize) std::fill(wd_mask.begin() + tr.offset, wd_mask.begin() + tr.offset + tr.size, 1);
    }

    std::vector<float> m_adam(lay.total_params, 0.0f);
    std::vector<float> v_adam(lay.total_params, 0.0f);
    int n_threads = 1;
#ifdef _OPENMP
    n_threads = omp_get_max_threads();
#endif
    std::vector<std::vector<float>> t_grads(n_threads, std::vector<float>(lay.total_params, 0.0f));
    std::vector<ForwardCache> t_caches(n_threads);
    std::vector<std::mt19937> t_rngs(n_threads);
    for (int t = 0; t < n_threads; ++t) t_rngs[t].seed(seed + 1000 * (t + 1));

    std::vector<int> order(train_ds.size());
    std::iota(order.begin(), order.end(), 0);
    std::mt19937 shuf_rng(seed + 99);

    int steps_per_epoch = (static_cast<int>(train_ds.size()) + batch_size - 1) / batch_size;
    int total_steps = epochs * steps_per_epoch;
    int warmup_steps = std::min(total_steps / 10, 2 * steps_per_epoch);
    int global_step = 0;

    std::vector<float> ema_P = P;
    int ema_count = 0;

    for (int ep = 1; ep <= epochs; ++ep) {
        std::shuffle(order.begin(), order.end(), shuf_rng);
        double ep_loss = 0.0, ep_w = 0.0;

        for (int b0 = 0; b0 < static_cast<int>(train_ds.size()); b0 += batch_size) {
            int b1 = std::min(b0 + batch_size, static_cast<int>(train_ds.size()));
            global_step++;

            float lr;
            if (global_step <= warmup_steps) {
                lr = lr_max * (static_cast<float>(global_step) / std::max(1, warmup_steps));
            } else {
                float prog = static_cast<float>(global_step - warmup_steps) /
                             std::max(1, total_steps - warmup_steps);
                lr = lr_min + 0.5f * (lr_max - lr_min) * (1.0f + std::cos(3.14159265f * prog));
            }

            double batch_loss = 0.0, batch_w = 0.0;
#pragma omp parallel reduction(+:batch_loss, batch_w)
            {
                int tid = 0;
#ifdef _OPENMP
                tid = omp_get_thread_num();
#endif
                auto& G = t_grads[tid];
                std::fill(G.begin(), G.end(), 0.0f);
                auto& cache = t_caches[tid];
                auto& rng = t_rngs[tid];
#pragma omp for schedule(static)
                for (int bi = b0; bi < b1; ++bi) {
                    const auto& smp = train_ds[order[bi]];
                    forward_sample(lay, P.data(), smp, dropout, emb_drop, aug_prob, &rng, cache);
                    batch_loss += backward_sample(lay, P.data(), smp, label_smooth, cache, G.data());
                    batch_w += smp.weight;
                }
            }

            ep_loss += batch_loss;
            ep_w += batch_w;

            float inv_bw = 1.0f / std::max(1e-6f, static_cast<float>(batch_w));
            auto& G0 = t_grads[0];
            double norm_sq = 0.0;
            for (size_t i = 0; i < lay.total_params; ++i) {
                float g = G0[i];
                for (int t = 1; t < n_threads; ++t) g += t_grads[t][i];
                g *= inv_bw;
                G0[i] = g;
                norm_sq += static_cast<double>(g) * g;
            }
            float clip_scale = 1.0f;
            float gnorm = static_cast<float>(std::sqrt(norm_sq));
            if (gnorm > 1.0f) clip_scale = 1.0f / gnorm;

            float beta1 = 0.9f, beta2 = 0.999f, eps_a = 1e-8f;
            float bc1 = 1.0f - std::pow(beta1, static_cast<float>(global_step));
            float bc2 = 1.0f - std::pow(beta2, static_cast<float>(global_step));
            float step_lr = lr / bc1;
            float inv_sqrt_bc2 = 1.0f / std::sqrt(bc2);

            for (size_t i = 0; i < lay.total_params; ++i) {
                float g = G0[i] * clip_scale;
                float m = beta1 * m_adam[i] + (1.0f - beta1) * g;
                float v = beta2 * v_adam[i] + (1.0f - beta2) * g * g;
                m_adam[i] = m;
                v_adam[i] = v;
                float p = P[i];
                if (wd_mask[i]) p -= lr * wd * p;
                p -= step_lr * m / (std::sqrt(v) * inv_sqrt_bc2 + eps_a);
                P[i] = p;
            }
        }

        if (use_ema && ep >= std::max(3, (epochs * 2) / 3)) {
            ema_count++;
            float alpha = 1.0f / static_cast<float>(ema_count);
            for (size_t i = 0; i < lay.total_params; ++i) {
                ema_P[i] = (ema_count == 1) ? P[i] : ((1.0f - alpha) * ema_P[i] + alpha * P[i]);
            }
        }

        const auto& eval_P = (use_ema && ema_count > 0) ? ema_P : P;
        auto mvg = evaluate(lay, eval_P.data(), vg_ds);
        auto mvc = evaluate(lay, eval_P.data(), vc_ds);
        double vg_acc = 100.0 * mvg.exact_words / std::max(1, mvg.total_words);
        double vc_acc = 100.0 * mvc.exact_words / std::max(1, mvc.total_words);
        // Combined validation selection score: val_clean word acc + 0.5 * val_gold word acc - 2 * loss
        double score = vc_acc + 0.5 * vg_acc - 2.0 * mvc.avg_loss;
        bool is_best = score > best_score;
        if (is_best) {
            best_score = score;
            best_P = eval_P;
            save_model(out_fp32, lay, best_P, false);
            save_model(out_int8, lay, best_P, true);
        }
        std::printf("Ep %2d/%d | tr=%.4f | val_gold=%.2f%% (%d/%d) | val_clean=%.2f%% (%d/%d) | sw=%.2f%% va=%.2f%% nas=%.2f%% alt=%.2f%%%s\n",
                    ep, epochs, ep_loss / std::max(1.0, ep_w),
                    vg_acc, mvg.exact_words, mvg.total_words,
                    vc_acc, mvc.exact_words, mvc.total_words,
                    100.0 * mvc.sw_ok / std::max(1, mvc.sw_tot),
                    100.0 * mvc.va_ok / std::max(1, mvc.va_tot),
                    100.0 * mvc.nas_ok / std::max(1, mvc.nas_tot),
                    100.0 * mvc.alt_ok / std::max(1, mvc.alt_tot),
                    is_best ? " *BEST*" : "");
        std::fflush(stdout);
    }

    auto int8_P = simulate_int8_roundtrip(lay, best_P);
    auto mvc_i8 = evaluate(lay, int8_P.data(), vc_ds);
    auto mvg_i8 = evaluate(lay, int8_P.data(), vg_ds);
    std::printf("BEST INT8 VAL: val_gold=%.2f%% (%d/%d) | val_clean=%.2f%% (%d/%d)\n",
                100.0 * mvg_i8.exact_words / std::max(1, mvg_i8.total_words), mvg_i8.exact_words, mvg_i8.total_words,
                100.0 * mvc_i8.exact_words / std::max(1, mvc_i8.total_words), mvc_i8.exact_words, mvc_i8.total_words);

    if (eval_test) {
        auto tg_ds = load_dataset(test_gold_path);
        auto tc_ds = load_dataset(test_clean_path);
        auto mtg = evaluate(lay, int8_P.data(), tg_ds);
        auto mtc = evaluate(lay, int8_P.data(), tc_ds);
        std::printf("LOCKED-OUT TEST INT8: test_gold=%.2f%% (%d/%d) | test_clean=%.2f%% (%d/%d) | sw=%.2f%% va=%.2f%% nas=%.2f%% alt=%.2f%%\n",
                    100.0 * mtg.exact_words / std::max(1, mtg.total_words), mtg.exact_words, mtg.total_words,
                    100.0 * mtc.exact_words / std::max(1, mtc.total_words), mtc.exact_words, mtc.total_words,
                    100.0 * mtc.sw_ok / std::max(1, mtc.sw_tot),
                    100.0 * mtc.va_ok / std::max(1, mtc.va_tot),
                    100.0 * mtc.nas_ok / std::max(1, mtc.nas_tot),
                    100.0 * mtc.alt_ok / std::max(1, mtc.alt_tot));
    }

    save_model(out_fp32, lay, best_P, false);
    save_model(out_int8, lay, best_P, true);
    return 0;
}
