"""Entry point: fetch → calculate → audit → visualize."""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config import (
    DATA_CACHE,
    DATA_PROCESSED,
    DATA_RAW,
    OUTPUTS_DIR,
    REPORTS_DIR,
)


def _clean(yes: bool = False):
    """Remove all generated files, keeping data/raw/ intact."""
    import shutil

    targets = [DATA_CACHE, DATA_PROCESSED, OUTPUTS_DIR, REPORTS_DIR]
    total_files = sum(len(list(d.rglob("*"))) for d in targets if d.exists())

    if total_files == 0:
        print("  Nada a limpar.")
        return

    print(f"  Serão removidos {total_files} arquivos/pastas em:")
    for t in targets:
        if t.exists():
            print(f"    {t}")

    if not yes:
        resp = input("\n  Confirmar limpeza? [s/N] ").strip().lower()
        if resp not in ("s", "sim", "y", "yes"):
            print("  Cancelado.")
            return

    for d in targets:
        if d.exists():
            shutil.rmtree(d)
            print(f"  [removido] {d}")

    _ensure_dirs()
    print("  [ok] Pastas recriadas vazias (data/raw/ preservado).")


def _ensure_dirs():
    for d in [
        DATA_RAW, DATA_PROCESSED, DATA_CACHE, OUTPUTS_DIR,
        REPORTS_DIR / "hhi_trend",
        REPORTS_DIR / "nhhi_trend",
        REPORTS_DIR / "top5",
        REPORTS_DIR / "heatmap",
    ]:
        d.mkdir(parents=True, exist_ok=True)


