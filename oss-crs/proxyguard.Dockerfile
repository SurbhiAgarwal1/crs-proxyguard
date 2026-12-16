# Run phase module Dockerfile for OSS-CRS (`oss-crs run`)
FROM python:3.11-slim

ARG crs_version=0.1.0
LABEL org.opencontainers.image.title="crs-proxyguard" \
      org.opencontainers.image.version="${crs_version}"

# Install libCRS from the framework-provided build context when built via oss-crs
COPY --from=libcrs . /opt/libCRS
RUN /opt/libCRS/install.sh --cli

WORKDIR /opt/crs-proxyguard
COPY pyproject.toml ./
COPY crs ./crs
COPY configs ./configs

RUN pip install --no-cache-dir .

ENV PROXYGUARD_MODE="oss-crs"

ENTRYPOINT ["crs-proxyguard"]
CMD ["run", "--config", "/opt/crs-proxyguard/configs/default.yaml"]
