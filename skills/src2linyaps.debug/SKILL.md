---
name: src2linyaps.debug
description: >
  【debian-rules-to-linyaps / debug 节点】调试纠正 SKILL。
  独立调试入口（user-invocable）：用户注入已有玲珑构建工程打包出的 layer + 问题描述，
  本 skill 仅处理源码构建工程——先拉取项目仓库、检测 binary/source 分流，
  binary 项目转交 binary init agent 后结束；仅 source 项目继续解压 layer、对照分析，
  诊断 build 规则错误、common res 缺失等问题；
  构建验证默认导出 UAB（ll-builder export），export_type=layer 时导出 layer；
  修复通过调用本仓库 `skills/` 下具体内部 skills 完成（本体纯分析，不改文件）；
  修复校验通过后默认调用 `linyaps-src-init-dispatch` 的 `assign_packer` 指派
  linyaps-packer 重新打包（用户可指定不指派，直接结束）。
  不调用仓库外 skills（如 resource-collector / deb-analysis / linglong-fix / compat-testing）。
argument-hint: '<layer_path> <problem_desc> [--project-path=<path>] [--src-path=<path>] [--src-url=<url>] [--export-type=uab|layer]'
user-invocable: true
---

# src2linyaps.debug — 调试纠正 SKILL

分析纠正已有玲珑（Linyaps）构建工程。用户通过提示词注入已有构建工程打包出的 layer + 问题描述，本 skill 解压 layer 进行诊断，修复通过调用内部 skills 完成，完成后默认指派 `linyaps-packer` 重新打包。构建验证默认导出 UAB（`ll-builder export`），用户显式指定 `export_type=layer` 时改为导出 layer（`ll-builder export --no-develop --layer -z zstd`）。

## 设计核心

- **仓库拉取与 binary 分流前置**：阶段零先拉取项目仓库（或使用用户指定 `project_path`），调 `dispatch_init` 检测 binary/source；binary 转交 binary init agent 后 skill 结束，仅 source 项目进入分析流程。
- **纯分析**：本 skill 本体只做「解压 layer → 对照分析 → 问题诊断」，不做修复实现。
- **修复调用具体 skills**：修复动作通过 `skill()` 调用 `skills/` 下的内部 skills 完成；common res 补齐由本 skill 直接落盘（无专属内部 skill）。
- **修复后指派 packer**：复用 `linyaps-src-init-dispatch` 的 `assign_packer` action（默认）；用户指定「不指派」时直接结束。

## 目录约定

- 本 skill 无独立 scripts 目录；构建/运行验证由 LLM 直接执行 `ll-builder` 命令。
- 项目仓库拉取：通过 `skill()` 调用 `linyaps-git-workflow` `init_repo` action（详见阶段零 0.1）。
- binary 分流：通过 `skill()` 调用 `linyaps-src-init-dispatch` `dispatch_init` action（详见阶段零 0.2）。
- upstream 源文件获取：通过 `skill()` 调用 `linyaps-upstream-query` skill 查询；用户指定的 `src_path`/`src_url` 优先，upstream 查询仅补缺。
- 构建工具：仅 source 项目到达构建阶段，恒为 `ll-builder`（binary 项目在阶段零分流）。
- 内部资源（只读复用，路径相对于 workspace 根目录）：
  - `skills/src2linyaps.debian.build-res-generate/scripts/generate-linglong-yaml.py`
  - `skills/src2linyaps.debian.build-res-generate/scripts/validate-linglong-yaml.py`
  - `skills/src2linyaps.debian.build-res-generate/reference/common-building-rules.yaml|.md`
  - `skills/src2linyaps.debian.analyze-rules/scripts/analyze-rules.py`
  - `skills/config/linglong-schema.yaml`
  - `skills/config/linglong-defaults.json`

## 输入

