# Aqua Lumbar Lock — Windows XP 经典复古护腰定时锁屏工具

专为 Linux 桌面环境打造的 **Windows XP Luna 经典复古风格** 护腰休息与多屏强制锁屏工具。核心定位是**护腰而非制造紧迫感**——平时静默守护、默认隐藏读秒，到点前温和提醒、缓冲推迟，锁屏时以经典 XP 热带鱼水族馆与立体护腰指南陪伴休息。

---

## 核心特性

### 1. Windows XP Luna 复古视觉与拟物立体 UI
- **XP 复古主控制面板**（[`control_panel.py`](control_panel.py)）：采用 `#ECE9D8` 经典窗口底色、XP Luna 光泽蓝标题栏、凹槽 LCD 状态框与立体 3D 按钮。
- **锁屏右侧拟物立体强化**（[`qml/PrimaryLockContent.qml`](qml/PrimaryLockContent.qml) & [`qml/SecondaryLockContent.qml`](qml/SecondaryLockContent.qml)）：使用高光顶边/左边与深色内阴影形成凹凸立体边框、多段光泽 Luna 标题条、凹槽分段进度条与立体护腰动作卡片。
- **主副屏双屏分工**：
  - **主屏**：优先静音循环播放 [`aquarium.mp4`](aquarium.mp4) 并叠加 [`qml/XpClockPlaque.qml`](qml/XpClockPlaque.qml) 实时电子时钟；若未放置视频或解码异常，自动无缝切换为 [`aquarium_canvas.py`](aquarium_canvas.py) 纯代码绘制的 Windows XP 经典动态水族馆（水底光柱、珊瑚礁、海草、气泡、热带鱼群及中央石碑实时时钟）。
  - **副屏**：复古 `#003399` 深蓝背景搭配左侧同步倒计时窗体与右侧 XP 拟物三步护腰拉伸指南（起身离座、双手叉腰后仰 10 秒、远眺放松眼颈）。

### 2. 护腰“无感不催命”工作流
- **平时默认隐藏倒计时数字**：控制面板与系统托盘默认显示静默守护状态，避免盯着跳动秒针产生焦虑（可通过控制面板复选框或托盘菜单随时开启查看）。
- **自定义久坐与休息时长**：默认 **45 分钟** 专注使用 + **5 分钟** 强制休息，支持分钟/秒级精确调节及快捷预设，配置自动保存至 `~/.config/aqua-lumbar-lock/settings.json`。
- **锁屏前 1 分钟温和预警 + “推迟 5 分钟”**：提前 1 分钟在主屏右下角弹出不抢焦点的半透明 XP 气球提醒（方便及时 `Ctrl+S` 保存工作）；预警气球与强制锁屏面板均提供 **“推迟 5 分钟”** 缓冲按钮。
- **双模式锁屏区分**：
  - **定时强制锁屏模式**：全屏锁定期间需等待倒计时结束、点击“推迟 5 分钟”，或连续快速点击 **20 次** 紧急逃生按钮（停顿超过 1.5 秒自动清零）才可解锁。
  - **立马锁屏模式（点击可退出）**：适合随时手动预览或临时离席，支持点击屏幕任意位置或退出按钮立即返回桌面。
- **重置锁屏倒计时**：支持一键重置当前计时并重新开始。

### 3. 跨 Linux 发行版与桌面环境兼容
由 [`platform_compat.py`](platform_compat.py) 在运行时自动探测环境并匹配最佳策略：
- **KDE Plasma 6 / Sway / Hyprland（Wayland + `layer-shell-qt`）**：主控制面板以标准 `xdg-shell` 桌面窗口运行（可自由拖动与最小化）；锁屏时自动拉起子进程挂载 `wlr-layer-shell` `Overlay` 层级并启用 `KeyboardInteractivityExclusive`，拦截 `Esc`、`Alt+Tab`、`Meta`、`Alt+F4` 等切换操作。
- **X11（XFCE / MATE / Cinnamon / i3）与 GNOME Wayland**：自动使用不依赖 `org.kde.layershell` 的通用全屏置顶模板（`*GenericWindow.qml`），并在 X11 下启用键盘抓取。
- **提示音与无托盘降级**：[`sound_notify.py`](sound_notify.py) 按 `pw-play` -> `paplay` -> `aplay` -> `QApplication.beep()` 依次降级；无系统托盘环境时主控制面板自动接管窗口关闭逻辑。

