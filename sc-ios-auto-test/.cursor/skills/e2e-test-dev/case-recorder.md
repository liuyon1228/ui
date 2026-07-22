# Case 录制控制台

> 通过 Web 浏览器实时镜像 iOS 真机画面，点击操作的同时自动录制步骤并生成 Maestro YAML / Python case。
> 基于 maestro-runner serve HTTP API 实现，设备操作通过 Web 中转而非直接触摸真机。

## 快速启动

### 前提条件

1. iPhone 通过 USB 连接 Mac 并已信任
2. `.env` 中已配置 `APPLE_TEAM_ID`（WDA 签名需要）

### 第一步：启动 maestro-runner serve

```bash
# 从 .env 读取 APPLE_TEAM_ID（或直接指定）
source .env
maestro-runner --platform ios --team-id "$APPLE_TEAM_ID" serve --port 9900

# 验证是否启动成功
curl -s http://localhost:9900/health
```

> **参数顺序**：`--platform` 和 `--team-id` 是全局参数，必须放在 `serve` 子命令**之前**。

### 第二步：启动录制控制台

```bash
./scripts/start_recorder.sh    # 默认端口 3200，连接 :9900

# 自定义参数
./scripts/start_recorder.sh --port 3200 --maestro-url http://localhost:9900

# 打开浏览器
open http://localhost:3200
```

`maestro-runner serve` 启动时会自动转发 WDA MJPEG 端口（9100），无需额外工具。

### 一键启动（AI 辅助）

让 AI 启动录制时，标准操作序列：
1. 检查 maestro-runner 是否在运行：`curl -s http://localhost:9900/health`
2. 如未运行，从 `.env` 读取 `APPLE_TEAM_ID`，启动 `maestro-runner --platform ios --team-id $TEAM_ID serve`
3. 启动 `./scripts/start_recorder.sh`
4. `open http://localhost:3200`

## 使用流程

1. 点击 **Start** 开始录制（自动 launch App 并配置 MJPEG 参数）
2. 在左侧设备镜像上**点击**目标元素
   - 系统自动解析 UI 层级 XML，找到最小可交互元素
   - 推荐定位策略（id > text > point），可手动切换
   - 支持 `index` 参数：当多个元素共享相同 id 时，自动计算索引
   - 执行真实操作 → 设备画面刷新 → 录制步骤
3. **鼠标悬停**设备镜像上的元素，显示元素信息（id、text、类型、区域）
4. 切换操作模式：
   - **Tap**：点击（默认）
   - **Swipe**：按住拖拽 = 滑动
   - **Input**：输入文本（在输入框中键入后回车）
   - **Back**：按 Home 键
   - **Wait**：添加等待步骤（仅录制，不执行）
   - **Assert**：添加断言步骤（仅录制，不执行）
5. **半自动断言**（操作后自动弹出）：
   - 操作执行后，系统自动检测页面变化，建议新出现的关键元素作为断言
   - 弹出面板显示"新增元素"和"当前页面所有 ID"（page 级 ID 排序靠前并默认选中）
   - 支持搜索过滤、选择后插入 Assert 或 Wait
   - **+ Page** 按钮：手动触发获取当前页面所有 ID
   - **自动断言开关**：控制操作后是否自动弹出断言建议面板
6. 右侧实时预览 **YAML** 或 **Python** 代码（Tab 切换）
7. 侧边栏可查看/删除已录制步骤
8. 点击 **Save** 保存到项目文件，或 **Copy** 复制代码

## 支持的操作类型

| 操作 | 模式 | YAML 输出 | Python 输出 |
|------|------|-----------|-------------|
| 点击（id/text/坐标） | Tap | `- tapOn: ...` | `m.tap(...)` |
| 点击（id + index） | Tap | `- tapOn: { id: "x", index: 0 }` | `m.tap(id="x", index=0)` |
| 长按 | Tap（自动检测） | `- longPressOn: ...` | `m.long_press(...)` |
| 输入文本 | Input | `- inputText: "..."` | `m.input_text("...")` |
| 删除文本 | Input | `- eraseText: N` | `m.erase_text(N)` |
| 滑动 | Swipe | `- swipe: { start, end }` | `m.swipe(start=..., end=...)` |
| 滚动 | Swipe | `- scroll: { direction }` | `m.scroll("DOWN")` |
| 返回（Home） | Back | `- pressKey: Home` | `m.back()` |
| 启动 App | — | `- launchApp: { appId }` | `m.launch_app(...)` |
| 停止 App | — | `- stopApp: { appId }` | `m.stop_app(...)` |
| 等待元素出现 | Wait | `- extendedWaitUntil: ...` | `m.wait_for(..., timeout=5000)` |
| 断言可见 | Assert | `- assertVisible: ...` | `m.assert_visible(...)` |

