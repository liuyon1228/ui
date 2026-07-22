---
name: e2e-recorder-ops
description: >-
  sc-ios-auto-test 录制控制台与 ./sc 快捷命令日常操作。启动录制、单独跑用例、
  打开报告、保活、日志。当用户提到 ./sc start、sc run、sc report、录制控制台、
  start_recording、run_pytest、单独跑用例、录制掉线时使用。
---

# 录制与 ./sc 日常操作

> 详细手册：[docs/recording-ops.md](../../../docs/recording-ops.md)

## 项目根目录

```bash
cd sc-ios-auto-test
```

## `./sc` 命令

| 命令 | 作用 |
|------|------|
| `./sc start` | 启动 maestro serve + Recorder |
| `./sc stop` | 停止服务 |
| `./sc status` | 端口与健康检查 |
| `./sc open` | 打开 http://localhost:3200 |
| `./sc run <用例名>` | 复用 serve 跑 pytest（不重启 serve） |
| `./sc report <用例名>` | 打开 `reports/cases/<用例名>/report.html` |
| `./sc keep` | 保活守护（另开终端） |
| `./sc logs` | 实时日志 |

## 标准流水线

```bash
./sc start && ./sc status && ./sc open
# 录制 → Save 为 test_foo
./sc run test_foo
./sc report test_foo
./sc stop
```

短用例名解析为 `pye2e/tests/recorded/<用例名>.py`；YAML 用完整路径或 `flows/recorded/<用例>.yaml`。

## 端口

| 服务 | 端口 |
|------|------|
| maestro-runner serve | 9900 |
| Case Recorder | 3200 |
| MJPEG | 9100 |
| 报告 HTTP | 8790（open_report.sh） |

## 等价脚本

```bash
./scripts/start_recording.sh
./scripts/run_pytest.sh pye2e/tests/recorded/test_foo.py -v
./scripts/open_report.sh test_foo
```

## 常见问题

- `sc-run: command not found` → 用 `./sc run`，或 `source scripts/recording_shortcuts.sh`
- `./sc run` 通过但无 HTML → 再跑一次；查 `reports/cases/<用例名>/flows/`
- 录制页无画面 → `./sc status`；`Cmd+Shift+R` 强刷

录制 API 与架构见 [../e2e-test-dev/case-recorder.md](../e2e-test-dev/case-recorder.md)。
