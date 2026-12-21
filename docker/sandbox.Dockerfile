# Runs model-written code + tests without network (reviewbench/sandbox.py, `build-natural --container`).
# Same Python and numpy as the machine that built the published datasets, so the test results stay comparable.
FROM python:3.11.9-slim
RUN pip install --no-cache-dir numpy==2.4.6
USER nobody
