# EAIP Windows 部署与运维脚本

本目录提供在 Windows 10/11 上部署、启动、检查、备份和恢复 EAIP 的批处理脚本。
脚本输出为英文，便于在 `cmd.exe` 的不同代码页下稳定显示；本文档为中文说明。

> 脚本路径均相对仓库根目录：
> `enterprise_ai_intelligence_platfrom\scripts\windows\`

## 前置条件

| 组件 | 用途 | 要求 |
|---|---|---|
| Docker Desktop | 全栈部署、依赖服务、spike | 已启动，含 Compose v2 |
| Python | 本地运行 API、迁移、测试 | 3.12+ |
| Node.js / npm | 本地运行 Web、构建 | 20+ |
| Git Bash / cmd | 运行脚本 | 使用 `cmd.exe` 运行 `.bat` |

Docker 不可用时，健康检查和本地 API/Web 仍可运行，但容器相关命令会明确报错。
`setup.bat` 会检测上述工具并给出安装提示。

## 快速开始

### 1. 首次准备

```bat
scripts\windows\setup.bat
```

该脚本会：

1. 创建 `.venv`（已存在则复用）并执行 `pip install -e ".[dev]"`；
2. 从示例生成环境文件：
   - `deploy\docker\.env`（Compose 密钥）
   - `.env`（本机 API 配置，默认开启 fake LLM / fake embeddings / fake Superset）
   - `apps\web\.env.local`（Next.js 本地配置）
3. 在 `apps\web` 中执行 `npm ci`。

可选参数：

```bat
rem 只准备环境文件
scripts\windows\setup.bat --skip-python --skip-web
rem 不动已有 .env 文件
scripts\windows\setup.bat --skip-env
```

> 演示密码仅用于本地。任何共享、远程或生产环境都必须先修改
> `deploy\docker\.env`（Postgres 首次建卷时由 `postgres/init-dbs.sh` 读取），并同步
> `deploy\docker\seaweedfs\s3.json` 等配置。

### 2. 全栈 Docker 部署（推荐先验证）

```bat
scripts\windows\deploy.bat
```

`deploy.bat` 会启动 `eaip-stack` 全部服务（含 Temporal / Temporal UI /
`eaip-temporal-worker`）并自动执行数据库迁移：

| 服务 | 地址 |
|---|---|
| Web | http://localhost:3000 |
| API | http://localhost:8000 |
| API 文档 | http://localhost:8000/docs |
| Keycloak | http://localhost:8080 |
| Superset | http://localhost:8088 |
| Temporal UI | http://localhost:8233 |

可选可观测性：在 `deploy\docker\.env` 设置 `LANGFUSE_PUBLIC_KEY` /
`LANGFUSE_SECRET_KEY`（云端 Langfuse，无本地 Compose 服务）。

常用参数：

```bat
rem 启动前拉取镜像
scripts\windows\deploy.bat --pull
rem 不重建 API / Web 镜像
scripts\windows\deploy.bat --no-build
rem 跳过 Alembic 迁移
scripts\windows\deploy.bat --no-migrate
```

停止与检查：

```bat
scripts\windows\status.bat
scripts\windows\healthcheck.bat
scripts\windows\stop.bat
rem 同时删除数据卷，需要输入 WIPE 确认
scripts\windows\stop.bat --wipe
```

### 3. 本地开发（依赖在 Docker，API/Web 在主机）

```bat
rem 启动依赖并执行迁移
scripts\windows\dev-infra.bat
rem 首次或换数据卷后：创建 DevAuth 使用的 tenant/workspace
scripts\windows\seed-dev.bat
rem 另开终端运行 API
scripts\windows\dev-api.bat
rem 另开终端运行 Web
scripts\windows\dev-web.bat
```

或一条命令打开 API 与 Web 两个窗口：

```bat
scripts\windows\dev-all.bat
rem 只启动 postgres / valkey / seaweedfs / docling
scripts\windows\dev-all.bat --minimal
rem 依赖已在运行，只打开 API 与 Web
scripts\windows\dev-all.bat --no-infra
```

`dev-infra.bat` 使用 `docker-compose.dev-ports.yml` 将私有服务绑定到
`127.0.0.1`，使主机上的 API、Alembic 和 Web 能访问。该覆盖文件还会把仅位于
`internal` 网络的服务接入非内部网络（否则 Docker 不会发布端口），但端口始终只绑定
回环地址。

| 服务 | 端口 |
|---|---|
| PostgreSQL | 5432 |
| Valkey | 6379（可用 `EAIP_DEV_VALKEY_PORT` 覆盖） |
| SeaweedFS S3 | 8333 |
| Docling | 5001 |
| LiteLLM | 4000 |
| Keycloak | 8080 |
| Superset | 8088 |
| Temporal gRPC | 7233（`dev-ports` 发布；全栈默认可选） |
| Temporal UI | 8233 |
| Edge（Caddy 覆盖） | 8085 |

> **端口冲突**：如果本机已有 PostgreSQL/Redis 等占用上述端口，
> `dev-infra.bat` 会在启动前检测并中止，避免产生难以理解的 Compose 错误。
> 请先停止冲突服务，或修改
> `deploy\docker\docker-compose.dev-ports.yml` 的映射，并同步更新根 `.env`
> 中的 `DATABASE_URL`、`VALKEY_URL`、`S3_ENDPOINT`、`DOCLING_BASE_URL` 等地址。
>
> Valkey 端口可以单独覆盖：在 `deploy\docker\.env` 设置
> `EAIP_DEV_VALKEY_PORT=16379`（dev-infra 与 spike 都会使用），并把根 `.env`
> 的 `VALKEY_URL` 改为 `localhost:16379`。

用 `--minimal` 时，默认的 fake LLM / fake embeddings / fake Superset
（见根 `.env`）足以跑通文档上传、检索和报告的最小切片。

### 4. Docling SPIKE-01

```bat
rem 启动 spike 子集，等待 docling，跑基准
scripts\windows\spike.bat
rem 只启动并等待
scripts\windows\spike.bat up
rem 只跑 scripts\spike_benchmark.py
scripts\windows\spike.bat bench
scripts\windows\spike.bat status
scripts\windows\spike.bat down
rem 删除 spike 数据卷，需要输入 WIPE 确认
scripts\windows\spike.bat down --wipe
```

spike 会发布 PostgreSQL 5432、Valkey 6379（或 `EAIP_DEV_VALKEY_PORT`）、
SeaweedFS 8333、docling 5001；
同样会进行端口冲突检查。

## 脚本清单

| 脚本 | 作用 |
|---|---|
| `setup.bat` | 一次性准备 Python/Node 依赖与环境文件 |
| `generate-secrets.bat` | 批量生成 `deploy\docker\.env` 密钥，可选同步初始化配置 |
| `seed-dev.bat` | 创建 DevAuth 使用的本地 tenant/workspace（首次上传前需要） |
| `dev-shell.bat` | 打开已激活 `.venv` 的交互式 cmd |
| `dev-infra.bat` | 启动带 localhost 端口映射的 Compose 依赖，并迁移 |
| `dev-api.bat` | 主机运行 FastAPI（`uvicorn --reload`） |
| `dev-web.bat` | 主机运行 Next.js（`npm run dev`） |
| `dev-all.bat` | 启动依赖 + API + Web 两个新窗口 |
| `deploy.bat` | 构建并启动全栈 Docker，等待 API，执行迁移 |
| `spike.bat` | 管理 SPIKE-01 子集并运行基准 |
| `stop.bat` | 停止 `eaip-stack` / `eaip-spike`，可选删除卷 |
| `restart.bat` | 重启整套或单个 Compose 服务 |
| `status.bat` | 展示容器、HTTP 端点和端口监听状态（总是退出 0） |
| `healthcheck.bat` | 按当前运行栈做健康判定，失败退出 1 |
| `logs.bat` | 查看/跟踪 Compose 日志 |
| `migrate.bat` | 执行 Alembic 动作（容器内或主机） |
| `backup.bat` | 导出 PostgreSQL 各库到 `backups\` |
| `restore.bat` | 从备份目录恢复数据库（危险操作，需确认） |
| `db-shell.bat` | 进入 PostgreSQL `psql` |
| `test.bat` | 运行 pytest，可选 ruff 与 Web 构建 |
| `_common.bat` | 内部共享库，不直接运行 |

## 常用运维

### 状态与健康

```bat
scripts\windows\status.bat
scripts\windows\healthcheck.bat
```

`status.bat` 始终退出 0，适合人工查看。
`healthcheck.bat` 判断当前实际存在的栈：

- `eaip-stack` 存在时，API/Web/Keycloak/Superset 必须健康；若 Temporal
  已启动，则 `eaip-temporal-worker` 与 Temporal UI 也必须健康；
- 仅 `eaip-spike` 时，只检查 spike 相关服务；
- 本地 API/Web 若在运行也会检查；
- 未检测到任何 EAIP 服务时退出 1。

### 日志

```bat
scripts\windows\logs.bat
scripts\windows\logs.bat -f
scripts\windows\logs.bat eaip-api
scripts\windows\logs.bat eaip-temporal-worker -f
scripts\windows\logs.bat --spike docling-serve -f
set "EAIP_LOG_TAIL=1000"
scripts\windows\logs.bat
```

### 重启

```bat
scripts\windows\restart.bat
scripts\windows\restart.bat eaip-api
scripts\windows\restart.bat eaip-temporal-worker
scripts\windows\restart.bat --spike docling-serve
```

### 数据库迁移

```bat
rem upgrade head，自动选择模式
scripts\windows\migrate.bat
scripts\windows\migrate.bat current
scripts\windows\migrate.bat history
scripts\windows\migrate.bat --host current
scripts\windows\migrate.bat --docker upgrade head
rem 危险：回退一个版本
scripts\windows\migrate.bat down -1 --yes
scripts\windows\migrate.bat revision "add index"
```

模式说明：

- **docker**：`eaip-api` 容器运行中时自动使用，执行
  `docker compose exec eaip-api alembic ...`；
- **host**：无 API 容器时使用，要求 `.venv` 且 PostgreSQL 暴露在
  `localhost:5432`（`dev-infra.bat` 或 `spike.bat` 会满足）。

实现细节：迁移 001 需要 `uuid-ossp` 扩展，迁移 002 需要在 `eaip_core` 中创建
`analytics` schema。应用角色 `eaip_app` 既不能创建非 trusted 扩展，默认也没有数据库级
`CREATE` 权限。脚本会在迁移前以 `PG_ROOT_USER` 预先创建扩展并授予
`GRANT CREATE ON DATABASE eaip_core TO eaip_app`；迁移本身仍以应用角色执行，以保证
`analytics` schema 的对象所有权正确。

> 上述授权是为本地部署中的迁移便利。生产环境建议使用独立的迁移角色，在迁移完成后
> 收回应用角色的 DDL 权限，而不是长期让运行态应用拥有建表能力。

### 备份与恢复

```bat
scripts\windows\backup.bat
rem 额外归档 SeaweedFS /data（尽力而为）
scripts\windows\backup.bat --objects
scripts\windows\restore.bat backups\20261130-153000
scripts\windows\restore.bat backups\20261130-153000 --yes
```

备份内容：

- `eaip_core`、`eaip_analytics`、`keycloak`、`litellm`、`superset`、
  `temporal`、`temporal_visibility` 的 `pg_dump -Fc` 文件；
- `globals.sql`（角色等全局对象）；
- `manifest.txt`；
- `--objects` 时的 `seaweedfs-data.tar.gz`。

注意事项：

- 恢复会 **DROP 并替换** 目标库对象，执行前建议先做一次新备份；
- 全栈恢复会先停止使用 PostgreSQL 的应用服务（含 Temporal worker / UI /
  server），恢复后再启动此前在运行的服务；
- 备份通过 `pg_dump` 在线执行，各数据库之间不是同一时刻的全局快照；
- `globals.sql` 的恢复为尽力而为：已存在的角色会报重复，密码不会自动更新；
- 默认不备份 SeaweedFS 对象；如需完整数据，请使用 `--objects`；
- `stop.bat --wipe` 会删除 Docker 卷，但不会删除 `backups\` 目录。

### 数据库 Shell

```bat
scripts\windows\db-shell.bat
scripts\windows\db-shell.bat eaip_analytics
scripts\windows\db-shell.bat temporal
scripts\windows\db-shell.bat --spike eaip_core
```

### 测试与构建

```bat
scripts\windows\test.bat
scripts\windows\test.bat --lint
scripts\windows\test.bat --web
scripts\windows\test.bat --all
```

## 环境变量与密钥

| 文件 | 用途 |
|---|---|
| `deploy\docker\.env` | Compose 必填密钥；首次由 `.env.example` 生成 |
| `.env`（仓库根） | 主机运行 API/Alembic 时的设置；默认 fake 模式 |
| `apps\web\.env.local` | Next.js 本地配置（`NEXT_PUBLIC_*`、DevAuth） |

这些文件均被 git 忽略。`setup.bat` 只在缺失时创建，不会覆盖已有文件。

`LLM_API_KEY`、`EMBEDDING_API_KEY` 等也可以只通过进程环境变量提供：
pydantic-settings 中环境变量优先于 `.env`。完整 Docker 部署时，Compose 也会用宿主
环境变量进行 `${...}` 插值，因此同样不必把 Key 写进 `.env`。修改 Key 后需要重启 API
（或重建容器）才会生效。使用 DeepSeek V4 系列时，可设置 `LLM_THINKING=disabled` 关闭
默认思考模式（仅在该接口支持 `thinking` 参数时使用）。

`deploy\docker\.env.example` 默认启用 `EAIP_AUTH_DISABLED=1` 以及
`EAIP_FAKE_LLM` / `EAIP_FAKE_EMBEDDINGS` / `EAIP_FAKE_SUPERSET`，使本地全栈部署无需
Keycloak 登录、OpenAI Key 或已初始化的 Superset 即可跑通演示切片。接入真实服务时，
请将这些开关设为 0 并完成相应配置。

批处理读取 `.env` 时按 `KEY=VALUE` 逐行解析。若密钥包含 cmd 特殊字符
（尤其是 `!`、`%`、`^`、`&`），主机模式可能解析异常；此类环境建议通过
Docker 模式执行迁移，或使用不含上述字符的密码。

修改数据库密码时注意：`postgres/init-dbs.sh` 只在 **首次创建数据卷** 时执行；
已有卷上的角色密码不会自动改变。轮换密码后需 `ALTER ROLE` 或清空 `pg_data` 卷。

### 批量生成部署密钥

```bat
rem 仅生成 deploy\docker\.env（默认）
scripts\windows\generate-secrets.bat

