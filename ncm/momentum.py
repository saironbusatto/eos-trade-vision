"""Momentum dos artigos (teoria 2 original do handoff de 2026-11-09), decisão semanal.

Fontes: Moskowitz, Ooi & Pedersen 2012, "Time series momentum", J. Financial Economics 104(2);
Liu & Tsyvinski 2021, "Risks and Returns of Cryptocurrency", Review of Financial Studies 34(6).

Registrado antes de rodar (8 variantes; orçamento 12):
  Toda segunda 00 UTC, no preço de abertura do perpétuo, mantém até a segunda seguinte.
  M1 série temporal, BTC e ETH separados: retorno dos últimos L dias (L = 7, 14, 28) > 0 -> comprado 1x;
     senão caixa no T-bill (modo "caixa") ou vendido 1x (modo "venda"). 6 variantes.
  M2 entre moedas, universo de 30 (ncm/universo-carry.json): compra, pesos iguais, as 5 de maior retorno em
     L dias (L = 7, 28) entre as disponíveis. 2 variantes.
  Custos: 0,06% por unidade girada; funding pago/recebido na posição; caixa rende o T-bill do dia anterior.
Critério (Sharpe do excesso sobre o T-bill, semanal anualizado):
  M1 passa se, em BTC E ETH: Sharpe acima do comprar e segurar (spot) em 2021-23 e em 2024-26, acima de 95% de
     100 sorteios (mesma fração de semanas compradas), DSR > 0,95.
  M2 passa se: Sharpe acima da carteira de pesos iguais nas 30 disponíveis em 2021-23 e em 2024-26, acima de
     95% de 100 sorteios de 5 moedas, DSR > 0,95.
  DSR com todas as 14 séries (12 do M1 + 2 do M2) como tentativas.
Período: operação 2021-01-04..2026-06 (2020 só aquece o sinal). Jul–out 2026 não é lido.

Robustez (--robustez), registrada depois de ver o resultado de 28d e antes de rodar; 4 variantes (12 de 12):
  R1 21d caixa e R2 35d caixa (perp, como o M1).
  R3 28d caixa com as semanas compradas no spot (0,11% por ponta, sem funding).
  R4 28d venda: semanas compradas no spot, vendidas no perp.
  "28d é robusto" se R1 e R2, em BTC E ETH, batem o comprar e segurar nas duas metades e ficam acima de 95% dos
  sorteios. R3 e R4 passam com o critério completo do M1, com o DSR sobre as 22 séries (14 + 8).

    ~/.local/share/wow-voz/venv/bin/python -I ncm/momentum.py [--selftest | --robustez]
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import carry as c  # noqa: E402
import rotacao as ro  # noqa: E402

SEMANA_H = 168
CUSTO = c.CUSTO_PERP
INICIO = "2021-01-04"                     # primeira segunda de 2021
METADES = {"2021-23": (2021, 2023), "2024-26": (2024, 2026)}
SORTEIOS = 100
TOP = 5
SAIDA = Path.home() / ".local/share/eos-ncm/diag-kl/metricas-momentum.json"


def semanas(hora: np.ndarray) -> np.ndarray:
    """Índices das segundas 00 UTC desde INICIO que ainda têm a segunda seguinte dentro dos dados."""
    i0 = int(np.searchsorted(hora, pd.Timestamp(INICIO).timestamp() // 3600))
    return np.arange(i0, len(hora) - SEMANA_H, SEMANA_H)


def carteira(W: np.ndarray, R: np.ndarray, FU: np.ndarray, rf: np.ndarray) -> np.ndarray:
    """Retorno semanal. W [K, N] pesos (+ comprado, - vendido) decididos na segunda k; R retorno do perp até k+1;
    FU funding somado na semana (comprado paga se positivo); rf juros da semana sobre o que fica em caixa."""
    giro = np.abs(np.diff(W, axis=0, prepend=0.0)).sum(1)
    caixa = 1 - np.abs(W).sum(1)
    return (W * (R - FU)).sum(1) + caixa * rf - CUSTO * giro


def sharpe(r: np.ndarray, rf: np.ndarray) -> float:
    ex = r - rf
    return float(ex.mean() / ex.std(ddof=1) * math.sqrt(52)) if ex.std(ddof=1) > 0 else 0.0


def resumo(r: np.ndarray, rf: np.ndarray, ano: np.ndarray) -> dict:
    pat = np.cumprod(1 + r)
    ex = r - rf
    out = {"sharpe": sharpe(r, rf), "total": float(pat[-1] - 1), "tbill": float(np.prod(1 + rf) - 1),
           "max_dd": float((pat / np.maximum.accumulate(pat) - 1).min()),
           "_sr": float(ex.mean() / ex.std(ddof=1)), "_n": len(r),
           "_assim": float(pd.Series(ex).skew()), "_curt": float(pd.Series(ex).kurt() + 3)}
    for nome, (a, b) in METADES.items():
        m = (ano >= a) & (ano <= b)
        out[nome] = sharpe(r[m], rf[m])
        out[nome + "_total"] = float(np.prod(1 + r[m]) - 1)
    out["anos"] = {int(a): float(np.prod(1 + r[ano == a]) - 1) for a in np.unique(ano)}
    return out


def dados() -> dict:
    simbolos = [e["simbolo"] for e in json.loads((AQUI / "universo-carry.json").read_text())["simbolos"]]
    hora, S, P, _, F = ro.carrega(simbolos)
    rf = c.juros_diarios()
    dia_ant = pd.to_datetime(hora * c.HORA_MS, unit="ms").normalize() - pd.Timedelta(days=1)
    rf_h = rf.reindex(dia_ant).fillna(0).to_numpy() / 24
    k = semanas(hora)
    Pf = pd.DataFrame(P).ffill().to_numpy()             # deslistado: fica no último preço (retorno 0 depois)
    Sf = pd.DataFrame(S).ffill().to_numpy()
    Fc = np.vstack([np.zeros(len(simbolos)), np.cumsum(np.nan_to_num(F), axis=0)])
    rfc = np.concatenate([[0.0], np.cumsum(rf_h)])
    return {"simbolos": simbolos, "P": P, "Pf": Pf, "k": k,
            "R": np.nan_to_num(Pf[k + SEMANA_H] / Pf[k] - 1),     # 0 antes da listagem (peso também é 0)
            "RS": np.nan_to_num(Sf[k + SEMANA_H] / Sf[k] - 1),
            "FU": Fc[k + SEMANA_H] - Fc[k], "rf": rfc[k + SEMANA_H] - rfc[k],
            "ano": pd.to_datetime(hora[k] * c.HORA_MS, unit="ms").year.to_numpy()}


def passado(d: dict, dias: int) -> np.ndarray:
    """Retorno dos últimos `dias` até a segunda k; nan se o símbolo não negociava em k ou em k - dias."""
    k, P = d["k"], d["P"]
    return P[k] / P[k - dias * 24] - 1


def m1_pesos(sinal: np.ndarray, modo: str) -> np.ndarray:
    return np.where(sinal > 0, 1.0, -1.0 if modo == "venda" else 0.0)


def m2_pesos(nota: np.ndarray, top: int = TOP) -> np.ndarray:
    W = np.zeros_like(nota)
    for i, linha in enumerate(nota):
        ok = np.flatnonzero(np.isfinite(linha))
        if len(ok):
            escolhidas = ok[np.argsort(-linha[ok], kind="stable")[:top]]
            W[i, escolhidas] = 1 / len(escolhidas)
    return W


def hibrida(w: np.ndarray, RS: np.ndarray, R: np.ndarray, FU: np.ndarray, rf: np.ndarray) -> np.ndarray:
    """Uma moeda, w em {+1, 0, -1}: semanas compradas no spot (sem funding), vendidas no perp."""
    ws, wp = np.maximum(w, 0.0), np.minimum(w, 0.0)

    def giro(x: np.ndarray) -> np.ndarray:
        return np.abs(np.diff(x, prepend=0.0))
    return ws * RS + wp * (R - FU) + (1 - np.abs(w)) * rf - c.CUSTO_SPOT * giro(ws) - CUSTO * giro(wp)


def robustez(d: dict, j: int, rng) -> dict:
    rf, ano = d["rf"], d["ano"]
    bh = resumo(d["RS"][:, j], rf, ano)
    R, RS, FU = d["R"][:, j], d["RS"][:, j], d["FU"][:, j]

    def perp(w):
        return carteira(w[:, None], R[:, None], FU[:, None], rf)

    def spot(w):
        return hibrida(w, RS, R, FU, rf)
    out = {"buy_hold": bh}
    for nome, dias, modo, ret in (("R1 21d caixa", 21, "caixa", perp), ("R2 35d caixa", 35, "caixa", perp),
                                  ("R3 28d caixa spot", 28, "caixa", spot), ("R4 28d venda spot+perp", 28, "venda", spot)):
        w = m1_pesos(passado(d, dias)[:, j], modo)
        res = resumo(ret(w), rf, ano)
        frac = float((w > 0).mean())
        ctl = [sharpe(ret(m1_pesos(np.where(rng.random(len(w)) < frac, 1.0, -1.0), modo)), rf) for _ in range(SORTEIOS)]
        res["acima_de"] = float((np.array(ctl) < res["sharpe"]).mean())
        res["bate_bh"] = all(res[m] > bh[m] for m in METADES)
        out[nome] = res
    return out


def main_robustez() -> int:
    anteriores = json.loads(SAIDA.read_text())
    srs = [r["_sr"] for g in anteriores.values() for n, r in g.items() if n.startswith("M")]
    assert len(srs) == 14, len(srs)
    d = dados()
    rng = np.random.default_rng(1)
    out = {s: robustez(d, d["simbolos"].index(s), rng) for s in ("BTCUSDT", "ETHUSDT")}
    srs += [r["_sr"] for g in out.values() for n, r in g.items() if n.startswith("R")]
    for s in out:
        print(f"\n===== {s} =====")
        for n, r in out[s].items():
            if n.startswith("R"):
                r["dsr"] = c.dsr(r["_sr"], srs, r["_n"], r["_assim"], r["_curt"])
            print(linha("comprar e segurar" if n == "buy_hold" else n, r)
                  + (f"  DSR {r['dsr']:.2f}  bate B&H nas metades: {'sim' if r['bate_bh'] else 'não'}" if "dsr" in r else ""))
    print(f"\n===== veredito ({len(srs)} séries no DSR) =====")
    ok = {n: [out[s][n]["bate_bh"] and out[s][n]["acima_de"] >= 0.95 for s in out] for n in out["BTCUSDT"] if n[0] == "R"}
    robusto = all(ok["R1 21d caixa"]) and all(ok["R2 35d caixa"])
    print(f"28d é robusto (R1 e R2 batem B&H nas metades e 95% dos sorteios em BTC e ETH): {'SIM' if robusto else 'NÃO'}")
    for n in ("R3 28d caixa spot", "R4 28d venda spot+perp"):
        passa = all(ok[n]) and all(out[s][n]["dsr"] > 0.95 for s in out)
        out["BTCUSDT"][n]["passa"] = out["ETHUSDT"][n]["passa"] = passa
        print(f"{n}: {'PASSA' if passa else 'NÃO PASSA'}")
    out["robusto_28d"] = robusto
    destino = SAIDA.with_name("metricas-momentum-robustez.json")
    destino.write_text(json.dumps(out, indent=1))
    print(f"\n{destino}")
    return 0


def m1(d: dict, j: int, rng) -> dict:
    out = {}
    bh = resumo(d["RS"][:, j], d["rf"], d["ano"])
    R, FU = d["R"][:, [j]], d["FU"][:, [j]]
    for dias in (7, 14, 28):
        sinal = passado(d, dias)[:, j]
        for modo in ("caixa", "venda"):
            w = m1_pesos(sinal, modo)
            res = resumo(carteira(w[:, None], R, FU, d["rf"]), d["rf"], d["ano"])
            frac = float((w > 0).mean())
            ctl = []
            for _ in range(SORTEIOS):
                ws = m1_pesos(np.where(rng.random(len(w)) < frac, 1.0, -1.0), modo)
                ctl.append(sharpe(carteira(ws[:, None], R, FU, d["rf"]), d["rf"]))
            res["acima_de"] = float((np.array(ctl) < res["sharpe"]).mean())
            res["comprado"] = frac
            res["bate_bh"] = all(res[m] > bh[m] for m in METADES)
            out[f"M1 {dias}d {modo}"] = res
    return {"buy_hold": bh, **out}


def m2(d: dict, rng) -> dict:
    disp = np.isfinite(d["P"][d["k"]])
    ew = disp / disp.sum(1, keepdims=True)
    base = resumo(carteira(ew, d["R"], d["FU"], d["rf"]), d["rf"], d["ano"])
    out = {"pesos_iguais": base}
    for dias in (7, 28):
        nota = passado(d, dias)
        res = resumo(carteira(m2_pesos(nota), d["R"], d["FU"], d["rf"]), d["rf"], d["ano"])
        ctl = []
        for _ in range(SORTEIOS):
            aleat = np.where(np.isfinite(nota), rng.random(nota.shape), np.nan)
            ctl.append(sharpe(carteira(m2_pesos(aleat), d["R"], d["FU"], d["rf"]), d["rf"]))
        res["acima_de"] = float((np.array(ctl) < res["sharpe"]).mean())
        res["bate_base"] = all(res[m] > base[m] for m in METADES)
        out[f"M2 top{TOP} {dias}d"] = res
    return out


def linha(nome: str, r: dict) -> str:
    return (f"{nome:22} Sharpe {r['sharpe']:+.2f} ({r['2021-23']:+.2f} / {r['2024-26']:+.2f})  total {r['total']:+.0%} "
            f"({r['2021-23_total']:+.0%} / {r['2024-26_total']:+.0%})  maxDD {r['max_dd']:.0%}"
            + (f"  sorteios {r['acima_de']:.0%}" if "acima_de" in r else ""))


def main() -> int:
    d = dados()
    rng = np.random.default_rng(0)
    print(f"{len(d['k'])} semanas desde {INICIO}; metades {list(METADES)}; Sharpe do excesso sobre o T-bill")
    out = {s: m1(d, d["simbolos"].index(s), rng) for s in ("BTCUSDT", "ETHUSDT")}
    out["universo"] = m2(d, rng)
    srs = [r["_sr"] for g in out.values() for n, r in g.items() if n.startswith("M")]
    for g in out.values():
        for n, r in g.items():
            if n.startswith("M"):
                r["dsr"] = c.dsr(r["_sr"], srs, r["_n"], r["_assim"], r["_curt"])
    for s in ("BTCUSDT", "ETHUSDT"):
        print(f"\n===== {s} =====")
        for n, r in out[s].items():
            print(linha("comprar e segurar" if n == "buy_hold" else n, r)
                  + (f"  DSR {r['dsr']:.2f}  bate B&H nas metades: {'sim' if r['bate_bh'] else 'não'}" if "dsr" in r else ""))
    print("\n===== universo de 30 =====")
    for n, r in out["universo"].items():
        print(linha(n, r) + (f"  DSR {r['dsr']:.2f}  bate pesos iguais nas metades: "
                             f"{'sim' if r['bate_base'] else 'não'}" if "dsr" in r else ""))
    print("\n===== veredito =====")
    for n in [x for x in out["BTCUSDT"] if x.startswith("M1")]:
        ok = [out[s][n]["bate_bh"] and out[s][n]["acima_de"] >= 0.95 and out[s][n]["dsr"] > 0.95
              for s in ("BTCUSDT", "ETHUSDT")]
        out["BTCUSDT"][n]["passa"] = out["ETHUSDT"][n]["passa"] = all(ok)
        print(f"{n}: BTC {'ok' if ok[0] else 'não'} / ETH {'ok' if ok[1] else 'não'} -> {'PASSA' if all(ok) else 'NÃO PASSA'}")
    for n, r in out["universo"].items():
        if n.startswith("M2"):
            r["passa"] = r["bate_base"] and r["acima_de"] >= 0.95 and r["dsr"] > 0.95
            print(f"{n}: {'PASSA' if r['passa'] else 'NÃO PASSA'}")
    SAIDA.write_text(json.dumps(out, indent=1))
    print(f"\n{SAIDA}")
    return 0


def selftest() -> None:
    # comprado 1x numa semana de +10% com funding 1%, depois caixa com juros 0,1%
    W = np.array([[1.0], [0.0]])
    r = carteira(W, np.array([[0.10], [0.50]]), np.array([[0.01], [0.0]]), np.array([0.001, 0.001]))
    assert abs(r[0] - (0.10 - 0.01 - CUSTO)) < 1e-12 and abs(r[1] - (0.001 - CUSTO)) < 1e-12
    # vendido recebe funding positivo; virar de +1 para -1 gira 2
    r = carteira(np.array([[1.0], [-1.0]]), np.array([[0.0], [-0.05]]), np.array([[0.0], [0.01]]), np.zeros(2))
    assert abs(r[1] - (0.05 + 0.01 - 2 * CUSTO)) < 1e-12
    assert list(m1_pesos(np.array([0.1, -0.1, np.nan]), "caixa")) == [1, 0, 0]
    assert list(m1_pesos(np.array([0.1, -0.1]), "venda")) == [1, -1]
    W = m2_pesos(np.array([[0.3, np.nan, 0.1, 0.2]]), top=2)
    assert list(W[0]) == [0.5, 0, 0, 0.5]
    assert m2_pesos(np.array([[np.nan, np.nan]])).sum() == 0
    # passado: nan quando o símbolo não existia 7 dias antes
    d = {"k": np.array([200]), "P": np.vstack([np.full((100, 1), np.nan), np.full((101, 1), 2.0)])}
    assert np.isnan(passado(d, 7)[0, 0])
    d["P"][200 - 7 * 24, 0] = 1.0
    assert abs(passado(d, 7)[0, 0] - 1.0) < 1e-12
    # híbrida: compra no spot sem funding, vira para vendido no perp (sai do spot e entra no perp)
    r = hibrida(np.array([1.0, -1.0, 0.0]), np.array([0.1, 0.0, 0.0]), np.array([0.2, -0.05, 0.0]),
                np.array([0.01, 0.01, 0.0]), np.array([0.0, 0.0, 0.002]))
    assert abs(r[0] - (0.1 - c.CUSTO_SPOT)) < 1e-12
    assert abs(r[1] - (0.05 + 0.01 - c.CUSTO_SPOT - CUSTO)) < 1e-12
    assert abs(r[2] - (0.002 - CUSTO)) < 1e-12
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    sys.exit(main_robustez() if "--robustez" in sys.argv else main())
