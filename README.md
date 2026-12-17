# AgriGeoRAG

**Multilingual Geospatial RAG for Farmer Advisory (Telangana)**

AgriGeoRAG is a research prototype for Telugu–English farmer question answering grounded in agricultural evidence for Telangana. It combines structured district-level agricultural statistics and agricultural advisory documents through retrieval-augmented generation (RAG), with optional NDVI-labelled vegetation-index observations.

## Capabilities

- Telugu and English farmer queries with evidence-grounded responses.
- Hybrid dense and BM25 retrieval over advisory documents, metadata filtering, and optional reranking.
- District-level yield analytics from an APY **Whole Year / All Crops** aggregate CSV supplied by the user.
- District map and yield/crop exploration.
- Optional NDVI time-series exploration when a permitted NDVI CSV is supplied.
- Evidence Explorer for inspecting retrieved source passages and structured records.
- Browser speech recognition for Telugu (`te-IN`) and Indian English (`en-IN`), with an editable transcript passed to the normal RAG answer pipeline.
- Optional spoken answer playback using gTTS.
- Optional NVIDIA CUDA acceleration; CPU execution is supported.

## LLM configuration

The provider router supports Groq, Gemini, and local Ollama. `LLM_PROVIDER=auto` attempts Groq first, then Gemini, then Ollama. Provider availability depends on the corresponding API key or local service. Add credentials to a local `.env` file or a private secret manager. Never commit real API keys.

## Data scope and limitations

- No yield CSV is bundled in this source-only release. Add an APY CSV that you are permitted to use under `data/raw/yield/`. The project dataset previously used contained Telangana **Whole Year / All Crops** aggregates for 2018–19 through 2022–23; it did not provide crop-wise yields. Never interpret all-crops aggregates as paddy-, cotton-, maize-, or other crop-specific yields.
- Advisory PDFs are not included. Add PDFs that you are permitted to use under `data/raw/advisories/`. Ingestion extracts selectable PDF text only; scanned pages are not OCR-processed.
- A previously used NDVI-labelled CSV was named `sentinel2_telanganadistrict_monthly.csv`, but its original satellite product and preprocessing provenance could not be independently verified. It is intentionally excluded from this public release. This repository does not assert Sentinel-2, MODIS, or another mission as the confirmed source for those observations. See `data/raw/ndvi/README.md`.
- NDVI is vegetation-index information. It must not be interpreted as crop-specific yield, a crop diagnosis, or standalone agronomic advice.
- District boundaries are for research visualisation only, not legal or cadastral purposes. The map requires a Telangana district GeoJSON; see `scripts/fetch_boundaries.py`.
- Browser speech recognition depends on browser support, microphone permissions, and browser speech-service connectivity; it is not guaranteed to work offline.

## Setup

Python 3.10+ is recommended. From the repository root:

```bash
python -m venv .venv
# Activate the environment for your operating system
pip install -r requirements.txt
cp .env.example .env  # Windows: copy .env.example .env
# Add permitted CSV/PDF sources to data/raw/yield, data/raw/advisories and/or data/raw/ndvi
python ingest.py --check
python ingest.py
python scripts/fetch_boundaries.py
python app.py
```

Configure a supported LLM provider in `.env` before asking generation questions. For local Ollama, install and start Ollama and pull the configured model. For Groq or Gemini, supply the corresponding API key privately.

### Google Colab

Open `notebooks/AgriGeoRAG_Colab.ipynb` in Colab. It clones this public repository, reads `GROQ_API_KEY` from Colab Secrets (the key is not printed), checks Python syntax, and launches the app. Add your permitted APY CSV, advisory PDFs, and (optionally) an NDVI CSV before ingestion to enable those evidence sources.

## Evaluation and reproducibility

The repository includes an evaluation runner (`eval.py`) and metric functions, but the labelled question set and raw project datasets are not bundled here; no benchmark scores are claimed. Do not treat a successful UI demonstration or retrieval spot-check as a model benchmark. Report precision, recall, latency, ablations, and comparative model results only when measured with a documented evaluation set and recorded run configuration.

## Security and redistribution

Never commit `.env`, API keys, access tokens, private credentials, generated caches, or personal data. Review third-party datasets and documents for redistribution permissions before public release.

## Research status

This is a research prototype, not a production agricultural advisory service. Data provenance, evaluation coverage, source freshness, and reproducibility limitations should be considered when interpreting its outputs.
