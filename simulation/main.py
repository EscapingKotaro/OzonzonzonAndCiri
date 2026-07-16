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


BASE_TIMINGS = {
    "PALLET_UNWRAP_TIME": config.PALLET_UNWRAP_TIME,
    "PALLET_DEPALLETIZE_TIME": config.PALLET_DEPALLETIZE_TIME,
    "CASE_UNPACK_TIME": config.CASE_UNPACK_TIME,
    "DWS_SCAN_TIME": config.DWS_SCAN_TIME,
    "TAMPING_TIME": config.TAMPING_TIME,
    "SEALING_TIME": config.SEALING_TIME,
    "PALLETIZING_TIME": config.PALLETIZING_TIME,
    "TRUCK_LOADING_TIME": config.TRUCK_LOADING_TIME,
    "CASE_ERECTOR_TIME": config.CASE_ERECTOR_TIME,
    "ITEMS_PER_INFID_PER_HOUR": config.ITEMS_PER_INFID_PER_HOUR,
    "SORTER_CAPACITY_PER_HOUR": config.SORTER_CAPACITY_PER_HOUR,
}

def load_scenario_params():
    """Читает параметры из файла, созданного Streamlit. Если нет - берет дефолтные."""
    params_path = "data/params.json"
    default_params = {
        "inflow_multiplier": 1.0,
        "sorters_count": 10,
        "nonsort_percent": 0.05,
        "docks_available": 24,
        "scenario_name": "Базовый сценарий (Default)",
        "duration_minutes": 24 * 60,
        "processing_time_multiplier": 1.0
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


def apply_processing_time_multiplier(multiplier):
    multiplier = max(0.1, float(multiplier))
    for name in [
        "PALLET_UNWRAP_TIME", "PALLET_DEPALLETIZE_TIME", "CASE_UNPACK_TIME",
        "DWS_SCAN_TIME", "TAMPING_TIME", "SEALING_TIME", "PALLETIZING_TIME",
        "TRUCK_LOADING_TIME", "CASE_ERECTOR_TIME"
    ]:
        setattr(config, name, BASE_TIMINGS[name] * multiplier)
    config.ITEMS_PER_INFID_PER_HOUR = BASE_TIMINGS["ITEMS_PER_INFID_PER_HOUR"] / multiplier
    config.SORTER_CAPACITY_PER_HOUR = BASE_TIMINGS["SORTER_CAPACITY_PER_HOUR"] / multiplier


def build_recommendations(timeline, params):
    if not timeline:
        return [{
            "level": "warning",
            "title": "Нет данных для анализа",
            "reason": "Симуляция не записала ни одного снимка в файл результатов.",
            "recommendation": "Проверьте, что длительность расчёта больше 0 и процессы модели стартуют без ошибок."
        }]

    final = timeline[-1]
    zone1 = final.get("zone1", {})
    zone2 = final.get("zone2", {})
    zone3 = final.get("zone3", {})
    zone4 = final.get("zone4", {})
    tara = final.get("tara_system", {})
    bottlenecks = final.get("bottlenecks", {})
    duration_hours = max(1 / 60, float(params.get("duration_minutes", 24 * 60)) / 60)

    pallets_received = zone1.get("pallets_received", 0)
    pallets_processed = zone1.get("pallets_processed", 0)
    pallet_buffer = zone1.get("pallets_in_buffer", 0)
    items_scanned = zone2.get("items_scanned", 0)
    nonsort_items = zone2.get("nonsort_items", 0)
    items_sorted = zone3.get("items_sorted", 0)
    pallets_formed = zone4.get("pallets_formed", 0)
    trucks_loaded = zone4.get("trucks_loaded", 0)
    outbound_buffer = zone4.get("pallets_in_buffer", 0)
    scrapped_cases = tara.get("cases_scrapped_20", 0)
    returned_cases = tara.get("cases_returned_80", 0)
    recommendations = []

    if pallet_buffer > 0:
        recommendations.append({
            "level": "warning",
            "title": "Приёмка не успевает разбирать палеты",
            "reason": f"Получено {pallets_received} палет, обработано {pallets_processed}, в буфере осталось {pallet_buffer}.",
            "recommendation": "Увеличьте мощности распалечивания/снятия пленки или снизьте входящий поток для проверки устойчивого режима."
        })

    scan_to_sort_gap = items_scanned - items_sorted - nonsort_items
    if scan_to_sort_gap > max(1000, items_scanned * 0.05):
        recommendations.append({
            "level": "warning",
            "title": "После сканирования копится очередь на сортировку",
            "reason": f"Просканировано {items_scanned} товаров, отсортировано {items_sorted}, nonsort {nonsort_items}; расчётный разрыв {scan_to_sort_gap}.",
            "recommendation": "Добавьте исправные сортировщики или уменьшите входной поток. Если сортировщиков уже много, смотрите заполнение КТЯ и возврат пустой тары."
        })

    sorter_util = bottlenecks.get("sorter_avg_utilization_pct", 0)
    if sorter_util >= 90:
        recommendations.append({
            "level": "critical",
            "title": "Сортировка работает на пределе",
            "reason": f"Средняя утилизация сортировщиков около {sorter_util}%.",
            "recommendation": "Увеличьте количество исправных обработчиков сортировки или перераспределите поток по направлениям, иначе небольшой рост входа создаст очередь."
        })

    if pallets_formed > 0 and trucks_loaded == 0:
        recommendations.append({
            "level": "warning",
            "title": "Палеты сформированы, но машины не уехали",
            "reason": f"Сформировано {pallets_formed} палет за {duration_hours:.1f} ч, загружено машин: 0. В модели машина ждёт 16 палет КТЯ и 16 тележек нестандартных товаров, погрузка длится 2 часа.",
            "recommendation": "Для проверки отгрузки запустите более длинный сценарий, увеличьте количество ворот или пересмотрите правило комплектации машины."
        })

    if outbound_buffer >= 100 or bottlenecks.get("zone4_buffer_utilization_pct", 0) >= 70:
        recommendations.append({
            "level": "warning",
            "title": "Зона отгрузки начинает забиваться",
            "reason": f"В outbound-буфере {outbound_buffer} палет, сформировано {pallets_formed}, машин загружено {trucks_loaded}.",
            "recommendation": "Увеличьте число ворот, сократите время погрузки или проверьте баланс между палетизацией и комплектацией машин."
        })

    nonsort_share = nonsort_items / items_scanned if items_scanned else 0
    if nonsort_share >= 0.08:
        recommendations.append({
            "level": "warning",
            "title": "Высокая доля nonsort",
            "reason": f"Nonsort составил {nonsort_share:.1%} от просканированных товаров.",
            "recommendation": "Проверьте долю нестандартных товаров и отдельную мощность обработки тележек, потому что нестандартные товары влияют на комплектацию машин."
        })

    scrap_share = scrapped_cases / (scrapped_cases + returned_cases) if scrapped_cases + returned_cases else 0
    if scrap_share >= 0.25:
        recommendations.append({
            "level": "warning",
            "title": "Слишком много КТЯ уходит в брак",
            "reason": f"Списано {scrapped_cases} КТЯ из {scrapped_cases + returned_cases} проверенных.",
            "recommendation": "Уменьшите повреждаемость тары или увеличьте мощность Case Erector, чтобы сортировка не ждала пустые КТЯ."
        })

    if not recommendations:
        recommendations.append({
            "level": "ok",
            "title": "Критичных проблем не видно",
            "reason": "По финальному снимку нет явных очередей или перегрузок по текущим метрикам модели.",
            "recommendation": "Для более точной картины запускайте сценарий на 24 часа и добавьте в файл результатов детальные остатки по зонам."
        })

    return recommendations

def run_simulation():
    print("🚀 Запуск симуляции сортировочного центра...")
    
    # 1. Получаем параметры сценария
    params = load_scenario_params()
    duration_minutes = max(1, int(params.get("duration_minutes", 24 * 60)))
    apply_processing_time_multiplier(params.get("processing_time_multiplier", 1.0))
    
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
            
            if env.now >= duration_minutes:
                break
    
    env.process(collect_metrics(env))
    
    # ЗАПУСК СИМУЛЯЦИИ
    env.run(until=duration_minutes)
    
    print(f"\n✅ Симуляция завершена.")
    
    # ==========================================
    # ЗДЕСЬ ФОРМИРУЕТСЯ НОВАЯ СТРУКТУРА JSON
    # ==========================================
    output_dir = "data"
    os.makedirs(output_dir, exist_ok=True)
    
    recommendations = build_recommendations(metrics_timeline, params)

    # Собираем финальный словарь с параметрами сценария, таймлайном и рекомендациями
    final_output = {
        "scenario_params": params, # <-- Те самые What-If параметры, которые прочитал main.py
        "timeline": metrics_timeline, # <-- Массив слепков с метриками и bottlenecks
        "recommendations": recommendations
    }
    
    # Записываем в файл
    with open(os.path.join(output_dir, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(final_output, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Данные сохранены в {output_dir}/timeline.json")
    print("\n🧭 Рекомендации:")
    for item in recommendations:
        print(f"- {item['title']}: {item['reason']} Рекомендация: {item['recommendation']}")

if __name__ == "__main__":
    run_simulation()
