# SoulChill Accessibility ID 埋点实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 SoulChill iOS 工程的 5 个 Tab 帧和 3 类房间添加约 76 个 accessibilityIdentifier，使 E2E 自动化测试可以通过 ID 精准定位 UI 元素。

**Architecture:** 在各 ViewController 的 `viewDidLoad` 或 UI 组件初始化方法中设置 `accessibilityIdentifier`。ObjC 文件用 `self.xxx.accessibilityIdentifier = @"id"`，Swift 文件用 `xxx.accessibilityIdentifier = "id"`。公共组件（如退出按钮、聊天列表）使用统一 `room_` 前缀 ID，不区分房间类型。

**Tech Stack:** Swift, Objective-C, UIKit, SnapKit

**Spec:** `docs/superpowers/specs/2026-06-09-accessibility-id-design.md`

---

## 文件结构

### 需要修改的 iOS 源码文件

| 文件 | 语言 | 模块 | 修改内容 |
|------|------|------|---------|
| `PlanetViewController.swift` | Swift | PlanetModule | 已有 `home_page`，无需改动 |
| `PlanetNavBar.swift` | Swift | PlanetModule | 添加 `planet_filter_btn`、`planet_task_center` |
| `PlanetItemContentView.swift` | Swift | PlanetModule | 添加 `planet_entrance_*` 系列 |
| `PlanetHeaderView.swift` | Swift | PlanetModule | 添加 `planet_sphere`、`planet_online_count` |
| `RecommendUserCell.swift` | Swift | PlanetModule | 添加 `planet_user_cell` |
| `SCLiveMainVC.m` | ObjC | LiveModule | 添加 `live_list_page` |
| `MomentFeedViewController.swift` | Swift | DynamicModule | 添加 `feed_page`、`feed_post_btn` |
| `MessageListViewController.swift` | Swift | MessageModule | 添加 `msg_page`、`msg_search_btn`、`msg_friends_btn` |
| `UserCenterVC.swift` | Swift | UserModule | 添加 `profile_page` |
| `SCChatRoomViewController.m` | ObjC | LiveModule | 添加 `chat_room_page` |
| `SCVideoRoomViewController.swift` | Swift | LiveModule | 添加 `video_room_page` |
| `SingleLiveRoomViewController.swift` | Swift | LiveModule | 添加 `single_live_page` |
| `RoomTopExitView.swift` | Swift | LiveModule | 添加 `room_exit_btn`、`room_share_btn` |
| `SCLiveChatView.swift` | Swift | LiveModule | 添加 `room_chat_list` |
| `SCLiveRoomBottomBarComponent.m` | ObjC | LiveModule | 添加 `chat_room_*_btn` 系列 |
| `SCVideoRoomBottomView.swift` | Swift | LiveModule | 添加 `video_room_*_btn` 系列 |
| `SCMicSeatCell.m` | ObjC | LiveModule | 添加 `chat_room_seat_{n}` |
| `VideoSeatCell.swift` | Swift | LiveModule | 添加 `video_room_seat_{n}` |
| `SCGiftPanelViewController.m` | ObjC | GiftModule | 添加 `gift_panel` |
| `LiveInputBoardView.swift` | Swift | LiveModule | 添加 `room_input_board` |

### 需要更新的测试/文档文件

| 文件 | 修改内容 |
|------|---------|
| `pye2e/lib/ui_parser.py` | 新增页面匹配规则 |
| `.cursor/skills/e2e-test-dev/reference.md` | 更新 ID 列表 |

---

## Task 1: 星球首页 — PlanetNavBar + PlanetHeaderView

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/PlanetModule/PlanetModule/New/View/PlanetNavBar.swift`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/PlanetModule/PlanetModule/New/View/PlanetHeaderView.swift`

- [ ] **Step 1: 读取 PlanetNavBar.swift，找到 filterButton 和 taskCenter 相关属性的初始化位置**

需要确认属性名和初始化方式（lazy var / 闭包 / setupUI）。

- [ ] **Step 2: 在 PlanetNavBar 中添加 ID**

在 `filterButton` 和任务中心按钮的初始化闭包或 `setupUI` 中添加：

```swift
filterButton.accessibilityIdentifier = "planet_filter_btn"
```

对任务中心入口（`PlanetTaskCenterView` 或关联按钮）：
```swift
taskCenterView.accessibilityIdentifier = "planet_task_center"
```

- [ ] **Step 3: 在 PlanetHeaderView 中添加 ID**

找到 `PlanetSphereView` 和 `PlanetOnlineView` 的引用位置，添加：

```swift
sphereView.accessibilityIdentifier = "planet_sphere"
onlineView.accessibilityIdentifier = "planet_online_count"
```