---

## 项目结构

```text
aqua-lumbar-lock/
├── main.py                              # 程序入口、状态机、CLI 参数与锁屏子进程调度
├── platform_compat.py                   # Wayland/X11/LayerShell 环境探测与资源路径解析
├── settings_store.py                    # 用户配置持久化 (~/.config/aqua-lumbar-lock/settings.json)
├── control_panel.py                     # Windows XP 经典复古控制面板 (QWidget)
├── aquarium_3d.py                       # MA3 提取网格加载器、资产目录与程序化兜底网格 (QQuick3DGeometry)
├── tools/
│   └── extract_ma3_assets.py            # 从本地原版 MA3 安装包/.scr 提取网格与贴图至 assets/extracted/
├── aquarium_canvas.py                   # 纯代码 XP 2D 动态水族馆与石碑实时时钟 (QQuickPaintedItem)
├── video_player.py                      # 基于 QMediaPlayer + QVideoSink 的视频帧渲染器
├── tray_icon.py                         # 系统托盘图标与右键菜单管理
├── sound_notify.py                      # 跨平台休息结束提示音模块 (pw-play/paplay/winsound)
├── single_instance.py                   # 单实例防多开与唤醒后台控制面板
├── qml/                                 # LayerShell 与通用全屏共用 QML 视图
│   ├── PrimaryLockContent.qml           # 主屏共享内容（视频/3D 懒加载插槽/2D 兜底 + 时钟 + 右侧 XP HUD）
│   ├── Aquarium3DView.qml               # Qt Quick 3D 实时水族馆场景（摆尾鱼群、焦散、气泡、光柱）
│   ├── shaders/                         # 鱼体摆尾/水底焦散着色器与预编译跨平台 .qsb 着色器
│   ├── PrimaryLockWindow.qml            # 主屏 LayerShell Overlay 窗口封装
│   ├── PrimaryLockGenericWindow.qml     # 主屏 X11 / Windows / 通用 Wayland 全屏窗口封装
│   ├── SecondaryLockContent.qml         # 副屏共享内容（倒计时窗 + 右侧 XP 拟物拉伸指南）
│   ├── SecondaryLockWindow.qml          # 副屏 LayerShell Overlay 窗口封装
│   ├── SecondaryLockGenericWindow.qml   # 副屏 X11 / Windows / 通用 Wayland 全屏窗口封装
│   ├── WarningBalloonContent.qml        # 锁屏前 1 分钟温和预警与推迟 5 分钟气球内容
│   ├── WarningBalloon.qml               # 预警气球 LayerShell 封装（不抢焦点）
│   ├── WarningBalloonGeneric.qml        # 预警气球 X11 / Windows / 通用 Wayland 封装
│   └── XpClockPlaque.qml                # 视频播放时叠加的复古石框 LCD 实时时钟
├── windows/                             # Windows .exe 入口封装与一键构建脚本
│   ├── AquaLumbarLock.c                 # 无黑框 Win32 GUI 原生 .exe 启动器源码
│   ├── build_launcher_exe.bat           # 编译生成轻量根目录 AquaLumbarLock.exe
│   └── build_exe.bat                    # Windows 一键打包独立 AquaLumbarLock.exe (PyInstaller)
├── aqua-lumbar-lock.sh                  # Linux 通用 POSIX /bin/sh 启动脚本
├── build.bat                            # Windows 根目录一键打包脚本 (PyInstaller --onefile)
├── requirements.txt                     # Python 与主流 Linux 发行版依赖清单
├── aquarium.mp4                         # （可选）自定义循环水族馆背景视频
└── README.md                            # 项目说明文档
```

---

## 依赖安装

完整 Python 与各发行版系统依赖命令见 [`requirements.txt`](requirements.txt)。