rem 查看计划，不写任何文件
scripts\windows\generate-secrets.bat -DryRun

rem 同时同步 s3.json secretKey（Postgres 新卷从 .env 读取，无需改 SQL）
scripts\windows\generate-secrets.bat -SyncConfigs -Yes
```

说明：

- 生成 13 个密码/密钥：PostgreSQL 根密码与各角色密码（含 Temporal）、Valkey、
  S3 secret、Keycloak 管理员、LiteLLM master key、Superset 两个密钥。
- 使用加密安全随机数，字符限定为 `A-Za-z0-9`（`LITELLM_MASTER_KEY` 带 `sk-`
  前缀），避免 URL、`.env` 与 cmd 转义问题。
- 不改 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`、用户名等非生成项。
- 每次写入前会备份到 `backups\secrets-<timestamp>\`。
- 默认只改 `.env`；全新数据卷会通过 `init-dbs.sh` 使用其中的角色密码。
  `-SyncConfigs` 仅同步 `s3.json` 的 `secretKey`（受版本管理的演示文件，勿提交真实密钥）。
- 已存在的 Docker 数据卷不会自动更新凭据。轮换已有栈需要重置卷，或手工执行
  `ALTER ROLE` 并更新 SeaweedFS 凭据。
- 主机开发用的根 `.env` 不会被修改；如使用 `dev-api.bat` 连接轮换后的栈，
  需要同步其中的 URL/密码。

## 真实 Keycloak 验证

当前 Web 前端只有 DevAuth Header 登录，没有 Keycloak OIDC 登录页。因此真实 Keycloak
目前用于 **API 级别验证**；要让浏览器 UI 使用 Keycloak，需要另做 PKCE/OIDC 登录接入。

realm `eaip` 已配置：

- `eaip-web` 客户端包含 `tenant_id` / `workspace_id` mapper 和 `eaip-api` audience mapper
- 用户 `analyst` 具备 `tenant_id`、`workspace_id` 属性及 `analysts` realm role
- `tenant_id` 指向 Operations workspace，可直接访问已 seed 的本地数据

这些配置也已写入 `deploy/docker/keycloak/eaip-realm.json`，新导入的 realm 会带上；
已存在的 realm 不会因修改文件自动重新导入，需要 Admin API 更新或重建 realm（当前运行中的
realm 已应用）。

1. 用关闭 header auth 的方式启动主机 API（环境变量优先于 `.env`）：

```bat
set EAIP_AUTH_DISABLED=0
scripts\windows\dev-api.bat
```

2. 获取 token（demo 用户 `analyst` / `analyst`）：

```bat
curl.exe -s -X POST http://localhost:8080/realms/eaip/protocol/openid-connect/token ^
  -H "Content-Type: application/x-www-form-urlencoded" ^
  -d "grant_type=password" -d "client_id=eaip-web" ^
  -d "username=analyst" -d "password=analyst" -d "scope=openid"