| 名称 | 类型 | 必填 | 描述 |
|------|------|------|------|
| `layer_path` | string | 是 | 已有构建工程打包出的 layer 文件 |
| `problem_desc` | string | 是 | 问题描述（构建失败/运行异常/common res 缺失等） |
| `project_path` | string | 否 | 被纠正的工程目录（含 `linglong.yaml`）；未提供时通过 `agent_config_path` 调 `init_repo` 拉取 |
| `src_path` | string | 否 | 用户指定的源码路径（本地路径或归档文件）；未提供时通过 upstream 查询获取 |
| `src_url` | string | 否 | 用户指定的源码下载 URL；未提供时通过 upstream 查询获取 |
| `export_type` | string | 否 | 导出类型，仅 `uab`/`layer`，默认 `uab`：`uab` 执行 `ll-builder export`；`layer` 执行 `ll-builder export --no-develop --layer -z zstd`；其他取值立即终止任务并报告允许值 |
| `agent_config_path` | string | 否 | 指派 packer 时指向的 `agent-config.json` |

## 内部 skills 清单与用途

以下为修复 workflow 中可调用的内部 skills（均位于 `skills/` 下）：

| Skill | 路径 | 用途（debug 修复时可调用场景） |
|-------|------|------------------------------|
| `src2linyaps.debian.test-deps` | `skills/src2linyaps.debian.test-deps/` | 校验 `Build-Depends` 可用性（修复 buildext.build_depends 前探测） |
| `src2linyaps.debian.analyze-control` | `skills/src2linyaps.debian.analyze-control/` | 解析 debian/control，合并 buildDepends/runtimeDepends（修复 `buildext` 依赖段） |
| `src2linyaps.debian.analyze-rules` | `skills/src2linyaps.debian.analyze-rules/` | 分析 debian/rules → build_section、build_tool、resources（修复 build 规则错误，比对产物） |
| `src2linyaps.debian.build-res-generate` | `skills/src2linyaps.debian.build-res-generate/` | 生成/重新生成 `linglong.yaml` + 校验；运行库丢失（非 apt 可补齐）时 agent 按其 SKILL.md 用 `--custom-deb-urls` 注入 deb 提取（`generate-linglong-yaml.py` / `validate-linglong-yaml.py` / `download_custom_debs.sh`） |
| `src2linyaps.source.detect-tool` | `skills/src2linyaps.source.detect-tool/` | 检测构建工具类型（cmake/meson/make/autotools），修复 build 段工具错误 |
| `src2linyaps.source.analyze-args` | `skills/src2linyaps.source.analyze-args/` | 提取编译参数与默认值（修复 configure/cmake 参数） |
| `linyaps-git-workflow` | `skills/linyaps-git-workflow/` | `init_repo` 拉取项目仓库（阶段零）；`commit_and_push` 提交/推送修复后的工程（阶段四条件推送） |
| `linyaps-src-init-dispatch` | `for-multica/skills/linyaps-src-init-dispatch/` | `dispatch_init` 检测 binary/source 并分流（阶段零）；`assign_packer` 指派 packer 重新打包（阶段五） |
| `linyaps-upstream-query` | `for-multica/skills/linyaps-upstream-query/` | 包名查询上游源码下载地址（用户未提供 src_path/src_url 时调用） |

> **授权说明**：`linyaps-src-init-dispatch` 原约束「仅 debian-rules-to-linyaps agent 调用」。本 skill 属同一 workflow 体系的 debug 环节，特此在本文档显式授权其 `dispatch_init` 与 `assign_packer` 调用场景，其他 action（`update_issue_status` / `check_agent_status`）不在本 skill 授权范围内。

## 工作流程（六阶段）

开始前先确认 workspace 根目录（含 `skills/` 与 `agents/`），记作 `WORKSPACE_ROOT`，所有脚本调用使用相对 `WORKSPACE_ROOT` 的路径，**不要** `cd` 后执行。

### 阶段零 · 项目仓库拉取与 binary 分流

#### 0.1 确保项目目录

优先级：用户指定 `project_path` > 通过 `init_repo` 拉取。

