# maestro-runner 开发与更新

## 工程路径

| 路径 | 说明 |
|------|------|
| `/Users/user/Documents/Cursor/maestro-runner-dev` | maestro-runner 源码（Go） |
| `<project>/bin/maestro-runner` | 工程内置的可执行文件 |

## 关键源码结构

```
maestro-runner-dev/
├── main.go
├── pkg/
│   ├── cli/
│   │   ├── cli.go             # CLI 入口，注册 test/serve/wda 子命令
│   │   ├── test.go            # test 模式（批量执行 flow）
│   │   ├── serve.go           # serve 模式（HTTP API 长驻服务）
│   │   ├── ios.go             # iOS 设备管理和 WDA 驱动创建
│   │   └── android.go         # Android 设备管理
│   ├── server/
│   │   ├── server.go          # HTTP serve 模式主逻辑（路由、executeStep）
│   │   ├── handlers.go        # API 路由处理（tap/visible/run_flow/report 等）
│   │   ├── recorder.go        # 报告录制器（mergeFlowCommands 等）
│   │   ├── server_test.go     # server 单元测试
│   │   └── recorder_test.go   # recorder 单元测试
│   ├── logger/
│   │   └── logger.go          # 全局文件日志（写入 maestro-runner.log）
│   ├── executor/              # flow 执行引擎
│   │   ├── runner.go          # 批量执行多个 flow
│   │   └── flow_runner.go     # 单个 flow 执行
│   ├── driver/
│   │   └── wda/               # iOS WDA 驱动
│   │       ├── driver.go      # WDA 驱动实现
│   │       ├── commands.go    # WDA HTTP API 调用
│   │       └── setup.go       # WDA 构建和安装
│   ├── flow/                  # YAML flow 解析
│   ├── report/                # 报告生成（HTML/JUnit/Allure）
│   └── core/                  # 核心类型（Driver、ElementInfo、Bounds 等）
└── go.mod
```

## /source 接口数据链路

serve 模式 `GET /source` 返回的是**纯 XML 文本**（非 JSON）：

```
WDA (iPhone:8432) → JSON {"value":"<xml>"}
  → client.go Source() 解析 JSON 提取 value → 纯 XML string
  → driver.go Hierarchy() → []byte(xml)
  → handlers.go handleSource() → w.Write(data) → 纯 XML 文本
```

关键源码文件：
- `pkg/server/handlers.go` — `handleSource()` 调用 `driver.Hierarchy()`
- `pkg/driver/wda/driver.go` — `Hierarchy()` 调用 `client.Source()` 返回 XML 的 `[]byte`
- `pkg/driver/wda/client.go` — `Source()` 从 WDA 的 JSON 响应中提取 `value` 字段

> **注意**：`handleSource` 设置了 `Content-Type: application/json`，但实际写入的是纯 XML，这是一个历史遗留的 Content-Type 不精确问题。Python 端用 `resp.text` 获取 XML 字符串是正确做法。

## 关键机制

### logger 日志

`pkg/logger/logger.go` 提供全局文件日志，通过 `logger.Init(path)` 初始化。

- **test 模式**：`test.go` 中自动调用 `logger.Init(outputDir/maestro-runner.log)`
- **serve 模式**：`serve.go` 中当 `--output` 指定时调用 `logger.Init(outputDir/maestro-runner.log)`
- WDA 驱动的底层 HTTP 调用会自动写入 `[DEBUG]` 级别日志
- `server.go` 的 `executeStep()` 会记录每个 API 调用的类型和耗时

### serve 模式与 test 模式的区别

| 维度 | test 模式 | serve 模式 |
|------|-----------|------------|
| 用途 | 批量执行 YAML flow | 提供 HTTP API 给外部程序调用 |
| 生命周期 | 执行完所有 flow 后退出 | 长驻运行直到 SIGINT |
| 日志 | 自动写入 maestro-runner.log | 需 `--output` 参数才写入 |
| 报告 | 自动生成 HTML/JUnit | 通过 /report/* API 手动控制 |

## 更新流程（必须遵守）

修改 maestro-runner 代码时，严格按以下顺序执行：

1. **修改代码** — 在 `/Users/user/Documents/Cursor/maestro-runner-dev` 中修改
2. **补充单元测试** — 根据现有 `*_test.go` 的风格补充对应测试
3. **运行全部测试** — 确保所有测试通过后才能 build

```bash
cd /Users/user/Documents/Cursor/maestro-runner-dev
go test ./pkg/server/ -v -count=1
```

4. **build 替换** — 测试全部通过后，编译并替换本地可执行文件

```bash
cd /Users/user/Documents/Cursor/maestro-runner-dev
go build -o <project>/bin/maestro-runner .
maestro-runner --version   # 验证版本
```

> **禁止跳过测试直接 build。** 如果测试未通过，必须先修复再 build。
