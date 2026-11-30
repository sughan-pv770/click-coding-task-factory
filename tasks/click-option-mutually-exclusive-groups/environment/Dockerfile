FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir --default-timeout=120 --retries=5 \
    flit-core==3.12.0 \
    pytest==8.4.1

WORKDIR /app

RUN git clone https://github.com/pallets/click.git /app \
    && git -C /app checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git config --system --add safe.directory /app \
    && pip install --no-cache-dir --no-build-isolation --no-deps -e /app

RUN useradd --create-home --shell /bin/bash agent \
    && chown -R agent:agent /app

USER agent
