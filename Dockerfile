FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY gsc_client.py gsc_derived.py server_gsc.py ./

VOLUME ["/data"]

ENV GSC_DATA_DIR=/data

# Chỉ có ý nghĩa khi GSC_TRANSPORT=http
EXPOSE 3690

ENTRYPOINT ["python", "server_gsc.py"]