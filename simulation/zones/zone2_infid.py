import simpy
from core import config
from zones.robots.zone2_robots import (
    CaseUnpacker, SingulatorRobot, InfidConveyor, DWSScanner, DivertGate, RescanRobot
)

class Zone2Infid:
    def __init__(self, env, case_input, empty_case_output, item_output,
                 nonsort_output, event_log=None, nonsort_percent=0.05):
        self.env = env
        self.case_input = case_input
        self.empty_case_output = empty_case_output
        self.item_output = item_output
        self.nonsort_output = nonsort_output
        self.nonsort_percent = nonsort_percent

        # Роботы (с event_log)
        self.unpackers = [
            CaseUnpacker(env, x=10, y=i*4, event_log=event_log) for i in range(20)
        ]
        self.singulators = [
            SingulatorRobot(env, x=14, y=i*4, event_log=event_log) for i in range(20)
        ]
        self.conveyors = [
            InfidConveyor(env, x=18, y=i*4, event_log=event_log) for i in range(20)
        ]
        self.scanners = [
            DWSScanner(env, x=22, y=i*4, event_log=event_log) for i in range(20)
        ]
        self.divert_gates = [
            DivertGate(env, x=25, y=i*4, event_log=event_log) for i in range(20)
        ]
        self.rescanners = [
            RescanRobot(env, x=28, y=i*4, event_log=event_log) for i in range(20)
        ]
        self.read_fail_percent = 0.02  # 2% сканов не читаются с первого раза

        self.metrics = {
            "cases_opened": 0,
            "items_scanned": 0,
            "nonsort_items": 0,
            "scan_errors": 0,
            "rescan_count": 0,
             "manual_after_rescan": 0,
        }

    def run(self):
        for i in range(20):
            self.env.process(self.unpack_process(i))

    def unpack_process(self, station_id):
        unpacker = self.unpackers[station_id]

        while True:
            case = yield self.case_input.get()

            # 1. Вскрытие КТЯ — действие робота
            yield self.env.process(unpacker.process(case))
            self.metrics["cases_opened"] += 1

            # 2. Каждый товар — отдельный процесс
            for item in case.get_items():
                self.env.process(self.process_item(item))

            # 3. Возврат пустого КТЯ
            self.env.process(self.return_empty_case(case))

    def process_item(self, item):
        # Выбираем линию (в реальности — фиксированная линия на КТЯ,
        # но для балансировки берём случайную)
        import random
        line_id = random.randint(0, len(self.singulators) - 1)

        singulator = self.singulators[line_id]
        conveyor = self.conveyors[line_id]
        scanner = self.scanners[line_id]
        divert_gate = self.divert_gates[line_id]

        # 1. Сингуляция — действие робота
        yield self.env.process(singulator.process(item))

        # 2. Конвейер — действие робота (capacity=40, не блокирует)
        yield self.env.process(conveyor.process(item))

        # 3. Сканирование — действие робота
        yield self.env.process(scanner.process(item))
        self.metrics["items_scanned"] += 1

        # 4а. Возвратный поток: штрихкод не прочитался → повторный прогон
        if random.random() < self.read_fail_percent:
            rescanner = self.rescanners[line_id]
            yield self.env.process(rescanner.process(item))   # ← env.process, не голый yield!
            self.metrics["rescan_count"] += 1
            if random.random() < 0.10:   # рескан не помог → ручная обработка (как nonsort)
                self.metrics["manual_after_rescan"] += 1
                yield self.nonsort_output.put(item)
                return

        # 4б. Штатная маршрутизация: читаем item.is_nonsort (НЕ рандомим!)
        if item.is_nonsort:
            yield self.env.process(divert_gate.process(item))
            self.metrics["nonsort_items"] += 1
            yield self.nonsort_output.put(item)
        else:
            yield self.item_output.put(item)

    def return_empty_case(self, case):
        yield self.env.timeout(0.5)  # 30 сек на возврат
        yield self.empty_case_output.put(case)

    def get_metrics(self):
        return self.metrics