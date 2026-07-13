import simpy
import random

class Item:
    """Товар"""
    def __init__(self, env, item_id, nonsort_percent=0.05): # ← ДОБАВИЛИ ПАРАМЕТР
        self.env = env
        self.id = item_id
        # Теперь шанс зависит от переданного параметра, а не от 0.05
        self.is_nonsort = random.random() < nonsort_percent
        if not self.is_nonsort:
            self.direction = random.randint(1, 400)
        else:
            self.direction = None


class Case:
    """КТЯ (Картонный Тарный Ящик)"""
    def __init__(self, env, case_id, pallet_id=None, items_count=27, nonsort_percent=0.05):  # ← pallet_id=None
        self.env = env
        self.id = case_id
        self.pallet_id = pallet_id  # Может быть None для новых КТЯ с Case Erector
        self.is_open = False
        self.is_damaged = False
        self.direction = None

        # Создаем товары внутри КТЯ (только для входящих коробок)
        if items_count > 0:
            self.items = [Item(env, f"{case_id}_item_{i}", nonsort_percent) for i in range(items_count)]
        else:
            self.items = []  # Пустой КТЯ (для возврата или нового с Case Erector)

    def open_case(self):
        """Вскрывает коробку"""
        self.is_open = True

    def get_items(self):
        """Возвращает список товаров"""
        return self.items

    def is_full(self):
        return len(self.items) >= 27


class Pallet:
    """Палета с КТЯ"""
    def __init__(self, env, pallet_id):
        self.env = env
        self.id = pallet_id
        self.cases = []
        self.arrival_time = env.now
        self.is_wrapped = True

    def add_cases(self, cases):
        """Добавляет КТЯ на палету"""
        self.cases = cases

    def unwrap(self):
        """Снимает стрейч-пленку"""
        self.is_wrapped = False