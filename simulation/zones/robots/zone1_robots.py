from core.equipment import Equipment


class StretchWrapperRemover(Equipment):
    """Робот для снятия стрейч-пленки с палеты"""
    def __init__(self, env, x=0, y=0, **kwargs):
        super().__init__(env, name="WrapperRemover", x=x, y=y,
                         width=2.0, height=2.0, process_time_minutes=0.5, **kwargs)

    def process(self, pallet):
        yield from self.act("UNWRAP_PALLET", pallet.id)
        pallet.unwrap()
        return pallet


class DepalletizingRobot(Equipment):
    def __init__(self, env, x=3, y=0, **kwargs):
        super().__init__(env, name="Depalletizer", x=x, y=y,
                         width=3.0, height=3.0, process_time_minutes=1.0, **kwargs)

    def process(self, pallet):   # ← output_conveyor убрали
        yield from self.act("DEPALLETIZE", pallet.id,
                            payload={"cases": len(pallet.cases)})
        # КТЯ здесь НЕ кладём: их везёт в зону 2 transport_case через конвейер З1
        return pallet