```

3. 用返回的 `access_token` 调用 API：

```bat
curl.exe -H "Authorization: Bearer <access_token>" http://localhost:8000/api/v1/documents
```

JWT 必须满足：

- `iss = http://localhost:8080/realms/eaip`
- `aud` 包含 `eaip-api`
- 存在 `tenant_id` 和 `workspace_id` claim
- `workspace_id` claim 存在时优先于 `X-Workspace-Id` 请求头

注意：

- 容器 API 的 Compose 使用 `KEYCLOAK_ISSUER=http://keycloak:8080/realms/eaip`，而从
  `localhost` 获取的 token `iss` 是 localhost，容器 API 会拒绝；真实 Keycloak 目前适合
  主机 `dev-api`。若要让容器 API 验证，需要统一 Keycloak 的外部主机名/内部解析。
- 真实 Keycloak 与 `EAIP_AUTH_DISABLED=1` 不能同时用于同一个 API 进程：
  auth disabled 时 API 只接受 X-Tenant/X-Workspace 头，不接受 Bearer。
- 示例密码仅用于本地；共享环境必须更换。

## 常见问题

**Docker daemon 未运行**
启动 Docker Desktop，等待状态变为 Running 后重试。

**端口已被占用**
`dev-infra.bat`、`spike.bat`、`deploy.bat` 会在启动前检查端口并明确提示。
本机若安装了 PostgreSQL 服务（常见占用 5432），可停止该服务，或调整
`docker-compose.dev-ports.yml` 与根 `.env` 的地址。

