# Konata Desktop Pet — 泉此方桌宠 🎀

一个基于 **Python + PySide6 (Qt6)** 打造的轻量、可扩展桌面宠物项目，内置《幸运星》**泉此方（冬装 4.5 头身动画平涂风）** 完整 **15 组**透明底序列帧动作（日常休闲、看漫画、抄作业、点赞、摸头互动、屏幕边缘爬墙与偷瞄、1/2/3 并行任务状态可视化）。

## ✨ 动画预览

### 日常与休闲互动（9 组）

| 待机发呆 (`idle`) | 插兜散步 (`walk`) | 拎衣领晃动 (`drag`) |
| :---: | :---: | :---: |
| ![idle](docs/previews/idle_preview.gif) | ![walk](docs/previews/walk_preview.gif) | ![drag](docs/previews/drag_preview.gif) |

| 盘腿玩掌机 (`gaming`) | 吃巧克力螺 (`eat`) | 抱膝打瞌睡 (`sleep`) |
| :---: | :---: | :---: |
| ![gaming](docs/previews/gaming_preview.gif) | ![eat](docs/previews/eat_preview.gif) | ![sleep](docs/previews/sleep_preview.gif) |

| 盘腿看漫画 (`read_manga`) | 托腮抄作业 (`homework`) | 眯眼点赞 (`thumbs_up`) |
| :---: | :---: | :---: |
| ![read_manga](docs/previews/read_manga_preview.gif) | ![homework](docs/previews/homework_preview.gif) | ![thumbs_up](docs/previews/thumbs_up_preview.gif) |

### 摸头与屏幕边缘互动（3 组）

| 摸头反应 (`pet`) | 爬屏幕边缘 (`climb`) | 靠边偷玩 (`edge_peek`) |
| :---: | :---: | :---: |
| ![pet](docs/previews/pet_preview.gif) | ![climb](docs/previews/climb_preview.gif) | ![edge_peek](docs/previews/edge_peek_preview.gif) |

### 并行任务状态联动（3 组，支持 1 / 2 / 3+ 任务）

| 单任务 (`task_1` · Switch) | 双任务 (`task_2` · 电脑+Switch) | 三任务满载 (`task_3` · 三开设备) |
| :---: | :---: | :---: |
| ![task_1](docs/previews/task_1_preview.gif) | ![task_2](docs/previews/task_2_preview.gif) | ![task_3](docs/previews/task_3_preview.gif) |

---

## 🌟 核心特性

- **真透明抗锯齿渲染与自适应画幅**：基于 Qt6 `WA_TranslucentBackground` 与按高度等比平滑缩放，完美兼容 `512×512` 与宽幅 `640×512`（三开设备）帧，完全透明区域自动穿透点击，脚底基线精准贴合 Windows 任务栏。
- **丰富自主行为与情景联动**：泉此方会在桌面上自由切换 **待机、插兜散步、玩掌机、吃巧克力螺、看漫画、托腮抄作业、打瞌睡、点赞鼓励**；开启番茄钟专注时会自动搬出小书桌陪你 **抄作业 (`homework`)**，番茄钟或 Antigravity 任务顺利完成时会自动送上 **眯眼点赞 (`thumbs_up`)**；走到屏幕左右边缘时还会概率触发 **靠边 0 像素无缝偷玩** 或 **抓着屏幕边框上下爬墙**！
- **摸头、拖拽与爬墙物理**：
  - **左键单击**：触发专属 **摸头害羞反应 (`pet`)**（打瞌睡时会被叫醒，任务中则弹出进度吐槽）；
  - **左键拖拽**：平滑吸附至后衣领锚点晃动；拖到屏幕左右边缘松手会自动**抓住边框爬墙**，在空中松手则带惯性抛投、边缘轻弹与重力落回任务栏；
  - **左键双击**：快速轮换趣味动作。
