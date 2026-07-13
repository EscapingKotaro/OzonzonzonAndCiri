import simpy
import random
from core.entities import Case
from core import config

class TaraManagementSystem:
    """Система управления возвратной тарой"""
    
    def __init__(self, env, empty_cases_from_zone2, cases_to_zone3, scrap_sink):
        self.env = env
        self.empty_cases_from_zone2 = empty_cases_from_zone2  # Вход пустых КТЯ из Зоны 2
        self.cases_to_zone3 = cases_to_zone3  # Выход КТЯ в Зону 3
        self.scrap_sink = scrap_sink  # Куда уходят бракованные КТЯ
        
        # Case Erector - машина сборки новых КТЯ
        self.case_eraser = simpy.Resource(env, capacity=1)
        
        # Метрики
        self.metrics = {
            "cases_returned_80": 0,
            "cases_scrapped_20": 0,
            "new_cases_created": 0
        }
    
    def run(self):
        """Запускает процесс управления тарой"""
        self.env.process(self.tara_management_process())
    
    def tara_management_process(self):
        """Основной процесс: проверка качества → возврат или утиль"""
        while True:
            # Берём пустой КТЯ из Зоны 2
            empty_case = yield self.empty_cases_from_zone2.get()
            
            # Проверяем качество (20% брак)
            if random.random() < config.TARA_SCRAP_PERCENT:
                # Брак → в утиль
                yield self.scrap_sink.put(empty_case)
                self.metrics["cases_scrapped_20"] += 1
                
                # Компенсация: создаём новый КТЯ
                self.env.process(self.create_new_case())
            else:
                # Целый → возвращаем в оборот
                yield self.cases_to_zone3.put(empty_case)
                self.metrics["cases_returned_80"] += 1
    
    def create_new_case(self):
        """Создание нового ПУСТОГО КТЯ на Case Erector"""
        with self.case_eraser.request() as req:
            yield req
            yield self.env.timeout(config.CASE_ERECTOR_TIME)
            
            # Создаём НОВЫЙ ПУСТОЙ КТЯ (items_count=0)
            new_case = Case(
                self.env, 
                f"new_{self.env.now}_{self.metrics['new_cases_created']}",
                pallet_id=None,
                items_count=0  # ← ВАЖНО: пустой, без товаров!
            )
            
            yield self.cases_to_zone3.put(new_case)
            self.metrics["new_cases_created"] += 1
    def get_metrics(self):
        return {
            "cases_returned_80": self.metrics["cases_returned_80"],
            "cases_scrapped_20": self.metrics["cases_scrapped_20"],
            "new_cases_created": self.metrics["new_cases_created"]
        }