def _parse_args():
    parser = argparse.ArgumentParser(
        description="Calcula HHI do mercado varejista de energia elétrica (CCEE).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python main.py                          # baixa da API e roda tudo
  python main.py --skip-download          # usa data/processed/ ou data/raw/ (sem API)
  python main.py --only-charts            # só gráficos (outputs já existem)
  python main.py --audit-only             # só auditoria nos outputs já calculados
  python main.py --no-audit               # pula auditoria (modo rápido)
  python main.py --distribuidora ELEKTRO  # filtra uma distribuidora
  python main.py --year 2025              # filtra por ano
  python main.py --force-refresh          # reforça re-download mesmo com cache

Modo manual (sem acesso à API):
  1. Baixe os CSVs em https://dadosabertos.ccee.org.br (buscar "Varejista")
  2. Salve qualquer CSV baixado em data/raw/ (qualquer nome)
  3. python main.py --skip-download
""",
    )
    parser.add_argument("--clean", action="store_true",
                        help="Remove cache, processed, outputs e reports. Preserva data/raw/.")
    parser.add_argument("--yes", "-y", action="store_true",
                        help="Confirma --clean sem pedir input interativo.")
    parser.add_argument("--skip-download", action="store_true",
                        help="Pula o download. Usa data/processed/ ou data/raw/ (CSVs colocados manualmente).")
    parser.add_argument("--only-charts", action="store_true", help="Só gera gráficos a partir de outputs calculados.")
    parser.add_argument("--audit-only",  action="store_true", help="Só roda auditoria nos outputs já calculados.")
    parser.add_argument("--no-audit",    action="store_true", help="Pula auditoria (modo rápido).")
    parser.add_argument("--force-refresh", action="store_true", help="Ignora cache e baixa novamente da API.")
    parser.add_argument("--distribuidora", type=str, default=None)
    parser.add_argument("--year",          type=int, default=None)
    return parser.parse_args()


def _count_files(directory: Path, pattern: str) -> int:
    return len(list(directory.glob(pattern))) if directory.exists() else 0


def main():
    args = _parse_args()
    _ensure_dirs()

    if args.clean:
        _clean(yes=args.yes)
        return

    t0 = time.time()

    print("=" * 60)
    print("  HHI — Mercado Varejista de Energia Elétrica (CCEE)")
    print("=" * 60)

    # ── Audit-only shortcut ───────────────────────────────────────
    if args.audit_only:
        print("\n[auditoria] Carregando resultados calculados...")
        from src.calculate_hhi import load_results
        from src.fetch_data import load_processed
        from src.audit_hhi import run_audit, export_audit_xlsx

        hhi_results, top5_agents = load_results()
        df_raw = load_processed()

        if args.distribuidora:
            hhi_results = hhi_results[hhi_results["SIGLA_PERFIL_AGENTE_CONECTADO"].str.contains(args.distribuidora, case=False, na=False)]
            df_raw = df_raw[df_raw["SIGLA_PERFIL_AGENTE_CONECTADO"].str.contains(args.distribuidora, case=False, na=False)]
        if args.year:
            hhi_results = hhi_results[hhi_results["ANO"] == args.year]

        audit_result = run_audit(df_raw, hhi_results)
        print("\n  Exportando audit_report.xlsx...")
        export_audit_xlsx(audit_result)
        _print_final(t0, hhi_results, top5_agents, audit_result)
        return

    # ── Step 1: Data acquisition ──────────────────────────────────
    if not args.only_charts:
        if args.skip_download:
            print("\n[1/4] Carregando dados processados (--skip-download)...")
            from src.fetch_data import load_processed
            df = load_processed()
        else:
            print("\n[1/4] Baixando dados da API CCEE...")
            from src.fetch_data import fetch_all
            df = fetch_all(force_refresh=args.force_refresh)

        if args.year:
            df = df[df["MES_REFERENCIA"].astype(str).str[:4].astype(int) == args.year]
            print(f"  Filtrado para ano {args.year}: {len(df):,} registros")
        if args.distribuidora:
            df = df[df["SIGLA_PERFIL_AGENTE_CONECTADO"].str.contains(args.distribuidora, case=False, na=False)]
            print(f"  Filtrado para distribuidora '{args.distribuidora}': {len(df):,} registros")

        if df.empty:
            print("  [erro] Nenhum dado após filtros.")
            sys.exit(1)

        df_raw_for_audit = df.copy()

        # ── Step 2: Calculate HHI ─────────────────────────────────
        print("\n[2/4] Calculando HHI / NHHI...")
        from src.calculate_hhi import compute_hhi, save_results
        hhi_results, top5_agents = compute_hhi(df)
        save_results(hhi_results, top5_agents)

        print(f"\n  Distribuidoras analisadas : {hhi_results['SIGLA_PERFIL_AGENTE_CONECTADO'].nunique()}")
        print(f"  Meses cobertos            : {hhi_results['MES_REFERENCIA'].nunique()}")
        print(f"  HHI médio geral           : {hhi_results['HHI'].mean():.0f}")
        print(f"  HHI máximo                : {hhi_results['HHI'].max():.0f}"
              f"  ({hhi_results.loc[hhi_results['HHI'].idxmax(), 'SIGLA_PERFIL_AGENTE_CONECTADO']})")

        # ── Step 2b: NHHI Excel ───────────────────────────────────
        print("\n  Exportando nhhi_analysis.xlsx...")
        from src.export_nhhi import export_nhhi_xlsx
        export_nhhi_xlsx(hhi_results, top5_agents)

        # ── Step 3: Audit ─────────────────────────────────────────
        audit_result = None
        if not args.no_audit:
            print("\n[3/4] Auditoria...")
            from src.audit_hhi import run_audit, export_audit_xlsx
            audit_result = run_audit(df_raw_for_audit, hhi_results)
            print("\n  Exportando audit_report.xlsx...")
            export_audit_xlsx(audit_result)
        else:
            print("\n[3/4] Auditoria ignorada (--no-audit).")

    else:
        print("\n[1-3/4] --only-charts: carregando resultados calculados...")
        from src.calculate_hhi import load_results
        hhi_results, top5_agents = load_results()

        if args.distribuidora:
            hhi_results = hhi_results[hhi_results["SIGLA_PERFIL_AGENTE_CONECTADO"].str.contains(args.distribuidora, case=False, na=False)]
            if not top5_agents.empty:
                top5_agents = top5_agents[top5_agents["SIGLA_PERFIL_AGENTE_CONECTADO"].str.contains(args.distribuidora, case=False, na=False)]
        if args.year:
            hhi_results = hhi_results[hhi_results["ANO"] == args.year]

        audit_result = None

    # ── Step 4: Visualise ─────────────────────────────────────────
    print("\n[4/4] Gerando gráficos...")
    from src.visualize import generate_all_charts
    generate_all_charts(hhi_results, top5_agents, distribuidora=args.distribuidora)

    _print_final(t0, hhi_results, top5_agents, audit_result)


def _print_final(t0: float, hhi_results, top5_agents, audit_result):
    elapsed = time.time() - t0
    n_errors = len(audit_result["erros"]) if audit_result else "—"

    print("\n" + "=" * 60)
    print(f"  CONCLUÍDO em {elapsed:.1f}s")
    print("  Outputs gerados:")
    print(f"    outputs/hhi_results.csv      ({len(hhi_results):,} linhas)")
    if not top5_agents.empty:
        print(f"    outputs/top5_agents.csv      ({len(top5_agents):,} linhas)")
    print(f"    outputs/summary.xlsx")
    print(f"    outputs/nhhi_analysis.xlsx   (5 abas)")
    if audit_result is not None:
        print(f"    outputs/audit_report.xlsx   (4 abas, {n_errors} erros/avisos)")
    print(f"    reports/hhi_trend/           ({_count_files(REPORTS_DIR/'hhi_trend', '*.png')} gráficos)")
    print(f"    reports/nhhi_trend/          ({_count_files(REPORTS_DIR/'nhhi_trend', '*.png')} gráficos)")
    print(f"    reports/top5/                ({_count_files(REPORTS_DIR/'top5', '*.png')} gráficos)")
    print(f"    reports/heatmap/             ({_count_files(REPORTS_DIR/'heatmap', '*.png')} gráficos)")
    print("=" * 60)


if __name__ == "__main__":
    main()
