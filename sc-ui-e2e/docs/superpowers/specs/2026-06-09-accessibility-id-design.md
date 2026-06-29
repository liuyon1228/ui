# SoulChill Accessibility ID 埋点设计

> 为 5 个 Tab 帧和 3 类房间添加 `accessibilityIdentifier`，支撑 E2E 自动化测试。

## 背景

当前仅登录/注册模块和 Tab Bar 有完整的 accessibility ID。首页内部元素、动态/消息/个人中心页面、以及整个房间模块（语音房/视频房/单人直播）均未设置 ID，E2E 测试只能依赖文本匹配和 OCR，不稳定且多语言不兼容。

## 实施方案

一次性全量添加所有 ID，一次编译安装，集中用 WDA source XML 验证。

## 命名规范

### 前缀规则

| 模块 | 前缀 | 互不包含校验 |
|------|------|-------------|
| 首页/星球 | `planet_` | ✅ |
| 派对/房间列表 | `live_list_` | ✅ |
| 动态 | `feed_` | ✅ |
| 消息 | `msg_` | ✅ |
| 个人中心 | `profile_` | ✅ |
| 语音房 | `chat_room_` | ✅ |
| 视频房 | `video_room_` | ✅ |
| 单人直播 | `single_live_` | ✅ |
| 礼物面板 | `gift_` | ✅ |
| 房间公共 | `room_` | ✅ |

### 约束

- maestro-runner 用 `CONTAINS` 匹配，任何 ID 不能是另一个 ID 的子串
- 已有 ID 保持不变：`home_page`、`tab_*`、`settings_button`、`settings_page`、`login_*`、`register_*` 等
- 动态麦位 ID 用 `{prefix}seat_{n}` 格式，n 从 0 开始

## ID 清单

### 1. 星球/首页（PlanetViewController）

已有：`home_page`

| ID | 控件 | 定义位置 |
|----|------|---------|
| `planet_filter_btn` | 筛选按钮 | `PlanetNavBar.filterButton` |
| `planet_task_center` | 任务中心 | `PlanetTaskCenterView` |
| `planet_tab_recommend` | 推荐 Tab | `JXCategoryTitleView` 第 0 项 |
| `planet_tab_new` | 最新 Tab | `JXCategoryTitleView` 第 1 项 |
| `planet_entrance_voice` | 语音匹配入口 | `PlanetItemContentView` voiceMatch 卡片 |
| `planet_entrance_chatroom` | 聊天室入口 | `PlanetItemContentView` chatRoom 卡片 |
| `planet_entrance_text` | 文字匹配入口 | `PlanetItemContentView` messageMatch 卡片 |
| `planet_entrance_game` | 游戏入口 | `PlanetItemContentView` games 卡片 |
| `planet_user_cell` | 推荐用户 Cell | `RecommendUserCell` |
| `planet_sphere` | 星球球体 | `PlanetSphereView` |
| `planet_online_count` | 在线人数 | `PlanetOnlineView` |

### 2. 派对/房间列表（SCLiveMainVC）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `live_list_page` | 页面级 | `SCLiveMainVC.view` |
| `live_list_category` | 分类 Tab 栏 | `SCLiveCategoryListViewController` 分类视图 |
| `live_list_room_cell` | 房间列表 Cell | 房间列表 Cell |
| `live_list_create_btn` | 创建房间按钮 | 创建/开播入口 |

### 3. 动态（MomentFeedViewController）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `feed_page` | 页面级 | `MomentFeedViewController.view` |
| `feed_tab_moment` | 动态子 Tab | `JXCategoryTitleView` "动态" |
| `feed_tab_following` | 关注子 Tab | `JXCategoryTitleView` "关注" |
| `feed_post_btn` | 发帖按钮 | `navMomentBtn` |
| `feed_moment_cell` | 动态列表 Cell | `SCDynamicListCell` |

### 4. 消息（MessageListViewController）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `msg_page` | 页面级 | `MessageListViewController.view` |
| `msg_search_btn` | 搜索按钮 | `SCMessageListNavView.searchBtn` |
| `msg_friends_btn` | 好友按钮 | `SCMessageListNavView.rightBtn` |
| `msg_category_all` | 全部筛选 | `ChatCategoryView` 第 0 项 |
| `msg_category_friends` | 好友筛选 | `ChatCategoryView` 第 1 项 |
| `msg_category_official` | 官方筛选 | `ChatCategoryView` 第 2 项 |
| `msg_conversation_cell` | 会话 Cell | `MessageListCell` |

### 5. 我/个人中心（UserCenterVC）

已有：`settings_button`

