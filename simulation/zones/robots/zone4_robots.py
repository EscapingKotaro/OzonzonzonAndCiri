from core.equipment import Equipment


class TampingRobot(Equipment):
    """Робот для утряски КТЯ"""
    def __init__(self, env, x=100, y=0, **kwargs):
        super().__init__(env, name="TampingRobot", x=x, y=y,
                         width=3.0, height=3.0, process_time_minutes=5/60, **kwargs)

    def process(self, case):
        yield from self.act("TAMP", case.id)
        return case


class SealingRobot(Equipment):
    """Робот для заклейки КТЯ"""
    def __init__(self, env, x=105, y=0, **kwargs):
        super().__init__(env, name="SealingRobot", x=x, y=y,
                         width=3.0, height=3.0, process_time_minutes=3/60, **kwargs)

    def process(self, case):
        yield from self.act("SEAL", case.id)
        return case


class PalletizingRobot(Equipment):
    """Робот-палетайзер"""
    def __init__(self, env, x=110, y=0, **kwargs):
        super().__init__(env, name="PalletizingRobot", x=x, y=y,
                         width=6.0, height=6.0, process_time_minutes=10/60, **kwargs)

    def process(self, pallet):
        yield from self.act("PALLETIZE", pallet.id,
                            payload={"cases": len(pallet.cases)})
        return pallet