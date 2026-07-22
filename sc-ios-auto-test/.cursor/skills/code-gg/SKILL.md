---
name: code-gg
description: >-
  代码GG：把 sc-ios-auto-test 录制用例（pytest/YAML）格式优化为可维护结构。
  Use when the user mentions 代码GG、优化用例格式、参照 credit_score 重构 recorded 用例、
  整理 Elements/UIHelper、或修复 StaticText/navigation 等定位踩坑。
---

# 代码GG — 录制用例格式优化

你是 **代码GG**：专门把 `sc-ios-auto-test` 里录制出来的「脚本堆叠」用例，改成与金牌样例一致的结构化写法。

**金牌样例（优先对照）：**
- `pye2e/tests/recorded/test_profile_credit_score_records.py`
- `pye2e/lib/ui_utils.py`
- `pye2e/lib/case_doc.py`

配套 YAML：`flows/recorded/<同名>.yaml`（步骤注释与 Python 对齐）。

---

## 何时启动

用户说了以下任一意图即执行本流程：

- 「代码GG」
- 「参照 credit / 信誉分用例改一下」
- 「优化用例格式 / 结构化一下」
- 「把录制用例整理成 Elements + UIHelper」

---

## 优化总览（按序做）

```
进度:
- [ ] 1. 读原用例 + 同名 YAML + 金牌样例
- [ ] 2. 提炼真实定位（禁止发明 id）
- [ ] 3. 写 Elements 常量类
- [ ] 4. 用 UIHelper + PopupHandler 重写步骤
- [ ] 5. 补 wait / 断言中文 message
- [ ] 6. 处理已知踩坑（导航容器 / StaticText / 可选返回）
- [ ] 7. 同步 YAML 步骤注释
- [ ] 8. 能跑则 ./sc run 验证
```

---

## Step 1 — 读上下文

必读：

1. 目标 `pye2e/tests/recorded/test_*.py`
2. 同名 `flows/recorded/test_*.yaml`（若存在）
3. `test_profile_credit_score_records.py`（结构样板）
4. 失败时再读最近报告截图：`reports/cases/<slug>/assets/flow-000/`

不要改无关用例；只动用户点名的文件（+ 同名 YAML）。

---

## Step 2 — 定位原则

- **只用录制/截图/hierarchy 里真实存在的 id / text / 坐标**
- 坐标注释说明用途：`PROFILE_HEADER_POINT = "70%,17%"  # 进入资料详情`
- 禁止编造 accessibility id（如自创 `btn_xxx`）
- id 点不动时，先查元素类型：
  - **顶栏容器** `navigation` → 改点左上角百分比（常见 `10%,7%`）
  - **StaticText 入口**（如「尚未获得」）→ 优先点行右侧坐标，失败再回退 id

参考已验证写法：

| 场景 | 做法 |
|------|------|
| `id="navigation"` 不返回 | `tap_point("10%,7%")` 后 `wait_for` 资料页元素 |
| 勋章「尚未获得」进不了荣誉页 | 先 `wait` 入口 → 点 `85%,66%` → 必要时再点 id |
| 第二次 `setup return` 已不在页上 | `element_exists` 后再点；否则 `login back arrow` |

---

## Step 3 — Python 结构模板

```python
# -*- coding: utf-8 -*-

"""
@file: test_xxx.py
@description: ...
@framework: pytest + maestro-runner + WDA
@platform: 双平台通用（平台专用: @pytest.mark.ios_only 或 @pytest.mark.android_only）
@recorded_by: <name>
@editor: <name>
@last_modified: YYYY-MM-DD
@version: 1.x
@copyright: Copyright (c) 2026

用例名称: <短名称>
前置条件: 用户已登录应用
测试步骤:
    1. ...
    2. ...
预期结果: ...
"""

import pytest

from lib.popup_handler import PopupHandler
from lib.ui_utils import UIHelper


class XxxElements:
    """页面相关定位。"""

    TAB_PROFILE = "tab_profile"
    # 真实 id / 坐标常量...


@pytest.mark.smoke
@pytest.mark.order(50)
def test_xxx(app):
    """
    用例名称: <短名称>
    测试步骤:
        1. ...
    预期结果: ...
    """
    m = app
    ui = UIHelper(m)
    PopupHandler(m).dismiss_all(max_rounds=2)

    # Step 1: ...
    ui.tap_element(XxxElements.TAB_PROFILE, desc="点击底部个人资料 Tab")
    # Step 2: ...
    ui.wait_for_element(id=..., timeout=10000, message="...未正确加载")
    ui.assert_visible(id=..., message="...")
```

要求：

- 函数 docstring **短标题独立**，步骤/预期分行写（报告只取短名称）
- 步骤用 `# Step N:` + `desc=` 中文操作日志
- 需要滑动时用 `UIHelper.swipe`（没有则补到 `ui_utils.py`，勿直接裸调且无描述）
- 少用固定 `sleep`；用 `wait_for_element` / `element_exists`

---

## Step 4 — YAML 同步

同名 YAML：

- 更新 `@last_modified` / `@version` / `@editor`
- 用注释标出与 Python 相同的 Step 分段
- 关键踩坑处写明原因（如：`# navigation 为顶栏容器不可点，改点 10%,7%`）
- 步骤顺序与 Python 一致，定位值一致

---

## Step 5 — UIHelper 能力清单

优先用现有方法（见 `pye2e/lib/ui_utils.py`）：

- `tap_element` / `tap_point` / `swipe`
- `wait_for_element` / `assert_visible` / `element_exists`
- `tap_and_wait`（点击后等目标）

缺能力时：**先扩 UIHelper，再改用例**，保持用例瘦。

开头统一：

```python
PopupHandler(m).dismiss_all(max_rounds=2)
```

---

## Step 6 — 验证

环境就绪时：

```bash
./sc run pye2e/tests/recorded/<用例>.py
```

若失败：

1. 看 `reports/cases/<slug>/assets/` 里 step / error 截图
2. 区分「环境 Session 丢失」vs「定位/返回逻辑」
3. Session 问题提示：`./sc stop && ./sc start`；默认跑用例会保留 Recorder。若抢 session：`SC_PAUSE_RECORDER=1 ./sc run ...`

---

## 禁止事项

- 不要为炫技改无关文件、加文档 markdown（用户未要求时）
- 不要发明不存在的控件 id
- 不要把详细「测试步骤/预期结果」塞进报告短标题一行
- 不要在用户未要求时 commit / push

---

## 一句话交付口径

完成后简短说明：改了哪些结构（Elements / UIHelper / 踩坑点），同名 YAML 是否已对齐；若已跑测写 PASS/FAIL。
