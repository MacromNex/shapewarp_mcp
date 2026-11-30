FROM condaforge/miniforge3:24.11.3-2

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app

# Single env (/app/env): MCP server + job scripts (the job manager runs bare
# `python`, resolved via PATH). The scripts are pure Python/pandas and do not call
# the SHAPEwarp Rust binary, so it is not built.
RUN mamba create -y -p /app/env python=3.10 pip && mamba clean -afy
RUN /app/env/bin/pip install --no-cache-dir \
      fastmcp==2.14.1 "mcp<2" loguru click tqdm \
      pandas==2.3.3 numpy==2.2.6 scipy==1.15.3 matplotlib==3.10.8 seaborn scikit-learn

COPY --chmod=a+rX src/ ./src/
COPY --chmod=a+rX scripts/ ./scripts/
COPY --chmod=a+rX configs/ ./configs/
COPY --chmod=a+rX examples/ ./examples/

RUN mkdir -p /app/jobs /app/results /app/tmp \
    && chmod a+rwx /app/jobs /app/results /app/tmp

# src/server.py does `from scripts.<x> import ...`, which needs MCP_ROOT on sys.path.
ENV PYTHONPATH=/app
ENV HOME=/tmp \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    PATH=/app/env/bin:$PATH
ENTRYPOINT []
CMD ["/app/env/bin/python", "src/server.py"]
