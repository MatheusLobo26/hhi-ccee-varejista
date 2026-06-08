"""Central configuration for hhi-ccee-varejista."""
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
DATA_RAW = BASE_DIR / "data" / "raw"
DATA_PROCESSED = BASE_DIR / "data" / "processed"
DATA_CACHE = BASE_DIR / "data" / "cache"
OUTPUTS_DIR = BASE_DIR / "outputs"
REPORTS_DIR = BASE_DIR / "reports"

# ── API ───────────────────────────────────────────────────────────────────────
CCEE_BASE_URL = "https://dadosabertos.ccee.org.br/api/3/action/datastore_search"
PAGE_SIZE = 10_000

CCEE_RESOURCES = {
    2024: "6ee287fb-eeab-41b3-a67d-b5b4d77c6e46",
    2025: "34967af7-907b-4716-b733-1c00c9cbb599",
    2026: "ba1e573c-0048-415a-a6e2-eb26c5b7748a",
}

# ── Columns ───────────────────────────────────────────────────────────────────
RELEVANT_COLUMNS = [
    "MES_REFERENCIA",
    "COD_PERF_AGENTE",
    "SIGLA_PERFIL_AGENTE",
    "NOME_EMPRESARIAL",
    "ESTADO_UF_CARGA",
    "SUBMERCADO_CARGA",
    "COD_PERF_AGENTE_CONECTADO",
    "SIGLA_PERFIL_AGENTE_CONECTADO",
    "QTD_PARCELA_CARGA",
    "CONSUMO_TOTAL",
]

# ── HHI thresholds (DOJ/FTC) ──────────────────────────────────────────────────
HHI_MODERATE = 1_500
HHI_CONCENTRATED = 2_500
NHHI_MODERATE = 0.25
NHHI_CONCENTRATED = 0.50
NHHI_QUASI_MONOPOLY = 0.80

# ── Chart defaults ────────────────────────────────────────────────────────────
FIG_SIZE = (14, 6)
DPI = 150
PALETTE = "tab10"
