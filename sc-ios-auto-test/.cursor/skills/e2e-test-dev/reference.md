# iOS 源码与 Accessibility ID 参考

iOS 工程源码路径：`/Users/user/Documents/business/tmp`

测试用例通过 `accessibilityIdentifier` 定位 UI 元素。如果需要新增或修改 ID：

1. 在 iOS 源码中搜索/修改对应控件的 `accessibilityIdentifier` 设置
2. **修改后必须重新编译安装 App 到真机**，否则测试无法找到新 ID
3. 安装方式：`xcrun devicectl device install app`（`xcodebuild install` 只安装到 Mac 本地目录，不会部署到真机）
4. 安装后需重启 maestro-runner serve（WDA session 会因 App 重装失效）
5. 同步更新 `pye2e/lib/ui_parser.py` 中的页面匹配规则

## accessibilityIdentifier 在 WDA 中的识别规则（重要）

WDA class chain query 可以找到所有设置了 `accessibilityIdentifier` 的元素，**无论 `isAccessibilityElement` 是否为 true**。`accessibilityIdentifier` 映射到 WDA XML 的 `name` 属性。

| 设置方式 | WDA 可识别 | 说明 |
|---------|-----------|------|
| UIButton / UILabel 上设置 | **有效** | 直接设置即可 |
| UIViewController.view 上设置 | **有效** | 在 XML 中显示为 `XCUIElementTypeOther name="xxx"`，但仅当该 VC 在前台时 `is_visible` 才返回 True |
| CYLTabBarController 的 tabBarItem 上设置 | **无效** | CYL 用自定义 UIButton 渲染 tab，忽略 tabBarItem 的 accessibilityIdentifier |

**`is_visible` 的可见性条件**：需要元素存在**且**当前屏幕上可见。例如 `is_visible(id="home_page")` 只在首页 tab 时为 True，切到"我" tab 后 PlanetViewController 不在前台，返回 False。

**验证 ID 是否生效** — 必须用 WDA source XML 实际验证，不能猜测：

```python
xml = m.source()
print('home_page' in xml)       # True = WDA 可识别
print(m.is_visible(id='xxx'))   # True = 当前可见可用
```

## 已验证可用的 ID

| ID | 控件类型 | 定义位置 | WDA 状态 |
|----|---------|---------|----------|
| `settings_button` | UIButton | UserCenterVC.swift | 可用 |
| `h5_popup_close_btn` | UIButton | 原生关闭按钮 | 可用 |
| `login_apple_button` | UIButton | 登录页 | 可用 |
| `login_phone_button` | UIButton | 登录页 | 可用 |
| `soul_test_page` | — | 做题页 | 可用 |
| `soul_test_choice_0` | — | 做题选项 | 可用 |
| `soul_test_go_home` | — | 做题页跳过 | 可用 |
| `register_info_page` | — | 注册信息页 | 可用 |
| `register_gender_male/female` | UIButton | 性别选择 | 可用 |
| `register_birthday` | — | 生日区域 | 可用 |
| `register_info_continue` | UIButton | 继续按钮 | 可用 |
| `register_info_skip` | UIButton | 跳过按钮 | 可用 |
| `birthday_picker_save` | UIButton | 日期选择器保存 | 可用 |
| `register_finish_page` | — | 注册完成页 | 可用 |
| `register_finish_skip` | UIButton | 注册完成跳过 | 可用 |
| `login_sms_verify` | UIButton | 验证码页"验证"按钮 | 可用 |

## 新增 ID（待编译验证）

### 5 帧页面级 + 关键元素

