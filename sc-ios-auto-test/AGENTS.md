# SoulChill E2E 自动化测试

基于 maestro-runner serve + pytest 的移动端 E2E 测试项目（iOS + Android）。App: `live.soulchill.ios` / `com.live.soulchill`。

- **操作手册（推荐）**：[docs/e2e-operations.md](docs/e2e-operations.md) — 环境搭建、运行、录制、故障排查
- **运行测试 (iOS)**：`./scripts/run_e2e.sh <path>`
- **运行测试 (Android)**：`./scripts/run_e2e.sh --platform=android <path>` — 详见 [docs/android-setup.md](docs/android-setup.md)
- **平台用例规范**：[docs/platform-cases.md](docs/platform-cases.md)（ios_only / android_only / 通用）
- **Case 录制**：`./scripts/start_recording.sh`（Android 加 `--platform android`）→ 浏览器打开 `http://localhost:3200`
- **开发规范**：`.cursor/skills/e2e-test-dev/SKILL.md`（编写/调试/运行 case 的完整指南）
- **专项 Skill**：
  - `.cursor/skills/e2e-recorder-ops/SKILL.md` — `./sc` 录制与日常跑用例
  - `.cursor/skills/e2e-case-media/SKILL.md` — 截图/录屏/报告
  - `.cursor/skills/e2e-case-authoring/SKILL.md` — 从需求编写 YAML/Python 用例
- **录制指南**：`.cursor/skills/e2e-test-dev/case-recorder.md`（录制控制台使用说明、API 参考、架构）
- **ID 参考**：`.cursor/skills/e2e-test-dev/reference.md`（accessibilityIdentifier 列表和 WDA 规则）