以 **Arch Linux / CachyOS** 为例：

```sh
sudo pacman -S --needed pyside6 qt6-multimedia-ffmpeg layer-shell-qt pipewire
```

以 **Ubuntu / Debian / Mint** 为例：

```sh
sudo apt update
sudo apt install -y python3 python3-venv python3-pip ffmpeg libxcb-cursor0 \
    libegl1 libgl1 libxkbcommon-x11-0 pulseaudio-utils
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

---

## 运行与命令行参数

使用通用的 POSIX `/bin/sh` 启动脚本 [`aqua-lumbar-lock.sh`](aqua-lumbar-lock.sh)（会自动优先使用 `.venv/bin/python`，否则回退系统 `python3`）：

```sh
cd /home/lunaticbaka/Tools/aqua-lumbar-lock

# 正常启动（打开 XP 控制面板，默认 45 分钟护腰守护 + 系统托盘）
sh ./aqua-lumbar-lock.sh

# 启动时直接最小化到系统托盘
sh ./aqua-lumbar-lock.sh --minimized

# 立即进入“立马锁屏模式”（点击屏幕任意位置或按钮退出）
sh ./aqua-lumbar-lock.sh --instant-lock

# 快速测试定时工作流（5 秒专注 + 15 秒强制锁屏）
sh ./aqua-lumbar-lock.sh --test

# 立即触发一次定时强制锁屏预览（配合 --test 15 秒后自动解锁）
sh ./aqua-lumbar-lock.sh --lock-now --test
```

### 全部 CLI 参数说明

| 参数 | 说明 |
| --- | --- |
| `--test` | 测试模式：覆盖为 5 秒专注 + 15 秒强制休息 |
| `--lock-now` | 启动后立即进入定时强制锁屏画面 |
| `--instant-lock` | 启动后立即进入“立马锁屏模式”（点击即可退出） |
| `--focus-minutes N` | 临时指定本次专注时长（分钟，支持小数） |
| `--break-minutes N` | 临时指定本次锁屏时长（分钟，支持小数） |
| `--break-seconds N` | 临时指定本次锁屏时长（秒） |
| `--minimized` | 启动时隐藏主控制面板，仅驻留系统托盘 |
| `--no-tray` | 禁用系统托盘图标 |
| `--background-mode` | 背景渲染模式：`auto`（默认，优先视频其次 3D/2D）/ `video` / `3d` / `2d` |
| `--check` | 执行非阻塞初始化与 QML 校验后立即退出 |
| `--lock-worker` | 内部锁屏子进程模式（由主控进程自动调用） |

---

## 自定义背景视频、3D 资产与提示音

- **3D 实时水族馆（原版资产高还原）**：可通过本地原版 Marine Aquarium 3 安装包或 `marineaquarium3.scr` 运行提取脚本，将 34 组原版珊瑚礁网格、海星、20 种热带鱼 3D 网格及 51 张 RGBA 贴图（含 `lightplay.png` 动态焦散贴图）提取到被 `.gitignore` 忽略的 `assets/extracted/` 目录（不会向仓库提交版权二进制资源）：

  ```sh
  python3 tools/extract_ma3_assets.py "/path/to/Serene Screen Marine Aquarium Version 3 Deluxe Screensaver 2009"
  # 立即预览 3D 水族馆模式（点击退出）
  sh ./aqua-lumbar-lock.sh --instant-lock --background-mode 3d
  ```

- **背景视频**：将循环 MP4 视频命名为 `aquarium.mp4` 放置于项目根目录即可自动生效；程序内置禁用 GPU DMABUF 探测的软解帧渲染管线（`video_player.py`），避免混合显卡 Wayland 环境首帧卡死。若删除或更换失败，会自动回退至内置 3D / 2D 水族馆动画。
- **提示音**：可在同级目录放置 `chime.wav`、`chime.ogg`、`chime.oga` 或 `chime.mp3` 替换默认的系统完成提示音。

<details>
<summary>（可选）从 Windows XP 水族馆屏保 <code>marineaquarium3.scr</code> 录制 2560×1600 循环视频</summary>

1. 先打开 `obs`（添加“PipeWire 屏幕捕获”录制主屏），再用独立 Wine 前缀与 XWayland 虚拟桌面运行屏保约 35 秒：

```sh
mkdir -p /tmp/wine-ma3
WINEPREFIX=/tmp/wine-ma3 WINEDLLOVERRIDES="mscoree,mshtml=" \
  env -u WAYLAND_DISPLAY wine explorer /desktop=MA3,2560x1600 /tmp/ma3_cab/marineaquarium3.scr /s
