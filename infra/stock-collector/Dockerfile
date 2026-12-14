FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir 'psycopg[binary]==3.2.13'
COPY collector.py construction_inventory.py project_status.py supply_chain.py operations.py hamburg.json routing.py routing.json grafana_alerts.py ./
USER 65534:65534
CMD ["python", "-I", "-u", "collector.py"]
