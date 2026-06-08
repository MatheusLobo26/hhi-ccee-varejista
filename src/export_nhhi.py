"""Export NHHI-focused Excel workbook (outputs/nhhi_analysis.xlsx)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd

from config import HHI_CONCENTRATED, HHI_MODERATE, NHHI_CONCENTRATED, NHHI_MODERATE, OUTPUTS_DIR

_MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _mlabel(mes_ref) -> str:
    s = str(int(mes_ref))
    return f"{_MONTHS[int(s[4:]) - 1]}/{s[2:4]}"


def _make_pivot(df: pd.DataFrame, value_col: str) -> pd.DataFrame:
    """Pivot with distribuidoras as rows and months as columns, plus MEDIA and VARIACAO."""
    piv = df.pivot_table(
        index="SIGLA_PERFIL_AGENTE_CONECTADO",
        columns="MES_REFERENCIA",
        values=value_col,
        aggfunc="mean",
    )
    piv.columns = [_mlabel(c) for c in sorted(df["MES_REFERENCIA"].unique())]

    piv["MEDIA"] = piv.mean(axis=1)

    sorted_months = [_mlabel(m) for m in sorted(df["MES_REFERENCIA"].unique())]
    first_col = sorted_months[0]
    last_col  = sorted_months[-1]
    if first_col in piv.columns and last_col in piv.columns:
        piv["VARIACAO"] = piv[last_col] - piv[first_col]
    else:
        piv["VARIACAO"] = float("nan")

    return piv.sort_values("MEDIA", ascending=False)


def _classify(hhi_med: float, nhhi_med: float, variacao: float) -> tuple[str, str]:
    if hhi_med >= 10_000 - 1:
        classificacao = "Monopólio"
    elif hhi_med > HHI_CONCENTRATED:
        classificacao = "Concentrado"
    elif hhi_med > HHI_MODERATE:
        classificacao = "Moderado"
    else:
        classificacao = "Competitivo"

    if variacao > 0.05:
        tendencia = "Concentrando"
    elif variacao < -0.05:
        tendencia = "Desconcentrando"
    else:
        tendencia = "Estável"

    return classificacao, tendencia


def export_nhhi_xlsx(df_results: pd.DataFrame, df_top5: pd.DataFrame) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import PatternFill
    from openpyxl.utils import get_column_letter

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUTS_DIR / "nhhi_analysis.xlsx"

    # ── Pivot tables ──────────────────────────────────────────────────────────
    piv_nhhi = _make_pivot(df_results, "NHHI")
    piv_hhi  = _make_pivot(df_results, "HHI")
    piv_n    = _make_pivot(df_results, "N_AGENTES")

    # ── Top-5 last month ──────────────────────────────────────────────────────
    if not df_top5.empty:
        last_mes = df_top5["MES_REFERENCIA"].max()
        top5_last = df_top5[df_top5["MES_REFERENCIA"] == last_mes].copy()
        top5_last["CONTRIBUICAO_HHI"] = (top5_last["MARKET_SHARE_PCT"] / 100) ** 2 * 10_000
        top5_last["CONTRIBUICAO_HHI"] = top5_last["CONTRIBUICAO_HHI"].round(4)
    else:
        top5_last = pd.DataFrame()

    # ── Market classification ─────────────────────────────────────────────────
    classif_rows = []
    for dist, grp in df_results.groupby("SIGLA_PERFIL_AGENTE_CONECTADO"):
        hhi_med  = grp["HHI"].mean()
        nhhi_med = grp["NHHI"].mean()
        n_med    = grp["N_AGENTES"].mean()

        sorted_months = sorted(grp["MES_REFERENCIA"].unique())
        nhhi_var = (
            grp[grp["MES_REFERENCIA"] == sorted_months[-1]]["NHHI"].values[0]
            - grp[grp["MES_REFERENCIA"] == sorted_months[0]]["NHHI"].values[0]
            if len(sorted_months) >= 2 else 0.0
        )
        classif, tend = _classify(hhi_med, nhhi_med, nhhi_var)
        classif_rows.append({
            "DISTRIBUIDORA": dist,
            "HHI_MEDIO": round(hhi_med, 1),
            "NHHI_MEDIO": round(nhhi_med, 4),
            "N_AGENTES_MEDIO": round(n_med, 1),
            "CLASSIFICACAO": classif,
            "TENDENCIA": tend,
        })
    df_classif = pd.DataFrame(classif_rows).sort_values("HHI_MEDIO", ascending=False)

    # ── Write ─────────────────────────────────────────────────────────────────
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        piv_nhhi.round(4).to_excel(writer, sheet_name="nhhi_por_mes_dist")
        piv_hhi.round(1).to_excel(writer, sheet_name="hhi_por_mes_dist")
        piv_n.round(1).to_excel(writer, sheet_name="n_agentes_por_mes_dist")
        if not top5_last.empty:
            top5_last.to_excel(writer, sheet_name="top5_ultimo_mes", index=False)
        df_classif.to_excel(writer, sheet_name="classificacao_mercado", index=False)

    # ── Conditional formatting ────────────────────────────────────────────────
    wb = load_workbook(path)

    # NHHI pivot: green <0.25, yellow 0.25-0.50, red >0.50
    fill_g = PatternFill("solid", fgColor="C6EFCE")
    fill_y = PatternFill("solid", fgColor="FFEB9C")
    fill_o = PatternFill("solid", fgColor="FFCC99")
    fill_r = PatternFill("solid", fgColor="FFC7CE")

    ws_nhhi = wb["nhhi_por_mes_dist"]
    for row in ws_nhhi.iter_rows(min_row=2, max_row=ws_nhhi.max_row,
                                  min_col=2, max_col=ws_nhhi.max_column):
        for cell in row:
            try:
                v = float(cell.value)
            except (TypeError, ValueError):
                continue
            # Skip MEDIA and VARIACAO columns (last 2) — apply same colouring
            if v < NHHI_MODERATE:
                cell.fill = fill_g
            elif v < NHHI_CONCENTRATED:
                cell.fill = fill_y
            elif v < 0.80:
                cell.fill = fill_o
            else:
                cell.fill = fill_r

    # N_AGENTES pivot: gradient blue (more agents = darker)
    ws_n = wb["n_agentes_por_mes_dist"]
    vals = []
    for row in ws_n.iter_rows(min_row=2, max_row=ws_n.max_row,
                               min_col=2, max_col=ws_n.max_column):
        for cell in row:
            try:
                vals.append(float(cell.value))
            except (TypeError, ValueError):
                pass
    if vals:
        vmax = max(vals)
        for row in ws_n.iter_rows(min_row=2, max_row=ws_n.max_row,
                                   min_col=2, max_col=ws_n.max_column):
            for cell in row:
                try:
                    v = float(cell.value)
                    intensity = int(200 - (v / vmax) * 150)
                    hex_color = f"{intensity:02X}{intensity:02X}FF"
                    cell.fill = PatternFill("solid", fgColor=hex_color)
                except (TypeError, ValueError):
                    pass

    # classificacao_mercado: colour CLASSIFICACAO column
    ws_cl = wb["classificacao_mercado"]
    cl_header = [c.value for c in ws_cl[1]]
    try:
        cl_col = cl_header.index("CLASSIFICACAO") + 1
        for row in ws_cl.iter_rows(min_row=2, max_row=ws_cl.max_row):
            v = row[cl_col - 1].value
            if v == "Competitivo":
                row[cl_col - 1].fill = fill_g
            elif v == "Moderado":
                row[cl_col - 1].fill = fill_y
            elif v == "Concentrado":
                row[cl_col - 1].fill = fill_o
            elif v == "Monopólio":
                row[cl_col - 1].fill = fill_r
    except ValueError:
        pass

    # Auto-width
    for ws_name in wb.sheetnames:
        ws2 = wb[ws_name]
        for col in ws2.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=8)
            ws2.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 2, 40)

    wb.save(path)
    print(f"  [ok] {path}")
