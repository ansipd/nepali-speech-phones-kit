// tools/train_neural_g2p.cpp
// =====================================================================
// Blazing-fast C++17 + OpenMP + SIMD trainer for the NSPC Tiny Neural
// Character Transformer (Conformer-Lite G2P) for Nepali Devanagari.
//
// Architecture (NSPC-Transformer v1, ~108K params, ~115 KB INT8):
//   - Char embedding (96 x D) + Dual Pos Embeddings (start & end, 32 x D)
//     + Linear feature projection (14 -> D)
//   - Stem Conv1D (k=5, D -> D) + GELU + Residual + LayerNorm
//   - N_LAYERS (=2) Conformer-Lite Transformer Blocks:
//       * Pre-LN Multi-Head Self-Attention (H=4 heads, DH=16) + Residual
//       * Pre-LN Depthwise Conv1D (k=5) + GELU + Pointwise (D->D) + Residual
//       * Pre-LN FFN (D -> DFF=128 -> D, GELU) + Residual
//   - Final LayerNorm + Dual Classification Heads (Schwa keep/drop, VA b/w)
//     + optional learned residual skip on rule-engine priors.
//
// Build:
//   g++ -O3 -march=native -fopenmp -std=c++17 tools/train_neural_g2p.cpp -o /tmp/train_neural_g2p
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

// Model hyperparameters (compile-time constants for maximum SIMD vectorization)
#ifndef D_MODEL
#define D_MODEL 64
#endif
#ifndef H_HEADS
#define H_HEADS 4
#endif
#ifndef DFF_M
#define DFF_M 128
#endif
#ifndef N_LAYERS_M
#define N_LAYERS_M 3
#endif
#ifndef F_IN_M
#define F_IN_M 40
#endif

constexpr int D = D_MODEL;
constexpr int H = H_HEADS;
constexpr int DH = D / H;
constexpr int DFF = DFF_M;
constexpr int N_LAYERS = N_LAYERS_M;
constexpr int K_CONV = 5;
constexpr int PAD_CONV = K_CONV / 2;  // 2
constexpr int VOCAB = 96;
constexpr int MAX_POS = 32;
constexpr int F_IN = F_IN_M;
constexpr float LN_EPS = 1e-5f;

struct Sample {
    int L;
    float weight;
    std::vector<uint8_t> char_ids;
    std::vector<int8_t> sw_tgt;
    std::vector<int8_t> va_tgt;
    std::vector<int8_t> r_sw;
    std::vector<int8_t> r_va;
    std::vector<float> feats;  // L * F_IN
};

static std::vector<Sample> load_dataset(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        std::cerr << "ERROR: cannot open " << path << "\n";
        std::exit(1);
    }
    char magic[8];
    f.read(magic, 8);
    if (std::memcmp(magic, "NSPC_DS1", 8) != 0) {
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
        out[i].r_sw.resize(L);
        out[i].r_va.resize(L);
        out[i].feats.resize(L * F_IN);
        f.read(reinterpret_cast<char*>(out[i].char_ids.data()), L);
        f.read(reinterpret_cast<char*>(out[i].sw_tgt.data()), L);
        f.read(reinterpret_cast<char*>(out[i].va_tgt.data()), L);
        f.read(reinterpret_cast<char*>(out[i].r_sw.data()), L);
        f.read(reinterpret_cast<char*>(out[i].r_va.data()), L);
        f.read(reinterpret_cast<char*>(out[i].feats.data()), L * F_IN * sizeof(float));
    }
    return out;
}

// Flat parameter buffer descriptor so AdamW, OpenMP reduction, grad-check, and serialization are trivial!
struct TensorRef {
    std::string name;
    size_t offset;
    size_t size;
    bool quantize;  // true for 2D/3D weight matrices in INT8 export
};

struct BlockOffsets {
    // LN1
    size_t ln1_g, ln1_b;
    // MHA
    size_t wq, bq, wk, bk, wv, bv, wo, bo;
    // LN2 + Depthwise Conv + Pointwise
    size_t ln2_g, ln2_b;
    size_t w_dw, b_dw, w_pw, b_pw;
    // LN3 + FFN
    size_t ln3_g, ln3_b;
    size_t w1, b1, w2, b2;
};

struct ModelLayout {
    size_t total_params = 0;
    std::vector<TensorRef> tensors;

    size_t e_char, e_pos_s, e_pos_e;
    size_t w_feat, b_feat;
    size_t w_stem, b_stem;
    size_t ln0_g, ln0_b;
    BlockOffsets blk[N_LAYERS];
    size_t lnf_g, lnf_b;
    size_t w_sw, b_sw, w_va, b_va;
    size_t alpha_sw, alpha_va;

    size_t add(const std::string& name, size_t sz, bool quant) {
        size_t off = total_params;
        tensors.push_back({name, off, sz, quant});
        total_params += sz;
        return off;
    }

    ModelLayout() {
        e_char  = add("e_char",  VOCAB * D, true);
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
            blk[l].ln1_g = add(p + "ln1_g", D, false);
            blk[l].ln1_b = add(p + "ln1_b", D, false);
            blk[l].wq    = add(p + "wq",    D * D, true);
            blk[l].bq    = add(p + "bq",    D, false);
            blk[l].wk    = add(p + "wk",    D * D, true);
            blk[l].bk    = add(p + "bk",    D, false);
            blk[l].wv    = add(p + "wv",    D * D, true);
            blk[l].bv    = add(p + "bv",    D, false);
            blk[l].wo    = add(p + "wo",    D * D, true);
            blk[l].bo    = add(p + "bo",    D, false);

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
        lnf_g    = add("lnf_g",    D, false);
        lnf_b    = add("lnf_b",    D, false);
        w_sw     = add("w_sw",     D, false);
        b_sw     = add("b_sw",     1, false);
        w_va     = add("w_va",     D, false);
        b_va     = add("b_va",     1, false);
        alpha_sw = add("alpha_sw", 1, false);
        alpha_va = add("alpha_va", 1, false);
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

static inline float sigmoidf(float x) {
    if (x >= 0.0f) {
        float z = std::exp(-x);
        return 1.0f / (1.0f + z);
    } else {
        float z = std::exp(x);
        return z / (1.0f + z);
    }
}

// Linear: Y[L, out_d] = X[L, in_d] @ W[in_d, out_d] + b[out_d]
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
                       int L, int in_d, int out_d) {
    for (int t = 0; t < L; ++t) {
        const float* x = X + t * in_d;
        const float* dy = dY + t * out_d;
        float* dx = dX + t * in_d;
        for (int o = 0; o < out_d; ++o) db[o] += dy[o];
        for (int i = 0; i < in_d; ++i) {
            float xi = x[i];
            const float* wi = W + i * out_d;
            float* dwi = dW + i * out_d;
            float acc = 0.0f;
            for (int o = 0; o < out_d; ++o) {
                float dyo = dy[o];
                acc += dyo * wi[o];
                dwi[o] += xi * dyo;
            }
            dx[i] += acc;
        }
    }
}

// LayerNorm over D
static void ln_fwd(const float* X, const float* g, const float* b,
                   float* Y, float* Xn, float* inv_std_arr, int L) {
    for (int t = 0; t < L; ++t) {
        const float* x = X + t * D;
        float mu = 0.0f;
        for (int c = 0; c < D; ++c) mu += x[c];
        mu /= D;
        float var = 0.0f;
        for (int c = 0; c < D; ++c) {
            float d = x[c] - mu;
            var += d * d;
        }
        var /= D;
        float inv = 1.0f / std::sqrt(var + LN_EPS);
        inv_std_arr[t] = inv;
        float* xn = Xn + t * D;
        float* y = Y + t * D;
        for (int c = 0; c < D; ++c) {
            float v = (x[c] - mu) * inv;
            xn[c] = v;
            y[c] = v * g[c] + b[c];
        }
    }
}

static void ln_bwd(const float* Xn, const float* inv_std_arr, const float* g,
                   const float* dY, float* dX, float* dg, float* db, int L) {
    for (int t = 0; t < L; ++t) {
        const float* xn = Xn + t * D;
        const float* dy = dY + t * D;
        float* dx = dX + t * D;
        float inv = inv_std_arr[t];
        float sum_dxn = 0.0f;
        float sum_dxn_xn = 0.0f;
        float dxn[D];
        for (int c = 0; c < D; ++c) {
            dg[c] += dy[c] * xn[c];
            db[c] += dy[c];
            float v = dy[c] * g[c];
            dxn[c] = v;
            sum_dxn += v;
            sum_dxn_xn += v * xn[c];
        }
        float scale = inv / D;
        for (int c = 0; c < D; ++c) {
            dx[c] += scale * (D * dxn[c] - sum_dxn - xn[c] * sum_dxn_xn);
        }
    }
}

// Per-sample activation workspace (reused per thread, zero allocations in hot loop!)
struct BlockCache {
    std::vector<float> h_in;
    std::vector<float> u1, u1_xn, u1_inv;
    std::vector<float> Q, K, V, attn, ctx, mha_out;
    std::vector<float> h_mid1;
    std::vector<float> u2, u2_xn, u2_inv;
    std::vector<float> dw_pre, dw_act, pw_out;
    std::vector<float> h_mid2;
    std::vector<float> u3, u3_xn, u3_inv;
    std::vector<float> ff1_pre, ff1_act, ff2_out;
    std::vector<float> drop1, drop2, drop3;
};

struct ForwardCache {
    int L = 0;
    std::vector<float> x0, stem_pre, stem_sum, h0, h0_xn, h0_inv;
    BlockCache blk[N_LAYERS];
    std::vector<float> h_last, yf, yf_xn, yf_inv;
    std::vector<float> logit_sw, logit_va;
    std::vector<float> feats_eff;

