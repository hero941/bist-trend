"""BIST 100 hisseleri için Yahoo Finance'ten 5 yıllık veri çeker, nominal ve reel
(TÜFE ile arındırılmış) log fiyatlara Perron Model C tipi tek kırılmalı trend
oturtur ve data.json üretir.  Çalıştırma: python scripts/build.py"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
CPI_CSV = ROOT / "data" / "tufe_aylik.csv"
CPI_URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/EN/TCMB%20EN/Main%20Menu/"
           "Statistics/Inflation%20Data")
TICKERS = """AEFES AGHOL AKBNK AKSA AKSEN ALARK ALFAS ALTNY ANSGR ARCLK ASELS ASTOR BERA BIMAS
BINHO BRSAN BRYAT BSOKE BTCIM CANTE CCOLA CIMSA CLEBI CWENE DOAS DOHOL ECILC EGEEN EKGYO ENERY
ENJSA ENKAI EREGL EUPWR FENER FROTO GARAN GESAN GLRMK GOLTS GRSEL GUBRF HALKB HEKTS ISCTR ISMEN
KARSN KCAER KCHOL KONTR KONYA KRDMD KTLEV LMKDC MAVI MGROS MIATK MPARK OBAMS ODAS OTKAR OYAKC
PASEU PETKM PGSUS RALYH REEDR RYGYO SAHOL SASA SAYAS SELEC SISE SKBNK SMRTG SOKM TABGD TAVHL
TCELL THYAO TKFEN TMSN TOASO TSKB TTKOM TTRAK TUKAS TUPRS TURSG ULKER VAKBN VESBE VESTL YEOTK
YKBNK ZOREN DSTKF GRTHO""".split()
TRIM = 0.15          # kırılma aramasında baştan/sondan dışarıda bırakılan pay
MIN_WEEKS = 104      # bundan kısa seriler atlanır


# ---------------------------------------------------------------- veri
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


def update_cpi():
    """TCMB'nin TÜİK TÜFE tablosundan yeni ayları ekler; olmazsa mevcut dosyayla devam."""
    old = pd.read_csv(CPI_CSV, dtype={"ay": str})
    try:
        for tb in pd.read_html(CPI_URL):
            if tb.shape[1] >= 3 and tb.iloc[:, 0].astype(str).str.match(r"^\d{2}-\d{4}$").sum() > 12:
                tb = tb.iloc[:, [0, 2]].dropna()
                tb.columns = ["ay", "aylik_degisim_yuzde"]
                tb = tb[tb["ay"].astype(str).str.match(r"^\d{2}-\d{4}$")]
                tb["ay"] = tb["ay"].str[3:] + "-" + tb["ay"].str[:2]
                tb["aylik_degisim_yuzde"] = pd.to_numeric(tb["aylik_degisim_yuzde"], errors="coerce")
                new = tb[tb["ay"] > old["ay"].max()].dropna()
                if len(new):
                    old = pd.concat([old, new]).sort_values("ay")
                    old.to_csv(CPI_CSV, index=False)
                    print("TÜFE eklendi:", ", ".join(new["ay"]))
                break
    except Exception as e:  # ağ/site sorunu: mevcut dosya kullanılır
        print("TÜFE güncellenemedi, mevcut dosya kullanılıyor:", type(e).__name__)
    return old


def weekly_deflator(dates, cpi):
    """Aylık TÜFE endeksini ayın ortasına yerleştirip haftalara log-doğrusal
    enterpole eder; son yayımlanan aydan sonrası son ayın hızıyla uzatılır.
    Dönüş: her hafta için (son hafta TÜFE / o hafta TÜFE), yani fiyatı
    son haftanın TL'sine çeviren çarpan."""
    m = pd.PeriodIndex(cpi["ay"], freq="M")
    lvl = np.log1p(cpi["aylik_degisim_yuzde"].values / 100).cumsum()
    first = m[0] - 1
    m = m.insert(0, first)
    lvl = np.r_[0.0, lvl]
    x = np.array([(p.start_time + pd.Timedelta(days=14)).value for p in m], dtype=float)
    xt = np.array([d.value for d in dates], dtype=float)
    slope = (lvl[-1] - lvl[-2]) / (x[-1] - x[-2])
    lc = np.interp(xt, x, lvl)
    beyond = xt > x[-1]
    lc[beyond] = lvl[-1] + slope * (xt[beyond] - x[-1])
    return np.exp(lc[-1] - lc), str(cpi["ay"].iloc[-1])


# ---------------------------------------------------------------- model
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


def breakfit(prices, off):
    y = np.log(prices); n = len(y); t = np.arange(n)
    X0 = np.column_stack([np.ones(n), t]); b0, *_ = np.linalg.lstsq(X0, y, rcond=None)
    ssr0 = ((y - X0 @ b0) ** 2).sum()
    best = min(range(int(TRIM * n), int((1 - TRIM) * n)), key=lambda k: fit(y, k)[1])
    b, ssr1, yhat = fit(y, best)
    a1 = (np.exp(52 * b[1]) - 1) * 100
    a2 = (np.exp(52 * (b[1] + b[3])) - 1) * 100
    return dict(f=[round(float(np.exp(v)), 2) for v in yhat], tb=int(off + best),
                a1=round(float(a1), 1), a2=round(float(a2), 1),
                j=round(float((np.exp(b[2]) - 1) * 100), 1),
                F=round(float(((ssr0 - ssr1) / 2) / (ssr1 / (n - 4))), 1),
                k=classify(a1, a2))


def main():
    df = weekly_prices()
    cpi = update_cpi()
    defl, cpi_last = weekly_deflator(df.index, cpi)
    out = []
    for col in df.columns:
        s = df[col].dropna(); s = s[s > 0]
        if len(s) < MIN_WEEKS:
            continue
        off = len(df) - len(s)
        nom = s.values
        real = nom * defl[off:]
        out.append(dict(t=col.replace(".IS", ""), o=off,
                        p=[round(float(v), 2) for v in nom],
                        n=breakfit(nom, off), r=breakfit(real, off)))
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    payload = dict(dates=dates, d=[round(float(v), 5) for v in defl], cpi=cpi_last, s=out)
    (ROOT / "data.json").write_text(json.dumps(payload, separators=(",", ":")))
    print(f"{len(out)} seri yazıldı, son tarih {dates[-1]}, son TÜFE ayı {cpi_last}")
    for m in "nr":
        ks = pd.Series([x[m]["k"] for x in out]).value_counts()
        print(m, dict(ks))


if __name__ == "__main__":
    main()
