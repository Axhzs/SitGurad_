# SitGuard · 本地坐姿与用眼守护

> 只用笔记本摄像头，在本机完成坐姿识别与提醒；**不保存、不上传任何摄像头画面**。

SitGuard 是一个面向学生书桌场景的轻量桌面应用：通过 MediaPipe Pose 提取双耳、双肩等上身关键点，计算耳距、肩宽、耳朵倾斜度等归一化指标，在出现**距离屏幕过近、低头含胸、坐姿歪斜**或**连续学习过久**时，用界面提示和轻量蜂鸣提醒。所有统计只保存在本地 SQLite 中。

## 项目亮点

- **本地优先、隐私优先**：不采集人脸特征、不保存画面、不需要网络服务；只保存关键点指标、提醒类型和时间。
- **个性化基线**：首次使用点击“校准坐姿”，保持自然坐姿约 3 秒即可建立个人基线，适配不同身高、座位和摄像头位置。
- **可解释的三项指标**：耳距占比、耳肩竖直比、耳朵倾斜比，阈值和公式全部公开，可在 `config.json` 中调整。
- **状态机去抖**：异常坐姿持续 2 秒才触发，同类型提醒默认冷却 30 秒，避免疯狂弹提醒。
- **完整学习闭环**：连续学习 45 分钟提醒休息；今日监测时长、提醒次数和最近提醒都可见；提醒记录可导出 CSV。
- **可测试**：几何计算、基线校准、提醒去抖/冷却/休息计时都放在不依赖摄像头的纯 Python 核心模块里，并配有单元测试。

## 功能

| 功能 | 说明 |
| --- | --- |
| 启动动画 | 启动时淡入展示 SitGuard 标识与“本地处理、不保存画面”提示，进度完成后进入主界面 |
| 实时姿态可视化 | 摄像头画面 + 上身关键点与骨架叠加 |
| 距离过近提醒 | 耳距占画面宽度比例超过“校准值 × 1.20” |
| 低头含胸提醒 | 耳到肩的竖直距离 / 肩宽 低于“校准值 × 0.85” |
| 坐姿歪斜提醒 | 双耳高度差 / 肩宽 超过“校准倾斜比 + 0.12” |
| 个人基线校准 | 采集约 3 秒、至少 5 帧有效数据，取中位数 |
| 连续学习提醒 | 默认 45 分钟；离开画面超过 3 分钟视为休息 |
| 提醒冷却 | 默认 30 秒/类型 |
| 本地统计 | 今日监测时长、提醒次数、按类型统计；SQLite 保存 |
| 导出 | 一键导出提醒记录 CSV（UTF-8 BOM，Excel 可直接打开） |
| 硬件联动（可选） | 通过 USB 串口驱动 SitGuard 51 硬件端的 LED/蜂鸣器；板载 K3 可反向暂停/恢复电脑端监控 |

## 技术方案

```mermaid
flowchart LR
    A[笔记本摄像头 640x480] --> B[OpenCV 镜像/缩放]
    B --> C[MediaPipe Pose 关键点]
    C --> D[耳 7/8、肩 11/12]
    D --> E[三指标计算]
    E --> F[与个人基线比较]
    F --> G[去抖 + 冷却状态机]
    G --> H[界面状态/骨架叠加]
    G --> I[轻量蜂鸣]
    G --> J[SQLite 本地统计]
```

### 指标定义

设图像宽度为 `W`，双耳像素点为 `L_ear / R_ear`，双肩像素点为 `L_shoulder / R_shoulder`，肩宽 `S = |L_shoulder - R_shoulder|`：

- **耳距占比**：`|L_ear - R_ear| / W`。离镜头越近，数值越大。
- **耳肩竖直比**：`(y_shoulder_mid - y_ear_mid) / S`。低头/含胸时数值变小。
- **耳朵倾斜比**：`|L_ear.y - R_ear.y| / S`。歪头/歪肩时数值变大。

