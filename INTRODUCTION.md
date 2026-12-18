# debian-rules-to-linyaps-rules 项目介绍

## 项目定位

`debian-rules-to-linyaps-rules` 是一套面向 Linyaps（玲珑）源码构建的 AI Agent + Skills 集合，用于分析项目源代码对应的 Debian 构建规则与构建资源（或直接分析源码构建配置），生成可重复构建的玲珑 `linglong.yaml` 构建配方。

- 产出为 `linglong.yaml`（含完整 `build:` 段、`buildext.apt.build_depends`/`depends`、common res 等），**不生成**二进制打包脚本 `pak_linyaps.sh`。
- 有 `debian/` 构建规则时走 **路径 A**（debian 规则分析）；无 `debian/` 时走 **路径 B**（源码 fallback 分析）。
- 输出写入 `output/linglong.yaml`（标准版）或 `CI_ll_<package_id>/linglong.yaml`（Multica 版工程目录），可手动修改并重复用于玲珑构建。
- 独立调试入口 `src2linyaps.debug` 可对已有工程打包出的 `.layer` 做解压、对照诊断、修复校验与重新指派打包；构建验证默认导出 UAB（`ll-builder export`，产物 `<id>_<version>_<arch>_main.uab`），`export_type=layer` 时导出 `.layer`。

## 支持输入与输出

### 输入

| 输入类型 | 形式 | 说明 |
|----------|------|------|
| 源码目录 + `debian/` | 目录路径 | 路径 A：分析 `debian/control`、`debian/rules`、`debian/changelog`、`debian/patches` 及资源文件 |
| 源码目录（无 `debian/`） | 目录路径 | 路径 B：按特征文件识别构建工具（cmake/meson/make/autotools）并提取编译参数 |
| 任务 CSV / JSON | 文件 | 多任务批量输入；CSV 显式字段 > 任务 JSON 的 `global` > `agent-config.json` 的 `global` > agent 默认值 |
| 源码包 URL | `src_url` | 直接进入路径 A/B；Multica 版支持仅提供 bare 包名时经 `linyaps-upstream-query` 查询补缺 |
| 已有 `.layer` + 问题描述 | `src2linyaps.debug` 参数 | 独立调试入口：诊断 build 规则、common res 缺失、依赖缺失、运行库丢失等问题 |

### 输出

- `linglong.yaml`：玲珑构建配方，含 `version`、`package`、`base`、`runtime`、`buildext.apt`、`command`、`build` 等字段。
- 源码构建工程（Multica 版）：`CI_ll_<package_id>/`（含 `linglong.yaml`、`config/build_info.yaml`，有补丁时含同级 `patches/` 目录）。
- 补丁迁移：`debian/patches` 中激活补丁经验证后复制到 `patches/`，并以 `patch -p1` 命令前置注入 `build:` 段。
- 自定义 deb 补齐（可选）：`download_custom_debs.sh` + `custom_debs_urls.conf` 复制到 `linglong.yaml` 同级目录。
- 调试构建验证产物（`src2linyaps.debug`）：默认 `<id>_<version>_<arch>_main.uab`；`export_type=layer` 时 `<id>_<version>_<arch>_binary.layer`。

## 环境与安装

### 宿主系统依赖

