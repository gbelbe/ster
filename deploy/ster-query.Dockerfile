# syntax=docker/dockerfile:1
#
# ster-query: an MCP server and an API over one SPARQL endpoint (see docs/deploy/ster-query.md).
#
#   docker build -f deploy/ster-query.Dockerfile --build-arg STER_VERSION=0.108.0 -t ster-query .
#   docker run --rm -p 8080:8080 -e STER_ENDPOINT=https://store.example/sparql -e STER_TOKEN=dev ster-query
#
# The version is a build argument because the wheel takes it from a git tag (hatch-vcs) and the build context has
# no .git; without it the image is built as 0.0.0.

ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim AS build
ARG STER_VERSION=0.0.0
ENV SETUPTOOLS_SCM_PRETEND_VERSION=${STER_VERSION} \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /src
RUN pip install build
COPY pyproject.toml README.md LICENSE ./
COPY ster ./ster
COPY agent-app ./agent-app
RUN python -m build --wheel --outdir /dist

FROM python:${PYTHON_VERSION}-slim
ENV PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    STER_HOST=0.0.0.0
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin ster
COPY --from=build /dist/*.whl /tmp/wheels/
RUN pip install /tmp/wheels/*.whl && rm -rf /tmp/wheels
USER 10001
EXPOSE 8080
# The port is $PORT when the platform sets it (Cloud Run does), else 8080. The check opens the port: it needs no
# token and asks the endpoint nothing.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os, socket; socket.create_connection(('127.0.0.1', int(os.environ.get('PORT', '8080'))), 3).close()"]
CMD ["sh", "-c", "exec ster-query --port \"${PORT:-8080}\""]
