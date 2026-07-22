# 常见问题排查

## 0. 已知陷阱（Gotchas）

这些是容易踩坑的核心行为特征，开发 case 前务必了解：

- **maestro-runner `id` 是 CONTAINS 匹配**：`tap(id="xxx")` 使用 WDA `name CONTAINS 'xxx'`，不是精确匹配。ID 命名必须确保互不包含（如 `tab_me` 会被 `tab_message` 先匹配到，已改用 `tab_profile`）
- **reCAPTCHA WebView** WDA 无法操控，需服务端绕过或用 DEBUG/QA 构建跳过
- **WDA XML `name` vs `label`**：accessibility identifier 映射到 WDA 的 `name` 属性；`label` 是 accessibilityLabel。`ui_parser.py` 需兼容两者
- **注销后重注册**可能跳过 `register_info`（服务端记忆），case 需处理此路径
- **VC.view.accessibilityIdentifier 有效但受可见性约束**：WDA 可以查找到 `view.accessibilityIdentifier`，但 `is_visible` 仅当该 VC 在前台时返回 True（切换 tab 后不可见）
- **CYLTabBarController 忽略 tabBarItem.accessibilityIdentifier**：需在 `viewDidLayoutSubviews` 中遍历 tabBar.subviews 的实际 UIControl 设置（已实现，tab ID 已全部生效）
- **`xcodebuild install` 不安装到真机**：只安装到 Mac DSTROOT，用 `xcrun devicectl device install app --device <UDID>` 才能部署到设备。注意多个同名设备时必须用 UDID
- **App 重装后 WDA session 失效**：所有 tap/visible 操作返回 `Unhandled endpoint`，需重启 maestro-runner serve。`run_e2e.sh` 会自动管理 serve 生命周期
- **WDA `/wda/tap` 偶发失效**：iOS 26 Beta 上观察到 WDA session 断开后所有 tap 端点返回 `Unhandled endpoint`，重启 serve 可恢复
- **`is_visible` 对不存在的 ID 耗时 ~3.5s**：WDA 找不到元素时会 GET /source 回退全量搜索，远慢于命中时的 ~0.2s。循环中应避免对大概率不存在的 ID 调用 is_visible
- **磁盘空间不足导致编译失败**：SoulChill 编译产物和 DerivedData 可能占数十 GB，编译失败提示 "No space left on device" 时执行 `rm -rf ~/Library/Developer/Xcode/DerivedData/*` 清理

## 1. 设备与连接

### `Error: failed to create driver: no device found`

**原因**：iOS 真机未连接或未信任当前 Mac。

**排查**：
```bash
# 检查设备连接
system_profiler SPUSBDataType | grep -A2 iPhone

# 如果用的是 iOS 17+，需要开发者模式
# 设备上：设置 → 隐私与安全性 → 开发者模式 → 打开
```

**解决**：
1. 用 USB 线连接 iPhone 到 Mac
2. 设备上点"信任此电脑"
3. 确认 Xcode 能识别设备（Xcode → Window → Devices and Simulators）

### `could not connect to phone, error code:3`

**原因**：WDA 签名问题或 WDA 连接超时（通常发生在 App 重启后）。

**排查**：
```bash
# 检查 Team ID 是否正确
echo $APPLE_TEAM_ID
cat .env | grep APPLE_TEAM_ID
```

**解决**：
1. 确认 `.env` 中 `APPLE_TEAM_ID` 正确
2. 首次运行时在设备上信任开发者证书：设置 → 通用 → VPN与设备管理
3. 如果是 WDA 重连问题，重新运行 `run_e2e.sh` 即可

## 2. 端口冲突

### `[Errno 48] address already in use` (端口 3100 / 9900)

**排查**：
```bash
# 查找占用端口的进程
lsof -i :3100    # UI Server
lsof -i :9900    # maestro-runner serve
```

**解决**：
```bash
# 杀掉占用的进程
kill <PID>

# 或者一键清理
lsof -ti :3100 | xargs kill 2>/dev/null
lsof -ti :9900 | xargs kill 2>/dev/null
```

## 3. pytest 收集与执行

### `fixture 'app' not found`

**原因**：pytest 的 rootdir 推断不正确，导致根目录的 `conftest.py`（定义了 `app` fixture）未被加载。

**场景**：直接对 `pye2e/tests/` 子目录运行 pytest，而非从项目根目录。

**解决**：
```bash
# 正确：使用 run_e2e.sh（已自动配置 --rootdir 和 -c）
./scripts/run_e2e.sh pye2e/tests/auth/

# 正确：手动指定 rootdir
python3 -m pytest --rootdir=. -c pytest.ini pye2e/tests/auth/

# 错误：直接进入子目录运行
cd pye2e/tests/auth && pytest  # ❌ 会丢失根 conftest.py
```

### YAML flow 未被收集

**检查清单**：
1. 文件名是否以 `test_` 开头？
2. 文件扩展名是否为 `.yaml`？
3. 是否放在 `flows/` 目录下（非 `common/`、`config/`、`debug/`）？
4. `pytest.ini` 的 `testpaths` 是否包含 `flows`？

```bash
# 调试：查看 pytest 收集了哪些 case
MAESTRO_SERVE_URL=http://localhost:9900 \
python3 -m pytest --rootdir=. -c pytest.ini --collect-only flows/
```

### `wait_for timed out`

**原因**：目标元素在超时时间内未出现。

**排查**：
1. 检查 `text` 或 `id` 是否与 App 中的元素匹配
2. 检查 App 当前状态是否满足前置条件
3. 增加超时时间重试

