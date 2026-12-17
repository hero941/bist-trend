"""BIST 100 hisseleri için Yahoo Finance'ten 5 yıllık veri çeker, Perron Model C
tipi tek kırılmalı trend oturtur ve data.json üretir.  Çalıştırma: python scripts/build.py"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
TICKERS = """AEFES AGHOL AKBNK AKSA AKSEN ALARK ALFAS ALTNY ANSGR ARCLK ASELS ASTOR BERA BIMAS
BINHO BRSAN BRYAT BSOKE BTCIM CANTE CCOLA CIMSA CLEBI CWENE DOAS DOHOL ECILC EGEEN EKGYO ENERY
ENJSA ENKAI EREGL EUPWR FENER FROTO GARAN GESAN GLRMK GOLTS GRSEL GUBRF HALKB HEKTS ISCTR ISMEN
KARSN KCAER KCHOL KONTR KONYA KRDMD KTLEV LMKDC MAVI MGROS MIATK MPARK OBAMS ODAS OTKAR OYAKC
PASEU PETKM PGSUS RALYH REEDR RYGYO SAHOL SASA SAYAS SELEC SISE SKBNK SMRTG SOKM TABGD TAVHL
TCELL THYAO TKFEN TMSN TOASO TSKB TTKOM TTRAK TUKAS TUPRS TURSG ULKER VAKBN VESBE VESTL YEOTK
YKBNK ZOREN DSTKF GRTHO""".split()
TRIM = 0.15          # kırılma aramasında baştan/sondan dışarıda bırakılan pay
MIN_WEEKS = 104      # bundan kısa seriler atlanır


def weekly_prices():
    syms = [t + ".IS" for t in TICKERS] + ["XU100.IS"]
    d = yf.download(syms, period="5y", auto_adjust=True, progress=False)["Close"]
    d = d.dropna(axis=1, how="all")
    # Yahoo'nun düzeltmediği bedelsiz bölünmeler: BIST'te günlük taban %10,
    # tek günde %20'den fazla düşüş bölünme/bedelli kabul edilip geçmiş düzeltilir.
    for c in d.columns:
        if c == "XU100.IS":
            continue
        s = d[c]
        r = s / s.ffill().shift(1)
        for dt, v in r[r < 0.8].items():
            d.loc[d.index < dt, c] *= v
    return d.ffill(limit=5).groupby(pd.Grouper(freq="W-FRI")).tail(1)


def fit(y, tb):
    n = len(y); t = np.arange(n)
    X = np.column_stack([np.ones(n), t, (t > tb).astype(float), np.where(t > tb, t - tb, 0.0)])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b
    return b, r @ r, X @ b


def classify(a1, a2):
    if a1 > 0 > a2: return "Yükselişten düşüşe"
    if a1 < 0 < a2: return "Düşüşten yükselişe"
    if a1 >= 0 and a2 >= 0: return "Trend hızlandı" if a2 > a1 else "Trend yavaşladı"
    return "Düşüş yavaşladı" if a2 > a1 else "Düşüş sertleşti"


def main():
    df = weekly_prices()
    out = []
    for col in df.columns:
        s = df[col].dropna(); s = s[s > 0]
        if len(s) < MIN_WEEKS:
            continue
        y = np.log(s.values); n = len(y); t = np.arange(n)
        X0 = np.column_stack([np.ones(n), t]); b0, *_ = np.linalg.lstsq(X0, y, rcond=None)
        ssr0 = ((y - X0 @ b0) ** 2).sum()
        best = min(range(int(TRIM * n), int((1 - TRIM) * n)), key=lambda k: fit(y, k)[1])
        b, ssr1, yhat = fit(y, best)
        F = ((ssr0 - ssr1) / 2) / (ssr1 / (n - 4))
        a1 = (np.exp(52 * b[1]) - 1) * 100
        a2 = (np.exp(52 * (b[1] + b[3])) - 1) * 100
        off = len(df) - n
        out.append(dict(
            t=col.replace(".IS", ""), o=off,
            p=[round(float(v), 2) for v in s.values],
            f=[round(float(np.exp(v)), 2) for v in yhat],
            tb=int(off + best), a1=round(float(a1), 1), a2=round(float(a2), 1),
            j=round(float((np.exp(b[2]) - 1) * 100), 1), F=round(float(F), 1),
            k=classify(a1, a2)))
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    (ROOT / "data.json").write_text(json.dumps(dict(dates=dates, s=out), separators=(",", ":")))
    print(f"{len(out)} seri yazıldı, son tarih {dates[-1]}")


if __name__ == "__main__":
    main()
