# AgriGeoRAG

**Multilingual Geospatial RAG for Farmer Advisory (Telangana)**

AgriGeoRAG is a research prototype for Telugu–English farmer question answering grounded in agricultural evidence for Telangana. It combines structured district-level agricultural statistics, agricultural advisory documents, and supplementary district-level vegetation-index observations through retrieval-augmented generation (RAG).

## Main capabilities

- Telugu and English farmer queries with evidence-grounded responses.
- Hybrid retrieval over advisory documents and structured agricultural records.
- District-level yield analytics using the supplied APY all-crops aggregate dataset.
- District map and crop/yield exploration.
- NDVI time-series exploration as supplementary vegetation-index information.
- Evidence Explorer for inspecting retrieved source passages and structured records.
- Browser speech recognition for Telugu (`te-IN`) and Indian English (`en-IN`), with an editable transcript; the transcript is passed through the normal RAG answer pipeline.
- Optional spoken answer playback using gTTS.

## LLM configuration

The implementation contains a provider router for Groq, Gemini, and local Ollama. The `auto` provider mode attempts Groq, then Gemini, then Ollama. Provider availability depends on the API key or local service configured by the user. Never commit `.env` files or API keys.

## Data scope and important limitations

- The supplied APY dataset covers Telangana district-level **Whole Year / All Crops** aggregates for 2018–19 through 2022–23. It does not provide crop-specific yield values.
- The supplied NDVI CSV is named `sentinel2_telanganadistrict_monthly.csv`, but the original satellite product and preprocessing provenance could not be independently verified from the available project artifacts. The repository therefore does not assert Sentinel-2, MODIS, or any other satellite mission as the confirmed source for those observations.
- NDVI is a vegetation-index observation. It must not be interpreted as crop-specific yield or as standalone agronomic advice.
- The optional NDVI fetch utility supports separate MODIS-based acquisition routes. Those utilities should not be treated as evidence of the provenance of the supplied CSV.
- District boundaries are for visualisation and research use only, not legal or cadastral purposes.
- GPU acceleration is optional; CPU execution is supported. Browser speech recognition depends on browser support, microphone permissions, and the browser speech service.

## Setup

The full application requires its Python source tree, dependencies, source datasets, and advisory PDF. Refer to the project package/runbook for the exact Colab or local setup steps. A local `.env` can be created from `.env.example`; keep the real `.env` private.

Typical local workflow (from the project root):

```bash
python -m venv .venv
# Activate the environment for your operating system
pip install -r requirements.txt
cp .env.example .env  # Windows: copy .env.example .env
python ingest.py --check
python ingest.py
python -m pytest -q
python app.py
```

Configure a supported LLM provider in `.env` before making generation requests. For local Ollama, install and start Ollama and pull the configured model. For Groq or Gemini, provide the corresponding API key through environment variables or a private secret manager.

## Reproducibility and evaluation

Do not treat test inventory, successful UI demonstrations, or source retrieval checks as model benchmark results. Report precision, recall, latency, ablations, and comparative model results only when measured with a documented evaluation set and recorded run configuration.

## Security

Never commit `.env`, API keys, access tokens, private credentials, generated caches, or personal data. Review datasets and third-party documents for redistribution permissions before publishing them.

## Research status

This repository is a research prototype. Data provenance, evaluation coverage, and reproducibility limitations should be read alongside any reported results. No performance guarantee or production-readiness claim is made.
