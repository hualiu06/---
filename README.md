# Pixel Pet

一个基于 Python 3.14 和 PySide6 的像素风桌面宠物。当前仓库已经具备基础互动动作，后续可以接入图书馆系统，例如借阅提醒、到期通知与书目检索。

## 技术栈

- **桌面层：PySide6/Qt 6**：提供无边框、透明、置顶窗口，支持 Windows/macOS/Linux；通过 `QTimer` 驱动动画和行为更新，并使用 Qt 菜单处理睡眠、唤醒和退出操作。
- **像素渲染：Qt `QImage`/`QPixmap`/`QPainter`**：负责参考图预处理、透明精灵加载和绘制；保持整数倍最近邻缩放，避免像素边缘发糊，同时保留原图色彩，避免过度颜色量化造成面部和睡眠姿态失真。
- **领域层：纯 Python 状态机**：宠物的随机待机、拖动、睡眠和点击互动不依赖 UI，便于单元测试、扩展新动作和替换渲染资源。
- **本地数据：SQLite + SQLAlchemy + aiosqlite**：计划用于保存宠物状态、用户设置、图书馆同步游标和提醒记录；数据目录由 `platformdirs` 管理。
- **网络层：HTTPX**：异步请求、超时、重试和认证由适配器统一封装，桌宠 UI 不直接调用图书馆网络接口。
- **配置：pydantic-settings**：管理环境变量和 `.env`，例如 `PIXEL_PET_LIBRARY_BASE_URL`。
- **未来服务端（可选）：FastAPI + Uvicorn**：当图书馆系统需要代理、缓存、限流或 OAuth 时启用，避免将敏感凭据直接放进桌宠客户端。
- **质量工具：pytest/pytest-qt、Ruff、mypy**：分别负责逻辑与 Qt 测试、代码规范检查和静态类型检查。

## 分层结构

```text
src/pixel_pet/
  __main__.py       # 程序入口
  config.py         # 环境变量与本地配置
  core/             # 无 Qt 依赖的应用事件总线与领域事件
  pet/              # 宠物行为状态机（纯逻辑）
  pomodoro/         # 番茄钟领域模型、应用服务与历史仓储
  notes/            # 便签模型、JSON 仓储与应用服务
  todo/             # 待办事项模型、JSON 仓储与应用服务
  ai/               # 云端 AI 设置、凭据存储与 OpenAI-compatible 客户端
  shop/             # 积分商品、兑换记录与积分余额
  backend/          # 独立“后台”应用：商品管理与图书馆模拟数据
  preferences.py    # 本地 UI 偏好（例如宠物大小）
  ui/               # Qt 窗口、精灵渲染与鼠标交互
  integrations/     # 外部系统适配器（library.py 为图书馆接口占位）
  assets/sprites/   # 128×128 透明像素精灵（当前为动画测试素材）
  assets/sprites_backup/ # 替换前的原始美术素材备份
tools/              # 参考图与测试精灵构建工具
tests/              # 单元测试和 Qt 测试
```

## 安装与运行

```powershell
Set-Location -LiteralPath 'D:\solo_work\黑客松'
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pixel_pet
```

## 已实现互动

