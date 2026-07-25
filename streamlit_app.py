from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


PROJECT_DIR = Path(__file__).resolve().parent
SIMULATION_DIR = PROJECT_DIR / "simulation"
DATA_DIR = SIMULATION_DIR / "data"
TIMELINE_PATH = DATA_DIR / "timeline.json"
PARAMS_PATH = DATA_DIR / "params.json"
CONFIG_PATH = SIMULATION_DIR / "core" / "config.py"

MISSING = "н/д"
RATE_WINDOW_MINUTES = 60


@dataclass(frozen=True)
class RobotSpec:
    id: str
    name: str
    zone: str
    x: float
    y: float
    width: float
    height: float
    process_time: str
    action: str
    description: str

PARAM_LABELS = {
    "inflow_multiplier": "Множитель входящего потока",
    "sorters_count": "Количество сортировщиков",
    "nonsort_percent": "Доля нестандартных товаров",
    "docks_available": "Доступные ворота отгрузки",
    "duration_minutes": "Длительность расчёта, минут",
    "processing_time_multiplier": "Множитель времени обработки",
    "scenario_name": "Название сценария",
}

METRIC_LABELS = {
    "index": "Номер снимка",
    "time_minutes": "Минута расчёта",
    "time_str": "Время",
    "pallets_received": "Принято палет",
    "pallets_processed": "Разобрано палет",
    "pallets_in_buffer": "Палеты в буфере приёмки",
    "cases_unpacked": "КТЯ после депалетизации",
    "cases_opened": "Вскрыто КТЯ",
    "items_scanned": "Просканировано товаров",
    "scan_errors": "Ошибки сканирования",
    "nonsort_items": "Нестандартные товары",
    "items_sorted": "Отсортировано товаров",
    "sorters_active": "Работающие сортировщики",
    "items_per_sorter": "Товаров на сортировщик",
    "cases_filled": "Заполнено КТЯ",
    "cases_packed": "Упаковано КТЯ",
    "pallets_formed": "Сформировано палет",
    "pallets_in_outbound_buffer": "Палеты в зоне отгрузки",
    "trucks_loaded": "Загружено машин",
    "cases_returned_80": "Годные КТЯ вернулись",
    "cases_scrapped_20": "КТЯ списано в брак",
    "new_cases_created": "Новых КТЯ собрано",
    "total_items_in": "Всего товаров вошло",
    "total_items_out": "Всего товаров вышло",
    "items_in_progress": "Товаров в процессе",
    "efficiency_percent": "Эффективность, %",
    "zone1_pallet_buffer_pct": "Заполнение буфера приёмки, %",
    "sorter_avg_utilization_pct": "Загрузка сортировщиков, %",
    "zone4_buffer_utilization_pct": "Заполнение зоны отгрузки, %",
}

PATH_LABELS = {
    "zone1.pallets_received": "Приёмка: принято палет",
    "zone1.pallets_processed": "Приёмка: разобрано палет",
    "zone1.pallets_in_buffer": "Приёмка: палеты в буфере",
    "zone1.cases_unpacked": "Приёмка: КТЯ после депалетизации",
    "zone2.items_scanned": "Сканирование: просканировано товаров",
    "zone2.scan_errors": "Сканирование: ошибки сканирования",
    "zone2.nonsort_items": "Сканирование: нестандартные товары",
    "zone3.items_sorted": "Сортировка: отсортировано товаров",
    "zone3.sorters_active": "Сортировка: работающие сортировщики",
    "zone3.items_per_sorter": "Сортировка: товаров на сортировщик",
    "zone4.cases_packed": "Упаковка: упаковано КТЯ",
    "zone4.pallets_formed": "Отгрузка: сформировано палет",
    "zone4.pallets_in_buffer": "Отгрузка: палеты в буфере",
    "zone4.trucks_loaded": "Отгрузка: загружено машин",
    "returns.cases_returned_80": "Тара: годные КТЯ вернулись",
    "returns.cases_scrapped_20": "Тара: КТЯ списано в брак",
    "returns.new_cases_created": "Тара: новых КТЯ собрано",
    "system.total_items_in": "Система: товаров вошло",
    "system.total_items_out": "Система: товаров вышло",
    "system.items_in_progress": "Система: товаров в процессе",
    "system.efficiency_percent": "Система: эффективность",
}


