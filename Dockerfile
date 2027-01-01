FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data
VOLUME /data
EXPOSE 8095
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8095/health', timeout=4)"
CMD ["waitress-serve", "--listen=0.0.0.0:8095", "--threads=6", "app.main:app"]