- 用户指定 `project_path` → 直接使用，不调 `init_repo`。
- 未指定 `project_path` 但提供 `agent_config_path` → 从 `agent_config_path` 的 `global` 段读取 `init_repo_dir`、`workspace`；仓库 URL 从环境变量 `LINYAPS_PROJECTS_GIT_REPO` 读取，调用 `linyaps-git-workflow` `init_repo`：
  ```json
  {
    "action": "init_repo",
    "projects_repo": "（从环境变量 LINYAPS_PROJECTS_GIT_REPO 读取）",
    "init_repo_dir": "<init_repo_dir>",
    "agent_config_path": "<agent_config_path>"
  }
  ```
  - `status: "ready"` → `project_path` = `<init_repo_dir>/CI_ll_<package_id>`（`package_id` 从 `linglong.yaml` 读取；若 `init_repo_dir` 下仅有一个 `CI_ll_*` 目录则直接使用，多个则向用户确认）。
  - `status: "blocked"` → 记录错误，中断流程。
- 两者均无 → blocked，向用户确认 `project_path` 或 `agent_config_path`。

#### 0.2 binary 检测与分流

从 `project_path/linglong.yaml` 读取 `package.id`（→ `pkgName`）、`package.arch`（→ `arch`，缺失默认 `x86_64`）。

**有 `agent_config_path`** → 调用 `linyaps-src-init-dispatch` `dispatch_init`（**不传 `type`**，由脚本内部检测 `pak_linyaps.sh` 存在性）：

```json
{
  "action": "dispatch_init",
  "pkgName": "<package_id>",
  "project_dir": "<project_path>",
  "arch": "<arch>",
  "workflow_type": "debian-rules-to-linyaps",
  "workspace": "<workspace>",
  "agent_config_path": "<agent_config_path>"
}
```

- `assigned: true`（binary）→ 项目已转交 binary init agent，**本 skill 结束**，不进入阶段一。
- `assigned: false`（source）→ 继续阶段一（解压 layer）。

**无 `agent_config_path`** → 直接检测 `<project_path>/pak_linyaps.sh` 存在性：
- 存在（binary）→ blocked，向用户确认 `agent_config_path` 以完成 binary 分流。
- 不存在（source）→ 继续阶段一（解压 layer）。

### 阶段一 · 解压 layer

开始前校验 `export_type`：为空时取默认值 `uab`；仅允许 `uab` 或 `layer`，其他取值立即终止任务并报告允许值（不进入构建，不静默回落）：

```bash
export_type="${export_type:-uab}"
case "$export_type" in
  uab|layer) ;;
  *) echo "invalid export_type: $export_type (allowed: uab|layer)" >&2; exit 1 ;;
esac
```

```bash
ll-builder extract <layer_path> <workdir>
```

- 参考：`skills/src2linyaps.debug/ll-builder.command.reference.md`
- `layer_path` 仅接受 `.layer` 文件；若传入 `.uab`，立即停止并提示使用 `export_type=layer` 重新导出 layer 后再调试（`ll-builder extract` 1.14 只支持 layer，不做 UAB 解包）。
- 解压后定位 `<workdir>/files`，即 `linglong.yaml` 声明的 `$PREFIX` 内容。

### 阶段二 · 对照分析（纯分析，不改文件）

1. 读工程 `linglong.yaml`（package.id/name/version、command、build、buildext、modules）
2. 对照 `<workdir>/files/` 结构（bin/lib/share）+ `problem_desc`，判定问题类型：
   - **build 规则错误**：工具类型 / DESTDIR / 硬编码 `/usr` / 编译参数缺失
   - **command 指向的可执行文件缺失**
   - **common res 缺失**：`share/applications/*.desktop`、`share/icons/hicolor/**`、`share/metainfo|appdata`、`share/locale`
   - **buildext 依赖缺失/多余**
   - **运行库丢失（非 apt 可补齐）**：`<workdir>/files/lib` 下 `.so` 文件 `ldd` 检测有 `not found`，且缺失库不在 apt 仓库（`apt-cache show <libname>` 无结果）→ 需通知 agent 调用 `build-res-generate` 通过自定义 deb URL 下载补齐
   - **yaml 格式 / base / runtime 错误**
3. `debian_path` 存在时，用 `analyze-rules.py` 辅助比对 debian 产物与 `<workdir>/files/`
4. 输出结构化诊断清单（含问题类型 + 定位 + 依据）