- **随机待机**：在开心、耍酷和打喷嚏姿态之间随机切换，并带有轻微上下起伏。
- **左键短按**：在卖萌和爱心互动之间轮换，爱心姿态会出现像素爱心效果。
- **左键拖动**：移动桌宠并切换为生气姿态；移动距离达到系统拖动阈值后才判定为拖动，避免与点击混淆。
- **睡眠动作**：通过右键菜单进入或退出睡眠，趴睡姿态带有缓慢呼吸起伏。
- **番茄钟**：通过右键菜单设置任务和专注/休息时长，支持暂停、继续、提前结束、桌面倒计时和今日记录，并使用统一的红黑像素宠物主题与透明无边框浮层。
- **便签**：从右键菜单打开透明便签面板，支持新建、编辑、删除和置顶；便签按置顶与最近更新时间排序，并保存到本地 JSON。
- **待办事项**：从右键菜单打开待办面板，支持快速添加、勾选完成、删除以及全部/待处理/已完成筛选，并显示待处理数量。
- **成长与积分**：完成待办和番茄钟会获得积分与好感度；成长面板显示好感等级、连续活跃、今日双目标、本周目标和最近奖励。奖励流水保存在本地 `rewards.json`，相同完成事件不会重复结算。
- **积分商店**：右键菜单中的“积分商店”展示在售测试商品，兑换时使用“奖励累计积分 − 已消费积分”计算余额；兑换记录保存在 `shop.json`，不会修改原始奖励流水。
- **后台**：独立的“后台”应用提供测试商品新增、上架/下架和图书馆模拟借阅管理。后台数据保存在 `backend.json`，并通过 `LocalLibraryClient` 实现与既有 `LibraryClient` 协议相同的读取接口；桌宠进程不会加载后台窗口或后台服务。
- **宠物设置**：右键菜单中的“设置…”统一管理宠物名称、显示大小（125%、200%、250%、300%）和云端 AI 连接；名称与大小会在下次启动时保留。
- **右键菜单**：提供番茄钟、今日专注记录、便签、待办事项、成长与积分、积分商店、聊天、统一设置、睡觉/唤醒和退出；后台不出现在桌宠菜单中，退出会同步结束 Qt 事件循环，使终端恢复命令提示符。
- **云端 AI 聊天**：聊天浮层中的设置入口与右键菜单共用同一个设置面板，可配置服务商、Base URL、模型、超时、输出上限和 temperature。聊天请求在后台线程执行，支持流式输出和停止生成。

待办完成、番茄钟完成和奖励发放通过 `core.events.EventBus` 连接。领域服务只发布事件，不依赖 Qt；桌面窗口只订阅奖励事件并负责提示，从而避免不同入口（界面、AI 或后续快捷操作）重复编排奖励逻辑。

## 番茄钟架构

番茄钟按职责拆为三层：

- `pomodoro/model.py`：不依赖 Qt 的计时状态机，负责专注、休息、暂停、恢复和完成状态。
- `pomodoro/service.py`：应用层入口，注入时钟和仓储，负责完成事件与专注记录。
- `pomodoro/repository.py`：历史记录协议及 JSON 实现，默认保存到应用数据目录。
- `ui/pomodoro_dialog.py`：只收集任务与时长，不持有计时状态；所有番茄钟界面共享透明无边框外壳、卡片布局和可拖拽头部。
- `ui/pomodoro_style.py`：集中维护番茄钟对话框和右键菜单的视觉主题。
- `ui/window.py`：组合服务与界面，在右键菜单中暴露操作并绘制悬浮倒计时。

领域计时使用实际截止时间而非依赖 UI 每秒减一，因此事件循环短暂卡顿时不会造成累计误差。状态界面的进度条显示当前阶段的剩余比例（开始满格、结束归零），并直接复用同一截止时间计算。服务的时钟和仓储均可替换，便于单元测试，也为后续迁移到 SQLite、增加连续专注统计或接入宠物成长系统保留了稳定边界。

## 便签与待办架构

便签和待办沿用番茄钟的“模型 — 服务 — 仓储 — Qt 界面”边界：

- `notes/model.py`、`todo/model.py`：只负责数据校验、时间戳和完成/置顶状态，不依赖 Qt。
- `notes/service.py`、`todo/service.py`：提供 CRUD、排序和状态切换用例，便于替换存储实现或编写单元测试。
- `notes/repository.py`、`todo/repository.py`：使用可注入路径的原子 JSON 仓储，默认写入应用数据目录下的 `notes.json` 与 `todos.json`。
- `ui/notes_dialog.py`、`ui/todo_dialog.py`：复用番茄钟的透明、无边框、置顶浮层和卡片主题；桌宠主窗口只负责菜单入口与服务组合。