def setup_page() -> None:
    st.set_page_config(
        page_title="Сортировочный центр | SimPy dashboard",
        page_icon="📦",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(
        """
        <style>
        .stApp { background: #071424; color: #e5edf8; }
        [data-testid="stSidebar"] { background: #0b1b30; }
        .block-container { padding-top: 1.4rem; }
        .hero {
            padding: 18px 22px; border-radius: 20px;
            background: linear-gradient(135deg, #0f2d4f 0%, #10223a 55%, #071424 100%);
            border: 1px solid rgba(125, 184, 255, .22);
            box-shadow: 0 18px 45px rgba(0,0,0,.22);
        }
        .hero h1 { margin: 0; font-size: 2.05rem; letter-spacing: .01em; }
        .hero p { margin: .35rem 0 0; color: #9eb6d8; }
        .kpi-card {
            min-height: 88px; padding: 13px 15px; border-radius: 14px;
            background: rgba(14, 34, 58, .92); border: 1px solid rgba(112, 169, 235, .18);
        }
        .kpi-title { color: #9eb6d8; font-size: .82rem; }
        .kpi-value { color: #f4f8ff; font-size: 1.55rem; font-weight: 750; margin-top: .35rem; }
        .kpi-note { color: #7f97b8; font-size: .76rem; margin-top: .25rem; }
        .warehouse-header {
            display: flex; align-items: center; justify-content: space-between; gap: 18px;
            margin: 30px 0 12px; padding: 16px 18px; border-radius: 18px;
            background: linear-gradient(135deg, rgba(17, 45, 76, .94), rgba(9, 27, 48, .94));
            border: 1px solid rgba(125, 184, 255, .2);
        }
        .warehouse-kicker {
            color: #7f9bbd; font-size: .68rem; font-weight: 800;
            letter-spacing: .14em; text-transform: uppercase;
        }
        .warehouse-header h2 { margin: 3px 0 0; color: #f8fafc; font-size: 1.5rem; }
        .warehouse-header-meta {
            flex: 0 0 auto; padding: 7px 10px; border-radius: 999px;
            color: #dbeafe; background: rgba(59, 130, 246, .13);
            border: 1px solid rgba(125, 184, 255, .18); font-size: .76rem;
        }
        .warehouse-subhead {
            display: flex; align-items: end; justify-content: space-between; gap: 18px;
            margin: 20px 0 8px;
        }
        .warehouse-subhead h3 { margin: 0; color: #f8fafc; font-size: 1.08rem; }
        .warehouse-subhead span { color: #7890ad; font-size: .75rem; }
        .warehouse-flow-legend {
            display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 2px 0 10px;
            color: #93a9c4; font-size: .74rem;
        }
        .warehouse-flow-legend span { display: inline-flex; align-items: center; gap: 6px; }
        .warehouse-flow-legend i { width: 18px; height: 3px; border-radius: 99px; display: inline-block; }
        .zone-metrics {
            display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 9px;
            margin: 8px 0 12px;
        }
        .zone-metric {
            padding: 11px 12px; border-radius: 12px; background: rgba(13, 33, 56, .82);
            border: 1px solid rgba(148, 163, 184, .14);
        }
        .zone-metric span { display: block; color: #829ab8; font-size: .72rem; }
        .zone-metric b { display: block; color: #f8fafc; font-size: 1.08rem; margin-top: 3px; }
        .equipment-card {
            display: grid; grid-template-columns: 58px minmax(220px, 1.5fr) repeat(2, minmax(120px, .8fr));
            gap: 12px; align-items: center; padding: 13px 15px; border-radius: 15px;
            background: rgba(13, 33, 56, .9); border: 1px solid rgba(125, 184, 255, .17);
        }
        .equipment-badge {
            width: 52px; height: 52px; border-radius: 13px; display: flex; align-items: center;
            justify-content: center; background: #8fd3ff; color: #071424; font-weight: 900;
        }
        .equipment-name b { display:block; color:#f8fafc; }
        .equipment-name span, .equipment-value span { display:block; color:#829ab8; font-size:.72rem; }
        .equipment-value b { display:block; color:#e7eef8; font-size:.83rem; margin-top:2px; overflow-wrap:anywhere; }
        .rate-card {
            padding: 14px 15px; border-radius: 18px; min-height: 126px;
            background: linear-gradient(180deg, rgba(17, 42, 71, .94), rgba(10, 27, 48, .94));
            border: 1px solid rgba(125, 184, 255, .18);
        }
        .rate-title { color: #dbeafe; font-weight: 740; font-size: .9rem; }
        .rate-value { color: #f8fafc; font-size: 1.85rem; font-weight: 820; margin-top: 8px; line-height: 1; }
        .rate-note { display: inline-block; margin-top: 10px; padding: 4px 8px; border-radius: 999px; font-size: .78rem; font-weight: 720; }
        .rate-ok { background: rgba(34,197,94,.22); color: #86efac; }
        .rate-idle { background: rgba(250,204,21,.18); color: #fde68a; }
        .rate-missing { background: rgba(148,163,184,.18); color: #cbd5e1; }
        .rate-explain { color: #8aa3c2; font-size: .76rem; margin-top: 8px; line-height: 1.35; }
        .plant-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
        .plant-map { display: grid; grid-template-columns: repeat(5, minmax(170px, 1fr)); gap: 12px; align-items: stretch; }
        .plant-branch { display: grid; grid-template-columns: repeat(3, minmax(170px, 1fr)); gap: 12px; margin-top: 12px; }
        .node {
            padding: 13px; border-radius: 16px; min-height: 138px;
            background: #10223a; border: 1px solid rgba(255,255,255,.11);
        }
        .node-estimate { color: #facc15; font-size: .76rem; margin-top: 6px; }
        .node-title { font-weight: 760; margin-bottom: 8px; color: #f4f8ff; }
        .node-line { font-size: .82rem; color: #c8d6ea; margin: 3px 0; }
        .node-flow { color: #8fd3ff; }
        .plant-arrow { color: #8fd3ff; text-align: center; font-weight: 750; margin: 7px 0 3px; }
        .robot-overview {
            display: grid; grid-template-columns: repeat(4, minmax(130px, 1fr)); gap: 10px;
            margin: 10px 0 14px;
        }
        .robot-zone-summary {
            padding: 11px 13px; border-radius: 14px;
            background: rgba(13, 33, 56, .82); border: 1px solid rgba(148, 163, 184, .16);
        }
        .robot-zone-summary span { display: block; color: #8ea7c7; font-size: .76rem; }
        .robot-zone-summary b { display: block; color: #f8fafc; font-size: 1.25rem; margin-top: 3px; }
        .robot-zone-summary small { color: #afc2dc; font-size: .72rem; }
        .robot-help {
            min-height: 286px; padding: 18px; border-radius: 18px;
            background: linear-gradient(180deg, rgba(15, 42, 72, .96), rgba(8, 24, 43, .96));
            border: 1px solid rgba(143, 211, 255, .22);
        }
        .robot-help h3 { margin: 2px 0 5px; color: #f4f8ff; font-size: 1.32rem; line-height: 1.2; }
        .robot-kicker { color: #8fd3ff; font-size: .7rem; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
        .robot-help .muted { color: #9eb6d8; font-size: .84rem; margin-bottom: 12px; }
        .robot-identity {
            display: flex; align-items: center; gap: 13px; margin: 14px 0;
            padding: 12px; border-radius: 15px; background: rgba(5, 19, 34, .58);
            border: 1px solid rgba(148, 163, 184, .14);
        }
        .robot-icon {
            width: 58px; height: 58px; flex: 0 0 58px; border-radius: 15px; display: flex;
            align-items: center; justify-content: center; color: #071424; font-size: 1rem; font-weight: 900;
            background: #8fd3ff; box-shadow: 0 8px 24px rgba(56, 189, 248, .18);
        }
        .robot-identity b { display: block; color: #f8fafc; font-size: .95rem; }
        .robot-identity span { display: block; color: #8ea7c7; font-size: .78rem; margin-top: 3px; }
        .robot-stat-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
        .robot-stat {
            padding: 9px 10px; border-radius: 12px; background: rgba(15, 45, 79, .5);
            border: 1px solid rgba(125, 184, 255, .1);
        }
        .robot-stat span { display: block; color: #8ea7c7; font-size: .72rem; }
        .robot-stat b { display: block; color: #f8fafc; font-size: .85rem; margin-top: 3px; overflow-wrap: anywhere; }
        .robot-description { color: #dbeafe; font-size: .86rem; line-height: 1.45; margin-top: 12px; }
        .robot-map-legend {
            display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; margin: 4px 0 12px;
            color: #aebfd6; font-size: .78rem;
        }
        .robot-map-legend span { display: inline-flex; align-items: center; gap: 6px; }
        .robot-map-legend i { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
        .robot-map-hint {
            display: flex; gap: 10px; align-items: center; padding: 10px 12px; margin: 5px 0 10px;
            border-radius: 14px; color: #c8d6ea; background: rgba(15, 45, 79, .55);
            border: 1px solid rgba(125, 184, 255, .15); font-size: .9rem;
        }
        .robot-map-hint b { color: #facc15; }
        .data-warning {
            margin: 12px 0 18px; padding: 14px 16px; border-radius: 18px;
            background: linear-gradient(135deg, rgba(251, 191, 36, .18), rgba(127, 29, 29, .18));
            border: 1px solid rgba(251, 191, 36, .35); color: #fde68a;
        }
        .data-warning b { color: #fff7ed; }
        .decision-card {
            padding: 14px 16px; border-radius: 16px; background: rgba(15, 45, 79, .78);
            border: 1px solid rgba(125, 184, 255, .18); min-height: 112px;
        }
        .decision-card h4 { margin: 0 0 8px; color: #f8fafc; }
        .decision-card p { margin: 0; color: #c8d6ea; font-size: .9rem; }
        .ok { border-color: rgba(74, 222, 128, .7); box-shadow: inset 0 0 0 1px rgba(74,222,128,.12); }
        .warn { border-color: rgba(250, 204, 21, .78); box-shadow: inset 0 0 0 1px rgba(250,204,21,.12); }
        .bad { border-color: rgba(248, 113, 113, .86); box-shadow: inset 0 0 0 1px rgba(248,113,113,.14); }
        .nodata { border-color: rgba(148, 163, 184, .55); opacity: .86; }
        .arrow { display:flex; align-items:center; justify-content:center; color:#5fa8ff; font-size:1.4rem; }
        div[data-testid="stMetricValue"] { color: #f4f8ff; }
        @media (max-width: 900px) {
            .plant-map, .plant-branch { grid-template-columns: 1fr; }
            .robot-overview { grid-template-columns: repeat(2, minmax(130px, 1fr)); }
            .zone-metrics { grid-template-columns: repeat(2, minmax(120px, 1fr)); }
            .equipment-card { grid-template-columns: 52px 1fr; }
            .warehouse-header { align-items: flex-start; flex-direction: column; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_path(data: dict[str, Any], path: str) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def first_value(data: dict[str, Any], paths: list[str]) -> tuple[Any, str | None]:
    for path in paths:
        value = get_path(data, path)
        if value is not None:
            return value, path
    return None, None


def numeric(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)) and not math.isnan(float(value)):
        return float(value)
    return None


def format_value(value: Any, suffix: str = "") -> str:
    number = numeric(value)
    if number is None:
        return MISSING
    if abs(number - round(number)) < 0.000001:
        return f"{int(round(number)):,}".replace(",", " ") + suffix
    return f"{number:,.1f}".replace(",", " ") + suffix


def metric_label(name: str) -> str:
    return METRIC_LABELS.get(name, name)


def param_label(name: str) -> str:
    return PARAM_LABELS.get(name, name)


def path_label(path: str) -> str:
    return PATH_LABELS.get(path, path)


def readable_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={column: metric_label(str(column)) for column in df.columns})


def params_dataframe(params: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(
        [{
            "Параметр": param_label(str(key)),
            "Значение": f"{value:g}" if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value),
        } for key, value in params.items()]
    )


def readable_snapshot_dataframe(snapshot: dict[str, Any]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for name in [
        "pallets_received", "pallets_processed", "pallets_in_buffer", "cases_unpacked",
        "items_scanned", "scan_errors", "nonsort_items", "items_sorted", "sorters_active",
        "cases_filled", "cases_packed", "pallets_formed", "pallets_in_outbound_buffer",
        "trucks_loaded", "cases_returned_80", "cases_scrapped_20", "new_cases_created",
        "zone1_pallet_buffer_pct", "sorter_avg_utilization_pct", "zone4_buffer_utilization_pct",
    ]:
        value, _, _ = metric(snapshot, name)
        rows.append({"Показатель": metric_label(name), "Значение": value if value is not None else MISSING})
    return pd.DataFrame(rows)


def load_timeline(path: Path = TIMELINE_PATH) -> dict[str, Any]:
    result: dict[str, Any] = {
        "timeline": [],
        "scenario_params": {},
        "recommendations": [],
        "source_format": None,
        "errors": [],
        "warnings": [],
        "path": path,
    }
    try:
        raw = read_json(path)
    except FileNotFoundError:
        result["errors"].append(f"Файл timeline.json не найден: {path}")
        return result
    except json.JSONDecodeError as exc:
        result["errors"].append(f"timeline.json содержит некорректный JSON: {exc}")
        return result
    except OSError as exc:
        result["errors"].append(f"Не удалось прочитать timeline.json: {exc}")
        return result

    if isinstance(raw, list):
        timeline = raw
        result["source_format"] = "array"
    elif isinstance(raw, dict) and isinstance(raw.get("timeline"), list):
        timeline = raw["timeline"]
        params = raw.get("scenario_params")
        recommendations = raw.get("recommendations")
        result["scenario_params"] = params if isinstance(params, dict) else {}
        result["recommendations"] = recommendations if isinstance(recommendations, list) else []
        result["source_format"] = "legacy_object"
    else:
        result["errors"].append("Файл результатов должен быть массивом снимков или объектом с ключом timeline.")
        return result

    timeline = [item for item in timeline if isinstance(item, dict)]
    if not timeline:
        result["errors"].append("Файл результатов не содержит снимков.")
        return result

    def sort_key(item: dict[str, Any]) -> float:
        minute = numeric(item.get("time_minutes"))
        return minute if minute is not None else -1.0

    timeline.sort(key=sort_key)
    result["timeline"] = timeline
    return result


def read_params_file() -> dict[str, Any]:
    try:
        params = read_json(PARAMS_PATH)
        return params if isinstance(params, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def read_config_defaults() -> dict[str, Any]:
    defaults = {"sorters_count": 10, "docks_available": 24, "nonsort_percent": 0.05}
    namespace: dict[str, Any] = {}
    try:
        exec(CONFIG_PATH.read_text(encoding="utf-8"), namespace)
    except OSError:
        return defaults
    defaults["sorters_count"] = int(namespace.get("SORTERS_COUNT", defaults["sorters_count"]))
    defaults["docks_available"] = int(namespace.get("DOCKS_COUNT", defaults["docks_available"]))
    defaults["nonsort_percent"] = float(namespace.get("NONSORT_PERCENT", defaults["nonsort_percent"]))
    return defaults


def current_scenario_params(load_result: dict[str, Any]) -> dict[str, Any]:
    config_defaults = read_config_defaults()
    params = {
        "inflow_multiplier": 1.0,
        "sorters_count": config_defaults["sorters_count"],
        "nonsort_percent": config_defaults["nonsort_percent"],
        "docks_available": config_defaults["docks_available"],
        "duration_minutes": 120,
        "processing_time_multiplier": 1.0,
        "scenario_name": "Базовый сценарий (Default)",
    }
    params.update(read_params_file())
    params.update(load_result.get("scenario_params") or {})
    return params


def metric(snapshot: dict[str, Any], name: str) -> tuple[Any, str | None, bool]:
    paths = {
        "pallets_received": ["zone1.pallets_received"],
        "pallets_processed": ["zone1.pallets_processed"],
        "pallets_in_buffer": ["zone1.pallets_in_buffer"],
        "cases_unpacked": ["zone1.cases_unpacked"],
        "items_scanned": ["zone2.items_scanned"],
        "scan_errors": ["zone2.scan_errors"],
        "nonsort_items": ["zone2.nonsort_items"],
        "items_sorted": ["zone3.items_sorted"],
        "sorters_active": ["zone3.sorters_active"],
        "items_per_sorter": ["zone3.items_per_sorter"],
        "cases_filled": ["zone3.cases_filled"],
        "cases_packed": ["zone4.cases_packed", "zone4.cases_sealed"],
        "pallets_formed": ["zone4.pallets_formed"],
        "pallets_in_outbound_buffer": ["zone4.pallets_in_buffer"],
        "trucks_loaded": ["zone4.trucks_loaded"],
        "cases_returned_80": ["returns.cases_returned_80", "tara_system.cases_returned_80"],
        "cases_scrapped_20": ["returns.cases_scrapped_20", "tara_system.cases_scrapped_20"],
        "new_cases_created": ["returns.new_cases_created", "tara_system.new_cases_created"],
        "total_items_in": ["system.total_items_in"],
        "total_items_out": ["system.total_items_out"],
        "items_in_progress": ["system.items_in_progress"],
        "efficiency_percent": ["system.efficiency_percent"],
        "zone1_pallet_buffer_pct": ["bottlenecks.zone1_pallet_buffer_pct"],
        "sorter_avg_utilization_pct": ["bottlenecks.sorter_avg_utilization_pct"],
        "zone4_buffer_utilization_pct": ["bottlenecks.zone4_buffer_utilization_pct"],
    }
    value, source = first_value(snapshot, paths[name])
    used_fallback = bool(source and source != paths[name][0])
    return value, source, used_fallback


def find_window_start(timeline: list[dict[str, Any]], index: int, target_minutes: int = RATE_WINDOW_MINUTES) -> int:
    current_minute = numeric(timeline[index].get("time_minutes"))
    if current_minute is None:
        return max(0, index - target_minutes)
    target = current_minute - target_minutes
    best = 0
    for idx, snapshot in enumerate(timeline[: index + 1]):
        minute = numeric(snapshot.get("time_minutes"))
        if minute is not None and minute <= target:
            best = idx
    return best if best < index else max(0, index - 1)


def valid_metric_point(timeline: list[dict[str, Any]], start: int, stop: int, name: str, reverse: bool) -> tuple[float, float] | None:
    step = -1 if reverse else 1
    end = stop - 1 if reverse else stop + 1
    for idx in range(start, end, step):
        if idx < 0 or idx >= len(timeline):
            continue
        minute = numeric(timeline[idx].get("time_minutes"))
        value = numeric(metric(timeline[idx], name)[0])
        if minute is not None and value is not None:
            return minute, value
    return None


def delta_per_hour(timeline: list[dict[str, Any]], index: int, name: str) -> tuple[float | None, float | None]:
    if index <= 0:
        return None, None
    start_index = find_window_start(timeline, index)
    current_point = valid_metric_point(timeline, index, 0, name, reverse=True)
    previous_point = valid_metric_point(timeline, start_index, 0, name, reverse=True)
    if current_point is None or previous_point is None:
        current_minute = numeric(timeline[index].get("time_minutes"))
        previous_minute = numeric(timeline[start_index].get("time_minutes"))
        if current_minute is not None and previous_minute is not None and current_minute > previous_minute:
            return None, current_minute - previous_minute
        return None, None
    current_minute, current_value = current_point
    previous_minute, previous_value = previous_point
    if current_minute <= previous_minute:
        return None, None
    delta = current_value - previous_value
    return delta * 60 / (current_minute - previous_minute), current_minute - previous_minute


def timeline_data_warning(timeline: list[dict[str, Any]]) -> str | None:
    if len(timeline) < 10:
        return None
    first = timeline[0]
    last = timeline[-1]
    suspicious_names = ["items_scanned", "items_sorted"]
    flat_large = []
    for name in suspicious_names:
        first_value = numeric(metric(first, name)[0])
        last_value = numeric(metric(last, name)[0])
        if first_value is not None and last_value is not None and first_value == last_value and last_value > 1000:
            flat_large.append(metric_label(name))
    if flat_large:
        return "Результаты устарели. Перезапустите симуляцию."
    return None


def render_kpi_cards(snapshot: dict[str, Any], timeline: list[dict[str, Any]], index: int) -> None:
    cards = [
        ("Палет принято", "pallets_received"),
        ("Товаров просканировано", "items_scanned"),
        ("Товаров отсортировано", "items_sorted"),
        ("КТЯ упаковано", "cases_packed"),
        ("Палет сформировано", "pallets_formed"),
        ("Машин загружено", "trucks_loaded"),
    ]
    cols = st.columns(3)
    for idx, (title, name) in enumerate(cards):
        value = metric(snapshot, name)[0]
        with cols[idx % 3]:
            st.markdown(
                f"<div class='kpi-card'><div class='kpi-title'>{title}</div>"
                f"<div class='kpi-value'>{format_value(value)}</div></div>",
                unsafe_allow_html=True,
            )


def warehouse_zone_metrics(
    snapshot: dict[str, Any], timeline: list[dict[str, Any]], index: int
) -> dict[str, dict[str, Any]]:
    def value(name: str) -> Any:
        return metric(snapshot, name)[0]

    def rate(name: str) -> str:
        return f"{format_value(delta_per_hour(timeline, index, name)[0])}/ч"

    return {
        "Зона 1": {
            "title": "Приёмка и депалетизация", "short": "Приёмка", "color": "#27b7ea",
            "metrics": [
                ("Палет принято", format_value(value("pallets_received"))),
                ("Поток", rate("pallets_received")),
                ("Буфер", format_value(value("pallets_in_buffer"))),
                ("Разобрано", format_value(value("pallets_processed"))),
            ],
        },
        "Зона 2": {
            "title": "Индукция и DWS", "short": "Индукция и DWS", "color": "#8b7cf6",
            "metrics": [
                ("КТЯ вскрыто", format_value(get_path(snapshot, "zone2.cases_opened"))),
                ("Поток", rate("items_scanned")),
                ("Отсканировано", format_value(value("items_scanned"))),
                ("Nonsort", format_value(value("nonsort_items"))),
            ],
        },
        "Зона 3": {
            "title": "Автоматическая сортировка", "short": "Сортировка", "color": "#24c78a",
            "metrics": [
                ("Отсортировано", format_value(value("items_sorted"))),
                ("Поток", rate("items_sorted")),
                ("Сортировщиков", format_value(value("sorters_active"))),
                ("Загрузка", format_value(value("sorter_avg_utilization_pct"), "%")),
            ],
        },
        "Зона 4": {
            "title": "Палетизация и отгрузка", "short": "Отгрузка", "color": "#f59e0b",
            "metrics": [
                ("КТЯ упаковано", format_value(value("cases_packed"))),
                ("Палет сформировано", format_value(value("pallets_formed"))),
                ("Буфер палет", format_value(value("pallets_in_outbound_buffer"))),
                ("Машин загружено", format_value(value("trucks_loaded"))),
            ],
        },
    }


def warehouse_overview_figure(zone_data: dict[str, dict[str, Any]], selected_zone: str) -> go.Figure:
    fig = go.Figure()
    bounds = {
        "Зона 1": (10, 46, 52, 91),
        "Зона 2": (47.5, 95, 52, 91),
        "Зона 3": (47.5, 124, 10, 50.5),
        "Зона 4": (125.5, 154, 10, 91),
    }
    fig.add_shape(
        type="rect", x0=10, y0=10, x1=154, y1=91,
        line=dict(color="#52647b", width=2), fillcolor="#091727", layer="below",
    )
    fig.add_shape(
        type="rect", x0=0, y0=10, x1=10, y1=91,
        line=dict(width=0), fillcolor="#101c2b", layer="below",
    )
    fig.add_shape(
        type="rect", x0=154, y0=10, x1=164, y1=91,
        line=dict(width=0), fillcolor="#101c2b", layer="below",
    )
    fig.add_shape(
        type="rect", x0=10, y0=10, x1=46, y1=50.5,
        line=dict(color="#395069", width=1), fillcolor="#0d1d30", layer="below",
    )
    fig.add_annotation(
        x=28, y=47.4, text="<b>ОБОРОТНАЯ ТАРА</b>", showarrow=False,
        font=dict(size=9, color="#7187a1"),
    )

    for zone_id, (x0, x1, y0, y1) in bounds.items():
        data = zone_data[zone_id]
        color = data["color"]
        selected = zone_id == selected_zone
        fig.add_shape(
            type="rect", x0=x0, y0=y0, x1=x1, y1=y1,
            line=dict(color="#facc15" if selected else "rgba(255,255,255,0.12)", width=4 if selected else 1),
            fillcolor=color, opacity=0.30 if selected else 0.04, layer="below",
        )

    for zone_id, (x0, x1, y0, y1) in bounds.items():
        xs, ys = [], []
        for gx in range(int(x0) + 1, int(x1), 2):
            for gy in range(int(y0) + 1, int(y1), 2):
                xs.append(gx)
                ys.append(gy)
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="markers",
            marker=dict(size=8, color="rgba(0,0,0,0)", line=dict(width=0)),
            customdata=[[zone_id]] * len(xs),
            hoverinfo="none", showlegend=False,
        ))

    # Въездные доки, палетный буфер и линии депалетизации.
    for index, door_y in enumerate([57, 63, 69, 75, 81, 87], start=1):
        fig.add_shape(
            type="rect", x0=8.7, y0=door_y - 1.7, x1=10, y1=door_y + 1.7,
            line=dict(color="#91a5bd", width=1), fillcolor="#304157", layer="below",
        )
        fig.add_shape(
            type="rect", x0=2, y0=door_y - 1.35, x1=8.5, y1=door_y + 1.35,
            line=dict(color="#41536a", width=1), fillcolor="#172638", layer="below",
        )
        if index <= 4:
            fig.add_shape(
                type="rect", x0=14, y0=56 + index * 6, x1=19, y1=59.7 + index * 6,
                line=dict(color="#51c9f2", width=1), fillcolor="#143c52", layer="below",
            )
    for line_y in [60, 65, 70, 75, 80]:
        fig.add_shape(
            type="line", x0=21, y0=line_y, x1=43, y1=line_y,
            line=dict(color="#2f8aac", width=2), layer="below",
        )
        for x0 in [26, 34]:
            fig.add_shape(
                type="rect", x0=x0, y0=line_y - 1.7, x1=x0 + 4, y1=line_y + 1.7,
                line=dict(color="#53c9f1", width=1), fillcolor="#153a50", layer="below",
            )
    fig.add_annotation(x=28, y=54.5, text="20 постов", showarrow=False, font=dict(size=9, color="#75cfee"))

    # Двадцать инфид-линий показаны компактным банком; DWS-порталы стоят перед слиянием.
    for line_y in [58, 62, 66, 70, 74, 78, 82]:
        fig.add_shape(
            type="line", x0=51, y0=line_y, x1=91, y1=line_y,
            line=dict(color="#7666d8", width=2.4), layer="below",
        )
        fig.add_shape(
            type="rect", x0=78, y0=line_y - 1.25, x1=81, y1=line_y + 1.25,
            line=dict(color="#c4b5fd", width=1), fillcolor="#332765", layer="below",
        )
    fig.add_shape(
        type="line", x0=92, y0=57, x1=92, y1=84,
        line=dict(color="#a78bfa", width=5), layer="below",
    )
    fig.add_annotation(x=68, y=54.5, text="20 линий · DWS", showarrow=False, font=dict(size=9, color="#b8aafb"))

    # Главный сортировщик: замкнутый контур, чуты и буферы направлений.
    fig.add_shape(
        type="rect", x0=57, y0=18, x1=116, y1=42,
        line=dict(color="#3bd39c", width=3), fillcolor="#0d2c28", layer="below",
    )
    fig.add_shape(
        type="rect", x0=67, y0=25, x1=106, y1=35,
        line=dict(color="#2fb784", width=2), fillcolor="#091d1c", layer="below",
    )
    for chute_x in range(59, 116, 5):
        fig.add_shape(
            type="line", x0=chute_x, y0=15, x1=chute_x, y1=18,
            line=dict(color="#5ce0b2", width=2), layer="below",
        )
        fig.add_shape(
            type="line", x0=chute_x, y0=42, x1=chute_x, y1=45,
            line=dict(color="#5ce0b2", width=2), layer="below",
        )
    for sorter_x in [62, 72, 82, 92, 102]:
        fig.add_shape(
            type="rect", x0=sorter_x, y0=19.5, x1=sorter_x + 4, y1=22.3,
            line=dict(color="#8ef0c9", width=1), fillcolor="#1b7158", layer="below",
        )
    fig.add_annotation(x=86.5, y=29.7, text="<b>CROSS-BELT</b><br>чуты направлений",
                       showarrow=False, font=dict(size=10, color="#9ce9cf"))

    # Упаковочные ячейки, палетный буфер и выходные ворота.
    for row in range(5):
        y0 = 57 + row * 5.3
        fig.add_shape(
            type="rect", x0=129, y0=y0, x1=136, y1=y0 + 3.2,
            line=dict(color="#f6b63d", width=1), fillcolor="#423116", layer="below",
        )
        fig.add_shape(
            type="rect", x0=140, y0=y0, x1=147, y1=y0 + 3.2,
            line=dict(color="#f6b63d", width=1), fillcolor="#423116", layer="below",
        )
    for col in range(3):
        for row in range(4):
            fig.add_shape(
                type="rect", x0=129 + col * 6.3, y0=16 + row * 6.5,
                x1=133.5 + col * 6.3, y1=20.2 + row * 6.5,
                line=dict(color="#d99a25", width=1), fillcolor="#342a18", layer="below",
            )
    for door_y in [17, 23, 29, 35, 41, 47]:
        fig.add_shape(
            type="rect", x0=154, y0=door_y - 1.7, x1=155.3, y1=door_y + 1.7,
            line=dict(color="#91a5bd", width=1), fillcolor="#304157", layer="below",
        )
        fig.add_shape(
            type="rect", x0=155.5, y0=door_y - 1.35, x1=162, y1=door_y + 1.35,
            line=dict(color="#41536a", width=1), fillcolor="#172638", layer="below",
        )
    fig.add_annotation(x=140, y=53.8, text="10 линий упаковки", showarrow=False,
                       font=dict(size=9, color="#efbc57"))
    fig.add_annotation(x=140, y=13.1, text="буфер палет → 24 ворот", showarrow=False,
                       font=dict(size=9, color="#b59355"))

    # Обратный контур КТЯ и отдельная ветка нестандарта.
    for col in range(4):
        for row in range(3):
            fig.add_shape(
                type="rect", x0=15 + col * 6, y0=19 + row * 6,
                x1=19 + col * 6, y1=23 + row * 6,
                line=dict(color="#4e8daa", width=1), fillcolor="#163044", layer="below",
            )
    fig.add_shape(
        type="path", path="M 128,12 L 42,12 L 42,30 L 55,30",
        line=dict(color="#4aa3c5", width=2, dash="dash"), layer="below",
    )
    fig.add_annotation(x=82, y=12.8, text="← возврат пустых КТЯ", showarrow=False,
                       font=dict(size=9, color="#5799b4"))
    fig.add_shape(
        type="path", path="M 81,84 L 120,84 L 120,81 L 128,81",
        line=dict(color="#f59e0b", width=2, dash="dot"), layer="below",
    )
    fig.add_annotation(x=105, y=85.3, text="nonsort →", showarrow=False,
                       font=dict(size=9, color="#d99a31"))

    # Основной поток между зонами.
    for x, y, text, ax, ay in [
        (46.7, 71, "", -22, 0),
        (92, 51, "", 0, -22),
        (124.7, 31, "", -22, 0),
        (154.2, 31, "", -22, 0),
    ]:
        fig.add_annotation(
            x=x, y=y, text=text, showarrow=True, arrowhead=2, arrowsize=1,
            arrowwidth=2, arrowcolor="#78a9d5", ax=ax, ay=ay,
        )

    badge_positions = {
        "Зона 1": (15, 87), "Зона 2": (52.5, 87),
        "Зона 3": (53, 47), "Зона 4": (131, 87),
    }
    badge_x: list[float] = []
    badge_y: list[float] = []
    badge_text: list[str] = []
    badge_colors: list[str] = []
    badge_lines: list[str] = []
    hover_data: list[list[str]] = []
    title_positions = {
        "Зона 1": (29, 87, "center"),
        "Зона 2": (72, 87, "center"),
        "Зона 3": (78, 47, "center"),
        "Зона 4": (142, 87, "center"),
    }
    for zone_id, data in zone_data.items():
        badge_x.append(badge_positions[zone_id][0])
        badge_y.append(badge_positions[zone_id][1])
        badge_text.append(zone_id.split()[-1])
        badge_colors.append(data["color"])
        badge_lines.append("#facc15" if zone_id == selected_zone else "#dce8f5")
        hover_data.append([
            zone_id, data["title"], data["metrics"][0][0], data["metrics"][0][1],
            data["metrics"][1][0], data["metrics"][1][1],
        ])
        tx, ty, align = title_positions[zone_id]
        fig.add_annotation(
            x=tx, y=ty,
            text=(f"<b>{data['title']}</b><br>"
                  f"{data['metrics'][0][1]} · {data['metrics'][1][1]}"),
            showarrow=False, align=align, font=dict(size=9, color="#edf5ff"),
        )
    fig.add_trace(go.Scatter(
        x=badge_x, y=badge_y, mode="markers+text", text=badge_text,
        textposition="middle center", customdata=hover_data,
        marker=dict(size=28, color=badge_colors, line=dict(color=badge_lines, width=3)),
        textfont=dict(size=11, color="#071424"),
        hovertemplate=("<b>%{customdata[0]} · %{customdata[1]}</b><br>"
                       "%{customdata[2]}: %{customdata[3]}<br>"
                       "%{customdata[4]}: %{customdata[5]}<extra></extra>"),
        showlegend=False,
    ))
    fig.add_annotation(x=5, y=50, text="ВХОДЯЩИЙ<br>ТРАНСПОРТ", textangle=-90, showarrow=False,
                       font=dict(size=9, color="#7489a2"))
    fig.add_annotation(x=159, y=50, text="ИСХОДЯЩИЙ<br>ТРАНСПОРТ", textangle=90, showarrow=False,
                       font=dict(size=9, color="#7489a2"))
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="#071424", plot_bgcolor="#071424", height=590,
        margin=dict(l=4, r=4, t=5, b=5), showlegend=False, dragmode=False,
        clickmode="event+select",
        xaxis=dict(range=[0, 164], visible=False, fixedrange=True),
        yaxis=dict(range=[7, 94], visible=False, fixedrange=True),
        hoverlabel=dict(bgcolor="#10223a", bordercolor="#405a78", font=dict(color="#f8fafc")),
    )
    return fig


def robot_specs(params: dict[str, Any]) -> list[RobotSpec]:
    sorters_count = max(1, int(params.get("sorters_count", 10) or 10))
    specs: list[RobotSpec] = []

    def add_many(prefix: str, count: int, zone: str, x: float, y_step: float, width: float, height: float,
                 process_time: str, action: str, description: str, name: str) -> None:
        for idx in range(count):
            specs.append(RobotSpec(
                id=f"{prefix}_{idx + 1}",
                name=f"{name} #{idx + 1}",
                zone=zone,
                x=x,
                y=idx * y_step,
                width=width,
                height=height,
                process_time=process_time,
                action=action,
                description=description,
            ))

    add_many("WrapperRemover", 20, "Зона 1: приёмка", 0, 3, 2, 2, "0.5 мин/палета", "UNWRAP_PALLET", "Снимает стрейч-плёнку с входящей палеты перед депалетизацией.", "Снятие плёнки")
    add_many("Depalletizer", 20, "Зона 1: депалетизация", 3, 3, 3, 3, "1 мин/палета", "DEPALLETIZE", "Разбирает палету на КТЯ; сами КТЯ дальше едут в зону 2 по транспортному процессу.", "Депалетизатор")
    add_many("CaseUnpacker", 20, "Зона 2: вскрытие", 10, 4, 3, 3, "5 сек/КТЯ", "UNPACK_CASE", "Вскрывает КТЯ и выпускает товары на линию сканирования.", "Вскрытие КТЯ")
    add_many("Singulator", 20, "Зона 2: сингуляция", 14, 4, 4, 4, "0.36 сек/товар", "SINGULATE", "Разделяет поток товаров по одному, чтобы DWS-сканер видел отдельные единицы.", "Сингулятор")
    add_many("InfidConveyor", 20, "Зона 2: инфид-конвейер", 18, 4, 20, 1, "20 м при 1 м/с", "CONVEY", "Конвейерная секция с ёмкостью около 40 ячеек; не эксклюзивный ресурс.", "Инфид-конвейер")
    add_many("DWSScanner", 20, "Зона 2: DWS", 22, 4, 3, 3, "0.5 сек/товар", "DWS_SCAN", "Сканирует товар, читает направление и признак nonsort.", "DWS-сканер")
    add_many("DivertGate", 20, "Зона 2: отвод nonsort", 25, 4, 2, 2, "0.1 сек/товар", "DIVERT_NONSORT", "Отводит нестандартные товары из основного потока в сторону зоны 4.", "Отвод Nonsort")
    add_many("RescanRobot", 20, "Зона 2: рескан", 28, 4, 2, 2, "2 сек/товар", "RESCAN", "Повторно обрабатывает товар, если штрихкод не прочитался с первого раза.", "Повторный скан")
    add_many("EmptyCaseLoader", 10, "Зона 3: тара", 55, 5, 2, 2, "1 сек/КТЯ", "LOAD_EMPTY_CASE", "Подаёт пустой КТЯ на сортировщик перед упаковкой направления.", "Подача пустого КТЯ")
    add_many("SortingRobot", sorters_count, "Зона 3: сортировка", 60, 5, 5, 5, "0.36 сек/товар", "SORT", "Cross-belt сортировщик раскладывает товары в буферы направлений.", "Сортировщик")
    add_many("FilledCasePicker", 10, "Зона 3: съём КТЯ", 65, 5, 2, 2, "1 сек/КТЯ", "PICK_FILLED_CASE", "Снимает заполненный КТЯ и отправляет его на транспорт в зону 4.", "Съём полного КТЯ")
    add_many("TampingRobot", 10, "Зона 4: утряска", 100, 4, 3, 3, "5 сек/КТЯ", "TAMP", "Утрясает заполненный КТЯ перед заклейкой.", "Утряска КТЯ")
    add_many("SealingRobot", 10, "Зона 4: заклейка", 105, 4, 3, 3, "3 сек/КТЯ", "SEAL", "Заклеивает КТЯ перед палетизацией.", "Заклейка КТЯ")
    add_many("PalletizingRobot", 5, "Зона 4: палетизация", 110, 6, 6, 6, "10 сек/палета", "PALLETIZE", "Формирует палету из 20 КТЯ и передаёт её в буфер отгрузки.", "Палетайзер")
    return specs


ROBOT_ZONE_META = {
    "Зона 1": ("Приёмка", "#38bdf8"),
    "Зона 2": ("Вскрытие и DWS", "#a78bfa"),
    "Зона 3": ("Сортировка", "#34d399"),
    "Зона 4": ("Упаковка и отгрузка", "#f59e0b"),
}

ROBOT_TYPE_ABBREVIATIONS = {
    "WrapperRemover": "СП", "Depalletizer": "ДП", "CaseUnpacker": "ВК", "Singulator": "СГ",
    "InfidConveyor": "ИК", "DWSScanner": "DWS", "DivertGate": "NS", "RescanRobot": "RS",
    "EmptyCaseLoader": "ПК", "SortingRobot": "СР", "FilledCasePicker": "СК", "TampingRobot": "УТ",
    "SealingRobot": "ЗК", "PalletizingRobot": "ПЛ",
}


def robot_type_id(spec: RobotSpec) -> str:
    return spec.id.rsplit("_", 1)[0]


def robot_group_label(spec: RobotSpec) -> str:
    return spec.name.rsplit(" #", 1)[0]


def robot_zone_id(spec: RobotSpec) -> str:
    return spec.zone.split(":", 1)[0]


def grouped_robot_specs(specs: list[RobotSpec]) -> dict[str, list[RobotSpec]]:
    groups: dict[str, list[RobotSpec]] = {}
    for spec in specs:
        groups.setdefault(robot_type_id(spec), []).append(spec)
    return groups


def selected_robot_id_from_event(event: Any) -> str | None:
    if not event:
        return None
    selection = getattr(event, "selection", None)
    if selection is None and isinstance(event, dict):
        selection = event.get("selection")
    points = getattr(selection, "points", None)
    if points is None and isinstance(selection, dict):
        points = selection.get("points")
    if not points:
        return None
    point = points[0]
    customdata = getattr(point, "customdata", None)
    if customdata is None and isinstance(point, dict):
        customdata = point.get("customdata")
    if isinstance(customdata, (list, tuple)) and customdata:
        return str(customdata[0])
    if isinstance(customdata, str):
        return customdata
    return None


def zone_equipment_figure(
    specs: list[RobotSpec], zone_id: str, selected_id: str | None, docks_available: int
) -> go.Figure:
    groups = grouped_robot_specs([spec for spec in specs if robot_zone_id(spec) == zone_id])
    base_color = ROBOT_ZONE_META[zone_id][1]
    fig = go.Figure()
    coordinates: dict[str, list[tuple[float, float]]] = {}

    fig.add_shape(
        type="rect", x0=3, y0=6, x1=97, y1=92,
        line=dict(color="#40556e", width=2), fillcolor="#09192b", layer="below",
    )
    fig.add_shape(
        type="rect", x0=5.5, y0=8.5, x1=94.5, y1=89.5,
        line=dict(color="rgba(250,204,21,.2)", width=1, dash="dash"),
        fillcolor="rgba(0,0,0,0)", layer="below",
    )
    for pillar_x in [12, 30, 50, 70, 88]:
        for pillar_y in [12, 50, 86]:
            fig.add_shape(
                type="circle", x0=pillar_x - .45, y0=pillar_y - .45,
                x1=pillar_x + .45, y1=pillar_y + .45,
                line=dict(color="#53667d", width=1), fillcolor="#53667d", layer="below",
            )

    if zone_id == "Зона 1":
        lane_y = [13 + index * 3.75 for index in range(20)]
        coordinates["WrapperRemover"] = [(31, y) for y in lane_y]
        coordinates["Depalletizer"] = [(49, y) for y in lane_y]
        for index, y in enumerate(lane_y):
            fig.add_shape(
                type="line", x0=10, y0=y, x1=88, y1=y,
                line=dict(color="rgba(56,189,248,.18)", width=1.2), layer="below",
            )
            fig.add_shape(
                type="rect", x0=13, y0=y - 1.15, x1=20, y1=y + 1.15,
                line=dict(color="#317d9a", width=.7), fillcolor="#123448", layer="below",
            )
            if index % 4 == 0:
                fig.add_annotation(x=7.5, y=y, text=f"{index + 1:02d}", showarrow=False,
                                   font=dict(size=8, color="#647c97"))
        fig.add_shape(
            type="line", x0=57, y0=11, x1=57, y1=87,
            line=dict(color="#2e91b5", width=5), layer="below",
        )
        for y in [16, 28, 40, 52, 64, 76, 86]:
            fig.add_shape(
                type="rect", x0=3, y0=y - 2.2, x1=6.5, y1=y + 2.2,
                line=dict(color="#91a5bd", width=1), fillcolor="#304157", layer="below",
            )
        fig.add_annotation(x=16.5, y=95, text="<b>ПАЛЕТНЫЙ БУФЕР</b>", showarrow=False,
                           font=dict(size=9, color="#7eaec3"))
        fig.add_annotation(x=31, y=95, text="<b>СНЯТИЕ ПЛЁНКИ · 20</b>", showarrow=False,
                           font=dict(size=9, color="#8fd8f2"))
        fig.add_annotation(x=49, y=95, text="<b>ДЕПАЛЕТИЗАЦИЯ · 20</b>", showarrow=False,
                           font=dict(size=9, color="#8fd8f2"))
        fig.add_annotation(
            x=94, y=50, text="В ЗОНУ 2", showarrow=True, arrowhead=2, arrowsize=1,
            arrowwidth=2, arrowcolor="#68b9d7", ax=-45, ay=0,
            font=dict(size=9, color="#83c9e3"),
        )

    elif zone_id == "Зона 2":
        group_ids = [
            "CaseUnpacker", "Singulator", "InfidConveyor",
            "DWSScanner", "DivertGate", "RescanRobot",
        ]
        stage_x = [12, 27, 43, 59, 74, 87]
        lane_y = [12.5 + index * 3.8 for index in range(20)]
        for group_id, x in zip(group_ids, stage_x):
            coordinates[group_id] = [(x, y) for y in lane_y]
        for index, y in enumerate(lane_y):
            fig.add_shape(
                type="line", x0=7, y0=y, x1=92, y1=y,
                line=dict(color="rgba(167,139,250,.24)", width=1.5), layer="below",
            )
            if index % 4 == 0:
                fig.add_annotation(x=4.8, y=y, text=f"{index + 1:02d}", showarrow=False,
                                   font=dict(size=8, color="#72698e"))
        for y in lane_y:
            fig.add_shape(
                type="rect", x0=56.5, y0=y - 1.15, x1=61.5, y1=y + 1.15,
                line=dict(color="#b7a7f7", width=.7), fillcolor="#322663", layer="below",
            )
        fig.add_shape(
            type="line", x0=93, y0=10, x1=93, y1=88,
            line=dict(color="#8b7cf6", width=5), layer="below",
        )
        short_labels = ["ВСКРЫТИЕ", "СИНГУЛЯЦИЯ", "ИНФИД", "DWS", "NONSORT", "РЕСКАН"]
        for x, label in zip(stage_x, short_labels):
            fig.add_annotation(x=x, y=95, text=f"<b>{label}</b>", showarrow=False,
                               font=dict(size=8, color="#c3b8f8"))
        fig.add_annotation(
            x=95, y=50, text="НА СОРТЕР", showarrow=True, arrowhead=2, arrowsize=1,
            arrowwidth=2, arrowcolor="#aa96fb", ax=-40, ay=0,
            font=dict(size=9, color="#c6b9fb"),
        )
        fig.add_annotation(x=74, y=7.5, text="↘ ветка нестандарта", showarrow=False,
                           font=dict(size=9, color="#d49b3f"))

    elif zone_id == "Зона 3":
        loader_specs = groups["EmptyCaseLoader"]
        sorter_specs = groups["SortingRobot"]
        picker_specs = groups["FilledCasePicker"]
        loader_y = [15 + index * 7.7 for index in range(len(loader_specs))]
        picker_y = [15 + index * 7.7 for index in range(len(picker_specs))]
        coordinates["EmptyCaseLoader"] = [(13, y) for y in loader_y]
        coordinates["FilledCasePicker"] = [(87, y) for y in picker_y]
        coordinates["SortingRobot"] = [
            (50 + 27 * math.cos(2 * math.pi * index / len(sorter_specs)),
             50 + 23 * math.sin(2 * math.pi * index / len(sorter_specs)))
            for index in range(len(sorter_specs))
        ]
        fig.add_shape(
            type="rect", x0=23, y0=21, x1=77, y1=79,
            line=dict(color="#42d6a1", width=4), fillcolor="#0d2b28", layer="below",
        )
        fig.add_shape(
            type="rect", x0=34, y0=32, x1=66, y1=68,
            line=dict(color="#2fb784", width=2), fillcolor="#091d1c", layer="below",
        )
        for chute_y in [25, 32, 39, 46, 53, 60, 67, 74]:
            fig.add_shape(
                type="line", x0=18, y0=chute_y, x1=23, y1=chute_y,
                line=dict(color="#5ce0b2", width=2), layer="below",
            )
            fig.add_shape(
                type="line", x0=77, y0=chute_y, x1=82, y1=chute_y,
                line=dict(color="#5ce0b2", width=2), layer="below",
            )
        for chute_x in [28, 36, 44, 52, 60, 68, 74]:
            fig.add_shape(
                type="line", x0=chute_x, y0=16, x1=chute_x, y1=21,
                line=dict(color="#5ce0b2", width=2), layer="below",
            )
            fig.add_shape(
                type="line", x0=chute_x, y0=79, x1=chute_x, y1=84,
                line=dict(color="#5ce0b2", width=2), layer="below",
            )
        for y in loader_y:
            fig.add_shape(
                type="line", x0=15, y0=y, x1=22, y1=y,
                line=dict(color="rgba(52,211,153,.26)", width=1.2), layer="below",
            )
        for y in picker_y:
            fig.add_shape(
                type="line", x0=78, y0=y, x1=85, y1=y,
                line=dict(color="rgba(52,211,153,.26)", width=1.2), layer="below",
            )
        fig.add_annotation(x=13, y=95, text="<b>ПОДАЧА ПУСТЫХ КТЯ · 10</b>", showarrow=False,
                           font=dict(size=9, color="#83dfbd"))
        fig.add_annotation(x=50, y=50, text="<b>CROSS-BELT</b><br>чуты направлений",
                           showarrow=False, font=dict(size=11, color="#a5ead1"))
        fig.add_annotation(x=87, y=95, text="<b>СЪЁМ ПОЛНЫХ КТЯ · 10</b>", showarrow=False,
                           font=dict(size=9, color="#83dfbd"))
        fig.add_annotation(
            x=96, y=50, text="В ЗОНУ 4", showarrow=True, arrowhead=2, arrowsize=1,
            arrowwidth=2, arrowcolor="#5bd1a7", ax=-40, ay=0,
            font=dict(size=9, color="#83dfbd"),
        )

    else:
        lane_y = [14 + index * 7.4 for index in range(10)]
        pallet_y = [18 + index * 15 for index in range(5)]
        coordinates["TampingRobot"] = [(20, y) for y in lane_y]
        coordinates["SealingRobot"] = [(39, y) for y in lane_y]
        coordinates["PalletizingRobot"] = [(62, y) for y in pallet_y]
        for index, y in enumerate(lane_y):
            target_y = pallet_y[min(index // 2, len(pallet_y) - 1)]
            fig.add_shape(
                type="line", x0=9, y0=y, x1=46, y1=y,
                line=dict(color="rgba(245,158,11,.3)", width=2), layer="below",
            )
            fig.add_shape(
                type="line", x0=46, y0=y, x1=59, y1=target_y,
                line=dict(color="rgba(245,158,11,.22)", width=1.2), layer="below",
            )
        for col in range(3):
            for row in range(8):
                fig.add_shape(
                    type="rect", x0=72 + col * 6, y0=12 + row * 9.1,
                    x1=76 + col * 6, y1=17 + row * 9.1,
                    line=dict(color="#bd8524", width=.8), fillcolor="#372a17", layer="below",
                )
        for y in [14, 21, 28, 35, 42, 49, 56, 63, 70, 77, 84]:
            fig.add_shape(
                type="rect", x0=94, y0=y - 2.1, x1=97, y1=y + 2.1,
                line=dict(color="#91a5bd", width=1), fillcolor="#304157", layer="below",
            )
        fig.add_annotation(x=20, y=95, text="<b>УТРЯСКА · 10</b>", showarrow=False,
                           font=dict(size=9, color="#efbc57"))
        fig.add_annotation(x=39, y=95, text="<b>ЗАКЛЕЙКА · 10</b>", showarrow=False,
                           font=dict(size=9, color="#efbc57"))
        fig.add_annotation(x=62, y=95, text="<b>ПАЛЕТАЙЗЕРЫ · 5</b>", showarrow=False,
                           font=dict(size=9, color="#efbc57"))
        fig.add_annotation(x=81, y=95, text="<b>БУФЕР ПАЛЕТ</b>", showarrow=False,
                           font=dict(size=9, color="#b99558"))
        fig.add_annotation(x=96, y=95, text=f"<b>{docks_available}/24 ВОРОТ</b>", showarrow=False,
                           font=dict(size=9, color="#aebed2"))
        fig.add_annotation(
            x=96, y=50, text="В МАШИНУ", showarrow=True, arrowhead=2, arrowsize=1,
            arrowwidth=2, arrowcolor="#d99a31", ax=-38, ay=0,
            font=dict(size=9, color="#efbc57"),
        )
        fig.add_shape(
            type="line", x0=8, y0=88, x1=47, y1=88,
            line=dict(color="#f59e0b", width=2, dash="dot"), layer="below",
        )
        fig.add_annotation(x=27, y=89.5, text="nonsort / ручная обработка",
                           showarrow=False, font=dict(size=9, color="#d99a31"))

    selected_point: tuple[float, float, RobotSpec] | None = None
    symbols = ["circle", "square", "diamond", "hexagon", "triangle-up", "triangle-down"]
    for group_index, (group_id, group_specs) in enumerate(groups.items()):
        points = coordinates[group_id]
        regular_x: list[float] = []
        regular_y: list[float] = []
        customdata: list[list[str]] = []
        for spec, (x, y) in zip(group_specs, points):
            if spec.id == selected_id:
                selected_point = (x, y, spec)
                continue
            regular_x.append(x)
            regular_y.append(y)
            customdata.append([
                spec.id, spec.name, spec.process_time, f"{spec.width:g} × {spec.height:g} м",
            ])
        if regular_x:
            fig.add_trace(go.Scatter(
                x=regular_x, y=regular_y, mode="markers", customdata=customdata,
                marker=dict(
                    size=9 if len(group_specs) <= 10 else 7,
                    color=base_color, opacity=.82, symbol=symbols[group_index % len(symbols)],
                    line=dict(color="#dce8f5", width=.7),
                ),
                hovertemplate=("<b>%{customdata[1]}</b><br>Цикл: %{customdata[2]}"
                               "<br>Габарит: %{customdata[3]}<extra></extra>"),
                showlegend=False,
            ))

    if selected_point:
        x, y, spec = selected_point
        fig.add_trace(go.Scatter(
            x=[x], y=[y], mode="markers", customdata=[[spec.id, spec.name, spec.process_time]],
            marker=dict(size=17, color=base_color, line=dict(color="#facc15", width=4)),
            hovertemplate="<b>%{customdata[1]}</b><br>Цикл: %{customdata[2]}<extra></extra>",
            showlegend=False,
        ))
        fig.add_annotation(
            x=x, y=y, text=f"№{spec.id.rsplit('_', 1)[1]}", showarrow=True,
            arrowhead=0, arrowwidth=1, arrowcolor="#facc15", ax=0, ay=-24,
            bgcolor="#10223a", bordercolor="#facc15", borderwidth=1, borderpad=3,
            font=dict(size=9, color="#fff7c2"),
        )

    fig.update_layout(
        template="plotly_dark", paper_bgcolor="#071424", plot_bgcolor="#071424", height=560,
        margin=dict(l=5, r=5, t=22, b=5), showlegend=False, dragmode=False,
        clickmode="event+select",
        xaxis=dict(range=[0, 100], visible=False, fixedrange=True),
        yaxis=dict(range=[4, 98], visible=False, fixedrange=True),
        hoverlabel=dict(bgcolor="#10223a", bordercolor="#405a78", font=dict(color="#f8fafc")),
    )
    return fig


def render_equipment_card(spec: RobotSpec) -> None:
    type_id = robot_type_id(spec)
    abbreviation = ROBOT_TYPE_ABBREVIATIONS.get(type_id, "R")
    number = spec.id.rsplit("_", 1)[1]
    st.markdown(
        f"""
        <div class='equipment-card'>
            <div class='equipment-badge'>{abbreviation}</div>
            <div class='equipment-name'><b>{robot_group_label(spec)} №{number}</b><span>{spec.zone}</span></div>
            <div class='equipment-value'><span>Цикл</span><b>{spec.process_time}</b></div>
            <div class='equipment-value'><span>Габарит</span><b>{spec.width:g} × {spec.height:g} м</b></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_warehouse_layout(
    snapshot: dict[str, Any], timeline: list[dict[str, Any]], index: int, params: dict[str, Any]
) -> None:
    specs = robot_specs(params)
    spec_by_id = {spec.id: spec for spec in specs}
    zone_data = warehouse_zone_metrics(snapshot, timeline, index)

    zone_click_target = st.session_state.pop("_zone_click_target", None)
    if zone_click_target and zone_click_target in zone_data:
        st.session_state.warehouse_zone_selector = zone_click_target
    if st.session_state.get("warehouse_zone_selector") not in zone_data:
        st.session_state.warehouse_zone_selector = "Зона 1"
    selected_zone = st.radio(
        "Открыть зону",
        list(zone_data),
        format_func=lambda zone_id: f"{zone_id} · {zone_data[zone_id]['short']}",
        horizontal=True,
        key="warehouse_zone_selector",
    )

    event_overview = st.plotly_chart(
        warehouse_overview_figure(zone_data, selected_zone),
        key="warehouse_overview",
        on_select="rerun",
        selection_mode=("points",),
        config={"displayModeBar": False, "scrollZoom": False, "responsive": True},
    )
    event_selected_zone = selected_robot_id_from_event(event_overview)
    if event_selected_zone and event_selected_zone in zone_data and event_selected_zone != selected_zone:
        selected_zone = event_selected_zone
        st.session_state._zone_click_target = event_selected_zone
        st.rerun()

    selected_data = zone_data[selected_zone]
    equipment_count = sum(robot_zone_id(spec) == selected_zone for spec in specs)
    st.markdown(
        f"""
        <div class='warehouse-header'>
            <div>
                <div class='warehouse-kicker'>План сортировочного центра</div>
                <h2>{selected_zone} · {selected_data['title']}</h2>
            </div>
            <div class='warehouse-header-meta'>{equipment_count} единиц оборудования</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    metric_cards = "".join(
        f"<div class='zone-metric'><span>{label}</span><b>{value}</b></div>"
        for label, value in selected_data["metrics"]
    )
    st.markdown(f"<div class='zone-metrics'>{metric_cards}</div>", unsafe_allow_html=True)
    st.markdown(
        """
        <div class='warehouse-flow-legend'>
            <span><i style='background:#78a9d5'></i> основной поток</span>
            <span><i style='background:#f59e0b'></i> нестандартные товары</span>
            <span><i style='background:#4aa3c5'></i> возврат пустых КТЯ</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        "<div class='warehouse-subhead'><h3>Детальный план зоны</h3>"
        "<span>выберите тип и номер оборудования</span></div>",
        unsafe_allow_html=True,
    )

    zone_specs = [spec for spec in specs if robot_zone_id(spec) == selected_zone]
    zone_groups = grouped_robot_specs(zone_specs)
    selected_id = st.session_state.get("selected_robot_id")
    if selected_id not in {spec.id for spec in zone_specs}:
        selected_id = zone_specs[0].id
        st.session_state.selected_robot_id = selected_id
    selected_group = robot_type_id(spec_by_id[selected_id])
    if st.session_state.pop("_sync_robot_controls", False):
        st.session_state.robot_group_select = selected_group
        st.session_state.robot_quick_select = selected_id
    if st.session_state.get("robot_group_select") not in zone_groups:
        st.session_state.robot_group_select = selected_group

    control_cols = st.columns([1.6, 1], gap="medium")
    chosen_group = control_cols[0].selectbox(
        "Тип оборудования",
        list(zone_groups),
        format_func=lambda group_id: (
            f"{robot_group_label(zone_groups[group_id][0])} · {len(zone_groups[group_id])} ед."
        ),
        key="robot_group_select",
    )
    instance_options = [spec.id for spec in zone_groups[chosen_group]]
    if st.session_state.get("robot_quick_select") not in instance_options:
        st.session_state.robot_quick_select = instance_options[0]
    chosen_id = control_cols[1].selectbox(
        "Экземпляр",
        instance_options,
        format_func=lambda robot_id: f"№{robot_id.rsplit('_', 1)[1]}",
        key="robot_quick_select",
    )
    if chosen_id != selected_id:
        selected_id = chosen_id
        st.session_state.selected_robot_id = chosen_id

    event_equip = st.plotly_chart(
        zone_equipment_figure(
            specs,
            selected_zone,
            selected_id,
            max(1, int(params.get("docks_available", 15) or 15)),
        ),
        key="zone_equipment",
        on_select="rerun",
        selection_mode=("points",),
        config={"displayModeBar": False, "scrollZoom": False, "responsive": True},
    )
    event_selected_id = selected_robot_id_from_event(event_equip)
    if event_selected_id and event_selected_id in spec_by_id and event_selected_id != selected_id:
        selected_id = event_selected_id
        st.session_state.selected_robot_id = event_selected_id
        st.session_state._sync_robot_controls = True
        st.rerun()
    render_equipment_card(spec_by_id[selected_id])


def dataframe_until(timeline: list[dict[str, Any]], index: int) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    names = [
        "items_scanned", "items_sorted", "nonsort_items", "cases_packed", "pallets_formed", "trucks_loaded",
        "cases_returned_80", "cases_scrapped_20", "new_cases_created", "total_items_in", "total_items_out",
        "items_in_progress", "efficiency_percent", "zone1_pallet_buffer_pct", "sorter_avg_utilization_pct",
        "zone4_buffer_utilization_pct",
    ]
    for idx, snapshot in enumerate(timeline[: index + 1]):
        row = {"index": idx, "time_minutes": snapshot.get("time_minutes"), "time_str": snapshot.get("time_str")}
        for name in names:
            row[name] = numeric(metric(snapshot, name)[0])
        rows.append(row)
    return pd.DataFrame(rows)


def add_selected_line(fig: go.Figure, selected_minute: float | None) -> None:
    if selected_minute is not None:
        fig.add_vline(x=selected_minute, line_width=2, line_dash="dash", line_color="#facc15")
    fig.update_layout(template="plotly_dark", paper_bgcolor="#071424", plot_bgcolor="#0b1b30", margin=dict(l=20, r=20, t=45, b=20))


def line_chart(df: pd.DataFrame, columns: list[str], title: str, selected_minute: float | None) -> go.Figure:
    fig = go.Figure()
    for column in columns:
        if column in df.columns and bool(df[column].notna().any()):
            fig.add_trace(go.Scatter(x=df["time_minutes"], y=df[column], mode="lines", name=metric_label(column)))
    fig.update_layout(title=title, xaxis_title="Минута", yaxis_title="Значение")
    add_selected_line(fig, selected_minute)
    return fig


def rate_dataframe(timeline: list[dict[str, Any]], index: int) -> pd.DataFrame:
    rows = []
    for idx, snapshot in enumerate(timeline[: index + 1]):
        row = {"time_minutes": snapshot.get("time_minutes"), "time_str": snapshot.get("time_str")}
        for name in ["items_scanned", "items_sorted", "nonsort_items", "cases_packed", "pallets_formed", "trucks_loaded"]:
            row[name] = delta_per_hour(timeline, idx, name)[0]
        rows.append(row)
    return pd.DataFrame(rows)


def render_graphs(timeline: list[dict[str, Any]], index: int) -> None:
    df = dataframe_until(timeline, index)
    selected_minute = numeric(timeline[index].get("time_minutes"))
    st.plotly_chart(line_chart(df, ["items_scanned", "items_sorted"], "Просканировано и отсортировано товаров", selected_minute))
    cols = st.columns(2)
    cols[0].plotly_chart(line_chart(df, ["cases_packed", "pallets_formed"], "Упаковка и палетизация", selected_minute))
    cols[1].plotly_chart(line_chart(df, ["trucks_loaded"], "Загружено машин", selected_minute))
    rates = rate_dataframe(timeline, index)
    st.plotly_chart(line_chart(rates, ["items_scanned", "items_sorted", "cases_packed", "pallets_formed"], "Скорость обработки", selected_minute))


def write_what_if_params(params: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with PARAMS_PATH.open("w", encoding="utf-8") as file:
        json.dump(params, file, indent=2, ensure_ascii=False)


def validate_timeline_file(path: Path) -> tuple[bool, str]:
    loaded = load_timeline(path)
    if loaded["errors"]:
        return False, "; ".join(loaded["errors"])
    return True, f"Загружено снимков: {len(loaded['timeline'])}"


def load_recommendations() -> list[dict[str, Any]]:
    loaded = load_timeline(TIMELINE_PATH)
    return [item for item in loaded.get("recommendations", []) if isinstance(item, dict)]


def run_simulation(params: dict[str, Any]) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = None
    if TIMELINE_PATH.exists():
        backup_path = DATA_DIR / f"timeline.backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
        shutil.copy2(TIMELINE_PATH, backup_path)

    write_what_if_params(params)
    try:
        completed = subprocess.run(
            [sys.executable, "-u", "main.py"],
            cwd=SIMULATION_DIR,
            capture_output=True,
            text=True,
            timeout=300,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        if backup_path and backup_path.exists():
            shutil.copy2(backup_path, TIMELINE_PATH)
        return {"ok": False, "stdout": exc.stdout or "", "stderr": exc.stderr or "Timeout 300 секунд", "returncode": None}

    ok, validation_message = validate_timeline_file(TIMELINE_PATH)
    if completed.returncode != 0 or not ok:
        if backup_path and backup_path.exists():
            shutil.copy2(backup_path, TIMELINE_PATH)
        stderr = completed.stderr
        if not ok:
            stderr = f"{stderr}\nПроверка нового timeline.json не пройдена: {validation_message}".strip()
        return {"ok": False, "stdout": completed.stdout, "stderr": stderr, "returncode": completed.returncode}
    return {
        "ok": True,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "returncode": completed.returncode,
        "recommendations": load_recommendations(),
    }


def render_sidebar(load_result: dict[str, Any], timeline: list[dict[str, Any]]) -> None:
    st.sidebar.header("Настройки сценария")
    params = current_scenario_params(load_result)
    last_snapshot = timeline[-1] if timeline else {}
    last_sorters = numeric(metric(last_snapshot, "sorters_active")[0]) if last_snapshot else None
    current_sorters = int(last_sorters or params.get("sorters_count", 10) or 10)
    current_docks = int(params.get("docks_available", read_config_defaults()["docks_available"]) or 24)
    current_duration_hours = max(1, min(24, int(params.get("duration_minutes", 120) or 120) // 60))
    current_inflow = max(0.5, min(2.0, float(params.get("inflow_multiplier", 1.0) or 1.0)))
    current_processing_time = max(0.5, min(2.0, float(params.get("processing_time_multiplier", 1.0) or 1.0)))

    if "what_if_sorters" not in st.session_state:
        st.session_state.what_if_sorters = max(1, min(20, current_sorters))
    if "what_if_docks" not in st.session_state:
        st.session_state.what_if_docks = max(1, min(24, current_docks))
    if "what_if_duration_hours" not in st.session_state:
        st.session_state.what_if_duration_hours = current_duration_hours
    if "what_if_inflow" not in st.session_state:
        st.session_state.what_if_inflow = current_inflow
    if "what_if_processing_time" not in st.session_state:
        st.session_state.what_if_processing_time = current_processing_time

    sorters = st.sidebar.slider("Исправных обработчиков сортировки", 1, 20, key="what_if_sorters")
    docks = st.sidebar.slider("Ворот отгрузки", 1, 24, key="what_if_docks")
    inflow = st.sidebar.slider("Входящий поток, множитель", 0.5, 2.0, step=0.1, key="what_if_inflow")
    processing_time = st.sidebar.slider("Время обработки, множитель", 0.5, 2.0, step=0.1, key="what_if_processing_time")
    duration_hours = st.sidebar.slider("Длительность расчёта, часов", 1, 24, key="what_if_duration_hours")

    next_params = dict(params)
    next_params["sorters_count"] = int(sorters)
    next_params["docks_available"] = int(docks)
    next_params["inflow_multiplier"] = float(inflow)
    next_params["processing_time_multiplier"] = float(processing_time)
    next_params["duration_minutes"] = int(duration_hours) * 60
    for key, default in [("nonsort_percent", read_config_defaults()["nonsort_percent"]), ("scenario_name", "Базовый сценарий (Default)")]:
        next_params.setdefault(key, default)

    if st.sidebar.button("Запустить симуляцию", type="primary", width="stretch"):
        with st.spinner("Расчёт..."):
            result = run_simulation(next_params)
        st.session_state.last_run = result
        st.session_state.last_stdout = result.get("stdout", "")
        if result["ok"]:
            st.session_state.selected_snapshot_index = 0
            st.rerun()

    last_run = st.session_state.get("last_run")
    if last_run and last_run.get("ok"):
        st.sidebar.success("Расчёт завершён")
    elif last_run:
        st.sidebar.error("Ошибка расчёта")
        with st.sidebar.expander("Текст ошибки"):
            st.code(last_run.get("stderr") or "Ошибок не передано")


def main() -> None:
    setup_page()
    load_result = load_timeline()
    if load_result["errors"]:
        st.error("\n".join(load_result["errors"]))
        render_sidebar(load_result, [])
        return

    timeline: list[dict[str, Any]] = load_result["timeline"]
    params = current_scenario_params(load_result)
    scenario_name = params.get("scenario_name", "Сценарий без имени")

    st.markdown(
        f"<div class='hero'><h1>Сортировочный центр</h1><p>{scenario_name}</p></div>",
        unsafe_allow_html=True,
    )
    render_sidebar(load_result, timeline)

    max_index = len(timeline) - 1
    default_index = min(max(st.session_state.get("selected_snapshot_index", max_index), 0), max_index)
    st.session_state.selected_snapshot_index = default_index
    selected_index = st.slider(
        "Время расчёта",
        min_value=0,
        max_value=max_index,
        step=1,
        format="%d",
        key="selected_snapshot_index",
    )
    snapshot = timeline[selected_index]
    st.caption(f"{snapshot.get('time_str', MISSING)} · {format_value(snapshot.get('time_minutes'))} мин")
    warning = timeline_data_warning(timeline)
    if warning:
        st.warning(warning)

    render_kpi_cards(snapshot, timeline, selected_index)
    render_warehouse_layout(snapshot, timeline, selected_index, params)

    st.subheader("Динамика")
    render_graphs(timeline, selected_index)
    with st.expander("Данные модели"):
        data_tabs = st.tabs(["Текущий момент", "Временной ряд", "Параметры"])
        with data_tabs[0]:
            st.dataframe(readable_snapshot_dataframe(snapshot), width="stretch", hide_index=True)
        with data_tabs[1]:
            st.dataframe(readable_dataframe(dataframe_until(timeline, selected_index)), width="stretch")
        with data_tabs[2]:
            st.dataframe(params_dataframe(params), width="stretch", hide_index=True)


if __name__ == "__main__":
    main()