例如 WSL 中的 `redis-server` 常占用 6379。无需停止它，可在
`deploy\docker\.env` 中设置：

```bat
EAIP_DEV_VALKEY_PORT=16379
```

然后把根 `.env` 的 `VALKEY_URL` 改为
`redis://:密码@localhost:16379/0`。`dev-infra.bat` 与 `spike.bat` 都会使用该端口。

**API 启动但请求报数据库错误**
本地 API 默认读取根 `.env` 的 `DATABASE_URL`。确认 `dev-infra.bat`/spike 已启动，
且 5432 上的 PostgreSQL 是 EAIP 初始化过的实例（`eaip_core` 与 `eaip_app` 角色存在）。

**上传报 `documents_workspace_id_fkey`**
数据库缺少 Web DevAuth 使用的 tenant/workspace 记录。执行：

```bat
scripts\windows\seed-dev.bat
```

`dev-infra.bat` 在启动后也会自动尝试 seed。Web 使用的固定 ID 见
`apps/web/src/lib/auth.ts`；如果修改了这些 ID，请同步 `seed-dev.bat`。

**Web 使用非 3000 端口时浏览器请求失败**
API 的 CORS 允许列表目前固定为 `http://localhost:3000`。修改
`apps/api/src/eaip_api/main.py` 后才能使用其他端口。

