# 开发新 Case 的详细工作流

从 SKILL.md 二-D 节引用。包含探索 API 细节、超时控制、性能日志、跨 App SDK 重试模式等。

## 探索用 HTTP API 速查

| 操作 | curl 命令 |
|------|-----------|
| 截图 | `curl -s 'http://localhost:9900/screenshot?raw=true' -o /tmp/step.png` |
| 点击 ID | `curl -s -X POST .../tap -d '{"id":"xxx"}'` |
| 点击文字 | `curl -s -X POST .../tap -d '{"text":"登录"}'` |
| 点击坐标 | `curl -s -X POST .../tap -d '{"point":"50%,50%"}'` |
| 检查可见 | `curl -s -X POST .../visible -d '{"id":"xxx"}'` |
| 启动 App | `curl -s -X POST .../launch -d '{"appId":"live.soulchill.ios"}'` |
| 停止 App | `curl -s -X POST .../stop -d '{"appId":"live.soulchill.ios"}'` |

所有 POST 请求需加 `-H 'Content-Type: application/json'`，base URL 为 `http://localhost:9900`。

OCR 查找（系统弹窗/WebView）：截图后用 `pye2e/lib/ocr.py` 的 `ocr_find(base64, text)` 解析。

## 探索截图与报告

探索截图存放在 `/tmp/explore_<功能>_<步骤>.png`，探索完成后产出路径总结表：

```
步骤 | 操作 | 定位方式 | 结果
-----|------|---------|------
1    | 点击登录 | id=login_google_button | 弹出 WebView
2    | 选择账号 | OCR "gmail.com" | 确认授权页
...
```

如果探索发现 App 层面的 Bug（如回调失败），在总结中标注为阻塞项。

## 超时控制与性能日志（新 case 必须包含）

超时常量：`TOTAL_TIMEOUT = 300`（5 分钟总超时）、`PHASE_TIMEOUT = 60`（单阶段），循环中调用 `check_timeout(t0, "label")`。
用 `_log` + `_init_log_file()` 输出日志到 `reports/<timestamp>/test_xxx.log`。
对 `check_ui`(~0.5-1s)、`ocr_find`(~5-10s)、`is_visible`(命中~0.2s/未命中~3s) 加 wrapper 记录耗时。
参考 `test_snapchat_login_then_delete.py` 的完整日志模板。

## 跨 App SDK 登录的重试模式

Snap Kit / Facebook SDK 等跨 App 回调有概率丢失，推荐模式：

```python
def _try_auth(m, t0):
    # 触发跳转 → 等待外部 App 授权页 → OCR 点继续 → 等待回调
    # 回调成功：返回 True
    # 回调丢失：快速判定（is_visible 登录页元素）→ 返回 False

def _phase_login(m, t0):
    for attempt in range(3):
        if _try_auth(m, t0):
            return
    raise TimeoutError("login failed after 3 attempts")
```

**快速放弃原则**：回调丢失时 App 会回到登录页，用 `is_visible(登录页特征元素)` 快判（~0.2s），
而不是用多个 `is_visible(目标页元素)` 逐个超时（每个 ~3s）。
