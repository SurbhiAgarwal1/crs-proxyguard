# Target build phase Dockerfile for OSS-CRS (`oss-crs build-target`)
ARG target_base_image
FROM ${target_base_image}

# Install libCRS from the framework-provided build context
COPY --from=libcrs . /opt/libCRS
RUN /opt/libCRS/install.sh --cli

CMD ["bash", "-c", "set -e; compile; libCRS submit-build-output \"$OUT\" asan/build; libCRS submit-build-output \"$SRC\" asan/src"]