    void resize(int len) {
        L = len;
        x0.resize(L * D);
        stem_pre.resize(L * D);
        stem_sum.resize(L * D);
        h0.resize(L * D);
        h0_xn.resize(L * D);
        h0_inv.resize(L);
        for (int l = 0; l < N_LAYERS; ++l) {
            auto& b = blk[l];
            b.h_in.resize(L * D);
            b.u1.resize(L * D); b.u1_xn.resize(L * D); b.u1_inv.resize(L);
            b.Q.resize(L * D); b.K.resize(L * D); b.V.resize(L * D);
            b.attn.resize(H * L * L);
            b.ctx.resize(L * D); b.mha_out.resize(L * D);
            b.h_mid1.resize(L * D);
            b.u2.resize(L * D); b.u2_xn.resize(L * D); b.u2_inv.resize(L);
            b.dw_pre.resize(L * D); b.dw_act.resize(L * D); b.pw_out.resize(L * D);
            b.h_mid2.resize(L * D);
            b.u3.resize(L * D); b.u3_xn.resize(L * D); b.u3_inv.resize(L);
            b.ff1_pre.resize(L * DFF); b.ff1_act.resize(L * DFF); b.ff2_out.resize(L * D);
            b.drop1.resize(L * D); b.drop2.resize(L * D); b.drop3.resize(L * D);
        }
        h_last.resize(L * D);
        yf.resize(L * D); yf_xn.resize(L * D); yf_inv.resize(L);
        logit_sw.resize(L);
        logit_va.resize(L);
        feats_eff.resize(L * F_IN);
    }
};

static void forward_sample(
    const ModelLayout& lay,
    const float* P,
    const Sample& smp,
    bool use_rule_priors,
    float dropout_p,
    std::mt19937* rng,
    ForwardCache& c
) {
    int L = smp.L;
    c.resize(L);

    // Copy features (zeroing rule priors if pure neural mode)
    std::memcpy(c.feats_eff.data(), smp.feats.data(), L * F_IN * sizeof(float));
    if (!use_rule_priors) {
        for (int t = 0; t < L; ++t) {
            c.feats_eff[t * F_IN + 12] = 0.0f;
            c.feats_eff[t * F_IN + 13] = 0.0f;
        }
    }

    // 1. Input embeddings + feature linear projection
    linear_fwd(c.feats_eff.data(), P + lay.w_feat, P + lay.b_feat, c.x0.data(), L, F_IN, D);
    for (int t = 0; t < L; ++t) {
        int cid = std::min<int>(smp.char_ids[t], VOCAB - 1);
        int ps = std::min(t, MAX_POS - 1);
        int pe = std::min(L - 1 - t, MAX_POS - 1);
        const float* ec = P + lay.e_char + cid * D;
        const float* eps = P + lay.e_pos_s + ps * D;
        const float* epe = P + lay.e_pos_e + pe * D;
        float* x = c.x0.data() + t * D;
        for (int k = 0; k < D; ++k) x[k] += ec[k] + eps[k] + epe[k];
    }

    // 2. Stem Conv1D (k=5, D->D) + GELU + Residual + LN0
    const float* w_stem = P + lay.w_stem;
    const float* b_stem = P + lay.b_stem;
    for (int t = 0; t < L; ++t) {
        float* pre = c.stem_pre.data() + t * D;
        for (int o = 0; o < D; ++o) pre[o] = b_stem[o];
        for (int ko = 0; ko < K_CONV; ++ko) {
            int src = t + ko - PAD_CONV;
            if (src < 0 || src >= L) continue;
            const float* xs = c.x0.data() + src * D;
            const float* wk = w_stem + ko * (D * D);
            for (int i = 0; i < D; ++i) {
                float xi = xs[i];
                const float* wi = wk + i * D;
                for (int o = 0; o < D; ++o) pre[o] += xi * wi[o];
            }
        }
        const float* x = c.x0.data() + t * D;
        float* sum = c.stem_sum.data() + t * D;
        for (int o = 0; o < D; ++o) sum[o] = x[o] + gelu_fwd(pre[o]);
    }
    ln_fwd(c.stem_sum.data(), P + lay.ln0_g, P + lay.ln0_b, c.h0.data(), c.h0_xn.data(), c.h0_inv.data(), L);

    std::uniform_real_distribution<float> u01(0.0f, 1.0f);
    float keep_scale = (dropout_p > 0.0f) ? (1.0f / (1.0f - dropout_p)) : 1.0f;

    const float* h_cur = c.h0.data();
    const float inv_sqrt_dh = 1.0f / std::sqrt(static_cast<float>(DH));

    // 3. Conformer-Lite Transformer Blocks
    for (int l = 0; l < N_LAYERS; ++l) {
        auto& bc = c.blk[l];
        const auto& bo = lay.blk[l];
        std::memcpy(bc.h_in.data(), h_cur, L * D * sizeof(float));

        // 3a. Pre-LN Multi-Head Self-Attention
        ln_fwd(bc.h_in.data(), P + bo.ln1_g, P + bo.ln1_b, bc.u1.data(), bc.u1_xn.data(), bc.u1_inv.data(), L);
        linear_fwd(bc.u1.data(), P + bo.wq, P + bo.bq, bc.Q.data(), L, D, D);
        linear_fwd(bc.u1.data(), P + bo.wk, P + bo.bk, bc.K.data(), L, D, D);
        linear_fwd(bc.u1.data(), P + bo.wv, P + bo.bv, bc.V.data(), L, D, D);

        std::fill(bc.ctx.begin(), bc.ctx.end(), 0.0f);
        for (int hd = 0; hd < H; ++hd) {
            int h_off = hd * DH;
            for (int i = 0; i < L; ++i) {
                const float* qi = bc.Q.data() + i * D + h_off;
                float* att = bc.attn.data() + (hd * L + i) * L;
                float max_s = -1e30f;
                for (int j = 0; j < L; ++j) {
                    const float* kj = bc.K.data() + j * D + h_off;
                    float dot = 0.0f;
                    for (int k = 0; k < DH; ++k) dot += qi[k] * kj[k];
                    float s = dot * inv_sqrt_dh;
                    att[j] = s;
                    if (s > max_s) max_s = s;
                }
                float sum_e = 0.0f;
                for (int j = 0; j < L; ++j) {
                    att[j] = std::exp(att[j] - max_s);
                    sum_e += att[j];
                }
                float inv_se = 1.0f / sum_e;
                for (int j = 0; j < L; ++j) att[j] *= inv_se;

                float* ci = bc.ctx.data() + i * D + h_off;
                for (int j = 0; j < L; ++j) {
                    float aij = att[j];
                    const float* vj = bc.V.data() + j * D + h_off;
                    for (int k = 0; k < DH; ++k) ci[k] += aij * vj[k];
                }
            }
        }
        linear_fwd(bc.ctx.data(), P + bo.wo, P + bo.bo, bc.mha_out.data(), L, D, D);

        for (int idx = 0; idx < L * D; ++idx) {
            float m = (rng && dropout_p > 0.0f) ? ((u01(*rng) >= dropout_p) ? keep_scale : 0.0f) : 1.0f;
            bc.drop1[idx] = m;
            bc.h_mid1[idx] = bc.h_in[idx] + bc.mha_out[idx] * m;
        }

        // 3b. Pre-LN Depthwise Conv1D (k=5) + GELU + Pointwise
        ln_fwd(bc.h_mid1.data(), P + bo.ln2_g, P + bo.ln2_b, bc.u2.data(), bc.u2_xn.data(), bc.u2_inv.data(), L);
        const float* w_dw = P + bo.w_dw;
        const float* b_dw = P + bo.b_dw;
        for (int t = 0; t < L; ++t) {
            float* pre = bc.dw_pre.data() + t * D;
            float* act = bc.dw_act.data() + t * D;
            for (int k = 0; k < D; ++k) pre[k] = b_dw[k];
            for (int ko = 0; ko < K_CONV; ++ko) {
                int src = t + ko - PAD_CONV;
                if (src < 0 || src >= L) continue;
                const float* us = bc.u2.data() + src * D;
                const float* wk = w_dw + ko * D;
                for (int k = 0; k < D; ++k) pre[k] += us[k] * wk[k];
            }
            for (int k = 0; k < D; ++k) act[k] = gelu_fwd(pre[k]);
        }
        linear_fwd(bc.dw_act.data(), P + bo.w_pw, P + bo.b_pw, bc.pw_out.data(), L, D, D);

        for (int idx = 0; idx < L * D; ++idx) {
            float m = (rng && dropout_p > 0.0f) ? ((u01(*rng) >= dropout_p) ? keep_scale : 0.0f) : 1.0f;
            bc.drop2[idx] = m;
            bc.h_mid2[idx] = bc.h_mid1[idx] + bc.pw_out[idx] * m;
        }

        // 3c. Pre-LN FFN (D -> DFF -> D, GELU)
        ln_fwd(bc.h_mid2.data(), P + bo.ln3_g, P + bo.ln3_b, bc.u3.data(), bc.u3_xn.data(), bc.u3_inv.data(), L);
        linear_fwd(bc.u3.data(), P + bo.w1, P + bo.b1, bc.ff1_pre.data(), L, D, DFF);
        for (int idx = 0; idx < L * DFF; ++idx) bc.ff1_act[idx] = gelu_fwd(bc.ff1_pre[idx]);
        linear_fwd(bc.ff1_act.data(), P + bo.w2, P + bo.b2, bc.ff2_out.data(), L, DFF, D);

        float* h_next = (l + 1 < N_LAYERS) ? c.blk[l + 1].h_in.data() : c.h_last.data();
        for (int idx = 0; idx < L * D; ++idx) {
            float m = (rng && dropout_p > 0.0f) ? ((u01(*rng) >= dropout_p) ? keep_scale : 0.0f) : 1.0f;
            bc.drop3[idx] = m;
            h_next[idx] = bc.h_mid2[idx] + bc.ff2_out[idx] * m;
        }
        h_cur = h_next;
    }

    // 4. Final LayerNorm + Dual Classification Heads
    ln_fwd(c.h_last.data(), P + lay.lnf_g, P + lay.lnf_b, c.yf.data(), c.yf_xn.data(), c.yf_inv.data(), L);
    const float* w_sw = P + lay.w_sw;
    const float b_sw = P[lay.b_sw];
    const float* w_va = P + lay.w_va;
    const float b_va = P[lay.b_va];
    const float a_sw = use_rule_priors ? P[lay.alpha_sw] : 0.0f;
    const float a_va = use_rule_priors ? P[lay.alpha_va] : 0.0f;

    for (int t = 0; t < L; ++t) {
        const float* yt = c.yf.data() + t * D;
        float ls = b_sw, lv = b_va;
        for (int k = 0; k < D; ++k) {
            ls += yt[k] * w_sw[k];
            lv += yt[k] * w_va[k];
        }
        if (use_rule_priors) {
            ls += a_sw * c.feats_eff[t * F_IN + 12];
            lv += a_va * c.feats_eff[t * F_IN + 13];
        }
        c.logit_sw[t] = ls;
        c.logit_va[t] = lv;
    }
}

static float backward_sample(
    const ModelLayout& lay,
    const float* P,
    const Sample& smp,
    bool use_rule_priors,
    float label_smooth,
    const ForwardCache& c,
    float* G
) {
    int L = smp.L;
    float w_word = smp.weight;
    float total_loss = 0.0f;

    std::vector<float> dyf(L * D, 0.0f);
    const float* w_sw = P + lay.w_sw;
    const float* w_va = P + lay.w_va;

    for (int t = 0; t < L; ++t) {
        float* dyt = dyf.data() + t * D;
        const float* yt = c.yf.data() + t * D;
        if (smp.sw_tgt[t] >= 0) {
            float y = smp.sw_tgt[t] ? (1.0f - label_smooth) : label_smooth;
            float logit = c.logit_sw[t];
            float p = sigmoidf(logit);
            // Stable BCE: max(logit,0) - logit*y + log(1 + exp(-|logit|))
            float loss = std::max(logit, 0.0f) - logit * y + std::log1p(std::exp(-std::abs(logit)));
            total_loss += w_word * loss;
            float dlog = w_word * (p - y);
            G[lay.b_sw] += dlog;
            if (use_rule_priors) G[lay.alpha_sw] += dlog * c.feats_eff[t * F_IN + 12];
            for (int k = 0; k < D; ++k) {
                G[lay.w_sw + k] += dlog * yt[k];
                dyt[k] += dlog * w_sw[k];
            }
        }
        if (smp.va_tgt[t] >= 0) {
            float y = smp.va_tgt[t] ? (1.0f - label_smooth) : label_smooth;
            float logit = c.logit_va[t];
            float p = sigmoidf(logit);
            float w_va_eff = w_word * 1.5f;
            float loss = std::max(logit, 0.0f) - logit * y + std::log1p(std::exp(-std::abs(logit)));
            total_loss += w_va_eff * loss;
            float dlog = w_va_eff * (p - y);
            G[lay.b_va] += dlog;
            if (use_rule_priors) G[lay.alpha_va] += dlog * c.feats_eff[t * F_IN + 13];
            for (int k = 0; k < D; ++k) {
                G[lay.w_va + k] += dlog * yt[k];
                dyt[k] += dlog * w_va[k];
            }
        }
    }

    // Final LN backward
    std::vector<float> dh(L * D, 0.0f);
    ln_bwd(c.yf_xn.data(), c.yf_inv.data(), P + lay.lnf_g, dyf.data(),
           dh.data(), G + lay.lnf_g, G + lay.lnf_b, L);

    // Scratch buffers for block backward
    std::vector<float> d_tmp(L * D), d_u(L * D), d_ff1(L * DFF), d_ff1_pre(L * DFF);
    std::vector<float> d_dw_act(L * D), d_dw_pre(L * D);
    std::vector<float> d_ctx(L * D), dQ(L * D), dK(L * D), dV(L * D);
    const float inv_sqrt_dh = 1.0f / std::sqrt(static_cast<float>(DH));

    for (int l = N_LAYERS - 1; l >= 0; --l) {
        const auto& bc = c.blk[l];
        const auto& bo = lay.blk[l];

        // 3c. FFN backward
        for (int idx = 0; idx < L * D; ++idx) d_tmp[idx] = dh[idx] * bc.drop3[idx];
        std::fill(d_ff1.begin(), d_ff1.end(), 0.0f);
        linear_bwd(bc.ff1_act.data(), P + bo.w2, d_tmp.data(),
                   d_ff1.data(), G + bo.w2, G + bo.b2, L, DFF, D);
        for (int idx = 0; idx < L * DFF; ++idx) d_ff1_pre[idx] = d_ff1[idx] * gelu_bwd(bc.ff1_pre[idx]);
        std::fill(d_u.begin(), d_u.end(), 0.0f);
        linear_bwd(bc.u3.data(), P + bo.w1, d_ff1_pre.data(),
                   d_u.data(), G + bo.w1, G + bo.b1, L, D, DFF);
        // Residual into dh (= d(h_mid2))
        ln_bwd(bc.u3_xn.data(), bc.u3_inv.data(), P + bo.ln3_g, d_u.data(),
               dh.data(), G + bo.ln3_g, G + bo.ln3_b, L);

        // 3b. Depthwise Conv + Pointwise backward
        for (int idx = 0; idx < L * D; ++idx) d_tmp[idx] = dh[idx] * bc.drop2[idx];
        std::fill(d_dw_act.begin(), d_dw_act.end(), 0.0f);
        linear_bwd(bc.dw_act.data(), P + bo.w_pw, d_tmp.data(),
                   d_dw_act.data(), G + bo.w_pw, G + bo.b_pw, L, D, D);
        for (int idx = 0; idx < L * D; ++idx) d_dw_pre[idx] = d_dw_act[idx] * gelu_bwd(bc.dw_pre[idx]);

        std::fill(d_u.begin(), d_u.end(), 0.0f);
        const float* w_dw = P + bo.w_dw;
        float* gw_dw = G + bo.w_dw;
        float* gb_dw = G + bo.b_dw;
        for (int t = 0; t < L; ++t) {
            const float* dpre = d_dw_pre.data() + t * D;
            for (int k = 0; k < D; ++k) gb_dw[k] += dpre[k];
            for (int ko = 0; ko < K_CONV; ++ko) {
                int src = t + ko - PAD_CONV;
                if (src < 0 || src >= L) continue;
                const float* us = bc.u2.data() + src * D;
                float* dus = d_u.data() + src * D;
                const float* wk = w_dw + ko * D;
                float* gwk = gw_dw + ko * D;
                for (int k = 0; k < D; ++k) {
                    gwk[k] += dpre[k] * us[k];
                    dus[k] += dpre[k] * wk[k];
                }
            }
        }
        ln_bwd(bc.u2_xn.data(), bc.u2_inv.data(), P + bo.ln2_g, d_u.data(),
               dh.data(), G + bo.ln2_g, G + bo.ln2_b, L);

        // 3a. MHA backward
        for (int idx = 0; idx < L * D; ++idx) d_tmp[idx] = dh[idx] * bc.drop1[idx];
        std::fill(d_ctx.begin(), d_ctx.end(), 0.0f);
        linear_bwd(bc.ctx.data(), P + bo.wo, d_tmp.data(),
                   d_ctx.data(), G + bo.wo, G + bo.bo, L, D, D);

        std::fill(dQ.begin(), dQ.end(), 0.0f);
        std::fill(dK.begin(), dK.end(), 0.0f);
        std::fill(dV.begin(), dV.end(), 0.0f);
        std::vector<float> d_att(L);

        for (int hd = 0; hd < H; ++hd) {
            int h_off = hd * DH;
            for (int i = 0; i < L; ++i) {
                const float* dci = d_ctx.data() + i * D + h_off;
                const float* att = bc.attn.data() + (hd * L + i) * L;
                float dot_da_a = 0.0f;
                for (int j = 0; j < L; ++j) {
                    const float* vj = bc.V.data() + j * D + h_off;
                    float* dvj = dV.data() + j * D + h_off;
                    float aij = att[j];
                    float da = 0.0f;
                    for (int k = 0; k < DH; ++k) {
                        da += dci[k] * vj[k];
                        dvj[k] += aij * dci[k];
                    }
                    d_att[j] = da;
                    dot_da_a += da * aij;
                }
                const float* qi = bc.Q.data() + i * D + h_off;
                float* dqi = dQ.data() + i * D + h_off;
                for (int j = 0; j < L; ++j) {
                    float ds = att[j] * (d_att[j] - dot_da_a) * inv_sqrt_dh;
                    const float* kj = bc.K.data() + j * D + h_off;
                    float* dkj = dK.data() + j * D + h_off;
                    for (int k = 0; k < DH; ++k) {
                        dqi[k] += ds * kj[k];
                        dkj[k] += ds * qi[k];
                    }
                }
            }
        }

        std::fill(d_u.begin(), d_u.end(), 0.0f);
        linear_bwd(bc.u1.data(), P + bo.wq, dQ.data(), d_u.data(), G + bo.wq, G + bo.bq, L, D, D);
        linear_bwd(bc.u1.data(), P + bo.wk, dK.data(), d_u.data(), G + bo.wk, G + bo.bk, L, D, D);
        linear_bwd(bc.u1.data(), P + bo.wv, dV.data(), d_u.data(), G + bo.wv, G + bo.bv, L, D, D);
        ln_bwd(bc.u1_xn.data(), bc.u1_inv.data(), P + bo.ln1_g, d_u.data(),
               dh.data(), G + bo.ln1_g, G + bo.ln1_b, L);
    }

    // 2. Stem LN0 + Conv1D backward
    std::vector<float> d_stem_sum(L * D, 0.0f);
    ln_bwd(c.h0_xn.data(), c.h0_inv.data(), P + lay.ln0_g, dh.data(),
           d_stem_sum.data(), G + lay.ln0_g, G + lay.ln0_b, L);

    std::vector<float> dx0(d_stem_sum);  // residual path from x0
    std::vector<float> d_stem_pre(L * D);
    for (int idx = 0; idx < L * D; ++idx) d_stem_pre[idx] = d_stem_sum[idx] * gelu_bwd(c.stem_pre[idx]);

    const float* w_stem = P + lay.w_stem;
    float* gw_stem = G + lay.w_stem;
    float* gb_stem = G + lay.b_stem;
    for (int t = 0; t < L; ++t) {
        const float* dpre = d_stem_pre.data() + t * D;
        for (int o = 0; o < D; ++o) gb_stem[o] += dpre[o];
        for (int ko = 0; ko < K_CONV; ++ko) {
            int src = t + ko - PAD_CONV;
            if (src < 0 || src >= L) continue;
            const float* xs = c.x0.data() + src * D;
            float* dxs = dx0.data() + src * D;
            const float* wk = w_stem + ko * (D * D);
            float* gwk = gw_stem + ko * (D * D);
            for (int i = 0; i < D; ++i) {
                float xi = xs[i];
                const float* wi = wk + i * D;
                float* gwi = gwk + i * D;
                float acc = 0.0f;
                for (int o = 0; o < D; ++o) {
                    float dpo = dpre[o];
                    acc += dpo * wi[o];
                    gwi[o] += xi * dpo;
                }
                dxs[i] += acc;
            }
        }
    }

    // 1. Embeddings + Feature projection backward
    for (int t = 0; t < L; ++t) {
        int cid = std::min<int>(smp.char_ids[t], VOCAB - 1);
        int ps = std::min(t, MAX_POS - 1);
        int pe = std::min(L - 1 - t, MAX_POS - 1);
        const float* dx = dx0.data() + t * D;
        float* gec = G + lay.e_char + cid * D;
        float* geps = G + lay.e_pos_s + ps * D;
        float* gepe = G + lay.e_pos_e + pe * D;
        for (int k = 0; k < D; ++k) {
            gec[k] += dx[k];
            geps[k] += dx[k];
            gepe[k] += dx[k];
        }
    }
    std::vector<float> dummy_df(L * F_IN, 0.0f);
    linear_bwd(c.feats_eff.data(), P + lay.w_feat, dx0.data(),
               dummy_df.data(), G + lay.w_feat, G + lay.b_feat, L, F_IN, D);

    return total_loss;
}

static void init_weights(const ModelLayout& lay, std::vector<float>& P, bool use_rule_priors, uint32_t seed) {
    P.assign(lay.total_params, 0.0f);
    std::mt19937 rng(seed);
    auto init_unif = [&](size_t off, size_t sz, float lim) {
        std::uniform_real_distribution<float> dist(-lim, lim);
        for (size_t i = 0; i < sz; ++i) P[off + i] = dist(rng);
    };
    auto init_const = [&](size_t off, size_t sz, float val) {
        for (size_t i = 0; i < sz; ++i) P[off + i] = val;
    };

    init_unif(lay.e_char,  VOCAB * D, 0.06f);
    init_unif(lay.e_pos_s, MAX_POS * D, 0.04f);
    init_unif(lay.e_pos_e, MAX_POS * D, 0.04f);
    init_unif(lay.w_feat,  F_IN * D, std::sqrt(6.0f / (F_IN + D)));
    init_unif(lay.w_stem,  K_CONV * D * D, std::sqrt(6.0f / (K_CONV * D + D)) * 0.5f);
    init_const(lay.ln0_g,  D, 1.0f);

    float res_scale = 1.0f / std::sqrt(2.0f * N_LAYERS);
    for (int l = 0; l < N_LAYERS; ++l) {
        const auto& b = lay.blk[l];
        init_const(b.ln1_g, D, 1.0f);
        init_unif(b.wq, D * D, std::sqrt(6.0f / (2 * D)));
        init_unif(b.wk, D * D, std::sqrt(6.0f / (2 * D)));
        init_unif(b.wv, D * D, std::sqrt(6.0f / (2 * D)));
        init_unif(b.wo, D * D, std::sqrt(6.0f / (2 * D)) * res_scale);

        init_const(b.ln2_g, D, 1.0f);
        init_unif(b.w_dw, K_CONV * D, std::sqrt(6.0f / (K_CONV + 1)));
        init_unif(b.w_pw, D * D, std::sqrt(6.0f / (2 * D)) * res_scale);

        init_const(b.ln3_g, D, 1.0f);
        init_unif(b.w1, D * DFF, std::sqrt(6.0f / (D + DFF)));
        init_unif(b.w2, DFF * D, std::sqrt(6.0f / (DFF + D)) * res_scale);
    }
    init_const(lay.lnf_g, D, 1.0f);
    if (use_rule_priors) {
        // Zero-init residual head: starts exactly at rule-engine baseline and climbs cleanly!
        init_const(lay.w_sw, D, 0.0f);
        init_const(lay.w_va, D, 0.0f);
        P[lay.alpha_sw] = 2.5f;
        P[lay.alpha_va] = 2.5f;
    } else {
        init_unif(lay.w_sw, D, std::sqrt(6.0f / (D + 1)) * 0.5f);
        init_unif(lay.w_va, D, std::sqrt(6.0f / (D + 1)) * 0.5f);
        P[lay.alpha_sw] = 0.0f;
        P[lay.alpha_va] = 0.0f;
    }
}

struct EvalMetrics {
    int total_words = 0;
    int exact_words = 0;
    int bw_equiv_words = 0;
    int rule_exact_words = 0;
    int sw_total = 0, sw_ok = 0;
    int va_total = 0, va_ok = 0;
    float avg_loss = 0.0f;
};

static EvalMetrics evaluate(
    const ModelLayout& lay,
    const float* P,
    const std::vector<Sample>& ds,
    bool use_rule_priors,
    float sw_margin = 0.0f,
    float va_margin = 0.0f
) {
    EvalMetrics m;
    m.total_words = static_cast<int>(ds.size());
    int n_threads = 1;
#ifdef _OPENMP
    n_threads = omp_get_max_threads();
#endif
    std::vector<EvalMetrics> tm(n_threads);

#pragma omp parallel
    {
        int tid = 0;
#ifdef _OPENMP
        tid = omp_get_thread_num();
#endif
        ForwardCache cache;
        auto& loc = tm[tid];
#pragma omp for schedule(dynamic, 32)
        for (int idx = 0; idx < static_cast<int>(ds.size()); ++idx) {
            const auto& smp = ds[idx];
            forward_sample(lay, P, smp, use_rule_priors, 0.0f, nullptr, cache);
            bool word_exact = true;
            bool word_bw_ok = true;
            bool rule_exact = true;
            for (int t = 0; t < smp.L; ++t) {
                if (smp.sw_tgt[t] >= 0) {
                    loc.sw_total++;
                    float logit = cache.logit_sw[t];
                    int pred = (logit >= 0.0f) ? 1 : 0;
                    if (sw_margin > 0.0f && pred != smp.r_sw[t] && std::abs(logit) < sw_margin) {
                        pred = smp.r_sw[t];
                    }
                    if (pred == smp.sw_tgt[t]) loc.sw_ok++;
                    else { word_exact = false; word_bw_ok = false; }
                    if (smp.r_sw[t] != smp.sw_tgt[t]) rule_exact = false;
                    float y = static_cast<float>(smp.sw_tgt[t]);
                    loc.avg_loss += std::max(logit, 0.0f) - logit * y + std::log1p(std::exp(-std::abs(logit)));
                }
                if (smp.va_tgt[t] >= 0) {
                    loc.va_total++;
                    float logit = cache.logit_va[t];
                    int pred = (logit >= 0.0f) ? 1 : 0;
                    if (va_margin > 0.0f && pred != smp.r_va[t] && std::abs(logit) < va_margin) {
                        pred = smp.r_va[t];
                    }
                    if (pred == smp.va_tgt[t]) loc.va_ok++;
                    else { word_exact = false; }
                    if (smp.r_va[t] != smp.va_tgt[t]) rule_exact = false;
                }
            }
            if (word_exact) loc.exact_words++;
            if (word_bw_ok) loc.bw_equiv_words++;
            if (rule_exact) loc.rule_exact_words++;
        }
    }
    for (const auto& loc : tm) {
        m.exact_words += loc.exact_words;
        m.bw_equiv_words += loc.bw_equiv_words;
        m.rule_exact_words += loc.rule_exact_words;
        m.sw_total += loc.sw_total;
        m.sw_ok += loc.sw_ok;
        m.va_total += loc.va_total;
        m.va_ok += loc.va_ok;
        m.avg_loss += loc.avg_loss;
    }
    if (m.sw_total > 0) m.avg_loss /= m.sw_total;
    return m;
}

static void load_model(const std::string& path, const ModelLayout& lay, std::vector<float>& P) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        std::cerr << "ERROR: cannot read " << path << "\n";
        std::exit(1);
    }
    char magic[8];
    f.read(magic, 8);
    if (std::memcmp(magic, "NSPC_NT1", 8) != 0) {
        std::cerr << "ERROR: bad magic in " << path << "\n";
        std::exit(1);
    }
    uint32_t hdr[10];
    f.read(reinterpret_cast<char*>(hdr), sizeof(hdr));
    uint32_t n_tensors = 0;
    f.read(reinterpret_cast<char*>(&n_tensors), 4);
    if (n_tensors != lay.tensors.size()) {
        std::cerr << "ERROR: tensor count mismatch\n";
        std::exit(1);
    }
    P.assign(lay.total_params, 0.0f);
    for (const auto& tr : lay.tensors) {
        uint8_t qflag = 0;
        uint32_t sz = 0;
        f.read(reinterpret_cast<char*>(&qflag), 1);
        f.read(reinterpret_cast<char*>(&sz), 4);
        if (sz != tr.size) {
            std::cerr << "ERROR: tensor size mismatch on " << tr.name << "\n";
            std::exit(1);
        }
        if (qflag) {
            float scale = 1.0f;
            f.read(reinterpret_cast<char*>(&scale), 4);
            std::vector<int8_t> qbuf(sz);
            f.read(reinterpret_cast<char*>(qbuf.data()), sz);
            for (size_t i = 0; i < sz; ++i) P[tr.offset + i] = static_cast<float>(qbuf[i]) * scale;
        } else {
            f.read(reinterpret_cast<char*>(P.data() + tr.offset), sz * sizeof(float));
        }
    }
}