## 元素定位策略

点击设备画面时，系统自动从 WDA `/source` XML 中反向查找元素，按优先级推荐定位方式：

| 优先级 | 策略 | 条件 | 说明 |
|--------|------|------|------|
| 1 | `id`（accessibilityIdentifier） | 有 programmatic name | 始终优先推荐，即使非全局唯一也会加 `index` 参数 |
| 2 | `text`（label/value） | 文字唯一 | 中等置信度 |
| 3 | `point`（坐标百分比） | 始终可用 | 兜底策略 |

**特殊处理**：
- 排除根元素（Application/Window）和占屏面积 >80% 的大容器
- CONTAINS 歧义检测：如果 id 是另一个可见元素的子串，降低置信度
- 位置唯一性：同名 id 全局不唯一但仅一个包含点击坐标时，视为高置信度
- 就近邻搜索：点击空白区域时尝试找附近最相关的可交互元素

## 半自动断言

操作执行后系统自动对比操作前后的 UI 层级 XML，检测页面变化：

1. **新增元素检测**：提取操作后新出现的关键元素（Button、Cell、TextField 等非装饰类型）
2. **页面 ID 列表**：展示当前页面所有带 accessibilityIdentifier 的元素，排序逻辑：
   - **page 级 ID**（含 `page`、`home`、`login` 等关键词）排最前，默认选中第一个
   - 控件级 ID 次之
   - 装饰类 ID（含 `bg`、`icon`、`separator` 等）排最后
3. **搜索过滤**：面板顶部搜索框支持按 ID 名称过滤
4. **插入方式**：选中元素后可选择"插入 Assert"或"插入 Wait"（默认 5s 超时）

## 屏幕镜像

采用 MJPEG 流实现低延迟设备画面镜像：

- **优先方式**：WDA 原生 MJPEG 端口（9100）→ maestro-runner 自动 USB 转发 → FastAPI 代理
- **降级方式**：当 9100 不可用时，后端轮询 WDA 截图接口并转换为 MJPEG 流
- Start 录制时自动配置 WDA MJPEG 参数（fps=15, quality=40, scale=75%）

## 导出与保存

- **YAML** → 默认路径 `flows/recorded/test_recorded.yaml`
- **Python** → 默认路径 `pye2e/tests/recorded/test_recorded.py`
- 保存时可自定义路径

> **注意**：录制生成的 case 是初稿，正式使用前通常需要：
> - 开头添加 `stopApp` + `launchApp`（case 状态隔离）
> - 添加弹窗处理逻辑（`dismiss_popup` / `handle_page`）
> - 调整等待时间
> - 通过 `./scripts/run_e2e.sh` 正式验证

## 已知问题与兼容性

### maestro-runner point tap 不兼容 WDA 12.2.0+ / iOS 26+

maestro-runner v1.1.15 的 `point` 类型 tap 调用了 WDA 不兼容的端点 `/wda/tap`（缺少 session 前缀），导致坐标点击失败。

**已修复**：`recorder.py` 中 `_wda_tap_point()` 方法在 maestro-runner point tap 失败时，自动降级为直接调用 WDA session 接口 `POST /session/{sid}/wda/tap`。text 和 id 方式的 tap 不受影响。

### maestro-runner launch 超时

maestro-runner 的 `/launch` 接口在 iOS 26+ 上可能超时。`ensure_session()` 和 `do_launch()` 已添加 WDA 直接启动降级：`POST /session/{sid}/wda/apps/launch`。

### SpringBoard 上操作无效

WDA 只能操作前台 App 的元素，无法操作 iOS 桌面（SpringBoard）。录制控制台的 **Start** 按钮会自动 launch App，无需在桌面手动点击图标。如果 App 未在前台，先点 Start 或手动通过 maestro-runner launch。

### 操作响应速度（WDA 直连优化）

Recorder 所有操作（tap、swipe、input、source、screenshot 等）**直连 WDA session 接口**，绕过 maestro-runner 代理层。maestro-runner 仅用于初始化（启动 WDA、USB 端口转发）和降级。

| 操作 | maestro-runner 代理 | WDA 直连 |
|------|---------------------|----------|
| tap (text) | ~12-22s | **~0.9s** |
| tap (point) | ~5-6s | **~1.4s** |
| source XML | ~6s | **~0.5s** |
| element/at | ~0.5s | **~0.2s** |

