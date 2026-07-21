import simpy


class Equipment:
    """Базовый класс для любого робота или станции в цеху."""

    def __init__(self, env, name, x, y, width, height, process_time_minutes,
                 event_log=None):
        self.env = env
        self.name = name
        self.id = f"{name}_{x}_{y}"

        # Пространственные характеристики
        self.x = x
        self.y = y
        self.width = width
        self.height = height

        # Временные и производственные характеристики
        self.process_time = process_time_minutes
        self.resource = simpy.Resource(env, capacity=1)

        # Event-log для визуализатора
        self.event_log = event_log

        # Метрики
        self.metrics = {
            "processed_count": 0,
            "total_busy_time": 0.0,
            "idle_time": 0.0,
            "last_action_end": 0.0,
        }

    def get_area(self):
        return self.width * self.height

    # ─── ЕДИНЫЙ ШАБЛОН ЛЮБОГО ДЕЙСТВИЯ РОБОТА ───────────────────────────
    def act(self, action_name, entity_id, duration=None, payload=None):
        """
        Генератор. Вызывается как: yield from self.act("SORT", item.id)
        Инкапсулирует: захват ресурса → ожидание → метрики → event.
        """
        t = duration if duration is not None else self.process_time

        with self.resource.request() as req:
            # Простой в очереди до захвата
            idle = max(0.0, self.env.now - self.metrics["last_action_end"])
            self.metrics["idle_time"] += idle

            yield req

            self._emit("START", action_name, entity_id, payload)
            yield self.env.timeout(t)

            self.metrics["processed_count"] += 1
            self.metrics["total_busy_time"] += t
            self.metrics["last_action_end"] = self.env.now
            self._emit("END", action_name, entity_id, payload)

    # ─── EVENT ДЛЯ ВИЗУАЛИЗАТОРА ────────────────────────────────────────
    def _emit(self, phase, action, entity_id, payload):
        if self.event_log is None:
            return
        self.event_log.append({
            "t": round(self.env.now, 3),
            "robot": self.id,
            "x": self.x,
            "y": self.y,
            "action": action,
            "phase": phase,
            "entity": entity_id,
            **(payload or {}),
        })

    def get_utilization(self):
        """Утилизация робота за всё время симуляции."""
        if self.env.now == 0:
            return 0.0
        return round(self.metrics["total_busy_time"] / self.env.now * 100, 1)