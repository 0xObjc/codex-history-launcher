# Codex History Launcher

双击启动 `Codex.app`，并自动注入运行时补丁，让 App 能看到所有 provider 的本地聊天记录。

## Files

- `scripts/run_launcher.sh`：真实启动逻辑
- `scripts/build_app.sh`：构建可双击运行的 macOS `.app`
- `Makefile`：常用命令
- `dist/Codex History Launcher.app`：生成后的启动器
- `logs/launcher.log`：最近一次运行日志

## Usage

首次构建：

```bash
make build
```

双击运行：

- `dist/Codex History Launcher.app`

命令行运行：

```bash
make open
```

## Behavior

- 关闭当前 `Codex.app`
- 以 `--remote-debugging-port=9222` 重新启动
- 调用 `~/.codex/scripts/fix_app_history.py`
- 等到 UI 中真实出现线程标题后才返回成功

## Requirements

- macOS
- `/Applications/Codex.app`
- `python3`
- Python `websockets`

