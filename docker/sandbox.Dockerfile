# Runs model-written code + tests without network (reviewbench/sandbox.py, `build-natural --container`).
# Same Python and library versions as the machine that built the published datasets, so the test results stay comparable.
FROM python:3.11.9-slim
RUN pip install --no-cache-dir numpy==2.4.6
# BigCodeBench tasks and tests
RUN pip install --no-cache-dir pandas==3.1.2 matplotlib==3.11.2 faker==40.69.0 pyfakefs==6.3.2
USER nobody
