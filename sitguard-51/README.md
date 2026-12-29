# SitGuard 51 · 硬件提醒终端（STC89C52RC / C51）

SitGuard 是一个本地坐姿与用眼提醒项目。SitGuard 51 是它的**嵌入式硬件端**：电脑上的 SitGuard 通过 USB 串口发送提醒码，STC89C52RC 接收后驱动 LED 和蜂鸣器，也可用板载按键暂停/恢复提醒。

本仓库不包含摄像头识别；视觉识别仍在电脑上的 Python 版 SitGuard 中完成。硬件端只接收“距离过近 / 低头含胸 / 坐姿歪斜 / 休息提醒”的状态位，不保存任何图像。

```text
PC: SitGuard (Python/OpenCV/MediaPipe)
        │  USB-UART: AA 55 CMD DATA XOR
        ▼
STC89C52RC (this repo)
        ├─ LED D1–D4
        ├─ passive buzzer (P2.5)
        └─ K3 pause/resume key (P3.2)
```

## 硬件

- 普中 51 实验板 A2（PRE-CHIN / 普中科技）
- MCU：**STC89C52RC**，DIP40，11.0592 MHz 晶振
- 板载 USB 转 TTL/CH340 串口
- 板上 8 个 LED（D1–D8）、无源蜂鸣器、K3 独立按键

本固件只需要 4 个 LED、1 个蜂鸣器和 1 个按键，不需要数码管、矩阵键盘或 LCD。

## 引脚分配

| 功能 | 板载器件 | 端口 | 说明 |
|---|---|---|---|
| 距离提醒 | D1 | P2.0 | 低电平点亮 |
| 低头/含胸提醒 | D2 | P2.1 | 低电平点亮 |
| 歪斜提醒 | D3 | P2.2 | 同时是数码管位选之一；本工程不驱动数码管 |
| 休息提醒 | D4 | P2.3 | 同时是数码管位选之一 |
| 蜂鸣器 | 蜂鸣器模块 | P2.5 | 无源蜂鸣器，代码产生约 1 kHz 方波；与 D6/LCD WR 共用 |
| 暂停/恢复 | K3 | P3.2 | 低电平有效；不要用 K1/K2（P3.0/P3.1 是串口） |
| 串口 TX/RX | USB 转 TTL | P3.1/P3.0 | 9600、8N1，与下载口共用 |

> 说明：本工程的 LED 使用 D1–D4（P2.0–P2.3），其中 P2.2/P2.3 同时参与数码管位选。程序在 `board_init()` 中把 `P0` 置 0 以消隐数码管段码，因此不会看到明显显示；如果板型不同，按原理图修改 `firmware/board.c` 即可。蜂鸣器发声时 D6 可能同步闪动，正常现象。LCD 不使用。

## 串口协议

帧格式固定 5 字节：

```text
AA 55 CMD DATA XOR
```

- `AA 55`：帧头/同步
- `CMD`：命令
- `DATA`：数据
- `XOR`：`AA ^ 55 ^ CMD ^ DATA`

### PC → MCU

| CMD | 名称 | DATA | 说明 |
|---|---|---|---|
| 0x01 | SET_ALERT | 低 4 位状态掩码 | bit0=距离，bit1=低头，bit2=歪斜，bit3=休息 |
| 0x02 | SET_PAUSED | 0/1 | 暂停/恢复提醒（可由 PC 发送） |

### MCU → PC

| CMD | 名称 | DATA | 说明 |
|---|---|---|---|
| 0x10 | BUTTON_EVENT | 0/1 | 板载 K3 被按下后的暂停状态（1=暂停） |
| 0x11 | HELLO | 1 | 上电自检完成后发送，表示固件已启动 |

### 示例帧

| 用途 | 帧（十六进制） |
|---|---|
| 距离提醒 | `AA 55 01 01 FF` |
| 低头提醒 | `AA 55 01 02 FC` |
| 距离+低头 | `AA 55 01 03 FD` |
| 全部提醒 | `AA 55 01 0F F1` |
| 清除提醒 | `AA 55 01 00 FE` |
| 暂停 | `AA 55 02 01 FC` |
| MCU 按键事件（暂停） | `AA 55 10 01 EE` |

### 行为

- 上电后先做自检：4 个 LED 全亮约 1 秒、蜂鸣器短响，然后发送 HELLO。
- `SET_ALERT` 更新当前提醒状态；**只在新增提醒位时响一次**，PC 重复发送相同状态不会重复响。
- 休息位（0x08）使用较长的提示音。
- 按键 K3 切换暂停/恢复：暂停时 LED 熄灭、蜂鸣器静音，并向 PC 发送 `BUTTON_EVENT`。
- PC 也可通过 `SET_PAUSED` 设置暂停/恢复。
- 运行时未使用动态内存；UART 接收使用 32 字节环形缓冲区。

