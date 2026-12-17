# 扩展指南：添加新动作或新桌宠角色包

本项目采用 **JSON 驱动的角色包架构**，你可以在不修改一行 Python 代码的情况下：
1. 给当前的「泉此方（冬装）」继续补充更多动作；
2. 添加全新的桌宠角色包，并在右键菜单中随时切换。

---

## 一、给泉此方添加更多动作

### 方式 1：零配置热添加（最快）
直接把新的透明底 PNG 序列帧放到：
```text
assets/characters/konata_winter/frames/<新动作名>/
```
例如新建 `frames/dance/dance_01.png` ... `dance_08.png`，然后在桌宠右键菜单点击 **🎀 角色包 → 🔄 重新扫描角色包**，程序会自动发现这个目录，并以默认参数（6 FPS、纳入自主行为）加入动作列表。

### 方式 2：在 `character.json` 中精细配置（推荐）
打开 `assets/characters/konata_winter/character.json`，在 `"actions"` 中新增一项：

```json
"dance": {
  "label": "开心跳舞",
  "frames_dir": "frames/dance",
  "fps": 8,
  "weight": 15,
  "min_duration": 6.0,
  "max_duration": 14.0,
  "autonomous": true,
  "movable": false,
  "facing": "right",
  "dialogues": [
    "啦啦啦～片头曲响起来了！",
    "一起跳应援舞吧！"
  ]
}
```

### 方式 3：使用横向精灵图（Sprite Sheet）
如果你的素材是横向 `1 × N` 的精灵图（如 `4096×512` 的 8 帧长图），也可以直接配置 `sprite_sheet` 和 `frame_count`，程序启动时会自动切片：

```json
"wave": {
  "label": "打招呼",
  "sprite_sheet": "sprite_sheets/wave_sheet_8frames.png",
  "frame_count": 8,
  "fps": 8,
  "weight": 12
}
```

---

## 二、创建全新的角色包

你可以在以下任意位置新建角色文件夹：
- 项目内置目录：`assets/characters/<your_character_id>/`
- 用户自定义目录：`~/.konata_desktop_pet/characters/<your_character_id>/`（可在右键菜单 **🎀 角色包 → 📂 打开自定义角色目录** 一键打开）

目录结构示例：
```text
my_character/
├── character.json
└── frames/
    ├── idle/
    │   ├── idle_01.png
    │   └── ...
    ├── walk/
    │   └── ...
    └── drag/
        └── ...
```

### `character.json` 核心字段说明

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `id` | 唯一角色标识（英文/下划线） | 文件夹名 |
| `name` | 菜单显示的中文/展示名称 | 同 `id` |
| `default_size` | 100% 缩放时的窗口边长（像素） | `220` |
| `baseline_ratio` | 脚底基线在画布高度中的比例（例如 488/512 = `0.953125`），用于贴合任务栏 | `0.953125` |
| `collar_anchor` | 拖拽时衣领/拎起锚点 `[x比例, y比例]` | `[0.5, 0.36]` |
| `default_facing` | 精灵默认朝向（`"right"` 或 `"left"`） | `"right"` |
| `walk_speed` | 散步基础速度（像素/秒） | `68.0` |
| `actions` | 动作字典，至少需要 1 个有效动作 | 必填 |
| `events` | 特殊事件台词（`greet`、`poke_sleep`、`land_high`、`pomodoro_*`、`stretch_reminder`） | 可选 |
