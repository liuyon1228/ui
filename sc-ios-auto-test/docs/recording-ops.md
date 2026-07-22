# 录制与用例操作手册

> 项目目录：`/Users/user/Desktop/ScUi/sc-ios-auto-test`  
> 录制控制台：http://localhost:3200  
> **框架优化总览**：[framework-optimizations.md](./framework-optimizations.md)

---

## 常用命令速查（先看这里）

**所有命令都在项目根目录执行：**

```bash
cd /Users/user/Desktop/ScUi/sc-ios-auto-test
```

### 一键入口：`./sc`（推荐，无需 source）

| 命令 | 作用 |
|------|------|
| `./sc start` | 启动录制环境（maestro + Recorder） |
| `./sc stop` | 停止所有录制服务 |
| `./sc status` | 查看端口与健康状态 |
| `./sc open` | 打开录制页 |
| `./sc keep` | 保活守护（防掉线，另开终端） |
| `./sc logs` | 实时日志（Ctrl+C 退出） |
| `./sc run <用例名>` | 单独跑用例（不重启 serve） |
| `./sc report <用例名>` | 打开用例 HTML 报告 |
| `./sc help` | 查看全部命令 |

### 最常用三条流水线

```bash
# 1. 启动录制
./sc start && ./sc status && ./sc open

# 2. 录完后跑用例 + 看报告（示例：test_room_1234）
./sc run test_room_1234
./sc report test_room_1234

# 3. 结束
./sc stop
```

### 复制即用示例

```bash
cd /Users/user/Desktop/ScUi/sc-ios-auto-test

./sc start
./sc run test_room_1234
./sc report test_room_1234
```

### 等价写法（需先 source）

```bash
source scripts/recording_shortcuts.sh
sc-start          # 等同 ./sc start
sc-run test_room_1234
sc-report test_room_1234
```

> `./sc` 与 `sc-*` 不要混用记错：没有 `sc-run` 这个系统命令，要么 `./sc run`，要么 `source` 后用 `sc-run`。

---

## 服务与端口

| 服务 | 端口 | 说明 |
|------|------|------|
| maestro-runner serve | 9900 | 设备驱动与 WDA 转发 |
| Case Recorder | 3200 | 录制 Web 控制台 |
| WDA（转发） | 8282 等 | 由 maestro 自动分配 |
| MJPEG | 9100 | 设备画面流（可选） |

---

## 录制流程

### 启动

```bash
./sc start
./sc status    # :9900、:3200 应为「运行中」
./sc open      # HTTP 就绪后即可打开，设备会话在后台初始化
```

> **启动优化（ws4）**：`./sc start` 先等待 Recorder HTTP（`/api/ping`），不再阻塞在完整 WDA 会话；页面打开后会自动轮询 `/api/ready` 并显示连接状态，设备就绪后弹出「设备画面已连接」提示。

### 在录制页面操作

1. 确认标题旁版本号为 `20260629-ws13`，顶部连接状态为「已连接」
2. **用例目录**：右侧选择目录 / 用例，支持 **Run Dir** 跑整个目录
3. 运行日志在**右侧代码区底部**；拖动分割条可调高度；失败时有明确原因说明
4. 点击 **Start** → 在手机上操作 → 输入文件名（如 `test_room_1234`）→ **Save**
5. 插入步骤时可在设备画面拾取 Locator（非模态浮窗，见 [framework-optimizations.md](./framework-optimizations.md)）

保存后生成：

- `flows/recorded/<用例名>.yaml`
- `pye2e/tests/recorded/<用例名>.py`

### 长期录制（防掉线）

```bash
# 终端 1
./sc start

# 终端 2
./sc keep      # 前台运行，Ctrl+C 停止
```

### 查看日志

```bash
./sc logs      # 会阻塞终端，Ctrl+C 后再跑其他命令
```

---

## 单独跑用例

**前提：** `./sc status` 显示 `:9900` 在运行（录制结束后 serve 通常仍在）。

