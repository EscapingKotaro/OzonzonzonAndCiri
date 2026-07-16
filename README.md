# SimPy-модель сортировочного центра

## Запуск dashboard

Установить зависимости:

```bash
python3 -m pip install -r simulation/requirements.txt
```

Запустить Streamlit из корня репозитория:

```bash
streamlit run streamlit_app.py
```

Симуляцию без dashboard запускайте из папки `simulation`, потому что `main.py` использует относительные пути `data/params.json` и `data/timeline.json`:

```bash
cd simulation
python3 main.py
```