| 工具 | 使用方 | 用途 | 是否必需 |
|------|--------|------|----------|
| `python3` | 所有 `.py` 脚本及跨脚本编排 | 解析 / 生成 / 校验 | 必需 |
| `python3-yaml`、`python3-ruamel.yaml` | 脚本 | YAML 解析与生成 | 必需 |
| `apt-get` | `test-build-deps.sh` | `DEBIAN_FRONTEND=noninteractive apt-get build-dep --dry-run` 检测 `Build-Depends` 可用性（需 root） | 路径 A 必需 |
| `apt-cache` | `depends.py`、`resolve-runtime-deps.py` | 运行时依赖解析与 `apt-cache show` 存在性核验 | 路径 A 必需 |
| `quilt`、`patch` | `migrate-patches.py` | `quilt push -a` 验证补丁应用（容器内 `patch -p1` 所需 `patch` 包由生成脚本自动追加到 `build_depends`） | 补丁迁移时必需 |
| `git` | `linyaps-git-workflow`（仅 Multica） | clone / commit / push 工程仓库 | Multica 路径必需 |
| `ll-builder` | `src2linyaps.debug` | `extract` / `build` / `export` / `run` 验证 | 调试路径必需 |
| `linglong-bin`、`linglong-builder` | `src2linyaps.debug`、上层打包 | `ll-builder` 构建/导出/运行验证。实体系统（`统信桌面操作系统V25专业版` 或 `deepin 25`）安装：`sudo apt install linglong-builder`，或使用 Release 页面专用包（`linglong-bin=1.13.7-ziggy2 linglong-builder=1.13.7-ziggy2`，版本以 Release 页面为准） | 调试/打包时必需 |

安装示例（统信桌面操作系统V25专业版 / deepin 25）：

```bash
sudo apt update
sudo apt install python3-yaml python3-ruamel.yaml linglong-builder
# 或使用 Release 页面专用包
sudo apt install linglong-bin=1.13.7-ziggy2 linglong-builder=1.13.7-ziggy2
```

### 环境变量（Multica 版）

| 变量 | 必需 | 说明 |
|------|------|------|
| `LINYAPS_PROJECTS_GIT_REPO` | 是 | 打包脚本池 Git 仓库 SSH URL；缺失则 `init_repo`/`sync_projects_root` 阻断流程 |
| `LINYAPS_UPSTREAM_SRC_API_URL` | 包名查询模式 | 上游查询 API 端点，仅经会话环境变量注入，不落盘 |
| `MULTICA_ISSUE_TASK_ID` | 是 | 当前任务 issue 的 UUID，从平台上下文或 `multica issue get` 提取，贯穿所有子 skill |

### 安装 Agents

1. 通过 git clone 或下载 zip 包拉取仓库最新 Tag。
2. 将仓库内 `agents`、`skills` 目录资源安装到 AI 工具可读取的位置。
   - 建议通过 AI 协助安装：部分 AI 客户端使用的目录并不统一。
   - 符号链接 `.opencode/skills` → `../../skills/*` 供 OpenCode 读取。

## 快速开始

### 建议提示词

- `https://linux.apps.demo.com/download/demo.orig.tar.xz` 是一个开源项目源码包，`/path/to/your/sourceDebianRules` 是此项目的 debian 构建目录，帮我转换为玲珑构建配置文件 `linglong.yaml`
- `https://linux.apps.demo.com/download/demo.orig.tar.xz` 是一个开源项目源码包，帮我转换为玲珑构建配置文件 `linglong.yaml`

### Agent 触发方式

安装后由主 Agent 根据输入（目录 / CSV / JSON / 单包 URL / 包名）自动检测 `debian/` 存在性并选择路径 A 或 B，调度对应 skill 生成工程并完成校验。

### 直接调用子 skill 脚本示例

```bash
# 路径 A1：依赖可用性检测
bash skills/src2linyaps.debian.test-deps/scripts/test-build-deps.sh <project_path>

# 路径 A2：解析 debian/control + 查询运行时依赖
python3 skills/src2linyaps.debian.analyze-control/scripts/init-control.py \
  <control_file> \
  --blacklist skills/src2linyaps.debian.analyze-control/runtime-depends-blacklist.json

# 路径 A3：分析 rules / changelog / 资源
python3 skills/src2linyaps.debian.analyze-rules/scripts/analyze-rules.py \
  <project_path> <debian_path> [control_yaml]

# 路径 A4：生成 linglong.yaml
python3 skills/src2linyaps.debian.build-res-generate/scripts/generate-linglong-yaml.py \
  --control-info <control_info.yaml> \
  --build-section "<build_section>" \
  --build-tool <tool_type> \
  --build-args '<build_args_json>' \
  --extra-args '<extra_args_string>' \
  --package-version <baseline> \
  --output output/linglong.yaml

# 校验（强制）
python3 skills/src2linyaps.debian.build-res-generate/scripts/validate-linglong-yaml.py \
  output/linglong.yaml --build-tool <tool_type> --schema skills/config/linglong-schema.yaml
```

