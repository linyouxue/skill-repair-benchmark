FROM python:3.12-slim

WORKDIR /root
ENV SEISBENCH_CACHE_ROOT=/opt/seisbench-cache

# BenchFlow uses iptables to block agent egress and procps to stop agent processes before scoring.
RUN apt-get -o Acquire::Retries=3 update && \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends libxml2 libxslt1.1 iptables procps && \
    rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch && \
    python -m pip install --no-cache-dir 'setuptools<82' seisbench==0.10.2

# Store the weights in a shared read-only cache independent of the agent's HOME.
RUN python - <<'PY'
import seisbench
import seisbench.models as models

seisbench.use_backup_repository()
models.PhaseNet.from_pretrained("original")
models.DeepDenoiser.from_pretrained("original")
PY
RUN chmod -R a+rX "$SEISBENCH_CACHE_ROOT"

COPY data /root/data
CMD ["/bin/bash"]