- **🤖 原生接入 Antigravity (AGY) 实时任务进程展示**：
  - 支持通过 Antigravity 官方生命周期钩子（`~/.gemini/config/hooks.json` 中的 `PreInvocation` / `PostToolUse` / `Stop`）自动追踪正在运行的 AGY 并行会话数与当前操作阶段（思考规划、阅读代码、编写修改、运行命令、检索网页、调度子代理、等待回复、工具报错）；
  - 根据实时并行会话数自动切换 **0 空闲 / 1 单任务 (`task_1`) / 2 双任务 (`task_2`) / 3+ 三开满载 (`task_3`)**，并搭配可开关的 **悬浮进度浮标 (HUD)**、托盘多会话详情与大活完成提示；
  - 钩子以独立键 `"konata-pet"` 合并写入，安装前自动备份，**可与 CrossPet 等其他钩子和平共存、互不干扰**。
- **📊 Antigravity 账号额度用量监控（官方 `agy usage --json`）**：
  - 后台异步轮询官方 `agy usage --json`（无黑框、不卡顿、本地缓存秒显示），支持查看 **Gemini / Claude & GPT 等分组的 5 小时额度与每周额度百分比及重置倒计时**；
  - 右键菜单直接预览实时额度、支持打开 **可视化彩色进度条面板**、系统托盘悬停显示摘要，以及 **低额度（默认 <20%）泉此方气泡 + 托盘提醒**。
- **⚡ 通用并行任务接口（0 / 1 / 2 / 3+）**：
  - 右键菜单 **⚡ Antigravity / 并行任务** 支持一键安装/卸载 AGY 钩子、查看实时会话列表及手动切换 `0/1/2/3+`；
  - 同时保留 **本地 HTTP 接口**（默认 `http://127.0.0.1:17823/tasks`）与 **JSON 文件监听**（`~/.konata_desktop_pet/tasks.json`），兼容任意自定义脚本。
- **实用桌面小助手**：
  - 系统托盘与右键菜单：切换/锁定动作、缩放比例（50%–200%）、置顶/隐藏、开关重力与自主行为；
  - **🍅 番茄钟与💧久坐/喝水提醒**：自定义专注与休息时长，到点触发气泡和系统通知；
  - 偏好设置持久化保存至 `~/.konata_desktop_pet/settings.json`。
- **可扩展角色包架构**：JSON 驱动动作、帧率、基线、锚点与台词，支持序列帧目录与横向精灵图自动切片，详见 [扩展指南](docs/ADDING_CHARACTERS.md)。

---

## 🚀 快速开始

### 环境要求
- Python 3.10+
- PySide6 (`>=6.7.0,<6.10.0`)

### 安装与运行

```bash
git clone https://github.com/yunziiii/konata-desktop-pet.git
cd konata-desktop-pet
pip install -r requirements.txt
python run.py
```

命令行选项：

```bash
# 查看已发现的角色包与动作
python run.py --list-characters

# 指定缩放比例启动
python run.py --scale 1.2
```

---

## 🤖 接入 Antigravity (AGY) 实时任务进程展示

参考 Antigravity 官方生命周期 Hooks 机制，本项目内置纯标准库轻量钩子 [agy_hook.py](src/konata_pet/agy_hook.py)（不依赖 PySide6、毫秒级返回 `{}`、不记录对话与代码内容、不挂 `PreToolUse` 权限门禁）。

### 一键安装与卸载

在桌宠右键菜单点击 **⚡ Antigravity / 并行任务 → 🔌 一键接入 Antigravity (安装 Hooks)**，或直接运行命令行：

```powershell
# 一键合并安装到 ~/.gemini/config/hooks.json（自动备份，保留原有 crosspet 等钩子）
python run.py --install-agy-hook

# 查看接入状态与当前活跃会话
python run.py --agy-status

# 直接在终端查看当前 Antigravity 账号额度用量
python run.py --agy-usage

# 随时安全卸载（仅移除 konata-pet 键，不影响其他钩子）
python run.py --uninstall-agy-hook
```

接入后，每当 Antigravity 开始运行会话、调用工具或完成任务时：
- **1 个活跃会话** → 自动切换至 `task_1`（红蓝 Switch）+ 悬浮 HUD 进度浮标（如 `⚡ AGY · desktoppet · 编写修改代码 · 5步`）
- **2 个并行会话** → 自动切换至 `task_2`（电脑桌 + Switch 双开）
- **3 个及以上并行会话** → 自动切换至 `task_3`（三开设备 12 帧宽幅满载）
- **工具报错 / 等待回复 / 大活完成** → 弹出专属吐槽或完成庆祝气泡
- **所有会话结束** → 自动回到日常待机、散步、摸鱼状态