| ID | 控件 | 定义位置 | WDA 状态 |
|----|------|---------|----------|
| `planet_filter_btn` | 筛选按钮 | PlanetNavBar | 待验证 |
| `planet_task_center` | 任务中心 | PlanetTaskCenterView | 待验证 |
| `planet_tab_recommend` | 推荐 Tab | JXCategoryTitleView | 待验证 |
| `planet_tab_new` | 最新 Tab | JXCategoryTitleView | 待验证 |
| `planet_entrance_voice` | 语音匹配入口 | PlanetItemContentView | 待验证 |
| `planet_entrance_chatroom` | 聊天室入口 | PlanetItemContentView | 待验证 |
| `planet_entrance_text` | 文字匹配入口 | PlanetItemContentView | 待验证 |
| `planet_entrance_game` | 游戏入口 | PlanetItemContentView | 待验证 |
| `planet_user_cell` | 推荐用户 Cell | RecommendUserCell | 待验证 |
| `planet_sphere` | 星球球体 | PlanetSphereView | 待验证 |
| `planet_online_count` | 在线人数 | PlanetOnlineView | 待验证 |
| `live_list_page` | 派对 Tab 页面 | SCLiveMainVC.view | 待验证 |
| `live_list_category` | 分类 Tab 栏 | SCLiveCategoryListVC | 待验证 |
| `live_list_create_btn` | 创建房间 | SCLiveCategoryListVC | 待验证 |
| `live_list_room_cell` | 房间列表 Cell | LiveRoomListCell | 待验证 |
| `feed_page` | 动态 Tab 页面 | MomentFeedVC.view | 待验证 |
| `feed_post_btn` | 发帖按钮 | navMomentBtn | 待验证 |
| `feed_tab_moment` | 动态子 Tab | JXCategoryTitleView | 待验证 |
| `feed_tab_following` | 关注子 Tab | JXCategoryTitleView | 待验证 |
| `feed_moment_cell` | 动态 Cell | SCDynamicListCell | 待验证 |
| `msg_page` | 消息 Tab 页面 | MessageListVC.view | 待验证 |
| `msg_search_btn` | 搜索按钮 | SCMessageListNavView | 待验证 |
| `msg_friends_btn` | 好友按钮 | SCMessageListNavView | 待验证 |
| `msg_category_all` | 全部筛选 | ChatCategoryView | 待验证 |
| `msg_category_friends` | 好友筛选 | ChatCategoryView | 待验证 |
| `msg_category_official` | 官方筛选 | ChatCategoryView | 待验证 |
| `msg_conversation_cell` | 会话 Cell | MessageListCell | 待验证 |
| `profile_page` | 我 Tab 页面 | UserCenterVC.view | 待验证 |
| `profile_user_info` | 用户信息区 | UserCenterUserInfoCell | 待验证 |
| `profile_relation_num` | 关注/粉丝数 | UserCenterRelationNumCell | 待验证 |
| `profile_wallet` | 钱包入口 | UserCenterAnchorCenterInfoCell | 待验证 |
| `profile_grid_card` | 功能宫格 | UserCenterGridCardCell | 待验证 |

### 3 类房间

| ID | 控件 | 定义位置 | WDA 状态 |
|----|------|---------|----------|
| `chat_room_page` | 语音房页面 | SCChatRoomVC.view | 待验证 |
| `chat_room_input_btn` | 发言按钮 | BottomBarComponent | 待验证 |
| `chat_room_gift_btn` | 礼物按钮 | BottomBarComponent | 待验证 |
| `chat_room_menu_btn` | 菜单按钮 | BottomBarComponent | 待验证 |
| `chat_room_game_btn` | 游戏按钮 | BottomBarComponent | 待验证 |
| `chat_room_mic_btn` | 闭麦按钮 | BottomBarComponent | 待验证 |
| `chat_room_emotion_btn` | 表情按钮 | BottomBarComponent | 待验证 |
| `chat_room_pk_btn` | PK 按钮 | BottomBarComponent | 待验证 |
| `chat_room_mic_seat` | 麦位区域 | SCChatRoomMicSeatView | 待验证 |
| `chat_room_seat_{n}` | 单个麦位 | SCMicSeatCell | 待验证 |
| `video_room_page` | 视频房页面 | SCVideoRoomVC.view | 待验证 |
| `video_room_gift_btn` | 礼物按钮 | SCVideoRoomBottomView | 待验证 |
| `video_room_msg_btn` | 发言按钮 | SCVideoRoomBottomView | 待验证 |
| `video_room_menu_btn` | 菜单按钮 | SCVideoRoomBottomView | 待验证 |
| `video_room_mic_btn` | 麦克风按钮 | SCVideoRoomBottomView | 待验证 |
| `video_room_seat_{n}` | 单个麦位 | VideoSeatCell | 待验证 |
| `single_live_page` | 单人直播页面 | SingleLiveRoomVC.view | 待验证 |
| `single_live_follow_btn` | 关注按钮 | SingleLiveTopInfoComponent | 待验证 |

