"""퀀트 학습 모델 (Q01·04·05·13~17·19~22) — 깃허브 실행에서 학습·예측하고 결과만 드라이브 2_quant/모델_Qxx.csv 로 남김.

python analysis/quant/ml.py --model Q05 [--out out]
결과 파일 줄: 날짜, 종목, 점수 (점수가 클수록 좋음). 날짜 = 2019-01부터 시장 달력의 달마지막 거래일 + 마지막 거래일.
- 2019년 전 자료로만 학습하고(사전학습 모델 Kronos는 학습 없음), 2019년 뒤는 예측만 → 검증이 표본 밖(OOS).
- 판정·검증은 quant.py가 다른 모델과 똑같이 함(같은 시장 안 상위 1/3 매수·하위 1/3 매도, IC·적중률).
자료: 드라이브 가격10년_시가·고가·저가·종가·거래량 (한 실행에 한 번씩만 받음).
"""
import argparse
import base64
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import quant as Q  # noqa: E402

TRAIN_END = pd.Timestamp(Q.OOS) - pd.Timedelta(days=1)
W = 60          # 입력 창(거래일)
H = Q.H         # 맞히는 기간 21거래일


# ---------------- 자료 ----------------
def load():
    import drive as DR
    D = {k: DR.wide(f"가격10년_{k}") for k in ("시가", "고가", "저가", "종가", "거래량")}
    return {"O": D["시가"], "H": D["고가"], "L": D["저가"], "C": D["종가"], "V": D["거래량"]}


def panels(D):
    """시장마다 그 시장 달력으로 자른 OHLCV + 기준 지수"""
    C = D["C"].sort_index()
    cols = Q.stocks(C)
    mk = {}
    for t in cols:
        mk.setdefault(Q.market(t), []).append(t)
    out = {}
    for m, mc in mk.items():
        X = C[mc].dropna(how="all")
        X = X[X.notna().sum(axis=1) >= max(1, X.notna().sum(axis=1).median() * 0.3)]
        P = {k: D[k].reindex(index=X.index, columns=mc).apply(pd.to_numeric, errors="coerce") for k in ("O", "H", "L", "V")}
        P["C"] = X
        b = Q.bench(C, m)
        P["B"] = b.reindex(X.index).ffill() if b is not None else X.mean(axis=1)
        out[m] = P
    return out


def dates(idx):
    """예측할 날: 2019-01부터 달마지막 거래일 + 마지막 거래일"""
    s = idx.to_series()
    me = s.groupby(idx.to_period("M")).max()
    d = sorted(set(me[me >= Q.OOS]) | {idx[-1]})
    return [pd.Timestamp(x) for x in d]


def features(P):
    """종목마다 날 × 특성 5개: 종가 수익률, log(시가/종가), log(고가/종가), log(저가/종가), 거래량 로그 변화"""
    C, O, Hh, L, V = P["C"], P["O"], P["H"], P["L"], P["V"]
    F = np.stack([np.log(C / C.shift(1)).values, np.log(O / C).values, np.log(Hh / C).values, np.log(L / C).values,
                  np.log((V + 1) / (V.shift(1) + 1)).values], axis=-1)          # (날, 종목, 5)
    return np.nan_to_num(np.clip(F, -1, 1)).astype(np.float32), C.notna().values


def label(P):
    """다음 21거래일 기준 대비 로그 초과수익 (날 × 종목)"""
    C, B = P["C"], P["B"]
    y = np.log(C.shift(-H) / C).sub(np.log(B.shift(-H) / B), axis=0)
    return y.values.astype(np.float32)


def windows(F, ok, i):
    """i번째 날까지 W일 창 (종목, W, 5)와 쓸 수 있는 종목 표시. 창은 특성마다 창 안 표준화."""
    x = F[i - W + 1:i + 1].transpose(1, 0, 2)
    good = ok[i - W + 1:i + 1].all(axis=0)
    mu, sd = x.mean(axis=1, keepdims=True), x.std(axis=1, keepdims=True) + 1e-6
    return (x - mu) / sd, good


def cs_z(y):
    s = np.nanstd(y)
    return (y - np.nanmean(y)) / (s if s > 0 else 1)