static void save_model(
    const std::string& path,
    const ModelLayout& lay,
    const std::vector<float>& P,
    bool use_rule_priors,
    bool quantize_int8
) {
    std::ofstream f(path, std::ios::binary);
    if (!f) {
        std::cerr << "ERROR: cannot write " << path << "\n";
        std::exit(1);
    }
    f.write("NSPC_NT1", 8);
    uint32_t hdr[10] = {
        1u,
        static_cast<uint32_t>(D),
        static_cast<uint32_t>(H),
        static_cast<uint32_t>(DFF),
        static_cast<uint32_t>(N_LAYERS),
        static_cast<uint32_t>(K_CONV),
        static_cast<uint32_t>(VOCAB),
        static_cast<uint32_t>(MAX_POS),
        static_cast<uint32_t>(F_IN),
        (use_rule_priors ? 1u : 0u) | (quantize_int8 ? 2u : 0u),
    };
    f.write(reinterpret_cast<const char*>(hdr), sizeof(hdr));
    uint32_t n_tensors = static_cast<uint32_t>(lay.tensors.size());
    f.write(reinterpret_cast<const char*>(&n_tensors), 4);

    for (const auto& tr : lay.tensors) {
        uint8_t qflag = (quantize_int8 && tr.quantize) ? 1 : 0;
        uint32_t sz = static_cast<uint32_t>(tr.size);
        f.write(reinterpret_cast<const char*>(&qflag), 1);
        f.write(reinterpret_cast<const char*>(&sz), 4);
        const float* src = P.data() + tr.offset;
        if (qflag) {
            float max_abs = 0.0f;
            for (size_t i = 0; i < tr.size; ++i) {
                float a = std::abs(src[i]);
                if (a > max_abs) max_abs = a;
            }
            float scale = (max_abs > 1e-12f) ? (max_abs / 127.0f) : 1.0f;
            f.write(reinterpret_cast<const char*>(&scale), 4);
            std::vector<int8_t> qbuf(tr.size);
            float inv_s = 1.0f / scale;
            for (size_t i = 0; i < tr.size; ++i) {
                int v = static_cast<int>(std::lround(src[i] * inv_s));
                qbuf[i] = static_cast<int8_t>(std::max(-127, std::min(127, v)));
            }
            f.write(reinterpret_cast<const char*>(qbuf.data()), tr.size);
        } else {
            f.write(reinterpret_cast<const char*>(src), tr.size * sizeof(float));
        }
    }
}