### 阶段三 · 修复（调用具体内部 skills）

| 诊断问题 | 调用的内部 skill | 核心动作 |
|---------|-----------------|---------|
| build 工具类型错误 | `src2linyaps.source.detect-tool` | 检测正确工具类型 |
| build 参数/configure 错误 | `src2linyaps.source.analyze-args` + `src2linyaps.debian.analyze-rules` | 提取/重生成 build 段 |
| 重新生成 linglong.yaml | `src2linyaps.debian.build-res-generate` | `generate-linglong-yaml.py` |
| buildext 依赖问题 | `src2linyaps.debian.analyze-control` + `src2linyaps.debian.test-deps` | 修正 buildDepends/runtimeDepends |
| 运行库丢失（非 apt 可补齐） | `src2linyaps.debian.build-res-generate` | 通知 agent 调用本技能，按其 SKILL.md 使用 `--custom-deb-urls` 重新生成 `linglong.yaml`，注入 deb 提取命令补齐缺失运行库 |
| common res 补齐 | 直接编辑 `files_res/` + `$PREFIX` 对应路径（遵循规范） | 本 skill 落盘 |
| 修复后二次校验 | `src2linyaps.debian.build-res-generate` | `validate-linglong-yaml.py`（见下） |

**重新生成 linglong.yaml**：
```bash
python3 skills/src2linyaps.debian.build-res-generate/scripts/generate-linglong-yaml.py \
  --control-info <control_info.yaml> \
  --build-section "<build_section>" \
  --build-tool <tool_type> \
  --build-args '<build_args_json>' \
  --extra-args '<extra_args_string>' \
  --package-version <baseline> \
  --defaults skills/config/linglong-defaults.json \
  --reference skills/src2linyaps.debian.build-res-generate/reference/common-building-rules.yaml \
  --output <project_path>/linglong.yaml
```

**修复后二次校验**：
```bash
python3 skills/src2linyaps.debian.build-res-generate/scripts/validate-linglong-yaml.py \
  <project_path>/linglong.yaml \
  --schema skills/config/linglong-schema.yaml \
  --build-tool <tool_type> \
  --reference skills/src2linyaps.debian.build-res-generate/reference/common-building-rules.yaml
```
- 退出码 0 → 校验通过，继续阶段四（构建验证 + 运行验证 + 条件 Git 推送）
- 退出码非 0 → 输出错误列表，按错误修复后重新校验，直至通过或判定无法修复

### 阶段四 · 构建验证 + 运行验证 + 条件 Git 推送

`validate-linglong-yaml.py` 校验通过后，先构建验证 + 运行验证，再根据结果决定 Git 推送方式。

#### 4.1 构建验证

`validate-linglong-yaml.py` 校验通过后，先获取源文件、选择构建工具，再执行构建。重试 ≤ 2 次（含首次），单次超时窗口 1800 秒。

##### 4.1.0 获取源文件

获取源文件的优先级：**用户指定 > upstream 查询**。

- 用户指定 `src_path`（本地路径）→ 直接使用，不调 upstream。
- 用户指定 `src_url`（下载 URL）→ 直接使用，不调 upstream。
- 两者均无 → 通过 `skill()` 调用 `linyaps-upstream-query` skill 查询补缺。

`pkgName` 从 `<project_path>/linglong.yaml` 的 `package` 字段获取（`linyaps-upstream-query` 查询所需）。若 linglong.yaml 无 `package` 字段，跳过 upstream 查询。

`linyaps-upstream-query` skill 内部完成查询、下载、解压，返回 `src_path`/`src_url`/`arch`/`orig_version` 等字段。调用方只需从返回 JSON 的 `tasks[]` 中提取字段，`errors[]` 中的失败不阻塞构建。

##### 4.1.1 构建执行

先解析 `linglong.yaml` 中的产物命名要素与 `export_type` 校验（沿用阶段一取值；直接进入阶段四时在此重复校验）：