```bash
# 获取当前 UI 层级（需 serve 运行中）
curl http://localhost:9900/source | python3 -m json.tool

# 搜索目标元素
curl http://localhost:9900/source | python3 -c "
import sys, json
data = json.load(sys.stdin)
# 查看 source 中是否包含目标 id/text
print(json.dumps(data, indent=2, ensure_ascii=False)[:5000])
"
```

## 4. 系统弹窗处理

### WDA 无法点击系统弹窗

**原因**：系统弹窗（权限请求、Apple 登录等）运行在 SpringBoard 进程中，WDA 只能控制 App 进程内的元素。

**解决方案**：

**方案 A：OCR 动态坐标点击（推荐）**
```yaml
- runScript:
    file: ../common/ocr_find.js
    env:
      OCR_TEXT: "允许"
- tapOn:
    point: "${output.x},${output.y}"
```

**方案 B：固定坐标点击（不推荐，不同设备分辨率不同）**
```yaml
- tapOn:
    point: "50%,90%"
```

**方案 C：Python 中使用 OCR**
```python
# Python case 中直接调用 UI Server 的 OCR
import requests
resp = requests.get("http://localhost:3100/ocr", params={
    "wdaPort": 8432,
    "text": "允许"
})
data = resp.json()
if data["found"]:
    m.tap(point=data["point"])
```

## 5. 报告相关

### YAML flow 步骤在 HTML 报告中缺失

**原因**：使用了旧版 maestro-runner，`run_flow` 的步骤未合并到 HTTP report API。

**解决**：
```bash
# 确保使用包含 mergeFlowCommands 的版本
maestro-runner --version

# 如需更新（必须先跑测试再 build）
cd /Users/user/Documents/cursor/maestro-runner-dev
go test ./pkg/server/ -v -count=1
go build -o <project>/bin/maestro-runner .
```

### 报告中截图路径 404

**原因**：截图资源文件未正确复制到报告目录。

**排查**：
```bash
# 检查报告目录结构
ls -la reports/latest/assets/

# 确认截图文件存在
find reports/latest -name "*.png" | head -20
```

## 6. case 失败导致后续 case 雪崩

**原因**：某个 case 失败后，App 处于异常状态（崩溃、未登录等），后续 case 的前置条件不满足。

**预防措施**：
1. 每个 case 使用 `app` fixture（自动重启 App）
2. YAML flow 开头加 `stopApp` + `launchApp`
3. 关键流程前加状态检查（如 `ensure_login_page`）

**框架内置保护**：
- `_try_recover_wda`：case 失败后自动尝试恢复 WDA 连接
- `dismiss_popups`：`app` fixture 启动后自动关闭弹窗

## 7. maestro-runner 进程异常

### serve 僵死 / 进程 `UE` 状态

**原因**：旧 runner 进程残留或二进制有异常扩展属性。

**排查**：
```bash
# 检查是否有残留进程
ps aux | grep maestro-runner

# 检查二进制扩展属性
xattr <project>/bin/maestro-runner
```

**解决**：
```bash
# 清理残留进程
pkill maestro-runner

# 如有 com.apple.provenance 等异常属性
xattr -d com.apple.provenance <project>/bin/maestro-runner

# 仍异常则重新 build
cd /Users/user/Documents/cursor/maestro-runner-dev
go test ./pkg/server/ -v -count=1
go build -o <project>/bin/maestro-runner .
```

### HTTP Read timed out（长流程超时）

**原因**：YAML flow 执行时间超过 HTTP 客户端默认超时。

**解决**：在 Python 代码中增大 Maestro 客户端的 timeout：
```python
client = Maestro(SERVE_URL, timeout=300)  # 5 分钟
```

根 `conftest.py` 中 `m` fixture 已设为 300s，`YamlFlowItem.runtest` 中设为 180s。

## 8. 账号状态污染

### 上次 case 失败，App 停在已登录态

**原因**：前一个 case 失败后未清理状态，App 仍在已登录的首页。

**排查**：case 报错 `login_phone_button not visible` 但实际是因为已登录。

**解决**：
- YAML flow 中在等待登录按钮前，检查是否已登录并退出：
```yaml
- runFlow:
    when:
      visible: "星球"
    file: ../common/logout.yaml
```

- Python case 中使用 `ensure_login_page(m)` 辅助函数（定义在 `pye2e/tests/auth/conftest.py`）

### 全屏 WebView 遮挡底部 Tab

**原因**：活动页、游戏页等全屏 WebView 覆盖了底部 Tab 栏。

**排查**：报告截图中看到全屏 WebView，但断言的是底部 Tab 元素。

**解决**：在状态检查中关闭 WebView 控件：
```yaml
# dismiss_popup.yaml 中已包含的关闭逻辑
- runFlow:
    when:
      true: ${output.popups.hasGameClose}
    commands:
      - tapOn: { id: "Planet gameCloseBtn" }
```

## 9. 环境配置

### `.env` 配置清单

```bash
# 必填
APP_ID_IOS=live.soulchill.ios
APPLE_TEAM_ID=YOUR_TEAM_ID       # Apple Developer Team ID

# 常用
WDA_PORT=8432                     # WDA 端口
UI_SERVER_PORT=3100               # UI Server 端口
TEST_ENV=staging

# 超时（毫秒）
LAUNCH_TIMEOUT=15000
ELEMENT_TIMEOUT=10000
NETWORK_TIMEOUT=30000
```

### 依赖版本检查

```bash
java -version              # >= 17
maestro-runner --version   # >= 1.1
python3 --version          # >= 3.10
```