- [ ] **Step 4: 读取并修改 PlanetViewController.swift，为 JXCategoryTitleView 的子 Tab 添加 ID**

JXCategoryTitleView 不直接暴露子视图的 accessibilityIdentifier。需要在 `categoryView` 配置完成后设置：

```swift
categoryView.accessibilityIdentifier = "planet_tab_recommend"
```

或者在 `viewDidLoad` 末尾遍历 categoryView 的子视图设置。具体方式需阅读源码确认。

---

## Task 2: 星球首页 — 功能入口 + Feed Cell

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/PlanetModule/PlanetModule/New/View/PlanetItemContentView.swift`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/PlanetModule/PlanetModule/New/View/RecommendUserCell.swift`

- [ ] **Step 1: 读取 PlanetItemContentView.swift，理解入口卡片创建逻辑**

入口由服务端 `PlanetInfo.EntranceType` 动态决定，需找到各入口 UIControl 的创建位置。

- [ ] **Step 2: 在入口卡片创建处根据类型设置 ID**

根据 `EntranceType` 映射：

```swift
case .voiceMatch:  control.accessibilityIdentifier = "planet_entrance_voice"
case .chatRoom:    control.accessibilityIdentifier = "planet_entrance_chatroom"
case .messageMatch: control.accessibilityIdentifier = "planet_entrance_text"
case .games:       control.accessibilityIdentifier = "planet_entrance_game"
```

- [ ] **Step 3: 在 RecommendUserCell 初始化中添加 ID**

```swift
contentView.accessibilityIdentifier = "planet_user_cell"
```

---

## Task 3: 派对 Tab — SCLiveMainVC

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/RoomList/Controller/RoomList/SCLiveMainVC.m`

- [ ] **Step 1: 读取 SCLiveMainVC.m，找到 viewDidLoad**

- [ ] **Step 2: 在 viewDidLoad 中添加页面级 ID**

```objc
self.view.accessibilityIdentifier = @"live_list_page";
```

- [ ] **Step 3: 找到分类 Tab 栏和创建按钮，添加 ID**

```objc
// 分类视图
categoryView.accessibilityIdentifier = @"live_list_category";
// 创建按钮（如存在）
createBtn.accessibilityIdentifier = @"live_list_create_btn";
```

- [ ] **Step 4: 找到房间列表 Cell 类，添加 ID**

需阅读 `SCLiveRoomListViewController.m` 找到 Cell 注册类名，在 Cell 中添加：

```objc
self.contentView.accessibilityIdentifier = @"live_list_room_cell";
```

---

## Task 4: 动态 Tab — MomentFeedViewController

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/DynamicModule/DynamicModule/Controller/MomentFeedViewController.swift`

- [ ] **Step 1: 读取 MomentFeedViewController.swift**

- [ ] **Step 2: 在 viewDidLoad 中添加**

```swift
view.accessibilityIdentifier = "feed_page"
navMomentBtn.accessibilityIdentifier = "feed_post_btn"
```

- [ ] **Step 3: 为 JXCategoryTitleView 子 Tab 设置 ID**

与 Task 1 Step 4 类似，配置 categoryView 后设置：
```swift
// 需阅读源码确认具体方式
```

---

## Task 5: 消息 Tab — MessageListViewController

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/MessageModule/MessageModule/Controllers/MessageListViewController.swift`

- [ ] **Step 1: 读取 MessageListViewController.swift**

- [ ] **Step 2: 在 viewDidLoad 中添加页面级 + 导航栏 ID**

```swift
view.accessibilityIdentifier = "msg_page"
navView.searchBtn.accessibilityIdentifier = "msg_search_btn"
navView.rightBtn.accessibilityIdentifier = "msg_friends_btn"
```

- [ ] **Step 3: 为 ChatCategoryView 的分类按钮设置 ID**

```swift
// 需阅读 ChatCategoryView 源码确认子视图结构
// 目标：msg_category_all, msg_category_friends, msg_category_official
```

- [ ] **Step 4: 为 MessageListCell 设置 ID**

```swift
contentView.accessibilityIdentifier = "msg_conversation_cell"
```

---

## Task 6: 我 Tab — UserCenterVC

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/UserModule/UserModule/Controller/UserCenterVC.swift`

- [ ] **Step 1: 读取 UserCenterVC.swift，找到 viewDidLoad 和各 Cell 类**

- [ ] **Step 2: 添加页面级 ID**

```swift
view.accessibilityIdentifier = "profile_page"
```

- [ ] **Step 3: 在各 Cell 配置方法中添加 ID**

```swift
// UserCenterUserInfoCell
cell.accessibilityIdentifier = "profile_user_info"
// UserCenterRelationNumCell
cell.accessibilityIdentifier = "profile_relation_num"
// UserCenterAnchorCenterInfoCell
cell.accessibilityIdentifier = "profile_wallet"
// UserCenterGridCardCell
cell.accessibilityIdentifier = "profile_grid_card"
```