### 公共房间组件

| ID | 控件 | 定义位置 | WDA 状态 |
|----|------|---------|----------|
| `room_exit_btn` | 退出/更多 | RoomTopExitView | 待验证 |
| `room_share_btn` | 分享按钮 | RoomTopExitView | 待验证 |
| `room_chat_list` | 聊天列表 | SCLiveChatView | 待验证 |
| `gift_panel` | 礼物面板 | SCGiftPanelVC.view | 待验证 |
| `room_input_board` | 输入面板 | LiveInputBoardView | 待验证 |
| `room_exit_dialog` | 退出弹窗 | SCRoomExitVC.view | 待验证 |
| `room_exit_leave_btn` | 离开房间 | SCRoomExitVC | 待验证 |
| `room_exit_minimize_btn` | 最小化 | SCRoomExitVC | 待验证 |

## 已验证有效但需注意可见性条件的 ID

| ID | 设置位置 | WDA 状态 | 注意事项 |
|----|---------|----------|---------|
| `home_page` | PlanetViewController.view | **有效** | 仅首页 tab 在前台时 `is_visible` 返回 True |
| `settings_button` | UserCenterVC 的 UIButton | **有效** | 仅"我" tab 在前台时可见 |
| `settings_page` | SettingViewController.view | **有效** | 仅进入设置页后可见 |

## Tab Bar ID（已验证有效）

CYLTabBarController 的 `tabBarItem.accessibilityIdentifier` 本身无效，但通过在 `viewDidLayoutSubviews` 中遍历 `tabBar` 子视图手动设置 `accessibilityIdentifier`，已让以下 ID 生效：

| ID | 对应 Tab | label | WDA 状态 |
|----|---------|-------|----------|
| `tab_home` | 星球 | 星球 | ✅ 有效 |
| `tab_live` | 派对 | 派对 | ✅ 有效 |
| `tab_feed` | 动态 | 动态 | ✅ 有效 |
| `tab_message` | 消息 | 消息 | ✅ 有效 |
| `tab_profile` | 我 | 我 | ✅ 有效 |

> **命名注意**："我" tab 的 ID 是 `tab_profile`（不是 ~~`tab_me`~~）。

## maestro-runner CONTAINS 匹配陷阱（重要）

maestro-runner 的 `tap(id=xxx)` / `is_visible(id=xxx)` 使用 WDA class chain 的 `name CONTAINS 'xxx'` 查询，**不是精确匹配**。这意味着：

- `tap(id="tab_me")` 会被 `tab_message` 先匹配到（`tab_message` 包含子串 `tab_me`）
- **ID 命名规则：确保任何 ID 不是另一个 ID 的子串**

这是"我" tab 从 `tab_me` 改名为 `tab_profile` 的原因。

## CYLTabBarController accessibilityIdentifier 设置方案

仅靠 `tabBarItem.accessibilityIdentifier` 无效（CYL 不传播），必须在 `viewDidLayoutSubviews` 中手动遍历子视图设置：

```swift
override func viewDidLayoutSubviews() {
    super.viewDidLayoutSubviews()
    // 遍历 tabBar 子视图中的 UIControl，按 x 坐标排序后设置 ID
    let controls = collectTabControls(in: tabBar).sorted { $0.frame.origin.x < $1.frame.origin.x }
    for (index, tabType) in Self.tabList.enumerated() {
        guard index < controls.count, let aid = Self.tabAccessibilityIDs[tabType] else { continue }
        controls[index].accessibilityIdentifier = aid
    }
}
```
