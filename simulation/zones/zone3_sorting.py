import simpy
from core import config
from zones.robots.zone3_robots import SortingRobot, EmptyCaseLoader, FilledCasePicker

class Zone3Sorting:
    def __init__(self, env, item_input, empty_case_input, filled_case_output,
                 event_log=None, sorters_count=10):
        self.env = env
        self.item_input = item_input
        self.empty_case_input = empty_case_input
        self.filled_case_output = filled_case_output
        self.sorters_count = sorters_count
        self.event_log = event_log
        self.empty_loaders = [
            EmptyCaseLoader(env, x=55, y=i*5, event_log=event_log) for i in range(10)
        ]
        self.filled_pickers = [
            FilledCasePicker(env, x=65, y=i*5, event_log=event_log) for i in range(10)
        ]
        self._loader_cursor = 0
        self._picker_cursor = 0


        # Роботы-сортировщики
        self.sorting_robots = [
            SortingRobot(env, x=60, y=i*5, event_log=event_log)
            for i in range(sorters_count)
        ]

        # Буферы по направлениям
        self.direction_buffers = {
            i: simpy.Store(env, capacity=100)
            for i in range(1, config.DIRECTIONS_COUNT + 1)
        }

        self.metrics = {
            "items_sorted": 0,
            "cases_filled": 0,
            "sorters_active": self.sorters_count,
        }

        self.sorters = [
            Sorter(env, i, self.metrics, self.direction_buffers, self.sorting_robots[i])
            for i in range(self.sorters_count)
        ]

        # Процессы упаковки по направлениям
        for direction in range(1, config.DIRECTIONS_COUNT + 1):
            self.env.process(self.packing_process(direction))

    def run(self):
        for sorter in self.sorters:
            self.env.process(sorter.run(self.item_input))

    def get_metrics(self):
        return self.metrics

    def packing_process(self, direction):
        """Ждёт 27 товаров → берёт пустой КТЯ → пакует → отправляет в зону 4."""
        buffer = self.direction_buffers[direction]

        while True:
            # Собираем 27 товаров (без busy-wait polling!)
            items_for_case = []
            for _ in range(config.ITEMS_PER_CASE):
                item = yield buffer.get()
                items_for_case.append(item)

            # Берём пустой КТЯ
            # Берём пустой КТЯ и ставим на сортировщик (действие робота)
            empty_case = yield self.empty_case_input.get()
            loader = self.empty_loaders[self._loader_cursor % len(self.empty_loaders)]
            self._loader_cursor += 1
            yield self.env.process(loader.process(empty_case))   # ← env.process!
            empty_case.items = items_for_case
            empty_case.direction = direction

            self.metrics["cases_filled"] += 1

            # Съём заполненного КТЯ (действие робота) перед транспортом
            picker = self.filled_pickers[self._picker_cursor % len(self.filled_pickers)]
            self._picker_cursor += 1
            yield self.env.process(picker.process(empty_case))   # ← env.process!

            # Транспорт до зоны 4
            transport_time = config.CONVEYOR_LENGTH_ZONE3_M / config.CONVEYOR_SPEED_M_PER_SEC / 60
            yield self.env.timeout(transport_time)
            yield self.filled_case_output.put(empty_case)


class Sorter:
    def __init__(self, env, sorter_id, shared_metrics, direction_buffers, robot):
        self.env = env
        self.id = sorter_id
        self.shared_metrics = shared_metrics
        self.direction_buffers = direction_buffers
        self.robot = robot

    def run(self, item_input):
        while True:
            item = yield item_input.get()

            # Направление берём ИЗ ТОВАРА (не рандомим!)
            direction = item.direction

            # Действие робота-сортировщика
            yield self.env.process(self.robot.process(item))

            # Кладём в буфер направления
            yield self.direction_buffers[direction].put(item)
            self.shared_metrics["items_sorted"] += 1

