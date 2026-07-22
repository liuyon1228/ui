# sc-ios-auto-test 框架主要优化记录

> 本文档汇总 **Case Recorder + E2E 测试框架** 在历史迭代中的主要优化点。  
> 来源：Git 提交记录、对话会话中的 ws 版本迭代（`20260629-ws2` ~ `ws13`）、以及 `docs/recording-ops.md` 运维实践。  
> 当前 Recorder 构建版本：**`20260629-ws13`**

---

## 概述

本框架围绕 **iOS UI 自动化录制 → 生成 YAML/Python → pytest 回放 → HTML 报告** 闭环构建。优化遵循原则：

1. **不随意改动框架结构**（设备镜 + 侧栏步骤 + 代码区三栏布局保持不变）
2. **优先解决响应慢、点击无反应、报告缺失** 等阻塞性问题
3. **录制交互样式**（十字光标 + 操作中转圈）经用户确认后恢复，不再擅自修改

---

## 版本时间线（Recorder 前端 / 后端）

| 版本 | 主题 | 关键改动 |
|------|------|----------|
| 初始 | 录制性能 | WDA 直连、tap 响应、元素识别、步骤持久化 |
| ws2 | 设备画面 | WebSocket 画面流 + HTTP 截图轮询兜底；版本号标识；缓存破坏 |
| ws3 | 稳定性 | 修复 JS 语法错误导致整页脚本失效；`sc-keep` 保活；启动健康检查 |
| ws4 | 启动/加载 | WDA 后台初始化；`/api/ping` `/api/ready` `/api/bootstrap`；并行首屏加载 |
| ws5 | Run 体验 | 录制中禁止 Run；失败摘要；用例结束不刷新页面、软恢复设备 |
| ws6 | 交互（部分已回滚） | 上下拖拽滚动 App、页面可滚动 — **录制光标 grab 样式已撤销** |
| ws7 | 用例目录/报告 | 用例目录下拉、Run Dir、报告快捷链接 `/api/report/view` |
| ws8 | 日志布局 | 运行日志回内嵌同页；高度分割条可调；轻量 UI 文案 |
| ws9 | 日志过滤 | 重复/噪声日志折叠；保留 PASSED/FAILED/报告路径等关键行 |
| ws10 | 运行进度 | 阶段标签 + 用时；设备断开说明；失败原因解析 |
| ws11 | 录制交互恢复 | 十字光标 + busy 转圈；撤销 ws6 的 grab/上下滑滚动 |
| ws12 | 布局固定 | 整页 `100vh` 固定；代码区 `.code-area` 独立滚动 |
| ws13 | 步骤编辑 | 插入/编辑步骤非模态浮窗；设备画面拾取 Locator |

---

## 一、录制引擎性能优化（`recorder/recorder.py`）

### 1.1 问题根因（早期）

| 问题 | 原因 |
|------|------|
| 点击响应 10–20s | 每次 tap 同步拉 `/source` UI 树 + 截图 |
| 点击无反应 | 元素 id 误识别（如 Tab「派对」→ `empty set background image`） |
| Start 慢 ~4s | 每次 Start 完整 relaunch App |
| health 卡顿 | 频繁 `lsof` 轮询 |

### 1.2 已实施优化

| 优化项 | 说明 | 效果 |
|--------|------|------|
| 去掉 tap 后同步截图 | 操作不再阻塞等截图 | 响应快约 1–3s |
| 操作 settle 缩短 | `0.6s → 0.2s`，去掉 0.8s 页面变化阻塞 | 点击后更快返回 |
| **坐标兜底** | id/text 失败时自动用点击坐标 tap | 设备必有反应 |
| id 识别修复 | 排除带空格的描述性 name | 「派对」等走 text 策略 |
| accessibility id + index | 支持更精准定位 | 减少误匹配 |
| UI source 后台预取 + 缓存 | 约 10s TTL | 减少点击时等待 |
| Start 改为 activate | 非 force relaunch | Start 快约 3s |
| App 启动等待 | `_POST_LAUNCH_SETTLE_SEC` 2.0 → 1.2 | 略减启动耗时 |
| WDA 直连（Git: f544f82） | Recorder 直连 WDA 命令通道 | 操作响应 ~22s → ~0.9s |

### 1.3 前端配合（录制操作）

- `_actionBusy` 防重复点击
- hover 元素缓存（`_lastHoverPick`）减少重复 `/api/element/at`
- 操作失败 Toast 提示
- busy 态：`cursor: wait` + 中央转圈 + 半透明遮罩

---

## 二、录制 Web 控制台（`recorder/static/index.html` + `recorder/app.py`）

