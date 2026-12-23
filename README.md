# Aqua Lumbar Lock — Windows XP 经典复古护腰定时锁屏工具

专为多屏桌面环境打造的 **Windows XP Luna 经典复古风格** 护腰休息与多屏强制锁屏工具（支持 **Linux** 与 **Windows 10/11**）。核心定位是**护腰而非制造紧迫感**——平时静默守护、默认隐藏读秒，到点前温和提醒、缓冲推迟，锁屏时以经典 3D 屏保（Marine Aquarium 3 / 3D Pipes / 3D Maze / Retro 3D）陪伴休息。

---

## 下载与安装 / Download

[![Latest Release](https://img.shields.io/github/v/release/LunaticBaka9/aqua-lumbar-lock?label=Download%20Latest%20Release&style=for-the-badge)](https://github.com/LunaticBaka9/aqua-lumbar-lock/releases/latest)

👉 **[前往 GitHub Releases 下载最新版本（Windows 便携版 & Linux AppImage）](https://github.com/LunaticBaka9/aqua-lumbar-lock/releases/latest)**

### Windows 便携版（x64）

1. 从 [Latest Release](https://github.com/LunaticBaka9/aqua-lumbar-lock/releases/latest) 下载 `aqua-lumbar-lock-*-windows-x64.zip`。
2. 解压到任意目录（建议纯英文路径），双击运行目录内的 **`AquaLumbarLock.exe`** 即可使用，无需安装 Python。
3. **提示**：
   - 首次运行若弹出 Windows SmartScreen 未知发布者提示，点击 **「更多信息」→「仍要运行」** 即可。
   - 3D 屏保需要支持 Direct3D 11 / OpenGL 的显卡驱动；支持单屏与多屏自动适配。
   - 如需自定义视频背景，可将自己的 `aquarium.mp4` 放到 `AquaLumbarLock.exe` 同级目录（安装包默认不包含大体积视频文件）。

### Linux 便携版（AppImage, x86_64）

1. 从 [Latest Release](https://github.com/LunaticBaka9/aqua-lumbar-lock/releases/latest) 下载 `aqua-lumbar-lock-*-linux-x86_64.AppImage`。
2. 赋予执行权限并直接运行：

```sh
chmod +x aqua-lumbar-lock-*.AppImage
./aqua-lumbar-lock-*.AppImage
```

3. **提示**：
   - 若系统未安装 FUSE2（`libfuse2`）导致无法直接挂载运行，可附加参数免挂载启动：
     ```sh
     ./aqua-lumbar-lock-*.AppImage --appimage-extract-and-run
     ```
   - 如需在 KDE Plasma / Sway / Hyprland 下启用完整 `wlr-layer-shell` 顶层锁屏拦截，请确保系统已安装 `layer-shell-qt`（或直接从源码运行）。

---

## 核心特性

### 1. 五大经典 3D 屏保与双屏专属适配

支持在 XP 设置面板「选择屏保：」下拉框或命令行自由切换：

- **Marine Aquarium 3（实时 3D 水族馆）**：基于 Qt Quick 3D 的原版珊瑚礁、正弦摆尾热带鱼群、水底焦散与 240 颗实例化气泵气泡柱；**双屏采用离轴投影无缝拼接全景**。
- **3D Pipes（经典三维管道）**：纯黑背景 + 高光 Blinn-Phong 塑料/烤漆金属质感，高密度多管并发（约 40～55 秒织满后淡出重来），内置原版 **犹他茶壶** 与 **Evil Neuro 黑红金属管道 / 鱼叉 / 像素小人 / 梗图闪字** 彩蛋；**双屏采用离轴投影无缝铺满宽幅视野**。
- **3D Maze（经典三维迷宫）**：**多屏独立迷宫竞速模式**——每块屏幕拥有独立随机地形、寻路 AI、楼层与主题隔离（互不串色、各自独立过关淡出）；内置 **Win95 经典红砖（默认第 1 层）**、苔藓石砖、复古大理石、工业金属板与 **暗红地狱堡垒（Nether Fortress）** 5 套按主题独立调校的光影/雾效/抖动方案，含原版 180° 天花板翻转多面体、走廊巡游 Vedal 小绿龟与复古做旧墙面海报。
- **Retro 3D（经典立体 Logo）**：将本地透明 PNG（`Neuro-sama` 与 `Evil Neuro`）实时构建为带 45° 倒角与高光铬金属侧壁的真 3D 挤出立体模型，严格居中绕 Y 轴匀速 360° 旋转（支持 `Spin` / `See-Saw` / `Wobble` / `Tumble`）；**双屏独立居中渲染并自动姐妹配对**。
- **随机选择屏保（Random）**：采用**洗牌袋（Shuffle Bag）**算法防止连续重复，并默认每 **15 分钟（900 秒）** 触发双屏同步黑屏淡出/淡入平滑轮换（可通过 `--random-interval <秒>` 自定义，设为 `0` 仅启动随机一次）。
- **静态水底背景（低功耗模式）** & 可选外部 `aquarium.mp4` 静音循环视频。

### 2. Windows XP Luna 复古视觉与纯净沉浸交互

- **XP 复古主控制面板**（[`control_panel.py`](control_panel.py)）：采用 `#ECE9D8` 经典窗口底色、XP Luna 光泽蓝标题栏、凹槽 LCD 状态框与立体 3D 按钮。
- **默认沉浸式纯净屏保画面**：
  - 锁屏启动后，右上角 XP 悬浮控制窗**默认隐藏**（按 `H` / `Tab` 可随时唤出或收起）；
  - 底部经典石框电子时钟（[`qml/XpClockPlaque.qml`](qml/XpClockPlaque.qml)）与左下角操作 Tips **仅在鼠标移动时浮现**，鼠标静止 **30 秒** 后自动平滑淡出退场，保证屏保画面纯净无遮挡。
- **副屏纯净屏保开关**：默认勾选 **「所有屏幕均显示屏保背景（副屏仅显示纯净屏保，关闭则显示护腰指南）」**（配置项 `multi_monitor_aquarium`，命令行参数 `--multi-monitor-aquarium` / `--no-multi-monitor-aquarium`）。

### 3. 护腰“无感不催命”工作流

- **平时默认隐藏倒计时数字**：控制面板与系统托盘默认显示静默守护状态，避免盯着跳动秒针产生焦虑（可通过控制面板复选框或托盘菜单随时开启查看）。
- **自定义久坐与休息时长**：默认 **45 分钟** 专注使用 + **5 分钟** 强制休息，支持分钟/秒级精确调节及快捷预设，配置自动保存至 `~/.config/aqua-lumbar-lock/settings.json`（Windows 为 `%APPDATA%\aqua-lumbar-lock\settings.json`）。
- **锁屏前 1 分钟温和预警 + “推迟 5 分钟”**：提前 1 分钟在主屏右下角弹出不抢焦点的半透明 XP 气球提醒（方便及时 `Ctrl+S` 保存工作）；预警气球与强制锁屏面板均提供 **“推迟 5 分钟”** 缓冲按钮。
- **双模式锁屏区分**：
  - **定时强制锁屏模式**：全屏锁定期间需等待倒计时结束、点击“推迟 5 分钟”，或连续快速点击 **20 次** 紧急逃生按钮（停顿超过 1.5 秒自动清零）才可解锁。
  - **立马锁屏模式（点击可退出）**：适合随时手动预览或临时离席，支持点击屏幕任意位置或退出按钮立即返回桌面。
- **重置锁屏倒计时**：支持一键重置当前计时并重新开始。

### 4. 屏保快捷键速查

在屏保窗口聚焦时可使用以下快捷键（不影响正常解锁交互）：

| 快捷键 | 适用模式 | 功能说明 |
| :--- | :--- | :--- |
| `H` / `Tab` | 全部模式 | 显示 / 隐藏主屏右上角 XP 控制浮窗 |
| `F7` | 随机屏保（Random） | 立即触发双屏同步黑屏转场，切换至洗牌袋下一个不同屏保并重置 15 分钟计时 |
| `F8` | 3D Maze / Retro 3D | 实时循环切换复古低分辨率 `Nearest` 像素硬放大档位（如 `÷4` / `÷2` / `÷8` / `÷1` 或原生 / VGA） |
| `F9` | 3D Pipes / 3D Maze / Retro 3D | **3D Pipes**：立即刷出 Evil 黑红管道 + 挂件 + 梗图闪字；**3D Maze**：各屏前方触发小绿龟/海报或翻转彩蛋；**Retro 3D**：双屏互换 Neuro / Evil Logo（单屏切换） |
| `F10` | 3D Pipes / 3D Maze / Retro 3D | **3D Pipes**：立即刷出高光犹他茶壶；**3D Maze**：全屏切换下一层并轮换材质主题；**Retro 3D**：循环切换旋转姿态（`Spin` → `See-Saw` → `Wobble` → `Tumble`） |
| `Shift + F10` | 3D Maze | 仅将副屏推进至下一层并轮换主题（直观验证双屏独立光影与主题隔离） |

### 5. 自定义动态背景

将 `aquarium.mp4` 文件放入程序根目录（或替换现有文件），即可启用自定义动态视频背景：
- 兼容常见视频格式并自动静音无缝循环（未挂载 `QAudioOutput`）。
- 编码建议：标准 H.264 (`yuv420p`) + `+faststart` 的 `.mp4`（Linux 下为避开 Wayland 混合显卡 DMABUF 卡帧默认走 FFmpeg 软解）。

### 6. 跨平台与多桌面环境兼容

由 [`platform_compat.py`](platform_compat.py) 在运行时自动探测环境并匹配最佳策略：

- **KDE Plasma 6 / Sway / Hyprland（Wayland + `layer-shell-qt`）**：主控制面板以标准 `xdg-shell` 桌面窗口运行；锁屏时自动拉起子进程挂载 `wlr-layer-shell` `Overlay` 层级并启用 `KeyboardInteractivityExclusive`，拦截 `Esc`、`Alt+Tab`、`Meta`、`Alt+F4` 等切换操作。
- **KDE Plasma 6 锁屏双向联动（D-Bus）**：[`kde_lock_bridge.py`](kde_lock_bridge.py) 监听 `org.freedesktop.ScreenSaver`（兼容 `org.kde.screensaver`）的 `ActiveChanged` 信号与初始 `GetActive` 状态——系统锁屏激活时自动暂停护腰倒计时并隐藏预警气球，解锁后自动恢复；锁屏激活期间自动 `Inhibit` 抑制系统锁屏，退出时及时 `UnInhibit` 释放；Windows / 非 D-Bus 环境优雅降级为 no-op。
- **Windows 10/11、X11（XFCE / MATE / Cinnamon / i3）与 GNOME Wayland**：自动使用不依赖 `org.kde.layershell` 的通用全屏置顶模板（`*GenericWindow.qml`），并在 X11 下启用键盘抓取。
- **提示音与无托盘降级**：[`sound_notify.py`](sound_notify.py) 在 Linux 按 `pw-play` → `paplay` → `aplay` → `QApplication.beep()` 降级，Windows 使用 `winsound`。

---

## 项目结构

```text
aqua-lumbar-lock/
├── main.py                              # 程序入口、状态机、CLI 参数、随机洗牌轮换与锁屏调度
├── platform_compat.py                   # Wayland/X11/Windows 环境探测、打包资源与缓存路径解析
├── kde_lock_bridge.py                   # KDE Plasma 6 / ScreenSaver D-Bus 双向联动
├── settings_store.py                    # 用户配置持久化
├── control_panel.py                     # Windows XP 经典复古控制面板 (QWidget)
├── aquarium_3d.py                       # Marine Aquarium 3 网格加载器与 240 气泡柱 (QQuick3DGeometry)
├── maze_3d.py                           # 3D Maze 多屏独立迷宫生成、5 套复古主题光影与彩蛋控制器
├── pipes_3d.py                          # 3D Pipes 三维网格生长、犹他茶壶与 Evil 黑红彩蛋几何体
├── retro_3d.py                          # Retro 3D PNG 多连通域真 3D 挤出倒角网格构建与本地缓存
├── easter_egg_assets.py                 # Evil Neuro / Vedal 彩蛋素材加载与兜底管理
├── video_player.py                      # 基于 QMediaPlayer + QVideoSink 的视频帧渲染器
├── tray_icon.py                         # 系统托盘图标与右键菜单管理
├── sound_notify.py                      # 跨平台休息结束提示音模块 (pw-play/paplay/winsound)
├── single_instance.py                   # 单实例防多开与唤醒后台控制面板
├── assets/                              # 3D 水族箱资产、彩蛋贴图、Neuro/Evil Logo 与应用图标
├── qml/                                 # LayerShell 与通用全屏共用 QML 视图与 .qsb 跨平台着色器
│   ├── PrimaryLockContent.qml           # 主屏视图（5 种屏保 + 鼠标唤起时钟/Tips + 隐藏式 XP HUD）
│   ├── SecondaryLockContent.qml         # 副屏视图（纯净双屏屏保 / 可选护腰指南）
│   ├── Aquarium3DView.qml               # Marine Aquarium 3 实时 3D 水族馆场景
│   ├── Maze3DView.qml                   # 3D Maze 独立实例低分像素管线与着色器场景
│   ├── Pipes3DView.qml                  # 3D Pipes 高光塑料/金属与彩蛋场景
│   ├── Retro3DView.qml                  # Retro 3D 居中旋转双屏独立立体 Logo 场景
│   ├── shaders/                         # 预编译跨平台 .qsb 着色器（含 GLSL/SPIR-V/HLSL/MSL）
│   └── ...                              # LayerShell / Generic 窗口封装、预警气球与时钟组件
├── tools/                               # 离线资产提取与辅助脚本
├── windows/                             # Windows .exe 启动器源码与构建脚本
├── aqua-lumbar-lock.sh                  # Linux 通用 POSIX /bin/sh 启动脚本
├── build.bat                            # Windows PyInstaller 便携版打包脚本 (--onedir)
├── requirements.txt                     # Python 与主流 Linux 发行版依赖清单
└── README.md                            # 项目说明文档
```

---

## 从源码运行与命令行参数

完整 Python 与各发行版系统依赖命令见 [`requirements.txt`](requirements.txt)。

以 **Arch Linux / CachyOS** 为例：

```sh
sudo pacman -S --needed pyside6 qt6-multimedia-ffmpeg layer-shell-qt pipewire python-pillow python-numpy
```

以 **Ubuntu / Debian / Mint** 为例：

```sh
sudo apt update
sudo apt install -y python3 python3-venv python3-pip ffmpeg libxcb-cursor0 \
    libegl1 libgl1 libxkbcommon-x11-0 pulseaudio-utils
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

使用通用的 POSIX `/bin/sh` 启动脚本 [`aqua-lumbar-lock.sh`](aqua-lumbar-lock.sh)（会自动优先使用 `.venv/bin/python`，否则回退系统 `python3`）：

```sh
# 正常启动（打开 XP 控制面板，默认 45 分钟护腰守护 + 系统托盘）
sh ./aqua-lumbar-lock.sh

# 启动时直接最小化到系统托盘
sh ./aqua-lumbar-lock.sh --minimized

# 立即进入“立马锁屏模式”（点击屏幕任意位置退出），并指定屏保
sh ./aqua-lumbar-lock.sh --instant-lock --screensaver random
sh ./aqua-lumbar-lock.sh --instant-lock --screensaver pipes
sh ./aqua-lumbar-lock.sh --instant-lock --screensaver maze
sh ./aqua-lumbar-lock.sh --instant-lock --screensaver retro3d
sh ./aqua-lumbar-lock.sh --instant-lock --screensaver aquarium

# 随机屏保模式自定义自动轮换周期（单位：秒，默认 900 秒即 15 分钟；设为 0 则不定时轮换）
sh ./aqua-lumbar-lock.sh --instant-lock --screensaver random --random-interval 300

# 快速测试定时工作流（5 秒专注 + 15 秒强制锁屏）
sh ./aqua-lumbar-lock.sh --test
```

## Windows 从源码打包

项目已完成 Windows 10/11 兼容适配（配置存放在 `%APPDATA%\aqua-lumbar-lock\settings.json`，网格缓存存放在 `%LOCALAPPDATA%\aqua-lumbar-lock\`，提示音走 `winsound`，锁屏使用全屏置顶双屏模板，单实例防多开按用户名隔离）：

1. **方式一：根目录 `build.bat` 打包便携目录版 `dist\AquaLumbarLock\`（推荐）**
   - 在已安装 `PySide6`、`Pillow`、`numpy`、`pyinstaller` 的 Windows 终端中运行 [`build.bat`](build.bat)（默认 `--onedir --windowed`，显式打包 `qml/`、`assets/` 与 QtQuick3D 插件；亦可传 `--onefile`）。
   - 双击 `dist\AquaLumbarLock\AquaLumbarLock.exe` 即可启动，支持透传 `--minimized`、`--instant-lock`、`--screensaver`、`--random-interval`、`--test` 等参数。
2. **方式二：编译 ~20KB 轻量原生 `.exe` 启动器**
   - 若本机已安装 Python 依赖以及 MinGW `gcc` 或 Visual Studio `cl`，运行 [`windows/build_launcher_exe.bat`](windows/build_launcher_exe.bat) 会将 [`windows/AquaLumbarLock.c`](windows/AquaLumbarLock.c) 编译为根目录 `AquaLumbarLock.exe`。

---

## 开机自启（KDE Plasma / 通用 XDG 桌面）

若希望登录后静默后台守护，可在 `~/.config/autostart/aqua-lumbar-lock.desktop` 创建自启项（使用 AppImage 时可将 `Exec` 改为 AppImage 绝对路径 + `--minimized`）：

```ini
[Desktop Entry]
Type=Application
Name=Aqua Lumbar Lock
Comment=Windows XP 复古护腰定时锁屏
Exec=/path/to/aqua-lumbar-lock/aqua-lumbar-lock.sh --minimized
Terminal=false
Categories=Utility;
X-GNOME-Autostart-enabled=true
```