## Skills 能力介绍

| skill | 职责 |
|-------|------|
| `src2linyaps.debian.test-deps` | 读取 `debian/control` 的 `Build-Depends`，经 `apt-get build-dep --dry-run` 非交互式检测可用性，输出 `available_pkgs`/`missing_pkgs`。 |
| `src2linyaps.debian.analyze-control` | 解析 `debian/control`（多 Package 合并去重、处理 `|` 替代组），基于 apt 仓库解析运行时依赖，经 `package_exists()` 逐包核验存在性并过滤黑名单。 |
| `src2linyaps.debian.analyze-rules` | 分析 `debian/rules`、`debian/changelog`、`*.install`/`*.links`/`*.docs`/`*.manpages`、post 脚本，输出 `build_tool`/`build_args`/`baseline`/`resources`/`build_section`；LLM 语义分析 override 段补充 `extra_args`；`migrate-patches.py` 迁移补丁。 |
| `src2linyaps.debian.build-res-generate` | 合并 control 信息、build_section 与默认值生成 `linglong.yaml`；自动归一化 `${PREFIX}`、默认注入 clang、追加 `patch` 依赖、支持 `--custom-deb-urls` 自定义 deb 解压；`validate-linglong-yaml.py` 校验。 |
| `src2linyaps.source.detect-tool` | 扫描项目根目录特征文件，按优先级识别构建工具：`CMakeLists.txt`→cmake、`meson.build`→meson、`Makefile`/`GNUmakefile`→make、`configure`/`configure.ac`→autotools、无匹配→unknown。 |
| `src2linyaps.source.analyze-args` | 按构建工具类型提取编译参数及默认值（cmake `-D`、meson `-D`、make `DESTDIR`/`prefix`、autotools `--prefix` 等）。 |
| `src2linyaps.debug` | **唯一 user-invocable** 调试入口：阶段零拉取仓库并检测 binary/source 分流（binary 转交 binary init agent）；source 项目解压 layer → 对照诊断 → 调用内部 skills 修复 → 二次校验 → `ll-builder build`/`export`/`run` 验证（默认 UAB 导出，`export_type=layer` 可选 layer）→ 条件 Git 推送 → 指派 packer。 |
| `src2linyaps.constraints` | 共享构建约束与运行期操作契约的唯一权威（`${PREFIX}`、DESTDIR 黑名单、多包合并、存在性核验、校验契约、上下文效率），非功能入口。 |

除 `src2linyaps.debug` 外，其余子 skill 均 `user-invocable: false`，由主 Agent 按流程调度。

## 工作流程

### 标准版（`agents/debian-rules-to-linyaps.agent.md`）

1. **Phase 1 初始化**：载入 `agent-config.json`，校验并固化绝对路径，一次性载入 `src2linyaps.constraints`。
2. **Phase 2 路径选择**：用户显式指定构建规则目录优先；否则存在 `debian/` → 路径 A，不存在 → 路径 B。
3. **路径 A**：A1 `test-deps` → A2 `analyze-control` → A3 `analyze-rules`（含 A3.3 补丁迁移）→ A4 `build-res-generate`。
4. **路径 B**：B1 `detect-tool` → B2 `analyze-args` → B3 `generate-linglong-yaml.py`（默认值 fallback）。
5. **Phase 3 输出校验与写入**：`validate-linglong-yaml.py` 必须通过（退出码非 0 即终止），输出 `output/linglong.yaml`。

### Multica 版（`for-multica/agent.md`）

在标准流程基础上增加：

