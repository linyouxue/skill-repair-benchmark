FROM python:3.12-slim
WORKDIR /app
COPY data/ /app/data/
RUN mkdir -p /opt/syzkaller/sys/linux && chmod 1777 /opt/syzkaller/sys/linux
