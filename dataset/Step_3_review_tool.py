import ast
import json
import tkinter as tk
from tkinter import ttk, font, filedialog, messagebox


class CodeReviewApp:
    def __init__(self, root, file_path, start_index=0):
        self.root = root
        self.root.title("故障代码行号标注结果人工审核小工具")
        # 设置一个宽的初始界面
        self.root.geometry("1800x900")

        self.file_path = file_path
        self.data = self.load_data()
        self.current_index = start_index

        # --- 主题颜色 ---
        self.colors = {
            'bg': '#2b2b2b',
            'fg': '#dcdcdc',
            'widget_bg': '#3c3f41',
            'widget_fg': '#dcdcdc',
            'highlight_modified': '#6E552D',  # 暗黄
            'highlight_added': '#3C633C',  # 暗绿
            'highlight_removed': '#7F3333',  # 暗红
            'cursor': '#ffffff'  # 光标颜色
        }

        self.apply_dark_theme()

        # --- 创建主界面布局 ---
        # 主窗格，可左右拖动调整大小
        self.main_pane = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
        self.main_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 0))

        # 左侧框架 (Buggy Code)
        self.left_frame = ttk.Frame(self.main_pane, padding=5)
        self.main_pane.add(self.left_frame, weight=1)

        # 右侧框架 (Correct Code)
        self.right_frame = ttk.Frame(self.main_pane, padding=5)
        self.main_pane.add(self.right_frame, weight=1)

        # 底部框架 (控制区域)
        self.bottom_frame = ttk.Frame(root, padding=10)
        self.bottom_frame.pack(fill=tk.BOTH, side=tk.BOTTOM, padx=5)

        # --- 配置代码显示区域 ---
        self.setup_code_widgets()

        # --- 配置底部控制区域 ---
        self.setup_control_widgets()

        # --- 绑定方向键控制事件 ---
        self.root.bind("<Down>", self.next_item)
        self.root.bind("<Up>", self.prev_item)

        # --- 绑定窗口关闭事件 ---
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # --- 从指定索引开始加载数据 ---
        if self.data:
            self.load_item_by_index(start_index)
        else:
            messagebox.showerror("错误", "数据文件为空或格式错误。")

    def apply_dark_theme(self):
        self.root.configure(bg=self.colors['bg'])

        style = ttk.Style()
        # 使用一个更容易定制的主题
        style.theme_use('clam')

        # 配置通用 ttk 部件样式
        style.configure('.', background=self.colors['bg'], foreground=self.colors['fg'])
        style.configure('TFrame', background=self.colors['bg'])
        style.configure('TLabel', background=self.colors['bg'], foreground=self.colors['fg'], font=("Helvetica", 10))
        style.configure('TButton', background=self.colors['widget_bg'], foreground=self.colors['fg'], borderwidth=1)
        style.map('TButton', background=[('active', self.colors['bg'])])
        style.configure('TEntry', fieldbackground=self.colors['widget_bg'], foreground=self.colors['widget_fg'],
                        insertcolor=self.colors['cursor'])
        style.configure('TPanedWindow', background=self.colors['bg'])

    def load_data(self):
        try:
            with open(self.file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            messagebox.showerror("错误", f"未找到文件: {self.file_path}")
            self.root.destroy()
            return []
        except json.JSONDecodeError:
            messagebox.showerror("错误", f"JSON 文件格式错误: {self.file_path}")
            self.root.destroy()
            return []

    def setup_code_widgets(self):
        # 定义通用字体和高亮样式
        code_font = font.Font(family="Consolas", size=11)

        # --- 左侧 Buggy Code ---
        ttk.Label(self.left_frame, text="Buggy Code", font=("Helvetica", 12, "bold")).pack(anchor=tk.W, pady=(0, 5))
        self.buggy_text = tk.Text(self.left_frame, wrap=tk.NONE, font=code_font, undo=True,
                                  bg=self.colors['widget_bg'], fg=self.colors['widget_fg'],
                                  insertbackground=self.colors['cursor'], selectbackground="#0078d7")
        self.buggy_scroll_y = ttk.Scrollbar(self.left_frame, orient=tk.VERTICAL, command=self.buggy_text.yview)
        self.buggy_scroll_x = ttk.Scrollbar(self.left_frame, orient=tk.HORIZONTAL, command=self.buggy_text.xview)
        self.buggy_text.config(yscrollcommand=self.buggy_scroll_y.set, xscrollcommand=self.buggy_scroll_x.set)

        self.buggy_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.buggy_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.buggy_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # --- 右侧 Correct Code ---
        ttk.Label(self.right_frame, text="Correct Code", font=("Helvetica", 12, "bold")).pack(anchor=tk.W, pady=(0, 5))
        self.correct_text = tk.Text(self.right_frame, wrap=tk.NONE, font=code_font, undo=True,
                                    bg=self.colors['widget_bg'], fg=self.colors['widget_fg'],
                                    insertbackground=self.colors['cursor'], selectbackground="#0078d7")
        self.correct_scroll_y = ttk.Scrollbar(self.right_frame, orient=tk.VERTICAL, command=self.correct_text.yview)
        self.correct_scroll_x = ttk.Scrollbar(self.right_frame, orient=tk.HORIZONTAL, command=self.correct_text.xview)
        self.correct_text.config(yscrollcommand=self.correct_scroll_y.set, xscrollcommand=self.correct_scroll_x.set)

        self.correct_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.correct_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.correct_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # --- 根据差异类型，配置高亮差异行 ---
        for text_widget in [self.buggy_text, self.correct_text]:
            text_widget.tag_configure("modified", background=self.colors['highlight_modified'])
            text_widget.tag_configure("added", background=self.colors['highlight_added'])
            text_widget.tag_configure("removed", background=self.colors['highlight_removed'])
            text_widget.tag_configure("deleted_marker", background=self.colors[
                'highlight_removed'])  # 'deleted_marker' can use the same color as 'removed'

        # 同步滚动
        def y_sync_scroll(moveto, *args):
            self.buggy_text.yview_moveto(moveto)
            self.correct_text.yview_moveto(moveto)

        def x_sync_scroll(moveto, *args):
            self.buggy_text.xview_moveto(moveto)
            self.correct_text.xview_moveto(moveto)

        self.buggy_scroll_y.config(command=lambda *args: y_sync_scroll(args[1]))
        self.correct_scroll_y.config(command=lambda *args: y_sync_scroll(args[1]))
        self.buggy_scroll_x.config(command=lambda *args: x_sync_scroll(args[1]))
        self.correct_scroll_x.config(command=lambda *args: x_sync_scroll(args[1]))

        def on_mousewheel(event):
            self.buggy_text.yview_scroll(int(-1 * (event.delta / 120)), "units")
            self.correct_text.yview_scroll(int(-1 * (event.delta / 120)), "units")
            return "break"

        self.buggy_text.bind("<MouseWheel>", on_mousewheel)
        self.correct_text.bind("<MouseWheel>", on_mousewheel)

    def setup_control_widgets(self):
        # --- 增加信息展示框架 ---
        info_frame = ttk.Frame(self.bottom_frame)
        info_frame.pack(fill=tk.X, expand=True, pady=(0, 10))
        info_frame.columnconfigure(1, weight=1)  # 让第二列（内容）可以伸展

        self.info_vars = {
            "Category": tk.StringVar(),
            "Subtype": tk.StringVar(),
            "Explanation": tk.StringVar()
        }

        # 创建只读信息标签和输入框
        ttk.Label(info_frame, text="Category:", anchor="e").grid(row=0, column=0, sticky="ew", padx=5)
        ttk.Entry(info_frame, textvariable=self.info_vars["Category"], state="readonly").grid(row=0, column=1,
                                                                                              sticky="ew")

        ttk.Label(info_frame, text="Subtype:", anchor="e").grid(row=1, column=0, sticky="ew", padx=5)
        ttk.Entry(info_frame, textvariable=self.info_vars["Subtype"], state="readonly").grid(row=1, column=1,
                                                                                             sticky="ew")

        ttk.Label(info_frame, text="Explanation:", anchor="e").grid(row=2, column=0, sticky="ew", padx=5)
        ttk.Entry(info_frame, textvariable=self.info_vars["Explanation"], state="readonly").grid(row=2, column=1,
                                                                                                 sticky="ew")

        # 可编辑的 Labels 区域
        labels_frame = ttk.Frame(self.bottom_frame)
        labels_frame.pack(fill=tk.X, expand=True, pady=(5, 5))
        ttk.Label(labels_frame, text="Editable Labels:").pack(side=tk.LEFT, padx=(0, 5))
        self.labels_var = tk.StringVar()
        self.labels_entry = ttk.Entry(labels_frame, textvariable=self.labels_var, width=50, font=("Consolas", 11))
        self.labels_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # --- 底部状态与控制栏 ---
        control_bar_frame = ttk.Frame(self.bottom_frame)
        control_bar_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=(5, 0))

        # Instance ID, 进度与跳转控件 (靠左)
        self.instance_id_var = tk.StringVar()
        ttk.Label(control_bar_frame, textvariable=self.instance_id_var).pack(side=tk.LEFT, padx=(0, 15))

        ttk.Label(control_bar_frame, text="Current Index: ").pack(side=tk.LEFT, padx=(0, 5))

        self.jump_to_var = tk.StringVar()
        self.jump_entry = ttk.Entry(control_bar_frame, textvariable=self.jump_to_var, width=8)
        self.jump_entry.pack(side=tk.LEFT)

        # 将总数提示修改为最大索引值（0-based）
        total_label = ttk.Label(control_bar_frame, text=f"/ {len(self.data) - 1}  (0-based index)")
        total_label.pack(side=tk.LEFT, padx=(2, 10))

        jump_button = ttk.Button(control_bar_frame, text="Jump To", command=self.jump_to_item)
        jump_button.pack(side=tk.LEFT)

        # 创建一个弹簧(空的可伸展Frame)将左右控件推开
        spacer = ttk.Frame(control_bar_frame)
        spacer.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 保存按钮 (靠右)
        self.save_button = ttk.Button(control_bar_frame, text="Save Changes to File", command=self.save_to_file)
        self.save_button.pack(side=tk.RIGHT, padx=(10, 0))

    # --- 根据差异类型，配置高亮差异行的函数 ---
    def highlight_detailed_lines(self, text_widget, details_dict):
        # 清除所有旧的高亮
        for tag in ["modified", "added", "removed", "deleted_marker"]:
            text_widget.tag_remove(tag, "1.0", tk.END)

        if not details_dict: return

        # 应用新的高亮
        for change_type, lines in details_dict.items():
            if change_type in text_widget.tag_names():
                for line_num in lines:
                    start_index = f"{line_num}.0"
                    end_index = f"{line_num}.end"
                    text_widget.tag_add(change_type, start_index, end_index)

    def add_line_number(self, code_string):
        # 初始化行号计数器
        current_line_number = 1
        # 初始化带行号的代码列表
        lines_with_numbers = []

        # 遍历输入字符串中的每一行，添加行号并存入列表
        for line in code_string.splitlines():
            lines_with_numbers.append(f"{current_line_number} {line}")
            current_line_number += 1

        # 将带行号的各行合并为一个字符串并返回
        return '\n'.join(lines_with_numbers)

    def jump_to_item(self, event=None):
        try:
            # 获取用户输入的是基于 0 的索引
            target_index = int(self.jump_to_var.get())

            # 检查索引是否有效
            if not (0 <= target_index < len(self.data)):
                messagebox.showerror("无效索引",
                                     f"请输入一个 0 到 {len(self.data) - 1} 之间的数字。")
                # 将输入框恢复为当前索引
                self.jump_to_var.set(str(self.current_index))
                return

            # 如果跳转到当前项，则不执行任何操作
            if target_index == self.current_index:
                return

            # 跳转前保存当前修改
            self.save_current_changes()

            # 加载目标项
            self.load_item_by_index(target_index)

        except ValueError:
            messagebox.showerror("无效输入", "请输入一个有效的数字。")
            # 将输入框恢复为当前索引
            self.jump_to_var.set(str(self.current_index))

    def load_item_by_index(self, index):
        if not (0 <= index < len(self.data)):
            return

        self.current_index = index
        item = self.data[self.current_index]

        # --- 更新底部状态栏 ---
        self.root.title("故障代码行号标注结果人工审核小工具")
        self.instance_id_var.set(f"Instance ID: {item.get('instance_id', 'N/A')}")
        self.jump_to_var.set(str(self.current_index))

        # 加载代码到文本框
        for text_widget, code_key in [(self.buggy_text, "buggy_code"), (self.correct_text, "correct_code")]:
            text_widget.config(state=tk.NORMAL)
            text_widget.delete("1.0", tk.END)
            text_widget.insert("1.0", self.add_line_number(item.get(code_key, "")))
            text_widget.config(state=tk.DISABLED)

        # 调用高亮函数
        self.highlight_detailed_lines(self.buggy_text, item.get("label_details", {}))
        self.highlight_detailed_lines(self.correct_text, item.get("reverse_label_details", {}))

        # 更新信息展示区域
        self.info_vars["Category"].set(item.get("category", "N/A"))
        self.info_vars["Subtype"].set(item.get("subtype", "N/A"))
        self.info_vars["Explanation"].set(item.get("bug_explanation", "N/A"))

        # 更新可编辑的 labels 文本框
        self.labels_var.set(str(item.get("labels", [])))

    def save_current_changes(self):
        if not self.data: return
        try:
            # 使用 ast.literal_eval 安全地将字符串转换为列表
            new_labels = ast.literal_eval(self.labels_var.get())
            if not isinstance(new_labels, list):
                raise ValueError("Input is not a list")
            if self.data[self.current_index]['labels'] == new_labels:
                print(
                    f"Current Index: {self.current_index}, Instance ID: {self.data[self.current_index]['instance_id']} 无修改")
            else:
                # 更新内存中的数据
                self.data[self.current_index]['labels'] = new_labels
                print(
                    f"Current Index: {self.current_index}, Instance ID: {self.data[self.current_index]['instance_id']} labels修改已保存到内存")
        except (ValueError, SyntaxError):
            messagebox.showwarning("Invalid Input",
                                   f"Could not parse '{self.labels_var.get()}' as a valid Python list.\nChanges to this item's labels will not be saved.")
            # 恢复为原始值，避免错误数据被保存
            self.labels_var.set(str(self.data[self.current_index].get("labels", [])))

    def next_item(self, event=None):
        self.save_current_changes()
        if self.current_index < len(self.data) - 1:
            self.load_item_by_index(self.current_index + 1)
        else:
            messagebox.showinfo("Info", "This is the last item.")

    def prev_item(self, event=None):
        self.save_current_changes()
        if self.current_index > 0:
            self.load_item_by_index(self.current_index - 1)
        else:
            messagebox.showinfo("Info", "This is the first item.")

    def save_to_file(self):
        # 保存前，确保当前输入框的内容也被同步
        self.save_current_changes()

        # 弹出文件保存对话框
        save_path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile="DebugBench_reviewed_step3.json",
            initialdir="./DebugBench",  # 设置默认保存路径
            title="Save Reviewed Data"
        )
        if not save_path: return
        try:
            with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)
            messagebox.showinfo("Success", f"All reviewed data has been saved to:\n{save_path}")
        except Exception as e:
            messagebox.showerror("Save Failed", f"Could not write to file: {e}")

    def on_closing(self):
        # 在关闭前保存当前条目的修改，防止数据丢失
        print("窗口即将关闭，正在保存当前条目的修改...")
        self.save_to_file()

        # 打印当前审核的索引
        print(f"程序退出。当前审核索引: {self.current_index}")

        # 关闭窗口
        self.root.destroy()


if __name__ == "__main__":
    # --- 配置 ---
    start_index = 0  # 从哪一条数据开始 (0-based index)
    JSON_FILE_PATH = "./DebugBench/DebugBench_need_review_step2.json"  # 将这里替换为你的JSON文件路径

    root = tk.Tk()
    app = CodeReviewApp(root, JSON_FILE_PATH, start_index)
    root.mainloop()