## 编译

工程文件：`SitGuard_51.uvproj`（Keil uVision C51）。

1. 用 Keil uVision 打开 `SitGuard_51.uvproj`；
2. 目标器件为 `AT89C52`（STC89C52RC 兼容的标准 8051），时钟 11.0592 MHz；
3. 编译，HEX 输出到 `Objects/SitGuard_51.hex`；
4. 仓库中的 `hex/SitGuard_51.hex` 是本次构建的副本，可直接烧录。

已在本机用 Keil C51 编译验证：

```text
Program Size: data=63.0 xdata=0 code=909
0 Error(s), 0 Warning(s)
```

硬件验证：已在 **普中 51-实验板 A2 + STC89C52RC** 上通过串口测试。使用 STC-ISP 串口助手时需设置为 **9600、8N1、HEX 模式**（下载用的 115200 与串口助手的波特率是两套设置）；发送示例帧后 LED 和蜂鸣器响应正常。

> 如果你的 Keil 器件列表里有 STC89C52RC，也可以直接选择它；本工程只使用标准 8051 的 `reg52.h`、Timer0/Timer1、UART 和普通 I/O，不依赖 STC15 扩展 SFR。

## 烧录

使用 STC-ISP / AiCube-ISP：

- MCU 型号：`STC89C52RC`
- 晶振：`11.0592 MHz`
- 波特率：`9600`
- 打开 `hex/SitGuard_51.hex`
- 选择板载 USB 串口对应的 COM 口
- 按 STC 下载流程给板子重新上电（冷启动）

烧录前关闭占用该 COM 口的串口助手；烧录成功后，再用同一 COM 口进行串口收发。

## 测试

### 1. 上电自检

给板子上电后应看到 D1–D4 同时亮约 1 秒，蜂鸣器短响一次，然后恢复熄灭。如果 LED 不亮，先确认 LED 极性和接线；如果蜂鸣器不响，检查板上的蜂鸣器使能跳线/是否是无源蜂鸣器。

### 2. 发送提醒

最简单是用 STC-ISP 自带的串口助手，9600、8N1，**发送区选择 HEX 模式**，发送：

```text
AA 55 01 05 FB
```

应看到 D1（距离）和 D3（歪斜）点亮，并短响一声。再发送 `AA 55 01 00 FE` 可清除。

> 注意：STC-ISP 左侧“下载/编程”的最高波特率（常见 115200）和右侧“串口助手”的波特率是两套设置。串口助手必须单独改为 **9600**，并把发送模式从“文本模式”改成 **HEX 模式**；否则发出去的是普通字符串，不是固件要的二进制帧。

也可以用 Python 脚本：

```powershell
python -m pip install -r tools/requirements.txt
python tools/sitguard_serial_test.py --port COM5 --demo
```

`--demo` 会依次发送距离、低头、歪斜、休息和清除，方便观察 LED/蜂鸣器。按 K3 时脚本会打印按键事件（需要加 `--listen`）。

### 3. 接线与串口确认

- 使用能传数据的 USB 线；只充电的 USB 线不能通信。
- 下载和通信通常共用 P3.0/P3.1，下载完成后关闭 STC-ISP 再打开串口助手。
- 如果串口不识别，检查 CH340 驱动、COM 口和板子电源开关。

### 4. 主机侧协议测试

不接开发板也可以先验证帧格式和事件解析：

```powershell
python -m unittest discover -s tests -v
```

## 目录结构

```text
sitguard-51/
├─ firmware/
│  ├─ config.h       # 引脚无关的常量、协议命令/状态位
│  ├─ board.c/.h     # LED、蜂鸣器、按键、Timer0
│  ├─ uart.c/.h      # UART 中断、环形缓冲、发送
│  └─ main.c         # 协议解析、告警状态机、自检
├─ SitGuard_51.uvproj
├─ hex/SitGuard_51.hex
├─ tools/sitguard_serial_test.py
├─ README.md
└─ LICENSE
```

## 与 SitGuard Python 版的关系

当前仓库是硬件端固件和测试工具。下一步可以在 SitGuard Python 端的提醒回调里加入串口发送（电脑 → 单片机），并在后台监听 `BUTTON_EVENT`（单片机 → 电脑）；协议已经为这个方向预留。

## 许可

MIT
