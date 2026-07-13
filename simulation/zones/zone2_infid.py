import simpy
import random
from core.entities import Item
from core import config

class Zone2Infid:
    """Зона 2: Распаковка КТЯ, сканирование товаров, отсев Nonsort"""
    
    def __init__(self, env, case_input, empty_case_output, item_output, nonsort_output,nonsort_percent=0.05):
        self.env = env
        self.case_input = case_input
        self.empty_case_output = empty_case_output
        self.item_output = item_output
        self.nonsort_output = nonsort_output
        
        self.unpack_stations = simpy.Resource(env, capacity=20)
        
        # ИСПРАВЛЕНИЕ: Увеличиваем до 25 сканеров (было 10)
        self.infid_lines = [simpy.Resource(env, capacity=1) for _ in range(config.INFID_LINES_COUNT)]
        self.dws_scanners = simpy.Resource(env, capacity=25)  # ← 25 сканеров!
        
        # Метрики
        self.metrics = {
            "cases_opened": 0,
            "items_scanned": 0,
            "nonsort_items": 0,
            "scan_errors": 0
        }
    
    def run(self):
        """Запускает процессы Зоны 2"""
        for i in range(20):
            self.env.process(self.unpack_process(i))
    
    def unpack_process(self, station_id):
        """Процесс распаковки КТЯ и подачи товаров на инфид"""
        while True:
            case = yield self.case_input.get()
            
            with self.unpack_stations.request() as req:
                yield req
                yield self.env.timeout(config.CASE_UNPACK_TIME)
                case.open_case()
                self.metrics["cases_opened"] += 1
            
            for item in case.get_items():
                self.env.process(self.process_item(item))
            
            self.env.process(self.return_empty_case(case))
    
    def process_item(self, item):
        """Обработка одного товара: инфид → сканер → сортировка/nonsort"""
        line_id = random.randint(0, config.INFID_LINES_COUNT - 1)
        
        # ИСПРАВЛЕНИЕ: Товар освобождает линию ПЕРЕД сканированием
        with self.infid_lines[line_id].request() as req:
            yield req
            yield self.env.timeout(1 / (config.ITEMS_PER_INFID_PER_HOUR / 60))
        
        # Теперь линия свободна, сканируем отдельно
        with self.dws_scanners.request() as scan_req:
            yield scan_req
            yield self.env.timeout(config.DWS_SCAN_TIME)
            
            self.metrics["items_scanned"] += 1
            
            if item.is_nonsort:
                self.metrics["nonsort_items"] += 1
                self.env.process(self.transport_nonsort(item))
            else:
                self.env.process(self.transport_to_sorting(item))
    
    def transport_to_sorting(self, item):
        """Транспортировка товара в Зону 3"""
        transport_time = config.CONVEYOR_LENGTH_ZONE2_M / config.CONVEYOR_SPEED_M_PER_SEC / 60
        yield self.env.timeout(transport_time)
        yield self.item_output.put(item)
    
    def transport_nonsort(self, item):
        """Транспортировка Nonsort в Зону 4"""
        yield self.env.timeout(1.0)
        yield self.nonsort_output.put(item)
    
    def return_empty_case(self, case):
        """Возврат пустого КТЯ в буфер"""
        yield self.env.timeout(0.5)
        yield self.empty_case_output.put(case)
    
    def get_metrics(self):
        return {
            "cases_opened": self.metrics["cases_opened"],
            "items_scanned": self.metrics["items_scanned"],
            "nonsort_items": self.metrics["nonsort_items"],
            "scan_errors": self.metrics["scan_errors"]
        }