| 命令 | 说明 |
|------|------|
| `./sc run <用例名>` | 复用 serve，只跑 pytest |
| `./sc report <用例名>` | 打开 `reports/cases/<用例名>/report.html` |
| `./sc e2e <用例名>` | 完整 E2E（先 stop 再整套重跑） |

短用例名自动解析（优先 Python，其次 YAML）：

- `pye2e/tests/recorded/<用例名>.py`
- `flows/**/<用例名>.yaml`（排除 `common/`、`config/`、`debug/`）

```bash
./sc run test_room_1234
./sc run test_message_gift_panel_display   # 有 .py 时跑 Python，否则跑 YAML
./sc run test_search                       # 仅 YAML：flows/home/test_search.yaml
./sc run pye2e/tests/recorded/test_room_1234.py -v -s   # 也支持完整路径
```

录制器保存 Python 时，函数名与文件名一致（如 `test_message_gift_panel_display.py` → `def test_message_gift_panel_display`）。

### 报告路径

| 类型 | 路径 |
|------|------|
| 按用例归档（推荐查看） | `reports/cases/<用例名>/report.html` |
| 录制会话临时目录 | `reports/recorder_session/` |

同名用例重跑会**覆盖** `reports/cases/<用例名>/`；不同用例名各自保留。

### 用例截图与录屏（CASE_SCREENSHOTS / CASE_RECORDING）

开关打开时，每条用例执行会自动采集媒体并写入 HTML 报告。

| 环境变量 | 默认 | 说明 |
|----------|------|------|
| `CASE_SCREENSHOTS` | `1` | `1` 开启：用例前/后/失败自动截图；`safe_screenshot()` 受控 |
| `CASE_RECORDING` | `1` | `1` 开启：iOS 用例全程录屏（ffmpeg + WDA MJPEG → `videos/*.mp4`） |

**自动截图时机（Python / YAML 通用）：**

| 阶段 | 截图标签 | 何时采集 |
|------|----------|----------|
| 用例开始 | `<用例名>-before` | `report_start` 之后（使用 `app` fixture 的用例在启 App、关弹窗之后） |
| 用例通过 | `<用例名>-after` | `report_end` 之前 |
| 用例失败 | `<用例名>-error` | 异常或断言失败时 |

**报告中的展示位置：**

1. 打开 `./sc report <用例名>` 或 `./scripts/open_report.sh <用例名>`
2. 左侧选中 flow → 右侧详情顶部 **「用例媒体」** 面板：
   - **录屏**：`<video controls>` 可播放
   - **截图**：before / after / error 及步骤内截图网格，点击可放大
3. 步骤时间线中仍保留 maestro `takeScreenshot` / 失败步骤截图

**常用命令：**

```bash
# 默认：截图 + 录屏都开启
./sc run test_message_gift_panel_display

# 仅关闭自动截图（冒烟加速）
CASE_SCREENSHOTS=0 ./sc run test_message_gift_panel_display

# 仅关闭录屏
CASE_RECORDING=0 ./sc run test_message_gift_panel_display

# 完整 E2E 同样支持
CASE_SCREENSHOTS=1 CASE_RECORDING=1 ./scripts/run_e2e.sh flows/recorded/test_message_gift_panel_display.yaml

# 查看报告（必须通过 HTTP 打开，录屏才能播放）
./sc report test_message_gift_panel_display
# 或
./scripts/open_report.sh test_message_gift_panel_display
```

**手动补充截图（可选）：**

YAML 用例：

```yaml
- takeScreenshot: "01_before_action"
- tapOn:
    id: "gift_btn"
- takeScreenshot: "02_after_open_panel"
```

Python 用例：

```python
from lib.case_capture import capture_case_screenshot

capture_case_screenshot(m, "gift_panel_open")   # 受 CASE_SCREENSHOTS 控制
# 或沿用
from lib.case_helpers import safe_screenshot
safe_screenshot(m, "gift_panel_open")
```

**报告目录结构（含媒体）：**

