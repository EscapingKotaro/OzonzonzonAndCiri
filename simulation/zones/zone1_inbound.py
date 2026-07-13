import simpy
import random
from core.entities import Pallet, Case
from core import config

class Zone1Inbound:
    def __init__(self, env, shared_empty_pallet_store, inflow_multiplier=1.0, nonsort_percent=0.05):
        self.env = env
        self.pallet_buffer = simpy.Store(env, capacity=config.PALLET_BUFFER_CAPACITY)
        self.shared_empty_pallet_store = shared_empty_pallet_store
        self.case_output = simpy.Store(env)
        self.nonsort_percent = nonsort_percent
        self.inflow_multiplier=inflow_multiplier
        
        # Увеличиваем до 20 станций (расчет: 185 палет/час / 9.2 палет/час на станцию)
        self.unwrap_station = simpy.Resource(env, capacity=20)
        self.depalletizer = simpy.Resource(env, capacity=20)
        
        # Метрики
        self.metrics = {
            "pallets_received": 0,
            "pallets_processed": 0,
            "cases_unpacked": 0,
            "pallets_in_buffer": 0
        }
    
    def run(self):
        """Запускает все процессы Зоны 1"""
        self.env.process(self.pallet_arrival_process())
        # Запускаем 20 параллельных процессов обработки
        for i in range(20):
            self.env.process(self.pallet_processing_process(i))
    
    def pallet_arrival_process(self):
        """Генерация прибывающих палет (185 шт/час)"""
        pallet_id = 0
        interval_minutes = 60 / config.PALLETS_PER_HOUR
        interval_minutes *= (1.0 / self.inflow_multiplier)
        while True:
            pallet = Pallet(self.env, pallet_id)
            cases = [Case(self.env, f"{pallet_id}_{i}", pallet_id, nonsort_percent=self.nonsort_percent) 
                     for i in range(config.CASES_PER_PALLET)]
            pallet.add_cases(cases)
            
            yield self.pallet_buffer.put(pallet)
            self.metrics["pallets_received"] += 1
            self.metrics["pallets_in_buffer"] = len(self.pallet_buffer.items)
            
            yield self.env.timeout(interval_minutes)
            pallet_id += 1
    
    def pallet_processing_process(self, station_id):
        """Обработка палет (20 параллельных станций)"""
        while True:
            pallet = yield self.pallet_buffer.get()
            self.metrics["pallets_in_buffer"] = len(self.pallet_buffer.items)
            
            # 1. Снятие стрейч-пленки
            with self.unwrap_station.request() as req:
                yield req
                yield self.env.timeout(config.PALLET_UNWRAP_TIME)
                pallet.unwrap()
            
            # 2. Роспуск палеты на КТЯ
            with self.depalletizer.request() as req:
                yield req
                yield self.env.timeout(config.PALLET_DEPALLETIZE_TIME)
                
                # НЕБЛОКИРУЮЩАЯ передача КТЯ на конвейер
                for case in pallet.cases:
                    # Запускаем отдельный процесс для транспортировки каждого КТЯ
                    self.env.process(self.transport_case(case))
            
            # 3. Пустая палета уходит на склад (сразу, не ждем КТЯ)
            yield self.shared_empty_pallet_store.put(pallet)
            self.metrics["pallets_processed"] += 1
    
    def transport_case(self, case):
        """Транспортировка КТЯ по конвейеру (параллельный процесс)"""
        transport_time = config.CONVEYOR_LENGTH_ZONE1_M / config.CONVEYOR_SPEED_M_PER_SEC / 60
        yield self.env.timeout(transport_time)
        yield self.case_output.put(case)
        self.metrics["cases_unpacked"] += 1
    
    def get_metrics(self):
        return {
            "pallets_received": self.metrics["pallets_received"],
            "pallets_processed": self.metrics["pallets_processed"],
            "pallets_in_buffer": self.metrics["pallets_in_buffer"],
            "cases_unpacked": self.metrics["cases_unpacked"]
        }