### 2.1 设备画面

| 优化 | 说明 |
|------|------|
| HTTP JPEG 轮询 | `/api/screen/jpeg`，WebSocket 失败时自动降级 |
| 首帧加速 | `?fast=1` 低质量首帧 |
| MJPEG boundary 修复 | MIME boundary 与 WDA 帧 delimiter 对齐 |
| 连接状态徽章 | pending / ok / error 分阶段提示 |
| placeholder 分阶段文案 | 连接中 / WDA 会话 / 画面流 |

### 2.2 页面加载

| 优化 | 说明 |
|------|------|
| bootstrap + ready 并行 | 减少串行等待 |
| 代码预览懒加载 | 首屏不请求 export，切换 Tab 再加载 |
| 无缓存 meta + buildTag | 避免浏览器缓存旧 JS |
| `sc-open` 带时间戳 | 强制加载新页面 |

### 2.3 录制步骤持久化

- 刷新页面后步骤**不清除**（后端内存 + `/api/record/steps` 恢复）
- Start 录制：有步骤时 `clear_steps: false`，继续录制而非清空
- 步骤 CRUD：插入、编辑、删除（Git: 799732b）

### 2.4 步骤编辑（ws13）

- 插入/编辑改为**右上角浮动面板**，无全屏遮罩
- 弹窗打开时可继续操作页面
- 点击设备画面 → 自动填入 Locator JSON（不触发 tap）
- 侧栏切换定位策略同步更新 Locator 字段

### 2.5 布局（ws12）

- `html/body` 固定 `100vh`，禁止整页滚动
- 代码预览区 `.code-area` 内部滚动
- Steps 列表、运行日志各自独立滚动

### 2.6 用例运行 UI（ws5–ws10）

| 功能 | 说明 |
|------|------|
| 录制中 Run 拦截 | 弹窗「请先暂停录制」+ 后端 `recording_active` |
| 运行日志内嵌 | 代码区底部分割条可调高度 |
| 日志过滤 | 折叠重复等待、urllib3 警告等噪声 |
| 运行进度 | phase 标签、elapsed、最新日志摘要 |
| 设备断开说明 | 用例运行中画面不可用属正常 |
| 失败摘要 | 解析 pytest/Maestro 错误行 |
| 报告链接 | `📊 打开 HTML 报告` → `/api/report/view/<slug>` |
| 用例结束 | 不 `location.reload()`，调用 `restoreRecorderAfterTest()` |

### 2.7 用例目录（ws7）

- `GET /api/test/catalog` 扫描 `pye2e/tests/`、`flows/recorded/`
- 目录下拉 + 用例下拉 + **Run Dir**

---

## 三、启动与服务稳定性（`scripts/`）

### 3.1 `./sc` 统一入口

- 无需 `source` 即可 `./sc start|run|report|status|help`
- 等价于 `scripts/recording_shortcuts.sh` 中的 `sc-*` 函数

### 3.2 启动流程（ws4）

```
./sc start
  → maestro serve (9900)
  → Recorder HTTP (3200) 先 /api/ping
  → 后台 WDA 会话 /api/ready（不阻塞 HTTP）
  → 截图接口健康检查
```

### 3.3 保活与诊断

| 命令 | 作用 |
|------|------|
| `./sc keep` | 前台守护，Recorder/maestro 掉线自动重启 |
| `./sc status` | 端口 + health；未启动时明确提示 |
| `./sc logs` | 实时日志（需 Ctrl+C 退出） |

---

## 四、报告系统（`pye2e/lib/report_utils.py` + `conftest.py`）

### 4.1 按用例名归档（核心需求）

| 规则 | 路径 |
|------|------|
| 每个用例独立目录 | `reports/cases/<用例名>/` |
| 同名重跑 | **覆盖**该目录 |
| 不同用例 | **保留**各自目录 |
| 会话 staging | `reports/recorder_session/` |

### 4.2 slug 推导

```
pye2e/tests/recorded/test_room_1234.py::test_recorded  →  test_room_1234
flows/recorded/test_foo.yaml::recorded::test_foo         →  test_foo（理想）
```

> **已知问题**：YAML nodeid 含双 `::` 时可能生成过长 slug（如 `test_profile_123__recorded__test_profile_123`），待修复 `slug_from_nodeid`。

### 4.3 报告生成增强

- `promote_case_report()`：每个用例 call 结束后归档 flow + 视频 + HTML
- `finalize_report()`：优先从磁盘 `flows/` 重建，避免 serve 空内存覆盖
- `run_pytest.sh`：运行前解析并打印 Case report 路径
- `./sc report <用例名>`：打开 `reports/cases/<用例名>/report.html`
- conftest：修复 `pytest_runtest_logfinish` hook 签名错误（pytest 9.x 兼容）

