"""Teoria 2: seguir tendência com stop móvel, no estilo descrito pelo usuário (BTC e ETH, perpétuo, candles de 1 h).

Fontes: Moskowitz, Ooi & Pedersen 2012, "Time series momentum", J. Financial Economics 104(2); para cripto,
Liu & Tsyvinski 2021, Review of Financial Studies 34(6).

Registrado antes de rodar (12 configurações = 3 entradas x 2 saídas x 2 modos; nada ajustado aos dados):
  Entradas (sinal no fechamento do candle, ordem na abertura do seguinte; venda = espelho):
    E1 médias: fechamento > MM200 e MM20 cruza acima da MM50.
    E2 candle+volume: fechamento > MM20 > MM50, candle de alta fechando no quarto superior, volume > 2x a média
       de 20, RSI14 entre 50 e 70.
    E3 RSI: fechamento > MM200 e RSI14 cruza 30 para cima.
  Saídas: X1 stop inicial de 7% que sobe mantendo 7% abaixo do topo desde a entrada; X2 = X1 + limite de 8 horas.
  Modos: só compra; compra e venda. Uma posição por vez, 1x, capital reinvestido.
  Custos: 0,06% por ponta (taker + slippage) e funding durante a posição.
Controle: mesmas saídas e mesma proporção de compras, com entradas aleatórias (100 sorteios, mesma frequência).
Passa se, em BTC E ETH: resultado acima de 95% dos sorteios, positivo em 2020-22 e em 2023-26, e DSR > 0,95.
Período 2020-02..2026-06 (jul–out 2026 não é lido).

    ~/.local/share/wow-voz/venv/bin/python -I ncm/tendencia.py [--selftest]
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import agregados as ag  # noqa: E402
import carry as c  # noqa: E402
from dados_binance import RAW, meses  # noqa: E402

SIMBOLOS = ("BTCUSDT", "ETHUSDT")
MESES = meses("2020-01", "2026-06")
STOP = 0.07
LIMITE_H = 8
CUSTO = c.CUSTO_PERP
AQUECE_H = 31 * 24             # janela das médias; as operações começam em 2020-02
SORTEIOS = 100
METADES = {"2020-22": (2020, 2022), "2023-26": (2023, 2026)}
SAIDA = Path.home() / ".local/share/eos-ncm/diag-kl/metricas-tendencia.json"


def carrega(simbolo: str) -> dict[str, np.ndarray]:
    zs = [RAW / "futuros_klines_1h" / simbolo / f"{simbolo}-1h-{m}.zip" for m in MESES]
    k = pd.concat([ag.klines_1m(z) for z in zs])
    k = k[~k.index.duplicated()].sort_index()
    k.index = k.index // 60
    h = np.arange(k.index.min(), k.index.max() + 1)
    k = k.reindex(h).ffill()
    f = pd.concat([ag.funding(RAW / "futuros_funding" / simbolo / f"{simbolo}-fundingRate-{m}.zip") for m in MESES])
    f = f.groupby(np.round(f.index / c.HORA_MS).astype(np.int64)).sum().reindex(h).fillna(0.0)
    return {"hora": h, "o": k["abertura"].to_numpy(), "h": k["maxima"].to_numpy(), "l": k["minima"].to_numpy(),
            "c": k["fechamento"].to_numpy(), "v": k["volume"].to_numpy(), "fund": np.cumsum(f.to_numpy())}


def rsi(fech: pd.Series, n: int = 14) -> pd.Series:
    d = fech.diff()
    sobe = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    cai = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + sobe / cai)


def sinais(d: dict[str, np.ndarray]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """{entrada: (compra, venda)} com o que se sabe no fechamento de cada candle."""
    f, v = pd.Series(d["c"]), pd.Series(d["v"])
    m20, m50, m200 = f.rolling(20).mean(), f.rolling(50).mean(), f.rolling(200).mean()
    r, r1 = rsi(f), rsi(f).shift(1)
    cruza_c = (m20 > m50) & (m20.shift(1) <= m50.shift(1))
    cruza_v = (m20 < m50) & (m20.shift(1) >= m50.shift(1))
    faixa = pd.Series(d["h"] - d["l"]).replace(0, np.nan)
    pos = (f - d["l"]) / faixa                              # onde o candle fechou dentro da própria faixa
    vol_alto = v > 2 * v.rolling(20).mean().shift(1)
    alta, baixa = f > d["o"], f < d["o"]
    s = {
        "E1 médias": ((f > m200) & cruza_c, (f < m200) & cruza_v),
        "E2 candle+volume": ((f > m20) & (m20 > m50) & alta & (pos >= 0.75) & vol_alto & r.between(50, 70),
                             (f < m20) & (m20 < m50) & baixa & (pos <= 0.25) & vol_alto & r.between(30, 50)),
        "E3 RSI": ((f > m200) & (r > 30) & (r1 <= 30), (f < m200) & (r < 70) & (r1 >= 70)),
    }
    return {k: (a.fillna(False).to_numpy(), b.fillna(False).to_numpy()) for k, (a, b) in s.items()}


def opera(d: dict[str, np.ndarray], compra: np.ndarray, venda: np.ndarray, limite: int | None) -> list[tuple]:
    """Lista de (hora de saída, lado, retorno líquido). Stop conferido antes de subir com a máxima do candle."""
    o, hi, lo, fund = d["o"], d["h"], d["l"], d["fund"]
    T, i, out = len(o), AQUECE_H, []
    while i < T - 1:
        lado = 1 if compra[i] else (-1 if venda[i] else 0)
        if not lado:
            i += 1
            continue
        e = i + 1
        entrada = o[e]
        extremo, j, saida = entrada, e, None
        while j < T:
            stop = extremo * (1 - lado * STOP)
            if limite is not None and j - e >= limite:
                saida = o[j]
            elif lado * (o[j] - stop) <= 0:
                saida = o[j]                                # abriu além do stop: sai na abertura
            elif (lo[j] <= stop) if lado == 1 else (hi[j] >= stop):
                saida = stop
            if saida is not None:
                break
            extremo = max(extremo, hi[j]) if lado == 1 else min(extremo, lo[j])
            j += 1
        if saida is None:
            j, saida = T - 1, d["c"][T - 1]
        bruto = lado * (saida / entrada - 1)
        out.append((j, lado, bruto - 2 * CUSTO - lado * (fund[j] - fund[e])))
        i = j
    return out


def patrimonio(ops: list[tuple], T: int) -> np.ndarray:
    pat = np.ones(T)
    for j, _, r in ops:
        pat[j:] *= 1 + r
    return pat


def resume(ops: list[tuple], d: dict[str, np.ndarray], rf: pd.Series) -> dict:
    hora = d["hora"]
    pat = patrimonio(ops, len(hora))[AQUECE_H:]
    h = hora[AQUECE_H:]
    ano = pd.to_datetime(h * c.HORA_MS, unit="ms").year.to_numpy()
    r = np.array([x[2] for x in ops])
    g, p = r[r > 0], r[r <= 0]
    out = {"total": c.metricas(pat, h, rf), "trades": len(r), "acerto": float((r > 0).mean()) if len(r) else 0.0,
           "ganho_medio": float(g.mean()) if len(g) else 0.0, "perda_media": float(p.mean()) if len(p) else 0.0,
           "compras": float(np.mean([x[1] == 1 for x in ops])) if ops else 0.0,
           "anos": {int(a): float(pat[ano == a][-1] / pat[ano == a][0] - 1) for a in np.unique(ano)}}
    for nome, (a, b) in METADES.items():
        m = (ano >= a) & (ano <= b)
        out[nome] = float(pat[m][-1] / pat[m][0] - 1)
    return out


def controle(d: dict[str, np.ndarray], n: int, frac_compra: float, limite: int | None, rng) -> np.ndarray:
    """Retorno total de SORTEIOS carteiras com entradas aleatórias, mesma frequência e mesma proporção de compras."""
    T = len(d["o"])
    saida = np.empty(SORTEIOS)
    p = min(1.0, 3.0 * n / (T - AQUECE_H))
    for k in range(SORTEIOS):
        for _ in range(6):                                  # ajusta a frequência até chegar perto de n operações
            sorteio = rng.random(T) < p
            lado = rng.random(T) < frac_compra
            ops = opera(d, sorteio & lado, sorteio & ~lado, limite)
            if not ops or abs(len(ops) - n) <= max(3, 0.1 * n):
                break
            p = min(1.0, p * n / len(ops))
        saida[k] = math.prod(1 + x[2] for x in ops) - 1
    return saida


def main() -> int:
    rf = c.juros_diarios()
    rng = np.random.default_rng(0)
    out: dict = {}
    for s in SIMBOLOS:
        d = carrega(s)
        T = len(d["o"])
        bh = d["c"][-1] / d["o"][AQUECE_H] - 1
        print(f"\n===== {s}: {T - AQUECE_H} horas; comprar e segurar {bh:+.0%} =====", flush=True)
        out[s] = {"buy_hold": float(bh)}
        sg = sinais(d)
        nada = np.zeros(T, bool)
        for nome_e, (cp, vd) in sg.items():
            for nome_x, limite in (("X1 stop móvel 7%", None), (f"X2 + limite {LIMITE_H} h", LIMITE_H)):
                for modo, venda in (("só compra", nada), ("compra e venda", vd)):
                    ops = opera(d, cp, venda, limite)
                    r = resume(ops, d, rf)
                    ctl = controle(d, r["trades"], r["compras"], limite, rng)
                    r["controle_mediana"], r["controle_p95"] = float(np.median(ctl)), float(np.quantile(ctl, 0.95))
                    r["acima_de"] = float((ctl < r["total"]["retorno_total"]).mean())
                    out[s][f"{nome_e} | {nome_x} | {modo}"] = r
                    print(f"{nome_e:17} {nome_x:19} {modo:14}: {r['trades']:4} ops  acerto {r['acerto']:.0%}  "
                          f"ganho {r['ganho_medio']:+.1%} / perda {r['perda_media']:+.1%}  total "
                          f"{r['total']['retorno_total']:+.0%}  maxDD {r['total']['max_dd']:.0%}  metades "
                          f"{r['2020-22']:+.0%} / {r['2023-26']:+.0%}  aleatório: mediana {r['controle_mediana']:+.0%}, "
                          f"p95 {r['controle_p95']:+.0%} (acima de {r['acima_de']:.0%})", flush=True)
    chaves = [k for k in out[SIMBOLOS[0]] if k != "buy_hold"]
    print("\n===== veredito por configuração (precisa valer em BTC e ETH) =====")
    for k in chaves:
        ok = []
        for s in SIMBOLOS:
            srs = [out[s][x]["total"]["_sr"] for x in chaves]
            t = out[s][k]["total"]
            t["dsr"] = c.dsr(t["_sr"], srs, t["_n"], t["_assim"], t["_curt"])
            ok.append(out[s][k]["acima_de"] >= 0.95 and out[s][k]["2020-22"] > 0 and out[s][k]["2023-26"] > 0
                      and t["dsr"] > 0.95)
        out[SIMBOLOS[0]][k]["passa"] = out[SIMBOLOS[1]][k]["passa"] = bool(all(ok))
        print(f"{k}: BTC {'ok' if ok[0] else 'não'} / ETH {'ok' if ok[1] else 'não'} -> "
              f"{'PASSA' if all(ok) else 'NÃO PASSA'}")
    SAIDA.write_text(json.dumps(out, indent=1))
    print(f"\n{SAIDA}")
    return 0


def selftest() -> None:
    T = AQUECE_H + 60
    base = {"fund": np.zeros(T), "hora": np.arange(T)}
    sobe = np.full(T, 100.0)
    sobe[AQUECE_H + 1:AQUECE_H + 21] = np.linspace(100, 200, 20)       # sobe até 200 e depois cai
    sobe[AQUECE_H + 21:] = 150.0
    d = {**base, "o": sobe, "h": sobe, "l": sobe, "c": sobe}
    cp = np.zeros(T, bool)
    cp[AQUECE_H] = True
    nada = np.zeros(T, bool)
    (j, lado, r), = opera(d, cp, nada, None)
    assert lado == 1 and abs(r - (150 / 100 - 1 - 2 * CUSTO)) < 1e-9   # abriu abaixo do stop de 186: sai na abertura
    (j8, _, r8), = opera(d, cp, nada, 8)
    assert j8 == AQUECE_H + 1 + 8 and abs(r8 - (sobe[j8] / 100 - 1 - 2 * CUSTO)) < 1e-9
    cai = np.full(T, 100.0)
    lo = cai.copy()
    lo[AQUECE_H + 3] = 90.0                                            # pavio de -10%: stopa a 93
    (_, _, rs), = opera({**base, "o": cai, "h": cai, "l": lo, "c": cai}, cp, nada, None)
    assert abs(rs - (-0.07 - 2 * CUSTO)) < 1e-9
    (_, lv, rv), = opera({**base, "o": cai, "h": cai, "l": lo, "c": cai}, nada, cp, 8)
    assert lv == -1 and abs(rv - (-2 * CUSTO)) < 1e-9                  # vendido: o pavio aperta o stop; sai no zero
    f = base["fund"].copy()
    f[AQUECE_H + 2:] = 0.001                                           # comprado paga funding positivo
    (_, _, rf_), = opera({**base, "fund": f, "o": cai, "h": cai, "l": cai, "c": cai}, cp, nada, 8)
    assert abs(rf_ - (-2 * CUSTO - 0.001)) < 1e-9
    assert abs(rsi(pd.Series(np.linspace(1, 50, 60))).iloc[-1] - 100) < 1e-9
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    sys.exit(main())
