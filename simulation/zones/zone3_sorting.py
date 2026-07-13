import simpy
import random
from core import config

class Zone3Sorting:
    """Зона 3: Автоматическая сортировка товаров по 400 направлениям"""
    
    def __init__(self, env, item_input, empty_case_input, filled_case_output,sorters_count=10):
        self.env = env
        self.item_input = item_input
        self.empty_case_input = empty_case_input
        self.filled_case_output = filled_case_output
        self.sorters_count = sorters_count
        
        # Общие метрики
        self.metrics = {
            "items_sorted": 0,
            "cases_filled": 0,
            "sorters_utilization": [0] * self.sorters_count
        }
        
        # Создаем 10 сортировщиков
        self.sorters = [Sorter(env, i, self.metrics) for i in range(self.sorters_count)]
    
    def run(self):
        """Запускает процессы Зоны 3"""
        for sorter in self.sorters:
            self.env.process(sorter.run(self.item_input, self.empty_case_input, self.filled_case_output))
    
    def get_metrics(self):
        return {
            "items_sorted": self.metrics["items_sorted"],
            "cases_filled": self.metrics["cases_filled"],
            "sorters_active": self.sorters_count
        }


class Sorter:
    """Один сортировщик с 400 направлениями"""
    
    def __init__(self, env, sorter_id, shared_metrics):
        self.env = env
        self.id = sorter_id
        self.shared_metrics = shared_metrics
        
        # ИСПРАВЛЕНИЕ: capacity=1 (один товар за раз), а не 10000!
        self.capacity = simpy.Resource(env, capacity=1)
        
        # Слоты направлений
        self.direction_slots = {dir_id: [] for dir_id in range(1, config.DIRECTIONS_COUNT + 1)}
        
        # Очередь заполненных слотов
        self.filled_slots_queue = simpy.Store(env)
    
    def run(self, item_input, empty_case_input, filled_case_output):
        """Основной цикл сортировщика"""
        self.env.process(self.packing_process(empty_case_input, filled_case_output))
        
        while True:
            item = yield item_input.get()
            direction = self._get_direction()
            
            with self.capacity.request() as req:
                yield req
                sort_time = 60 / config.SORTER_CAPACITY_PER_HOUR
                yield self.env.timeout(sort_time)
                
                # ИСПРАВЛЕНИЕ: Ограничиваем размер слота, чтобы не блокироваться
                if len(self.direction_slots[direction]) < 100:  # Максимум 100 товаров в слоте
                    self.direction_slots[direction].append(item)
                    self.shared_metrics["items_sorted"] += 1
                
                # Проверяем заполненность
                if len(self.direction_slots[direction]) >= config.ITEMS_PER_CASE:
                    items_for_case = self.direction_slots[direction][:config.ITEMS_PER_CASE]
                    self.direction_slots[direction] = self.direction_slots[direction][config.ITEMS_PER_CASE:]
                    
                    yield self.filled_slots_queue.put(items_for_case)
    
    def packing_process(self, empty_case_input, filled_case_output):
        """Параллельный процесс упаковки товаров в КТЯ"""
        while True:
            items_for_case = yield self.filled_slots_queue.get()
            empty_case = yield empty_case_input.get()
            
            empty_case.items = items_for_case
            empty_case.direction = items_for_case[0].direction if items_for_case else None
            
            self.shared_metrics["cases_filled"] += 1
            
            self.env.process(self.transport_filled_case(empty_case, filled_case_output))
    
    def _get_direction(self):
        """Определяет направление с учетом неравномерного распределения (80/20)"""
        if random.random() < 0.80:
            return random.randint(1, 80)
        else:
            return random.randint(81, 400)
    
    def transport_filled_case(self, case, output):
        """Транспортировка заполненного КТЯ в Зону 4"""
        transport_time = config.CONVEYOR_LENGTH_ZONE3_M / config.CONVEYOR_SPEED_M_PER_SEC / 60
        yield self.env.timeout(transport_time)
        yield output.put(case)