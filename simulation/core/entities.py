import simpy
import random


class Item:
    """Товар. Направление и nonsort определяются ОДИН РАЗ здесь."""
    def __init__(self, env, item_id, case_id=None, nonsort_percent=0.05):
        self.env = env
        self.id = item_id
        self.case_id = case_id
        self.is_nonsort = random.random() < nonsort_percent

        if not self.is_nonsort:
            # 80% объёма → топ-20% направлений (1..80)
            # 20% объёма → хвост (81..400)
            if random.random() < 0.80:
                self.direction = random.randint(1, 80)
            else:
                self.direction = random.randint(81, 400)
        else:
            self.direction = None


class Case:
    """КТЯ (Картонный Тарный Ящик)"""
    def __init__(self, env, case_id, pallet_id=None, items_count=27, nonsort_percent=0.05):
        self.env = env
        self.id = case_id
        self.pallet_id = pallet_id
        self.is_open = False
        self.is_damaged = False
        self.direction = None

        if items_count > 0:
            self.items = [
                Item(env, f"{case_id}_item_{i}", case_id=case_id, nonsort_percent=nonsort_percent)
                for i in range(items_count)
            ]
        else:
            self.items = []

    def open_case(self):
        self.is_open = True

    def get_items(self):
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
        self.cases = cases

    def unwrap(self):
        self.is_wrapped = False