```
reports/cases/<用例名>/
├── report.html
├── report.json
├── case-meta.json          # 含 media 摘要
├── flows/flow-000.json
├── assets/flow-000/        # 截图 PNG
│   ├── cmd-001-xxx-before.png
│   └── cmd-002-xxx-after.png
└── videos/
    └── <用例名>.mp4        # iOS 录屏（CASE_RECORDING=1 时）
```

> 实现模块：`pye2e/lib/case_capture.py`；pytest 钩子：`conftest.py`；报告注入：`pye2e/lib/report_utils.py`

---

## 直接脚本（不用 `./sc` 时）

```bash
cd /Users/user/Desktop/ScUi/sc-ios-auto-test

./scripts/start_recording.sh
./scripts/start_recording.sh --device=00008110-000E059436EA201E   # 指定 UDID

./scripts/run_pytest.sh pye2e/tests/recorded/test_room_1234.py -v
./scripts/open_report.sh test_room_1234

# 停止服务
./sc stop
# 或
for p in 9900 8386 9100 3200; do lsof -tiTCP:$p -sTCP:LISTEN | xargs kill -9 2>/dev/null; done
```

---

## 前置条件

- iPhone 通过 USB 连接 Mac，并在手机上点击「信任此电脑」
- 已配置 `.env`（`APPLE_TEAM_ID`、`IOS_DEVICE_UDID`、`MAESTRO_WDA_BUNDLE_ID` 等）
- 已安装 `maestro-runner`、`python3` 及项目依赖

---

## 常见问题

### `sc-run: command not found`

未在项目目录，或未 `source`。请用：

```bash
cd /Users/user/Desktop/ScUi/sc-ios-auto-test
./sc run test_room_1234
```

### `source: no such file or directory`

在 `ScUi` 父目录下没有 `scripts/`，必须先 `cd sc-ios-auto-test`。

### 浏览器 `localhost 拒绝连接`

`:3200` 未运行 → `./sc start`

### 录制页无设备画面

1. `./sc status` 确认 `:9900`、`:3200` 运行中
2. 强制刷新：`Cmd + Shift + R`
3. 确认版本号 `20260629-ws3`
4. `./sc logs` 中应有 `GET /api/screen/jpeg`

### `./sc run` 通过但 `./sc report` 无 HTML

再跑一次 `./sc run <用例名>`（会自动生成 `reports/cases/<用例名>/report.html`）。  
若仍无，检查 `reports/cases/<用例名>/` 下是否有 `flows/` 和 `report.json`。

### 报告里看不到录屏 / 截图不显示

1. 必须用 HTTP 打开报告：`./sc report <用例名>` 或 `./scripts/open_report.sh <用例名>`（不要用 `file://` 直接打开 HTML）
2. 确认开关：`CASE_SCREENSHOTS=1`、`CASE_RECORDING=1`（默认已开启）
3. 录屏仅 **iOS** + 需本机安装 `ffmpeg`，且 WDA MJPEG 端口 `9100` 可用
4. 检查 `reports/cases/<用例名>/videos/*.mp4` 与 `assets/flow-000/*.png` 是否存在

### `./sc start` 超时

- iPhone USB + 信任此电脑
- 查看 `logs/maestro-serve.log`
- 核对 `.env` 中 `IOS_DEVICE_UDID`

### `./sc logs` 后无法执行其他命令

`logs` 使用 `tail -f` 会阻塞，先 **Ctrl+C** 退出。

### maestro 日志 `forward: close clientConn`

多为 WDA 健康检查短连接，一般可忽略。

---

## 相关文件

| 文件 | 说明 |
|------|------|
| `sc` | 快捷入口（`./sc help`） |
| `scripts/recording_shortcuts.sh` | `sc-*` 函数定义 |
| `scripts/start_recording.sh` | 启动录制环境 |
| `scripts/run_pytest.sh` | 单独跑 pytest |
| `scripts/open_report.sh` | 打开用例报告 |
| `scripts/keep_alive.sh` | 保活守护 |
| `pye2e/lib/case_capture.py` | 用例截图/录屏开关与封装 |
| `docs/case-media-guide.md` | 截图与录屏操作说明（详细版） |
