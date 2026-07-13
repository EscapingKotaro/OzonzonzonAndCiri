import simpy
import json
import os
from core.entities import Case, Pallet
from zones.zone1_inbound import Zone1Inbound
from zones.zone2_infid import Zone2Infid
from zones.zone3_sorting import Zone3Sorting
from zones.zone4_outbound import Zone4Outbound
from return_flows.tara_loop import TaraManagementSystem
from core import config

def load_scenario_params():
    """Читает параметры из файла, созданного Streamlit. Если нет - берет дефолтные."""
    params_path = "data/params.json"
    default_params = {
        "inflow_multiplier": 1.0,
        "sorters_count": 10,
        "nonsort_percent": 0.05,
        "docks_available": 24,
        "scenario_name": "Базовый сценарий (Default)"
    }
    
    if os.path.exists(params_path):
        try:
            with open(params_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                # Обновляем дефолтные значения переданными
                default_params.update(loaded)
                print(f"✅ Загружен сценарий: {default_params['scenario_name']}")
        except Exception as e:
            print(f"⚠️ Ошибка чтения params.json, используем дефолт: {e}")
            
    return default_params

def run_simulation():
    print("🚀 Запуск симуляции сортировочного центра...")
    
    # 1. Получаем параметры сценария
    params = load_scenario_params()
    
    env = simpy.Environment()
    shared_empty_pallet_store = simpy.Store(env, capacity=1000)
    
    # Хранилища
    case_from_zone1 = simpy.Store(env)
    empty_cases_from_zone2 = simpy.Store(env)
    cases_to_zone3 = simpy.Store(env)
    items_to_zone3 = simpy.Store(env)
    nonsort_to_zone4 = simpy.Store(env)
    filled_cases_to_zone4 = simpy.Store(env)
    pallets_output = simpy.Store(env)
    scrap_sink = simpy.Store(env)
    
    # Начальный буфер КТЯ
    INITIAL_EMPTY_CASES = 3500
    for i in range(INITIAL_EMPTY_CASES):
        initial_case = Case(env, f"initial_{i}", pallet_id=None, items_count=0)
        cases_to_zone3.put(initial_case)
    
    print(f"📦 Начальный буфер пустых КТЯ: {INITIAL_EMPTY_CASES} шт")
    
    # 2. Инициализируем зоны, передавая им параметры из сценария!
    zone1 = Zone1Inbound(env, shared_empty_pallet_store, inflow_multiplier=params["inflow_multiplier"])
    zone1.case_output = case_from_zone1
    zone1.run()
    
    zone2 = Zone2Infid(
        env,
        case_input=case_from_zone1,
        empty_case_output=empty_cases_from_zone2,
        item_output=items_to_zone3,
        nonsort_output=nonsort_to_zone4,
        nonsort_percent=params["nonsort_percent"] # ← Передаем процент брака
    )
    zone2.run()
    
    tara_system = TaraManagementSystem(
        env,
        empty_cases_from_zone2=empty_cases_from_zone2,
        cases_to_zone3=cases_to_zone3,
        scrap_sink=scrap_sink
    )
    tara_system.run()
    
    zone3 = Zone3Sorting(
        env,
        item_input=items_to_zone3,
        empty_case_input=cases_to_zone3,
        filled_case_output=filled_cases_to_zone4,
        sorters_count=params["sorters_count"] # ← Передаем кол-во сортировщиков
    )
    zone3.run()
    
    zone4 = Zone4Outbound(
        env,
        filled_case_input=filled_cases_to_zone4,
        nonsort_input=nonsort_to_zone4,
        pallet_output=pallets_output,
        shared_empty_pallet_store=shared_empty_pallet_store,
        docks_available=params["docks_available"] # ← Передаем кол-во ворот
    )
    zone4.run()
    
    metrics_timeline = []
    
    def collect_metrics(env):
        while True:
            yield env.timeout(1) # Снимаем слепок каждую минуту
            
            # 1. Считаем утилизацию буферов для выявления узких мест (Bottlenecks)
            # Емкость буфера отгрузки = 500 (из config.OUTBOUND_BUFFER_CAPACITY)
            zone4_buffer_util = (zone4.metrics["pallets_in_buffer"] / 500.0) * 100
            
            # Утилизация сортировщиков (упрощенно: если отсортировано > 9000 в час на сортировщик, он перегружен)
            # Для точности можно добавить счетчик запросов к ресурсу в Zone3, но пока возьмем отношение к плану
            sorter_util = (zone3.metrics["items_sorted"] / max(1, env.now)) / (10000 / 60) * 100
            
            snapshot = {
                "time_minutes": int(env.now),
                "time_str": f"{int(env.now // 60):02d}:{int(env.now % 60):02d}",
                "zone1": zone1.get_metrics(),
                "zone2": zone2.get_metrics(),
                "zone3": zone3.get_metrics(),
                "zone4": zone4.get_metrics(),
                "tara_system": tara_system.get_metrics(),
                # НОВАЯ СЕКЦИЯ: Данные для аналитики узких мест
                "bottlenecks": {
                    "zone4_buffer_utilization_pct": round(min(zone4_buffer_util, 100.0), 1),
                    "sorter_avg_utilization_pct": round(min(sorter_util, 100.0), 1),
                    "zone1_pallet_buffer_pct": round((zone1.metrics["pallets_in_buffer"] / config.PALLET_BUFFER_CAPACITY) * 100, 1)
                }
            }
            metrics_timeline.append(snapshot)
            
            if int(env.now) % 60 == 0:
                print(f"⏱️ {snapshot['time_str']} | Сортировка: {zone3.metrics['items_sorted']} | Фуры: {zone4.metrics['trucks_loaded']} | Буфер З4: {zone4_buffer_util:.1f}%")
            
            if env.now >= 24 * 60:
                break
    
    env.process(collect_metrics(env))
    
    # ЗАПУСК СИМУЛЯЦИИ
    env.run(until=24 * 60)
    
    print(f"\n✅ Симуляция завершена.")
    
    # ==========================================
    # ЗДЕСЬ ФОРМИРУЕТСЯ НОВАЯ СТРУКТУРА JSON
    # ==========================================
    output_dir = "data"
    os.makedirs(output_dir, exist_ok=True)
    
    # Собираем финальный словарь с параметрами сценария и таймлайном
    final_output = {
        "scenario_params": params, # <-- Те самые What-If параметры, которые прочитал main.py
        "timeline": metrics_timeline # <-- Массив слепков с метриками и bottlenecks
    }
    
    # Записываем в файл
    with open(os.path.join(output_dir, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(final_output, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Данные сохранены в {output_dir}/timeline.json")

if __name__ == "__main__":
    run_simulation()