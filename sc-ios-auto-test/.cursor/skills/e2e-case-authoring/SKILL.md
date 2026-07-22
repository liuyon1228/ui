---
name: e2e-case-authoring
description: >-
  从需求/钉钉表格为 sc-ios-auto-test 编写 YAML 或 Python E2E 用例骨架、
  平台标记、录制步骤表。当用户提到新建用例、消息模块 M01、钉钉表格导入、
  ios_only、YAML skeleton、用例录制步骤、test_message 时使用。
---

# E2E 用例编写（需求 → 自动化）

> 主指南：[../e2e-test-dev/SKILL.md](../e2e-test-dev/SKILL.md)  
> 消息模块示例：[docs/message-recording-guide.md](../../../docs/message-recording-guide.md)  
> 平台标记：[docs/platform-cases.md](../../../docs/platform-cases.md)

## 选型

| 场景 | 推荐 |
|------|------|
| UI 点击 + 断言 | 录制 → YAML（`flows/recorded/`） |
| 双账号 / API 造数 / 复杂状态机 | Python（`pye2e/tests/`） |
| 仅 iOS 左滑等 | Python + `@pytest.mark.ios_only` 或 YAML tag `ios_only` |
| 仅 Android 长按 | `android_only` |

## YAML 骨架

```yaml
appId: ${APP_ID}
tags:
  - smoke
  # - ios_only
---
- runFlow: ../common/goto_message_tab.yaml
- assertVisible:
    id: "message_tab_all"
- takeScreenshot: "01_tab_visible"
```

- 文件：`flows/<模块>/test_<feature>.yaml` 或 `flows/recorded/`
- `flows/common/`、`config/`、`debug/` 不会被 pytest 收集

## Python 骨架

```python
import pytest

@pytest.mark.smoke
def test_feature(app):
    m = app
    m.tap(id="tab_message")
    m.assert_visible(id="message_list")
```

## 从需求表生成（消息模块范式）

对每条需求输出：

| 列 | 内容 |
|----|------|
| 编号 | M01 |
| 自动化名 | `test_message_tab_filter_display` |
| 类型 | YAML / Python |
| 平台 | 通用 / ios_only |
| 前置 | 已登录、双账号等 |
| 录制步骤 | 设备操作 → 预期 maestro 步骤 |

录制步骤表示例见 `docs/message-recording-guide.md` §M01。

## 录制补全

1. `./sc start` → 录制 → Save
2. 补 `assertVisible` / `takeScreenshot`
3. `./sc run <用例名>` → `./sc report <用例名>`

## 命名与 ID

- maestro-runner 用 **CONTAINS** 匹配 ID，避免子串（`tab_profile` 非 `tab_me`）
- Tab：`tab_home` / `tab_live` / `tab_feed` / `tab_message` / `tab_profile`
- 完整 ID 列表：[../e2e-test-dev/reference.md](../e2e-test-dev/reference.md)

## 验证

正式验证必须用：

```bash
./scripts/run_e2e.sh flows/recorded/<用例>.yaml
# 或
./sc run <用例名>
```
