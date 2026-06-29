# maestro-runner 实际遇到的问题

> 整理自 SoulChill iOS 自动化测试搭建过程中的**真实踩坑记录**（iPhone11 · Personal Team · 2026-06）。  
> 不含项目文档里的通用项，只记录对话中实际出现过的报错和现象。

---

## 问题一览

| # | 问题 | 出现阶段 |
|---|------|----------|
| 1 | Personal Team WDA 签名失败 | 首次跑 `./scripts/run_e2e.sh -m smoke` |
| 2 | 冒烟 `detected state: unknown` | WDA 构建成功后，pytest 执行阶段 |
| 3 | 端口占用 / 重复启动 maestro-runner | 多次启动服务时 |
| 4 | 录制页连接失败（Stopped / 黑屏） | 打开 http://localhost:3200 录制 |
| 5 | 开始录制点击报 502（WDA 端口 8432 vs 8386） | 点 Start 后点击设备画面 |
| 6 | `/source` Read timed out | 点击设备画面拾取元素 |
| 7 | 运行过程中服务中断（综合） | 录制 / 跑测试过程中 |
| 8 | Recorder 点 Run 后测试完录制挂了 | 录制页 Run 用例后 |
| 9 | 后台进程 exit 137 | Cursor / IDE 启动的后台服务 |

---

## 1. Personal Team WDA 签名失败

### 经过

多次执行 `./scripts/run_e2e.sh -m smoke`，均在 **WDA 构建阶段**失败，pytest 从未执行。先后尝试过 `.env.example` 里的 Team ID 和 `--team-id=G2CZHBTNV9`。

### 报错

**第一次（`.env` 用 DVLZ5D3CLN）：**
```
No Account for Team "DVLZ5D3CLN". Add a new account in Accounts settings...
No profiles for 'com.facebook.WebDriverAgentRunner.xctrunner' were found
```

**改用 Personal Team G2CZHBTNV9 后：**
```
The app identifier "com.facebook.WebDriverAgentRunner.xctrunner"
cannot be registered to your development team because it is not available.
```

### 原因

两层问题叠在一起：
- `.env.example` 的 Team ID 与 Xcode 实际登录账号不一致（Keychain 有证书但 Xcode 没登录同样不行）
- Personal Team 无法注册 Facebook 默认 WDA Bundle ID

### 解决

改用 Personal Team + 自定义 Bundle ID，写入 `.env`：
```bash
APPLE_TEAM_ID=G2CZHBTNV9
MAESTRO_WDA_BUNDLE_ID=dev.yongliu.WebDriverAgentRunner
```

之后 WDA 首次构建成功，日志出现 `Using cached WebDriverAgent build (...)`。

---

## 2. 冒烟 `detected state: unknown`

### 经过

WDA 构建和 serve 启动都成功了，但 `./scripts/run_e2e.sh -m smoke` 执行过程中多个用例报 `detected state: unknown`。测试还曾被中途打断过。

### 现象

- maestro-runner serve 正常（9900 health OK）
- pytest 大量失败，状态识别全是 `unknown`
- 手动探测：`curl localhost:8432/status` 连不上，`8386` 才有响应

### 原因

maestro-runner 实际把 WDA 转发在 **8386**，而 UI Server / check_ui 默认连 **8432**。端口错了，页面状态识别全部 502 → `unknown`。

### 解决

```bash
export WDA_PORT=8386
export MAESTRO_WDA_BUNDLE_ID=dev.yongliu.WebDriverAgentRunner
./scripts/run_e2e.sh -m smoke
```

---

## 3. 端口占用 / 重复启动

### 经过

终端里再次启动 maestro-runner 时报错；或清理后仍启动失败。

### 报错

```
listen tcp :8386: bind: address already in use
ERROR: [Errno 48] address already in use (3200)
```

### 原因

- 旧 maestro-runner 仍占着 9900 / 8386 / 9100（例如 PID 77478），又启了新实例
- macOS 上 `lsof -ti :9900,:8386` **逗号写法无效**，以为清理了实际没 kill 到
- Recorder 旧进程占 3200，新实例 bind 失败

### 解决

```bash
for p in 9900 8386 9100 3200; do
  lsof -tiTCP:$p -sTCP:LISTEN | xargs kill -9 2>/dev/null
done
pkill -f "maestro-runner.*serve" 2>/dev/null
```

**经验：** 启动前先 `curl :9900/health`，已经 OK 就不要重复启 serve。

---

## 4. 录制页连接失败（Stopped / 黑屏）

### 经过

打开 http://localhost:3200，页面显示 **Stopped**，设备画面加载不出来。你反馈「看起来是链接失败了」。

### 现象

- 录制页状态 Stopped，MJPEG 黑屏
- `curl http://localhost:9900/health` → ✅ OK
- `curl http://localhost:8386/status` → ❌ Connection refused
- 日志：`could not connect to phone, error code:3`

### 原因

**僵尸 serve** — maestro-runner 进程还在，手机端 WDA 已断开。health 只检查 Go 进程，不代表 WDA 转发链路正常。只重启 Recorder 无法恢复。

### 解决

整套重启（不是只重启 Recorder）：
```bash
./scripts/start_recording.sh
```
浏览器刷新，点 **Start**。

---

## 5. 开始录制点击报 502（WDA 端口 8432 vs 8386）

### 经过

设备信息 `/api/device` 正常，点 **Start** 后点击设备画面录制，报错。你发了截图反馈「开始录制 报错」。

### 现象

