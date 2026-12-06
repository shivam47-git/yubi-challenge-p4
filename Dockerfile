FROM python:3.12.8-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONPATH=/app/src PYTHONHASHSEED=0
CMD ["sh", "-c", "python -m pytest -q tests && python -m voiceaudit.bench --calls 20000 --seed 7 --out reports/latest.md"]