> 注意：这些指标是**相对变化量**，不是医学意义上的坐姿诊断。请通过“校准坐姿”建立个人基线后再使用。

### 校准与提醒

1. 坐姿自然，双耳和双肩完整入镜；
2. 点击“校准坐姿”，保持约 3 秒；
3. 系统对采集帧取中位数，生成 `baseline` 保存到 `config.json`；
4. 实时帧与基线比较：连续异常超过 `bad_seconds` 才触发；同类型提醒至少间隔 `alert_cooldown` 秒；
5. 连续学习达到 `break_minutes` 时提示休息；离开画面超过 `away_minutes` 会把学习计时归零。

## 快速开始

### 环境要求

- Windows 10/11（已在 Windows 11 + USB 摄像头环境验证）
- **Python 3.10–3.12（推荐 3.12）**
- 摄像头（笔记本内置或 USB 均可）
- 首次运行需要网络下载 MediaPipe Pose 模型（约几 MB，之后缓存；业务数据不上网）

> 不建议使用 Python 3.14：当前使用的 `mediapipe==0.10.21` 不提供 3.14 的 Windows wheel。

### 安装

```powershell
cd sitguard
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

如果 PowerShell 不允许激活脚本：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### 运行

```powershell
python app.py
```

或直接双击 `run.bat`。

### 摄像头自检

```powershell
python app.py --check-camera
```

会打印打开的摄像头分辨率以及检测到完整上身指标（双耳 + 双肩）的帧数。适用于排查“摄像头能打开但检测不到人”的情况。

### 有多个摄像头时

如果画面是黑屏、虚拟摄像头或不是你的笔记本摄像头，查看设备名称并尝试不同索引：

```powershell
python app.py --camera 1
```

也可以把 `config.json` 中的 `camera_index` 改成 1（或 2…）。Windows 上常见的虚拟摄像头（如 OBS Virtual Camera、部分会议/录屏软件）可能占用编号 0。程序也会自动探测可用摄像头，优先避开画面全黑/低对比度的虚拟设备。

### 便携版（Windows，免安装 Python）

如果不想在目标电脑上配置 Python 环境，可以使用打包好的便携版：

- 解压/复制整个 `SitGuard_Portable` 文件夹（约 369 MB，已包含 Python 运行时、依赖和 MediaPipe 模型）；
- 双击 `SitGuard.exe` 即可启动；
- 配置文件和统计数据库会自动创建在 exe 同目录；
- 首次运行如遇到 Windows/安全软件询问摄像头权限，请选择“允许”；
- 重新校准一次坐姿即可使用。

> 便携版由 PyInstaller 生成，具体构建命令见 [`docs/BUILD_PORTABLE.md`](docs/BUILD_PORTABLE.md)。

### 使用步骤

1. 启动后确认摄像头画面中出现自己的**双耳和双肩**；
2. 保持自然坐姿，点击左侧蓝色按钮 **校准坐姿**，坚持约 3 秒；
3. 校准成功后，正常学习即可，右侧会实时显示当前状态；
4. 需要暂停时点击“暂停监控”；休息后可点“重置计时”清零连续学习计时；
5. 点击“导出提醒记录 CSV”可导出所有提醒记录。

### 硬件联动（可选）

仓库中的 Python 端可以与配套的 `sitguard-51`（STC89C52RC 硬件终端）联调：

1. 先给板子烧录 `sitguard-51/hex/SitGuard_51.hex`；
2. 确认板子串口号（例如 `COM4`），写入 `config.json`：

```json
"serial_port": "COM4"
```

3. 关闭占用该串口的 STC-ISP 串口助手；把 `config.json` 的 `serial_port` 留空即可关闭硬件联动；
4. 启动 SitGuard，底部会显示 `硬件：COM4 已连接`；
5. 电脑检测到距离/低头/歪斜/休息提醒后，会自动向板子发送 `AA 55 01 <mask> <xor>`；板载 K3 的暂停/恢复事件会反向控制电脑端监控。

> 硬件联动使用 9600、8N1 的 5 字节帧；PC 端会在位变化时以及约每秒重发一次状态，便于板子重启后自动恢复。`serial_port` 为空时应用完全按原方式工作。

## 配置说明

首次保存配置后会生成 `config.json`（已加入 `.gitignore`，不会提交个人基线）。可从 `config.example.json` 查看完整字段：

```json
{
  "camera_index": 0,
  "sound_enabled": true,
  "pose_model_complexity": 1,
  "serial_port": "",
  "thresholds": {
    "close_factor": 1.2,
    "slouch_factor": 0.85,
    "tilt_offset": 0.12,
    "bad_seconds": 2.0,
    "alert_cooldown": 30.0,
    "break_minutes": 45.0,
    "away_minutes": 3.0,
    "calibration_seconds": 3.0
  },
  "baseline": null
}
```

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `camera_index` | 0 | 摄像头编号；多摄像头时可改为 1/2… |
| `sound_enabled` | true | 是否播放蜂鸣提醒（UI 中也可切换） |
| `pose_model_complexity` | 1 | MediaPipe Pose 模型复杂度：0 更快、1 更准、2 最重 |
| `serial_port` | 空 | 可选硬件串口（如 `COM4`）；留空关闭 SitGuard 51 硬件联动 |
| `close_factor` | 1.2 | 耳距超过基线的多少倍视为过近 |
| `slouch_factor` | 0.85 | 竖直比低于基线的比例时视为低头含胸 |
| `tilt_offset` | 0.12 | 倾斜比超过“基线 + 偏移”时视为歪斜 |
| `bad_seconds` | 2.0 | 异常需持续秒数 |
| `alert_cooldown` | 30.0 | 同类提醒冷却秒数 |
| `break_minutes` | 45.0 | 连续学习提醒间隔（分钟） |
| `away_minutes` | 3.0 | 离开画面多久视为一次休息（分钟） |
| `calibration_seconds` | 3.0 | 校准采集时长 |

> `baseline` 为 `null` 时使用保守默认值，界面会提示“未校准”。建议每个人第一次使用都先校准。

## 项目结构

```text
sitguard/
├─ app.py                 # 入口：启动 UI 或 --check-camera
├─ sitguard/
│  ├─ config.py           # 配置与基线持久化
│  ├─ core.py             # 纯 Python：指标、判定、校准、状态机
│  ├─ vision.py           # MediaPipe Pose 封装 + 骨架绘制
│  ├─ camera.py           # 摄像头打开（多索引/后端回退）
│  ├─ storage.py          # SQLite 会话/提醒统计 + CSV 导出
│  ├─ alarms.py           # 轻量蜂鸣（后台线程）
│  ├─ hardware.py         # 可选 SitGuard 51 串口联动
│  ├─ splash.py           # 启动淡入动画与进度条
│  └─ ui.py               # Tkinter 桌面界面
├─ tests/
│  ├─ test_core.py        # 指标/判定/去抖/休息提醒/校准测试
│  ├─ test_storage.py     # SQLite 统计与导出测试
│  ├─ test_hardware.py    # 串口帧/按键事件测试（假串口）
│  └─ test_config.py      # 配置读写测试
├─ docs/
│  ├─ DEMO.md             # 演示录制指南与分镜
│  └─ BUILD_PORTABLE.md   # PyInstaller 便携版构建说明
├─ config.example.json
├─ requirements.txt
├─ run.bat
├─ LICENSE
└─ README.md
```

## 测试

```powershell
python -m unittest discover -s tests -v
```

核心算法、状态机和串口帧格式不需要摄像头或真实串口，可离线测试（共 16 项测试）。当前测试覆盖：

- 关键点缺失/低可见度时返回空指标；
- 耳距、竖直比、倾斜比计算；
- 距离过近/低头/歪斜三类判定；
- 异常持续时间去抖与冷却；
- 连续学习提醒只触发一次；
- 离开画面后学习计时重置；
- 校准采样与基线生成；
- SQLite 会话统计、提醒记录与 CSV 导出；
- 配置读写与默认值；
- 硬件串口帧编码与按键事件解析。

## 验证记录（本机）

- 环境：Windows 11（10.0.26300）、Python 3.12.14、MediaPipe 0.10.21、OpenCV 4.11.0、USB 摄像头；
- 摄像头自检：`python app.py --check-camera` 在 640×480 下运行 60 帧，约 43 帧检测到完整上身指标（双耳 + 双肩，随坐姿/光线浮动）；
- 性能：640×480 下摄像头采集 + MediaPipe Pose 推理约 29 FPS（基准脚本，20 帧均值）；1280×720 下会降到约 10 FPS，所以默认使用 640×480；
- 测试：`python -m unittest discover -s tests -v` 16 项全部通过；
- UI 冒烟：用假摄像头完成“校准 → 生成基线 → 异常持续 2 秒触发提醒 → 暂停/恢复/重置计时”全流程；
- 本机存在虚拟摄像头占用 0 号，实际使用 `camera_index: 1` 的 USB 摄像头；多摄像头环境请按“常见问题”切换；
- 便携版（PyInstaller onedir，约 369 MB）：从 `D:\` 路径启动验证了启动动画、摄像头打开、姿态识别和主界面；打包运行时配置/数据会保存在 exe 同目录；
- 硬件联动：SitGuard 51 固件已在普中 51 实验板 A2 + STC89C52RC 上通过 9600/HEX 串口验证；源程序和便携版均能在 COM4 上连接到硬件端，界面底部显示“硬件：COM4 已连接”（测试前需释放 STC-ISP 占用的 COM 口）。

演示录制建议见 [`docs/DEMO.md`](docs/DEMO.md)。

## 隐私与数据说明

- 画面只在内存中处理，程序**不会截屏、不会录像、不会把视频帧写成文件**；
- 不调用任何云端 API，不依赖账号登录；
- SQLite 中只有：会话开始/结束时间、监测秒数、提醒次数与提醒文本；
- `config.json` 中保存摄像头编号、阈值与校准基线；
- `data/` 与 `config.json` 已在 `.gitignore` 中排除，不会随代码提交。

## 常见问题

**Q：摄像头打开了，但画面是黑的或不是笔记本摄像头？**
A：机器上可能存在虚拟摄像头（OBS、会议软件等）占用编号 0。运行 `python app.py --camera 1` 或修改 `config.json` 的 `camera_index`；也可以先在系统“相机”应用里确认设备。

**Q：画面正常，但一直显示“未检测到完整上身”？**
A：请保证双耳、双肩都在画面中，光线不要太暗，并正对摄像头。可运行 `python app.py --check-camera` 查看检测帧数。最近校准后坐姿变化很大时，重新校准即可。

**Q：装依赖时报 Python/mediapipe 版本错误？**
A：请使用 Python 3.10–3.12，推荐 3.12；MediaPipe 0.10.21 暂不支持 Python 3.14。

**Q：首次运行卡在下载模型？**
A：首次需要下载 MediaPipe Pose 模型；如网络不稳定，可以在能访问外网时先运行一次，模型会被缓存到 MediaPipe 包目录。

**Q：提醒太敏感/太迟钝？**
A：调整 `config.json` 里的 `bad_seconds`、`close_factor`、`slouch_factor`、`tilt_offset`；或者重新校准。默认参数是通用起点，不是每个人的最佳值。

## 后续可扩展方向

- 眼睑/视线估计（更完整的用眼距离提醒，需要更多隐私与准确率验证）；
- 多用户/多人场景；
- 更丰富的日/周学习报告；
- 可选的系统托盘常驻；
- 跨平台打包（PyInstaller）。

## License

MIT © 2026 SitGuard Contributors