具体需阅读 RETableViewManager 的 Cell 创建机制。

---

## Task 7: 语音房 — 页面级 + 底栏

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/Room/SCChatRoomViewController.m`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/LiveRoomComponent/BottomBar/SCLiveRoomBottomBarComponent.m`

- [ ] **Step 1: 读取 SCChatRoomViewController.m，找到 viewDidLoad**

- [ ] **Step 2: 添加页面级 ID**

```objc
self.view.accessibilityIdentifier = @"chat_room_page";
```

- [ ] **Step 3: 读取 SCLiveRoomBottomBarComponent.m，找到底栏按钮初始化**

- [ ] **Step 4: 为所有底栏按钮添加 ID**

```objc
self.sendMsgB.accessibilityIdentifier = @"chat_room_input_btn";
self.giftB.accessibilityIdentifier = @"chat_room_gift_btn";
self.menuB.accessibilityIdentifier = @"chat_room_menu_btn";
self.gameB.accessibilityIdentifier = @"chat_room_game_btn";
self.closeMicB.accessibilityIdentifier = @"chat_room_mic_btn";
self.emotionB.accessibilityIdentifier = @"chat_room_emotion_btn";
self.pkBtn.accessibilityIdentifier = @"chat_room_pk_btn";
```

---

## Task 8: 语音房 — 麦位 + 聊天

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/LiveRoomComponent/SCMicSeat/SCMicSeatCell.m`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/LiveRoomComponent/SCMicSeat/SCChatRoomMicSeatView.m`

- [ ] **Step 1: 读取 SCMicSeatCell.m，找到配置方法（configureWithModel 或类似）**

- [ ] **Step 2: 根据座位号设置动态 ID**

```objc
// 在 configure 方法中，假设 model 有 seatNo 属性
self.accessibilityIdentifier = [NSString stringWithFormat:@"chat_room_seat_%ld", (long)model.seatNo];
```

- [ ] **Step 3: 为麦位容器添加 ID**

```objc
// SCChatRoomMicSeatView
self.accessibilityIdentifier = @"chat_room_mic_seat";
```

---

## Task 9: 视频房 — 页面级 + 底栏 + 麦位

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/Room/VideoRoom/SCVideoRoomViewController.swift`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/Room/VideoRoom/RoomComponent/Bottom/SCVideoRoomBottomView.swift`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/Room/VideoRoom/RoomComponent/MicSeat/VideoSeatCell.swift`

- [ ] **Step 1: 读取 SCVideoRoomViewController.swift，添加页面级 ID**

```swift
view.accessibilityIdentifier = "video_room_page"
```

- [ ] **Step 2: 读取 SCVideoRoomBottomView.swift，为底栏按钮添加 ID**

```swift
giftBtn.accessibilityIdentifier = "video_room_gift_btn"
msgBtn.accessibilityIdentifier = "video_room_msg_btn"
menuBtn.accessibilityIdentifier = "video_room_menu_btn"
micBtn.accessibilityIdentifier = "video_room_mic_btn"
```

需阅读源码确认按钮属性名（可能通过 `RoomBottomItemType` 枚举创建）。

- [ ] **Step 3: 读取 VideoSeatCell.swift，添加动态麦位 ID**

```swift
accessibilityIdentifier = "video_room_seat_\(seatIndex)"
```

---

## Task 10: 单人直播 — 页面级 + 元素

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/Room/SingleLive/SingleLiveRoomViewController.swift`

- [ ] **Step 1: 读取 SingleLiveRoomViewController.swift**

- [ ] **Step 2: 添加页面级 ID**

```swift
view.accessibilityIdentifier = "single_live_page"
```

- [ ] **Step 3: 找到关注按钮并添加 ID**

```swift
followBtn.accessibilityIdentifier = "single_live_follow_btn"
```

---

## Task 11: 公共房间组件 — 退出/聊天/礼物/输入

