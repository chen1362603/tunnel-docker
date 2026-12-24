# Third-Party Notices

`cloudflared-docker` 是一个**非官方**项目，与 Cloudflare, Inc. 无关联，也未获得其认可或赞助。
本仓库自身的代码以 Apache License 2.0 提供，条款见仓库根目录的 [`LICENSE`](LICENSE)。

下面列出会随本项目构建的镜像一起分发的第三方组件。各组件的版权和许可证归其原作者所有；
本项目不修改这些第三方组件，也不对其授予额外保证。

## 1. cloudflared

- **组件**：cloudflared 官方 Linux Release 二进制
- **上游项目**：<https://github.com/cloudflare/cloudflared>
- **发布来源**：<https://github.com/cloudflare/cloudflared/releases>
- **版权**：Cloudflare, Inc. 及 cloudflared 贡献者
- **许可证**：Apache License 2.0
- **许可证副本**：[`third_party/cloudflared/LICENSE`](third_party/cloudflared/LICENSE)
- **镜像内位置**：`/usr/share/licenses/third-party/cloudflared/LICENSE`
- **修改情况**：无修改。工作流从官方 Release 下载对应架构和版本的二进制，按 GitHub API
  提供的 SHA-256 校验通过后，原样复制到镜像。

上游仓库根目录在 2026-12-24 核对时没有单独的 `NOTICE` 文件。若上游未来增加 `NOTICE`，
发布前应将其复制到本目录并加入镜像。cloudflared 二进制还包含其 Go 模块依赖，具体依赖和
许可证清单可参阅对应版本上游仓库的 `go.mod`、`go.sum` 以及各模块的许可证文件。

## 2. Alpine Linux ca-certificates（CA 证书包）

- **组件**：Alpine `ca-certificates` 软件包中的 `ca-certificates-bundle` 生成的 CA 证书
- **上游项目**：<https://gitlab.alpinelinux.org/alpine/ca-certificates>、
  <https://gitlab.alpinelinux.org/alpine/aports/-/tree/master/main/ca-certificates>
- **打包来源**：Docker 官方镜像 `alpine:latest` 中的 `ca-certificates` 包
- **版本**：随构建时的 `alpine:latest` 更新；编写本声明时为 `20261020`
- **许可证**：`MPL-2.0 AND MIT`，这是 Alpine APKBUILD 对该软件包的声明
- **版权**：Mozilla 及其贡献者；包内基于 MIT 的 `c_rehash` 组件版权为
  Timo Teräs `<timo.teras@iki.fi>`
- **许可证副本**：
  - [`third_party/alpine-ca-certificates/MPL-2.0.txt`](third_party/alpine-ca-certificates/MPL-2.0.txt)
  - [`third_party/alpine-ca-certificates/MIT.txt`](third_party/alpine-ca-certificates/MIT.txt)
- **镜像内位置**：`/etc/ssl/certs/ca-certificates.crt`，以及
  `/usr/share/licenses/third-party/alpine-ca-certificates/` 下的许可证副本

最终镜像只从构建阶段复制生成的 CA 证书文件 `/etc/ssl/certs/ca-certificates.crt`；
Alpine 的 shell、musl、apk 和其他打包文件不会进入运行时镜像。MIT 许可证一并保留，
用于完整记录 Alpine `ca-certificates` 软件包声明的许可条件。

## 镜像内的声明文件

每个由本项目构建的镜像均包含：

```text
/usr/share/doc/cloudflared-docker/LICENSE
/usr/share/doc/cloudflared-docker/THIRD_PARTY_NOTICES.md
/usr/share/licenses/third-party/cloudflared/LICENSE
/usr/share/licenses/third-party/alpine-ca-certificates/MPL-2.0.txt
/usr/share/licenses/third-party/alpine-ca-certificates/MIT.txt
```

本项目不使用 Cloudflare Logo 作为项目标识；README 中对 Cloudflare、cloudflared 名称的
引用仅用于说明上游来源和兼容性。Apache License 2.0 不授予任何 Cloudflare 商标或
品牌使用权。Cloudflare、cloudflared 等名称和商标归其各自权利人所有。
