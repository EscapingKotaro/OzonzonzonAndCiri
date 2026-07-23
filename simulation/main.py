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


def render_hourly_summary(env, zone1, zone2, zone3, zone4, hour_counters, hour_number):
    
    def _avg_util(robots):
        """Средняя утилизация по списку роботов."""
        if not robots:
            return 0.0
        return round(sum(r.get_utilization() for r in robots) / len(robots), 1)
    """Выводит красивую сводку по работе роботов за час"""
    print(f"\n{'='*70}")
    print(f"⏰ СВОДКА ЗА {hour_number:02d}:00 - {hour_number:02d}:59")
    print(f"{'='*70}")
    
    # === ЗОНА 1: Приёмка ===
    print(f"\n📥 ЗОНА 1: ПРИЁМКА ПАЛЕТ")
    print(f"   Палет получено за час: {hour_counters['z1_pallets_received']}")
    print(f"   КТЯ распаковано за час: {hour_counters['z1_cases_unpacked']}")
    
    # Считаем утилизацию роботов Зоны 1
    unwrap_count = len(zone1.unwrap_robots)
    depallet_count = len(zone1.depalletizing_robots)
    # Пропускная способность: 1 палета за 0.5 мин = 120 палет/час на робота
    unwrap_util = (hour_counters['z1_pallets_received'] / (unwrap_count * 120)) * 100
    # 1 палета за 1.0 мин = 60 палет/час на робота
    depallet_util = (hour_counters['z1_pallets_received'] / (depallet_count * 60)) * 100
    
    print(f"   🤖 Unwrap-роботы ({unwrap_count} шт): загрузка {unwrap_util:.1f}%")
    print(f"   🤖 Depallet-роботы ({depallet_count} шт): загрузка {depallet_util:.1f}%")
    
    # === ЗОНА 2: Распаковка и сканирование ===
    print(f"\n📦 ЗОНА 2: РАСПАКОВКА И СКАНИРОВАНИЕ")
    print(f"   КТЯ вскрыто за час: {hour_counters['z2_cases_opened']}")
    print(f"   Товаров отсканировано за час: {hour_counters['z2_items_scanned']}")
    print(f"   Nonsort товаров за час: {hour_counters['z2_nonsort']}")
    
    unpacker_count = len(zone2.unpackers)
    singulator_count = len(zone2.singulators)
    scanner_count = len(zone2.scanners)
    
    # Unpacker: 1 КТЯ за 5 сек = 720 КТЯ/час на робота
    unpacker_util = (hour_counters['z2_cases_opened'] / (unpacker_count * 720)) * 100
    # Singulator: 1 товар за 0.36 сек = 10000 товаров/час на робота
    singulator_util = (hour_counters['z2_items_scanned'] / (singulator_count * 10000)) * 100
    # Scanner: 1 товар за 0.5 сек = 7200 товаров/час на робота
    scanner_util = (hour_counters['z2_items_scanned'] / (scanner_count * 7200)) * 100
    
    print(f"   🤖 Unpacker-роботы ({unpacker_count} шт): загрузка {unpacker_util:.1f}%")
    print(f"   🤖 Singulator-роботы ({singulator_count} шт): загрузка {singulator_util:.1f}%")
    print(f"   🤖 DWS-сканеры ({scanner_count} шт): загрузка {scanner_util:.1f}%")
    
    # === ЗОНА 3: Сортировка ===
    print(f"\n🔀 ЗОНА 3: СОРТИРОВКА")
    print(f"   Товаров отсортировано за час: {hour_counters['z3_items_sorted']}")
    print(f"   КТЯ заполнено за час: {hour_counters['z3_cases_filled']}")
    
    sorter_count = zone3.sorters_count
    # 1 сортировщик: 10000 товаров/час
    sorter_util = (hour_counters['z3_items_sorted'] / (sorter_count * 10000)) * 100
    print(f"   🤖 Сортировщики ({sorter_count} шт): загрузка {sorter_util:.1f}%")
    
    # === ЗОНА 4: Упаковка и отгрузка ===
    print(f"\n📤 ЗОНА 4: УПАКОВКА И ОТГРУЗКА")
    print(f"   КТЯ заклеено за час: {hour_counters['z4_cases_sealed']}")
    print(f"   Палет сформировано за час: {hour_counters['z4_pallets_formed']}")
    print(f"   Фур загружено за час: {hour_counters['z4_trucks_loaded']}")
    _m = zone4.metrics
    print(f"   📦 Палет моно (топ-напр., накоп.): {_m['pallets_mono']}")
    print(f"   📦 Палет mixed (хвост, накоп.): {_m['pallets_mixed']}  |  ср. направлений на mixed: {round(_m['total_dirs_on_mixed']/max(1,_m['pallets_mixed']),1)}")
    tamping_count = len(zone4.tamping_robots)
    sealing_count = len(zone4.sealing_robots)
    palletizer_count = len(zone4.palletizing_robots)
    dock_count = len(zone4.docks)
    
    # Tamping: 1 КТЯ за 5 сек = 720 КТЯ/час
    tamping_util = (hour_counters['z4_cases_sealed'] / (tamping_count * 720)) * 100
    # Sealing: 1 КТЯ за 3 сек = 1200 КТЯ/час
    sealing_util = (hour_counters['z4_cases_sealed'] / (sealing_count * 1200)) * 100
    # Palletizer: 1 палета за 10 сек = 360 палет/час
    palletizer_util = (hour_counters['z4_pallets_formed'] / (palletizer_count * 360)) * 100
    # Dock: 1 фура за 2 часа = 0.5 фуры/час
    dock_util = (hour_counters['z4_trucks_loaded'] / (dock_count * 0.5)) * 100
    
    print(f"   🤖 Тамповочные станции ({tamping_count} шт): загрузка {tamping_util:.1f}%")
    print(f"   🤖 Заклеечные станции ({sealing_count} шт): загрузка {sealing_util:.1f}%")
    print(f"   🤖 Палетайзеры ({palletizer_count} шт): загрузка {palletizer_util:.1f}%")
    print(f"   🚛 Ворота отгрузки ({dock_count} шт): загрузка {dock_util:.1f}%")
    
    print(f"   🤖 Unwrap-роботы ({len(zone1.unwrap_robots)} шт): загрузка {_avg_util(zone1.unwrap_robots)}%")
    print(f"   🤖 Depallet-роботы ({len(zone1.depalletizing_robots)} шт): загрузка {_avg_util(zone1.depalletizing_robots)}%")

    print(f"   🤖 Unpacker-роботы ({len(zone2.unpackers)} шт): загрузка {_avg_util(zone2.unpackers)}%")
    print(f"   🤖 Singulator-роботы ({len(zone2.singulators)} шт): загрузка {_avg_util(zone2.singulators)}%")
    print(f"   🤖 DWS-сканеры ({len(zone2.scanners)} шт): загрузка {_avg_util(zone2.scanners)}%")

    print(f"   🤖 Сортировщики ({zone3.sorters_count} шт): загрузка {_avg_util(zone3.sorting_robots)}%")

    print(f"   🤖 Тамповочные станции ({len(zone4.tamping_robots)} шт): загрузка {_avg_util(zone4.tamping_robots)}%")
    print(f"   🤖 Заклеечные станции ({len(zone4.sealing_robots)} шт): загрузка {_avg_util(zone4.sealing_robots)}%")
    print(f"   🤖 Палетайзеры ({len(zone4.palletizing_robots)} шт): загрузка {_avg_util(zone4.palletizing_robots)}%")

    # === ОБЩИЕ МЕТРИКИ ===
    print(f"\n📊 ОБЩИЕ МЕТРИКИ СИСТЕМЫ")
    print(f"   Буфер З4 (палет): {zone4.metrics['pallets_in_buffer']}")
    print(f"   Всего фур загружено: {zone4.metrics['trucks_loaded']}")
    print(f"{'='*70}\n")


