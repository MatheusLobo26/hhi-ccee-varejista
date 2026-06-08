# HHI — Mercado Varejista de Energia Elétrica (CCEE)

Ferramenta para calcular e visualizar o **Índice Herfindahl-Hirschman (HHI)** no mercado varejista de energia elétrica brasileiro, usando dados públicos da CCEE.

---

## 1. Sobre o projeto

### O que é o HHI?

O **Índice Herfindahl-Hirschman (HHI)** é a métrica padrão de concentração de mercado adotada por autoridades antitruste em todo o mundo (DOJ/FTC nos EUA, CADE no Brasil). É calculado como a soma dos quadrados das participações de mercado de todos os agentes:

```
HHI = Σ (s_i)² × 10.000
```

Onde `s_i` é a fração do mercado detida pelo agente `i`. O HHI varia de 0 (mercado atomizado) a 10.000 (monopólio absoluto).

#### Thresholds DOJ/FTC

| Faixa HHI | Classificação |
|-----------|--------------|
| < 1.500   | Competitivo  |
| 1.500 – 2.500 | Moderadamente concentrado |
| > 2.500   | Altamente concentrado |

### Por que medir concentração no varejo de energia?

Desde a abertura do mercado livre de energia (ANEEL/CCEE), **agentes varejistas** (comercializadores) intermediam a compra de energia entre geradores/distribuidoras e consumidores cativos e livres. O grau de competição nesse varejo impacta diretamente:

- Os preços pagos por consumidores industriais e comerciais;
- A eficiência alocativa do setor elétrico;
- A necessidade de intervenção regulatória.

### Contexto regulatório brasileiro

- **CCEE** (Câmara de Comercialização de Energia Elétrica): registra e liquida todas as transações de energia no SIN.
- **Distribuidoras** como mercado relevante geográfico: cada distribuidora (CEMIG, ENEL SP, ELEKTRO etc.) opera em uma área de concessão, sendo o mercado relevante para análise de concentração varejista.
- **SIGLA_PERFIL_AGENTE_CONECTADO** identifica a distribuidora à qual o consumo está associado.

---

## 2. Fonte de dados

