# Yield input data

No yield CSV is included in this source-only public release. Place a CSV that you are permitted to use in this directory, then run `python ingest.py --check` followed by `python ingest.py`.

The project has previously used Telangana district-year APY **Whole Year / All Crops** aggregates for 2018–19 through 2022–23. The crop field represents an aggregate across all crops, not a crop-wise breakdown. Never present those values as paddy-, cotton-, maize-, or other crop-specific yields.

Expected columns are district, crop/coverage, year, and yield. Optional columns include state, year label, season, area, production, and yield unit. See `backend/data_loader.py` for supported column aliases.
