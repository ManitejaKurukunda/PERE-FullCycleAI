# 🏛️ PERE-FullCycleAI — Private Equity Real Estate Investment Intelligence Platform

> *"From deal sourcing to LP close — AI-powered, end-to-end."*

A full-cycle, multi-agent AI platform built for private equity real estate (PERE) firms. Combines RAG (Retrieval-Augmented Generation), vector search, machine learning, and LLMs to automate the four core workflows of any PERE fund: **deal analysis**, **LP matching**, **investment memo generation**, and **LP deck creation**.

---

## 🎬 What It Does

| Workflow | Agent | Output |
|---|---|---|
| 💬 Natural language portfolio queries | RAG Chat Handler | Instant answers from dealsh, LPs, news, interactions |
| 🤝 LP–Deal matching | LP Matcher | Ranked list of best-fit Limited Partners |
| 📄 Investment Committee memo | Memo Generator | Professional IC Memo PDF |
| 📊 LP investor presentation | PPT Generator | Personalized PPTX deck per LP |

The platform includes a **web-based copilot UI** with separate modes for Analysts and Fundraisers, backed by a **FastAPI server** that orchestrates all four agents.

---

## 🏗️ Architecture

```
PERE-FullCycleAI/
├── api/
│   ├── server.py               # FastAPI server — routes for all agents
│   └── templates/
│       ├── copilot_interface.html   # Web UI (Analyst + Fundraiser modes)
│       ├── app.js                   # Frontend logic
│       └── styles.css               # UI styling
│
├── src/agents/
│   ├── rag_chat_handler.py     # Multi-namespace Pinecone RAG chat
│   ├── lp_matcher.py           # LP–Deal matching engine (RAG + ML)
│   ├── memo_generator.py       # IC investment memo → PDF
│   └── ppt_generator.py        # Personalized LP deck → PPTX
│
├── notebooks/
│   ├── ml_market_segmentation.ipynb    # Market clustering & segmentation
│   ├── rag_investment_memo.ipynb       # IC memo generation pipeline
│   ├── rag_lp_matcher.ipynb            # LP matching pipeline
│   └── rag_ppt_generator.ipynb         # LP deck generation pipeline
│
├── data/raw/
│   ├── deals.csv               # Investment deals (IRR, equity multiple, strategy)
│   ├── assets.csv              # Real estate assets (type, class, NOI, occupancy)
│   ├── lps.csv                 # Limited partners (AUM, type, preferences)
│   ├── lp_commitments.csv      # LP commitment history
│   ├── markets.csv             # Geographic markets
│   ├── interactions.csv        # LP relationship interactions & sentiment
│   └── news_articles.csv       # Real estate market news
│
├── backend/
│   └── utils.py                # Shared utilities (DB, OpenAI, Pinecone clients)
│
├── config/
│   └── .env                    # API keys and DB connection config
│
├── outputs/                    # Generated IC Memos (PDF) and LP Decks (PPTX)
└── requirements.txt
```

---

## 🤖 Agents Deep Dive

### 1. RAG Chat Handler (`rag_chat_handler.py`)
A pure-vector search chat agent using **Pinecone multi-namespace** retrieval and **OpenAI GPT** for synthesis.

- **4 namespaces**: `deals`, `lp-profiles`, `interactions`, `news`
- Automatically detects which namespaces to query from the user's question
- Supports follow-up questions and cross-namespace reasoning
- Example queries:
  - *"Which multifamily deals have IRR above 20%?"*
  - *"What's the sentiment from our last interaction with Pension Fund LP 7?"*
  - *"What are the latest industrial market trends?"*

### 2. LP Matcher (`lp_matcher.py`)
Matches the right Limited Partners to a given deal using a combination of RAG vector similarity and structured SQL filtering.

- Pulls deal characteristics from SQL Server (`InvestmentFullCycleDB`)
- Embeds the deal profile and queries the `lp-profiles` Pinecone namespace
- Filters by strategy preference, geography, sector, and ticket size
- Returns a ranked list of top LP matches with match rationale

### 3. Memo Generator (`memo_generator.py`)
Generates a full **Investment Committee (IC) Memo** as a professional PDF.

- Retrieves deal data, asset details, market context, and comparable transactions
- Uses GPT to write narrative sections: executive summary, investment thesis, risk factors, financial analysis
- Produces polished PDF output saved to `outputs/IC_Memo_Deal_{id}_{timestamp}.pdf`

### 4. PPT Generator (`ppt_generator.py`)
Creates a **personalized LP investor deck** as a PowerPoint presentation.

