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
            min-height: 112px; padding: 14px 16px; border-radius: 16px;
            background: rgba(14, 34, 58, .92); border: 1px solid rgba(112, 169, 235, .18);
        }
        .kpi-title { color: #9eb6d8; font-size: .82rem; }
        .kpi-value { color: #f4f8ff; font-size: 1.55rem; font-weight: 750; margin-top: .35rem; }
        .kpi-note { color: #7f97b8; font-size: .76rem; margin-top: .25rem; }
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
        [{"Параметр": param_label(str(key)), "Значение": value} for key, value in params.items()]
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
        return (
            "Файл результатов выглядит созданным старой версией модели: крупные счётчики уже заполнены "
            "в первом снимке и дальше не меняются. Я исправил сохранение snapshot в `simulation/main.py`; "
            "перезапустите симуляцию, чтобы скорости и графики считались по настоящей динамике. "
            f"Подозрительные поля: {', '.join(flat_large)}."
        )
    return None


def collect_diagnostics(timeline: list[dict[str, Any]]) -> dict[str, Any]:
    expected = [
        "zone1.pallets_received", "zone1.pallets_processed", "zone1.pallets_in_buffer", "zone1.cases_unpacked",
        "zone2.items_scanned", "zone2.scan_errors", "zone2.nonsort_items",
        "zone3.items_sorted", "zone3.sorters_active", "zone3.items_per_sorter",
        "zone4.cases_packed", "zone4.pallets_formed", "zone4.pallets_in_buffer", "zone4.trucks_loaded",
        "returns.cases_returned_80", "returns.cases_scrapped_20", "returns.new_cases_created",
        "system.total_items_in", "system.total_items_out", "system.items_in_progress", "system.efficiency_percent",
    ]
    missing = sorted({path for snapshot in timeline for path in expected if get_path(snapshot, path) is None})
    negatives: list[str] = []
    for snapshot in timeline:
        minute = snapshot.get("time_minutes", "?")
        pallets = numeric(metric(snapshot, "pallets_formed")[0])
        trucks = numeric(metric(snapshot, "trucks_loaded")[0])
        if pallets is not None and trucks is not None:
            raw = pallets - trucks * 16
            if raw < 0:
                negatives.append(f"минута {minute}: сформированные палеты минус загруженные машины * 16 = {raw}")
    return {"missing": missing, "negative_estimates": negatives}


def status_class(snapshot: dict[str, Any], metric_name: str, value_name: str | None = None) -> str:
    value, _, _ = metric(snapshot, metric_name)
    number = numeric(value)
    if number is None:
        return "nodata"
    if value_name == "percent":
        if number >= 90:
            return "bad"
        if number >= 70:
            return "warn"
        return "ok"
    if metric_name in {"pallets_in_buffer", "pallets_in_outbound_buffer"}:
        if number >= 500:
            return "bad"
        if number >= 150:
            return "warn"
    if metric_name == "items_in_progress":
        if number >= 200_000:
            return "bad"
        if number >= 80_000:
            return "warn"
    return "ok"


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
        value, source, fallback = metric(snapshot, name)
        note = "Данные есть" if source else "Нет данных"
        if fallback:
            note = "Взято из совместимого поля"
        with cols[idx % 3]:
            st.markdown(
                f"<div class='kpi-card'><div class='kpi-title'>{title}</div>"
                f"<div class='kpi-value'>{format_value(value)}</div>"
                f"<div class='kpi-note'>{note}</div></div>",
                unsafe_allow_html=True,
            )

    st.subheader("Скорость за последний час")
    rate_names = [
        ("Сканирование, шт/ч", "items_scanned"),
        ("Сортировка, шт/ч", "items_sorted"),
        ("Упаковка, КТЯ/ч", "cases_packed"),
        ("Палетизация, палет/ч", "pallets_formed"),
    ]
    rate_cols = st.columns(4)
    for col, (title, name) in zip(rate_cols, rate_names):
        rate, window = delta_per_hour(timeline, index, name)
        if rate is None:
            badge = "Нет данных"
            badge_class = "rate-missing"
            explain = "В окне нет двух валидных снимков для расчёта."
        elif abs(rate) < 0.0001:
            badge = f"Нет прироста за {window:.0f} мин" if window else "Нет прироста"
            badge_class = "rate-idle"
            explain = "Счётчик есть, но за выбранное окно он не вырос."
        else:
            badge = f"Окно: {window:.0f} мин" if window else "Расчётное окно"
            badge_class = "rate-ok"
            explain = "Скорость считается по разнице накопительных счётчиков."
        col.markdown(
            f"<div class='rate-card'><div class='rate-title'>{title}</div>"
            f"<div class='rate-value'>{format_value(rate)}</div>"
            f"<span class='rate-note {badge_class}'>{badge}</span>"
            f"<div class='rate-explain'>{explain}</div></div>",
            unsafe_allow_html=True,
        )


def node_html(title: str, lines: list[str], css_class: str) -> str:
    body = "".join(f"<div class='node-line'>{line}</div>" for line in lines)
    return f"<div class='node {css_class}'><div class='node-title'>{title}</div>{body}</div>"


def line_total_flow(snapshot: dict[str, Any], timeline: list[dict[str, Any]], index: int, name: str, label: str) -> list[str]:
    total = metric(snapshot, name)[0]
    rate, window = delta_per_hour(timeline, index, name)
    window_text = f"{window:.0f} мин" if window else "н/д"
    return [
        f"Всего обработано: <b>{format_value(total)}</b>",
        f"<span class='node-flow'>Текущий поток: <b>{format_value(rate)}/ч</b></span>",
        f"Окно расчёта: {window_text}",
        label,
    ]


def render_plant_scheme(snapshot: dict[str, Any], timeline: list[dict[str, Any]], index: int) -> None:
    def number(name: str) -> float:
        return numeric(metric(snapshot, name)[0]) or 0

    def rate_text(name: str) -> str:
        rate, _ = delta_per_hour(timeline, index, name)
        return f"{format_value(rate)}/ч"

    pallets_received = number("pallets_received")
    pallets_processed = number("pallets_processed")
    pallet_buffer = number("pallets_in_buffer")
    cases_unpacked = number("cases_unpacked")
    cases_opened = numeric(get_path(snapshot, "zone2.cases_opened")) or 0
    items_scanned = number("items_scanned")
    nonsort_items = number("nonsort_items")
    items_sorted = number("items_sorted")
    cases_filled = number("cases_filled")
    cases_packed = number("cases_packed")
    pallets_formed = number("pallets_formed")
    trucks_loaded = number("trucks_loaded")
    returned_cases = number("cases_returned_80")
    scrapped_cases = number("cases_scrapped_20")
    new_cases = number("new_cases_created")

    pallets_in_work = max(0, pallets_received - pallets_processed - pallet_buffer)
    cases_before_open = max(0, cases_unpacked - cases_opened)
    sort_queue_items = max(0, items_scanned - nonsort_items - items_sorted)
    sorted_items_wait_case = max(0, items_sorted - cases_filled * 27)
    filled_cases_wait_pack = max(0, cases_filled - cases_packed)
    sealed_cases_wait_pallet = max(0, cases_packed - pallets_formed * 20)
    outbound_pallets_exact = number("pallets_in_outbound_buffer")
    outbound_pallets_est = max(0, pallets_formed - trucks_loaded * 16)
    nonsort_wait_est = max(0, nonsort_items - trucks_loaded * 16 * 29)
    empty_cases_est = max(0, 3500 + returned_cases + new_cases - cases_filled)

    main_nodes = [
        ("1. Приёмка палет", [
            f"Вошло всего: <b>{format_value(pallets_received)}</b>",
            f"Поток: <b>{rate_text('pallets_received')}</b>",
            f"Буфер палет: <b>{format_value(pallet_buffer)}</b>",
            f"В обработке: <b>{format_value(pallets_in_work)}</b>",
        ], status_class(snapshot, "pallets_in_buffer"), False),
        ("2. Депалетизация / КТЯ", [
            f"Палет разобрано: <b>{format_value(pallets_processed)}</b>",
            f"КТЯ на выходе: <b>{format_value(cases_unpacked)}</b>",
            f"КТЯ до вскрытия: <b>{format_value(cases_before_open)}</b>",
            f"Поток КТЯ: <b>{rate_text('cases_unpacked')}</b>",
        ], status_class(snapshot, "cases_unpacked"), True),
        ("3. Сканирование", [
            f"КТЯ вскрыто: <b>{format_value(cases_opened)}</b>",
            f"Товаров сканировано: <b>{format_value(items_scanned)}</b>",
            f"Поток скана: <b>{rate_text('items_scanned')}</b>",
            f"Нестандартных отведено: <b>{format_value(nonsort_items)}</b>",
        ], status_class(snapshot, "items_scanned"), False),
        ("4. Сортировка", [
            f"Очередь после DWS: <b>{format_value(sort_queue_items)}</b>",
            f"Отсортировано: <b>{format_value(items_sorted)}</b>",
            f"В слотах до КТЯ: <b>{format_value(sorted_items_wait_case)}</b>",
            f"Сортировщиков: <b>{format_value(number('sorters_active'))}</b>",
        ], status_class(snapshot, "sorter_avg_utilization_pct", "percent"), True),
        ("5. Упаковка и отгрузка", [
            f"Заполнено КТЯ: <b>{format_value(cases_filled)}</b>",
            f"Ждут упаковки: <b>{format_value(filled_cases_wait_pack)}</b>",
            f"Ждут палеты: <b>{format_value(sealed_cases_wait_pallet)}</b>",
            f"Палет к отгрузке: <b>{format_value(outbound_pallets_exact)}</b>",
            f"Машин загружено: <b>{format_value(trucks_loaded)}</b>",
        ], status_class(snapshot, "pallets_in_outbound_buffer"), True),
    ]
    branch_nodes = [
        ("Ветка нестандартных товаров", [
            f"Всего нестандартных: <b>{format_value(nonsort_items)}</b>",
            f"Оценка в тележках/очереди: <b>{format_value(nonsort_wait_est)}</b>",
            "Расход считается через 16 тележек по 29 товаров на машину.",
        ], "warn" if nonsort_wait_est > 0 else "ok", True),
        ("Пустые КТЯ / тара", [
            f"Вернулось годных: <b>{format_value(returned_cases)}</b>",
            f"Брак КТЯ: <b>{format_value(scrapped_cases)}</b>",
            f"Новых собрано: <b>{format_value(new_cases)}</b>",
            f"Оценка пустых КТЯ: <b>{format_value(empty_cases_est)}</b>",
        ], "warn" if scrapped_cases > returned_cases * 0.25 and returned_cases else "ok", True),
        ("Отгрузочный двор", [
            f"Палет сформировано: <b>{format_value(pallets_formed)}</b>",
            f"Буфер З4 точно: <b>{format_value(outbound_pallets_exact)}</b>",
            f"Не уехало оценочно: <b>{format_value(outbound_pallets_est)}</b>",
            f"Поток палет: <b>{rate_text('pallets_formed')}</b>",
        ], status_class(snapshot, "pallets_in_outbound_buffer"), True),
    ]

    def card(title: str, lines: list[str], css_class: str, estimated: bool) -> str:
        estimate = "<div class='node-estimate'>есть оценочные значения</div>" if estimated else ""
        return node_html(title, lines + ([estimate] if estimate else []), css_class)

    html = "<div class='plant-map'>" + "".join(card(*node) for node in main_nodes) + "</div>"
    html += "<div class='plant-arrow'>Основной поток: палеты → КТЯ → товары → отсортированные КТЯ → палеты → машины</div>"
    html += "<div class='plant-branch'>" + "".join(card(*node) for node in branch_nodes) + "</div>"
    st.markdown(html, unsafe_allow_html=True)
    st.caption("Точные остатки берутся напрямую из файла результатов. Оценочные остатки считаются по разнице накопительных счетчиков, потому что модель пока не пишет все внутренние очереди.")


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


def robot_map_figure(specs: list[RobotSpec], selected_id: str | None, zone_filter: str) -> go.Figure:
    all_groups = grouped_robot_specs(specs)
    zones = [
        zone_id for zone_id in ROBOT_ZONE_META
        if zone_filter == "Все зоны" or zone_id == zone_filter
    ]
    fig = go.Figure()
    lane_height = 15.5
    content_left = 13.0
    content_right = 98.5
    group_gap = 1.15
    selected_point: tuple[float, float, RobotSpec, str] | None = None

    for lane_index, zone_id in enumerate(zones):
        zone_title, zone_color = ROBOT_ZONE_META[zone_id]
        y0 = lane_index * lane_height
        y1 = y0 + lane_height - 1.2
        center_y = (y0 + y1) / 2
        zone_groups = [
            (group_id, group_specs)
            for group_id, group_specs in all_groups.items()
            if robot_zone_id(group_specs[0]) == zone_id
        ]
        group_width = (
            content_right - content_left - group_gap * (len(zone_groups) - 1)
        ) / len(zone_groups)

        fig.add_shape(
            type="rect", x0=0.5, y0=y0 + 0.25, x1=99.5, y1=y1,
            line=dict(color=zone_color, width=1),
            fillcolor=zone_color, opacity=0.075, layer="below",
        )
        fig.add_annotation(
            x=2.0, y=center_y - 0.5,
            text=f"<b>{zone_id}</b><br><span style='font-size:10px'>{zone_title}</span>",
            showarrow=False, xanchor="left", align="left",
            font=dict(size=13, color="#f8fafc"),
        )
        fig.add_annotation(
            x=2.0, y=center_y + 2.15,
            text=f"{sum(len(group) for _, group in zone_groups)} ед.",
            showarrow=False, xanchor="left",
            font=dict(size=10, color=zone_color),
        )

        for group_index, (group_id, group_specs) in enumerate(zone_groups):
            x0 = content_left + group_index * (group_width + group_gap)
            x1 = x0 + group_width
            group_selected = any(spec.id == selected_id for spec in group_specs)
            fig.add_shape(
                type="rect", x0=x0, y0=y0 + 1.15, x1=x1, y1=y1 - 0.8,
                line=dict(
                    color="#facc15" if group_selected else "rgba(203,213,225,.28)",
                    width=2.3 if group_selected else 1,
                ),
                fillcolor=zone_color,
                opacity=0.20 if group_selected else 0.105,
                layer="below",
            )
            fig.add_annotation(
                x=(x0 + x1) / 2, y=y0 + 2.45,
                text=f"<b>{robot_group_label(group_specs[0])}</b> · {len(group_specs)}",
                showarrow=False, align="center",
                font=dict(size=10 if len(zone_groups) > 4 else 11, color="#eef6ff"),
            )

            columns = min(5, len(group_specs))
            rows = math.ceil(len(group_specs) / columns)
            x_pad = min(2.0, group_width * 0.16)
            dot_x0 = x0 + x_pad
            dot_x1 = x1 - x_pad
            dot_y0 = y0 + 5.0
            dot_y1 = y1 - 2.0
            x_step = (dot_x1 - dot_x0) / max(1, columns - 1)
            y_step = (dot_y1 - dot_y0) / max(1, rows - 1)
            xs: list[float] = []
            ys: list[float] = []
            customdata: list[list[str]] = []

            for robot_index, spec in enumerate(group_specs):
                column = robot_index % columns
                row = robot_index // columns
                point_x = (dot_x0 + dot_x1) / 2 if columns == 1 else dot_x0 + column * x_step
                point_y = (dot_y0 + dot_y1) / 2 if rows == 1 else dot_y0 + row * y_step
                if spec.id == selected_id:
                    selected_point = (point_x, point_y, spec, zone_color)
                    continue
                xs.append(point_x)
                ys.append(point_y)
                customdata.append([
                    spec.id, spec.name, spec.zone, spec.process_time,
                    f"{spec.width:g} × {spec.height:g} м",
                ])

            if xs:
                fig.add_trace(go.Scatter(
                    x=xs, y=ys, mode="markers", customdata=customdata,
                    marker=dict(
                        size=10 if len(zone_groups) <= 4 else 8,
                        color=zone_color, opacity=0.9,
                        line=dict(width=1, color="rgba(248,250,252,.72)"),
                    ),
                    hovertemplate=(
                        "<b>%{customdata[1]}</b><br>%{customdata[2]}"
                        "<br>Цикл: %{customdata[3]}<br>Габарит: %{customdata[4]}"
                        "<extra>Нажмите для выбора</extra>"
                    ),
                    showlegend=False,
                ))

            if group_index < len(zone_groups) - 1:
                fig.add_annotation(
                    x=x1 + group_gap / 2, y=center_y, text="›",
                    showarrow=False, font=dict(size=21, color=zone_color),
                )

        if lane_index < len(zones) - 1:
            fig.add_annotation(
                x=6.5, y=y1 + 0.58, text="↓",
                showarrow=False, font=dict(size=17, color="#6f8bad"),
            )

    if selected_point:
        point_x, point_y, selected_spec, zone_color = selected_point
        fig.add_trace(go.Scatter(
            x=[point_x], y=[point_y], mode="markers",
            customdata=[[
                selected_spec.id, selected_spec.name, selected_spec.zone,
                selected_spec.process_time, f"{selected_spec.width:g} × {selected_spec.height:g} м",
            ]],
            marker=dict(
                size=16, color=zone_color, symbol="circle",
                line=dict(width=4, color="#facc15"),
            ),
            hovertemplate=(
                "<b>%{customdata[1]}</b><br>%{customdata[2]}"
                "<br>Цикл: %{customdata[3]}<br>Габарит: %{customdata[4]}"
                "<extra>Выбран</extra>"
            ),
            showlegend=False,
        ))

    total_height = len(zones) * lane_height
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#071424",
        plot_bgcolor="#09192b",
        height=680 if len(zones) > 1 else 310,
        margin=dict(l=5, r=5, t=8, b=5),
        xaxis=dict(range=[0, 100], visible=False, fixedrange=True),
        yaxis=dict(range=[total_height - 0.4, -0.4], visible=False, fixedrange=True),
        hoverlabel=dict(bgcolor="#10223a", bordercolor="#405a78", font=dict(color="#f8fafc")),
        showlegend=False,
        clickmode="event+select",
        dragmode=False,
    )
    return fig


def render_robot_card(spec: RobotSpec | None) -> None:
    if spec is None:
        st.markdown(
            """
            <div class='robot-help'>
                <div class='robot-kicker'>Паспорт оборудования</div>
                <h3>Выберите робота</h3>
                <div class='muted'>Нажмите на точку в группе или выберите экземпляр в списке.</div>
                <div class='robot-description'>У каждого экземпляра на схеме есть отдельная интерактивная точка. После выбора здесь появятся его координаты из модели, габариты, операция и время цикла.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    type_id = robot_type_id(spec)
    abbreviation = ROBOT_TYPE_ABBREVIATIONS.get(type_id, "R")
    number = spec.id.rsplit("_", 1)[1]
    st.markdown(
        f"""
        <div class='robot-help'>
            <div class='robot-kicker'>Паспорт оборудования</div>
            <h3>{spec.name}</h3>
            <div class='muted'>{spec.zone}</div>
            <div class='robot-identity'>
                <div class='robot-icon'>{abbreviation}</div>
                <div><b>{robot_group_label(spec)}</b><span>Экземпляр №{number} · ID {spec.id}</span></div>
            </div>
            <div class='robot-stat-grid'>
                <div class='robot-stat'><span>Время цикла</span><b>{spec.process_time}</b></div>
                <div class='robot-stat'><span>Габарит</span><b>{spec.width:g} × {spec.height:g} м</b></div>
                <div class='robot-stat'><span>Координата модели</span><b>x {spec.x:g} · y {spec.y:g}</b></div>
                <div class='robot-stat'><span>Операция</span><b>{spec.action}</b></div>
            </div>
            <div class='robot-description'>{spec.description}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_robot_layout(params: dict[str, Any]) -> None:
    specs = robot_specs(params)
    spec_by_id = {spec.id: spec for spec in specs}
    selected_id = st.session_state.get("selected_robot_id")
    if selected_id not in spec_by_id:
        selected_id = specs[0].id
        st.session_state.selected_robot_id = selected_id

    if st.session_state.pop("_sync_robot_controls", False):
        selected_spec = spec_by_id[selected_id]
        st.session_state.robot_group_select = robot_type_id(selected_spec)
        st.session_state.robot_quick_select = selected_id

    st.subheader("Карта оборудования")
    st.markdown(
        "<div class='robot-map-hint'><b>Технологический маршрут</b><span>Каждая точка — отдельный экземпляр. Группы идут слева направо по ходу обработки; точные координаты и габариты показываются в паспорте.</span></div>",
        unsafe_allow_html=True,
    )
    zone_cards = []
    for zone_id, (title, color) in ROBOT_ZONE_META.items():
        zone_specs = [spec for spec in specs if robot_zone_id(spec) == zone_id]
        type_count = len(grouped_robot_specs(zone_specs))
        type_word = "тип" if type_count == 1 else "типа" if 2 <= type_count <= 4 else "типов"
        zone_cards.append(
            f"<div class='robot-zone-summary' style='border-top:2px solid {color}'>"
            f"<span>{zone_id} · {title}</span><b>{len(zone_specs)} ед.</b>"
            f"<small>{type_count} {type_word} оборудования</small></div>"
        )
    st.markdown(f"<div class='robot-overview'>{''.join(zone_cards)}</div>", unsafe_allow_html=True)

    control_cols = st.columns([1, 1.45, 1.15], gap="medium")
    zone_filter = control_cols[0].selectbox(
        "Показать на схеме",
        ["Все зоны", *ROBOT_ZONE_META.keys()],
        key="robot_zone_filter",
    )
    available_specs = [
        spec for spec in specs
        if zone_filter == "Все зоны" or robot_zone_id(spec) == zone_filter
    ]
    available_groups = grouped_robot_specs(available_specs)
    selected_group = robot_type_id(spec_by_id[selected_id])
    if selected_group not in available_groups:
        selected_group = next(iter(available_groups))
        selected_id = available_groups[selected_group][0].id
        st.session_state.selected_robot_id = selected_id
        st.session_state.robot_group_select = selected_group
        st.session_state.robot_quick_select = selected_id
    elif st.session_state.get("robot_group_select") not in available_groups:
        st.session_state.robot_group_select = selected_group

    chosen_group = control_cols[1].selectbox(
        "Тип оборудования",
        list(available_groups),
        format_func=lambda group_id: (
            f"{robot_group_label(available_groups[group_id][0])} · {len(available_groups[group_id])} ед."
        ),
        key="robot_group_select",
    )
    instance_options = [spec.id for spec in available_groups[chosen_group]]
    if st.session_state.get("robot_quick_select") not in instance_options:
        st.session_state.robot_quick_select = instance_options[0]
    chosen_id = control_cols[2].selectbox(
        "Экземпляр",
        instance_options,
        format_func=lambda robot_id: f"№{robot_id.rsplit('_', 1)[1]} · {spec_by_id[robot_id].name}",
        key="robot_quick_select",
    )
    if chosen_id != selected_id:
        selected_id = chosen_id
        st.session_state.selected_robot_id = chosen_id

    legend = "".join(
        f"<span><i style='background:{color}'></i>{zone_id} · {title}</span>"
        for zone_id, (title, color) in ROBOT_ZONE_META.items()
    )
    st.markdown(
        f"<div class='robot-map-legend'>{legend}<span>• точка = 1 экземпляр</span><span style='color:#facc15'>◉ выбранный</span></div>",
        unsafe_allow_html=True,
    )
    event = st.plotly_chart(
        robot_map_figure(specs, selected_id, zone_filter),
        use_container_width=True,
        key="robot_map_v2",
        on_select="rerun",
        selection_mode=("points",),
        config={"displayModeBar": False, "scrollZoom": False, "responsive": True},
    )
    event_selected_id = selected_robot_id_from_event(event)
    if event_selected_id and event_selected_id in spec_by_id and event_selected_id != selected_id:
        st.session_state.selected_robot_id = event_selected_id
        st.session_state._sync_robot_controls = True
        st.rerun()

    detail_col, note_col = st.columns([1.7, 1], gap="large")
    with detail_col:
        render_robot_card(spec_by_id[selected_id])
    with note_col:
        st.markdown(
            """
            <div class='robot-help'>
                <div class='robot-kicker'>Как читать схему</div>
                <h3>Без лишнего масштаба</h3>
                <div class='muted'>Схема показывает логику потока, а не строительный план.</div>
                <div class='robot-description'>
                    Ряды соответствуют зонам предприятия, карточки — последовательным операциям,
                    а точки внутри карточек — реальным экземплярам из модели. Такой вид не растягивает
                    цех из-за длинных конвейеров и не накладывает оборудование друг на друга.
                    Физические X/Y и размеры выбранного объекта всегда доступны в паспорте слева.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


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
    st.plotly_chart(line_chart(df, ["items_scanned", "items_sorted"], "Просканировано и отсортировано товаров", selected_minute), use_container_width=True)
    cols = st.columns(2)
    cols[0].plotly_chart(line_chart(df, ["cases_packed", "pallets_formed"], "Упаковка и палетизация", selected_minute), use_container_width=True)
    cols[1].plotly_chart(line_chart(df, ["trucks_loaded"], "Загружено машин", selected_minute), use_container_width=True)
    rates = rate_dataframe(timeline, index)
    st.plotly_chart(line_chart(rates, ["items_scanned", "items_sorted", "cases_packed", "pallets_formed"], "Скорость обработки", selected_minute), use_container_width=True)


def render_useful_report(snapshot: dict[str, Any], timeline: list[dict[str, Any]], index: int) -> None:
    scanned_rate = delta_per_hour(timeline, index, "items_scanned")[0]
    sorted_rate = delta_per_hour(timeline, index, "items_sorted")[0]
    packed_rate = delta_per_hour(timeline, index, "cases_packed")[0]
    pallet_rate = delta_per_hour(timeline, index, "pallets_formed")[0]
    sorter_util = numeric(metric(snapshot, "sorter_avg_utilization_pct")[0])
    zone4_util = numeric(metric(snapshot, "zone4_buffer_utilization_pct")[0])
    pallet_buffer = numeric(metric(snapshot, "pallets_in_buffer")[0]) or 0
    trucks_loaded = numeric(metric(snapshot, "trucks_loaded")[0]) or 0
    pallets_formed = numeric(metric(snapshot, "pallets_formed")[0]) or 0

    if sorter_util is not None and sorter_util >= 90:
        bottleneck = "Сортировка на пределе: добавьте сортировщиков или снизьте входящий поток."
    elif zone4_util is not None and zone4_util >= 70:
        bottleneck = "Отгрузка начинает забиваться: проверьте ворота и правило комплектации машины."
    elif pallet_buffer > 0:
        bottleneck = "Приёмка копит палеты: входящий поток выше текущей обработки."
    else:
        bottleneck = "Явного узкого места по текущему снимку не видно."

    if pallets_formed > 0 and trucks_loaded == 0:
        action = "Если нужно увидеть отгрузку, увеличьте длительность сценария: машина ждёт партию палет и nonsort-тележек."
    elif sorted_rate is not None and scanned_rate is not None and sorted_rate < scanned_rate * 0.9:
        action = "Сортировка отстаёт от сканирования: увеличьте количество сортировщиков в сайдбаре."
    elif packed_rate is not None and pallet_rate is not None and packed_rate > 0 and pallet_rate == 0:
        action = "КТЯ упаковываются, но палеты не формируются: смотрите зону 4 и запас пустых палет."
    else:
        action = "Для сравнения сценариев меняйте поток, сортировщиков, ворота и время обработки в сайдбаре."

    cards = [
        ("Поток сейчас", f"Скан: {format_value(scanned_rate)}/ч; сортировка: {format_value(sorted_rate)}/ч; упаковка: {format_value(packed_rate)}/ч."),
        ("Главный риск", bottleneck),
        ("Что сделать", action),
    ]
    cols = st.columns(3)
    for col, (title, body) in zip(cols, cards):
        col.markdown(f"<div class='decision-card'><h4>{title}</h4><p>{body}</p></div>", unsafe_allow_html=True)


def render_recommendations(recommendations: list[dict[str, Any]]) -> None:
    st.subheader("Рекомендации по итогам симуляции")
    if not recommendations:
        st.info("В текущем файле результатов рекомендаций нет. Запустите симуляцию ещё раз, чтобы модель сформировала анализ.")
        return

    for item in recommendations:
        title = str(item.get("title") or "Рекомендация")
        reason = str(item.get("reason") or "Причина не указана.")
        recommendation = str(item.get("recommendation") or "Рекомендация не указана.")
        level = item.get("level")
        message = f"**{title}**\n\nПочему: {reason}\n\nЧто сделать: {recommendation}"
        if level == "critical":
            st.error(message)
        elif level == "warning":
            st.warning(message)
        else:
            st.success(message)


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

    st.sidebar.caption("Время обработки 0.5x быстрее базового, 2.0x медленнее. Для быстрой проверки оставьте 1–2 часа.")

    next_params = dict(params)
    next_params["sorters_count"] = int(sorters)
    next_params["docks_available"] = int(docks)
    next_params["inflow_multiplier"] = float(inflow)
    next_params["processing_time_multiplier"] = float(processing_time)
    next_params["duration_minutes"] = int(duration_hours) * 60
    for key, default in [("nonsort_percent", read_config_defaults()["nonsort_percent"]), ("scenario_name", "Базовый сценарий (Default)")]:
        next_params.setdefault(key, default)

    if st.sidebar.button("Запустить симуляцию", type="primary", use_container_width=True):
        with st.spinner(f"Считаю {duration_hours} ч. Результаты обновятся только после успешного завершения."):
            result = run_simulation(next_params)
        st.session_state.last_run = result
        st.session_state.last_stdout = result.get("stdout", "")
        if result["ok"]:
            st.session_state.selected_snapshot_index = 0
            st.rerun()

    st.sidebar.header("Статус запуска")
    last_run = st.session_state.get("last_run")
    if not last_run:
        st.sidebar.info("В этой сессии симуляция ещё не запускалась.")
    elif last_run.get("ok"):
        st.sidebar.success(f"Последний запуск успешен, код завершения: {last_run.get('returncode')}")
    else:
        st.sidebar.error(f"Ошибка запуска, код завершения: {last_run.get('returncode')}")
        with st.sidebar.expander("Текст ошибки"):
            st.code(last_run.get("stderr") or "Ошибок не передано")
    if st.session_state.get("last_stdout"):
        with st.sidebar.expander("Журнал последнего запуска"):
            st.code(st.session_state.last_stdout)


def render_diagnostics(load_result: dict[str, Any], timeline: list[dict[str, Any]], params: dict[str, Any]) -> None:
    diagnostics = collect_diagnostics(timeline)
    st.subheader("Каких данных не хватает")
    if diagnostics["missing"]:
        missing = [path_label(path) for path in diagnostics["missing"]]
        st.dataframe(pd.DataFrame({"Показатель": missing}), use_container_width=True, hide_index=True)
    else:
        st.success("Ожидаемые поля присутствуют.")
    st.subheader("Подозрительные расчётные значения")
    if diagnostics["negative_estimates"]:
        st.dataframe(pd.DataFrame({"Проверка": diagnostics["negative_estimates"]}), use_container_width=True, hide_index=True)
    else:
        st.write("Не обнаружены.")
    st.warning("Расчётные метрики: текущие потоки за последний час; палеты, сформированные, но не учтённые в завершённых машинах. Остатки по некоторым зонам оценочные, потому что файл результатов не содержит таких данных напрямую.")
    st.subheader("Параметры сценария")
    st.dataframe(params_dataframe(params), use_container_width=True, hide_index=True)
    st.subheader("Файл с результатами")
    last_minute = timeline[-1].get("time_minutes") if timeline else None
    st.write(f"Снимков: {len(timeline)}; последняя минута: {last_minute}")
    if len(timeline) != 1441 or timeline[0].get("time_minutes") != 0 or last_minute != 1440:
        st.info("Текущий файл не выглядит как полный расчёт 00:00–24:00 из 1441 снимка. Интерфейс продолжает работать по доступным данным.")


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
    st.caption(f"Показан момент {snapshot.get('time_str', MISSING)} ({format_value(snapshot.get('time_minutes'))} мин), снимок {selected_index} из {max_index}.")
    warning = timeline_data_warning(timeline)
    if warning:
        st.markdown(f"<div class='data-warning'><b>Нужен пересчёт результатов.</b> {warning}</div>", unsafe_allow_html=True)

    render_kpi_cards(snapshot, timeline, selected_index)
    st.subheader("Схема предприятия")
    render_plant_scheme(snapshot, timeline, selected_index)
    render_robot_layout(params)
    render_recommendations(load_result.get("recommendations", []))
    st.subheader("Короткий отчёт")
    render_useful_report(snapshot, timeline, selected_index)

    tabs = st.tabs(["Тренды", "Что проверить"])
    with tabs[0]:
        render_graphs(timeline, selected_index)
    with tabs[1]:
        st.caption("Здесь только прикладные проверки. Сырые таблицы спрятаны ниже, чтобы не забивать dashboard.")
        flow_rows = []
        for title, name in [
            ("Сканирование, товаров в час", "items_scanned"), ("Сортировка, товаров в час", "items_sorted"),
            ("Нестандартные товары в час", "nonsort_items"), ("Упаковка, КТЯ в час", "cases_packed"),
            ("Палетизация, палет в час", "pallets_formed"), ("Отгрузка, машин в час", "trucks_loaded"),
        ]:
            rate, window = delta_per_hour(timeline, selected_index, name)
            flow_rows.append({"Показатель": title, "Значение в час": rate, "Окно, минут": window})
        st.dataframe(pd.DataFrame(flow_rows), use_container_width=True, hide_index=True)
        pallets = numeric(metric(snapshot, "pallets_formed")[0])
        trucks = numeric(metric(snapshot, "trucks_loaded")[0])
        estimated = max(0, pallets - trucks * 16) if pallets is not None and trucks is not None else None
        st.metric("Палеты, которые ещё не уехали", format_value(estimated), "Оценка: сформировано минус машины * 16")
        st.info("Если цифры выглядят странно, сначала проверьте длительность сценария и правило комплектации машины: отгрузка ждёт case-палеты и nonsort-тележки.")
        with st.expander("Техническая диагностика"):
            render_diagnostics(load_result, timeline, params)
        with st.expander("Сырые данные выбранного момента"):
            st.dataframe(readable_snapshot_dataframe(snapshot), use_container_width=True, hide_index=True)
        with st.expander("Сырая таблица по времени"):
            st.dataframe(readable_dataframe(dataframe_until(timeline, selected_index)), use_container_width=True)


if __name__ == "__main__":
    main()
