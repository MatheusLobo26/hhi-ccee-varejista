"""Unit tests for calculate_hhi.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
import pytest

from src.calculate_hhi import compute_hhi


def _make_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


# ── Monopoly ──────────────────────────────────────────────────────────────────

def test_monopoly_hhi():
    """Single agent → HHI = 10000, NHHI = 1.0."""
    df = _make_df([
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "DISTRIB_A",
         "NOME_EMPRESARIAL": "AGENTE X", "CONSUMO_TOTAL": 1000.0},
    ])
    hhi_results, _ = compute_hhi(df)
    row = hhi_results.iloc[0]
    assert row["HHI"] == pytest.approx(10_000.0, abs=1)
    assert row["NHHI"] == pytest.approx(1.0, abs=1e-6)
    assert row["N_AGENTES"] == 1


# ── Equal distribution ────────────────────────────────────────────────────────

@pytest.mark.parametrize("n", [2, 4, 5, 10])
def test_equidistributed_nhhi(n):
    """n agents with identical consumption → NHHI ≈ 0."""
    df = _make_df([
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "DISTRIB_B",
         "NOME_EMPRESARIAL": f"AGENTE {i}", "CONSUMO_TOTAL": 1000.0}
        for i in range(n)
    ])
    hhi_results, _ = compute_hhi(df)
    row = hhi_results.iloc[0]
    expected_hhi = 10_000 / n
    assert row["HHI"] == pytest.approx(expected_hhi, rel=1e-4)
    assert row["NHHI"] == pytest.approx(0.0, abs=1e-6)
    assert row["N_AGENTES"] == n


# ── Known values ──────────────────────────────────────────────────────────────

def test_three_agents_known_values():
    """
    3 agents with consumptions 600, 300, 100 (total=1000).
    s = [0.6, 0.3, 0.1]
    HHI = (0.36 + 0.09 + 0.01) × 10000 = 4600
    NHHI = (4600 - 10000/3) / (10000 - 10000/3)
         = (4600 - 3333.33) / (10000 - 3333.33)
         = 1266.67 / 6666.67 ≈ 0.19
    """
    df = _make_df([
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "DISTRIB_C",
         "NOME_EMPRESARIAL": "AGENTE A", "CONSUMO_TOTAL": 600.0},
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "DISTRIB_C",
         "NOME_EMPRESARIAL": "AGENTE B", "CONSUMO_TOTAL": 300.0},
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "DISTRIB_C",
         "NOME_EMPRESARIAL": "AGENTE C", "CONSUMO_TOTAL": 100.0},
    ])
    hhi_results, top5 = compute_hhi(df)
    row = hhi_results.iloc[0]

    assert row["HHI"] == pytest.approx(4_600.0, abs=1)
    assert row["NHHI"] == pytest.approx(0.19, abs=0.005)
    assert row["N_AGENTES"] == 3
    assert row["CONSUMO_TOTAL_MERCADO"] == pytest.approx(1000.0)

    # Top-5: rank 1 should be AGENTE A
    assert not top5.empty
    top_row = top5[top5["RANK"] == 1].iloc[0]
    assert top_row["NOME_EMPRESARIAL"] == "AGENTE A"
    assert top_row["MARKET_SHARE_PCT"] == pytest.approx(60.0, abs=0.01)


# ── Multiple periods ──────────────────────────────────────────────────────────

def test_multiple_months():
    """Two months for same distributor → two separate HHI rows."""
    df = _make_df([
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "D", "NOME_EMPRESARIAL": "X", "CONSUMO_TOTAL": 500.0},
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "D", "NOME_EMPRESARIAL": "Y", "CONSUMO_TOTAL": 500.0},
        {"MES_REFERENCIA": 202502, "SIGLA_PERFIL_AGENTE_CONECTADO": "D", "NOME_EMPRESARIAL": "X", "CONSUMO_TOTAL": 800.0},
        {"MES_REFERENCIA": 202502, "SIGLA_PERFIL_AGENTE_CONECTADO": "D", "NOME_EMPRESARIAL": "Y", "CONSUMO_TOTAL": 200.0},
    ])
    hhi_results, _ = compute_hhi(df)
    assert len(hhi_results) == 2
    m1 = hhi_results[hhi_results["MES_REFERENCIA"] == 202501].iloc[0]
    m2 = hhi_results[hhi_results["MES_REFERENCIA"] == 202502].iloc[0]
    assert m1["HHI"] == pytest.approx(5_000.0, abs=1)
    assert m2["HHI"] == pytest.approx(6_800.0, abs=1)


# ── Zero consumption filtered ─────────────────────────────────────────────────

def test_zero_consumption_excluded():
    """Rows with CONSUMO_TOTAL = 0 must not affect HHI (they should be pre-filtered)."""
    df = _make_df([
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "E", "NOME_EMPRESARIAL": "A", "CONSUMO_TOTAL": 1000.0},
        {"MES_REFERENCIA": 202501, "SIGLA_PERFIL_AGENTE_CONECTADO": "E", "NOME_EMPRESARIAL": "B", "CONSUMO_TOTAL": 0.0},
    ])
    # Pre-filter as fetch_data.py would do
    df = df[df["CONSUMO_TOTAL"] > 0]
    hhi_results, _ = compute_hhi(df)
    row = hhi_results.iloc[0]
    assert row["HHI"] == pytest.approx(10_000.0, abs=1)
    assert row["N_AGENTES"] == 1
