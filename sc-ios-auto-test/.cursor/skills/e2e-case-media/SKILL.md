---
name: e2e-case-media
description: >-
  sc-ios-auto-test 用例截图、录屏与 HTML 报告查看。处理 CASE_SCREENSHOTS、
  CASE_RECORDING、before/after/error 自动截图、report.html 录屏播放、open_report。
  当用户提到测试报告截图、录屏、用例媒体、CASE_SCREENSHOTS、CASE_RECORDING、
  open_report、sc report、报告无录屏时使用。
---

# E2E 用例截图与录屏报告

> 实现：`pye2e/lib/case_capture.py`、`conftest.py`、`pye2e/lib/report_utils.py`  
> 详细手册：[docs/case-media-guide.md](../../../docs/case-media-guide.md)

## 开关

| 变量 | 默认 | 作用 |
|------|------|------|
| `CASE_SCREENSHOTS` | `1` | 自动 before/after/error 截图；`safe_screenshot()` 受控 |
| `CASE_RECORDING` | `1` | iOS 录屏 → `videos/<用例名>.mp4`（需 ffmpeg + MJPEG :9100） |
| `CASE_STEP_SCREENSHOTS` | `1` | YAML 每个 tap/assert 后自动插入 `takeScreenshot`（运行中截图） |

关闭：`CASE_SCREENSHOTS=0`、`CASE_RECORDING=0` 或 `CASE_STEP_SCREENSHOTS=0`

## 自动截图标签

| 阶段 | 标签 |
|------|------|
| 用例开始 | `<用例名>-before` |
| 通过 | `<用例名>-after` |
| 失败 | `<用例名>-error` |
| 运行中（YAML 自动） | `step_01_Message`、`step_02_point_49pct_20pct` 等 |

YAML 跑用例时 `prepare_yaml_for_run()` 会在每个 tap/assert 后注入 `takeScreenshot`（可用 `CASE_STEP_SCREENSHOTS=0` 关闭）。

报告「用例媒体」按 **运行前 / 运行中 / 运行后 / 失败时** 分组展示截图。

## 常用命令

```bash
cd sc-ios-auto-test

./sc run <用例名>
./sc report <用例名>
# 或
./scripts/open_report.sh <用例名>

CASE_SCREENSHOTS=0 ./sc run <用例名>
CASE_STEP_SCREENSHOTS=0 ./sc run <用例名>
CASE_RECORDING=0 ./scripts/run_e2e.sh flows/recorded/<用例>.yaml
```

**报告必须用 HTTP 打开**（`open_report.sh` 起 :8790），`file://` 下录屏可能无法播放。

## 手动截图

**Python：**

```python
from lib.case_helpers import safe_screenshot
safe_screenshot(m, "step_label")
```

**YAML：**

```yaml
- takeScreenshot: "01_before"
```

## 报告目录

```
reports/cases/<用例名>/
├── report.html
├── assets/flow-000/*.png
└── videos/<用例名>.mp4
```

## 排错

| 现象 | 处理 |
|------|------|
| 无「用例媒体」面板 | 重跑用例；确认 `assets/` 有截图（含无扩展名 PNG） |
| 只有运行前一张图 | 旧报告需重跑；确认 `CASE_STEP_SCREENSHOTS=1` |
| 无 mp4 | 仅 iOS；`brew install ffmpeg`；MJPEG :9100 |
| 有文件但页面无图 | 用 `./scripts/open_report.sh`，勿直接双击 HTML |
