# sc-ios-auto-test

SoulChill 移动端 E2E 自动化测试框架：基于 **maestro-runner + pytest**，支持 **iOS / Android** 真机与模拟器，提供 Web 录制控制台一键生成 YAML / Python 用例。

| 能力 | 说明 |
|------|------|
| 录制 | 浏览器镜像真机画面，点击即录制，导出 YAML / Python |
| 执行 | `./sc run` / `./scripts/run_e2e.sh` 统一调度 YAML + Python |
| 报告 | 按用例归档 HTML（截图 / 录屏），`./sc report` 一键打开 |
| 弹窗 | 统一 `PopupHandler`（规则 + OCR / 模板匹配） |
| 平台 | iOS 默认；Android 加 `--platform=android` |

> App：`live.soulchill.ios` / `com.live.soulchill`

---

## 5 分钟上手

### 1. 环境

| 依赖 | 要求 |
|------|------|
| macOS + Xcode | iOS 真机 / 模拟器 |
| Python | ≥ 3.10 |
| Java | ≥ 17（仅 Maestro CLI 模拟器场景需要） |
| maestro-runner | 已内置 `bin/maestro-runner` |
| Android SDK | 可选，跑 Android 时需要 |

```bash
# Python 依赖（UI Server / Recorder）
cd server && pip install -r requirements.txt && cd ..
cd recorder && pip install -r requirements.txt && cd ..

# 把内置引擎加入 PATH（当前终端）
export PATH="$(pwd)/bin:$PATH"
```

### 2. 配置

```bash
cp .env.example .env
```

必填项（编辑 `.env`）：

- `APPLE_TEAM_ID` — iOS 真机签名
- `APP_ID_IOS` / `APP_ID_ANDROID`
- 登录相关用例：`TEST_PHONE` / `TEST_PASSWORD`

### 3. 日常命令（推荐）

```bash
./sc start                                 # 启动录制：serve + Recorder → http://localhost:3200
./sc run test_message_tab_filter_display   # 跑单个用例（自动找 .py / .yaml）
./sc report test_message_tab_filter_display
./sc status                                # 看端口是否就绪
./sc stop                                  # 停录制相关服务
```

完整 E2E（会自行启停 UI Server + serve）：

```bash
./scripts/run_e2e.sh pye2e/tests/recorded/test_message_tab_filter_display.py
./scripts/run_e2e.sh --platform=android -m smoke
```

---

## 项目结构

```
sc-ios-auto-test/
├── sc                      # 快捷 CLI（start / run / report / stop）
├── .env.example            # 环境变量模板（勿提交 .env）
├── pytest.ini              # 统一收集 YAML + Python
├── conftest.py             # Maestro fixture、报告归档
├── bin/maestro-runner      # 真机执行引擎（内置）
├── scripts/                # 运行与录制脚本
│   ├── run_e2e.sh          # 正式跑测入口
│   ├── run_pytest.sh       # 复用已启动的 serve 跑单测
│   ├── start_recording.sh  # 一键录制环境
│   └── open_report.sh      # 打开 HTML 报告
├── flows/                  # YAML 用例
│   ├── common/             # 可复用子流程（login / logout…）
│   ├── message/ login/ …   # 按模块划分
│   └── recorded/           # 录制导出的 YAML
├── pye2e/                  # Python 用例与库
│   ├── lib/                # Maestro 封装、UIHelper、PopupHandler…
│   └── tests/              # auth/、recorded/
├── recorder/               # Case Recorder（:3200）
├── server/                 # UI 解析 + OCR（:3100，YAML 侧用）
├── drivers/                # WDA / Android 驱动说明
├── docs/                   # 操作手册（见文末）
└── reports/cases/          # 用例报告（git 忽略）
```

---

## 录制用例

1. USB 连接已信任的 iPhone（或配置好的 Android）
2. `./sc start`（Android：`./scripts/start_recording.sh --platform android`）
3. 浏览器打开 http://localhost:3200
4. 点 **Start** → 在设备镜像上操作 → 步骤自动落入右侧列表
5. 可用「操作后自动弹出断言建议」插入 Assert / Wait
6. **Save** 导出到 `pye2e/tests/recorded/` 或 `flows/recorded/`
7. `./sc run <用例名>` 回放；`./sc report <用例名>` 看报告

录制控制台细节：[docs/recording-ops.md](docs/recording-ops.md)、[`.cursor/skills/e2e-test-dev/case-recorder.md`](.cursor/skills/e2e-test-dev/case-recorder.md)

---

## 编写与规范（简要）

- **正式跑测**请用 `./scripts/run_e2e.sh` 或 `./sc run`，不要裸跑 `pytest`（除非 serve 已就绪且仅在调试）
- Python 用例推荐结构：`Elements` 常量 + `UIHelper` + `PopupHandler`（样例：`pye2e/tests/recorded/test_profile_credit_score_records.py`）
- 断言：先 `wait` / `tap_and_wait`，再 `assert_visible(..., message="中文说明")`
- maestro-runner 用 **CONTAINS** 匹配 id，命名避免互相包含（如用 `tab_profile` 而非 `tab_me`）
- 平台标记：`@pytest.mark.ios_only` / `android_only`，详见 [docs/platform-cases.md](docs/platform-cases.md)

---

## 报告与媒体

- 单用例报告：`reports/cases/<用例名>/report.html`
- 环境变量：`CASE_SCREENSHOTS` / `CASE_RECORDING` / `CASE_STEP_SCREENSHOTS`（默认开启）
- 打开报告：`./sc report <用例名>` 或 `./scripts/open_report.sh <用例名>`

更多：[docs/case-media-guide.md](docs/case-media-guide.md)

---

## 常用端口

| 端口 | 服务 |
|------|------|
| 9900 | maestro-runner serve |
| 3200 | Case Recorder |
| 3100 | UI / OCR Server（`run_e2e.sh` 自动启停） |
| 9100 | WDA MJPEG 画面流（录制镜像） |

---

## 文档索引

| 文档 | 内容 |
|------|------|
| [docs/e2e-operations.md](docs/e2e-operations.md) | **推荐入口**：环境、运行、录制、排障 |
| [docs/recording-ops.md](docs/recording-ops.md) | `./sc` 与录制运维 |
| [docs/android-setup.md](docs/android-setup.md) | Android 配置 |
| [docs/platform-cases.md](docs/platform-cases.md) | 双端用例规范 |
| [docs/case-media-guide.md](docs/case-media-guide.md) | 截图 / 录屏 / 报告 |
| [docs/framework-optimizations.md](docs/framework-optimizations.md) | 框架优化记录 |
| [docs/ai-prompt-framework-optimize.md](docs/ai-prompt-framework-optimize.md) | 给其他同学用的优化提示词 |
| [AGENTS.md](AGENTS.md) | AI / Agent 入口 |

Cursor Skills（编写用例时自动参考）：`.cursor/skills/e2e-test-dev/`、`e2e-recorder-ops/`、`e2e-case-authoring/`、`code-gg/`

---

## 注意事项

- `.env` 含账号与 Team ID，**不要提交**（已在 `.gitignore`）
- `reports/`、`logs/`、`cache/`、Android `*.apk` 均为本地产物，不入库
- iOS WebView 内 DOM 不可靠，优先原生 id / OCR / 坐标降级
- 录制导出的 case 是初稿，正式入库前建议补弹窗处理、等待与中文断言说明