**Files:**
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/LiveRoomComponent/RoomInfo/RoomTop/RoomTopExitView.swift`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/LiveRoomComponent/GroupComponent/InputGroup/Chat/SCLiveChatView.swift`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/GiftModule/GiftModule/ViewController/SCGiftPanelViewController.m`
- Modify: `/Users/user/Documents/business/SoulChill/SoulChill/Source/LiveModule/LiveModule/LiveRoomComponent/GroupComponent/InputGroup/Input/LiveInputBoardView.swift`

- [ ] **Step 1: RoomTopExitView — 退出和分享按钮**

```swift
exitBtn.accessibilityIdentifier = "room_exit_btn"
shareRoomButton.accessibilityIdentifier = "room_share_btn"
```

- [ ] **Step 2: SCLiveChatView — 聊天列表**

```swift
tableView.accessibilityIdentifier = "room_chat_list"
```

- [ ] **Step 3: SCGiftPanelViewController — 礼物面板**

```objc
self.view.accessibilityIdentifier = @"gift_panel";
```

- [ ] **Step 4: LiveInputBoardView — 输入面板**

```swift
accessibilityIdentifier = "room_input_board"
```

- [ ] **Step 5: 找到退出确认弹窗 VC，添加 ID**

需在 `SCRoomExitDialogComponent` 或 `SCRoomExitViewController` 中找到离开和最小化按钮：

```swift
view.accessibilityIdentifier = "room_exit_dialog"
leaveBtn.accessibilityIdentifier = "room_exit_leave_btn"
minimizeBtn.accessibilityIdentifier = "room_exit_minimize_btn"
```

---

## Task 12: 编译安装 + WDA 验证

- [ ] **Step 1: 编译 SoulChill App**

```bash
cd /Users/user/Documents/business/SoulChill
xcodebuild -workspace SoulChill.xcworkspace -scheme SoulChill -sdk iphoneos -configuration Debug build
```

或通过 Xcode GUI 编译到真机。

- [ ] **Step 2: 安装到真机**

```bash
xcrun devicectl device install app --device <UDID> build/Debug-iphoneos/SoulChill.app
```

- [ ] **Step 3: 重启 maestro-runner serve**

```bash
# 先 kill 旧进程
lsof -i :9900 | tail -1 | awk '{print $2}' | xargs kill
# 重新启动
maestro-runner --platform ios --team-id <TEAM_ID> serve
```

- [ ] **Step 4: 用 WDA source XML 验证 5 帧 ID**

```python
# 逐个 Tab 验证
import requests

m_url = "http://localhost:9900"

# 切到各 Tab 并验证
for tab_id in ["tab_home", "tab_live", "tab_feed", "tab_message", "tab_profile"]:
    requests.post(f"{m_url}/tap", json={"id": tab_id})
    import time; time.sleep(2)
    xml = requests.get(f"{m_url}/source").text
    # 检查对应页面级 ID
    page_ids = {
        "tab_home": "home_page",
        "tab_live": "live_list_page",
        "tab_feed": "feed_page",
        "tab_message": "msg_page",
        "tab_profile": "profile_page",
    }
    expected = page_ids[tab_id]
    print(f"{tab_id} -> {expected}: {'✅' if expected in xml else '❌'}")
```

- [ ] **Step 5: 进入房间验证房间 ID**

需要手动进入各类房间，通过 WDA source 验证 `chat_room_page`、`video_room_page`、`single_live_page` 等 ID。

---

## Task 13: 更新 E2E 测试文档和 ui_parser

**Files:**
- Modify: `/Users/user/Documents/Cursor/auto-test/pye2e/lib/ui_parser.py`
- Modify: `/Users/user/Documents/Cursor/auto-test/.cursor/skills/e2e-test-dev/reference.md`

- [ ] **Step 1: 在 ui_parser.py 中新增页面匹配规则**

在 `_ALL_PAGES` 列表中添加：

```python
PageModule(
    name="live_list",
    priority=55,
    match=lambda els: exists_by_name(els, "live_list_page"),
),
PageModule(
    name="feed",
    priority=56,
    match=lambda els: exists_by_name(els, "feed_page"),
),
PageModule(
    name="message",
    priority=57,
    match=lambda els: exists_by_name(els, "msg_page"),
),
PageModule(
    name="profile",
    priority=58,
    match=lambda els: exists_by_name(els, "profile_page"),
),
PageModule(
    name="chat_room",
    priority=15,
    match=lambda els: exists_by_name(els, "chat_room_page"),
    popup_rules=[
        PopupRule(key="room_exit", names=["room_exit_dialog"]),
    ],
),
PageModule(
    name="video_room",
    priority=16,
    match=lambda els: exists_by_name(els, "video_room_page"),
    popup_rules=[
        PopupRule(key="room_exit", names=["room_exit_dialog"]),
    ],
),
PageModule(
    name="single_live",
    priority=17,
    match=lambda els: exists_by_name(els, "single_live_page"),
    popup_rules=[
        PopupRule(key="room_exit", names=["room_exit_dialog"]),
    ],
),
```

- [ ] **Step 2: 更新 reference.md 的 ID 列表**

将所有新 ID 追加到 reference.md 的"已验证可用的 ID"表中。

- [ ] **Step 3: Commit 文档更新**

```bash
cd /Users/user/Documents/Cursor/auto-test
git add pye2e/lib/ui_parser.py .cursor/skills/e2e-test-dev/reference.md
git commit -m "feat: add page rules and ID reference for 5-tab + 3-room accessibility IDs"
```
