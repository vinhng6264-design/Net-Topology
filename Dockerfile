FROM python:3.12-slim AS lib
WORKDIR /w
COPY requirements.txt .
COPY vendor ./vendor
# cài từ vendor/, không cần Internet; máy không phải x86_64 thì tải từ PyPI
RUN P="pip install --prefix=/lib-py --no-cache-dir --disable-pip-version-check --root-user-action=ignore -r requirements.txt"; $P --no-index --find-links vendor || $P

FROM python:3.12-slim

ENV TZ=Asia/Ho_Chi_Minh PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NETTOPO_DATA=/data
RUN groupadd -g 1000 nettopo && useradd -u 1000 -g 1000 -M -s /usr/sbin/nologin nettopo

WORKDIR /app
COPY --from=lib /lib-py /usr/local
COPY server.py ./
COPY nettopo ./nettopo
COPY static ./static
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod -R a+rX /app && chmod 755 /usr/local/bin/docker-entrypoint.sh && mkdir /data

VOLUME /data
EXPOSE 5070
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:5070/', timeout=4)"]
ENTRYPOINT ["docker-entrypoint.sh"]
# chỉ chạy 1 tiến trình: lịch quét log và khóa ghi nằm trong tiến trình này
CMD ["python", "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "5070", "--no-access-log", "--log-level", "warning"]
