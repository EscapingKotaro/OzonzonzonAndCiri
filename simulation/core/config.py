# Константы из ТЗ
TOTAL_ITEMS_PER_HOUR = 100_000
ITEMS_PER_CASE = 27
CASES_PER_PALLET = 20
PALLETS_PER_HOUR = 185
DIRECTIONS_COUNT = 400
SIMULATION_HOURS = 24

# Размеры
CASE_DIMENSIONS_MM = (600, 400, 400)  # КТЯ
PALLET_DIMENSIONS_MM = (800, 1200)    # Палета

# Времена операций (в минутах)
PALLET_UNWRAP_TIME = 0.5      # 30 секунд
PALLET_DEPALLETIZE_TIME = 1.0 # 60 секунд
CONVEYOR_SPEED_M_PER_SEC = 1.0
CONVEYOR_LENGTH_ZONE1_M = 15  # Длина конвейера в Зоне 1

# Буферы
PALLET_BUFFER_CAPACITY = 200  # Максимум палет в буфере приемки

# Зона 2: Распаковка и сканирование
CASE_UNPACK_TIME = 5 / 60  # 5 секунд на вскрытие КТЯ (в минутах)
INFID_LINES_COUNT = 10  # 10 инфид-линий
ITEMS_PER_INFID_PER_HOUR = 10_000  # 10 000 товаров/час на линию
DWS_SCAN_TIME = 0.5 / 60  # 0.5 секунды на сканирование (в минутах)
NONSORT_PERCENT = 0.05  # 5% товаров - Nonsort
CONVEYOR_LENGTH_ZONE2_M = 20  # Длина конвейера в Зоне 2

# Зона 3: Сортировка
SORTERS_COUNT = 10  # 10 сортировщиков
SORTER_CAPACITY_PER_HOUR = 10_000  # 10 000 товаров/час на сортировщик
DIRECTIONS_COUNT = 400  # 400 направлений
ITEMS_PER_CASE = 27  # Товаров в КТЯ
CONVEYOR_LENGTH_ZONE3_M = 25  # Длина конвейера в Зоне 3

# Неравномерное распределение направлений (80/20)
TOP_DIRECTIONS_PERCENT = 0.20  # 20% направлений
TOP_DIRECTIONS_VOLUME_PERCENT = 0.80  # забирают 80% объема

# Зона 4: Упаковка и отгрузка
TAMPING_TIME = 5 / 60  # 5 секунд на утряску (в минутах)
SEALING_TIME = 3 / 60  # 3 секунды на заклейку (в минутах)
PALLETIZING_TIME = 10 / 60  # 10 секунд на палетизацию (в минутах)
CONVEYOR_LENGTH_ZONE4_M = 30  # Длина конвейера в Зоне 4

# Отгрузка
DOCKS_COUNT = 24  # 24 ворот отгрузки
PALLET_PER_TRUCK = 32  # 32 палеты на фуру
CASES_PALLET_PER_TRUCK = 16  # 16 палет под КТЯ
NONSORT_PALLET_PER_TRUCK = 16  # 16 палет под Nonsort (ролл-кейджи)
TRUCK_LOADING_TIME = 120  # 2 часа на погрузку фуры (в минутах)
CASES_PER_PALLET = 20  # 20 КТЯ на палету

# Буферы
OUTBOUND_BUFFER_CAPACITY = 500  # Максимум палет в буфере отгрузки
# Возвратные потоки
TARA_RETURN_PERCENT = 0.80  # 80% КТЯ возвращаются
TARA_SCRAP_PERCENT = 0.20   # 20% КТЯ идут в утиль

# Case Erector (машина сборки новых КТЯ)
CASE_ERECTOR_CAPACITY = 1000  # 1000 КТЯ/час
CASE_ERECTOR_TIME = 60 / CASE_ERECTOR_CAPACITY  # Время на один КТЯ

# Склад пустых палет
EMPTY_PALLET_STORE_CAPACITY = 500  # Максимум пустых палет на складе

# Склад пустых палет
INITIAL_EMPTY_PALLETS = 200  # Начальный запас на складе (страховой буфер)
MAX_PALLET_PURCHASE_PER_HOUR = 50  # Максимум новых палет, которые можно "докупить" в час