```bash
export_type="${export_type:-uab}"
case "$export_type" in
  uab|layer) ;;
  *) echo "invalid export_type: $export_type (allowed: uab|layer)" >&2; exit 1 ;;
esac

read -r ll_id ll_version linyaps_arch < <(python3 - "<project_path>/linglong.yaml" <<'PY'
import sys, yaml
d = yaml.safe_load(open(sys.argv[1])) or {}
p = d.get("package") or {}
print(p.get("id") or "", d.get("version") or p.get("version") or "", p.get("architecture") or "x86_64")
PY
)
if [[ -z "$ll_id" || -z "$ll_version" ]]; then
  echo "无法从 linglong.yaml 提取 package.id/version" >&2
  build_verify="failed"
fi
```

`ll_id` 或 `ll_version` 为空时置 `build_verify="failed"`；构建与导出阶段仅当 `build_verify != "failed"` 时执行，否则直接进入阶段 4.2 的跳过逻辑。

记录开始时间，用于后续产物文件检测：

```bash
start_time=$(date +%s)
```

构建与导出均在 `<project_path>` 目录下执行（不使用 `--build-dir`）。默认 `export_type=uab` 执行 `ll-builder build --skip-output-check` + `ll-builder export`，产物为 `<ll_id>_<ll_version>_<linyaps_arch>_main.uab`；`export_type=layer` 执行 `ll-builder export --no-develop --layer -z zstd`，产物为 `<ll_id>_<ll_version>_<linyaps_arch>_binary.layer`。

```bash
build_rc=0
if [[ "$build_verify" != "failed" ]]; then
# 构建尝试（最多 2 次）
for attempt in 1 2; do
  echo "== 构建尝试 $attempt/2 =="
  (cd <project_path> && timeout 1800 ll-builder build --skip-output-check)
  build_rc=$?
  # 退出码 124 = timeout 命令超时，需消歧
  if [[ $build_rc -eq 124 ]]; then
    if pgrep -x ll-builder >/dev/null 2>&1 || pgrep -x fuse-overlayfs >/dev/null 2>&1 || pgrep -x erofsfuse >/dev/null 2>&1; then
      echo "== 构建仍在进行，继续等待 =="
      wait
      build_rc=$?
    else
      echo "== 构建进程已退出（超时无活跃进程），判定挂起 =="
    fi
  fi

  if [[ $build_rc -eq 0 ]]; then
    echo "== 构建成功 =="
    break
  fi

  [[ $attempt -lt 2 ]] && sleep 10 && echo "== 重试构建 =="
done
fi

# 构建失败则跳过导出，标记构建验证失败
output_file=""
if [[ "$build_verify" == "failed" || $build_rc -ne 0 ]]; then
  build_verify="failed"
else
  # 按 export_type 导出：默认 uab，layer 仅显式指定时使用
  if [[ "$export_type" == "layer" ]]; then
    (cd <project_path> && timeout 1800 ll-builder export --no-develop --layer -z zstd)
    artifact_name="${ll_id}_${ll_version}_${linyaps_arch}_binary.layer"
  else
    (cd <project_path> && timeout 1800 ll-builder export)
    artifact_name="${ll_id}_${ll_version}_${linyaps_arch}_main.uab"
  fi
  export_rc=$?

  # 退出码 124 消歧（同上）
  if [[ $export_rc -eq 124 ]]; then
    if pgrep -x ll-builder >/dev/null 2>&1 || pgrep -x fuse-overlayfs >/dev/null 2>&1 || pgrep -x erofsfuse >/dev/null 2>&1; then
      wait
      export_rc=$?
    fi
  fi

  if [[ $export_rc -eq 0 ]]; then
    # 精确检测本轮导出的产物文件（不做格式回退）
    output_file=$(find <project_path> -maxdepth 1 -type f -name "$artifact_name" -newermt "@$start_time" 2>/dev/null | head -1)
    if [[ -n "$output_file" ]]; then
      build_verify="passed"
    else
      build_verify="failed"
    fi
  else
    build_verify="failed"
  fi
fi
```