- Customizes content per LP: strategy alignment, sector fit, geographic match
- Includes dynamic charts: NOI trends, market comparables, return analysis (Matplotlib/Seaborn)
- Uses `python-pptx` for professional slide formatting
- Output saved to `outputs/LP_Deck_Deal_{id}_LP_{lp_id}_{timestamp}.pptx`

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **LLM** | OpenAI GPT-4 (generation) + `text-embedding-3-small` (embeddings) |
| **Vector DB** | Pinecone (`pere-fullcycle-index`, 4 namespaces) |
| **Relational DB** | SQL Server (`InvestmentFullCycleDB`) via SQLAlchemy + pyodbc |
| **API** | FastAPI + CORS middleware |
| **Document Gen** | `python-pptx` (PPTX), `python-docx` (DOCX) |
| **Visualization** | Matplotlib, Seaborn, Plotly |
| **ML** | scikit-learn (market segmentation, clustering) |
| **Data** | pandas, numpy |
| **Config** | python-dotenv |

---

## 📊 Data Model

### Deals
| Field | Description |
|---|---|
| `deal_id`, `deal_name` | Unique identifier and name |
| `strategy` | Core / Core-Plus / Value-Add / Opportunistic |
| `purchase_price`, `loan_amount`, `leverage_pct` | Capital structure |
| `irr_pct`, `equity_multiple`, `dscr` | Return metrics |
| `hold_period_years`, `deal_score` | Duration and quality score |

### Assets
| Field | Description |
|---|---|
| `property_type` | Multifamily, Industrial, Retail, Data Center, Office |
| `asset_class` | A / B / C |
| `units_or_sqft`, `year_built`, `occupancy_pct` | Physical specs |
| `noi_annual` | Net operating income |

### Limited Partners (LPs)
| Field | Description |
|---|---|
| `lp_type` | Pension Fund, Endowment, Insurance, Family Office, Sovereign Wealth |
| `aum_millions`, `typical_ticket_size_millions` | Capital capacity |
| `strategy_preference`, `geography_preference`, `sector_preference` | Investment mandate |

---

## 🚀 Getting Started

### Prerequisites
- Python 3.9+
- SQL Server instance with `InvestmentFullCycleDB`
- OpenAI API key
- Pinecone API key (index: `pere-fullcycle-index`)

### Installation

```bash
git clone https://github.com/ManitejaKurukunda/PERE-FullCycleAI.git
cd PERE-FullCycleAI
pip install -r requirements.txt
```

### Configuration

Create `config/.env`:
```env
OPENAI_API_KEY=your_openai_key
PINECONE_API_KEY=your_pinecone_key
SQL_SERVER=your_sql_server
SQL_DRIVER=ODBC Driver 17 for SQL Server
```

### Run the Server

```bash
cd api
uvicorn server:app --reload --port 8000
```

Then open `http://localhost:8000` to access the copilot UI.

### Run Notebooks

```bash
jupyter notebook notebooks/
```

Notebooks in order:
1. `ml_market_segmentation.ipynb` — Market clustering
2. `rag_investment_memo.ipynb` — IC memo generation
3. `rag_lp_matcher.ipynb` — LP matching
4. `rag_ppt_generator.ipynb` — LP deck generation

---

## 💡 Example Outputs

**IC Investment Memo** (`outputs/IC_Memo_Deal_2_*.pdf`):
- Executive summary, investment thesis, financial analysis
- Market context, comparable transactions, risk factors
- Sponsor / GP profile

**LP Investor Deck** (`outputs/LP_Deck_Deal_2_LP_89_*.pptx`):
- Fund overview tailored to LP's mandate
- Deal summary with charts: NOI, cap rates, returns
- LP alignment section: strategy, geography, sector fit

---

## 🗺️ Roadmap

- [ ] Add live web scraping for real-time market news ingestion
- [ ] Expand to multi-fund portfolio view
- [ ] Investor portal for LP self-service queries
- [ ] Automated email distribution of memos and decks
- [ ] Add sentiment scoring on LP interaction history
- [ ] Deploy as cloud-hosted SaaS with role-based access

---

## 👤 Author

**Maniteja Kurukunda**
- Email: manitejakurukunda@gmail.com
- LinkedIn: [in/maniteja-kurukunda-64b7011a1](https://www.linkedin.com/in/maniteja-kurukunda-64b7011a1)

---

## 🙏 Acknowledgments

- OpenAI for GPT-4 and embedding models
- Pinecone for scalable vector search
- The `python-pptx` and `python-docx` open source communities

---

⭐ *Star this repo if it's useful — and feel free to open issues or contribute!*
