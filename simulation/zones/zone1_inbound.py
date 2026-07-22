import simpy
from core.entities import Pallet, Case
from core import config
from zones.robots.zone1_robots import StretchWrapperRemover, DepalletizingRobot


class Zone1Inbound:
    def __init__(self, env, shared_empty_pallet_store, event_log=None,
                 inflow_multiplier=1.0, nonsort_percent=0.05):
        self.env = env
        self.shared_empty_pallet_store = shared_empty_pallet_store
        self.inflow_multiplier = inflow_multiplier
        self.nonsort_percent = nonsort_percent

        self.pallet_buffer = simpy.Store(env, capacity=config.PALLET_BUFFER_CAPACITY)
        self.case_output = simpy.Store(env)

        # Роботы (с event_log)
        self.unwrap_robots = [
            StretchWrapperRemover(env, x=0, y=i*3, event_log=event_log)
            for i in range(20)
        ]
        self.depalletizing_robots = [
            DepalletizingRobot(env, x=3, y=i*3, event_log=event_log)
            for i in range(20)
        ]

        self.metrics = {
            "pallets_received": 0,
            "pallets_processed": 0,
            "cases_unpacked": 0,
            "pallets_in_buffer": 0,
        }

    def run(self):
        self.env.process(self.pallet_arrival_process())
        for i in range(20):
            self.env.process(self.pallet_processing_process(i))

    def pallet_arrival_process(self):
        pallet_id = 0
        interval_minutes = (60 / config.PALLETS_PER_HOUR) / self.inflow_multiplier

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
        unwrap_robot = self.unwrap_robots[station_id]
        depallet_robot = self.depalletizing_robots[station_id]

        while True:
            pallet = yield self.pallet_buffer.get()
            self.metrics["pallets_in_buffer"] = len(self.pallet_buffer.items)

            # 1. Снятие плёнки — действие робота
            yield self.env.process(unwrap_robot.process(pallet))

            # 2. Депалетизация — действие робота (кладёт КТЯ на конвейер)
            yield self.env.process(depallet_robot.process(pallet))

            # 3. Транспорт КТЯ до зоны 2
            for case in pallet.cases:
                self.env.process(self.transport_case(case))

            # 4. Пустая палета на склад
            yield self.shared_empty_pallet_store.put(pallet)
            self.metrics["pallets_processed"] += 1

    def transport_case(self, case):
        transport_time = config.CONVEYOR_LENGTH_ZONE1_M / config.CONVEYOR_SPEED_M_PER_SEC / 60
        yield self.env.timeout(transport_time)
        yield self.case_output.put(case)
        self.metrics["cases_unpacked"] += 1

    def get_metrics(self):
        return self.metrics
