# 构建 Windows 便携版

便携版使用 PyInstaller 打包，生成一个 `SitGuard.exe` 和 `_internal/` 目录；目标电脑不需要安装 Python。

## 环境

- Windows 10/11
- Python 3.12（已验证 3.12.14）
- 已安装项目依赖：`python -m pip install -r requirements.txt`
- 额外安装打包工具：

```powershell
python -m pip install pyinstaller==6.9.0 pyinstaller-hooks-contrib==2026.9
```

> 本文档对应已验证的构建：PyInstaller 6.9.0、pyinstaller-hooks-contrib 2026.9、MediaPipe 0.10.21、OpenCV 4.11.0。

## 构建

在项目根目录（`app.py` 所在目录）执行：

```powershell
python -m PyInstaller --noconfirm --clean --windowed --onedir --name SitGuard `
  --collect-all mediapipe `
  --collect-all cv2 `
  --collect-all sounddevice `
  --collect-all sentencepiece `
  --hidden-import PIL._tkinter_finder `
  --hidden-import serial `
  --exclude-module pandas `
  app.py
```

完成后：

- 可执行文件位于 `dist/SitGuard/SitGuard.exe`
- 整个 `dist/SitGuard/` 文件夹就是便携版；把 `README.md`、`LICENSE`、`使用说明.txt` 一并放入即可分发。
- 应用在打包模式下会把 `config.json` 和 `data/sitguard.db` 创建在 `SitGuard.exe` 同目录（由 `config.py` 的 `sys.frozen` 判断实现）。

## 验证建议

```powershell
.\dist\SitGuard\SitGuard.exe --check-camera
```

会打印摄像头编号、分辨率与有效上身关键点帧数。也可以双击 `SitGuard.exe` 走一遍启动动画、校准、提醒和导出流程。

> 注意：某些安全软件会对“未签名的新 exe”首次访问摄像头进行拦截；首次运行时请选择允许。若在受限目录中运行导致摄像头无法打开，可把整个文件夹复制到普通磁盘位置（如 D 盘、桌面或 U 盘）后再运行。
