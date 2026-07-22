# 消息模块 — 手动录制 UI 自动化用例指南

> 用例来源：[钉钉文档表格](https://alidocs.dingtalk.com/i/nodes/mExel2BLV542dPXPUPzamRn9Wgk9rpMq?utm_scene=person_space&iframeQuery=sheet_range%3Dkgqie6hm_0_0_1_1)

## 推荐首次录制用例（P0）

| 编号 | 用例名 | 文件 |
|------|--------|------|
| M01 | `test_message_tab_filter_display` | `flows/message/test_message_tab_filter_display.yaml` |
| M08 | `test_message_open_detail` | `flows/message/test_message_open_detail.yaml` |

已生成 YAML 骨架，可在录制控制台补全/覆盖。

## 录制环境启动

```bash
cd sc-ios-auto-test

# iOS
./sc start

# Android
./scripts/start_recording.sh --platform android
```

浏览器打开 http://localhost:3200 → 等待「设备已就绪」→ 点击 **Start**。

## M01 录制步骤（消息 Tab 筛选）

| 步骤 | 设备操作 | 预期生成步骤 |
|------|----------|--------------|
| 1 | 启动 App（已登录态） | `launchApp` |
| 2 | 点击底部「消息」Tab | `tapOn: id: tab_message` |
| 3 | 确认 ALL / 好友 / 官方 三个 Tab 可见 | 无需操作，后续手写 `assertVisible` |
| 4 | 确认默认停在 ALL | 断言 `message_tab_all_selected` |
| 5 | 点击「好友」Tab | `tapOn: id: message_tab_friend` |
| 6 | 点击「官方」Tab | `tapOn: id: message_tab_official` |
| 7 | 点击「ALL」Tab 回到默认 | `tapOn: id: message_tab_all` |

保存：`test_message_tab_filter_display` → `flows/recorded/test_message_tab_filter_display.yaml`

## M08 录制步骤（点击消息进详情）

| 步骤 | 设备操作 | 预期生成步骤 |
|------|----------|--------------|
| 1 | 进入消息 Tab | `tapOn: id: tab_message` |
| 2 | 点击列表第一条消息 | `tapOn: id: message_item_0` 或 point |
| 3 | 进入聊天详情页 | 断言 `message_detail_page` |

保存：`test_message_open_detail`

## 全表用例与录制方式对照

| 编号 | 原用例功能点 | 自动化用例名 | 推荐方式 |
|------|-------------|--------------|----------|
| M01 | 消息列表 Tab | `test_message_tab_filter_display` | **录制 + YAML** |
| M02 | 被评论/点赞/关注提醒 | `test_message_interaction_notify` | Python + API 造数 |
| M03 | 对方打招呼 | `test_message_greeting_notify` | Python + 双账号 |
| M04 | 对方发消息 | `test_message_receive_text` | Python + 双账号 |
| M05 | Super Like 提醒 | `test_message_super_like_notify` | Python + 双账号 |
| M06 | 列表项展示 | `test_message_list_item_display` | 录制 + YAML 断言 |
| M07 | 未读角标 | `test_message_unread_badge` | Python + 预置未读 |
| M08 | 点击消息进详情 | `test_message_open_detail` | **录制 + YAML** |
| M09 | 点击头像进他人页 | `test_message_open_profile` | **录制 + YAML** |
| M10 | iOS 左滑操作 | `test_message_swipe_actions_ios` | Python `ios_only` |
| M11 | Android 长按操作 | `test_message_long_press_actions_android` | Python `android_only` |
| M12 | 关系标识展示 | `test_message_relation_badge` | YAML 断言 |
| M13 | 下拉刷新 | `test_message_pull_refresh` | 录制 swipe 或 Python |

## 需开发配合的 accessibility ID

| ID | 用途 |
|----|------|
| `tab_message` | 底部消息 Tab |
| `message_list` | 消息列表容器 |
| `message_tab_all` | ALL Tab |
| `message_tab_friend` | 好友 Tab |
| `message_tab_official` | 官方 Tab |
| `message_tab_all_selected` | ALL 选中态 |
| `message_item_0` | 列表第一项（或动态 id） |
| `message_detail_page` | 消息详情页 |
| `message_unread_badge` | 单条未读数 |
| `tab_message_badge` | 底部 Tab 总未读 |

iOS: `accessibilityIdentifier` ↔ Android: `contentDescription`

## 录制后运行验证

```bash
# 跑单条 YAML
./scripts/run_e2e.sh flows/message/test_message_tab_filter_display.yaml

# Android
./scripts/run_e2e.sh --platform=android flows/message/test_message_tab_filter_display.yaml

# 跑录制产物
./sc run test_message_tab_filter_display
```

## 实施顺序

P0: M01 → M06 → M08 → M09 → P1: M04/M07/M10–M13 → P2: M02/M03/M05