**Docker 镜像中的 Web 仍访问 localhost**
`NEXT_PUBLIC_*` 是构建期内联变量。为非本机访问重建镜像时，需要传递
`NEXT_PUBLIC_API_URL` / `NEXT_PUBLIC_SUPERSET_URL` 构建参数。

**Superset/Keycloak 首次启动较慢**
首次初始化可能需要数十秒到数分钟，`healthcheck.bat` 会如实报告失败，稍后重试。

如果 Superset 持续不健康，请检查其日志。官方 Superset 镜像通常需要先初始化元数据库
和后台账号，例如：

```bat
docker compose -f deploy\docker\docker-compose.yml --env-file deploy\docker\.env run --rm superset superset db upgrade
docker compose -f deploy\docker\docker-compose.yml --env-file deploy\docker\.env run --rm superset superset fab create-admin --username admin --firstname Admin --lastname User --email admin@eaip.local --password admin
docker compose -f deploy\docker\docker-compose.yml --env-file deploy\docker\.env run --rm superset superset init
scripts\windows\restart.bat superset
```

上述命令仅适用于本地演示；正式环境必须使用强密码并预先配置仪表板与 guest role。

**`docker compose ps` 显示两个项目**
全栈为 `eaip-stack`，spike 为 `eaip-spike`。`stop.bat` 会同时停止两者。

## 安全建议

- 所有示例密码仅用于本机演示，部署到共享环境前必须更换；
- 全栈对外发布 8000/3000/8080/8088/8233（Temporal UI）；开发端口映射
  （含 Temporal gRPC 7233）仅绑定 `127.0.0.1`；
- 不要把 `deploy\docker\.env`、根 `.env`、`backups\` 提交到版本库或上传到公开位置；
- 备份文件包含业务数据与角色信息，应按敏感数据管理；
- 当前脚本未包含 TLS、反向代理、密钥轮换等生产加固，正式上线前需另行设计。

## 维护提示

- 所有 `.bat` 必须保存为 **CRLF 换行、ASCII 内容**。LF 换行会导致 `cmd.exe` 在较大
  脚本中无法解析 `call :label`，表现为 “The system cannot find the batch label specified”。
- 公共函数集中在 `_common.bat`，通过 `call "%EAIP_LIB%" <function> ...` 分发。
  批处理标签是文件级作用域，无法从被 `call` 的文件中直接使用调用方的 `call :label`。
- `_common.bat` 是内部库，不要直接运行；修改后请至少执行各脚本的 `--help` 做冒烟检查。
