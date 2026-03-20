import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import subprocess
import shutil
import concurrent.futures

class DiskScanner:
    def __init__(self, callback, progress_callback):
        self.callback = callback
        self.progress_callback = progress_callback
        self.cancel = False
        
    def get_size(self, path):
        total_size = 0
        dirs_to_scan = [path]
        
        while dirs_to_scan:
            if self.cancel:
                return 0
            current_dir = dirs_to_scan.pop()
            try:
                for entry in os.scandir(current_dir):
                    if self.cancel:
                        return 0
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file():
                            total_size += entry.stat().st_size
                        elif entry.is_dir():
                            dirs_to_scan.append(entry.path)
                    except (OSError, PermissionError):
                        continue
            except (OSError, PermissionError):
                continue
        return total_size

    def process_entry(self, entry):
        if self.cancel:
            return None
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
            if is_dir:
                size = self.get_size(entry.path)
                type_str = "Folder"
            else:
                size = entry.stat(follow_symlinks=False).st_size
                type_str = "File"
            
            res = {
                "name": entry.name,
                "path": entry.path,
                "type": type_str,
                "size": size
            }
            # 通知主线程有新结果
            self.progress_callback(res)
            return res
        except (OSError, PermissionError):
            return None

    def scan_directory(self, root_path):
        results = []
        entries = []
        try:
            for entry in os.scandir(root_path):
                if self.cancel:
                    break
                entries.append(entry)
        except (OSError, PermissionError) as e:
            self.callback(None, f"扫描目录出错 (Error scanning directory): {e}")
            return
            
        with concurrent.futures.ThreadPoolExecutor(max_workers=32) as executor:
            futures = [executor.submit(self.process_entry, entry) for entry in entries]
            for future in concurrent.futures.as_completed(futures):
                if self.cancel:
                    break
                res = future.result()
                if res:
                    results.append(res)
                    
        if not self.cancel:
            # Sort by size descending
            results.sort(key=lambda x: x["size"], reverse=True)
            self.callback(results, None)