def run_simulation():
    print("🚀 Запуск симуляции сортировочного центра...")

    params = load_scenario_params()
    duration_minutes = max(1, int(params.get("duration_minutes", 24 * 60)))
    apply_processing_time_multiplier(params.get("processing_time_multiplier", 1.0))

    env = simpy.Environment()
    shared_empty_pallet_store = simpy.Store(env, capacity=1000)

    # ← НОВОЕ: общий event-log для визуализатора
    EVENT_LOG_ENABLED = False   # True ТОЛЬКО для короткого демо визуализатору
    event_log = [] if EVENT_LOG_ENABLED else None

    # Хранилища (без изменений)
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

    # Зоны — передаём event_log
    zone1 = Zone1Inbound(env, shared_empty_pallet_store,
                         event_log=event_log,
                         inflow_multiplier=params["inflow_multiplier"],
                         nonsort_percent=params["nonsort_percent"])
    zone1.case_output = case_from_zone1
    zone1.run()

    zone2 = Zone2Infid(
        env,
        case_input=case_from_zone1,
        empty_case_output=empty_cases_from_zone2,
        item_output=items_to_zone3,
        nonsort_output=nonsort_to_zone4,
        event_log=event_log,
        nonsort_percent=params["nonsort_percent"],
    )
    zone2.run()

    tara_system = TaraManagementSystem(
        env,
        empty_cases_from_zone2=empty_cases_from_zone2,
        cases_to_zone3=cases_to_zone3,
        scrap_sink=scrap_sink,
    )
    tara_system.run()

    zone3 = Zone3Sorting(
        env,
        item_input=items_to_zone3,
        empty_case_input=cases_to_zone3,
        filled_case_output=filled_cases_to_zone4,
        event_log=event_log,
        sorters_count=params["sorters_count"],
    )
    zone3.run()

    zone4 = Zone4Outbound(
        env,
        filled_case_input=filled_cases_to_zone4,
        nonsort_input=nonsort_to_zone4,
        pallet_output=pallets_output,
        shared_empty_pallet_store=shared_empty_pallet_store,
        event_log=event_log,
        docks_available=params["docks_available"],
    )
    zone4.run()
    
    metrics_timeline = []
    
    # Счётчики за текущий час
    hour_counters = {
        'z1_pallets_received': 0,
        'z1_cases_unpacked': 0,
        'z2_cases_opened': 0,
        'z2_items_scanned': 0,
        'z2_nonsort': 0,
        'z3_items_sorted': 0,
        'z3_cases_filled': 0,
        'z4_cases_sealed': 0,
        'z4_pallets_formed': 0,
        'z4_trucks_loaded': 0,
    }
    
    # Сохранённые значения для расчёта дельты
    last_hour_values = {
        'z1_pallets_received': 0,
        'z1_cases_unpacked': 0,
        'z2_cases_opened': 0,
        'z2_items_scanned': 0,
        'z2_nonsort': 0,
        'z3_items_sorted': 0,
        'z3_cases_filled': 0,
        'z4_cases_sealed': 0,
        'z4_pallets_formed': 0,
        'z4_trucks_loaded': 0,
    }

    output_dir = "data"
    os.makedirs(output_dir, exist_ok=True)

    # Сэмплируем event_log (каждое 50-е событие), чтобы файл не был гигантским
    SAMPLE_RATE = 50
    if EVENT_LOG_ENABLED and event_log is not None:
        sampled = event_log[::50]
        with open(os.path.join(output_dir, "event_log.json"), "w", encoding="utf-8") as f:
            json.dump(sampled, f, ensure_ascii=False)
        print(f"💾 Event-log: {len(sampled)} событий")
    
    current_hour = 0

    def _current_total(key):
        """Возвращает текущее накопительное значение метрики по ключу."""
        mapping = {
            'z1_pallets_received': lambda: zone1.metrics['pallets_received'],
            'z1_cases_unpacked':   lambda: zone1.metrics['cases_unpacked'],
            'z2_cases_opened':     lambda: zone2.metrics['cases_opened'],
            'z2_items_scanned':    lambda: zone2.metrics['items_scanned'],
            'z2_nonsort':          lambda: zone2.metrics['nonsort_items'],
            'z3_items_sorted':     lambda: zone3.metrics['items_sorted'],
            'z3_cases_filled':     lambda: zone3.metrics['cases_filled'],
            'z4_cases_sealed':     lambda: zone4.metrics['cases_sealed'],
            'z4_pallets_formed':   lambda: zone4.metrics['pallets_formed'],
            'z4_trucks_loaded':    lambda: zone4.metrics['trucks_loaded'],
        }
        return mapping[key]()

    def build_snapshot():
        """Фиксирует независимую копию метрик на текущий момент симуляции."""
        return {
            "time_minutes": int(env.now),
            "time_str": f"{int(env.now // 60):02d}:{int(env.now % 60):02d}",
            "zone1": dict(zone1.get_metrics()),
            "zone2": dict(zone2.get_metrics()),
            "zone3": dict(zone3.get_metrics()),
            "zone4": dict(zone4.get_metrics()),
            "tara_system": dict(tara_system.get_metrics()),
            "bottlenecks": {
                "zone4_buffer_utilization_pct": round(
                    min((zone4.metrics["pallets_in_buffer"] / config.OUTBOUND_BUFFER_CAPACITY) * 100, 100.0), 1
                ),
                "sorter_avg_utilization_pct": round(
                    min((zone3.metrics["items_sorted"] / max(1, env.now)) / (10000 / 60) * 100, 100.0), 1
                ),
                "zone1_pallet_buffer_pct": round(
                    (zone1.metrics["pallets_in_buffer"] / config.PALLET_BUFFER_CAPACITY) * 100, 1
                ),
            },
        }
    
    def collect_metrics(env):
        nonlocal current_hour
        while True:
            yield env.timeout(1)

            new_hour = int(env.now // 60)

            # ── Смена часа: выводим сводку и сбрасываем ──
            if new_hour > current_hour:
                render_hourly_summary(env, zone1, zone2, zone3, zone4,
                                    hour_counters, current_hour)
                for key in hour_counters:
                    hour_counters[key] = 0
                # ← СНАЧАЛА обновляем last_hour_values, ПОТОМ current_hour
                for key in last_hour_values:
                    last_hour_values[key] = _current_total(key)
                current_hour = new_hour

            # ── Считаем дельту за текущий час ──
            hour_counters['z1_pallets_received'] = zone1.metrics['pallets_received'] - last_hour_values['z1_pallets_received']
            hour_counters['z1_cases_unpacked']   = zone1.metrics['cases_unpacked']   - last_hour_values['z1_cases_unpacked']
            hour_counters['z2_cases_opened']     = zone2.metrics['cases_opened']     - last_hour_values['z2_cases_opened']
            hour_counters['z2_items_scanned']    = zone2.metrics['items_scanned']    - last_hour_values['z2_items_scanned']
            hour_counters['z2_nonsort']          = zone2.metrics['nonsort_items']    - last_hour_values['z2_nonsort']
            hour_counters['z3_items_sorted']     = zone3.metrics['items_sorted']     - last_hour_values['z3_items_sorted']
            hour_counters['z3_cases_filled']     = zone3.metrics['cases_filled']     - last_hour_values['z3_cases_filled']
            hour_counters['z4_cases_sealed']     = zone4.metrics['cases_sealed']     - last_hour_values['z4_cases_sealed']
            hour_counters['z4_pallets_formed']   = zone4.metrics['pallets_formed']   - last_hour_values['z4_pallets_formed']
            hour_counters['z4_trucks_loaded']    = zone4.metrics['trucks_loaded']    - last_hour_values['z4_trucks_loaded']

            # ── Снэпшот ──
            snapshot = build_snapshot()
            metrics_timeline.append(snapshot)

            if int(env.now) % 60 == 0:
                print(
                    f"⏱️ {snapshot['time_str']} | Сортировка: {zone3.metrics['items_sorted']} "
                    f"| Фуры: {zone4.metrics['trucks_loaded']} "
                    f"| Буфер З4: {snapshot['bottlenecks']['zone4_buffer_utilization_pct']:.1f}%"
                )

            if env.now >= duration_minutes:
                render_hourly_summary(env, zone1, zone2, zone3, zone4,
                                    hour_counters, current_hour)
                break
    
    env.process(collect_metrics(env))
    env.run(until=duration_minutes)

    if not metrics_timeline or metrics_timeline[-1].get("time_minutes") != int(env.now):
        metrics_timeline.append(build_snapshot())
    
    print(f"\n✅ Симуляция завершена.")
    print(f"📊 Итоговые метрики:")
    print(f"   Зона 1: Палет получено: {zone1.metrics['pallets_received']}, КТЯ распаковано: {zone1.metrics['cases_unpacked']}")
    print(f"   Зона 2: КТЯ вскрыто: {zone2.metrics['cases_opened']}, Товаров отсканировано: {zone2.metrics['items_scanned']}, Nonsort: {zone2.metrics['nonsort_items']}")
    print(f"   Зона 3: Товаров отсортировано: {zone3.metrics['items_sorted']}, КТЯ заполнено: {zone3.metrics['cases_filled']}")
    print(f"   Зона 4: КТЯ заклеено: {zone4.metrics['cases_sealed']}, Палет сформировано: {zone4.metrics['pallets_formed']}, Фур загружено: {zone4.metrics['trucks_loaded']}")
    print(f"   Система тары: Возврат 80%: {tara_system.metrics['cases_returned_80']}, Утиль 20%: {tara_system.metrics['cases_scrapped_20']}, Новых КТЯ: {tara_system.metrics['new_cases_created']}")
    print("\n🔍 ДАМП БУФЕРОВ (конец прогона):")
    def _len_of(obj, attr):
        s = getattr(obj, attr, None)
        if s is None:
            return f"{attr}=<отсутствует>"
        try:
            return f"{attr}={len(s.items)}"
        except Exception:
            return f"{attr}=<не store>"
    def _sum_of(obj, attr):
        d = getattr(obj, attr, None)
        if d is None:
            return f"{attr}=<отсутствует>"
        try:
            tot = sum(len(v.items) for v in d.values())
            ne = sum(1 for v in d.values() if len(v.items) > 0)
            return f"{attr}={tot} (непустых {ne}/{len(d)})"
        except Exception:
            return f"{attr}=<не dict store>"

    print("  ", _len_of(zone1, "pallet_buffer"))
    print("  ", _len_of(zone1, "case_output"), "| main.case_from_zone1=", len(case_from_zone1.items))
    print("  ", _len_of(zone3, "direction_buffers") if hasattr(zone3,'direction_buffers') else "  direction_buffers=<нет>")
    try:
        _db = sum(len(v.items) for v in zone3.direction_buffers.values())
        print("   zone3.direction_buffers total =", _db)
    except Exception as e:
        print("   zone3.direction_buffers err", e)
    print("   main.filled_cases_to_zone4 =", len(filled_cases_to_zone4.items))
    print("  ", _len_of(zone4, "sealed_cases_buffer"))
    print("  ", _sum_of(zone4, "top_buffers"))
    print("  ", _len_of(zone4, "tail_buffer"))
    print("  ", _len_of(zone4, "cases_pallets_buffer"))
    print("  ", _len_of(zone4, "damaged_cases"))
    print("   main.shared_empty_pallet_store =", len(shared_empty_pallet_store.items))
    print("   main.cases_to_zone3 (пуст.КТЯ) =", len(cases_to_zone3.items))
    print("🔍 КОНЕЦ ДАМПА\n")
    output_dir = "data"
    os.makedirs(output_dir, exist_ok=True)
    
    recommendations = build_recommendations(metrics_timeline, params)

    # Собираем финальный словарь с параметрами сценария, таймлайном и рекомендациями
    final_output = {
        "scenario_params": params, # <-- Те самые What-If параметры, которые прочитал main.py
        "timeline": metrics_timeline, # <-- Массив слепков с метриками и bottlenecks
        "recommendations": recommendations
    }
    
    with open(os.path.join(output_dir, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(final_output, f, indent=2, ensure_ascii=False)
    
    print(f"💾 Данные сохранены в {output_dir}/timeline.json")
    print("\n🧭 Рекомендации:")
    for item in recommendations:
        print(f"- {item['title']}: {item['reason']} Рекомендация: {item['recommendation']}")


if __name__ == "__main__":
    run_simulation()
