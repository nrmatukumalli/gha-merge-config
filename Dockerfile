FROM python:3.15-slim

WORKDIR /action

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY merge_yaml.py ./

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "/action/merge_yaml.py"]
