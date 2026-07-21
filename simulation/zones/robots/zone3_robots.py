from core.equipment import Equipment


class SortingRobot(Equipment):
    """Робот-сортировщик (Cross-belt sorter)"""
    def __init__(self, env, x=60, y=0, **kwargs):
        # 0.36 сек на товар = 10 000 товаров/час
        super().__init__(env, name="SortingRobot", x=x, y=y,
                         width=5.0, height=5.0, process_time_minutes=0.006, **kwargs)

    def process(self, item):
        yield from self.act("SORT", item.id,
                            payload={"dir": item.direction})
        return item

class EmptyCaseLoader(Equipment):
    """Робот-загрузчик: ставит пустой КТЯ на сортировщик"""
    def __init__(self, env, x=55, y=0, **kwargs):
        super().__init__(env, name="EmptyCaseLoader", x=x, y=y,
                         width=2.0, height=2.0, process_time_minutes=1/60, **kwargs)

    def process(self, case):
        yield from self.act("LOAD_EMPTY_CASE", case.id)
        return case


class FilledCasePicker(Equipment):
    """Робот-съёмщик: снимает заполненный КТЯ и передаёт на транспорт"""
    def __init__(self, env, x=65, y=0, **kwargs):
        super().__init__(env, name="FilledCasePicker", x=x, y=y,
                         width=2.0, height=2.0, process_time_minutes=1/60, **kwargs)

    def process(self, case):
        yield from self.act("PICK_FILLED_CASE", case.id)
        return case