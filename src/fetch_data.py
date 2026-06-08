"""Download and consolidate CCEE retail market data."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import requests
import pandas as pd
from tqdm import tqdm

from config import (
    CCEE_BASE_URL,
    CCEE_RESOURCES,
    DATA_RAW,
    DATA_PROCESSED,
    DATA_CACHE,
    PAGE_SIZE,
    RELEVANT_COLUMNS,
)

_API_403_HINT = """
  A API CCEE retornou 403 Forbidden.
  Isso costuma ocorrer durante janelas de manutenção do portal dadosabertos.ccee.org.br.

  ALTERNATIVA — coloque os CSVs manualmente e rode com --skip-download:
    1. Acesse https://dadosabertos.ccee.org.br e baixe o dataset de Varejistas
    2. Salve qualquer CSV baixado dentro de data/raw/  (qualquer nome serve)
    3. Execute:  python main.py --skip-download
"""


def _read_csv_auto(path: Path) -> pd.DataFrame:
    """Read a CSV detecting separator (';' or ',') and encoding automatically."""
    # Sniff separator from first line
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        first_line = fh.readline()
    sep = ";" if first_line.count(";") >= first_line.count(",") else ","
    return pd.read_csv(path, sep=sep, dtype=str, encoding="utf-8-sig", on_bad_lines="skip")


def _fetch_year(year: int, resource_id: str, force_refresh: bool = False) -> pd.DataFrame:
    cache_path = DATA_CACHE / f"varejista_{year}.csv"
    raw_path = DATA_RAW / f"varejista_{year}.csv"

    if not force_refresh and cache_path.exists():
        print(f"  [cache] {year} — usando {cache_path}")
        return pd.read_csv(cache_path, dtype=str)

    # Fall back to raw file if it was placed manually and cache is absent
    if not force_refresh and raw_path.exists():
        print(f"  [raw]   {year} — usando arquivo manual em {raw_path}")
        df = _read_csv_auto(raw_path)
        df.to_csv(cache_path, index=False)
        return df

    print(f"  [api]   {year} — baixando resource_id={resource_id}")
    records = []
    offset = 0

    try:
        resp = requests.get(
            CCEE_BASE_URL,
            params={"resource_id": resource_id, "limit": PAGE_SIZE, "offset": 0},
            timeout=60,
        )
        if resp.status_code == 403:
            print(_API_403_HINT)
            raise SystemExit(1)
        resp.raise_for_status()
    except requests.exceptions.ConnectionError as exc:
        print(f"\n  [erro] Não foi possível conectar à API CCEE: {exc}")
        print(_API_403_HINT)
        raise SystemExit(1)

    payload = resp.json()

    if not payload.get("success"):
        raise RuntimeError(f"API retornou erro para {year}: {payload.get('error')}")

    total = payload["result"]["total"]
    records.extend(payload["result"]["records"])
    offset += PAGE_SIZE

    with tqdm(total=total, initial=len(records), unit="reg", desc=f"  {year}") as pbar:
        while offset < total:
            resp = requests.get(
                CCEE_BASE_URL,
                params={"resource_id": resource_id, "limit": PAGE_SIZE, "offset": offset},
                timeout=60,
            )
            resp.raise_for_status()
            batch = resp.json()["result"]["records"]
            if not batch:
                break
            records.extend(batch)
            pbar.update(len(batch))
            offset += PAGE_SIZE

    df = pd.DataFrame(records)

    # Keep only relevant columns that exist in the response
    cols = [c for c in RELEVANT_COLUMNS if c in df.columns]
    df = df[cols]

    raw_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(raw_path, index=False)
    df.to_csv(cache_path, index=False)
    print(f"  [ok]    {year} — {len(df):,} registros salvos em {raw_path}")
    return df


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Normalise string columns
    for col in ["NOME_EMPRESARIAL", "SIGLA_PERFIL_AGENTE", "SIGLA_PERFIL_AGENTE_CONECTADO"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.upper().str.replace(r"\s+", " ", regex=True)

    # Numeric conversion
    df["CONSUMO_TOTAL"] = pd.to_numeric(df["CONSUMO_TOTAL"], errors="coerce").fillna(0.0)
    df["MES_REFERENCIA"] = pd.to_numeric(df["MES_REFERENCIA"], errors="coerce").astype("Int64")

    # Drop rows with missing critical fields
    df = df.dropna(subset=["MES_REFERENCIA", "SIGLA_PERFIL_AGENTE_CONECTADO", "NOME_EMPRESARIAL"])

    # Filter out zero/negative consumption
    df = df[df["CONSUMO_TOTAL"] > 0]

    return df


def fetch_all(force_refresh: bool = False) -> pd.DataFrame:
    """Download all years (or read from data/raw/ if placed manually), consolidate."""
    frames = []
    for year, resource_id in CCEE_RESOURCES.items():
        df = _fetch_year(year, resource_id, force_refresh=force_refresh)
        df["_year_source"] = year
        frames.append(df)

    consolidated = pd.concat(frames, ignore_index=True)
    consolidated = _clean(consolidated)

    # Remove duplicates (same record across overlapping downloads)
    key_cols = [c for c in ["MES_REFERENCIA", "COD_PERF_AGENTE", "COD_PERF_AGENTE_CONECTADO"] if c in consolidated.columns]
    if key_cols:
        consolidated = consolidated.drop_duplicates(subset=key_cols)

    out_path = DATA_PROCESSED / "varejista_consolidado.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    consolidated.to_csv(out_path, index=False)
    print(f"\n[consolidado] {len(consolidated):,} registros → {out_path}")
    return consolidated


def load_processed() -> pd.DataFrame:
    """
    Load data for analysis without re-downloading from the API.

    Priority:
      1. data/processed/varejista_consolidado.csv  (already consolidated)
      2. data/raw/varejista_YYYY.csv               (manually placed files)
    """
    consolidated_path = DATA_PROCESSED / "varejista_consolidado.csv"
    if consolidated_path.exists():
        print(f"  [ok] Carregando {consolidated_path}")
        df = pd.read_csv(consolidated_path, dtype={"MES_REFERENCIA": "Int64", "CONSUMO_TOTAL": float})
        return _clean(df)

    # Try to consolidate from manually placed raw files (any CSV in data/raw/)
    raw_files = sorted(DATA_RAW.glob("*.csv"))
    if raw_files:
        print(f"  Consolidando {len(raw_files)} arquivo(s) bruto(s) de {DATA_RAW} ...")
        frames = []
        for f in raw_files:
            print(f"    → {f.name}")
            frames.append(_read_csv_auto(f))
        consolidated = pd.concat(frames, ignore_index=True)
        consolidated = _clean(consolidated)

        key_cols = [c for c in ["MES_REFERENCIA", "COD_PERF_AGENTE", "COD_PERF_AGENTE_CONECTADO"] if c in consolidated.columns]
        if key_cols:
            consolidated = consolidated.drop_duplicates(subset=key_cols)

        DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
        consolidated.to_csv(consolidated_path, index=False)
        print(f"  [ok] {len(consolidated):,} registros → {consolidated_path}")
        return consolidated

    raise FileNotFoundError(
        f"Nenhum dado encontrado.\n"
        f"  Opção A: rode 'python main.py' (sem flags) para baixar da API.\n"
        f"  Opção B: coloque os CSVs da CCEE em {DATA_RAW}/ (qualquer nome)\n"
        f"           e rode 'python main.py --skip-download'."
    )