- `/api/device` 返回 iPhone11 信息 ✅
- 点击画面 → `/api/element/at` 返回 **502**

### 原因

Recorder 直连 WDA 时写死 **8432**，maestro-runner 实际 WDA 在 **8386**。Recorder 日志：
```
Auto-detected WDA port: 8386
WDA launch failed: 404 ... /session/None/wda/apps/launch
Session ensured via maestro-runner (app=live.soulchill.ios)   ← fallback 成功
```
设备信息走 maestro-runner 所以正常，元素拾取走错的 WDA 端口所以 502。

### 解决

Recorder 已改 WDA 端口自动探测。重启 Recorder：
```bash
lsof -tiTCP:3200 -sTCP:LISTEN | xargs kill -9
./scripts/start_recorder.sh
```

---

## 6. `/source` Read timed out

### 经过

端口 8386 修好后，点击设备画面仍然报错（502 / 超时）。你发了截图。

### 现象

- 点击设备画面后长时间无响应
- 日志 `Read timed out`
- `/api/element/at` 502

### 原因

SoulChill UI 层级 XML 很大，WDA `/source` 需要 **6–15 秒**，Recorder 原超时 **10 秒**，客户端主动断开。

### 解决

Recorder 已将 `/source` 超时改为 45s，WDA 超时时 fallback 到 maestro-runner `/source`。刷新页面后再点 Start，首次点击可能等几秒属正常。

验证：
```bash
time curl --max-time 45 -s http://localhost:8386/source | wc -c
```

---

## 7. 运行过程中服务中断（综合）

### 经过

你问：「在运行的时候为啥中断了，给我中断的原因」。对照日志后确认是**多类原因叠加**，不是单一 bug。

### 中断原因汇总

| 原因 | 日志 / 现象 |
|------|------------|
| **Recorder 点 Run** | `Stopped existing maestro-runner serve` → 测试完 serve 未恢复 → 502 |
| **run_e2e.sh cleanup** | 脚本退出 `🛑 Stopping maestro-runner serve`，9900/8386/9100 全停 |
| **端口冲突** | `bind: address already in use`（8386/9900/3100） |
| **exit 137** | Cursor Agent 后台 shell 被 SIGKILL |
| **WDA 假存活** | serve health OK，8386 Connection refused，error code:3 |
| **/source 超时** | SoulChill UI 大，10s 不够（见 #6） |

### 典型时间线（18:57 那次）

```
18:51  Recorder 启动，录制正常
18:57  点 Run → pkill maestro-runner serve
18:57  run_e2e.sh 独占设备跑 pytest
19:01  测试结束，cleanup 再次 kill serve
19:05  刷新录制页 → /api/device 502，画面黑屏
```

### 解决

- 录制和跑测试**分开**，不要混用
- 已改：Run 完成后自动重启 serve + `start_recording.sh` 一键脚本
- 仍中断时：`./scripts/start_recording.sh`

---

## 8. Recorder 点 Run 后测试完录制挂了

### 经过

在录制页点 **Run / Run File** 跑 `test_test1234.py`，测试结束后设备预览不可用。

### 现象

- pytest 正常跑完（PASSED/FAILED）
- 测试结束后设备预览 502
- `/api/device` 失败

### 原因

Run 的设计是先 `pkill maestro-runner.*serve` 释放 9900 给 `run_e2e.sh`，测试结束 cleanup 再 kill 一次。Recorder 进程还在，底层 WDA 已死。

### 解决

已实现：测试结束后自动后台重启 maestro-runner 并重连 WDA，前端显示「正在重启设备连接...」。仍失败则 `./scripts/start_recording.sh`。

---

## 9. 后台进程 exit 137

### 经过

通过 Cursor Agent 启动的 maestro-runner / Recorder 多次突然消失，任务详情 `exit_code=137`。

### 现象

- 后台任务显示 `exit 137`（SIGKILL）
- maestro-runner 有时还在（前台终端起的），Recorder 没了
- 或两个都消失

### 原因

Cursor / IDE 回收后台 shell 及子进程；cleanup 脚本的 `kill -9`；`nohup` 在 Agent 环境里不一定保活。

### 解决

在**自己的 Terminal.app** 里启动：
```bash
./scripts/start_recording.sh
```

---

## 速查

| 你遇到的现象 | 对应问题 | 第一动作 |
|-------------|---------|---------|
| smoke 卡在 Building WDA | #1 | Team ID + `MAESTRO_WDA_BUNDLE_ID` |
| smoke 大量 `unknown` | #2 | `WDA_PORT=8386` |
| 启动报 address already in use | #3 | 逐个端口 lsof kill |
| 录制页 Stopped / 黑屏 | #4 | 整套重启 serve |
| 点画面录制 502 | #5 #6 | 确认 WDA 8386；等 source 超时修复生效 |
| 跑着跑着断了 | #7 | 查是否点了 Run / 是否重复启 serve |
| Run 完录制挂 | #8 | 等自动重启 / `start_recording.sh` |
| 进程莫名消失 | #9 | 在自己终端启动 |

---

## 已做的代码修复（对应上述问题）

| 问题 | 修复 |
|------|------|
| #2 #5 WDA 端口 | Recorder `detect_wda_port()` 自动探测 8386 |
| #6 source 超时 | `/source` 超时 45s + maestro-runner fallback |
| #7 #8 Run 后中断 | Run 完成后自动重启 serve；`start_recording.sh` |
| #3 端口清理 | `start_recording.sh` 逐个端口 kill（不用逗号 lsof） |
