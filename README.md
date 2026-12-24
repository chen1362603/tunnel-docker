<div align="center">

<h1>☁️ tunnel-docker</h1>

<p><strong>让 cloudflared 全架构镜像，自动跟随官方发布。</strong></p>

<p>定时检查官方 Releases · 下载并校验二进制 · 一次构建 5 个 Linux 架构 · 自动推送到 GHCR</p>

<p>
  <a href="https://github.com/cloudflare/cloudflared/releases">
    <img src="https://img.shields.io/github/v/release/cloudflare/cloudflared?style=flat-square&label=%E5%BD%93%E5%89%8D%E7%A8%B3%E5%AE%9A%E7%89%88&color=F38020" alt="当前稳定版：cloudflared 上游最新稳定发布">
  </a>
  <img src="https://img.shields.io/badge/platforms-5%20Linux%20architectures-F38020?style=flat-square&logo=linux&logoColor=white" alt="5 Linux architectures">
  <img src="https://img.shields.io/badge/runtime-scratch%20%C2%B7%20non--root-0F172A?style=flat-square&logo=docker&logoColor=white" alt="scratch runtime, non-root">
  <img src="https://img.shields.io/badge/registry-GHCR-0F172A?style=flat-square&logo=github&logoColor=white" alt="GitHub Container Registry">
  <img src="https://img.shields.io/badge/automation-Actions%20%C2%B7%20every%206h-0F172A?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions every 6 hours">
</p>

<sub>上游官方二进制 · 无需自行编译 · 无需额外 Secrets</sub>

</div>

> [!WARNING]
> **非官方项目**：本项目与 Cloudflare, Inc. 无任何关联，也未获得其认可或赞助。Cloudflare、cloudflared 等名称和商标归其各自权利人所有。本仓库仅自动打包 Cloudflare 公开发布的二进制，不使用 Cloudflare Logo 作为项目标识。

> [!TIP]
> **想直接使用？** 先到 **Actions → Build tunnel-docker images → Run workflow** 手动运行一次。
> 之后工作流每 6 小时自动检查上游，发布新镜像标签、同步 `latest`，并为新的稳定版创建 `v<版本>` Git 标签和 GitHub Release，无需再手工操作。

> [!NOTE]
> 顶部的 **当前稳定版** 徽章会自动读取上游 Release 并显示最新稳定版本号；下方命令统一使用 `latest`，因此官方发布新版本后不需要修改这份 README。徽章为了可读性会带 `v` 前缀，Docker 标签和手动输入 `version` 时请去掉这个前缀。

## ✨ 为什么用这个项目

| | 能力 | 说明 |
| :---: | :--- | :--- |
| ⚡ | **自动跟随上游** | 直接读取官方 Releases API；上游发布新稳定版后，下一次定时运行自动构建镜像、更新 `latest`，并创建 GitHub Release 与 Git 标签。 |
| 🧩 | **真·全架构** | `amd64`、`arm64`、`arm/v5`、`arm/v7`、`386` 一次构建，以单个多架构镜像索引交付。 |
| 🛡️ | **逐资产校验** | 必须找齐全部 5 个 Linux 资产；逐个核对大小与 GitHub 提供的 SHA-256，并生成 SBOM 与 provenance。 |
| 🪶 | **极简运行时** | 基于 `scratch`，只保留静态二进制、CA 根证书、用户数据和许可证文本；没有 shell、包管理器或自动更新程序。 |
| 🔁 | **防重复、防残缺** | 版本标签与 `latest` 都完整才跳过；索引缺少任一平台会自动重建，也可用 `force` 强制发布。 |
| 🔐 | **零额外密钥** | 使用 Actions 内置的 `GITHUB_TOKEN` 推送 GHCR，不需要 Docker Hub 账号或 PAT。 |

## 🚀 快速开始

### ① 把项目放到默认分支

至少保留以下文件：

- [`.github/workflows/build-cloudflared.yml`](.github/workflows/build-cloudflared.yml)
- [`.github/scripts/cloudflared_release.py`](.github/scripts/cloudflared_release.py)
- [`Dockerfile`](Dockerfile) 与 [`.dockerignore`](.dockerignore)
- [`tests/test_cloudflared_release.py`](tests/test_cloudflared_release.py)

### ② 手动触发第一次发布

打开仓库的 **Actions → Build tunnel-docker images → Run workflow**，保持：

- `version`：留空（自动选择当前最新稳定版）
- `force`：不勾选

首次镜像验证成功后，工作流还会自动创建对应的 GitHub Release 与 `v<版本>` Git 标签。

