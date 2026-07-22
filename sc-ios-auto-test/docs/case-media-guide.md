# 用例截图与录屏报告操作手册

> 项目目录：`sc-ios-auto-test`  
> 相关实现：`pye2e/lib/case_capture.py`、`conftest.py`、`pye2e/lib/report_utils.py`

---

## 目录

1. [能力概览](#1-能力概览)
2. [环境开关](#2-环境开关)
3. [操作步骤](#3-操作步骤)
4. [报告查看](#4-报告查看)
5. [手动补截图](#5-手动补截图)
6. [报告目录结构](#6-报告目录结构)
7. [故障排查](#7-故障排查)
8. [相关文档](#8-相关文档)

---

## 1. 能力概览

| 能力 | 默认 | 适用 | 写入位置 |
|------|------|------|----------|
| 用例前截图 | 开启 | Python + YAML | `assets/flow-000/*.png` |
| 用例后截图 | 开启 | Python + YAML | 同上 |
| 失败截图 | 开启 | Python + YAML | `<用例名>-error` |
| 步骤内截图 | 默认开启 | YAML 自动注入 / 手动 `takeScreenshot` | 报告「运行中」时间线 |
| 用例录屏 | 开启 | **仅 iOS**（ffmpeg） | `videos/<用例名>.mp4` |
| HTML 录屏播放 | — | 需 HTTP 打开报告 | 详情页「用例媒体」 |

**自动截图标签规则：**

| 阶段 | 文件名示例 |
|------|------------|
| 用例开始 | `test_message_gift_panel_display-before` |
| 用例通过 | `test_message_gift_panel_display-after` |
| 用例失败 | `test_message_gift_panel_display-error` |

> 使用 `app` fixture 的 Python 用例：`before` 在启 App、关弹窗、`report_start` 之后采集，不包含冷启动过程。

---

## 2. 环境开关

在 `.env` 中配置（可选，默认已开启）：

```bash
CASE_SCREENSHOTS=1        # 1=用例前/后/失败自动截图 + 手动截图（默认开启）
CASE_RECORDING=1          # 1=iOS 录屏（需 ffmpeg + MJPEG :9100）
CASE_STEP_SCREENSHOTS=1   # 1=YAML 每个 tap/assert 后自动截图（默认开启）
```

| 值 | 含义 |
|----|------|
| `1` / `true` / `on` | 开启（默认） |
| `0` / `false` / `off` | 关闭 |

`run_e2e.sh`、`run_pytest.sh` 会默认导出 `CASE_SCREENSHOTS=1`、`CASE_RECORDING=1`、`CASE_STEP_SCREENSHOTS=1`。

---

## 3. 操作步骤

### 3.1 录制后单独跑用例（推荐）

```bash
cd sc-ios-auto-test

# 1. 确保 serve 在运行
./sc status

# 2. 跑用例（默认截图 + 录屏）
./sc run test_message_gift_panel_display

# 3. 打开报告
./sc report test_message_gift_panel_display
```

### 3.2 完整 E2E 跑 YAML

```bash
./scripts/run_e2e.sh flows/recorded/test_message_gift_panel_display.yaml
./scripts/open_report.sh test_message_gift_panel_display
```

### 3.3 冒烟加速（关闭媒体）

```bash
CASE_SCREENSHOTS=0 CASE_RECORDING=0 ./scripts/run_e2e.sh -m smoke
```

### 3.4 仅关闭录屏

```bash
CASE_RECORDING=0 ./sc run test_message_gift_panel_display
```

### 3.5 仅关闭自动截图

```bash
CASE_SCREENSHOTS=0 ./sc run test_message_gift_panel_display
```

### 3.6 仅关闭步骤截图（保留前后截图）

```bash
CASE_STEP_SCREENSHOTS=0 ./sc run test_message_gift_panel_display
```

---

## 4. 报告查看

### 4.1 打开方式

**必须用本地 HTTP 服务**（录屏 `<video>` 在 `file://` 下可能无法播放）：

```bash
./scripts/open_report.sh <用例名>
# 或
./sc report <用例名>
```

浏览器地址示例：`http://localhost:8790/report.html`

### 4.2 页面结构

1. **左侧**：用例 flow 列表，点击选中
2. **右侧上方「用例媒体」**：
   - **录屏**：可播放、暂停、拖动进度
   - **截图时间线**：按 **运行前 / 运行中 / 运行后 / 失败时** 分组展示；运行中截图为每个 tap/assert 后自动采集（`CASE_STEP_SCREENSHOTS=1`）
3. **右侧下方**：步骤时间线（tap、assert、takeScreenshot 等）；带截图的步骤会显示缩略图

### 4.3 报告路径

| 类型 | 路径 |
|------|------|
| 按用例归档（推荐） | `reports/cases/<用例名>/report.html` |
| 本次 batch 临时目录 | `reports/batches/<slug>/` 或 `reports/recorder_session/` |

---

## 5. 手动补截图

### 5.1 YAML

```yaml
appId: ${APP_ID}
tags:
  - smoke
---
- launchApp:
    appId: ${APP_ID}
- takeScreenshot: "01_before_gift"
- tapOn:
    id: "gift_btn"
- takeScreenshot: "02_panel_open"
- assertVisible:
    id: "gift_panel"
```

### 5.2 Python

```python
from lib.case_helpers import safe_screenshot

def test_message_gift_panel_display(app):
    m = app
    safe_screenshot(m, "before_gift")
    m.tap(id="gift_btn")
    safe_screenshot(m, "after_panel_open")
```

或使用底层 API：

```python
from lib.case_capture import capture_case_screenshot

capture_case_screenshot(m, "custom_label")
```

> 手动截图受 `CASE_SCREENSHOTS` 控制；测试代码里直接调用 `m.report_screenshot()` 则始终写入报告。

---

## 6. 报告目录结构

```
reports/cases/test_message_gift_panel_display/
├── report.html              # 可视化报告（含用例媒体面板）
├── report.json              # 索引 + media 元数据
├── case-meta.json           # 用例 slug、nodeid、media 摘要
├── flows/
│   └── flow-000.json        # 步骤时间线
├── assets/
│   └── flow-000/
│       ├── cmd-001-...-before.png
│       ├── cmd-002-...-after.png
│       └── cmd-003-...-error.png   # 失败时
└── videos/
    └── recorded__test_message_gift_panel_display.mp4   # iOS 录屏
```

---

## 7. 故障排查

| 现象 | 处理 |
|------|------|
| 报告无「用例媒体」面板 | 重跑用例后 `./scripts/open_report.sh`；确认 `reports/cases/<用例名>/assets/` 有 PNG |
| 录屏区域空白 | 勿用 `file://` 打开；确认 `videos/*.mp4` 存在且非 0 字节 |
| 无 mp4 文件 | 仅 iOS 支持；安装 `ffmpeg`；确认 MJPEG 端口 `9100` 可用；`CASE_RECORDING=1` |
| 无 before/after 截图 | 确认 `CASE_SCREENSHOTS=1`；查看 pytest 日志是否有 `Case screenshot captured` |
| YAML 用例无录屏 | 确认 `YamlFlowItem` 路径下 `videos/` 已生成；检查 `CASE_RECORDING` |
| 截图有、步骤时间线无图 | 步骤内图在对应 command 行展开查看；用例媒体区汇总 before/after/error |

---

## 8. 相关文档

| 文档 | 内容 |
|------|------|
| [recording-ops.md](./recording-ops.md) | `./sc run` / `./sc report` 流水线 |
| [e2e-operations.md](./e2e-operations.md) | 统一 E2E 操作手册 |
| [message-recording-guide.md](./message-recording-guide.md) | 消息模块录制步骤 |

---

## 附录：命令速查

```bash
# 默认跑用例 + 媒体采集
./sc run <用例名>
./sc report <用例名>

# 开关
CASE_SCREENSHOTS=0 ./sc run <用例名>
CASE_RECORDING=0 ./sc run <用例名>

# 完整 E2E
./scripts/run_e2e.sh flows/recorded/<用例名>.yaml
./scripts/open_report.sh <用例名>
```