class DiskCleanupApp:
    def __init__(self, root):
        self.root = root
        self.root.title("C盘快速清理工具 (Disk Cleanup Tool)")
        self.root.geometry("1000x700")
        
        self.current_path = tk.StringVar(value="C:\\")
        self.scanner = None
        self.is_scanning = False
        
        # Data structure for the treemap
        self.scan_results = []
        self.total_scanned_size = 0
        
        # Cache for previously scanned directories to avoid rescan
        self.scan_cache = {}
        
        self._setup_ui()
        
    def _setup_ui(self):
        # Top Frame for controls
        top_frame = ttk.Frame(self.root, padding=10)
        top_frame.pack(fill=tk.X)
        
        ttk.Label(top_frame, text="路径 (Path):").pack(side=tk.LEFT, padx=(0, 5))
        
        self.path_entry = ttk.Entry(top_frame, textvariable=self.current_path, width=50)
        self.path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # Bind Enter key on entry to start scan
        self.path_entry.bind('<Return>', lambda event: self.start_scan() if not self.is_scanning else None)
        
        self.browse_btn = ttk.Button(top_frame, text="浏览 (Browse)", command=self.browse_folder)
        self.browse_btn.pack(side=tk.LEFT, padx=5)
        
        self.scan_btn = ttk.Button(top_frame, text="扫描 (Scan)", command=self.start_scan)
        self.scan_btn.pack(side=tk.LEFT, padx=5)
        
        self.up_btn = ttk.Button(top_frame, text="返回上级 (Up)", command=self.go_up)
        self.up_btn.pack(side=tk.LEFT, padx=5)
        
        # Status Label
        self.status_var = tk.StringVar(value="准备就绪 (Ready)。请输入路径并点击“扫描”或按回车。")
        self.status_label = ttk.Label(self.root, textvariable=self.status_var, padding=5, foreground="blue")
        self.status_label.pack(fill=tk.X)
        
        # PanedWindow to separate Treemap and Treeview
        self.paned_window = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
        self.paned_window.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        
        # --- Treemap Canvas ---
        self.canvas_frame = ttk.Frame(self.paned_window)
        self.paned_window.add(self.canvas_frame, weight=1)
        
        self.canvas = tk.Canvas(self.canvas_frame, bg="white", highlightthickness=1, highlightbackground="lightgray")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self.on_canvas_resize)
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<Button-3>", self.on_canvas_right_click)
        
        # --- Treeview ---
        self.tree_frame = ttk.Frame(self.paned_window)
        self.paned_window.add(self.tree_frame, weight=1)
        
        columns = ("name", "size", "type", "path")
        self.tree = ttk.Treeview(self.tree_frame, columns=columns, show="headings", selectmode="extended")
        
        self.tree.heading("name", text="名称 (Name)", command=lambda: self.sort_tree("name", False))
        self.tree.heading("size", text="大小 (Size) ↓", command=lambda: self.sort_tree("size", True))
        self.tree.heading("type", text="类型 (Type)", command=lambda: self.sort_tree("type", False))
        self.tree.heading("path", text="完整路径 (Full Path)", command=lambda: self.sort_tree("path", False))
        
        self.tree.column("name", width=250)
        self.tree.column("size", width=100, anchor=tk.E)
        self.tree.column("type", width=80, anchor=tk.CENTER)
        self.tree.column("path", width=400)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(self.tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Context Menu
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="打开 (Open)", command=self.open_item)
        self.menu.add_command(label="在资源管理器中显示 (Show in Explorer)", command=self.show_in_explorer)
        self.menu.add_separator()
        self.menu.add_command(label="删除 (Delete)", command=self.delete_item, foreground="red")
        
        # Bindings
        self.tree.bind("<Double-1>", self.on_double_click)
        self.tree.bind("<Button-3>", self.show_context_menu)
        
        self.rectangles = [] # Store rect data for clicks: (x1, y1, x2, y2, item)
        
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} PB"

    def browse_folder(self):
        if self.is_scanning: return
        folder = filedialog.askdirectory(initialdir=self.current_path.get())
        if folder:
            self.current_path.set(os.path.normpath(folder))
            self.start_scan()
            
    def go_up(self):
        if self.is_scanning: return
        current = self.current_path.get()
        parent = os.path.dirname(current)
        if parent and parent != current:
            self.current_path.set(parent)
            self.start_scan()

    def start_scan(self):
        if self.scanner:
            self.scanner.cancel = True
            
        path = self.current_path.get()
        if not os.path.exists(path):
            messagebox.showerror("Error", f"路径不存在 (Path does not exist):\n{path}")
            return
            
        self.is_scanning = True
        self.status_var.set(f"正在扫描 (Scanning): {path} ...")
        self.tree.delete(*self.tree.get_children())
        self.canvas.delete("all")
        self.scan_results = []
        self.total_scanned_size = 0
        self.rectangles = []
        
        # Disable controls during scan
        self.browse_btn.config(state=tk.DISABLED)
        self.scan_btn.config(text="停止 (Stop)")
        self.scan_btn.config(command=self.stop_scan)
        self.up_btn.config(state=tk.DISABLED)
        self.path_entry.config(state=tk.DISABLED)
        
        # Check cache first
        if path in self.scan_cache:
            self.status_var.set(f"加载缓存中 (Loading cache for): {path} ...")
            cached_data = self.scan_cache[path]
            self.scan_results = list(cached_data['results'])
            self.total_scanned_size = cached_data['total_size']
            
            # Update UI from cache
            for res in self.scan_results:
                size_formatted = self.format_size(res["size"])
                self.tree.insert("", tk.END, text=str(res["size"]), values=(
                    res["name"],
                    size_formatted,
                    res["type"],
                    res["path"]
                ))
            self.draw_treemap()
            
            self.status_var.set(f"从缓存加载完成 (Loaded from cache). 当前目录共找到 {len(self.scan_results)} 个项目 (items).")
            self._restore_ui_state()
            return
            
        # Debounce the UI updates to prevent freezing
        self.pending_updates = []
        if hasattr(self, '_update_timer'):
            self.root.after_cancel(self._update_timer)
        # Start the batch processor
        self._update_timer = self.root.after(500, self._process_pending_updates)
        
        self.scanner = DiskScanner(self.on_scan_complete, self.on_item_scanned)
        thread = threading.Thread(target=self.scanner.scan_directory, args=(path,), daemon=True)
        thread.start()
        
    def stop_scan(self):
        if self.scanner:
            self.scanner.cancel = True
            self.status_var.set("扫描已取消 (Scan cancelled).")
            self._restore_ui_state()

    def _restore_ui_state(self):
        self.is_scanning = False
        if hasattr(self, '_update_timer'):
            self.root.after_cancel(self._update_timer)
        self.browse_btn.config(state=tk.NORMAL)
        self.scan_btn.config(text="扫描 (Scan)", command=self.start_scan)
        self.up_btn.config(state=tk.NORMAL)
        self.path_entry.config(state=tk.NORMAL)

    def on_item_scanned(self, item):
        # 存入待处理列表
        self.pending_updates.append(item)
        
    def _process_pending_updates(self):
        if self.scanner and self.scanner.cancel:
            return
            
        if self.pending_updates:
            # Process a batch of updates
            batch = self.pending_updates[:]
            self.pending_updates.clear()
            
            for item in batch:
                self.scan_results.append(item)
                self.total_scanned_size += item["size"]
            
            # Sort current results so largest are first
            self.scan_results.sort(key=lambda x: x["size"], reverse=True)
            
            # Update Treeview in batch
            # Delete old entries to prevent duplicates or appending incorrectly
            self.tree.delete(*self.tree.get_children())
            for res in self.scan_results:
                size_formatted = self.format_size(res["size"])
                self.tree.insert("", tk.END, text=str(res["size"]), values=(
                    res["name"],
                    size_formatted,
                    res["type"],
                    res["path"]
                ))
                
            # Update Treemap
            self.draw_treemap()
            
        # Schedule next batch update (e.g., every 500ms for smoother visual updates)
        if self.is_scanning:
            self._update_timer = self.root.after(500, self._process_pending_updates)
        
    def _add_item_to_ui(self, item):
        # Deprecated: Handled by _process_pending_updates now
        pass
        
    def on_scan_complete(self, results, error):
        self.root.after(0, self._update_ui_after_scan, results, error)
        
    def _update_ui_after_scan(self, results, error):
        self._restore_ui_state()
        
        # Make sure to process any remaining updates
        if self.pending_updates:
            self._process_pending_updates()
            
        if error:
            self.status_var.set(f"扫描出错 (Error): {error}")
            messagebox.showerror("Scan Error", error)
            return
            
        self.status_var.set(f"扫描完成 (Scan complete). 当前目录共找到 {len(self.scan_results)} 个项目 (items).")
        
        # Sometimes results come from callback but weren't caught by progress_callback
        if results and len(self.scan_results) == 0:
             self.scan_results = results
             self.total_scanned_size = sum(item["size"] for item in results)
             self.tree.delete(*self.tree.get_children())
             for res in self.scan_results:
                 size_formatted = self.format_size(res["size"])
                 self.tree.insert("", tk.END, text=str(res["size"]), values=(
                     res["name"],
                     size_formatted,
                     res["type"],
                     res["path"]
                 ))
        
        # Final redraw
        self.draw_treemap()
        
        # Cache the result
        current_path = self.current_path.get()
        self.scan_cache[current_path] = {
            'results': list(self.scan_results),
            'total_size': self.total_scanned_size
        }

    def on_canvas_resize(self, event):
        if self.scan_results:
            self.draw_treemap()

    # --- Simple Squarified Treemap Implementation ---
    def draw_treemap(self):
        self.canvas.delete("all")
        self.rectangles = []
        
        if not self.scan_results or self.total_scanned_size == 0:
            self.canvas.create_text(
                self.canvas.winfo_width()/2, 
                self.canvas.winfo_height()/2, 
                text="无数据 (No data)", fill="gray"
            )
            return

        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        
        if width <= 1 or height <= 1:
            return

        # 过滤掉大小为0的项目，并且如果项目过多，只渲染前 N 个最大的项目，其余合并为“其他”
        valid_items = [item for item in self.scan_results if item["size"] > 0]
        
        MAX_ITEMS_TO_DRAW = 200  # 提高渲染上限，让绝大部分项目都能显示出来，但还是防止上千个小文件卡死
        
        if not valid_items:
            return
            
        if len(valid_items) > MAX_ITEMS_TO_DRAW:
            # 取前 MAX_ITEMS_TO_DRAW - 1 个最大的
            top_items = valid_items[:MAX_ITEMS_TO_DRAW - 1]
            other_size = sum(item["size"] for item in valid_items[MAX_ITEMS_TO_DRAW - 1:])
            
            # 创建一个虚拟的“其他”节点
            if other_size > 0:
                other_item = {
                    "name": f"其他 {len(valid_items) - MAX_ITEMS_TO_DRAW + 1} 个小项目 (Others)",
                    "path": "",  # 空路径表示不可点击进入
                    "type": "File",
                    "size": other_size
                }
                top_items.append(other_item)
            items_to_draw = top_items
        else:
            items_to_draw = valid_items

        # 重新计算要绘制的项的总大小（如果是全部项，就是 total_scanned_size）
        current_total = sum(item["size"] for item in items_to_draw)
        
        self._squarify(items_to_draw, 0, 0, width, height, current_total)

    def _squarify(self, items, x, y, w, h, total_size):
        # 使用更接近真实的 Squarify 算法思想，避免细长条
        if not items or total_size == 0:
            return

        import colorsys
        
        # 将 items 转换为列表进行切片处理
        items_list = list(items)
        
        def layout_row(row_items, bounds, is_horizontal):
            x, y, w, h = bounds
            row_total = sum(item["size"] for item in row_items)
            if row_total == 0: return []
            
            rects = []
            current_x, current_y = x, y
            
            # 这一行的宽度或高度由它占总剩余面积的比例决定
            if is_horizontal:
                # 沿宽度排布，所以这一行的高度固定
                row_h = h * (row_total / total_size) if total_size > 0 else 0
                for item in row_items:
                    item_w = w * (item["size"] / row_total) if row_total > 0 else 0
                    rects.append((current_x, current_y, item_w, row_h, item))
                    current_x += item_w
                return rects, (x, y + row_h, w, h - row_h)
            else:
                # 沿高度排布，所以这一行的宽度固定
                row_w = w * (row_total / total_size) if total_size > 0 else 0
                for item in row_items:
                    item_h = h * (item["size"] / row_total) if row_total > 0 else 0
                    rects.append((current_x, current_y, row_w, item_h, item))
                    current_y += item_h
                return rects, (x + row_w, y, w - row_w, h)

        # 简单的一分为二递归切分算法，比一行一行排布更能保证块状比例
        def slice_and_dice(items_subset, x, y, w, h, subset_total):
            if not items_subset or subset_total == 0:
                return []
            
            if len(items_subset) == 1:
                return [(x, y, w, h, items_subset[0])]
            
            # 找到一个分割点，使得两半的大小尽可能接近
            half_total = subset_total / 2
            current_sum = 0
            split_idx = 0
            for i, item in enumerate(items_subset):
                current_sum += item["size"]
                if current_sum >= half_total:
                    split_idx = i
                    break
            
            # 如果全部分到了左边，为了能分下去，至少留一个给右边
            if split_idx == len(items_subset) - 1 and len(items_subset) > 1:
                split_idx = len(items_subset) - 2
                
            left_items = items_subset[:split_idx+1]
            right_items = items_subset[split_idx+1:]
            
            left_total = sum(item["size"] for item in left_items)
            right_total = subset_total - left_total
            
            horizontal = w > h
            
            if horizontal:
                left_w = w * (left_total / subset_total) if subset_total > 0 else 0
                right_w = w - left_w
                res1 = slice_and_dice(left_items, x, y, left_w, h, left_total)
                res2 = slice_and_dice(right_items, x + left_w, y, right_w, h, right_total)
            else:
                left_h = h * (left_total / subset_total) if subset_total > 0 else 0
                right_h = h - left_h
                res1 = slice_and_dice(left_items, x, y, w, left_h, left_total)
                res2 = slice_and_dice(right_items, x, y + left_h, w, right_h, right_total)
                
            return res1 + res2

        all_rects = slice_and_dice(items_list, x, y, w, h, total_size)
        
        for i, (rx, ry, rw, rh, item) in enumerate(all_rects):
            x1, y1 = rx, ry
            x2, y2 = rx + rw, ry + rh
            
            # 确保长宽有效
            if x2 <= x1 or y2 <= y1:
                continue

            # 特殊处理“其他”项的颜色 - 使用醒目的颜色模式，例如深紫色带条纹感或者醒目的橙色
            is_other = (item.get("path") == "")
            if is_other:
                color = '#5C4B51' # 醒目的深紫色/暗褐色作为“其他”的底色
                outline_color = '#FFD166' # 亮黄色边框突出显示
            else:
                hue = (i * 137.5 % 360) / 360.0
                rgb = colorsys.hsv_to_rgb(hue, 0.6, 0.85)
                color = '#%02x%02x%02x' % (int(rgb[0]*255), int(rgb[1]*255), int(rgb[2]*255))
                outline_color = "white" if (x2 - x1) > 2 and (y2 - y1) > 2 else color
            
            # 绘制矩形
            self.canvas.create_rectangle(x1, y1, x2, y2, fill=color, outline=outline_color, width=2 if is_other else 1)
            
            # 如果是“其他”项，可以画一些斜线作为纹理标识
            if is_other and (x2 - x1) > 10 and (y2 - y1) > 10:
                for lx in range(int(x1), int(x2), 15):
                    self.canvas.create_line(lx, y1, max(x1, lx - (y2-y1)), min(y2, y1 + (lx-x1)), fill='#7C6B71', width=1)
            
            # Draw text if rectangle is big enough
            # 降低文本显示的门槛，让更多小块能显示出文字
            if (x2 - x1) > 40 and (y2 - y1) > 20:
                text_content = f"{item['name']}\n{self.format_size(item['size'])}"
                # 根据宽度动态截断文本
                max_chars = int((x2 - x1) / 7) # 粗略估算每个字符占据像素
                if len(item['name']) > max_chars and max_chars > 3:
                    text_content = f"{item['name'][:max_chars-3]}...\n{self.format_size(item['size'])}"
                
                text_color = "white" if is_other else "black"
                self.canvas.create_text((x1+x2)/2, (y1+y2)/2, text=text_content, font=("Arial", 8), justify=tk.CENTER, fill=text_color)
            
            # Store rect for click detection
            if not is_other:  # 不存储“其他”项，因为不可点击
                self.rectangles.append((x1, y1, x2, y2, item))

    def get_item_at_pos(self, x, y):
        """根据鼠标坐标查找对应的色块项"""
        for x1, y1, x2, y2, item in self.rectangles:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return item
        return None

    def on_canvas_click(self, event):
        """色块图左键点击事件：进入所选文件夹"""
        if self.is_scanning:
            return
        item = self.get_item_at_pos(event.x, event.y)
        if item and item["type"] == "Folder":
            self.current_path.set(item["path"])
            self.start_scan()
            
    def on_canvas_right_click(self, event):
        """色块图右键点击事件：联动列表高亮并弹出操作菜单"""
        if self.is_scanning:
            return
        item = self.get_item_at_pos(event.x, event.y)
        if item:
            # Select in treeview
            for child in self.tree.get_children():
                if self.tree.item(child)["values"][3] == item["path"]:
                    self.tree.selection_set(child)
                    self.tree.focus(child)
                    self.tree.see(child)
                    break
            self.menu.tk_popup(event.x_root, event.y_root)

    # --- Treeview Events ---
    def on_double_click(self, event):
        """列表双击事件：进入文件夹或在资源管理器定位文件"""
        if self.is_scanning:
            return
        item_id = self.tree.focus()
        if not item_id:
            return
            
        item = self.tree.item(item_id)
        values = item["values"]
        if not values:
            return
            
        item_type = values[2]
        item_path = values[3]
        
        if item_type == "Folder":
            self.current_path.set(item_path)
            self.start_scan()
        else:
            self.show_in_explorer()
            
    def show_context_menu(self, event):
        """列表右键点击：弹出操作菜单"""
        item_id = self.tree.identify_row(event.y)
        if item_id:
            self.tree.selection_set(item_id)
            self.tree.focus(item_id)
            self.menu.tk_popup(event.x_root, event.y_root)
            
    def open_item(self):
        """调用系统默认程序打开文件"""
        item_id = self.tree.focus()
        if not item_id: return
        path = self.tree.item(item_id)["values"][3]
        try:
            os.startfile(path)
        except Exception as e:
            messagebox.showerror("Error", f"无法打开 (Cannot open): {e}")

    def show_in_explorer(self):
        """在资源管理器中定位选中项"""
        item_id = self.tree.focus()
        if not item_id: return
        path = self.tree.item(item_id)["values"][3]
        try:
            subprocess.run(['explorer', '/select,', os.path.normpath(path)])
        except Exception as e:
            messagebox.showerror("Error", f"无法在资源管理器中显示 (Cannot show in explorer): {e}")

    def delete_item(self):
        """删除选中的文件或文件夹（带二次确认与权限捕获）"""
        selected_items = self.tree.selection()
        if not selected_items: return
        
        if not messagebox.askyesno("确认删除 (Confirm Delete)", "确定要删除选中的项目吗？此操作不可恢复！\n(Are you sure you want to delete selected items? This cannot be undone!)"):
            return
            
        for item_id in selected_items:
            path = self.tree.item(item_id)["values"][3]
            try:
                if os.path.isfile(path):
                    os.remove(path)
                elif os.path.isdir(path):
                    shutil.rmtree(path)
                self.tree.delete(item_id)
                # Invalidate cache if we modify files
                current_path = self.current_path.get()
                if current_path in self.scan_cache:
                    del self.scan_cache[current_path]
                # Rescan to update visualization
                self.start_scan()
            except PermissionError:
                messagebox.showerror("权限不足 (Permission Denied)", 
                    f"删除失败 (Delete failed): {path}\n\n"
                    "您没有足够的权限删除此文件/文件夹。\n"
                    "如果是系统文件，请尝试右键以「管理员身份运行 (Run as Administrator)」此程序后再试。")
            except Exception as e:
                messagebox.showerror("Error", f"删除失败 (Delete failed) {path}:\n{e}")

    def sort_tree(self, col, numeric):
        """点击列表表头进行排序"""
        # We stored the raw size in the 'text' field of the item.
        if col == "size":
            l = [(float(self.tree.item(k)["text"]), k) for k in self.tree.get_children("")]
            l.sort(reverse=True)
            self.tree.heading("size", text="大小 (Size) ↓")
        else:
            # Sort alphabetically
            # Find the index of the column
            col_idx = self.tree["columns"].index(col)
            l = [(self.tree.item(k)["values"][col_idx], k) for k in self.tree.get_children("")]
            l.sort(reverse=False)
            self.tree.heading("size", text="大小 (Size)")
            
        for index, (val, k) in enumerate(l):
            self.tree.move(k, "", index)

if __name__ == "__main__":
    root = tk.Tk()
    app = DiskCleanupApp(root)
    root.mainloop()