### ③ 拉取镜像

本仓库发布到：

```text
ghcr.io/chen1362603/tunnel-docker:<cloudflared-version>
ghcr.io/chen1362603/tunnel-docker:latest
```

直接拉取当前稳定版：

```bash
docker pull ghcr.io/chen1362603/tunnel-docker:latest
```

需要固定版本时，把 `latest` 替换为顶部徽章显示的版本号（不含前缀 `v`）：

```bash
docker pull ghcr.io/chen1362603/tunnel-docker:<cloudflared-version>
```

镜像路径由仓库名自动生成并转为小写；Fork 后无需修改，会发布到 Fork 自己的命名空间。

> [!NOTE]
> GHCR Package 默认可能为私有。公开拉取前，可在 Package 的 **Settings** 中把可见性改为 Public；私有包需要先执行 `docker login ghcr.io`。

## 🧩 镜像架构

Cloudflare 在 Release 中提供的是单独的 Linux 二进制，而不是现成的多架构镜像。本方案从每个版本中收集全部 5 个：

| 镜像平台 | CPU 架构 | 官方 Release 资产 | 上游构建参数 |
| :--- | :--- | :--- | :--- |
| **`linux/amd64`** | x86-64 | `cloudflared-linux-amd64` | `GOARCH=amd64` |
| **`linux/arm64`** | ARM64 / AArch64 | `cloudflared-linux-arm64` | `GOARCH=arm64` |
| **`linux/arm/v5`** | ARM 32 位，软浮点 | `cloudflared-linux-arm` | `GOARM=5` |
| **`linux/arm/v7`** | ARM 32 位，硬浮点 | `cloudflared-linux-armhf` | `GOARM=7` |
| **`linux/386`** | x86 32 位 | `cloudflared-linux-386` | `GOARCH=386` |