def train_days(idx, step=5):
    return [i for i in range(W + 30, len(idx) - H) if idx[i] <= TRAIN_END][::step]


def rows(m_out, d, tickers, score):
    return [(f"{d:%Y-%m-%d}", t, float(s)) for t, s in zip(tickers, score) if np.isfinite(s)]


# ---------------- Q05 Kronos (사전학습, 예측만) ----------------
def q05(PS):
    import torch
    sys.path.insert(0, os.environ.get("KRONOS_DIR", "Kronos"))
    from model import Kronos, KronosPredictor, KronosTokenizer
    torch.manual_seed(0)
    tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-2k")   # 12/4: small은 날마다 수 분 → mini(4.1M)로
    mod = Kronos.from_pretrained("NeoQuasar/Kronos-mini")
    pr = KronosPredictor(mod, tok, device="cpu", max_context=512)
    torch.set_num_threads(os.cpu_count() or 2)
    ctx, out = 128, []
    for m, P in PS.items():
        idx = P["C"].index
        ds = dates(idx)
        ds = [d for k, d in enumerate(ds) if k % 3 == 0 or d == ds[-1]]   # 석 달마다 + 마지막 날(계산량, 12/4)
        for d in ds:
            i = idx.get_loc(d)
            if i < ctx:
                continue
            sl = slice(i - ctx + 1, i + 1)
            dfs, xs, ys, tk = [], [], [], []
            fut = pd.Series(pd.bdate_range(idx[i] + pd.Timedelta(days=1), periods=H))
            for t in P["C"].columns:
                df = pd.DataFrame({"open": P["O"][t].iloc[sl].values, "high": P["H"][t].iloc[sl].values,
                                   "low": P["L"][t].iloc[sl].values, "close": P["C"][t].iloc[sl].values,
                                   "volume": P["V"][t].iloc[sl].values})
                if df.isna().any().any() or (df[["open", "high", "low", "close"]] <= 0).any().any():
                    continue
                dfs.append(df)
                xs.append(pd.Series(idx[sl]))
                ys.append(fut)
                tk.append(t)
            if not dfs:
                continue
            t0 = time.time()
            with torch.no_grad():
                res = pr.predict_batch(dfs, xs, ys, pred_len=H, T=1.0, top_p=0.9, sample_count=1, verbose=False)
            sc = [float(np.log(r["close"].iloc[-1] / df["close"].iloc[-1])) for r, df in zip(res, dfs)]
            out += rows(m, d, tk, sc)
            print(f"[Q05] {m} {d:%Y-%m-%d} {len(tk)}종목 {time.time() - t0:.0f}초")
    return out


# ---------------- 공용: 신경망 학습 틀 ----------------
def torch_fit(net, batches, epochs=8, lr=1e-3, loss="mse", adv=0.0):
    """batches: [(x (N,W,5), y (N,))] 날마다 한 묶음(그날 종목 전부). loss='mse'면 횡단면 표준화한 초과수익을 맞힘."""
    import torch
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    rng = np.random.default_rng(0)
    for ep in range(epochs):
        tot = 0.0
        for k in rng.permutation(len(batches)):
            x, y = batches[k]
            x, y = torch.from_numpy(x), torch.from_numpy(y)
            opt.zero_grad()
            if adv:          # Adv-ALSTM: 잠재 표현에 적대적 흔들림을 더한 손실도 함께 (Feng 외 2019)
                p, e = net(x, return_latent=True)
                l1 = net.loss(p, y)
                g = torch.autograd.grad(l1, e, retain_graph=True)[0]
                p2 = net.head(e + adv * g.sign() * e.norm(dim=-1, keepdim=True) / (g.sign().norm(dim=-1, keepdim=True) + 1e-9))
                lo = l1 + net.loss(p2, y)
            else:
                lo = net.loss(net(x), y)
            lo.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 3.0)
            opt.step()
            tot += float(lo)
        print(f"  학습 {ep + 1}/{epochs} 손실 {tot / max(1, len(batches)):.4f}")
    return net


