# C盘快速清理工具 (Disk Cleanup Tool)

这是一个基于 Python 和 Tkinter 开发的轻量级、免安装的 Windows 磁盘清理辅助工具。它能够快速扫描指定目录，计算所有子文件夹及文件的真实大小，并以直观的列表和 **色块图 (Treemap)** 形式展示，帮助你快速找出占用磁盘空间的“罪魁祸首”。

## 🌟 核心功能特性

- **多线程极速扫描**：底层使用 `ThreadPoolExecutor` 和非递归的 `os.scandir`，充分榨干磁盘 I/O 性能，极速分析庞大目录。
- **可视化色块图 (Treemap)**：通过类似 SpaceSniffer 的色块图展示文件分布，色块越大代表占用空间越大，长尾小文件自动智能打包合并。
- **动态防抖渲染**：扫描过程中实时渲染结果，并内置防抖机制（Debounce），彻底杜绝 UI 卡死。
- **目录缓存秒开**：自动缓存已扫描的目录数据，点击“返回上级”或重复进入目录时瞬间加载，告别漫长等待。
- **一键清理与权限保护**：支持右键直接删除无用文件。遇到系统受保护文件时，会自动拦截并提示用户使用管理员权限，防止误操作导致崩溃。
- **绿色免安装**：提供已打包好的单一 `.exe` 文件，拷到任何 Windows 电脑双击即用，无需安装 Python 环境。

---

## 🚀 如何使用 (免安装版)

1. 进入项目的 `dist` 文件夹，找到 **`DiskCleanupTool.exe`**。
2. 双击运行 `DiskCleanupTool.exe`。
3. 在顶部的**路径栏**输入你想扫描的目录（例如 `C:\Users`），或者点击**浏览 (Browse)** 按钮选择目录。
4. 点击 **扫描 (Scan)** 按钮开始分析。
5. **交互操作**：
   - **左键单击色块/双击列表**：进入该子文件夹继续深度分析。
   - **点击“返回上级”**：瞬间退回上一层目录。
   - **右键单击色块/列表项**：弹出菜单，可选择“打开”、“在资源管理器中显示”或“**删除**”。
6. **⚠️ 进阶使用 (重要)**：
   如果你的 C 盘由于权限问题扫描不全，或者在删除某些深层缓存时提示“权限不足”，请先关闭软件，然后**右键点击 `DiskCleanupTool.exe` -> 选择「以管理员身份运行」**。

---

## 💻 源码运行与二次开发 (针对开发者)

如果你想修改源码并自己运行，只需确保安装了 Python 3.x 环境：

### 1. 运行源码
由于本项目仅依赖 Python 标准库（`os`, `threading`, `tkinter` 等），不需要 `pip install` 任何第三方包，直接运行即可：
```bash
python disk_cleanup.py
```

### 2. 重新打包为 EXE
如果你修改了代码，需要重新生成可执行文件，请使用 `PyInstaller`：
```bash
# 安装打包工具
pip install pyinstaller

# 执行打包命令 (生成单文件、无控制台黑框)
python -m PyInstaller --noconsole --onefile --name "DiskCleanupTool" disk_cleanup.py
```
打包成功后，新的可执行文件会在 `dist/DiskCleanupTool.exe`。

---

## 🛠️ 技术栈与算法亮点
- **GUI 框架**: `Tkinter` (Python 内置)
- **并发模型**: `concurrent.futures.ThreadPoolExecutor`
- **算法**: 
  - 迭代式深度遍历（规避 RecursionError 爆栈）
  - Squarify 切分算法改良版（实现 Treemap 块状化渲染，避免长条面条图）
  - 批量防抖渲染策略（UI 线程保护）
