# ll-builder命令参考

以下命令均在工程目录（含 `linglong.yaml`）下执行，不使用 `--build-dir`（当前 `ll-builder` 1.14 无该选项）。

## 解压layer
```bash
ll-builder extract /full/path/to/the/layer /full/path/to/a/new/workdir
```
\* 仅支持 `.layer` 文件；解压后, 可以在`/full/path/to/a/new/workdir`中看到`files`目录, 即`linglong.yaml`声明的`$PREFIX`

## 构建
```bash
cd <project_path>
ll-builder build --skip-output-check
```

## 导出
默认导出 UAB（无 `--layer` / `--uabx`）：
```bash
cd <project_path>
ll-builder export
```
产物：`<package.id>_<version>_<architecture>_main.uab`

layer 模式（仅显式 `export_type=layer`）：
```bash
cd <project_path>
ll-builder export --no-develop --layer -z zstd
```
产物：`<package.id>_<version>_<architecture>_binary.layer`

\* `--no-develop` 仅配合 `--layer` 使用；`--layer` 在 `ll-builder` 中已标记 deprecated。

## 运行验证
```bash
cd <project_path>
timeout 30 ll-builder run
```
\* 退出码 0 或 124 表示通过（124 为超时触发但应用可能仍在运行），其他非零退出码表示失败。