**CCEE Dados Abertos** — [dadosabertos.ccee.org.br](https://dadosabertos.ccee.org.br)

| Ano | Resource ID |
|-----|-------------|
| 2024 | `6ee287fb-eeab-41b3-a67d-b5b4d77c6e46` |
| 2025 | `34967af7-907b-4716-b733-1c00c9cbb599` |
| 2026 | `ba1e573c-0048-415a-a6e2-eb26c5b7748a` |

### Campos utilizados

| Campo | Descrição |
|-------|-----------|
| `MES_REFERENCIA` | Mês de apuração no formato YYYYMM (ex: 202512) |
| `COD_PERF_AGENTE` | Código do perfil do agente varejista |
| `SIGLA_PERFIL_AGENTE` | Sigla do agente varejista |
| `NOME_EMPRESARIAL` | Razão social do agente varejista |
| `ESTADO_UF_CARGA` | UF da carga |
| `SUBMERCADO_CARGA` | Submercado elétrico (SE/CO, S, NE, N) |
| `COD_PERF_AGENTE_CONECTADO` | Código da distribuidora |
| `SIGLA_PERFIL_AGENTE_CONECTADO` | Sigla da distribuidora (mercado relevante) |
| `QTD_PARCELA_CARGA` | Quantidade de parcelas de carga |
| `CONSUMO_TOTAL` | Consumo total em MWh |

> **Nota sobre paginação:** a API retorna até 10.000 registros por chamada. O campo `result.total` indica o total de registros — o código itera automaticamente via `offset` até baixar tudo.

---

## 3. Metodologia

### Mercado relevante

Para cada combinação **(mês × distribuidora)**:
- **Mercado relevante geográfico**: área de concessão da distribuidora (`SIGLA_PERFIL_AGENTE_CONECTADO`)
- **Agentes**: varejistas identificados por `NOME_EMPRESARIAL`
- **Variável de mercado**: `CONSUMO_TOTAL` [MWh]

### Fórmulas

```
# Participação de mercado do agente i na distribuidora d no mês m
s_i = CONSUMO_TOTAL_i / Σ CONSUMO_TOTAL (todos os agentes em d, mês m)

# HHI (varia de 0 a 10.000)
HHI = Σ s_i² × 10.000

# Número de agentes
n = count(distinct NOME_EMPRESARIAL)

# NHHI — HHI normalizado (varia de 0 a 1)
NHHI = (HHI - (1/n) × 10.000) / (10.000 - (1/n) × 10.000)
```

O **NHHI** corrige para diferentes quantidades de firmas, permitindo comparação justa entre distribuidoras. Um HHI de 5.000 com 2 agentes é muito diferente de 5.000 com 10 agentes; o NHHI captura essa diferença.

### Referências

- U.S. DOJ/FTC *Horizontal Merger Guidelines* (2010) — [link](https://www.justice.gov/atr/horizontal-merger-guidelines-08192010)
- Tirole, J. *The Theory of Industrial Organization* (1988)
- CADE *Guia para Análise de Concentrações Horizontais* (2016)

---

## 4. Instalação

```bash
# Clone o repositório
git clone https://github.com/seu-usuario/hhi-ccee-varejista.git
cd hhi-ccee-varejista

# Crie e ative um ambiente virtual (recomendado)
python -m venv .venv
source .venv/bin/activate      # Linux/macOS
.venv\Scripts\activate         # Windows

# Instale as dependências
pip install -r requirements.txt
```

**Requisitos:** Python 3.10+

---

## 5. Uso

### Download automático (API CCEE disponível)

```bash
# Roda tudo: download → cálculo → gráficos
python main.py

# Força re-download mesmo com cache existente
python main.py --force-refresh
```

### Modo manual (API indisponível ou em manutenção)

O portal `dadosabertos.ccee.org.br` passa por janelas de manutenção periódicas
em que a API retorna 403. Nesses casos, baixe os arquivos manualmente:

1. Acesse [dadosabertos.ccee.org.br](https://dadosabertos.ccee.org.br) e pesquise por **"Varejista"**
2. Exporte cada dataset como CSV (um por ano)
3. Salve com os nomes exatos abaixo dentro da pasta `data/raw/`:
   ```
   data/raw/varejista_2024.csv
   data/raw/varejista_2025.csv
   data/raw/varejista_2026.csv
   ```
4. Execute:
   ```bash
   python main.py --skip-download
   ```

O código detecta automaticamente os arquivos em `data/raw/`, consolida e continua o pipeline normalmente.

### Outros comandos

```bash
# Pula download (usa data/processed/ ou data/raw/ já existentes)
python main.py --skip-download

# Só gera gráficos (resultados já calculados em outputs/)
python main.py --only-charts

# Filtra uma distribuidora específica
python main.py --distribuidora ELEKTRO

# Filtra por ano
python main.py --year 2025

# Combina filtros
python main.py --skip-download --distribuidora CEMIG --year 2025
```

### Tabela de argumentos

| Argumento | Descrição |
|-----------|-----------|
| `--skip-download` | Pula a API. Usa `data/processed/` (se existir) ou consolida `data/raw/*.csv` colocados manualmente |
| `--only-charts` | Pula download e cálculo, só gera gráficos a partir de `outputs/` |
| `--force-refresh` | Re-baixa da API mesmo com cache |
| `--distribuidora NAME` | Filtra para distribuidora que contenha `NAME` |
| `--year YYYY` | Filtra para o ano especificado |

### Rodando os testes

```bash
pytest tests/ -v
```

---

## 6. Estrutura do repositório

```
hhi-ccee-varejista/
├── src/
│   ├── __init__.py
│   ├── fetch_data.py        # download via API CCEE + paginação + cache
│   ├── calculate_hhi.py     # cálculo HHI, NHHI, n agentes, top-5
│   └── visualize.py         # geração de gráficos (matplotlib/seaborn)
├── data/
│   ├── raw/                 # CSVs brutos (um por ano)
│   ├── processed/           # varejista_consolidado.csv
│   └── cache/               # cache por ano (evita re-download)
├── outputs/
│   ├── hhi_results.csv      # HHI/NHHI/N por distribuidora×mês
│   ├── top5_agents.csv      # top-5 varejistas por distribuidora×mês
│   └── summary.xlsx         # planilha consolidada (abas HHI_NHHI + Top5)
├── reports/
│   ├── hhi_trend/           # PNGs — evolução temporal HHI, NHHI, N_AGENTES
│   ├── top5/                # PNGs — ranking top-5 por distribuidora
│   └── heatmap/             # PNGs — heatmaps distribuidora × mês
├── tests/
│   └── test_hhi.py          # testes unitários (monopólio, equidistribuído, etc.)
├── main.py                  # orquestrador com argparse
├── config.py                # URLs, paths e parâmetros centralizados
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 7. Outputs gerados

### CSVs e planilha

| Arquivo | Descrição |
|---------|-----------|
| `outputs/hhi_results.csv` | Uma linha por (mês × distribuidora) com HHI, NHHI, N_AGENTES, CONSUMO_TOTAL_MERCADO |
| `outputs/top5_agents.csv` | Até 5 linhas por (mês × distribuidora) com rank, nome, MWh e % de mercado |
| `outputs/summary.xlsx` | Mesmos dados em planilha Excel com abas separadas |

### Gráficos

| Pasta | Arquivo(s) | Descrição |
|-------|------------|-----------|
| `reports/hhi_trend/` | `hhi_trend_all.png`, `hhi_trend_DISTRIB.png` | Evolução temporal do HHI com linhas de referência |
| `reports/hhi_trend/` | `nhhi_trend_all.png`, `nhhi_trend_DISTRIB.png` | Evolução temporal do NHHI (escala 0–1) |
| `reports/hhi_trend/` | `nagentes_trend_all.png` | Número de agentes por distribuidora ao longo do tempo |
| `reports/top5/` | `top5_DISTRIB_YYYYMM.png` | Barras horizontais com top-5 do último mês |
| `reports/heatmap/` | `heatmap_hhi.png` | Heatmap HHI (distribuidoras × meses) |
| `reports/heatmap/` | `heatmap_nagentes.png` | Heatmap N_AGENTES (distribuidoras × meses) |

---

## 8. Contribuição

1. Faça um fork do repositório
2. Crie uma branch: `git checkout -b feature/minha-melhoria`
3. Commit suas mudanças: `git commit -m 'feat: descrição'`
4. Push para o fork: `git push origin feature/minha-melhoria`
5. Abra um Pull Request

Reporte bugs e sugestões em [Issues](../../issues).

---

## 9. Licença

MIT © 2024 — veja [LICENSE](LICENSE) para detalhes.

---

## English summary

**HHI — Brazilian Retail Electricity Market Concentration Index**

This tool downloads public CCEE (Brazil's electricity clearing house) data for 2024–2026 and computes the Herfindahl-Hirschman Index (HHI) and its normalized variant (NHHI) for each distribution utility × month combination. It generates trend charts, top-5 retailer rankings, and concentration heatmaps.

**Quick start:**
```bash
pip install -r requirements.txt
python main.py
```

Data source: [dadosabertos.ccee.org.br](https://dadosabertos.ccee.org.br) — publicly available, no API key required.
