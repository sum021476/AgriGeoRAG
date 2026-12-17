# Advisory input data

No advisory PDF is bundled with this public source repository. Place IMD / agricultural advisory PDFs that you are permitted to use in this directory, optionally add a matching `advisories_metadata.csv`, then run `python ingest.py --check` and `python ingest.py`.

Ingestion extracts selectable PDF text only; scanned or image-only pages are skipped (no OCR is performed). Check the issuing source and redistribution terms before including source documents in a public project.