---

## ⚡ 联动其他脚本（HTTP / JSON 文件）

桌宠启动后会自动监听以下两种外部触发方式（均无需额外依赖）：

### 方式 1：本地 HTTP 接口（默认端口 `17823`，仅监听 `127.0.0.1`）

```powershell
# 切换到 2 个并行任务（电脑 + Switch）
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:17823/tasks -ContentType "application/json" -Body '{"active_tasks": 2, "label": "编译与测试中"}'

# 或者用 GET 一行切换为 3 任务满载（三开设备）
curl "http://127.0.0.1:17823/tasks?count=3"

# 任务全部完成，恢复日常自主行为
curl "http://127.0.0.1:17823/tasks?count=0"
```

### 方式 2：写入状态文件 `~/.konata_desktop_pet/tasks.json`

```json
{
  "active_tasks": 3,
  "label": "三线并发执行中"
}
```

桌宠每秒自动检测文件变更并立即切换至对应状态（`0` 空闲 / `1` `task_1` / `2` `task_2` / `≥3` `task_3`）。

---

## 🎮 交互操作一览

| 操作 | 效果 |
| --- | --- |
| **左键单击** | 摸头互动（触发 `pet` 害羞反应；打瞌睡时叫醒；任务中吐槽进度） |
| **左键双击** | 快速切换趣味动作（吃巧克力螺 → 玩掌机 → 散步 → 靠边偷玩 → 待机） |
| **左键拖拽** | 拎起后衣领晃动；贴屏幕左右边缘松手自动**爬墙**，空中松手重力落回任务栏 |
| **右键单击** | 打开功能菜单（切换/锁定动作、并行任务状态、番茄钟、缩放、角色包、偏好设置） |
| **托盘图标左键/双击** | 快速显示 / 隐藏桌宠 |

---

## 📁 项目结构

```text
konata-desktop-pet/
├── assets/
│   └── characters/
│       └── konata_winter/          # 内置泉此方（冬装）角色包
│           ├── character.json      # 15 组动作、帧率、基线、锚点与台词配置
│           └── frames/             # 15 组共 124 张透明底 PNG 序列帧
├── docs/
│   ├── ADDING_CHARACTERS.md        # 扩展新动作 / 新角色包指南
│   └── previews/                   # 15 组动作预览 GIF
├── src/konata_pet/
│   ├── character_pack.py           # 角色包自动发现、自适应缩放与缓存
│   ├── state_machine.py            # 自主行为、摸头、爬墙、靠边偷玩与任务状态机
│   ├── agy_hook.py                 # 轻量级 Antigravity 生命周期钩子脚本（纯标准库）
│   ├── agy_integration.py          # hooks.json 安全合并安装与活跃会话解析
│   ├── agy_usage.py                # 官方 `agy usage --json` 解析、本地缓存与异步轮询
│   ├── usage_dialog.py             # Antigravity 彩色进度条额度用量面板
│   ├── task_monitor.py             # AGY 会话监听、tasks.json 与本地 HTTP 桥
│   ├── task_hud.py                 # 悬浮任务进度浮标 (HUD)
│   ├── physics.py                  # 拖拽抛投速度、重力与边缘反弹
│   ├── pet_window.py               # 无边框透明桌宠主窗口
│   ├── bubble.py                   # 动漫风悬浮台词气泡
│   ├── pomodoro.py                 # 番茄钟与久坐提醒控制器
│   ├── tray_menu.py                # 右键菜单与系统托盘管理
│   ├── settings_dialog.py          # 偏好设置弹窗
│   ├── config.py                   # JSON 配置持久化
│   └── main.py                     # CLI 与程序入口
├── tests/                          # 单元测试
├── run.py                          # 根目录快捷启动脚本
├── requirements.txt
└── pyproject.toml
```

---

## 🧪 运行测试

```bash
python -m unittest discover -s tests -v
```

---

## 📄 许可说明

项目代码采用 [MIT License](LICENSE) 开源。内置角色形象源于《幸运星》同人二创素材，仅供个人学习与非商业娱乐使用。
