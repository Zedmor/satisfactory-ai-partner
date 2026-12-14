FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir 'Pillow==13.0.0' \
    && python -c 'from pathlib import Path; import site; (Path(site.getsitepackages()[0]) / "alert_relay.pth").write_text("/app\n")'
COPY rules.py relay/relay.py relay/alert_charts.py relay/plot.py ./
USER 65534:65534
RUN python -IB -c 'from relay import chart_for_alerts'
CMD ["python", "-I", "-B", "-u", "relay.py"]
