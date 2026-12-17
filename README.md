# Konata Desktop Pet — 泉此方桌宠 🎀

一个基于 **Python + PySide6 (Qt6)** 打造的轻量、可扩展桌面宠物项目，默认内置《幸运星》**泉此方（冬装 4.5 头身动画平涂风）** 6 组完整透明底序列帧动作。

## ✨ 动画预览

| 待机发呆 (`idle`) | 插兜散步 (`walk`) | 拎衣领晃动 (`drag`) |
| :---: | :---: | :---: |
| ![idle](docs/previews/idle_preview.gif) | ![walk](docs/previews/walk_preview.gif) | ![drag](docs/previews/drag_preview.gif) |

| 盘腿玩掌机 (`gaming`) | 吃巧克力螺 (`eat`) | 抱膝打瞌睡 (`sleep`) |
| :---: | :---: | :---: |
| ![gaming](docs/previews/gaming_preview.gif) | ![eat](docs/previews/eat_preview.gif) | ![sleep](docs/previews/sleep_preview.gif) |

---

## 🌟 核心特性

- **真透明抗锯齿渲染**：基于 Qt6 `WA_TranslucentBackground` 与高 DPI 平滑缩放，完全透明区域自动穿透点击，脚底基线（`488/512`）精准贴合 Windows 任务栏。
- **自然自主行为状态机**：泉此方会在任务栏上自由切换 **待机、插兜散步（自动镜像转向）、盘腿玩掌机、吃巧克力螺面包、抱膝打瞌睡**，并随机弹出符合人设的台词气泡。
- **拎衣领拖拽与物理效果**：
  - 鼠标左键拖动时平滑吸附至衣领锚点并播放拎起晃动动画；
  - 松手后支持抛物线惯性、屏幕边缘轻弹与重力自然落回任务栏（高处落下还会吐槽！）；
  - 也可在菜单关闭重力，把她稳稳放在任意窗口上方。
- **点击交互**：
  - **单击**：戳一戳泉此方，根据当前状态（打瞌睡被吵醒、玩掌机手滑、吃零食护食等）触发专属台词；
  - **双击**：快速轮换趣味动作（吃巧克力螺 / 玩掌机 / 散步 / 待机）。
- **实用桌面小助手**：
  - 完整系统托盘与右键菜单：随时手动切换/锁定动作、调节缩放比例（50%–200%）、置顶/隐藏、回到任务栏；
  - **🍅 番茄钟与💧久坐/喝水提醒**：自定义专注与休息时长，到点时泉此方会弹出气泡与系统通知提醒你休息；
  - 偏好设置持久化保存至 `~/.konata_desktop_pet/settings.json`。
- **可扩展角色包架构**：JSON 驱动动作、帧率、锚点与台词，支持序列帧目录与横向精灵图自动切片，新增动作文件夹即可热加载。详见 [扩展指南](docs/ADDING_CHARACTERS.md)。

---

## 🚀 快速开始

### 环境要求
- Python 3.10+
- PySide6 >= 6.7.0

### 安装与运行

```bash
git clone https://github.com/yunziiii/konata-desktop-pet.git
cd konata-desktop-pet
pip install -r requirements.txt
python run.py
```

也可以以模块方式或命令行参数启动：

```bash
# 查看已发现的角色包
python run.py --list-characters

# 指定缩放比例启动
python run.py --scale 1.2
```

---

## 🎮 交互操作一览

| 操作 | 效果 |
| --- | --- |
| **左键单击** | 戳一戳泉此方，触发状态专属台词气泡（打瞌睡时会被叫醒） |
| **左键双击** | 快速切换趣味动作（吃巧克力螺 → 玩掌机 → 散步 → 待机） |
| **左键拖拽** | 拎起后衣领晃动，松手后受重力落回任务栏 |
| **右键单击** | 打开功能菜单（切换/锁定动作、番茄钟、缩放、角色包、偏好设置等） |
| **托盘图标左键/双击** | 快速显示 / 隐藏桌宠 |

---

## 📁 项目结构

```text
konata-desktop-pet/
├── assets/
│   └── characters/
│       └── konata_winter/          # 内置泉此方（冬装）角色包
│           ├── character.json      # 动作、帧率、锚点与台词配置
│           └── frames/             # 6 组 × 8 帧透明底 PNG
├── docs/
│   ├── ADDING_CHARACTERS.md        # 扩展新动作 / 新角色包指南
│   └── previews/                   # 动作预览 GIF
├── src/konata_pet/
│   ├── character_pack.py           # 角色包自动发现、精灵图切片与缓存
│   ├── state_machine.py            # 自主行为有限状态机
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