**约束**：
- 源文件获取优先级：用户指定 `src_path`/`src_url` > `skill()` 调用 `linyaps-upstream-query` 查询；查询失败时跳过源文件获取，不阻塞构建。
- 默认 `export_type=uab`：执行 `ll-builder export`（无 `--layer`），精确检测 `<ll_id>_<ll_version>_<linyaps_arch>_main.uab`；找不到 `.uab` 时不得检查旧 `.layer` 或借旧产物判通过。
- `export_type=layer` 时才执行 `ll-builder export --no-develop --layer -z zstd`，精确检测 `<ll_id>_<ll_version>_<linyaps_arch>_binary.layer`。
- `ll_id`/`ll_version`/`linyaps_arch` 取自 `linglong.yaml` 的 `package.id`、顶层 `version`（缺失回退 `package.version`）、`package.architecture`（缺失默认 `x86_64`），三段全匹配且为本轮新生成（`-newermt "@$start_time"`）。
- `--no-develop` 只能与 `--layer` 同用，不得单独用于 UAB 导出。
- `--skip-output-check`：跳过输出检查（调试阶段允许非标准输出）。
- 构建/导出均在 `<project_path>` 目录下执行（`cd` 后运行），不使用 `ll-builder` 1.14 不支持的 `--build-dir`。
- 退出码 124 时**不得仅凭超时判失败**：必须检查 `ll-builder` / `fuse-overlayfs` / `erofsfuse` 进程是否仍活跃。

#### 4.2 运行验证

使用 `ll-builder run` 验证本地构建结果可正常启动（保持 `ll-builder run` 方式，不直接执行 `.uab` 文件）。构建验证失败时跳过（`run_verify="skipped"`）。

```bash
if [[ "$build_verify" == "passed" ]]; then
  # 使用 ll-builder run 验证应用可正常启动（cwd 为工程目录）
  (cd <project_path> && timeout 30 ll-builder run)
  run_rc=$?

  # 退出码 0 = 正常退出（通过）；124 = timeout 触发但进程可能仍在运行（视为通过）
  if [[ $run_rc -eq 0 || $run_rc -eq 124 ]]; then
    run_verify="passed"
  else
    run_verify="failed"
  fi
else
  run_verify="skipped"  # 构建失败时跳过运行验证
fi
```

**约束**：
- 在 `<project_path>` 目录下执行 `timeout 30 ll-builder run`（不使用 `--build-dir`）。
- 超时 30 秒（应用启动验证，非完整功能测试）。
- 退出码 0 或 124 = 通过；其他非零退出码 = 失败。
- 构建验证失败时跳过运行验证（`run_verify="skipped"`）。
- 运行验证失败且错误含 `error while loading shared libraries` / `cannot open shared object file` → 回退阶段二，按「运行库丢失（非 apt 可补齐）」重新诊断，阶段三路由到 `build-res-generate`（`--custom-deb-urls`）修复后重新构建验证

#### 4.3 条件 Git 推送

根据构建验证 + 运行验证结果决定推送方式。

**成功（`build_verify="passed"` 且 `run_verify="passed"`）**：
```bash
bash skills/linyaps-git-workflow/scripts/git-workflow.sh commit_and_push \
  --init_repo_dir=<repo_dir> [--data-dir=<data_dir>]
```
- 正常推送，`commit_and_push` 自动处理缓存清理、upstream 同步、pre-commit 守卫、动态 commit message 生成、commit、push。

**失败（`build_verify="failed"` 或 `run_verify="failed"`）**：
```bash
# 1. 先正常推送修复
push_output=$(bash skills/linyaps-git-workflow/scripts/git-workflow.sh commit_and_push \
  --init_repo_dir=<repo_dir> [--data-dir=<data_dir>])

# 2. 从 commit_and_push 输出 JSON 中解析 commit_sha
commit_sha=$(echo "$push_output" | jq -r '.commit_sha // empty')

# 3. 通过 multica comment 追加警告评论（任务 ID 来自环境变量 MULTICA_ISSUE_TASK_ID）
multica issue comment add "$MULTICA_ISSUE_TASK_ID" \
  --content "⚠️ build/run verification failed: build=$build_verify run=$run_verify (commit: $commit_sha)"
```

