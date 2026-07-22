from core.equipment import Equipment
from core import config


class CaseUnpacker(Equipment):
    """Робот для вскрытия КТЯ"""
    def __init__(self, env, x=10, y=0, **kwargs):
        super().__init__(env, name="CaseUnpacker", x=x, y=y,
                         width=3.0, height=3.0, process_time_minutes=5/60, **kwargs)

    def process(self, case):
        yield from self.act("UNPACK_CASE", case.id)
        case.open_case()
        return case


class SingulatorRobot(Equipment):
    """Робот-сингулятор с вакуумным захватом"""
    def __init__(self, env, x=14, y=0, **kwargs):
        super().__init__(env, name="Singulator", x=x, y=y,
                         width=4.0, height=4.0, process_time_minutes=0.36/60, **kwargs)

    def process(self, item):
        yield from self.act("SINGULATE", item.id)
        return item


class InfidConveyor(Equipment):
    """
    Инфид-конвейер: НЕ эксклюзивный ресурс.
    capacity = число ячеек на ленте (длина / шаг).
    process_time = время транзита одного товара по ленте.
    """
    def __init__(self, env, x=18, y=0, length_m=20.0, speed_m_per_sec=1.0,
                 spacing_m=0.5, **kwargs):
        transit_min = (length_m / speed_m_per_sec) / 60.0
        capacity = max(1, int(length_m // spacing_m))  # 20/0.5 = 40 ячеек
        super().__init__(env, name="InfidConveyor", x=x, y=y,
                         width=length_m, height=1.0,
                         process_time_minutes=transit_min, **kwargs)
        # Переопределяем resource с capacity > 1
        import simpy
        self.resource = simpy.Resource(env, capacity=capacity)

    def process(self, item):
        yield from self.act("CONVEY", item.id)
        return item


class DWSScanner(Equipment):
    """DWS-туннель для сканирования"""
    def __init__(self, env, x=22, y=0, **kwargs):
        super().__init__(env, name="DWSScanner", x=x, y=y,
                         width=3.0, height=3.0, process_time_minutes=0.5/60, **kwargs)

    def process(self, item):
        yield from self.act("DWS_SCAN", item.id,
                            payload={"dir": item.direction, "nonsort": item.is_nonsort})
        return item


class DivertGate(Equipment):
    """Дивертер для отвода Nonsort"""
    def __init__(self, env, x=25, y=0, **kwargs):
        super().__init__(env, name="DivertGate", x=x, y=y,
                         width=2.0, height=2.0, process_time_minutes=0.1/60, **kwargs)

    def process(self, item):
        yield from self.act("DIVERT_NONSORT", item.id)
        return item

class RescanRobot(Equipment):
    """Повторный прогон нечитаемого штрихкода / ручная доработка скана"""
    def __init__(self, env, x=28, y=0, **kwargs):
        super().__init__(env, name="RescanRobot", x=x, y=y,
                         width=2.0, height=2.0, process_time_minutes=2/60, **kwargs)

    def process(self, item):
        yield from self.act("RESCAN", item.id)
        return item