static std::vector<float> simulate_int8_roundtrip(const ModelLayout& lay, const std::vector<float>& P) {
    std::vector<float> Q = P;
    for (const auto& tr : lay.tensors) {
        if (!tr.quantize) continue;
        float max_abs = 0.0f;
        for (size_t i = 0; i < tr.size; ++i) max_abs = std::max(max_abs, std::abs(P[tr.offset + i]));
        float scale = (max_abs > 1e-12f) ? (max_abs / 127.0f) : 1.0f;
        float inv_s = 1.0f / scale;
        for (size_t i = 0; i < tr.size; ++i) {
            int v = static_cast<int>(std::lround(P[tr.offset + i] * inv_s));
            v = std::max(-127, std::min(127, v));
            Q[tr.offset + i] = static_cast<float>(v) * scale;
        }
    }
    return Q;
}

static void run_grad_check(const ModelLayout& lay, const Sample& smp, bool use_rule_priors) {
    std::vector<float> P;
    init_weights(lay, P, use_rule_priors, 123);
    std::vector<float> G(lay.total_params, 0.0f);
    ForwardCache c;
    forward_sample(lay, P.data(), smp, use_rule_priors, 0.0f, nullptr, c);
    backward_sample(lay, P.data(), smp, use_rule_priors, 0.0f, c, G.data());

    std::mt19937 rng(777);
    double max_rel = 0.0;
    int checked = 0;
    const float eps = 3e-3f;
    for (const auto& tr : lay.tensors) {
        size_t idx = tr.offset + (rng() % tr.size);
        float orig = P[idx];
        P[idx] = orig + eps;
        forward_sample(lay, P.data(), smp, use_rule_priors, 0.0f, nullptr, c);
        std::vector<float> Gtmp(lay.total_params, 0.0f);
        float lp = backward_sample(lay, P.data(), smp, use_rule_priors, 0.0f, c, Gtmp.data());

        P[idx] = orig - eps;
        forward_sample(lay, P.data(), smp, use_rule_priors, 0.0f, nullptr, c);
        std::fill(Gtmp.begin(), Gtmp.end(), 0.0f);
        float lm = backward_sample(lay, P.data(), smp, use_rule_priors, 0.0f, c, Gtmp.data());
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
    std::printf("GRAD CHECK (%d tensors sampled): max_rel_err = %.6f %s\n",
                checked, max_rel, (max_rel < 2e-2 ? "PASS" : "FAIL"));
    if (max_rel >= 2e-2) std::exit(2);
}

int main(int argc, char** argv) {
    std::string train_path = "/tmp/nspc_neural_data/train_eval.bin";
    std::string val_path   = "/tmp/nspc_neural_data/val_gold.bin";
    std::string test_gold_path   = "/tmp/nspc_neural_data/test_gold.bin";
    std::string test_unseen_path = "/tmp/nspc_neural_data/test_unseen.bin";
    std::string out_fp32 = "/tmp/nspc_neural_fp32.bin";
    std::string out_int8 = "/tmp/nspc_neural_int8.bin";
    std::string load_path = "";
    int epochs = 10;
    int batch_size = 64;
    float lr_max = 2.0e-3f;
    float lr_min = 5.0e-5f;
    float wd = 2.0e-3f;
    float dropout = 0.12f;
    float label_smooth = 0.01f;
    bool use_rule_priors = true;
    bool do_grad_check = false;
    bool eval_only = false;
    bool use_ema = false;
    uint32_t seed = 20261206;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--train" && i + 1 < argc) train_path = argv[++i];
        else if (a == "--val" && i + 1 < argc) val_path = argv[++i];
        else if (a == "--test-gold" && i + 1 < argc) test_gold_path = argv[++i];
        else if (a == "--test-unseen" && i + 1 < argc) test_unseen_path = argv[++i];
        else if (a == "--out-fp32" && i + 1 < argc) out_fp32 = argv[++i];
        else if (a == "--out-int8" && i + 1 < argc) out_int8 = argv[++i];
        else if (a == "--load" && i + 1 < argc) load_path = argv[++i];
        else if (a == "--epochs" && i + 1 < argc) epochs = std::atoi(argv[++i]);
        else if (a == "--batch" && i + 1 < argc) batch_size = std::atoi(argv[++i]);
        else if (a == "--lr" && i + 1 < argc) lr_max = std::atof(argv[++i]);
        else if (a == "--lr-min" && i + 1 < argc) lr_min = std::atof(argv[++i]);
        else if (a == "--wd" && i + 1 < argc) wd = std::atof(argv[++i]);
        else if (a == "--dropout" && i + 1 < argc) dropout = std::atof(argv[++i]);
        else if (a == "--ls" && i + 1 < argc) label_smooth = std::atof(argv[++i]);
        else if (a == "--ema" && i + 1 < argc) use_ema = (std::atoi(argv[++i]) != 0);
        else if (a == "--no-rule-priors") use_rule_priors = false;
        else if (a == "--grad-check") do_grad_check = true;
        else if (a == "--eval-only") eval_only = true;
        else if (a == "--seed" && i + 1 < argc) seed = static_cast<uint32_t>(std::atoi(argv[++i]));
    }

    ModelLayout lay;
    std::printf("NSPC-Transformer v1: D=%d H=%d DFF=%d LAYERS=%d K=%d | total_params=%zu | mode=%s\n",
                D, H, DFF, N_LAYERS, K_CONV, lay.total_params,
                use_rule_priors ? "HYBRID (chars+rule_priors)" : "PURE_NEURAL (chars_only)");

    auto val_ds   = load_dataset(val_path);
    auto test_g   = load_dataset(test_gold_path);
    auto test_u   = load_dataset(test_unseen_path);
    std::vector<Sample> train_ds;
    if (!eval_only) train_ds = load_dataset(train_path);
    std::printf("Loaded train=%zu, val=%zu, test_gold=%zu, test_unseen=%zu\n",
                train_ds.size(), val_ds.size(), test_g.size(), test_u.size());

    if (do_grad_check) {
        size_t pick = 0;
        for (size_t i = 0; i < val_ds.size(); ++i) {
            bool has_va = false, has_sw = false;
            for (int t = 0; t < val_ds[i].L; ++t) {
                if (val_ds[i].va_tgt[t] >= 0) has_va = true;
                if (val_ds[i].sw_tgt[t] >= 0) has_sw = true;
            }
            if (has_va && has_sw) { pick = i; break; }
        }
        run_grad_check(lay, val_ds[pick], use_rule_priors);
    }

    // Print Rule-Only baseline first
    {
        std::vector<float> dummy(lay.total_params, 0.0f);
        auto mg = evaluate(lay, dummy.data(), test_g, use_rule_priors);
        auto mu = evaluate(lay, dummy.data(), test_u, use_rule_priors);
        std::printf("RULE-ONLY BASELINE -> test_gold=%d/%d (%.2f%%), test_unseen=%d/%d (%.2f%%)\n",
                    mg.rule_exact_words, mg.total_words, 100.0 * mg.rule_exact_words / mg.total_words,
                    mu.rule_exact_words, mu.total_words, 100.0 * mu.rule_exact_words / mu.total_words);
    }

    std::vector<float> P;
    if (!load_path.empty()) {
        load_model(load_path, lay, P);
        std::printf("Warm-started from %s\n", load_path.c_str());
    } else {
        init_weights(lay, P, use_rule_priors, seed);
    }
    std::vector<float> best_P = P;
    auto mv0 = evaluate(lay, P.data(), val_ds, use_rule_priors, 0.5f, 1.75f);
    float best_val_score = -1e9f;
    std::printf("Init val_word=%.2f%% (%d/%d) val_loss=%.4f\n",
                100.0f * mv0.exact_words / std::max(1, mv0.total_words), mv0.exact_words, mv0.total_words, mv0.avg_loss);
    if (eval_only) epochs = 0;

    // Weight-decay mask (apply WD only to 2D/3D weights, not biases/LayerNorm)
    std::vector<uint8_t> wd_mask(lay.total_params, 0);
    for (const auto& tr : lay.tensors) {
        if (tr.quantize) std::fill(wd_mask.begin() + tr.offset, wd_mask.begin() + tr.offset + tr.size, 1);
    }

    // AdamW state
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

    // SWA / EMA running average of weights over the final half of epochs
    std::vector<float> ema_P = P;
    int ema_count = 0;

    for (int ep = 1; ep <= epochs; ++ep) {
        std::shuffle(order.begin(), order.end(), shuf_rng);
        double ep_loss = 0.0;
        double ep_weight = 0.0;

        for (int b0 = 0; b0 < static_cast<int>(train_ds.size()); b0 += batch_size) {
            int b1 = std::min(b0 + batch_size, static_cast<int>(train_ds.size()));
            global_step++;

            // Learning rate: linear warmup + cosine decay
            float lr;
            if (global_step <= warmup_steps) {
                lr = lr_max * (static_cast<float>(global_step) / std::max(1, warmup_steps));
            } else {
                float prog = static_cast<float>(global_step - warmup_steps) /
                             std::max(1, total_steps - warmup_steps);
                lr = lr_min + 0.5f * (lr_max - lr_min) * (1.0f + std::cos(3.14159265f * prog));
            }

            double batch_loss = 0.0;
            double batch_w = 0.0;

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
                    forward_sample(lay, P.data(), smp, use_rule_priors, dropout, &rng, cache);
                    batch_loss += backward_sample(lay, P.data(), smp, use_rule_priors, label_smooth, cache, G.data());
                    batch_w += smp.weight;
                }
            }

            ep_loss += batch_loss;
            ep_weight += batch_w;

            // Reduce gradients into thread 0 buffer and normalize by batch weight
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

            // AdamW update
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

        if (use_ema && ep >= std::max(2, epochs / 2)) {
            ema_count++;
            float alpha = 1.0f / static_cast<float>(ema_count);
            for (size_t i = 0; i < lay.total_params; ++i) {
                ema_P[i] = (ema_count == 1) ? P[i] : ((1.0f - alpha) * ema_P[i] + alpha * P[i]);
            }
        }

        const auto& eval_P = (use_ema && ema_count > 0) ? ema_P : P;
        auto mv = evaluate(lay, eval_P.data(), val_ds, use_rule_priors, 0.5f, 1.75f);
        float val_acc = 100.0f * mv.exact_words / std::max(1, mv.total_words);
        float sw_acc = 100.0f * mv.sw_ok / std::max(1, mv.sw_total);
        float va_acc = 100.0f * mv.va_ok / std::max(1, mv.va_total);
        // Select by lowest calibrated validation loss (300-word val_acc has 0.33% step noise)
        float sel_score = -mv.avg_loss;
        bool is_best = sel_score > best_val_score;
        if (is_best) {
            best_val_score = sel_score;
            best_P = eval_P;
            save_model(out_fp32, lay, best_P, use_rule_priors, false);
            save_model(out_int8, lay, best_P, use_rule_priors, true);
        }
        std::printf("Epoch %2d/%d | tr_loss=%.4f | val_word=%.2f%% (%d/%d) sw=%.2f%% va=%.2f%% val_loss=%.4f%s\n",
                    ep, epochs, ep_loss / std::max(1.0, ep_weight),
                    val_acc, mv.exact_words, mv.total_words, sw_acc, va_acc, mv.avg_loss,
                    is_best ? "  *BEST*" : "");
        std::fflush(stdout);
    }

    // Calibrate confidence override margin strictly on val_gold (never on test sets!)
    // Keep VA margin >= 1.75 to preserve 99.8%+ Standard Nepali V9 VA precision.
    float best_margin = 0.0f;
    const float va_m_fixed = 1.75f;
    if (use_rule_priors) {
        int best_vok = -1;
        for (float m : {0.0f, 0.25f, 0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 1.75f, 2.0f, 2.5f, 3.0f}) {
            auto mv = evaluate(lay, best_P.data(), val_ds, use_rule_priors, m, va_m_fixed);
            if (eval_only) {
                auto mg = evaluate(lay, best_P.data(), test_g, use_rule_priors, m, va_m_fixed);
                auto mu = evaluate(lay, best_P.data(), test_u, use_rule_priors, m, va_m_fixed);
                std::printf("  margin=%.2f | val_gold=%d/%d (%.2f%%) | test_gold=%d/%d (%.2f%%) | test_unseen=%d/%d (%.2f%%, bw=%.2f%%)\n",
                            m, mv.exact_words, mv.total_words, 100.0 * mv.exact_words / mv.total_words,
                            mg.exact_words, mg.total_words, 100.0 * mg.exact_words / mg.total_words,
                            mu.exact_words, mu.total_words, 100.0 * mu.exact_words / mu.total_words,
                            100.0 * mu.bw_equiv_words / mu.total_words);
            }
            if (mv.exact_words >= best_vok) {
                best_vok = mv.exact_words;
                best_margin = m;
            }
        }
        std::printf("Val-calibrated override margin = %.2f (va_m=%.2f, val_gold=%d/%d = %.2f%%)\n",
                    best_margin, va_m_fixed, best_vok, static_cast<int>(val_ds.size()),
                    100.0 * best_vok / std::max<size_t>(1, val_ds.size()));
    }

    // Final evaluation on strict held-out test_gold and test_unseen!
    auto mg_fp32 = evaluate(lay, best_P.data(), test_g, use_rule_priors, 0.0f, va_m_fixed);
    auto mu_fp32 = evaluate(lay, best_P.data(), test_u, use_rule_priors, 0.0f, va_m_fixed);
    auto mg_cal  = evaluate(lay, best_P.data(), test_g, use_rule_priors, best_margin, va_m_fixed);
    auto mu_cal  = evaluate(lay, best_P.data(), test_u, use_rule_priors, best_margin, va_m_fixed);

    auto int8_P = simulate_int8_roundtrip(lay, best_P);
    auto mg_int8 = evaluate(lay, int8_P.data(), test_g, use_rule_priors, best_margin, va_m_fixed);
    auto mu_int8 = evaluate(lay, int8_P.data(), test_u, use_rule_priors, best_margin, va_m_fixed);

    std::printf("\n==================== FINAL HELD-OUT RESULTS ====================\n");
    std::printf("RULE-ONLY BASELINE:\n");
    std::printf("  test_gold   (500) : %d/%d = %.2f%%\n", mg_fp32.rule_exact_words, mg_fp32.total_words, 100.0 * mg_fp32.rule_exact_words / mg_fp32.total_words);
    std::printf("  test_unseen (8000): %d/%d = %.2f%%\n", mu_fp32.rule_exact_words, mu_fp32.total_words, 100.0 * mu_fp32.rule_exact_words / mu_fp32.total_words);
    std::printf("NEURAL FP32 (raw margin=0.00):\n");
    std::printf("  test_gold   (500) : exact=%d/%d (%.2f%%) | sw=%.2f%% | va=%.2f%%\n",
                mg_fp32.exact_words, mg_fp32.total_words, 100.0 * mg_fp32.exact_words / mg_fp32.total_words,
                100.0 * mg_fp32.sw_ok / mg_fp32.sw_total, 100.0 * mg_fp32.va_ok / std::max(1, mg_fp32.va_total));
    std::printf("  test_unseen (8000): exact=%d/%d (%.2f%%) | bw_equiv=%d/%d (%.2f%%) | sw=%.2f%%\n",
                mu_fp32.exact_words, mu_fp32.total_words, 100.0 * mu_fp32.exact_words / mu_fp32.total_words,
                mu_fp32.bw_equiv_words, mu_fp32.total_words, 100.0 * mu_fp32.bw_equiv_words / mu_fp32.total_words,
                100.0 * mu_fp32.sw_ok / mu_fp32.sw_total);
    std::printf("NEURAL FP32 (val-calibrated margin=%.2f):\n", best_margin);
    std::printf("  test_gold   (500) : exact=%d/%d (%.2f%%) | sw=%.2f%% | va=%.2f%%\n",
                mg_cal.exact_words, mg_cal.total_words, 100.0 * mg_cal.exact_words / mg_cal.total_words,
                100.0 * mg_cal.sw_ok / mg_cal.sw_total, 100.0 * mg_cal.va_ok / std::max(1, mg_cal.va_total));
    std::printf("  test_unseen (8000): exact=%d/%d (%.2f%%) | bw_equiv=%d/%d (%.2f%%) | sw=%.2f%%\n",
                mu_cal.exact_words, mu_cal.total_words, 100.0 * mu_cal.exact_words / mu_cal.total_words,
                mu_cal.bw_equiv_words, mu_cal.total_words, 100.0 * mu_cal.bw_equiv_words / mu_cal.total_words,
                100.0 * mu_cal.sw_ok / mu_cal.sw_total);
    std::printf("NEURAL INT8 (~114 KB quantized, margin=%.2f):\n", best_margin);
    std::printf("  test_gold   (500) : exact=%d/%d (%.2f%%)\n",
                mg_int8.exact_words, mg_int8.total_words, 100.0 * mg_int8.exact_words / mg_int8.total_words);
    std::printf("  test_unseen (8000): exact=%d/%d (%.2f%%) | bw_equiv=%d/%d (%.2f%%)\n",
                mu_int8.exact_words, mu_int8.total_words, 100.0 * mu_int8.exact_words / mu_int8.total_words,
                mu_int8.bw_equiv_words, mu_int8.total_words, 100.0 * mu_int8.bw_equiv_words / mu_int8.total_words);
    std::printf("Learned residual skip alphas: alpha_sw=%.3f, alpha_va=%.3f\n",
                best_P[lay.alpha_sw], best_P[lay.alpha_va]);

    if (!eval_only) {
        save_model(out_fp32, lay, best_P, use_rule_priors, false);
        save_model(out_int8, lay, best_P, use_rule_priors, true);
        std::printf("Saved models: %s & %s\n", out_fp32.c_str(), out_int8.c_str());
    }
    return 0;
}