**其他优化**：
- 断言建议改为**后台异步计算**，前端通过 `/api/action/suggestions` 轮询
- `before_xml` 使用缓存，source 缓存 TTL 5 秒

## 架构

```
浏览器 (http://localhost:3200)
  ↕ MJPEG 流 (<img> 标签直接展示 /api/mjpeg)
  ↕ REST API (操作执行 + 录制管理)
  ↓
录制后端 (FastAPI, recorder/app.py)
  ├── 屏幕镜像: WDA MJPEG (9100) → httpx proxy → /api/mjpeg
  │              降级: WDA screenshot → JPEG 转换 → MJPEG fallback
  ├── 元素定位: /source XML → element_picker.py → 最佳元素 + 策略
  ├── 悬停预览: mousemove → /api/element/at → 元素信息叠加层
  ├── 操作执行: 转发到 maestro-runner serve (:9900)
  ├── 页面变化: 操作前后 XML 对比 → 断言建议
  ├── 步骤录制: recorder.py → RecordedStep 列表
  └── 代码生成: codegen/ → YAML / Python (模板方法模式)
  ↓
maestro-runner serve (:9900)
  ├── WDA HTTP 端口转发 (go-ios, 8100-9099)
  └── WDA MJPEG 端口转发 (go-ios, 9100)
  ↓
WDA → iOS 真机
```

## API 参考（供扩展开发使用）

| 类别 | 路由 | 方法 | 说明 |
|------|------|------|------|
| 画面 | `/api/mjpeg` | GET | MJPEG 视频流（优先 WDA 原生，降级截图轮询） |
| 设备 | `/api/device` | GET | 设备信息 |
| 设备 | `/api/health` | GET | 健康检查 |
| 录制 | `/api/record/start` | POST | 开始录制 |
| 录制 | `/api/record/stop` | POST | 停止录制 |
| 录制 | `/api/record/steps` | GET | 获取步骤列表 |
| 录制 | `/api/record/steps/{i}` | DELETE | 删除步骤 |
| 录制 | `/api/record/steps/{i}` | PUT | 修改步骤 |
| 操作 | `/api/action/tap` | POST | 点击 + 录制（断言建议异步，通过 suggestions 获取） |
| 操作 | `/api/action/input` | POST | 输入 + 录制（返回断言建议） |
| 操作 | `/api/action/swipe` | POST | 滑动 + 录制（返回断言建议） |
| 操作 | `/api/action/scroll` | POST | 滚动 + 录制 |
| 操作 | `/api/action/back` | POST | 返回 + 录制（返回断言建议） |
| 操作 | `/api/action/launch` | POST | 启动 App + 录制（返回断言建议） |
| 操作 | `/api/action/stop` | POST | 停止 App + 录制 |
| 操作 | `/api/action/wait` | POST | 添加等待步骤（timeout 默认 5000ms） |
| 操作 | `/api/action/assert_visible` | POST | 添加断言步骤 |
| 断言 | `/api/action/suggestions` | GET | 轮询获取最近操作的断言建议（异步计算） |
| 断言 | `/api/page_ids` | GET | 获取当前页面所有 ID（含排序和 page 级标记） |
| 定位 | `/api/element/at` | POST | 坐标反向定位元素（悬停预览 + 点击定位） |
| 定位 | `/api/source` | GET | 获取 UI 层级 XML |
| 导出 | `/api/export/yaml` | GET | 导出 YAML |
| 导出 | `/api/export/pycase` | GET | 导出 Python |
| 导出 | `/api/export/save` | POST | 保存到文件 |

## 代码结构

```
recorder/
├── __init__.py
├── __main__.py              # python -m recorder 入口
├── app.py                   # FastAPI 后端 (REST API + MJPEG 流)
├── recorder.py              # 录制核心引擎 (步骤管理 + maestro-runner 操作 + 页面变化检测)
├── element_picker.py        # 元素反向定位 (坐标 → 最佳元素 + 策略推荐 + index 支持)
├── requirements.txt         # 依赖
├── codegen/
│   ├── base.py              # 代码生成器基类 (模板方法模式)
│   ├── yaml_gen.py          # Maestro YAML 生成器
│   └── pycase_gen.py        # Python case 生成器
└── static/
    └── index.html           # 前端单页应用 (MJPEG 镜像 + 操作面板 + 断言面板)
```

## 依赖

```
fastapi
uvicorn[standard]
httpx           # MJPEG 流代理
```

MJPEG 端口转发由 `maestro-runner serve` 自动完成（go-ios），无需额外 Python 依赖。
