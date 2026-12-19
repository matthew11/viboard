# syntax=docker/dockerfile:1

ARG BASE_IMAGE=debian:trixie-slim
FROM ${BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive
ENV HOME=/tmp/home

# Install the packaging tooling first, then let mk-build-deps resolve the
# Build-Depends from debian/control so the image stays in sync with the
# package metadata. Changing debian/control invalidates this layer.
COPY debian/control /tmp/build-deps/control
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential \
      ca-certificates \
      devscripts \
      equivs \
      fakeroot \
 && mk-build-deps --install --remove \
      --tool 'apt-get -y --no-install-recommends' \
      /tmp/build-deps/control \
 && rm -rf /var/lib/apt/lists/* /tmp/build-deps

COPY packaging/deb/build-in-container.sh /usr/local/bin/viboard-build-deb
RUN chmod 0755 /usr/local/bin/viboard-build-deb

WORKDIR /tmp

ENTRYPOINT ["/usr/local/bin/viboard-build-deb"]