def panel_batches(P, F, ok, Y, days, need_label=True):
    out = []
    for i in days:
        x, good = windows(F, ok, i)
        if need_label:
            y = Y[i]
            good &= np.isfinite(y)
        if good.sum() < 5:
            continue
        yy = cs_z(Y[i][good]).astype(np.float32) if need_label else None
        out.append((x[good].astype(np.float32), yy, np.where(good)[0]))
    return out


def run_net(PS, make, name, epochs=8, adv=0.0, lr=1e-3):
    """시장마다: 2019년 전 매주 표본으로 학습 → 2019년 뒤 달마지막·마지막 날 예측"""
    import torch
    torch.manual_seed(0)
    out = []
    for m, P in PS.items():
        F, ok = features(P)
        Y = label(P)
        idx, tick = P["C"].index, list(P["C"].columns)
        tr = [(x, y) for x, y, _ in panel_batches(P, F, ok, Y, train_days(idx))]
        if len(tr) < 50:
            print(f"[{name}] {m} 학습 표본 부족 {len(tr)}")
            continue
        net = make(len(tick))
        print(f"[{name}] {m} 학습 날 {len(tr)}개")
        torch_fit(net, tr, epochs=epochs, adv=adv, lr=lr)
        net.eval()
        for d in dates(idx):
            i = idx.get_loc(d)
            if i < W + 30:
                continue
            x, good = windows(F, ok, i)
            if good.sum() < 3:
                continue
            with torch.no_grad():
                p = net(torch.from_numpy(x[good].astype(np.float32))).numpy().ravel()
            out += rows(m, d, [tick[j] for j in np.where(good)[0]], p)
    return out


