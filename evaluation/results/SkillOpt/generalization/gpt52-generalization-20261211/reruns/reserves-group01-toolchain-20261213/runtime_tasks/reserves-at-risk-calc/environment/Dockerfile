FROM ubuntu:24.04 AS runtime
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-openpyxl libreoffice-calc curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /root
RUN mkdir -p /root/data /root/output

COPY rar_xlsx_compat.py rar_xlsx_compat.pth /usr/lib/python3/dist-packages/
COPY check_rar_xlsx_compat.py /opt/check_rar_xlsx_compat.py

COPY --chmod=0755 uv-linux-aarch64 /root/.local/bin/uv
ENV PATH="/root/.local/bin:${PATH}"

FROM runtime AS task
COPY test-rar.xlsx gold-prices.xlsx /root/data/
