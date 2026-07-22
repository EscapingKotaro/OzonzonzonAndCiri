import simpy
from core.entities import Pallet
from core import config
from zones.robots.zone4_robots import TampingRobot, SealingRobot, PalletizingRobot
import random

class Zone4Outbound:
    def __init__(self, env, filled_case_input, nonsort_input, pallet_output,
                 shared_empty_pallet_store, event_log=None, docks_available=24):
        self.env = env
        self.filled_case_input = filled_case_input
        self.nonsort_input = nonsort_input
        self.pallet_output = pallet_output
        self.docks_available = docks_available
        self.truck_batches = simpy.Store(env)

        # Роботы (с event_log)
        self.tamping_robots = [
            TampingRobot(env, x=100, y=i*4, event_log=event_log) for i in range(10)
        ]
        self.sealing_robots = [
            SealingRobot(env, x=105, y=i*4, event_log=event_log) for i in range(10)
        ]
        self.palletizing_robots = [
            PalletizingRobot(env, x=110, y=i*6, event_log=event_log) for i in range(5)
        ]

        self.outbound_buffer = simpy.Store(env, capacity=config.OUTBOUND_BUFFER_CAPACITY)
        self.docks = [simpy.Resource(env, capacity=1) for _ in range(self.docks_available)]
        self.shared_empty_pallet_store = shared_empty_pallet_store

        # Начальный запас пустых палет
        for i in range(config.INITIAL_EMPTY_PALLETS):
            initial_pallet = Pallet(self.env, f"initial_pallet_{i}")
            self.shared_empty_pallet_store.put(initial_pallet)

        self.env.process(self.purchase_pallets_process())

        self.roll_cages = simpy.Store(env)
        self.env.process(self.process_nonsort())

                # Два рукава палетизации: топ = моно-палеты, хвост = mixed-палеты
        self.top_buffers = {d: simpy.Store(env) for d in range(1, 81)}  # 80 направлений
        self.tail_buffer = simpy.Store(env)                              # хвост 81..400
        self.cases_pallets_buffer = simpy.Store(env)
        self.damaged_cases = simpy.Store(env)   # sink повреждённых КТЯ (вывоз в брак)
        self.damage_percent = 0.01              # 1% КТЯ повреждаются
        self._robot_cursor = 0  # round-robin по палетайзерам

        self.metrics = {
            "cases_sealed": 0,
            "pallets_formed": 0,
            "pallets_in_buffer": 0,
            "trucks_loaded": 0,
            "pallets_mono": 0,
            "pallets_mixed": 0,
            "total_dirs_on_mixed": 0,
            "cases_damaged": 0,
        }

    def run(self):
        for i in range(10):
            self.env.process(self.pack_case_process(i))
        for d in range(1, 81):
            self.env.process(self.top_palletize_process(d))   # 80 процессов моно-палет
        self.env.process(self.tail_palletize_process())       # 1 процесс mixed-палет
        # ← НОВОЕ: один процесс формирует партии, доки забирают готовые
        self.env.process(self.truck_batch_process())
        for i in range(self.docks_available):
            self.env.process(self.load_truck_process(i))

    def purchase_pallets_process(self):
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
        current_cage_items = []
        cage_capacity = 29
        while True:
            item = yield self.nonsort_input.get()
            current_cage_items.append(item)
            if len(current_cage_items) >= cage_capacity:
                yield self.roll_cages.put(current_cage_items[:])
                current_cage_items = []

    def pack_case_process(self, station_id):
        tamping_robot = self.tamping_robots[station_id]
        sealing_robot = self.sealing_robots[station_id]

        while True:
            case = yield self.filled_case_input.get()

            # 1. Утряска — действие робота
            yield self.env.process(tamping_robot.process(case))

            # 2. Заклейка — действие робота
            yield self.env.process(sealing_robot.process(case))
            self.metrics["cases_sealed"] += 1

            # 3. Маршрутизация: брак ИЛИ топ ИЛИ хвост (НИКАКОГО return!)
            if random.random() < self.damage_percent:
                self.metrics["cases_damaged"] += 1
                yield self.damaged_cases.put(case)          # в брак и дальше по циклу
            elif case.direction is not None and 1 <= case.direction <= 80:
                yield self.top_buffers[case.direction].put(case)   # моно-палета
            else:
                yield self.tail_buffer.put(case)                   # mixed-палета

    def top_palletize_process(self, direction):
        """Моно-палета: 20 КТЯ одного топ-направления."""
        while True:
            cases = []
            for _ in range(config.CASES_PER_PALLET):
                cases.append((yield self.top_buffers[direction].get()))
            yield self.env.process(self._build_pallet(cases, directions=[direction], mono=True))

    def tail_palletize_process(self):
        """Mixed-палета: 20 КТЯ хвостовых направлений (несколько направлений на палете)."""
        while True:
            cases = []
            for _ in range(config.CASES_PER_PALLET):
                cases.append((yield self.tail_buffer.get()))
            dirs = sorted({c.direction for c in cases if c.direction is not None})
            yield self.env.process(self._build_pallet(cases, directions=dirs, mono=False))

    def _build_pallet(self, cases, directions, mono):
        empty_pallet = yield self.shared_empty_pallet_store.get()
        robot = self.palletizing_robots[self._robot_cursor % len(self.palletizing_robots)]
        self._robot_cursor += 1
        empty_pallet.cases = cases
        empty_pallet.directions = directions          # ← какие направления на палете
        yield self.env.process(robot.process(empty_pallet))
        self.metrics["pallets_formed"] += 1
        if mono:
            self.metrics["pallets_mono"] += 1
        else:
            self.metrics["pallets_mixed"] += 1
            self.metrics["total_dirs_on_mixed"] += len(directions)
        yield self.cases_pallets_buffer.put(empty_pallet)
        self.metrics["pallets_in_buffer"] = len(self.cases_pallets_buffer.items)
    def truck_batch_process(self):
        """Формирует партию: 16 палет КТЯ + 16 ролл-кейджей → готовая партия."""
        self.truck_batches = simpy.Store(self.env)  # ← добавь в __init__

        while True:
            cases_pallets = []
            for _ in range(config.CASES_PALLET_PER_TRUCK):
                pallet = yield self.cases_pallets_buffer.get()
                cases_pallets.append(pallet)

            nonsort_cages = []
            for _ in range(config.NONSORT_PALLET_PER_TRUCK):
                cage = yield self.roll_cages.get()
                nonsort_cages.append(cage)

            yield self.truck_batches.put({
                "cases_pallets": cases_pallets,
                "nonsort_cages": nonsort_cages,
            })

    def load_truck_process(self, dock_id):
        """Док забирает ГОТОВУЮ партию и грузит фуру."""
        while True:
            batch = yield self.truck_batches.get()  # ← одно get(), не 32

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
            "trucks_loaded": self.metrics["trucks_loaded"],
        }