FROM golang:1.25-bookworm AS compile
WORKDIR /src
ADD --checksum=sha256:be6d0bd3696c3a13a35f02d3a0280b64319c67918b4501c5c3d87f96d000085c https://codeload.github.com/minio/minio/tar.gz/refs/tags/RELEASE.2025-10-15T17-29-55Z /tmp/src.tar.gz
RUN tar xzf /tmp/src.tar.gz --strip-components=1 && CGO_ENABLED=0 GOMAXPROCS=3 go build -trimpath -ldflags="-s -w" -o /bin/minio .
FROM python:3.13-slim
COPY --from=compile /bin/minio /usr/local/bin/minio
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENTRYPOINT ["/usr/local/bin/minio"]
