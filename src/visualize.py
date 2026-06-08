"""Generate all charts from HHI results."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns

from config import (
    DPI,
    FIG_SIZE,
    HHI_CONCENTRATED,
    HHI_MODERATE,
    NHHI_CONCENTRATED,
    NHHI_MODERATE,
    NHHI_QUASI_MONOPOLY,
    PALETTE,
    REPORTS_DIR,
)

warnings.filterwarnings("ignore")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _month_label(mes_ref: int) -> str:
    """Convert 202501 → 'Jan/25'."""
    months = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    y = str(mes_ref)[:4][2:]
    m = int(str(mes_ref)[4:])
    return f"{months[m - 1]}/{y}"


def _add_month_labels(ax, x_vals):
    ax.set_xticks(range(len(x_vals)))
    ax.set_xticklabels([_month_label(v) for v in x_vals], rotation=45, ha="right", fontsize=8)


def _save(fig, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    print(f"  [chart] {path}")


# ── Chart 1 & 2 — HHI / NHHI trend lines ─────────────────────────────────────

def _trend_chart(
    df: pd.DataFrame,
    metric: str,
    title: str,
    ylabel: str,
    ref_lines: list[tuple[float, str]],
    out_dir: Path,
    suffix: str,
    distribuidora: str | None = None,
):
    distrib_filter = df if distribuidora is None else df[df["SIGLA_PERFIL_AGENTE_CONECTADO"] == distribuidora]
    distributors = sorted(distrib_filter["SIGLA_PERFIL_AGENTE_CONECTADO"].unique())
    x_vals = sorted(df["MES_REFERENCIA"].unique())
    x_idx = {v: i for i, v in enumerate(x_vals)}

    fig, ax = plt.subplots(figsize=FIG_SIZE)
    palette = sns.color_palette(PALETTE, len(distributors))

    for dist, color in zip(distributors, palette):
        sub = df[df["SIGLA_PERFIL_AGENTE_CONECTADO"] == dist].sort_values("MES_REFERENCIA")
        xs = [x_idx[m] for m in sub["MES_REFERENCIA"]]
        ax.plot(xs, sub[metric], marker="o", markersize=3, linewidth=1.5, label=dist, color=color)

    for val, label in ref_lines:
        ax.axhline(val, color="red", linestyle="--", linewidth=1, alpha=0.7, label=label)

    _add_month_labels(ax, x_vals)
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.legend(fontsize=7, ncol=3, loc="upper left", framealpha=0.6)
    ax.grid(axis="y", alpha=0.3)

    fname = f"{suffix}_all.png" if distribuidora is None else f"{suffix}_{distribuidora}.png"
    _save(fig, out_dir / fname)


def plot_hhi_trend(df: pd.DataFrame, distribuidora: str | None = None):
    out_dir = REPORTS_DIR / "hhi_trend"
    ref_lines = [(HHI_MODERATE, f"Moderado ({HHI_MODERATE})"), (HHI_CONCENTRATED, f"Concentrado ({HHI_CONCENTRATED})")]
    _trend_chart(df, "HHI", "Evolução do HHI — Mercado Varejista de Energia", "HHI", ref_lines, out_dir, "hhi_trend", distribuidora)

    # Individual charts per distributor (only in full run)
    if distribuidora is None:
        for dist in df["SIGLA_PERFIL_AGENTE_CONECTADO"].unique():
            _trend_chart(df, "HHI", f"HHI — {dist}", "HHI", ref_lines, out_dir, "hhi_trend", dist)


def plot_nhhi_trend(df: pd.DataFrame, distribuidora: str | None = None):
    out_dir = REPORTS_DIR / "hhi_trend"
    ref_lines = [(NHHI_MODERATE, f"NHHI={NHHI_MODERATE}"), (NHHI_CONCENTRATED, f"NHHI={NHHI_CONCENTRATED}")]
    _trend_chart(df, "NHHI", "Evolução do NHHI — Mercado Varejista de Energia", "NHHI (0–1)", ref_lines, out_dir, "nhhi_trend", distribuidora)

    if distribuidora is None:
        for dist in df["SIGLA_PERFIL_AGENTE_CONECTADO"].unique():
            _trend_chart(df, "NHHI", f"NHHI — {dist}", "NHHI (0–1)", ref_lines, out_dir, "nhhi_trend", dist)


# ── Chart 3 — N_AGENTES trend ─────────────────────────────────────────────────

def plot_nagentes_trend(df: pd.DataFrame, distribuidora: str | None = None):
    out_dir = REPORTS_DIR / "hhi_trend"
    ref_lines = []
    _trend_chart(df, "N_AGENTES", "Número de Agentes Varejistas por Distribuidora", "N° Agentes", ref_lines, out_dir, "nagentes_trend", distribuidora)


# ── Chart 4 — Top-5 bar chart ─────────────────────────────────────────────────

def plot_top5(top5: pd.DataFrame, distribuidora: str | None = None):
    if top5.empty:
        print("  [aviso] top5_agents vazio — pulando gráfico top5.")
        return

    last_mes = top5["MES_REFERENCIA"].max()
    label = _month_label(last_mes)
    data = top5[top5["MES_REFERENCIA"] == last_mes]

    if distribuidora:
        data = data[data["SIGLA_PERFIL_AGENTE_CONECTADO"] == distribuidora]

    distributors = sorted(data["SIGLA_PERFIL_AGENTE_CONECTADO"].unique())
    out_dir = REPORTS_DIR / "top5"

    for dist in distributors:
        sub = data[data["SIGLA_PERFIL_AGENTE_CONECTADO"] == dist].sort_values("RANK")
        if sub.empty:
            continue

        fig, ax = plt.subplots(figsize=(10, 4))
        colors = sns.color_palette(PALETTE, len(sub))
        bars = ax.barh(sub["NOME_EMPRESARIAL"][::-1], sub["MARKET_SHARE_PCT"][::-1], color=colors[::-1])

        for bar, pct in zip(bars, sub["MARKET_SHARE_PCT"][::-1]):
            ax.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height() / 2,
                    f"{pct:.1f}%", va="center", fontsize=9)

        ax.set_title(f"Top 5 Varejistas — {dist} ({label})", fontsize=12, fontweight="bold")
        ax.set_xlabel("Market Share (%)")
        ax.set_xlim(0, min(100, sub["MARKET_SHARE_PCT"].max() * 1.2))
        ax.grid(axis="x", alpha=0.3)

        fname = f"top5_{dist}_{last_mes}.png"
        _save(fig, out_dir / fname)


# ── Chart 5 & 6 — Heatmaps ───────────────────────────────────────────────────

def _heatmap(df: pd.DataFrame, metric: str, title: str, cmap: str, fmt: str, out_path: Path):
    pivot = df.pivot_table(index="SIGLA_PERFIL_AGENTE_CONECTADO", columns="MES_REFERENCIA", values=metric, aggfunc="mean")
    pivot.columns = [_month_label(c) for c in pivot.columns]

    fig_h = max(6, len(pivot) * 0.4)
    fig_w = max(12, len(pivot.columns) * 0.6)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))

    sns.heatmap(pivot, ax=ax, cmap=cmap, annot=True, fmt=fmt, linewidths=0.5,
                cbar_kws={"shrink": 0.6}, annot_kws={"size": 7})
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.tick_params(axis="x", rotation=45, labelsize=8)
    ax.tick_params(axis="y", rotation=0, labelsize=8)
    _save(fig, out_path)


def plot_heatmap_hhi(df: pd.DataFrame):
    _heatmap(df, "HHI", "Heatmap HHI — Distribuidoras × Meses", "YlOrRd", ".0f",
             REPORTS_DIR / "heatmap" / "heatmap_hhi.png")


def plot_heatmap_nagentes(df: pd.DataFrame):
    _heatmap(df, "N_AGENTES", "Heatmap N° Agentes — Distribuidoras × Meses", "YlGn", ".0f",
             REPORTS_DIR / "heatmap" / "heatmap_nagentes.png")


# ── Chart 6 — Enhanced NHHI trend (reports/nhhi_trend/) ──────────────────────

def plot_nhhi_enhanced(df: pd.DataFrame, distribuidora: str | None = None):
    """NHHI trend with 3 reference lines (0.25, 0.50, 0.80) in reports/nhhi_trend/."""
    out_dir = REPORTS_DIR / "nhhi_trend"
    out_dir.mkdir(parents=True, exist_ok=True)

    ref_lines = [
        (NHHI_MODERATE,       ("--", "gold",   f"Moderado ({NHHI_MODERATE})")),
        (NHHI_CONCENTRATED,   ("--", "orange",  f"Alto ({NHHI_CONCENTRATED})")),
        (NHHI_QUASI_MONOPOLY, ("--", "red",     f"Quase-monopólio ({NHHI_QUASI_MONOPOLY})")),
    ]

    sub_df = df if distribuidora is None else df[df["SIGLA_PERFIL_AGENTE_CONECTADO"] == distribuidora]
    distributors = sorted(sub_df["SIGLA_PERFIL_AGENTE_CONECTADO"].unique())
    x_vals = sorted(df["MES_REFERENCIA"].unique())
    x_idx = {v: i for i, v in enumerate(x_vals)}

    fig, ax = plt.subplots(figsize=FIG_SIZE)
    palette = sns.color_palette(PALETTE, len(distributors))

    for dist, color in zip(distributors, palette):
        s = df[df["SIGLA_PERFIL_AGENTE_CONECTADO"] == dist].sort_values("MES_REFERENCIA")
        xs = [x_idx[m] for m in s["MES_REFERENCIA"]]
        ax.plot(xs, s["NHHI"], marker="o", markersize=3, linewidth=1.5, label=dist, color=color)

    for val, (ls, col, lbl) in ref_lines:
        ax.axhline(val, color=col, linestyle=ls, linewidth=1.2, alpha=0.85, label=lbl)

    _add_month_labels(ax, x_vals)
    ax.set_title("Evolução do NHHI (HHI Normalizado) por Área de Concessão", fontsize=13, fontweight="bold")
    ax.set_ylabel("NHHI (0 – 1)")
    ax.set_ylim(-0.02, 1.05)
    ax.legend(fontsize=7, ncol=3, loc="upper left", framealpha=0.6)
    ax.grid(axis="y", alpha=0.3)

    fname = "nhhi_enhanced_all.png" if distribuidora is None else f"nhhi_enhanced_{distribuidora}.png"
    _save(fig, out_dir / fname)

    if distribuidora is None:
        for dist in distributors:
            plot_nhhi_enhanced(df, dist)


# ── Chart 7 — Scatter HHI × NHHI bubble ──────────────────────────────────────

def plot_scatter_hhi_nhhi(df: pd.DataFrame):
    out_dir = REPORTS_DIR / "nhhi_trend"
    out_dir.mkdir(parents=True, exist_ok=True)

    last_mes = df["MES_REFERENCIA"].max()
    data = df[df["MES_REFERENCIA"] == last_mes].copy()
    if data.empty:
        return

    label = _month_label(last_mes)
    fig, ax = plt.subplots(figsize=(12, 8))

    # Bubble size proportional to N_AGENTES
    sizes = (data["N_AGENTES"] / data["N_AGENTES"].max() * 400 + 20).clip(lower=20)
    sc = ax.scatter(
        data["HHI"], data["NHHI"],
        s=sizes,
        c=np.log1p(data["CONSUMO_TOTAL_MERCADO"]),
        cmap="viridis", alpha=0.75, edgecolors="white", linewidths=0.5,
    )
    plt.colorbar(sc, ax=ax, label="log(Consumo Total MWh)")

    # Label top-10 and bottom-10 by HHI
    label_df = pd.concat([data.nlargest(10, "HHI"), data.nsmallest(10, "HHI")]).drop_duplicates()
    for _, row in label_df.iterrows():
        ax.annotate(
            row["SIGLA_PERFIL_AGENTE_CONECTADO"],
            (row["HHI"], row["NHHI"]),
            fontsize=6, ha="left", va="bottom",
            xytext=(3, 3), textcoords="offset points",
        )

    # Reference lines
    ax.axvline(HHI_MODERATE,     color="gold",  linestyle="--", linewidth=1, alpha=0.7)
    ax.axvline(HHI_CONCENTRATED, color="orange", linestyle="--", linewidth=1, alpha=0.7)
    ax.axhline(NHHI_MODERATE,    color="gold",  linestyle="--", linewidth=1, alpha=0.7)
    ax.axhline(NHHI_CONCENTRATED, color="orange", linestyle="--", linewidth=1, alpha=0.7)

    # Quadrant annotations
    ax.text(300,  0.95, "Mercado competitivo\n(muitos agentes equilibrados)", fontsize=8, color="green",  alpha=0.6, ha="left")
    ax.text(7500, 0.95, "Monopólio / oligopólio\n(firmas dominantes)",         fontsize=8, color="red",    alpha=0.6, ha="right")
    ax.text(7500, 0.05, "Alta concentração\n(poucos agentes, mas n>1)",         fontsize=8, color="orange", alpha=0.6, ha="right")

    ax.set_xlabel("HHI", fontsize=11)
    ax.set_ylabel("NHHI (0 – 1)", fontsize=11)
    ax.set_title(f"Scatter HHI × NHHI por Distribuidora — {label}\n(tamanho = N_AGENTES; cor = consumo)", fontsize=12, fontweight="bold")
    ax.set_xlim(-100, 10_200)
    ax.set_ylim(-0.02, 1.05)
    ax.grid(alpha=0.2)

    _save(fig, out_dir / "scatter_hhi_nhhi.png")


# ── Chart 8 — HHI & NHHI distributions ───────────────────────────────────────

def plot_distribuicao_hhi_nhhi(df: pd.DataFrame):
    out_dir = REPORTS_DIR / "nhhi_trend"
    out_dir.mkdir(parents=True, exist_ok=True)

    last_mes = df["MES_REFERENCIA"].max()
    data = df[df["MES_REFERENCIA"] == last_mes]
    if data.empty:
        return
    label = _month_label(last_mes)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    # ── HHI histogram ─────────────────────────────────────────────────────────
    hhi_bins = [0, HHI_MODERATE, HHI_CONCENTRATED, 5_000, 7_500, 10_001]
    hhi_colors = ["#2ecc71", "#f1c40f", "#e67e22", "#e74c3c", "#c0392b"]
    hhi_vals = data["HHI"].values
    counts, edges = np.histogram(hhi_vals, bins=hhi_bins)

    for i, (count, color) in enumerate(zip(counts, hhi_colors)):
        width = edges[i + 1] - edges[i]
        bar = ax1.bar(edges[i] + width / 2, count, width=width * 0.9,
                      color=color, edgecolor="white", linewidth=0.5)
        if count > 0:
            pct = count / len(hhi_vals) * 100
            ax1.text(edges[i] + width / 2, count + 0.3, f"{count}\n({pct:.0f}%)",
                     ha="center", va="bottom", fontsize=8)

    ax1.axvline(np.median(hhi_vals), color="black", linestyle="--", linewidth=1.5, label=f"Mediana {np.median(hhi_vals):.0f}")
    ax1.set_title(f"Distribuição HHI — {label}", fontsize=11, fontweight="bold")
    ax1.set_xlabel("HHI")
    ax1.set_ylabel("N° Distribuidoras")
    ax1.legend(fontsize=9)
    ax1.set_xlim(0, 10_200)
    ax1.grid(axis="y", alpha=0.3)

    # ── NHHI histogram ────────────────────────────────────────────────────────
    nhhi_bins = np.arange(0, 1.11, 0.1)
    nhhi_vals = data["NHHI"].values

    def _nhhi_color(center):
        if center < NHHI_MODERATE:
            return "#2ecc71"
        elif center < NHHI_CONCENTRATED:
            return "#f1c40f"
        elif center < NHHI_QUASI_MONOPOLY:
            return "#e67e22"
        return "#e74c3c"

    counts2, edges2 = np.histogram(nhhi_vals, bins=nhhi_bins)
    for i, count in enumerate(counts2):
        mid = (edges2[i] + edges2[i + 1]) / 2
        ax2.bar(mid, count, width=0.09, color=_nhhi_color(mid), edgecolor="white", linewidth=0.5)
        if count > 0:
            pct = count / len(nhhi_vals) * 100
            ax2.text(mid, count + 0.15, f"{count}\n({pct:.0f}%)", ha="center", va="bottom", fontsize=7)

    ax2.axvline(np.median(nhhi_vals), color="black", linestyle="--", linewidth=1.5, label=f"Mediana {np.median(nhhi_vals):.2f}")
    ax2.set_title(f"Distribuição NHHI — {label}", fontsize=11, fontweight="bold")
    ax2.set_xlabel("NHHI")
    ax2.set_ylabel("N° Distribuidoras")
    ax2.set_xlim(-0.05, 1.1)
    ax2.legend(fontsize=9)
    ax2.grid(axis="y", alpha=0.3)

    _save(fig, out_dir / "distribuicao_hhi_nhhi.png")


# ── Chart 9 — Ranked grouped bar HHI vs NHHI ─────────────────────────────────

def plot_ranking_hhi_nhhi(df: pd.DataFrame):
    out_dir = REPORTS_DIR / "nhhi_trend"
    out_dir.mkdir(parents=True, exist_ok=True)

    last_mes = df["MES_REFERENCIA"].max()
    data = (df[df["MES_REFERENCIA"] == last_mes]
            .sort_values("HHI", ascending=False)
            .head(20)
            .reset_index(drop=True))
    if data.empty:
        return
    label = _month_label(last_mes)

    def _bar_color(hhi):
        if hhi < HHI_MODERATE:
            return "#2ecc71"
        elif hhi <= HHI_CONCENTRATED:
            return "#f1c40f"
        else:
            return "#e74c3c"

    labels  = data["SIGLA_PERFIL_AGENTE_CONECTADO"]
    hhi_v   = data["HHI"].values
    nhhi_v  = data["NHHI"].values * 10_000  # scale to 0-10000

    y = np.arange(len(labels))
    height = 0.35

    fig, ax = plt.subplots(figsize=(12, max(8, len(labels) * 0.5)))
    colors = [_bar_color(h) for h in hhi_v]

    bars1 = ax.barh(y + height / 2, hhi_v,  height=height, color=colors, alpha=0.9, label="HHI")
    bars2 = ax.barh(y - height / 2, nhhi_v, height=height, color=colors, alpha=0.5, label="NHHI × 10.000", hatch="//")

    for bar, val in zip(bars1, hhi_v):
        ax.text(bar.get_width() + 50, bar.get_y() + bar.get_height() / 2,
                f"{val:.0f}", va="center", fontsize=7)
    for bar, val in zip(bars2, nhhi_v):
        ax.text(bar.get_width() + 50, bar.get_y() + bar.get_height() / 2,
                f"{val / 10_000:.3f}", va="center", fontsize=7)

    ax.axvline(HHI_MODERATE,     color="gold",  linestyle="--", linewidth=1, alpha=0.7)
    ax.axvline(HHI_CONCENTRATED, color="orange", linestyle="--", linewidth=1, alpha=0.7)

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("HHI  /  NHHI × 10.000")
    ax.set_title(f"Ranking HHI vs NHHI — Top 20 Distribuidoras ({label})\n(barras hachuradas = NHHI × 10.000)", fontsize=12, fontweight="bold")
    ax.legend(fontsize=9, loc="lower right")
    ax.set_xlim(0, 11_000)
    ax.grid(axis="x", alpha=0.3)

    _save(fig, out_dir / "ranking_hhi_nhhi.png")


# ── Chart 10 — NHHI heatmap ───────────────────────────────────────────────────

def plot_heatmap_nhhi(df: pd.DataFrame):
    _heatmap(df, "NHHI", "Heatmap NHHI — Distribuidoras × Meses", "RdYlGn_r", ".2f",
             REPORTS_DIR / "heatmap" / "heatmap_nhhi.png")


# ── Orchestrator ─────────────────────────────────────────────────────────────

def generate_all_charts(hhi_results: pd.DataFrame, top5_agents: pd.DataFrame, distribuidora: str | None = None):
    df = hhi_results.copy()
    if distribuidora:
        df = df[df["SIGLA_PERFIL_AGENTE_CONECTADO"] == distribuidora]
        top5_agents = top5_agents[top5_agents["SIGLA_PERFIL_AGENTE_CONECTADO"] == distribuidora] if not top5_agents.empty else top5_agents

    print("\n--- Gerando gráficos ---")
    plot_hhi_trend(df, distribuidora)
    plot_nhhi_trend(df, distribuidora)
    plot_nagentes_trend(df, distribuidora)
    plot_top5(top5_agents, distribuidora)
    plot_heatmap_hhi(df)
    plot_heatmap_nagentes(df)
    # New charts (6-10)
    plot_nhhi_enhanced(df, distribuidora)
    plot_scatter_hhi_nhhi(df)
    plot_distribuicao_hhi_nhhi(df)
    plot_ranking_hhi_nhhi(df)
    plot_heatmap_nhhi(df)
    print("--- Gráficos concluídos ---")
