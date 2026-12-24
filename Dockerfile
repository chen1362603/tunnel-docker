# syntax=docker/dockerfile:1

# Assemble the runtime root filesystem for each target platform. This stage is
# pinned to the builder's native platform so it works even for targets that
# have no usable Alpine base image (notably linux/arm/v5).
#
# Alpine is intentionally floating: alpine:latest is re-resolved on every build
# (the workflow also sets pull: true) so the newest stable release is used.
# hadolint ignore=DL3007
FROM --platform=$BUILDPLATFORM alpine:latest AS prepare

ARG TARGETARCH
ARG TARGETVARIANT

COPY dist/ /dist/

# Keep this asset map in sync with ASSET_PLATFORMS in
# .github/scripts/cloudflared_release.py. Upstream defines:
#   cloudflared-linux-arm   with GOARM=5 -> linux/arm/v5
#   cloudflared-linux-armhf with GOARM=7 -> linux/arm/v7
# The Alpine release floats, so do not pin an apk package version that could
# disappear from the current repository on the next upstream rebuild.
# hadolint ignore=DL3018
RUN apk add --no-cache ca-certificates \
 && mkdir -p /out/usr/local/bin /out/etc/ssl/certs \
 && cp /etc/ssl/certs/ca-certificates.crt /out/etc/ssl/certs/ca-certificates.crt \
 && printf '%s\n' \
      'root:x:0:0:root:/root:/sbin/nologin' \
      'nonroot:x:65532:65532:nonroot:/:/sbin/nologin' \
      > /out/etc/passwd \
 && printf '%s\n' \
      'root:x:0:' \
      'nonroot:x:65532:' \
      > /out/etc/group \
 && case "${TARGETARCH}/${TARGETVARIANT}" in \
        amd64/)          asset=cloudflared-linux-amd64 ;; \
        arm64/|arm64/v8) asset=cloudflared-linux-arm64 ;; \
        arm/v5)          asset=cloudflared-linux-arm ;; \
        arm/v7)          asset=cloudflared-linux-armhf ;; \
        386/)            asset=cloudflared-linux-386 ;; \
        *) echo "Unsupported target platform: ${TARGETARCH}/${TARGETVARIANT}" >&2; exit 1 ;; \
    esac \
 && test -s "/dist/${asset}" \
 && cp "/dist/${asset}" /out/usr/local/bin/cloudflared \
 && chmod 0755 /out/usr/local/bin/cloudflared

# The official Linux release binaries are static. Keep only the binary, CA
# bundle, and non-root account data; no shell or package manager is included.
FROM scratch

ARG CLOUDFLARED_VERSION
ARG SOURCE_REPOSITORY
ARG SOURCE_REVISION

LABEL org.opencontainers.image.title="cloudflared" \
      org.opencontainers.image.description="Cloudflare Tunnel client from the official upstream release binary" \
      org.opencontainers.image.url="https://github.com/cloudflare/cloudflared/releases" \
      org.opencontainers.image.source="${SOURCE_REPOSITORY}" \
      org.opencontainers.image.version="${CLOUDFLARED_VERSION}" \
      org.opencontainers.image.revision="${SOURCE_REVISION}" \
      org.opencontainers.image.licenses="Apache-2.0 AND MPL-2.0 AND MIT"

COPY --from=prepare /out/ /

# Ship the project license, attribution notices, and third-party license texts
# with every distributed image.
COPY LICENSE THIRD_PARTY_NOTICES.md /usr/share/doc/cloudflared-docker/
COPY third_party/ /usr/share/licenses/third-party/

# Match the upstream image's safe defaults: never self-update in place, and run
# as the numeric non-root UID/GID expected by Kubernetes runAsNonRoot checks.
ENV NO_AUTOUPDATE=true
USER 65532:65532

ENTRYPOINT ["/usr/local/bin/cloudflared"]
CMD ["version"]