```

2. 使用 `ffmpeg` 裁剪开头黑屏并制作 1.5 秒首尾淡入淡出无缝循环：

```sh
ffmpeg -y -ss 2 -t 31.5 -i ~/Videos/ma3_raw.mkv \
  -filter_complex "[0:v]scale=2560:1600:force_original_aspect_ratio=increase,crop=2560:1600,fps=30,split=2[v1][v2];[v1]trim=start=1.5,setpts=PTS-STARTPTS[main];[v2]trim=0:1.5,setpts=PTS-STARTPTS[head];[main][head]xfade=transition=fade:duration=1.5:offset=28.5,format=yuv420p[out]" \
  -map "[out]" -c:v libx264 -preset medium -crf 21 -an -movflags +faststart \
  /home/lunaticbaka/Tools/aqua-lumbar-lock/aquarium.mp4
```

</details>

---

## Windows 运行与 `.exe` 入口封装

项目已完成 Windows 10/11 兼容适配（配置存放在 `%APPDATA%\aqua-lumbar-lock\settings.json`，提示音走 `winsound`，锁屏使用全屏置顶双屏模板，单实例防多开按用户名隔离）。提供两种 `.exe` 入口封装方式（在 Windows 环境下双击执行一次即可生成 `.exe`）：

1. **方式一：根目录 `build.bat` 打包单文件 `AquaLumbarLock.exe`（推荐）**
   - 在已激活 `.venv`（或已安装 `PySide6` + `pyinstaller`）的 Windows 终端/资源管理器中运行 [`build.bat`](build.bat)（默认 `--onefile`，也可传 `--onedir`）。
   - 脚本默认调用 `python -m PyInstaller --onefile --windowed --add-data "qml;qml" main.py`，输出 `dist\AquaLumbarLock.exe`，并将外部 `aquarium.mp4` 复制到同级目录动态读取（无需每次重打包）。
   - 若尚未创建 `.venv` 或希望自动安装依赖，也可使用 [`windows/build_exe.bat`](windows/build_exe.bat)。
   - 双击 `AquaLumbarLock.exe` 即可直接启动，支持透传 `--minimized`、`--instant-lock`、`--lock-now`、`--test` 等参数（也可放到 `shell:startup` 开机自启）。

2. **方式二：编译 ~20KB 轻量原生 `.exe` 启动器**
   - 若本机已安装 Python + `PySide6` 以及 MinGW `gcc` 或 Visual Studio `cl`，运行 [`windows/build_launcher_exe.bat`](windows/build_launcher_exe.bat) 会将 [`windows/AquaLumbarLock.c`](windows/AquaLumbarLock.c) 编译为根目录 `AquaLumbarLock.exe`。
   - 双击 `AquaLumbarLock.exe` 会无黑框静默查找 `.venv\Scripts\pythonw.exe` 或系统 `pythonw.exe` 拉起 `main.py` 并透传参数。

---

## 开机自启（KDE Plasma / 通用 XDG 桌面）

若希望登录后静默后台守护，可在 `~/.config/autostart/aqua-lumbar-lock.desktop` 创建自启项：

```ini
[Desktop Entry]
Type=Application
Name=Aqua Lumbar Lock
Comment=Windows XP 复古护腰定时锁屏
Exec=/bin/sh /home/lunaticbaka/Tools/aqua-lumbar-lock/aqua-lumbar-lock.sh --minimized
Terminal=false
Categories=Utility;
X-GNOME-Autostart-enabled=true
```