ARM 版本的对应关系来自上游 [`.ci/scripts/linux/build-packages.sh`](https://github.com/cloudflare/cloudflared/blob/master/.ci/scripts/linux/build-packages.sh)：`arm` 设置 `TARGET_ARM=5`，`armhf` 设置 `TARGET_ARM=7`。由于 `linux/arm/v5` 和 `linux/386` 不在官方 Distroless 基础镜像的支持范围内，这里改用 `scratch` 作为运行时基础镜像。

> [!NOTE]
> 这里的“全部架构”指 **官方 Release 实际提供的 Linux 二进制**。上游目前没有发布 `ppc64le`、`s390x`、`riscv64` 等 Linux 资产，因此本项目不会凭空构建。

<details>
<summary><b>📌 查看架构范围与边界说明</b></summary>

<br/>

- `cloudflared-fips-linux-amd64` 是单独的 FIPS 变体，不是额外架构，本方案未包含。
- Windows、macOS 的发布文件不是 Linux 容器平台，本方案会忽略它们。
- 如果未来官方新增未识别的 `cloudflared-linux-*` 二进制，脚本会**明确报错并停止发布**，不会悄悄生成缺少架构的镜像。按[扩展新架构](#-扩展新架构与自定义)补充映射即可。
- 如果某个新版本暂时只上传了部分资产，或官方移除了映射中的某个资产，脚本同样会报错，不会把不完整的版本推成 `latest`。等资产补齐后，下一次运行会自动继续。

</details>

## 🔁 自动化流程

```mermaid
flowchart TD
    A["⏰ 定时触发 / 手动触发"] --> B["🔎 查询官方 Releases API<br/>确认 5 个 Linux 资产齐全"]
    B --> C{"版本标签<br/>已完整发布？"}
    C -- "是" --> D["⏭️ 跳过，不重复构建"]
    C -- "否" --> E["⬇️ 下载官方 Linux 二进制"]
    E --> F["🔐 校验资产大小与 SHA-256"]
    F --> G["🏗️ Buildx 构建 5 架构镜像"]
    G --> H["📦 推送到 GHCR<br/>版本标签 + latest"]
    H --> I["✅ 校验 OCI 索引<br/>QEMU 逐架构运行 version"]
    I --> J["📋 附带 SBOM 与 provenance"]
    J --> K["🏷️ 创建 v版本 Git 标签<br/>与 GitHub Release"]
    D -.-> K

    classDef hot fill:#F38020,stroke:#D4600A,color:#ffffff;
    classDef cool fill:#0F172A,stroke:#0F172A,color:#ffffff;
    classDef ok fill:#16A34A,stroke:#15803D,color:#ffffff;

    class A,G,H,K hot;
    class B,E,F cool;
    class D,I,J ok;
```

同一时间只允许一个发布任务运行（`concurrency`），避免不同触发互相覆盖标签。

## 🎛️ 触发方式与标签规则

### 🏷️ 镜像标签

| 标签 | 含义 |
| :--- | :--- |
| `:<cloudflared-version>` | 精确锁定某个上游版本；版本号取顶部“当前稳定版”徽章显示的值（去掉前缀 `v`），或任意历史 Release 标签。 |
| `:latest` | 当前官方最新稳定版的别名，随新稳定版自动前移。 |

### 🏷️ Git 标签与 GitHub Release

每次上游出现新的**最新稳定版**，并且对应多架构镜像验证成功后，工作流会自动：

| 项目 | 规则 |
| :--- | :--- |
| Git 标签 | 创建 `v<cloudflared-version>`，例如 `v2026.12.2`，指向执行该次成功构建的提交 |
| GitHub Release | 使用同一标签，标题为 `cloudflared <version>`，并标记为 Latest |
| Release Notes | 包含上游 Release 链接、GHCR 镜像、支持平台、校验与测试结果，以及非官方声明 |
| 幂等性 | Release 已存在时跳过，不修改历史版本；若上次镜像成功但 Release 创建失败，下一次运行会重新验证镜像并补建 |

> [!NOTE]
> Git 标签使用 `v` 前缀，Docker 镜像标签不带 `v`。例如 Git 标签 `v2026.12.2` 对应镜像标签 `:2026.12.2`。

### 🎮 触发方式

| 触发 | 行为 |
| :--- | :--- |
| `schedule: "17 */6 * * *"` | 每 6 小时调用 GitHub Releases 的 `/releases/latest`，只选择最新**稳定版**，更新镜像标签与 `latest`，并创建 Git 标签和 GitHub Release。 |
| 手动 `workflow_dispatch`，`version` 留空 | 与定时触发相同，选择当前最新稳定版。 |
| 手动指定 `version`，例如顶部徽章显示的版本号（去掉前缀 `v`） | 构建指定且确实存在的官方 Release；只有它恰好是当前最新稳定版时才更新 `latest` 并创建 Git 标签与 GitHub Release。 |
| 手动勾选 `force` | 即使版本已经完整发布，也重新构建并覆盖镜像标签；已存在的 Git 标签与 GitHub Release 保持不变。 |

> [!IMPORTANT]
> `latest`、Git 标签和 GitHub Release 只在发布的版本等于官方当前最新稳定版时创建或更新。手动构建旧版本或预发布版本只会生成对应的镜像标签，不会移动 `latest`，也不会创建 Git 标签或 GitHub Release。

版本号完全来自上游 API，不需要在仓库里硬编码或手动维护版本列表。

每次运行会自动完成：

1. 运行版本解析、校验和镜像索引相关单元测试。
2. 解析目标版本，读取 GitHub 为每个资产提供的 SHA-256 `digest`，并确认映射中的 5 个 Linux 资产全部存在。
3. 若标签已存在，检查镜像索引是否包含全部 5 个平台；版本标签（以及适用时的 `latest`）都完整才跳过，否则自动重建。
4. 下载官方二进制，按大小与 SHA-256 逐个校验；校验失败的 `.part` 文件会被删除，不会进入构建上下文。
5. 用 Buildx 一次构建多架构镜像并推送到 GHCR，同时生成 SBOM 和 BuildKit SLSA provenance attestation。
6. 读取刚推送的 OCI 索引，再次确认 5 个平台全部存在；再用 QEMU 对每个平台实际执行 `cloudflared version`，检查输出包含目标版本号。
7. 若目标是当前最新稳定版且尚无 Release，则在当前提交创建 `v<版本>` Git 标签与 GitHub Release；已有 Release 不会重复创建或修改。

## 🐳 镜像内容与运行

运行时镜像基于 **`scratch`**，只保留以下内容：

- 📦 官方 Release 的静态 `cloudflared` 二进制（上游构建信息显示 `CGO_ENABLED=0`）
- 🔐 Alpine 提供的 CA 根证书，用于 HTTPS 证书校验
- 👤 最小化的 `/etc/passwd`、`/etc/group`，包含 `nonroot`（`65532:65532`）和 `root`
- 📜 项目与第三方许可证、版权声明文本，用于满足再分发时的署名和许可证要求

不包含 shell、包管理器、编译工具或自动更新程序。镜像默认设置：

| 配置 | 默认值 | 说明 |
| :--- | :--- | :--- |
| 运行用户 | `65532:65532`（`nonroot`） | 满足 Kubernetes `runAsNonRoot` 等非 root 要求 |
| 自动更新 | `NO_AUTOUPDATE=true` | 不在容器内自更新，版本由镜像标签控制 |
| Entrypoint | `/usr/local/bin/cloudflared` | 直接执行官方二进制 |
| 默认命令 | `version` | 无参数运行时打印版本后退出 |

### 查看版本

```bash
docker run --rm ghcr.io/chen1362603/tunnel-docker:latest version
```

### 运行 Cloudflare Tunnel

使用官方支持的 Token 方式：

```bash
docker run -d \
  --name cloudflared \
  --restart unless-stopped \
  ghcr.io/chen1362603/tunnel-docker:latest \
  tunnel run --token "$CLOUDFLARE_TUNNEL_TOKEN"
```

生产环境建议固定到明确的版本标签，验证后再自行切换版本；版本号以顶部徽章显示的当前稳定版为准，并去掉前缀 `v`。

<details>
<summary><b>🐋 Docker Compose 示例</b></summary>

<br/>

```yaml
services:
  cloudflared:
    image: ghcr.io/chen1362603/tunnel-docker:latest
    container_name: cloudflared
    restart: unless-stopped
    command: tunnel run --token ${CLOUDFLARE_TUNNEL_TOKEN}
```

在 `.env` 中设置 `CLOUDFLARE_TUNNEL_TOKEN=...` 后执行 `docker compose up -d`。请勿把包含 Token 的 `.env` 提交到仓库。

</details>

## 🧪 本地验证与构建

解析、下载和校验脚本只需要 **Python 3.9+**，没有第三方依赖：

```bash
# 运行单元测试
python3 -m unittest discover -s tests -v

# 解析最新稳定版，生成 release.json
python3 .github/scripts/cloudflared_release.py resolve --output release.json

# 下载全部 Linux 二进制到 dist/，同时核对大小和 SHA-256
python3 .github/scripts/cloudflared_release.py download \
  --metadata release.json --directory dist
```

<details>
<summary><b>🐳 使用 Docker Buildx 本地构建</b></summary>

<br/>

本机有 Docker Buildx 时，可以只加载当前主机架构做快速验证：

```bash
# 承接上一节：从刚解析出的 release.json 读取最新稳定版本号
VERSION="$(python3 -c 'import json; print(json.load(open("release.json", encoding="utf-8"))["version"])')"

docker buildx build \
  --pull \
  --platform linux/amd64 \
  --load \
  --tag cloudflared-local:test \
  --build-arg CLOUDFLARED_VERSION="${VERSION}" \
  --build-arg SOURCE_REPOSITORY=https://github.com/chen1362603/tunnel-docker \
  .
docker run --rm cloudflared-local:test version
```

构建并推送完整多架构镜像（需要对应 Registry 的写权限）：

```bash
# 如果已在同一终端执行上面的 VERSION 赋值，可跳过这一行
VERSION="$(python3 -c 'import json; print(json.load(open("release.json", encoding="utf-8"))["version"])')"

docker buildx build \
  --pull \
  --platform linux/amd64,linux/arm64,linux/arm/v5,linux/arm/v7,linux/386 \
  --push \
  --tag "ghcr.io/chen1362603/tunnel-docker:${VERSION}" \
  --build-arg CLOUDFLARED_VERSION="${VERSION}" \
  --build-arg SOURCE_REPOSITORY=https://github.com/chen1362603/tunnel-docker \
  .
```

</details>

## 🧭 扩展新架构与自定义

若未来上游增加新的 Linux 架构二进制：

1. 在 [`.github/scripts/cloudflared_release.py`](.github/scripts/cloudflared_release.py) 的 `ASSET_PLATFORMS` 中加入“资产名 → OCI 平台”的映射。
2. 在 [`Dockerfile`](Dockerfile) 的 `case "${TARGETARCH}/${TARGETVARIANT}"` 中为同一目标平台增加对应的资产名。两条映射必须一致。
3. 更新单元测试中的预期平台列表，然后在 Actions 中勾选 `force` 手动发布一次，让已有最新版本标签也包含新平台。

其他常见自定义：

| 想修改什么 | 修改位置 |
| :--- | :--- |
| 镜像名或 Registry | 工作流 “Set image name and tags” 中的 `image=`，以及登录步骤的 Registry、用户名和令牌。默认仅使用 GHCR 与内置 Token。 |
| 检查频率 | 工作流 `schedule` 的 cron 表达式（GitHub cron 使用 UTC）。 |
| Alpine 基础镜像 | `Dockerfile` 使用 `alpine:latest`，工作流通过 `pull: true` 在每次构建时重新解析最新稳定版；如需完全可复现，可改为固定版本或 digest。它只在构建阶段提取 CA 证书，不会进入最终运行时镜像。 |
| 升级 Actions | 工作流中的 Action 固定到完整 commit SHA；升级时同时更新 SHA 与注释版本。 |

## 📜 许可证与第三方声明

本项目自身的代码采用 [Apache License 2.0](LICENSE)。镜像中包含的第三方组件保留各自的版权和许可证：

| 内容 | 许可证 | 来源与说明 |
| :--- | :--- | :--- |
| 本项目代码 | Apache-2.0 | 工作流、脚本、Dockerfile、测试与文档；完整条款见 [`LICENSE`](LICENSE) |
| cloudflared 二进制 | Apache-2.0 | 直接使用 Cloudflare 官方 Release 资产，不修改二进制；版权归 Cloudflare, Inc. 及贡献者 |
| Alpine CA 证书包 | MPL-2.0 AND MIT | 仅从构建阶段复制生成的 `ca-certificates.crt`，不随镜像分发 Alpine 的其他文件 |

完整的来源、版权和许可证说明见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)，许可证原文位于 [`third_party/`](third_party/)。每个镜像还会把声明文件放在：

```text
/usr/share/doc/tunnel-docker/LICENSE
/usr/share/doc/tunnel-docker/THIRD_PARTY_NOTICES.md
/usr/share/licenses/third-party/cloudflared/LICENSE
/usr/share/licenses/third-party/alpine-ca-certificates/MPL-2.0.txt
/usr/share/licenses/third-party/alpine-ca-certificates/MIT.txt
```

Apache-2.0 允许再分发并附有许可证和声明义务，但**不会授予 Cloudflare 商标或 Logo 使用权**。本项目仅以文字方式指代上游产品及其兼容性，不代表 Cloudflare 官方或得到其背书。

## 💡 常见问题

<details>
<summary><b>为什么运行时不用官方同款 Distroless？</b></summary>

<br/>

`scratch` 同样足够运行静态 Go 二进制，而且能让 `linux/386`、`linux/arm/v5` 也得到真正的镜像；Distroless 的现成基础镜像不覆盖这些平台。

</details>

<details>
<summary><b>为什么手动运行后提示没有重建？</b></summary>

<br/>

该版本的所有平台标签都已完整存在，这是防重复发布机制。确实需要重建时，手动运行并勾选 `force` 即可。

</details>

<details>
<summary><b>为什么 README 不写死当前版本号？</b></summary>

<br/>

顶部的“当前稳定版”徽章由 shields.io 读取 cloudflared 官方 Release 动态生成。官方发布新稳定版后，徽章会自动显示新版本号（去掉 shields 添加的前缀 `v` 即为 Docker 标签）；镜像命令使用 `latest`，本地构建则从解析出的 `release.json` 读取版本号，因此不会产生过期的文档。

</details>

<details>
<summary><b>为什么 Alpine 使用 latest，而其他依赖尽量固定？</b></summary>

<br/>

Alpine 只出现在构建阶段，用于安装 `ca-certificates` 并提取 CA 根证书；最终镜像是 `scratch`，不会带入 Alpine 的 libc、shell 或 apk。因此这里特意使用 `alpine:latest`，让每次构建自动采用最新稳定版。工作流设置了 `pull: true`，本地示例使用 `--pull`，即使 GHA 构建缓存仍然存在，也会重新解析 Docker Hub 上 `alpine:latest` 的最新镜像摘要。代价是上游跨大版本时构建行为可能变化；如果未来更重视可复现性，可以改回 `alpine:3.25` 或 digest。

</details>

<details>
<summary><b>项目经过了哪些验证？</b></summary>

<br/>

- ✅ **27 项 Python 单元测试**全部通过
- ✅ `actionlint` + ShellCheck 检查工作流通过
- ✅ `hadolint` 检查 Dockerfile 通过
- ✅ 使用真实官方 Release 数据，5 个资产的下载、大小与 SHA-256 全部校验通过
- ✅ 官方 ARM 资产确认分别为 `GOARM=5`、`GOARM=7`，全部二进制为 `CGO_ENABLED=0` 静态构建

</details>

---

<div align="center">

<sub>本项目为非官方项目，与 Cloudflare, Inc. 无关联，也未获其认可或赞助。<br/>
仅自动打包官方公开发布的二进制；Cloudflare、cloudflared 等商标归其各自权利人所有。<br/>
Built with ❤️ for self-hosters.</sub>

</div>
