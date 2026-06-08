"""Calculate HHI, NHHI, N_AGENTES, and top-5 rankings."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd

from config import OUTPUTS_DIR


# ── Core calculation ──────────────────────────────────────────────────────────

def _hhi_for_group(group: pd.DataFrame) -> dict:
    """Compute HHI metrics for one (mes × distribuidora) group.

    Aggregates by NOME_EMPRESARIAL first so that a retailer with multiple load
    parcels in the same distributor-month is treated as one market participant.
    """
    # Aggregate per agent — same agent can have multiple parcels (rows)
    agg = group.groupby("NOME_EMPRESARIAL", as_index=False)["CONSUMO_TOTAL"].sum()
    total = agg["CONSUMO_TOTAL"].sum()
    if total <= 0:
        return None

    shares = agg["CONSUMO_TOTAL"] / total  # fractions 0–1 per agent
    hhi = float((shares ** 2).sum() * 10_000)

    n = len(agg)  # number of distinct agents
    if n > 1:
        nhhi = (hhi - (1 / n) * 10_000) / (10_000 - (1 / n) * 10_000)
    else:
        nhhi = 1.0  # monopoly

    return {"HHI": round(hhi, 2), "NHHI": round(nhhi, 4), "N_AGENTES": n, "CONSUMO_TOTAL_MERCADO": round(total, 4)}


def _top5_for_group(group: pd.DataFrame, mes: int, dist: str) -> pd.DataFrame:
    """Return top-5 agents ranked by consumption for one (mes × distribuidora)."""
    total = group["CONSUMO_TOTAL"].sum()
    if total <= 0:
        return pd.DataFrame()

    agg = (
        group.groupby("NOME_EMPRESARIAL", as_index=False)["CONSUMO_TOTAL"]
        .sum()
        .rename(columns={"CONSUMO_TOTAL": "CONSUMO_MWH"})
        .sort_values("CONSUMO_MWH", ascending=False)
        .head(5)
        .reset_index(drop=True)
    )
    agg["RANK"] = agg.index + 1
    agg["MARKET_SHARE_PCT"] = (agg["CONSUMO_MWH"] / total * 100).round(2)
    agg["MES_REFERENCIA"] = mes
    agg["SIGLA_PERFIL_AGENTE_CONECTADO"] = dist
    return agg[["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO", "RANK", "NOME_EMPRESARIAL", "CONSUMO_MWH", "MARKET_SHARE_PCT"]]


# ── Public API ────────────────────────────────────────────────────────────────

def compute_hhi(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compute HHI/NHHI and top-5 rankings.

    Parameters
    ----------
    df : cleaned consolidated DataFrame from fetch_data

    Returns
    -------
    hhi_results : DataFrame — one row per (mes × distribuidora)
    top5_agents : DataFrame — up to 5 rows per (mes × distribuidora)
    """
    group_keys = ["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO"]

    hhi_rows = []
    top5_rows = []

    grouped = df.groupby(group_keys)
    total_groups = len(grouped)
    print(f"  Calculando HHI para {total_groups:,} combinações (mês × distribuidora)...")

    for (mes, dist), grp in grouped:
        metrics = _hhi_for_group(grp)
        if metrics is None:
            continue
        metrics["MES_REFERENCIA"] = int(mes)
        metrics["SIGLA_PERFIL_AGENTE_CONECTADO"] = dist
        hhi_rows.append(metrics)

        top5 = _top5_for_group(grp, int(mes), dist)
        if not top5.empty:
            top5_rows.append(top5)

    hhi_results = pd.DataFrame(hhi_rows)

    # Derive ANO and MES columns
    hhi_results["ANO"] = hhi_results["MES_REFERENCIA"].astype(str).str[:4].astype(int)
    hhi_results["MES"] = hhi_results["MES_REFERENCIA"].astype(str).str[4:].astype(int)

    col_order = [
        "MES_REFERENCIA", "ANO", "MES", "SIGLA_PERFIL_AGENTE_CONECTADO",
        "HHI", "NHHI", "N_AGENTES", "CONSUMO_TOTAL_MERCADO",
    ]
    hhi_results = hhi_results[col_order].sort_values(["SIGLA_PERFIL_AGENTE_CONECTADO", "MES_REFERENCIA"]).reset_index(drop=True)

    top5_agents = pd.concat(top5_rows, ignore_index=True) if top5_rows else pd.DataFrame()

    return hhi_results, top5_agents


def save_results(hhi_results: pd.DataFrame, top5_agents: pd.DataFrame) -> None:
    """Persist CSVs and summary.xlsx."""
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    hhi_csv = OUTPUTS_DIR / "hhi_results.csv"
    top5_csv = OUTPUTS_DIR / "top5_agents.csv"
    xlsx_path = OUTPUTS_DIR / "summary.xlsx"

    hhi_results.to_csv(hhi_csv, index=False)
    print(f"  [ok] {hhi_csv}")

    if not top5_agents.empty:
        top5_agents.to_csv(top5_csv, index=False)
        print(f"  [ok] {top5_csv}")

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        hhi_results.to_excel(writer, sheet_name="HHI_NHHI", index=False)
        if not top5_agents.empty:
            top5_agents.to_excel(writer, sheet_name="Top5_Agentes", index=False)
    print(f"  [ok] {xlsx_path}")


def load_results() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load previously saved results from outputs/."""
    hhi_csv = OUTPUTS_DIR / "hhi_results.csv"
    top5_csv = OUTPUTS_DIR / "top5_agents.csv"

    if not hhi_csv.exists():
        raise FileNotFoundError(f"Resultados não encontrados em {OUTPUTS_DIR}. Rode sem --only-charts primeiro.")

    hhi_results = pd.read_csv(hhi_csv)
    top5_agents = pd.read_csv(top5_csv) if top5_csv.exists() else pd.DataFrame()
    return hhi_results, top5_agents
