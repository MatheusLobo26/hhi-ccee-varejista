"""Five-level HHI/NHHI audit: integrity, share consistency, math verification, trail."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd

from config import HHI_CONCENTRATED, HHI_MODERATE, OUTPUTS_DIR

# ── ANSI colours ──────────────────────────────────────────────────────────────
_G = "\033[92m"
_Y = "\033[93m"
_R = "\033[91m"
_B = "\033[1m"
_X = "\033[0m"

_MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _mlabel(mes_ref: int) -> str:
    s = str(int(mes_ref))
    return f"{_MONTHS[int(s[4:]) - 1]}/{s[2:4]}"


# ── Check 1 — Input integrity ─────────────────────────────────────────────────

def _check1_integrity(df: pd.DataFrame) -> tuple[dict, int]:
    checks = {
        "consumo_positivo":    (df["CONSUMO_TOTAL"] > 0).all(),
        "sem_nulos_nome":      df["NOME_EMPRESARIAL"].notna().all(),
        "sem_nulos_dist":      df["SIGLA_PERFIL_AGENTE_CONECTADO"].notna().all(),
        "sem_nulos_mes":       df["MES_REFERENCIA"].notna().all(),
        "mes_formato_valido":  df["MES_REFERENCIA"].astype(str).str.match(r"^\d{6}$").all(),
    }
    for name, ok in checks.items():
        if not ok:
            print(f"  {_Y}[AVISO]{_X} Check1/{name} falhou.")

    # Count rows that would be deduplicated (same agent in same mes×dist)
    key = ["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO", "NOME_EMPRESARIAL"]
    dup_count = int(df.duplicated(subset=key).sum())
    if dup_count:
        print(f"  {_Y}[AVISO]{_X} Check1/duplicatas: {dup_count} linhas serão somadas antes do HHI.")

    return checks, dup_count


# ── Check 2 — Share consistency ───────────────────────────────────────────────

def _check2_shares(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (mes, dist), grp in df.groupby(["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO"]):
        # Deduplicate within group
        agg = grp.groupby("NOME_EMPRESARIAL", as_index=False)["CONSUMO_TOTAL"].sum()
        total = agg["CONSUMO_TOTAL"].sum()
        if total <= 0:
            continue
        shares_pct = agg["CONSUMO_TOTAL"] / total * 100
        soma = shares_pct.sum()
        neg = (shares_pct < 0).any()

        if abs(soma - 100) > 0.01:
            status = "ERRO"
        elif neg:
            status = "AVISO"
        else:
            status = "OK"
        rows.append({"MES_REFERENCIA": mes, "DIST": dist, "SOMA_SHARES": round(soma, 6),
                     "TEM_NEGATIVO": neg, "C2_STATUS": status})
    return pd.DataFrame(rows)


# ── Check 3 — HHI math verification ──────────────────────────────────────────

def _recalc_hhi(df_raw: pd.DataFrame, mes: int, dist: str) -> float:
    grp = df_raw[(df_raw["MES_REFERENCIA"] == mes) & (df_raw["SIGLA_PERFIL_AGENTE_CONECTADO"] == dist)]
    agg = grp.groupby("NOME_EMPRESARIAL", as_index=False)["CONSUMO_TOTAL"].sum()
    total = agg["CONSUMO_TOTAL"].sum()
    if total <= 0:
        return float("nan")
    shares = agg["CONSUMO_TOTAL"] / total
    return float((shares ** 2).sum() * 10_000)


# ── Check 5 — Audit trail for sampled groups ─────────────────────────────────

def _audit_trail(df_raw: pd.DataFrame, df_results: pd.DataFrame) -> pd.DataFrame:
    df_s = df_results.sort_values("HHI")
    top3_conc = df_s.tail(3)[["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO"]].values.tolist()
    top3_comp = df_s.head(3)[["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO"]].values.tolist()

    available = df_s.index.tolist()
    random.seed(42)
    rand_idx = random.sample(available, min(3, len(available)))
    rand3 = df_s.loc[rand_idx, ["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO"]].values.tolist()

    sample = {(int(m), d) for m, d in top3_conc + top3_comp + rand3}

    trail_rows = []
    for (mes, dist) in sorted(sample):
        grp = df_raw[(df_raw["MES_REFERENCIA"] == mes) & (df_raw["SIGLA_PERFIL_AGENTE_CONECTADO"] == dist)]
        agg = (grp.groupby("NOME_EMPRESARIAL", as_index=False)["CONSUMO_TOTAL"]
               .sum()
               .sort_values("CONSUMO_TOTAL", ascending=False)
               .reset_index(drop=True))
        total = agg["CONSUMO_TOTAL"].sum()
        if total <= 0:
            continue
        agg["SHARE_PCT"] = agg["CONSUMO_TOTAL"] / total * 100
        agg["SHARE_SQ"] = (agg["CONSUMO_TOTAL"] / total) ** 2 * 10_000
        agg["HHI_ACUMULADO"] = agg["SHARE_SQ"].cumsum()
        agg["RANK_AGENTE"] = agg.index + 1
        agg["DISTRIBUIDORA"] = dist
        agg["MES"] = mes
        agg = agg.rename(columns={"CONSUMO_TOTAL": "CONSUMO_MWh", "NOME_EMPRESARIAL": "NOME_EMPRESARIAL"})
        trail_rows.append(agg[["DISTRIBUIDORA", "MES", "RANK_AGENTE", "NOME_EMPRESARIAL",
                                "CONSUMO_MWh", "SHARE_PCT", "SHARE_SQ", "HHI_ACUMULADO"]])

    return pd.concat(trail_rows, ignore_index=True) if trail_rows else pd.DataFrame()


# ── Main audit orchestrator ───────────────────────────────────────────────────

def run_audit(df_raw: pd.DataFrame, df_results: pd.DataFrame) -> dict:
    """Run all 5 audit levels and return structured results."""
    print(f"\n{'=' * 60}")
    print(f"  {_B}AUDITORIA HHI/NHHI{_X}")
    print(f"{'=' * 60}")

    # ── Check 1
    print(f"\n  Check 1 — Integridade dos dados de entrada...")
    c1_checks, dedup_count = _check1_integrity(df_raw)

    # ── Check 2
    print(f"  Check 2 — Consistência das participações de mercado...")
    c2_df = _check2_shares(df_raw)

    # ── Checks 3 & 4 — HHI/NHHI recalculation
    print(f"  Check 3/4 — Verificação matemática HHI e NHHI ({len(df_results):,} linhas)...")

    summary_rows = []
    for _, row in df_results.iterrows():
        mes = int(row["MES_REFERENCIA"])
        dist = str(row["SIGLA_PERFIL_AGENTE_CONECTADO"])
        hhi_stored = float(row["HHI"])
        nhhi_stored = float(row["NHHI"])
        n = int(row["N_AGENTES"])

        hhi_recalc = _recalc_hhi(df_raw, mes, dist)
        delta_hhi = abs(hhi_recalc - hhi_stored) if not np.isnan(hhi_recalc) else float("nan")

        # NHHI recalc
        if n == 1:
            nhhi_recalc = 1.0
        else:
            nhhi_recalc = (hhi_recalc - 10_000 / n) / (10_000 - 10_000 / n) if not np.isnan(hhi_recalc) else float("nan")
        delta_nhhi = abs(nhhi_recalc - nhhi_stored) if not np.isnan(nhhi_recalc) else float("nan")

        # Check 3 booleans
        ck_hhi_range   = (0 < hhi_stored <= 10_000)
        ck_hhi_mono    = (n != 1) or (abs(hhi_stored - 10_000) < 0.01)
        ck_hhi_min     = hhi_stored >= (10_000 / n) - 0.1
        ck_hhi_recalc  = (delta_hhi < 0.01) if not np.isnan(delta_hhi) else False

        # Check 4 booleans
        ck_nhhi_range  = (0.0 - 1e-6 <= nhhi_stored <= 1.0 + 1e-6)
        ck_nhhi_mono   = (hhi_stored < 10_000 - 0.01) or (abs(nhhi_stored - 1.0) < 0.001)
        ck_nhhi_recalc = (delta_nhhi < 0.001) if not np.isnan(delta_nhhi) else False

        # Status logic
        c2_row = c2_df[(c2_df["MES_REFERENCIA"] == mes) & (c2_df["DIST"] == dist)]
        c2_status = c2_row["C2_STATUS"].values[0] if len(c2_row) else "OK"

        critical_fail = (
            not ck_hhi_range or not ck_hhi_recalc or not ck_nhhi_range or c2_status == "ERRO"
        )
        minor_fail = (
            not ck_hhi_mono or not ck_hhi_min or not ck_nhhi_mono or not ck_nhhi_recalc
            or c2_status == "AVISO"
            # Stored HHI is rounded to 2 decimals; differences < 0.01 are rounding artefacts
            or (not np.isnan(delta_hhi) and delta_hhi >= 0.01)
        )

        if critical_fail:
            status = "ERRO"
        elif minor_fail:
            status = "AVISO"
        else:
            status = "OK"

        summary_rows.append({
            "MES": _mlabel(mes),
            "MES_REFERENCIA": mes,
            "DIST": dist,
            "N_AGENTES": n,
            "HHI": hhi_stored,
            "NHHI": nhhi_stored,
            "HHI_RECALC": round(hhi_recalc, 4) if not np.isnan(hhi_recalc) else None,
            "NHHI_RECALC": round(nhhi_recalc, 6) if not np.isnan(nhhi_recalc) else None,
            "CHECK_SOMA_SHARES": c2_status,
            "CHECK_HHI_RANGE": ck_hhi_range,
            "CHECK_NHHI_RANGE": ck_nhhi_range,
            "CHECK_HHI_RECALC": ck_hhi_recalc,
            "CHECK_NHHI_RECALC": ck_nhhi_recalc,
            "DELTA_HHI": round(delta_hhi, 8) if not np.isnan(delta_hhi) else None,
            "DELTA_NHHI": round(delta_nhhi, 8) if not np.isnan(delta_nhhi) else None,
            "STATUS": status,
        })

    summary = pd.DataFrame(summary_rows)
    erros = summary[summary["STATUS"] != "OK"].copy()

    # ── Check 5 — Audit trail
    print(f"  Check 5 — Gerando trilha de auditoria (amostra de 9 casos)...")
    audit_detail = _audit_trail(df_raw, df_results)

    result = {
        "summary": summary,
        "erros": erros,
        "deduplicacoes": dedup_count,
        "audit_detail": audit_detail,
        "c1_checks": c1_checks,
    }

    _print_summary(result, df_results)
    return result


# ── Terminal summary ──────────────────────────────────────────────────────────

def _print_summary(result: dict, df_results: pd.DataFrame):
    summary = result["summary"]
    n_total = len(summary)
    n_ok    = (summary["STATUS"] == "OK").sum()
    n_av    = (summary["STATUS"] == "AVISO").sum()
    n_err   = (summary["STATUS"] == "ERRO").sum()

    ok_pct  = n_ok  / n_total * 100 if n_total else 0
    av_pct  = n_av  / n_total * 100 if n_total else 0
    err_pct = n_err / n_total * 100 if n_total else 0

    hhi = df_results["HHI"]
    hhi_min_row = df_results.loc[hhi.idxmin()]
    hhi_max_rows = df_results[hhi == hhi.max()]["SIGLA_PERFIL_AGENTE_CONECTADO"].unique()
    max_label = ", ".join(hhi_max_rows[:5])
    if len(hhi_max_rows) > 5:
        max_label += f" +{len(hhi_max_rows) - 5} monopólios"

    n_comp = (hhi < HHI_MODERATE).sum()
    n_mod  = ((hhi >= HHI_MODERATE) & (hhi <= HHI_CONCENTRATED)).sum()
    n_conc = (hhi > HHI_CONCENTRATED).sum()

    print(f"\n{'=' * 60}")
    print(f"  {_B}RELATÓRIO DE AUDITORIA HHI/NHHI{_X}")
    print(f"{'=' * 60}")
    print(f"  Total de combinações analisadas : {n_total:,}")
    print(f"  STATUS {_G}OK{_X}    : {n_ok:,} ({ok_pct:.1f}%)")
    print(f"  STATUS {_Y}AVISO{_X} : {n_av:,} ({av_pct:.1f}%)")
    print(f"  STATUS {_R}ERRO{_X}  : {n_err:,} ({err_pct:.1f}%)")
    print(f"  Deduplicações aplicadas         : {result['deduplicacoes']:,}")
    print()
    print(f"  Distribuição HHI:")
    print(f"    Mínimo  : {hhi.min():.1f}  ({hhi_min_row['SIGLA_PERFIL_AGENTE_CONECTADO']} — {_mlabel(int(hhi_min_row['MES_REFERENCIA']))})")
    print(f"    Mediana : {hhi.median():.1f}")
    print(f"    Máximo  : {hhi.max():.1f}  ({max_label})")
    print()
    print(f"  Faixas de concentração (DOJ/FTC):")
    print(f"    {_G}Competitivo  (HHI < {HHI_MODERATE}){_X}  : {n_comp:,} ({n_comp/n_total*100:.1f}%)")
    print(f"    {_Y}Moderado     ({HHI_MODERATE}–{HHI_CONCENTRATED}){_X}  : {n_mod:,} ({n_mod/n_total*100:.1f}%)")
    print(f"    {_R}Concentrado  (HHI > {HHI_CONCENTRATED}){_X}  : {n_conc:,} ({n_conc/n_total*100:.1f}%)")
    print(f"{'=' * 60}")


# ── Excel export ──────────────────────────────────────────────────────────────

def export_audit_xlsx(audit_result: dict) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import PatternFill, Font, Alignment, numbers
    from openpyxl.utils import get_column_letter

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUTS_DIR / "audit_report.xlsx"

    summary      = audit_result["summary"]
    erros        = audit_result["erros"]
    audit_detail = audit_result["audit_detail"]

    # ── Build faixas_concentracao tab ─────────────────────────────────────────
    def _classify(h):
        if h < HHI_MODERATE:
            return "Competitivo"
        elif h <= HHI_CONCENTRATED:
            return "Moderado / Atenção"
        else:
            return "Concentrado"

    faixas = summary[["MES", "MES_REFERENCIA", "DIST", "HHI", "NHHI", "N_AGENTES"]].copy()
    faixas["CLASSIFICACAO"] = faixas["HHI"].apply(_classify)
    faixas = faixas.sort_values(["DIST", "MES_REFERENCIA"])

    # ── Write all sheets ──────────────────────────────────────────────────────
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="resumo_checks", index=False)
        if not erros.empty:
            # Add a description column
            def _describe(row):
                issues = []
                if not row["CHECK_HHI_RECALC"]:
                    issues.append(f"DELTA_HHI={row['DELTA_HHI']:.4f}")
                if not row["CHECK_NHHI_RECALC"]:
                    issues.append(f"DELTA_NHHI={row['DELTA_NHHI']:.6f}")
                if not row["CHECK_HHI_RANGE"]:
                    issues.append(f"HHI={row['HHI']} fora de (0,10000]")
                if not row["CHECK_NHHI_RANGE"]:
                    issues.append(f"NHHI={row['NHHI']} fora de [0,1]")
                if row["CHECK_SOMA_SHARES"] != "OK":
                    issues.append(f"Soma shares: {row['CHECK_SOMA_SHARES']}")
                return "; ".join(issues) if issues else "—"

            erros_out = erros.copy()
            erros_out["DESCRICAO_PROBLEMA"] = erros_out.apply(_describe, axis=1)
            erros_out.to_excel(writer, sheet_name="erros_e_avisos", index=False)
        else:
            pd.DataFrame({"INFO": ["Nenhum erro ou aviso encontrado."]}).to_excel(
                writer, sheet_name="erros_e_avisos", index=False)

        if not audit_detail.empty:
            audit_detail.round(4).to_excel(writer, sheet_name="audit_detail", index=False)
        faixas.to_excel(writer, sheet_name="faixas_concentracao", index=False)

    # ── Apply conditional formatting ──────────────────────────────────────────
    wb = load_workbook(path)

    fill_ok  = PatternFill("solid", fgColor="C6EFCE")
    fill_av  = PatternFill("solid", fgColor="FFEB9C")
    fill_err = PatternFill("solid", fgColor="FFC7CE")

    ws = wb["resumo_checks"]
    # Find STATUS column index
    header = [cell.value for cell in ws[1]]
    try:
        status_col = header.index("STATUS") + 1
    except ValueError:
        status_col = None

    if status_col:
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            cell = row[status_col - 1]
            if cell.value == "OK":
                for c in row:
                    c.fill = fill_ok
            elif cell.value == "AVISO":
                for c in row:
                    c.fill = fill_av
            elif cell.value == "ERRO":
                for c in row:
                    c.fill = fill_err

    # Auto-width for all sheets
    for ws_name in wb.sheetnames:
        ws2 = wb[ws_name]
        for col in ws2.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=8)
            ws2.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 2, 40)

    wb.save(path)
    print(f"  [ok] {path}")
