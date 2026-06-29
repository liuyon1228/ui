# sc-ui-e2e

**合并框架**：UIcase 的稳定外部 WDA + sc-ios-auto-test 的 Case 录制与 pytest 运行。

> 不修改原 `UIcase/` 和 `sc-ios-auto-test/` 目录，本目录为独立新工程。

## 为什么需要这个框架？

| 问题 | sc-ios-auto-test (maestro) | UIcase (外部 WDA) | sc-ui-e2e |
|------|---------------------------|-------------------|-----------|
| WDA 中断 | 频繁（serve 管理 WDA，端口冲突） | 稳定（Xcode 长会话） | ✅ 外部 WDA |
| Case 录制 | ✅ Recorder :3200 | ❌ 无 | ✅ 保留 Recorder |
| Python 测试 | ✅ pytest | ❌ Midscene AI | ✅ 保留 pytest |
| Run 后断连 | Run 会 kill serve | N/A | ✅ 不杀 serve |

## 架构

```
iPhone (WDA via Xcode)
    ↕ iproxy :8100
serve_bridge :9900  ← maestro 兼容 API，不管理 WDA
    ↕
Case Recorder :3200  ← 录制 YAML / Python case
    ↕
run_e2e.sh → pytest (pye2e/tests/)
```

## 快速开始

### 1. 启动外部 WDA（一次性，保持运行）

```bash
# 终端 1：Xcode 中对 WebDriverAgentRunner 点 Product → Test

# 终端 2：端口转发
cd sc-ui-e2e
./scripts/start_iproxy.sh

# 验证
./scripts/check_wda.sh
```

### 2. 启动录制

```bash
# 终端 3
./scripts/start_recording.sh
# 浏览器打开 http://localhost:3200
```

### 3. 运行测试

```bash
# Python case（推荐）
./scripts/run_e2e.sh pye2e/tests/recorded/test_test12345.py

# 冒烟
./scripts/run_e2e.sh -m smoke
```

## 目录结构

```
sc-ui-e2e/
├── wda/                 # 外部 WDA 客户端
├── serve_bridge/        # maestro 兼容 HTTP 桥（替代 maestro-runner serve）
├── recorder/            # Case 录制控制台（来自 auto-test）
├── pye2e/               # Python 测试用例
├── flows/               # YAML 用例（需 ENABLE_MAESTRO_YAML=1）
├── server/              # UI 解析 Server (:3100)
├── scripts/
│   ├── check_wda.sh     # 检查 WDA 就绪
│   ├── start_iproxy.sh  # iproxy 端口转发
│   ├── start_recording.sh
│   └── run_e2e.sh
└── bin/maestro-runner   # 符号链接（仅 YAML 混合模式可选）
```

## 与原版对比

| 能力 | sc-ios-auto-test | sc-ui-e2e |
|------|------------------|-----------|
| WDA 启动 | maestro-runner 自动 | 手动 Xcode + iproxy |
| 录制 | ✅ | ✅ |
| Python Run | ✅（会中断 WDA） | ✅（不中断） |
| YAML Run | ✅ | 默认关闭，可开 HYBRID |
| Midscene AI 用例 | ❌ | ❌（仍在 UIcase） |

## 常见问题

**Q: 录制页黑屏？**
```bash
./scripts/check_wda.sh    # WDA 是否存活
./scripts/start_recording.sh  # 重启 serve_bridge + Recorder
```

**Q: 和 UIcase 的关系？**
- UIcase：Midscene AI 视觉驱动测试（YAML `aiAct`）
- sc-ui-e2e：元素定位录制 + pytest（`m.tap(id=...)`）
- 两者共用同一套外部 WDA（`:8100`），但不要同时跑

**Q: 和 sc-ios-auto-test 的关系？**
- 代码从 auto-test 复制并适配，原目录未改动
- 主要差异：`serve_bridge` 替代 `maestro-runner serve` 管理 WDA