- 用 `multica issue comment add` 追加警告评论（项目已有机制，issue 页面直接可见）。
- 任务 ID 来自环境变量 `MULTICA_ISSUE_TASK_ID`，与 `linyaps-src-init-dispatch` 的 `assign_packer`/`update_issue_status` 使用同一模式。

### 阶段五 · 指派 packer（默认）

- **默认**：修复 + 校验通过后，调用 `linyaps-src-init-dispatch` 的 `assign_packer`：

```json
{
  "action": "assign_packer",
  "pkgName": "<package_id>",
  "project_dir": "CI_ll_<package_id>",
  "arch": "x86_64",
  "workflow_type": "debian-rules-to-linyaps",
  "data_dir": "<data_dir>",
  "workspace": "linyaps",
  "agent_config_path": "<agent_config_path>"
}
```

- **可选**：若用户指定「不指派」，则修复校验通过后直接结束任务，输出修复报告。

## 约束

1. **阶段零 binary 分流前置**：layer 解压/分析前必须完成 binary 检测；binary 项目通过 `dispatch_init` 转交后 skill 结束，**不进入**阶段一至五。`dispatch_init` 不传 `type`，由脚本内部检测 `pak_linyaps.sh` 存在性。
2. **`init_repo` 复用**：用户未提供 `project_path` 时，从 `agent_config_path` 的 `global` 段读取 `init_repo_dir`/`workspace`；仓库 URL 从环境变量 `LINYAPS_PROJECTS_GIT_REPO` 读取调用 `init_repo`；`status: "blocked"` → 中断流程。用户提供 `project_path` 时不调 `init_repo`。
3. **`files/` 即 `$PREFIX`**：解压出的 `<workdir>/files` 目录就是 `linglong.yaml` 声明的安装前缀。
4. **禁止硬编码 `/usr`**：遵循 `src2linyaps.constraints` **SKILL**（${PREFIX} 安装目录、DESTDIR 黑名单）；`build:` 段所有安装目录参数使用 `${PREFIX}`，校验阶段自动检测。
5. **修复后必须校验**：任何改动必须通过 `validate-linglong-yaml.py` 校验，禁止跳过。
6. **清理临时目录**：临时解压目录处理完清理。
7. **仅调用仓库内 skills**：修复仅能调用 `skills/` 下内部 skills，禁止调用外部 skills（resource-collector / deb-analysis / linglong-fix / compat-testing 等，这些独立于本仓库 `skills/`）。
8. **`dispatch_init` / `assign_packer` 需 `agent_config_path`**：用户未提供时，如需要分流或指派则向用户确认 `agent_config_path`。
9. **构建验证重试限制**：`ll-builder build` 与所选导出模式（默认 `uab` 执行 `ll-builder export`，`export_type=layer` 时执行 `ll-builder export --no-develop --layer -z zstd`）各最多 2 次尝试（含首次），超时 1800 秒/次。退出码 124 时必须检查 `ll-builder`/`fuse-overlayfs`/`erofsfuse` 进程活跃性，不得仅凭超时判失败。
10. **运行验证超时**：`ll-builder run` 在 `<project_path>` 目录下执行，超时 30 秒；退出码 0/124 = 通过，其他非零 = 失败。
11. **Git 推送条件性**：构建+运行验证通过 → 正常推送；验证失败 → 仍推送但通过 `multica issue comment add` 追加警告评论（任务 ID 来自 `MULTICA_ISSUE_TASK_ID`）。

## 输出

修复报告：
- 阶段零分流结果（source 继续 / binary 转交 + target_agent）
- 诊断问题（问题类型 + 定位 + 依据）
- 调用的 skill
- 改动 before/after
- 补齐 common res 清单
- 校验结果
- 构建验证结果（passed/failed + 导出产物文件路径：默认 `.uab` / `export_type=layer` 时 `.layer`）
- 运行验证结果（passed/failed/skipped + 退出码）
- Git 推送结果（committed + commit_sha + 是否追加 multica 警告评论）
- 指派结果 / 结束标记