1. **issue 身份校验**：强制解析 `MULTICA_ISSUE_TASK_ID`（UUID）。
2. **Git 初始化**：验证 `LINYAPS_PROJECTS_GIT_REPO` clone 与推送权限。
3. **binary 分流**：Step 2 调 `dispatch_init`，`assigned: true` 则转交 binary init agent 并结束，不进入路径 A/B。
4. **上游补缺**：bare 包名经 `linyaps-upstream-query` 查询，既有字段优先、只补缺。
5. **Git 提交与指派**：校验通过后 `commit_and_push`，成功后 `assign_packer` 指派 `linyaps-packer-*`；校验失败跳过提交与指派。
6. **状态更新**：汇总成功/失败数，调 `update_issue_status` 更新 issue 状态（全部成功→审查完成 / 部分→部分完成 / 全失败→阻塞）。

## 可持续构建工程

标准版最终输出单个 `linglong.yaml`（写入 `output/linglong.yaml`）；Multica 版输出工程目录：

```text
CI_ll_<package_id>/
├── linglong.yaml          # 完整构建配方
├── config/
│   └── build_info.yaml
└── patches/               # 仅存在待迁移补丁时生成
    └── <patch files>
```

`linglong.yaml` 关键约束：

- 源码编译项目（cmake/meson/make/autotools）默认注入 clang：`export CC="clang"`/`export CXX="clang++"`，`build_depends` 追加 `clang`/`lld`/`ccache`，`depends` 追加 `libomp5`；`--no-clang` 关闭。
- 所有安装目录参数必须使用 `${PREFIX}`，禁止硬编码 `/usr`、`/usr/local`；生成阶段自动替换，校验阶段阻断残留。
- `DESTDIR=` 仅允许用于 make 工程，其他工具类型禁用。
- `build_depends` 条目自动剥离版本约束。
- 不生成 `sources:` 段（由用户或上层工具按需补充）。
- 版本 `baseline` 自动归一化为纯数字 4 段（如 `30.2.3+dfsg-3deepin1` → `30.2.3.0`）。

## 配置说明

`agent-config.json` 全局配置（标准版）：

```json
{
  "global": {
    "projects_root": "./src",
    "output_dir": "./output/${tag}",
    "data_dir": "./data/${tag}.log",
    "build_tmp_dir": "./build_cache",
    "src_dir": "./src",
    "base": "org.deepin.base/25.2.2",
    "runtime": "org.deepin.runtime.dtk/25.2.2",
    "architecture": "x86_64"
  },
  "extension": [
    { "id": "build_tool_patterns", "path": "skills/config/build-tool-patterns.yaml" },
    { "id": "debian_control_schema", "path": "skills/config/debian-control-schema.yaml" }
  ]
}
```

- `extension` 只做引用声明，各条目含 `id`/`description`/`path`，不内嵌内容表。
- Multica 版配置位于 `for-multica/agent-config.json`，额外包含 `init_repo_dir`、`pack_repo_dir`、`workspace`、`trusted_domains`、`assignment`（agent 列表与默认策略）等区段。
- 默认值权威来源：`skills/config/linglong-defaults.json`（base/runtime/architecture/version/command/build_section_fallback）。
- 校验 schema：`skills/config/linglong-schema.yaml`（顶级字段白名单 + 禁止字段路径）。
- 补丁配置：`skills/src2linyaps.debian.build-res-generate/build-section-blacklist.yaml`、`skills/src2linyaps.debian.analyze-control/runtime-depends-blacklist.json`。

## 相关文档

- [README](README.md)
- [主 Agent](agents/debian-rules-to-linyaps.agent.md)
- [Multica Agent](for-multica/agent.md)
- [示例配置](examples/agent-config.json)
- [src2linyaps.constraints SKILL](skills/src2linyaps.constraints/SKILL.md)
- [src2linyaps.debug SKILL](skills/src2linyaps.debug/SKILL.md)
- [binary 项目介绍](examples/binary.INTRODUCTION.md)