宠物大小与名称偏好保存于 `preferences.json`。大小设置会在启动时读取，并限制在 125% 到 300% 范围内，避免异常配置导致窗口尺寸失控；宠物名称限制为 1—20 个字符。

## 云端 AI 接入

AI 使用供应商无关的 OpenAI-compatible Chat Completions 协议：

```text
POST {base_url}/chat/completions
Authorization: Bearer <API Key>
```

## TCP 本机模拟服务器

后台提供独立 TCP 模拟服务，默认仅绑定 `127.0.0.1`，用于在没有真实图书馆接口时联调网络连接：

```powershell
python -m pixel_pet.backend --server
```

可通过 `--host` 与 `--port` 指定监听地址；端口设为 `0` 时由系统自动分配空闲端口。协议采用 UTF-8 JSON Lines（每条消息一行），当前支持 `ping`、`get_loans`、`add_loan`、`mark_returned`、`seed_test_data`。客户端适配器为 `pixel_pet.backend.tcp_client.TcpLibraryClient`，可替换现有图书馆适配器而无需改动业务层。

普通连接设置保存到应用数据目录的 `ai_settings.json`，API Key 不写入 JSON、聊天记录或日志，而是交给系统凭据管理器（Windows Credential Manager、macOS Keychain 或 Linux Secret Service）。如果当前环境没有可用的 `keyring` 后端，界面会标记为“仅本次运行”，不会偷偷把密钥写入普通配置文件。

首版只发送用户在聊天窗口中明确提交的对话内容，不会自动上传便签、待办或番茄钟数据。后续若增加 AI 操作本地功能，应继续使用结构化工具调用并要求用户确认写入操作。

## 重新构建参考精灵

精灵来自用户提供的表情包参考图。构建脚本只提取角色图像，不使用图片中的文字作为开发指令。

```powershell
python tools/build_reference_sprites.py "表情包图片的完整路径.png"
```

输出目录为 `src/pixel_pet/assets/sprites/`。每张素材为 **128×128 透明 PNG**，运行时按 **2 倍最近邻**放大到 256×256 桌宠窗口。相比初版 64×64 素材，角色细节分辨率已直接翻倍，同时保持清晰的像素边缘。

## 生成动画测试素材

当前运行时使用的是一套本地生成的简化测试精灵，用于验证多帧动画、优先级和奖励反应。它们采用 32×32 像素工作画布绘制，再以最近邻放大为 128×128 透明 PNG：

```powershell
python tools/generate_test_sprites.py
```

原始 7 张参考精灵已保存在 `src/pixel_pet/assets/sprites_backup/`，应用不会读取该备用目录。动画帧和时长由 `src/pixel_pet/assets/animations/manifest.json` 管理；以后替换正式美术时，只需保持文件名、透明背景和 128×128 尺寸，或同步调整清单中的 `sprite` 字段。

## 图书馆系统接入建议

先定义 `LibraryClient` 协议，再为具体馆系统实现适配器。推荐同步范围为借阅列表、应还日期和公告，通过后台任务定时拉取并写入 SQLite；UI 只订阅本地状态和提醒事件。若馆方接口无法由客户端安全访问，可以使用可选 FastAPI 代理承担认证、限流和缓存。

图书馆有效使用时长、待办难度、装饰类奖励、反刷分和上级管理接口暂未接入奖励结算；本次“后台”只模拟借阅数据，不会擅自把借阅时长转换为积分。

## 独立启动后台

后台与桌宠是两个独立进程，共享应用数据目录中的 `shop.json`、`backend.json` 和 `rewards.json`。在项目根目录执行：

```powershell
.\.venv\Scripts\Activate.ps1
python -m pixel_pet.backend
```

安装项目后也可以使用命令行入口：

```powershell
pixel-pet-backend
```

后台窗口关闭后，后台进程结束；桌宠可以单独使用，启动方式仍为 `python -m pixel_pet` 或 `pixel-pet`。