| ID | 控件 | 定义位置 |
|----|------|---------|
| `profile_page` | 页面级 | `UserCenterVC.view` |
| `profile_user_info` | 用户信息区 | `UserCenterUserInfoCell` |
| `profile_relation_num` | 关注/粉丝数 | `UserCenterRelationNumCell` |
| `profile_wallet` | 钱包入口 | `UserCenterAnchorCenterInfoCell` |
| `profile_grid_card` | 功能宫格 | `UserCenterGridCardCell` |

### 6. 语音房（SCChatRoomViewController）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `chat_room_page` | 页面级 | `SCChatRoomViewController.view` |
| `chat_room_exit_btn` | 退出/更多 | `RoomTopExitView.exitBtn` |
| `chat_room_share_btn` | 分享按钮 | `RoomTopExitView.shareRoomButton` |
| `chat_room_host_info` | 房主信息 | `RoomTopUserInfoView` |
| `chat_room_mic_seat` | 麦位区域 | `SCChatRoomMicSeatView` |
| `chat_room_seat_{n}` | 单个麦位 (n=0-7) | `SCMicSeatCell` |
| `chat_room_chat_list` | 聊天列表 | `SCLiveChatView.tableView` |
| `chat_room_input_btn` | 发言按钮 | `SCLiveRoomBottomBarComponent.sendMsgB` |
| `chat_room_gift_btn` | 礼物按钮 | `SCLiveRoomBottomBarComponent.giftB` |
| `chat_room_menu_btn` | 菜单按钮 | `SCLiveRoomBottomBarComponent.menuB` |
| `chat_room_game_btn` | 游戏按钮 | `SCLiveRoomBottomBarComponent.gameB` |
| `chat_room_mic_btn` | 闭麦按钮 | `SCLiveRoomBottomBarComponent.closeMicB` |
| `chat_room_emotion_btn` | 表情按钮 | `SCLiveRoomBottomBarComponent.emotionB` |
| `chat_room_pk_btn` | PK 按钮 | `SCLiveRoomBottomBarComponent.pkBtn` |

### 7. 视频房（SCVideoRoomViewController）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `video_room_page` | 页面级 | `SCVideoRoomViewController.view` |
| `video_room_exit_btn` | 退出按钮 | `RoomTopExitView.exitBtn` |
| `video_room_share_btn` | 分享按钮 | `RoomTopExitView.shareRoomButton` |
| `video_room_mic_seat` | 麦位区域 | `VideoMicSeatComponent` |
| `video_room_seat_{n}` | 单个麦位 (n=0-7) | `VideoSeatCell` |
| `video_room_chat_list` | 聊天列表 | `SCLiveChatView.tableView` |
| `video_room_gift_btn` | 礼物按钮 | `SCVideoRoomBottomView` |
| `video_room_msg_btn` | 发言按钮 | `SCVideoRoomBottomView` |
| `video_room_menu_btn` | 菜单按钮 | `SCVideoRoomBottomView` |
| `video_room_mic_btn` | 麦克风按钮 | `SCVideoRoomBottomView` |

### 8. 单人直播（SingleLiveRoomViewController）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `single_live_page` | 页面级 | `SingleLiveRoomViewController.view` |
| `single_live_exit_btn` | 退出按钮 | `RoomTopExitView.exitBtn` |
| `single_live_chat_list` | 聊天列表 | `SCLiveChatView.tableView` |
| `single_live_gift_btn` | 礼物按钮 | `SCVideoRoomBottomView` |
| `single_live_msg_btn` | 发言按钮 | `SCVideoRoomBottomView` |
| `single_live_follow_btn` | 关注按钮 | 主播关注入口 |

### 9. 公共组件（跨房间复用）

| ID | 控件 | 定义位置 |
|----|------|---------|
| `gift_panel` | 礼物面板 | `SCGiftPanelViewController.view` |
| `gift_send_btn` | 发送礼物 | 礼物面板发送按钮 |
| `room_exit_dialog` | 退出确认弹窗 | `SCRoomExitViewController.view` |
| `room_exit_leave_btn` | 离开房间 | `SCRoomExitViewController` 离开按钮 |
| `room_exit_minimize_btn` | 最小化 | `SCRoomExitViewController` 最小化按钮 |
| `room_input_board` | 输入面板 | `LiveInputBoardView` |

## 源码文件索引

### 5 帧相关

