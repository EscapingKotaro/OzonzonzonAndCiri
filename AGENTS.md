# AGENTS.md

## Project Shape
- Small Python SimPy sorting-center simulation under `simulation/`, with a root Streamlit dashboard in `streamlit_app.py`.
- Simulation entry point: `simulation/main.py` wires `core/`, `zones/`, and `return_flows/`.
- No tests, CI, lint/typecheck/formatter configs, or task runner in the repo.

## Commands
- Install deps: `python3 -m pip install -r simulation/requirements.txt` (`simpy`, `streamlit`, `plotly`, `pandas`).
- Run dashboard: `streamlit run streamlit_app.py` (from repo root).
- Run simulation: `python3 main.py` (from `simulation/` dir).
- Quick import check (from `simulation/` dir): `python3 -c "import main"`.

## Runtime Gotchas
- `main.py` uses relative paths `data/params.json` and `data/timeline.json`; run from `simulation/` to avoid creating a root-level `data/` dir.
- `data/params.json` is optional — missing/unreadable falls back to hardcoded defaults via `load_scenario_params()`.
- Direct simulation overwrites tracked `simulation/data/timeline.json`; Streamlit writes `simulation/data/params.json`, runs `main.py` with `cwd=simulation/`, and creates `simulation/data/timeline.backup-*.json` before replacing timeline.
- Results are non-deterministic (`random` has no fixed seed), so avoid regenerating timeline/backups unless the artifact is part of the task.
- `.gitignore` is empty; generated data and `__pycache__/` may appear or already be tracked.
- Comments in source files are in Russian; identifiers are in English.
- Python 3.9+ required (uses `from __future__ import annotations`, walrus operator, type hints).

## Simulation Behavior
- Collects a JSON snapshot every simulated minute via `collect_metrics()` in `main.py`.
- Output `timeline.json` format: `{"scenario_params": ..., "timeline": [...], "recommendations": [...]}`.
- Each simulated hour, `render_hourly_summary()` prints a detailed Russian-language report (utilization, throughput by zone) to stdout.
- `EVENT_LOG_ENABLED = False` toggle in `main.py` controls generation of `data/event_log.json` for the visualizer.
- Scenario params read by `main.py`/dashboard: `inflow_multiplier`, `sorters_count`, `nonsort_percent`, `docks_available`, `duration_minutes`, `processing_time_multiplier`, `scenario_name`.

## Architecture Notes
- `core/config.py` holds operational constants. `DIRECTIONS_COUNT`, `ITEMS_PER_CASE`, and `CASES_PER_PALLET` are assigned twice; trust the final imported value.
- `apply_processing_time_multiplier()` in `main.py` mutates `config` module globals at runtime. This is how the dashboard's "processing_time_multiplier" slider takes effect.
- Flow: Zone 1 inbound pallets/cases -> Zone 2 unpack/scan/nonsort split -> Zone 3 sorting into filled cases -> Zone 4 palletizing/loading. `return_flows/tara_loop.py` recycles empty cases (80% return, 20% scrap).
- `nonsort_percent` affects `Item.is_nonsort` only when inbound `Case` objects are created in Zone 1; `Zone2Infid.__init__` accepts the same argument but does not use it.
- `Zone4Outbound.load_truck_process()` waits for both 16 case pallets and 16 nonsort roll-cages before loading a truck; short/low-nonsort runs may show formed pallets but zero loaded trucks.
