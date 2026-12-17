# Optional NDVI input

No NDVI CSV is bundled with this public source release. A previously used file was named `sentinel2_telanganadistrict_monthly.csv`, but its original satellite product, image collection, spatial aggregation method, and preprocessing history could not be independently verified. It is intentionally excluded; this repository does not assert Sentinel-2, MODIS, or another mission as the confirmed source for those observations.

Treat any such supplied file as supplementary NDVI-labelled vegetation-index observations, not crop-specific yield, diagnosis, or standalone agronomic advice. Place a permitted, provenance-documented CSV here and run `python ingest.py`.
