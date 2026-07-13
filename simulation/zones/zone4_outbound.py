import simpy
import random
from core.entities import Pallet
from core import config

class Zone4Outbound:
    """Зона 4: Упаковка, палетизация и отгрузка"""
    
    def __init__(self, env, filled_case_input, nonsort_input, pallet_output, shared_empty_pallet_store,docks_available=24):
        self.env = env
        self.filled_case_input = filled_case_input
        self.nonsort_input = nonsort_input
        self.pallet_output = pallet_output
        self.docks_available = docks_available
        
        # Ресурсы
        self.tamping_stations = simpy.Resource(env, capacity=10)
        self.sealing_stations = simpy.Resource(env, capacity=10)
        self.palletizers = simpy.Resource(env, capacity=5)
        
        # Буфер отгрузки
        self.outbound_buffer = simpy.Store(env, capacity=config.OUTBOUND_BUFFER_CAPACITY)
        
        # Ворота отгрузки
        self.docks = [simpy.Resource(env, capacity=1) for _ in range(self.docks_available)]
        
        # ОБЩИЙ склад палет
        self.shared_empty_pallet_store = shared_empty_pallet_store
        
        # Начальный запас палет (загружаем при старте, если склад пуст)
        for i in range(config.INITIAL_EMPTY_PALLETS):
            initial_pallet = Pallet(self.env, f"initial_pallet_{i}")
            self.shared_empty_pallet_store.put(initial_pallet)
            
        # Процесс "докупки" палет, если склад пустеет
        self.env.process(self.purchase_pallets_process())

        # Ролл-кейджи для Nonsort
        self.roll_cages = simpy.Store(env)
        self.env.process(self.process_nonsort())
        
        # Отдельные буферы
        self.sealed_cases_buffer = simpy.Store(env)
        self.cases_pallets_buffer = simpy.Store(env)
        self.nonsort_pallets_buffer = simpy.Store(env)
        
        # Метрики
        self.metrics = {
            "cases_sealed": 0,
            "pallets_formed": 0,
            "pallets_in_buffer": 0,
            "trucks_loaded": 0
        }
    
    def run(self):
        """Запускает процессы Зоны 4"""
        for i in range(10):
            self.env.process(self.pack_case_process(i))
        
        self.env.process(self.palletize_process())
        
        for i in range(self.docks_available):
            self.env.process(self.load_truck_process(i))
    
    def purchase_pallets_process(self):
        """Процесс пополнения склада палет (имитация закупки/аренды)"""
        pallet_id = 10000
        while True:
            if len(self.shared_empty_pallet_store.items) < config.INITIAL_EMPTY_PALLETS // 2:
                new_pallet = Pallet(self.env, f"purchased_{pallet_id}")
                yield self.shared_empty_pallet_store.put(new_pallet)
                pallet_id += 1
                yield self.env.timeout(1.0)
            else:
                yield self.env.timeout(5.0)
    
    def process_nonsort(self):
        """Обработка Nonsort товаров в ролл-кейджи"""
        current_cage_items = []
        cage_capacity = 29
        
        while True:
            item = yield self.nonsort_input.get()
            current_cage_items.append(item)
            
            if len(current_cage_items) >= cage_capacity:
                yield self.roll_cages.put(current_cage_items[:])
                current_cage_items = []
    
    def pack_case_process(self, station_id):
        """Только утряска и заклейка"""
        while True:
            case = yield self.filled_case_input.get()
            
            with self.tamping_stations.request() as req:
                yield req
                yield self.env.timeout(config.TAMPING_TIME)
            
            with self.sealing_stations.request() as req:
                yield req
                yield self.env.timeout(config.SEALING_TIME)
                self.metrics["cases_sealed"] += 1
            
            yield self.sealed_cases_buffer.put(case)
    
    def palletize_process(self):
        """Отдельный процесс палетизации"""
        cases_for_pallet = []
        
        while True:
            case = yield self.sealed_cases_buffer.get()
            cases_for_pallet.append(case)
            
            if len(cases_for_pallet) >= config.CASES_PER_PALLET:
                # ИСПРАВЛЕНИЕ: берем из общего склада
                empty_pallet = yield self.shared_empty_pallet_store.get()
                
                with self.palletizers.request() as req:
                    yield req
                    yield self.env.timeout(config.PALLETIZING_TIME)
                    
                    empty_pallet.cases = cases_for_pallet[:config.CASES_PER_PALLET]
                    cases_for_pallet = cases_for_pallet[config.CASES_PER_PALLET:]
                    
                    self.metrics["pallets_formed"] += 1
                    
                    yield self.cases_pallets_buffer.put(empty_pallet)
                    self.metrics["pallets_in_buffer"] = len(self.cases_pallets_buffer.items)
    
    def load_truck_process(self, dock_id):
        """Процесс погрузки фуры через ворота"""
        while True:
            cases_pallets = []
            nonsort_pallets = []
            
            for _ in range(config.CASES_PALLET_PER_TRUCK):
                pallet = yield self.cases_pallets_buffer.get()
                cases_pallets.append(pallet)
            
            for _ in range(config.NONSORT_PALLET_PER_TRUCK):
                cage_items = yield self.roll_cages.get()
                nonsort_pallet = Pallet(self.env, f"nonsort_{dock_id}")
                nonsort_pallet.cases = cage_items
                nonsort_pallets.append(nonsort_pallet)
            
            with self.docks[dock_id].request() as req:
                yield req
                yield self.env.timeout(config.TRUCK_LOADING_TIME)
                
                self.metrics["trucks_loaded"] += 1
                self.metrics["pallets_in_buffer"] = len(self.cases_pallets_buffer.items)
    
    def get_metrics(self):
        return {
            "cases_sealed": self.metrics["cases_sealed"],
            "pallets_formed": self.metrics["pallets_formed"],
            "pallets_in_buffer": self.metrics["pallets_in_buffer"],
            "trucks_loaded": self.metrics["trucks_loaded"]
        }