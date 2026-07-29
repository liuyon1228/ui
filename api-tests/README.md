# SoulChill 接口自动化框架

基于 **pytest + requests** 的 HTTP 接口自动化，放在 `ScUi/api-tests`。约定对齐 `sc-ios-auto-test`（markers、用例 docstring、`.env` 配置、运行脚本形态）。

## 目录结构

```
api-tests/
├── pytest.ini              # pytest 配置与 markers
├── conftest.py             # fixtures / 环境过滤 / order
├── .env.example            # 环境变量模板
├── requirements.txt
├── lib/                    # 公共库
│   ├── settings.py         # 配置（env > .env > 默认）
│   ├── api_client.py       # Session 客户端 + 重试
│   ├── assertions.py       # HTTP / 业务码 / JSON Schema
│   ├── case_title.py       # 用例名称解析（对齐 UI 报告约定）
│   ├── case_doc.py         # 用例文件头模板
│   └── data_loader.py      # YAML 测试数据
├── apis/                   # 按业务域封装接口
│   └── auth_api.py
├── data/                   # 测试数据 / Schema
│   └── auth.yaml
├── tests/                  # 用例（按域分子目录）
│   ├── framework/          # 框架离线自检（本地 mock server，不依赖外网）
│   ├── smoke/
│   └── auth/
├── scripts/
│   └── run_tests.sh
└── reports/                # HTML 报告（gitignore）
```

## 从 sc-ios-auto-test 复用的约定

| 能力 | 来源 | 本框架 |
|------|------|--------|
| pytest markers / log_cli | `pytest.ini` | 同名业务 markers + `smoke`/`order`/`prod_skip` |
| `.env` 配置优先级 | `platform_config.py` | `lib/settings.py` |
| Session + 重试 | `maestro.py` `_get/_post` | `lib/api_client.py` |
| 用例名称 docstring | `case_title.py` / `case_doc.py` | 同结构，框架名改为 API |
| 缺配置 skip | `test_login_phone.py` | `auth_token` fixture / 登录用例 |
| 运行脚本 | `run_pytest.sh` | `scripts/run_tests.sh` |

## 快速开始

```bash
cd api-tests
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# 编辑 .env：填写 BASE_URL、测试账号等

chmod +x scripts/run_tests.sh
./scripts/run_tests.sh -m smoke
```

常用命令：

```bash
# 框架自检（不依赖外部服务，改完 lib/ 后建议先跑）
./scripts/run_tests.sh tests/framework -v

# 全部用例
./scripts/run_tests.sh

# 指定模块
./scripts/run_tests.sh tests/auth -v

# 冒烟
./scripts/run_tests.sh -m smoke

# 覆盖环境
./scripts/run_tests.sh --env=staging --base-url=https://api.example.com
```

报告默认输出到 `reports/report.html`。

## 编写用例

1. 在 `apis/` 增加域 API 封装（路径常量 + 方法）。
2. 在 `tests/<domain>/` 新增 `test_*.py`，使用统一 docstring（`用例名称` / `测试步骤` / `预期结果`）。
3. 打上 markers：`@pytest.mark.auth`、`@pytest.mark.smoke`、`@pytest.mark.order(10)` 等。
4. 通过 fixture 取客户端：`api_client` / `fresh_client` / `authed_client`。

示例：

```python
@pytest.mark.auth
@pytest.mark.smoke
def test_xxx(fresh_client):
    """
    用例名称: xxx
    测试步骤:
        1. 调用接口
    预期结果: 业务成功
    """
    resp = fresh_client.get("/api/v1/xxx")
    assert_status(resp, 200)
    assert_business_ok(resp)
```

## 接入真实服务时

1. 修改 `.env` 中 `BASE_URL`、`EC_FIELD`、`EC_SUCCESS`。
2. 更新 `apis/auth_api.py` 中的路径与请求体字段。
3. 按需调整 `data/*.yaml` 中的 JSON Schema。
4. 登录路径就绪后，依赖 `authed_client` 的用例会自动带 Token。

## 设计说明

- **安全**：密钥只放 `.env`（已 gitignore），示例文件不含真实口令；请求/响应日志会对 `password`、`token` 等字段以及 URL 查询参数自动脱敏。
- **可维护**：域 API 与用例分离；断言集中在 `lib/assertions.py`。
- **稳定**：缺环境 / 连不上 / 404 未接入时 `pytest.skip`，避免骨架阶段整批失败。
- **重试**：仅 `GET/HEAD/OPTIONS` 自动重试（次数由 `REQUEST_RETRIES` 控制），非幂等请求不重试以免重复下单类副作用。

### `.env` 书写规则

支持 `export KEY=value`、引号包裹（`KEY="a b"`）和未加引号时的行内注释（`KEY=15  # 说明`）。
值中若含 `#`，请用引号包裹。