### 4.4 E2E 脚本修复

- `run_e2e.sh` 读取 `.env` 中 `MAESTRO_WDA_BUNDLE_ID`
- 避免与录制环境端口冲突时的误报路径

---

## 五、框架底层能力（Git 历史）

以下为核心框架能力，非单次会话优化，但与录制/回放质量密切相关：

| 提交/模块 | 能力 |
|-----------|------|
| `aa05e00` Case Recorder | Web 录制控制台初版 |
| `f544f82` WDA 直连 | Recorder 操作响应数量级提升 |
| `799732b` 步骤编辑 | 插入 / 修改 / 删除录制步骤 |
| `c4d609a` tap 失败检测 | maestro-runner 侧失败可感知 |
| `59bb98e` PopupHandler | 统一弹窗关闭（OCR + 模板 + 规则） |
| `c20da6f` OpenCV 模板 | 图形化关闭按钮识别 |
| `fcde387` 自动录屏 | ffmpeg + WDA MJPEG → 报告视频 |
| `37403c4` Run 按钮 | Recorder 内 Run 走 `run_e2e.sh` / pytest 链路 |
| YAML + Python 双轨 | `flows/recorded/*.yaml` + `pye2e/tests/recorded/*.py` |

---

## 六、录制/回放最佳实践（经验总结）

### 6.1 稳定用例编写

- **避免**断言动态数字（`id="1"`、`id="0"`）、时间戳（`06/25 18:33`）
- **优先**断言稳定页面元素（Tab 名、固定按钮 id）
- 弹窗类元素（如 `dynamic post tag close ic`）仅在特定状态出现，不宜硬断言

### 6.2 命令规范

```bash
cd /Users/user/Desktop/ScUi/sc-ios-auto-test

./sc start                    # 启动（非 sc-start，除非 source 过）
./sc run test_room_1234       # 短名即可
./sc report test_room_1234    # 打开报告
```

### 6.3 常见问题

| 现象 | 处理 |
|------|------|
| `sc-run: command not found` | 使用 `./sc run` 或先 `cd` 到项目目录 |
| 录制页无画面 | 强刷；确认 build 版本；`./sc status` |
| 录屏 mp4 为空 | pytest 占用 MJPEG :9100，不影响断言 |
| 测试通过无 report.html | 检查 `reports/cases/<用例名>/flows/` 是否有 flow JSON |

---

## 七、已知待改进项

| 项 | 说明 |
|----|------|
| YAML slug 过长 | `slug_from_nodeid` 对 `recorded::test_xxx` 格式需特判 |
| maestro finalize 偶发断连 | YAML 用例跑完后 `RemoteDisconnected` |
| `recording-ops.md` 版本号 | 文档中部分仍写 ws10，应以页面 buildTag 为准 |
| ws6 上下滑滚动 | 已撤销（干扰点击录制）；若需浏览 App 可用 Swipe 模式 |

---

## 八、相关文件索引

| 路径 | 职责 |
|------|------|
| `recorder/recorder.py` | 录制引擎、WDA 操作、步骤记录 |
| `recorder/app.py` | FastAPI、画面流、Run 测试、报告 API |
| `recorder/static/index.html` | 录制 Web UI |
| `scripts/start_recording.sh` | 启动 maestro + Recorder |
| `scripts/run_pytest.sh` | 单独跑 pytest + 报告路径 |
| `scripts/recording_shortcuts.sh` | `sc-*` 函数 |
| `sc` | 统一 CLI 入口 |
| `pye2e/lib/report_utils.py` | 报告归档、slug、finalize |
| `conftest.py` | pytest 钩子、YAML 收集、录屏 fixture |
| `docs/recording-ops.md` | 日常操作手册 |

---

## 附录：Recorder API 增量一览

| 端点 | 用途 |
|------|------|
| `GET /api/ping` | HTTP 就绪探测 |
| `GET /api/ready` | WDA 会话阶段与错误 |
| `GET /api/bootstrap` | 首屏并行数据 |
| `GET /api/screen/jpeg` | 设备截图轮询 |
| `GET /api/test/catalog` | 用例目录扫描 |
| `GET /api/test/status` | Run 进度与过滤日志 |
| `GET /api/report/view/{slug}` | 浏览器打开 HTML 报告 |
| `POST /api/export/run` | 保存并运行（含 recording 拦截） |

---

*文档生成日期：2026-06-29 · 对应 Recorder build `20260629-ws13`*