def nets():
    import torch
    import torch.nn as nn

    class Base(nn.Module):
        def loss(self, p, y):
            return ((p.squeeze(-1) - y) ** 2).mean()

    class ALSTM(Base):
        """Adv-ALSTM (Feng 외 2019): LSTM + 시간 어텐션, 잠재 표현에 적대적 흔들림"""
        def __init__(self, h=32):
            super().__init__()
            self.inp = nn.Linear(5, h)
            self.lstm = nn.LSTM(h, h, batch_first=True)
            self.att = nn.Sequential(nn.Linear(h, h), nn.Tanh(), nn.Linear(h, 1, bias=False))
            self.out = nn.Linear(2 * h, 1)

        def head(self, e):
            return self.out(e)

        def forward(self, x, return_latent=False):
            hs, _ = self.lstm(torch.tanh(self.inp(x)))
            a = torch.softmax(self.att(hs), dim=1)
            e = torch.cat([(a * hs).sum(1), hs[:, -1]], dim=-1)
            p = self.out(e)
            return (p, e) if return_latent else p

    class Mixer(Base):
        """StockMixer (Fan·Shen 2024): 지표 섞기 → 시간 섞기(여러 크기) → 종목 섞기(그날 종목끼리, 시장 숨은 상태 거침)"""
        def __init__(self, n=None, h=32, k=8):
            super().__init__()
            self.ind = nn.Sequential(nn.Linear(5, h), nn.GELU(), nn.Linear(h, 5))
            self.tm = nn.ModuleList([nn.Linear(W // s, W // s) for s in (1, 2, 4)])
            self.proj = nn.Linear(5 * (W + W // 2 + W // 4), h)
            self.s1 = nn.Linear(h, k)
            self.out = nn.Linear(2 * h, 1)

        def forward(self, x):
            x = x + self.ind(x)
            zs = []
            for s, f in zip((1, 2, 4), self.tm):
                z = x[:, :W // s * s].reshape(x.shape[0], W // s, s, 5).mean(2)
                zs.append((z + f(z.transpose(1, 2)).transpose(1, 2)).flatten(1))
            e = torch.relu(self.proj(torch.cat(zs, -1)))
            a = self.s1(e)                                 # (N, k)
            mkt = torch.softmax(a, dim=0).transpose(0, 1) @ e   # 종목 → 숨은 시장 상태 k개 (k, h)
            s = torch.softmax(a, dim=1) @ mkt              # 시장 상태 → 종목 (N, h)
            return self.out(torch.cat([e, s], -1))

    class MASTER(Base):
        """MASTER (Li 외 2024): 시장 문(gate) → 종목 안 시간 어텐션 → 종목 사이 어텐션 → 시간 모으기"""
        def __init__(self, n=None, h=32, heads=2):
            super().__init__()
            self.gate = nn.Linear(5 * 2, 5)
            self.inp = nn.Linear(5, h)
            self.pos = nn.Parameter(torch.zeros(1, W, h))
            self.intra = nn.TransformerEncoderLayer(h, heads, 2 * h, dropout=0.1, batch_first=True)
            self.inter = nn.MultiheadAttention(h, heads, batch_first=True)
            self.att = nn.Linear(h, 1)
            self.out = nn.Linear(h, 1)

        def forward(self, x):
            mk = x.mean(0, keepdim=True)[:, -1]                       # 그날 시장 평균 특성(마지막 날)
            mk = torch.cat([mk, x.std(0, keepdim=True)[:, -1]], -1)
            x = x * (5 * torch.softmax(self.gate(mk), -1)).unsqueeze(1)
            z = self.intra(self.inp(x) + self.pos)                   # (N, W, h)
            zt = z.transpose(0, 1)                                    # (W, N, h): 시점마다 종목끼리
            u, _ = self.inter(zt, zt, zt)
            u = (zt + u).transpose(0, 1)
            a = torch.softmax(self.att(u), dim=1)
            return self.out((a * u).sum(1))

    class THGNN(Base):
        """THGNN (Xiang 외 2022): 시간 인코더(GRU) + 상관 그래프 위 어텐션(양·음 관계 따로) → 합침"""
        def __init__(self, n=None, h=32):
            super().__init__()
            self.gru = nn.GRU(5, h, batch_first=True)
            self.pos, self.neg = nn.MultiheadAttention(h, 1, batch_first=True), nn.MultiheadAttention(h, 1, batch_first=True)
            self.mix = nn.Linear(3 * h, h)
            self.out = nn.Linear(h, 1)

        def forward(self, x):
            _, hN = self.gru(x)
            e = hN[-1]                                                # (N, h)
            r = x[:, :, 0]
            r = (r - r.mean(1, keepdim=True)) / (r.std(1, keepdim=True) + 1e-6)
            c = r @ r.T / r.shape[1]                                   # 60일 수익률 상관
            eye = torch.eye(len(e), dtype=torch.bool)
            mp, mn = ~(c > 0.3) & ~eye, ~(c < -0.1) & ~eye     # True = 막음, 자기 자신은 늘 열어 둠
            q = e.unsqueeze(0)
            ap, _ = self.pos(q, q, q, attn_mask=mp)
            an, _ = self.neg(q, q, q, attn_mask=mn)
            z = torch.relu(self.mix(torch.cat([e, ap[0], an[0]], -1)))
            return self.out(z)

    class MomTF(Base):
        """Momentum Transformer (Wood 외 2022): 시간 어텐션으로 포지션(−1~1)을 내고, 손실 = −샤프 비율"""
        def __init__(self, n=None, h=32, heads=2):
            super().__init__()
            self.inp = nn.Linear(5, h)
            self.lstm = nn.LSTM(h, h, batch_first=True)
            self.att = nn.TransformerEncoderLayer(h, heads, 2 * h, dropout=0.1, batch_first=True)
            self.out = nn.Linear(h, 1)

        def loss(self, p, y):
            r = torch.tanh(p.squeeze(-1)) * y
            return -(r.mean() / (r.std() + 1e-6))

        def forward(self, x):
            hs, _ = self.lstm(self.inp(x))
            z = self.att(hs)
            return self.out(z[:, -1])

    return {"ALSTM": ALSTM, "Mixer": Mixer, "MASTER": MASTER, "THGNN": THGNN, "MomTF": MomTF}


def q16(PS):
    return run_net(PS, lambda n: nets()["ALSTM"](), "Q16", adv=0.01)


def q15(PS):
    return run_net(PS, lambda n: nets()["Mixer"](), "Q15")


def q14(PS):
    return run_net(PS, lambda n: nets()["MASTER"](), "Q14", epochs=6)


def q17(PS):
    return run_net(PS, lambda n: nets()["THGNN"](), "Q17")


def q01(PS):
    return run_net(PS, lambda n: nets()["MomTF"](), "Q01", epochs=6)


# ---------------- Q04 차트 그림 CNN (Jiang·Kelly·Xiu 2023, 20일 그림 → 20일 뒤 오를 확률) ----------------
def image(o, h, l, c, v, ma):
    """20일 OHLC 막대 + 이동평균 + 거래량 → 64×60 흑백 그림 (논문 I20 형식)"""
    img = np.zeros((64, 60), dtype=np.float32)
    lo, hi = np.nanmin(l), np.nanmax(h)
    if not np.isfinite(lo) or hi <= lo:
        return None
    y = lambda p: np.clip(((p - lo) / (hi - lo) * 50).astype(int), 0, 50)   # noqa: E731
    vv = np.clip((v / (np.nanmax(v) + 1e-9) * 12).astype(int), 0, 12)
    for k in range(20):
        x = 3 * k
        img[63 - y(np.array([h[k]]))[0]:64 - y(np.array([l[k]]))[0], x + 1] = 1
        img[63 - y(np.array([o[k]]))[0], x] = 1
        img[63 - y(np.array([c[k]]))[0], x + 2] = 1
        if np.isfinite(ma[k]):
            img[63 - y(np.array([ma[k]]))[0], x:x + 3] = 1
        img[64 - vv[k]:64, x + 1] = np.maximum(img[64 - vv[k]:64, x + 1], 1)
    return img[::-1].copy()


def q04(PS):
    import torch
    import torch.nn as nn
    torch.manual_seed(0)

    def imgs(P, i, cols):
        out, keep = [], []
        sl = slice(i - 19, i + 1)
        for j, t in enumerate(cols):
            o, h, l, c, v = (P[k][t].values[sl] for k in ("O", "H", "L", "C", "V"))
            if np.isnan(np.r_[o, h, l, c, v]).any():
                continue
            ma = P["C"][t].rolling(20).mean().values[sl]
            im = image(o, h, l, c, v, ma)
            if im is not None:
                out.append(im)
                keep.append(j)
        return np.array(out, dtype=np.float32), keep

    def block(i, o):
        return nn.Sequential(nn.Conv2d(i, o, (5, 3), padding=(2, 1)), nn.BatchNorm2d(o), nn.LeakyReLU(), nn.MaxPool2d((2, 1)))

    out = []
    for m, P in PS.items():
        idx, cols = P["C"].index, list(P["C"].columns)
        Y = label(P)
        X, T = [], []
        for i in train_days(idx, step=5):
            im, keep = imgs(P, i, cols)
            y = Y[i][keep]
            g = np.isfinite(y)
            if g.sum():
                X.append(im[g])
                T.append((y[g] > 0).astype(np.float32))
        if not X:
            continue
        X, T = torch.from_numpy(np.concatenate(X)[:, None]), torch.from_numpy(np.concatenate(T))
        net = nn.Sequential(block(1, 64), block(64, 128), block(128, 256), nn.Flatten(), nn.Dropout(0.5),
                            nn.Linear(256 * 8 * 60, 1))
        opt = torch.optim.Adam(net.parameters(), lr=1e-5 * 10)
        print(f"[Q04] {m} 학습 그림 {len(X)}장")
        for ep in range(3):
            perm = torch.randperm(len(X))
            tot = 0.0
            for k in range(0, len(X), 128):
                b = perm[k:k + 128]
                opt.zero_grad()
                lo = nn.functional.binary_cross_entropy_with_logits(net(X[b]).squeeze(-1), T[b])
                lo.backward()
                opt.step()
                tot += float(lo) * len(b)
            print(f"  학습 {ep + 1}/3 손실 {tot / len(X):.4f}")
        net.eval()
        for d in dates(idx):
            i = idx.get_loc(d)
            im, keep = imgs(P, i, cols)
            if len(keep) < 3:
                continue
            with torch.no_grad():
                p = torch.sigmoid(net(torch.from_numpy(im[:, None])).squeeze(-1)).numpy()
            out += rows(m, d, [cols[j] for j in keep], p)
    return out


# ---------------- 표 특성 (DoubleEnsemble·JPX·FinRL·AlphaGen 공용, qlib Alpha158 일부) ----------------
def alpha(P):
    """종목마다 날 × 특성. qlib Alpha158의 KBAR·ROC·MA·STD·MAX·MIN·QTLU·RSV·CORR·VMA 묶음(창 5·10·20·60)"""
    C, O, Hh, L, V = P["C"], P["O"], P["H"], P["L"], P["V"]
    f = {"KMID": (C - O) / O, "KLEN": (Hh - L) / O, "KUP": (Hh - np.maximum(O, C)) / O, "KLOW": (np.minimum(O, C) - L) / O}
    r = C / C.shift(1)
    lv = np.log(V + 1)
    for d in (5, 10, 20, 60):
        f[f"ROC{d}"] = C.shift(d) / C
        f[f"MA{d}"] = C.rolling(d).mean() / C
        f[f"STD{d}"] = C.rolling(d).std() / C
        f[f"MAX{d}"] = Hh.rolling(d).max() / C
        f[f"MIN{d}"] = L.rolling(d).min() / C
        f[f"QTLU{d}"] = C.rolling(d).quantile(0.8) / C
        f[f"RSV{d}"] = (C - L.rolling(d).min()) / (Hh.rolling(d).max() - L.rolling(d).min() + 1e-12)
        f[f"CORR{d}"] = C.rolling(d).corr(lv)
        f[f"VMA{d}"] = V.rolling(d).mean() / (V + 1e-12)
        f[f"SUMP{d}"] = (C - C.shift(1)).clip(lower=0).rolling(d).sum() / ((C - C.shift(1)).abs().rolling(d).sum() + 1e-12)
        f[f"BETA{d}"] = (C / C.shift(d) - 1) / d
        f[f"RV{d}"] = np.log(r).rolling(d).std()
    names = list(f)
    A = np.stack([f[k].replace([np.inf, -np.inf], np.nan).values for k in names], axis=-1).astype(np.float32)
    return A, names


def tab(P, A, Y, days):
    X, y, d_ = [], [], []
    for i in days:
        a, t = A[i], Y[i]
        g = np.isfinite(t) & np.isfinite(a).all(1)
        if g.sum() < 5:
            continue
        X.append(a[g])
        y.append(cs_z(t[g]))
        d_.append(np.full(g.sum(), i))
    return np.concatenate(X), np.concatenate(y).astype(np.float32), np.concatenate(d_)


def predict_tab(P, A, fn, m):
    idx, cols = P["C"].index, list(P["C"].columns)
    out = []
    for d in dates(idx):
        i = idx.get_loc(d)
        g = np.isfinite(A[i]).all(1)
        if g.sum() < 3:
            continue
        out += rows(m, d, [cols[j] for j in np.where(g)[0]], fn(A[i][g]))
    return out


def q13(PS):
    """DoubleEnsemble (Zhang 외 2020, qlib DEnsembleModel): LightGBM 6개, 표본 다시 무게 주기(SR) + 특성 고르기(FS)"""
    import lightgbm as lgb
    out = []
    for m, P in PS.items():
        A, names = alpha(P)
        Y = label(P)
        X, y, _ = tab(P, A, Y, train_days(P["C"].index, step=3))
        n, k = len(y), 6
        w = np.ones(n)
        feats = np.arange(X.shape[1])
        models, prm = [], dict(objective="regression", learning_rate=0.05, num_leaves=31, min_data_in_leaf=100,
                               feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, verbose=-1, seed=0)
        loss_hist = []
        for j in range(k):
            mdl = lgb.train(prm, lgb.Dataset(X[:, feats], y, weight=w), num_boost_round=100)
            models.append((mdl, feats.copy()))
            pred = np.mean([mm.predict(X[:, ff]) for mm, ff in models], axis=0)
            # SR: 학습 곡선(같은 모델의 단계별 손실)과 지금 손실로 어려운 표본에 무게 (논문 식, 구간 20개)
            cur = (mdl.predict(X[:, feats]) - y) ** 2
            early = (mdl.predict(X[:, feats], num_iteration=20) - y) ** 2
            loss_hist.append(cur)
            h = (cur - early) / (np.abs(early) + 1e-9)
            score = pd.Series(-h).rank(pct=True).values * 0.5 + pd.Series(-np.mean(loss_hist, 0)).rank(pct=True).values * 0.5
            b = np.minimum((score * 20).astype(int), 19)
            wb = np.array([(b == q).mean() for q in range(20)])
            w = 1.0 / (0.9 ** j * wb[b] + 0.1)
            # FS: 특성을 섞었을 때 손실이 얼마나 느는지로 고름(상위 80%)
            base = np.mean((pred - y) ** 2)
            gain = []
            rng = np.random.default_rng(j)
            for c in range(len(feats)):
                Xs = X[:, feats].copy()
                Xs[:, c] = rng.permutation(Xs[:, c])
                gain.append(np.mean((mdl.predict(Xs) - y) ** 2) - base)
            keep = np.argsort(gain)[::-1][:max(5, int(len(feats) * 0.8))]
            feats = feats[np.sort(keep)]
            print(f"[Q13] {m} 모델 {j + 1}/{k} 표본 {n} 특성 {len(feats)}")
        fn = lambda a: np.mean([mm.predict(a[:, ff]) for mm, ff in models], axis=0)   # noqa: E731
        out += predict_tab(P, A, fn, m)
    return out


def q21(PS):
    """JPX 도쿄증권 예측 대회(2022) 공개 상위 해법 방식: 날마다 종목 순위를 LightGBM 순위 학습(lambdarank)으로"""
    import lightgbm as lgb
    out = []
    for m, P in PS.items():
        A, _ = alpha(P)
        Y = label(P)
        X, y, d_ = tab(P, A, Y, train_days(P["C"].index, step=2))
        rel = np.concatenate([np.minimum((pd.Series(y[d_ == g]).rank(pct=True).values * 30).astype(int), 30)
                              for g in np.unique(d_)])
        grp = [int((d_ == g).sum()) for g in np.unique(d_)]
        mdl = lgb.train(dict(objective="lambdarank", learning_rate=0.05, num_leaves=31, min_data_in_leaf=50,
                             label_gain=list(range(31)), verbose=-1, seed=0),
                        lgb.Dataset(X, rel, group=grp), num_boost_round=300)
        print(f"[Q21] {m} 학습 날 {len(grp)}")
        out += predict_tab(P, A, mdl.predict, m)
    return out


def q19(PS):
    """AlphaGen (Yu 외 2023)의 생각: 공식 알파 여러 개를 만들고, 학습 기간 IC로 고르고 묶음 무게를 맞춤.
    원 논문은 강화학습(PPO)으로 공식을 만들지만, 여기서는 같은 연산자(Ref·Mean·Std·Corr·나누기)로 만든 후보 전부를 평가해 고름."""
    out = []
    for m, P in PS.items():
        A, names = alpha(P)
        Y = label(P)
        X, y, d_ = tab(P, A, Y, train_days(P["C"].index, step=5))
        ics = []
        for c in range(X.shape[1]):
            v = [pd.Series(X[d_ == g, c]).corr(pd.Series(y[d_ == g]), method="spearman") for g in np.unique(d_)]
            ics.append(np.nanmean(v))
        ics = np.nan_to_num(np.array(ics))
        top = np.argsort(-np.abs(ics))[:10]
        Z = X[:, top]
        mu, sd = Z.mean(0), Z.std(0) + 1e-9
        wgt, *_ = np.linalg.lstsq((Z - mu) / sd, y, rcond=None)
        print(f"[Q19] {m} 고른 알파: " + ", ".join(f"{names[c]}(IC {ics[c]:+.3f})" for c in top))
        out += predict_tab(P, A, lambda a: ((a[:, top] - mu) / sd) @ wgt, m)
    return out


def q20(PS):
    """FinRL (Liu 외 2020) 방식: stable-baselines3 PPO 에이전트가 종목 하나를 사고(1)·안 삼(0)을 고름. 보상 = 다음 날 초과수익.
    학습은 2019년 전, 점수 = 산다(1)를 고를 확률."""
    import gymnasium as gym
    from stable_baselines3 import PPO
    out = []
    for m, P in PS.items():
        A, _ = alpha(P)
        C, B = P["C"], P["B"]
        r1 = np.log(C.shift(-1) / C).sub(np.log(B.shift(-1) / B), axis=0).values
        idx = P["C"].index
        tr = [i for i in range(70, len(idx) - 1) if idx[i] <= TRAIN_END]
        Am = np.nan_to_num(np.clip(A, -5, 5))

        class Env(gym.Env):
            observation_space = gym.spaces.Box(-5, 5, (A.shape[2],), np.float32)
            action_space = gym.spaces.Discrete(2)

            def reset(self, seed=None, options=None):
                super().reset(seed=seed)
                self.j = int(self.np_random.integers(A.shape[1]))
                self.k = int(self.np_random.integers(len(tr) - 260))
                self.n = 0
                return Am[tr[self.k], self.j], {}

            def step(self, a):
                i = tr[self.k]
                rw = float(np.nan_to_num(r1[i, self.j])) * 100 * a
                self.k += 1
                self.n += 1
                done = self.n >= 250 or self.k >= len(tr) - 1
                return Am[tr[self.k], self.j], rw, done, False, {}

        ag = PPO("MlpPolicy", Env(), verbose=0, seed=0, n_steps=2048, batch_size=256)
        ag.learn(total_timesteps=200_000)
        print(f"[Q20] {m} 학습 끝")
        import torch

        def fn(a):
            obs = torch.as_tensor(np.nan_to_num(np.clip(a, -5, 5)), dtype=torch.float32)
            with torch.no_grad():
                return ag.policy.get_distribution(obs).distribution.probs[:, 1].numpy()
        out += predict_tab(P, A, fn, m)
    return out


def q22(PS):
    """M6 대회 투자 1등(Catlin)의 AutoTS: 종목마다 여러 시계열 모델 중 검증으로 고른 모델로 21일 뒤 가격 예측 → 예측 수익률."""
    from autots import AutoTS
    out = []
    for m, P in PS.items():
        idx = P["C"].index
        ds = dates(idx)
        ds = [d for k, d in enumerate(ds) if k % 3 == 0 or d == ds[-1]]   # 석 달마다 + 마지막 날(계산량)
        for d in ds:
            i = idx.get_loc(d)
            df = P["C"].iloc[max(0, i - 500):i + 1].dropna(axis=1, thresh=400).ffill()
            df.index = pd.bdate_range(end="2026-01-01", periods=len(df))   # 휴장일 섞인 달력 → 영업일로 줄 세움
            mdl = AutoTS(forecast_length=H, frequency="B", model_list="superfast", ensemble=None, max_generations=2,
                         num_validations=1, validation_method="backwards", n_jobs=2, verbose=0, random_seed=0)
            try:
                fc = mdl.fit(np.log(df)).predict().forecast
            except Exception as e:  # noqa: BLE001
                print(f"[Q22] {m} {d:%Y-%m-%d} 못함 {type(e).__name__}")
                continue
            sc = fc.iloc[-1] - np.log(df.iloc[-1])
            out += rows(m, d, list(sc.index), sc.values)
            print(f"[Q22] {m} {d:%Y-%m-%d} {len(sc)}종목")
    return out


FUNCS = {"Q01": q01, "Q04": q04, "Q05": q05, "Q13": q13, "Q14": q14, "Q15": q15, "Q16": q16, "Q17": q17,
         "Q19": q19, "Q20": q20, "Q21": q21, "Q22": q22}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    PS = panels(load())
    t0 = time.time()
    res = pd.DataFrame(FUNCS[a.model](PS), columns=["날짜", "종목", "점수"])
    print(f"[{a.model}] {len(res)}줄, {time.time() - t0:.0f}초")
    os.makedirs(a.out, exist_ok=True)
    res.to_csv(os.path.join(a.out, f"모델_{a.model}.csv"), index=False, encoding="utf-8-sig")
    if len(res):
        import drive as DR
        DR._call("put", path=f"{Q.DIR}/모델_{a.model}.csv",
                 data=base64.b64encode(res.to_csv(index=False).encode("utf-8-sig")).decode(), mime="text/csv")
        print(f"[드라이브] {Q.DIR}/모델_{a.model}.csv")
    last = res[res["날짜"] == res["날짜"].max()] if len(res) else res
    print(last[last["종목"].isin(["009150.KS", "CIBR"])].to_string(index=False))


if __name__ == "__main__":
    main()