| 文件 | 路径 |
|------|------|
| PlanetViewController | `.../PlanetModule/PlanetModule/New/Controller/PlanetViewController.swift` |
| PlanetNavBar | `.../PlanetModule/PlanetModule/New/View/PlanetNavBar.swift` |
| PlanetItemContentView | `.../PlanetModule/PlanetModule/New/View/PlanetItemContentView.swift` |
| RecommendUserCell | `.../PlanetModule/PlanetModule/New/View/RecommendUserCell.swift` |
| PlanetSphereView | `.../PlanetModule/PlanetModule/View/Sphere/PlanetSphereView.swift` |
| SCLiveMainVC | `.../LiveModule/LiveModule/RoomList/Controller/RoomList/SCLiveMainVC.m` |
| MomentFeedViewController | `.../DynamicModule/DynamicModule/Controller/MomentFeedViewController.swift` |
| MessageListViewController | `.../MessageModule/MessageModule/Controllers/MessageListViewController.swift` |
| UserCenterVC | `.../UserModule/UserModule/Controller/UserCenterVC.swift` |

### 房间相关

| 文件 | 路径 |
|------|------|
| SCChatRoomViewController | `.../LiveModule/LiveModule/Room/SCChatRoomViewController.m` |
| SCVideoRoomViewController | `.../LiveModule/LiveModule/Room/VideoRoom/SCVideoRoomViewController.swift` |
| SingleLiveRoomViewController | `.../LiveModule/LiveModule/Room/SingleLive/SingleLiveRoomViewController.swift` |
| RoomTopExitView | `.../LiveModule/LiveModule/LiveRoomComponent/RoomInfo/RoomTop/RoomTopExitView.swift` |
| SCLiveRoomBottomBarComponent | `.../LiveModule/LiveModule/LiveRoomComponent/BottomBar/SCLiveRoomBottomBarComponent.m` |
| SCVideoRoomBottomView | `.../LiveModule/LiveModule/Room/VideoRoom/RoomComponent/Bottom/SCVideoRoomBottomView.swift` |
| SCLiveChatView | `.../LiveModule/LiveModule/LiveRoomComponent/GroupComponent/InputGroup/Chat/SCLiveChatView.swift` |
| SCMicSeatCell | `.../LiveModule/LiveModule/LiveRoomComponent/SCMicSeat/SCMicSeatCell.m` |
| VideoSeatCell | `.../LiveModule/LiveModule/Room/VideoRoom/RoomComponent/MicSeat/VideoSeatCell.swift` |
| SCGiftPanelViewController | `.../GiftModule/GiftModule/ViewController/SCGiftPanelViewController.m` |
| SCRoomExitViewController | `.../LiveModule/LiveModule/LiveRoomComponent/ExitDialog/` |
| LiveInputBoardView | `.../LiveModule/LiveModule/LiveRoomComponent/GroupComponent/InputGroup/Input/LiveInputBoardView.swift` |

## 实施注意事项

### 共用组件的动态 ID

`RoomTopExitView`、`SCLiveChatView`、`SCVideoRoomBottomView` 等公共组件被多种房间复用。有两种实施方式：

- **方案 A（简单）**：公共组件用统一 ID（如 `room_exit_btn`），不区分房间类型。E2E 测试通过页面级 ID 判断房间类型。
- **方案 B（精确）**：由外层 VC 在 `viewDidLoad` 后通过 `view.viewWithTag / 属性引用` 设置带前缀的 ID。

推荐**方案 A**——大多数 E2E 场景只需知道"在房间里"，具体房间类型通过页面级 ID 区分。仅当公共组件的 ID 需要精确区分房间类型时才用方案 B。

如果采用方案 A，将上述 3 类房间中的公共组件 ID 统一为：
- `room_exit_btn`（替代 `chat_room_exit_btn` / `video_room_exit_btn` / `single_live_exit_btn`）
- `room_share_btn`（替代 `chat_room_share_btn` / `video_room_share_btn`）
- `room_chat_list`（替代 3 个 `*_chat_list`）

各房间独有的 ID（如语音房底栏 vs 视频房底栏）仍保持前缀区分。

## 实施要求

1. 在对应源文件的 `viewDidLoad` 或初始化方法中设置 `accessibilityIdentifier`
2. ObjC 文件用 `self.view.accessibilityIdentifier = @"xxx"`
3. Swift 文件用 `view.accessibilityIdentifier = "xxx"`
4. 动态麦位 ID 在 Cell 配置方法中根据 `seatNo` 生成
5. JXCategoryTitleView 的子 Tab 需在配置完成后遍历子视图设置 ID
6. 编译安装后用 WDA source XML 逐个验证
7. 同步更新 `pye2e/lib/ui_parser.py` 的页面匹配规则
8. 同步更新 `.cursor/skills/e2e-test-dev/reference.md` 的 ID 列表

## 统计

- 新增 ID 总数：约 76 个
- 涉及源文件：约 20 个
- ObjC 文件：约 5 个（语音房组件为 ObjC）
- Swift 文件：约 15 个
