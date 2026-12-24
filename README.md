# 自动构建 cloudflared 全架构容器镜像

把本目录放到一个 GitHub 仓库中即可。GitHub Actions 会定时读取
[cloudflare/cloudflared 官方 Releases](https://github.com/cloudflare/cloudflared/releases)，
选择最新稳定版，下载并校验官方 Linux 二进制，然后构建一个包含全部官方
Linux 架构的多架构镜像，推送到 GitHub Container Registry（GHCR）。

不需要 Docker Hub 账号或额外的 Repository Secrets，推送使用 Actions 自带的
`GITHUB_TOKEN`。

## 一、镜像包含哪些架构

Cloudflare 在 Release 中发布的是单独的 Linux 二进制，而不是现成的多架构镜像。
当前（2026-12-24 查询到的稳定版为
[`2026.12.2`](https://github.com/cloudflare/cloudflared/releases/tag/2026.12.2)）
共有以下 5 个：

| 官方 Release 资产 | 镜像平台（OCI Platform） | 说明 |
| --- | --- | --- |
| `cloudflared-linux-amd64` | `linux/amd64` | x86-64 |
| `cloudflared-linux-arm64` | `linux/arm64` | ARM64 / AArch64 |
| `cloudflared-linux-arm` | `linux/arm/v5` | 官方以 `GOARM=5` 构建 |
| `cloudflared-linux-armhf` | `linux/arm/v7` | 官方以 `GOARM=7` 构建 |
| `cloudflared-linux-386` | `linux/386` | 32 位 x86 |

ARM 版本的对应关系来自上游
[`.ci/scripts/linux/build-packages.sh`](https://github.com/cloudflare/cloudflared/blob/master/.ci/scripts/linux/build-packages.sh)：
`arm` 设置 `TARGET_ARM=5`，`armhf` 设置 `TARGET_ARM=7`。其中
`linux/arm/v5` 和 `linux/386` 不在官方 Distroless 基础镜像的支持范围内，
所以这里的运行时镜像使用 `scratch`，不依赖 Distroless。

范围说明：

- “全部架构”指**官方 Release 中实际提供的 Linux 可执行文件**。
- 官方目前没有发布 `ppc64le`、`s390x`、`riscv64` 等 Linux 资产，因此不会凭空构建。
- `cloudflared-fips-linux-amd64` 是单独的 FIPS 变体，不是额外架构，本方案未包含。
- Windows、macOS 的发布文件不是 Linux 容器平台，本方案忽略它们。
- 如果未来官方新增了未识别的 `cloudflared-linux-*` 二进制，脚本会**明确报错并停止发布**，
  不会悄悄生成缺少架构的镜像。届时按“扩展新架构”一节补充映射即可。
- 如果某个新版本暂时只上传了部分资产，或官方移除了映射中的某个资产，脚本同样会报错，
  不会把不完整的版本推成 `latest`；等资产补齐后下一次运行会自动继续。

## 二、启用步骤

1. 将本目录的文件提交到 GitHub 仓库的默认分支，至少保留：
   - [`.github/workflows/build-cloudflared.yml`](.github/workflows/build-cloudflared.yml)
   - [`.github/scripts/cloudflared_release.py`](.github/scripts/cloudflared_release.py)
   - [`Dockerfile`](Dockerfile)
   - [`.dockerignore`](.dockerignore)
   - [`tests/test_cloudflared_release.py`](tests/test_cloudflared_release.py)
2. 打开仓库的 **Actions → Build cloudflared images → Run workflow**。
   `version` 保持为空，`force` 不勾选，执行第一次发布。
3. 成功后镜像位于：

   ```text
   ghcr.io/<owner>/<repo>:<cloudflared-release-tag>
   ```

   例如仓库是 `https://github.com/Alice/cloudflared-images`，当前版本就是：

   ```text
   ghcr.io/alice/cloudflared-images:2026.12.2
   ```

   路径自动转为小写。`latest` 只在发布的版本等于当前官方稳定版时同步更新。
4. 若仓库或 GHCR Package 是私有的，拉取前先 `docker login ghcr.io`。
   如需公开拉取，在 Package 的 **Settings** 中把可见性改为 Public，并确认它关联到本仓库。

之后不用手工操作。工作流每 6 小时检查一次上游 Release；上游发布新稳定版后，
下一次计划运行会自动构建并推送新的版本标签和 `latest`。

> GitHub 的 `schedule` 使用 UTC，且高峰期可能延迟。Fork 仓库默认可能禁用定时工作流，
> 需要在 Actions 页面启用。需要立即发布时直接手动运行即可。

## 三、触发方式与版本规则

工作流支持两种触发：

| 触发 | 行为 |
| --- | --- |
| `schedule: "17 */6 * * *"` | 调用 GitHub Releases 的 `/releases/latest`，只选择最新**稳定版**，自动更新版本标签与 `latest` |
| 手动 `workflow_dispatch`，`version` 留空 | 与定时触发相同，选择当前最新稳定版 |
| 手动指定 `version`，例如 `2026.12.2` | 构建指定且确实存在的官方 Release；只有它恰好是当前最新稳定版时才更新 `latest` |
| 手动勾选 `force` | 即使版本已经完整发布，也重新构建并覆盖标签 |

版本号来自上游 API，不需要在仓库里硬编码或手动维护版本列表。手动指定预发布版本时
可以构建对应的版本标签，但不会更新 `latest`。

每次运行会：

1. 运行版本解析、校验和镜像索引相关单元测试。
2. 从官方 Releases API 解析目标版本，读取 GitHub 为每个资产提供的 SHA-256 `digest`，
   并确认映射中的 5 个 Linux 资产全部存在。
3. 如果该版本标签已经存在，先检查其镜像索引是否包含全部 5 个平台；只有
   版本标签（以及适用时的 `latest`）都完整才跳过构建。已有标签不完整时会自动重建。
4. 下载所有官方 Linux 二进制，按资产大小和 SHA-256 逐个校验；校验失败的 `.part`
   文件会被删除，不会进入构建上下文。
5. 用 Buildx 一次构建多架构镜像，推送到 GHCR。
6. 读取刚推送的 OCI 镜像索引，再次确认 5 个平台全部存在；然后通过 QEMU 对每个
   平台实际执行容器内的 `cloudflared version`，并检查输出包含目标版本号。
7. 生成并附带 SBOM 和 BuildKit SLSA provenance attestation。

同一时间只允许一个发布任务运行（`concurrency`），避免不同触发互相覆盖标签。

## 四、镜像内容与运行

运行时镜像基于 `scratch`，只包含：

- 官方 Release 的静态 `cloudflared` 二进制（上游构建信息显示 `CGO_ENABLED=0`）
- Alpine 提供的 CA 根证书（用于 HTTPS 校验）
- 最小 `/etc/passwd`、`/etc/group`，以及 `nonroot`（`65532:65532`）和 `root` 条目

不包含 shell、包管理器、编译工具或自动更新程序。镜像默认设置：

```text
USER 65532:65532
ENV  NO_AUTOUPDATE=true
ENTRYPOINT ["/usr/local/bin/cloudflared"]
CMD ["version"]
```

可以直接查看版本：

```bash
docker run --rm ghcr.io/OWNER/REPO:2026.12.2 version
```

作为 Cloudflare Tunnel 客户端运行（示例使用官方支持的 Token 方式）：

```bash
docker run -d \
  --name cloudflared \
  --restart unless-stopped \
  ghcr.io/OWNER/REPO:latest \
  tunnel run --token "$CLOUDFLARE_TUNNEL_TOKEN"
```

生产环境建议固定到明确的版本标签（例如 `:2026.12.2`），在验证后自行切换版本。
`latest` 会自动随着上游稳定版更新。

## 五、本地验证与构建

只需要 Python 3.9+；解析、下载和校验脚本没有第三方 Python 依赖。

```bash
python3 -m unittest discover -s tests -v

# 解析最新稳定版，生成 release.json
python3 .github/scripts/cloudflared_release.py resolve --output release.json

# 下载全部 Linux 二进制到 dist/，同时核对大小和 SHA-256
python3 .github/scripts/cloudflared_release.py download \
  --metadata release.json --directory dist
```

本机有 Docker Buildx 时，可以只加载当前主机的架构做本地快速验证：

```bash
docker buildx build \
  --platform linux/amd64 \
  --load \
  --tag cloudflared-local:test \
  --build-arg CLOUDFLARED_VERSION=2026.12.2 \
  --build-arg SOURCE_REPOSITORY=https://github.com/OWNER/REPO \
  .
docker run --rm cloudflared-local:test version
```

需要构建并推送完整多架构镜像时，在拥有对应 Registry 权限的环境执行：

```bash
docker buildx build \
  --platform linux/amd64,linux/arm64,linux/arm/v5,linux/arm/v7,linux/386 \
  --push \
  --tag ghcr.io/OWNER/REPO:2026.12.2 \
  --build-arg CLOUDFLARED_VERSION=2026.12.2 \
  --build-arg SOURCE_REPOSITORY=https://github.com/OWNER/REPO \
  .
```

## 六、扩展新架构与自定义

若未来上游增加新的 Linux 架构二进制：

1. 在 [`.github/scripts/cloudflared_release.py`](.github/scripts/cloudflared_release.py)
   的 `ASSET_PLATFORMS` 中加入“资产名 → OCI 平台”的映射。
2. 在 [`Dockerfile`](Dockerfile) 的 `case "${TARGETARCH}/${TARGETVARIANT}"` 中为同一目标平台
   增加对应的资产名。两条映射必须一致。
3. 更新单元测试中的预期平台列表，并在 Actions 中勾选 `force` 手动发布一次，
   使已有最新版本标签也包含新平台。

其他常见自定义位置：

- **修改镜像名或 Registry**：工作流 “Set image name and tags” 步骤中的 `image=`，
  以及登录步骤的 Registry、用户名和令牌。默认只使用 GHCR 与内置 Token。
- **修改检查频率**：调整工作流 `schedule` 的 cron 表达式。
- **固定 Alpine 基础镜像**：可将 `Dockerfile` 中的 `alpine:3.24` 改成带 digest 的引用；
  它只在构建阶段提取 CA 证书，不会进入最终运行时镜像。
- **升级 Actions**：工作流中的 Action 均固定到完整 commit SHA；升级时同时更新 SHA 与注释版本。

## 七、常见问题

**为什么运行时不用官方同款 Distroless？**  
`scratch` 同样足够运行静态 Go 二进制，而且能让 `linux/386`、`linux/arm/v5`
也得到真正的镜像；Distroless 的现成基础镜像不覆盖这些平台。

**检查 Dockerfile 或工作流语法需要什么工具？**  
可以用 `hadolint Dockerfile` 和
`actionlint .github/workflows/build-cloudflared.yml`。本目录交付前已通过这两项检查、
23 项 Python 单元测试，并用真实的 `2026.12.2` 发布数据完成 5 个资产的下载和哈希验证。

**为什么有时手动运行后提示没有重建？**  
该版本所有平台标签都已完整存在，这是防重复发布机制。确实需要重建时勾选 `force`。
