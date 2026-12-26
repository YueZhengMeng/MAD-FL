import argparse
import copy
import json
import os
import tempfile
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import font, messagebox, ttk

DEFAULT_INPUTS = [
    "./DebugBench/DebugBench_ai_review_step6_1.json",
    "./DebugBench/DebugBench_ai_review_step6_2.json",
]
DEFAULT_QUEUE = "./DebugBench/DebugBench_need_review_step6.json"
DEFAULT_OUTPUT = "./DebugBench/DebugBench_reviewed_step6.json"
DEFAULT_LABEL_DATA = "./DebugBench/DebugBench_merged_step5.json"
HUMAN_DECISION_LABELS = {
    True: "有",
    False: "无",
    "uncertain": "不确定",
}


def parse_args():
    parser = argparse.ArgumentParser(
        description="合并两次 Step6 AI 质量审核结果，并人工复核候选数据。",
    )
    parser.add_argument(
        "--input",
        nargs="+",
        default=[str(path) for path in DEFAULT_INPUTS],
        help="一个或多个 Step6 AI 审核结果 JSON，默认读取两次审核结果",
    )
    parser.add_argument("--queue", default=str(DEFAULT_QUEUE), help="人工复核候选队列 JSON")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="人工复核结果 JSON")
    parser.add_argument("--label-data", default=str(DEFAULT_LABEL_DATA), help="包含 label_details 的数据集 JSON")
    parser.add_argument("--start-index", type=int, default=0, help="启动时显示的 0-based 索引")
    return parser.parse_args()


def extract_payload(record):
    """从 Step6 保存的完整对话中找回送给模型的代码数据。"""
    for message in reversed(record.get("messages", [])):
        if not isinstance(message, dict):
            continue
        if message.get("role") != "user":
            continue
        content = message.get("content", "")
        decoder = json.JSONDecoder()
        for index, character in enumerate(content):
            if character != "{":
                continue
            try:
                payload, _ = decoder.raw_decode(content[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict) and ("buggy_code" in payload or "correct_code" in payload):
                return payload
    return {}


def load_json_list(path):
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError(f"JSON 顶层应为列表: {path}")
    return data


def record_identity(record):
    instance_id = record.get("instance_id")
    if instance_id is not None:
        return "instance_id", str(instance_id)
    item_id = record.get("id")
    if item_id is not None:
        return "id", str(item_id)
    return None


def build_candidate_records(input_paths):
    grouped_records = {}
    group_order = []
    for input_path in input_paths:
        source_records = load_json_list(input_path)
        for source_record in source_records:
            if not isinstance(source_record, dict):
                continue
            identity = record_identity(source_record)
            if identity is None:
                continue
            if identity not in grouped_records:
                grouped_records[identity] = []
                group_order.append(identity)
            review = source_record.get("review", {})
            grouped_records[identity].append({
                "source": input_path.name,
                "record": source_record,
                "review": copy.deepcopy(review) if isinstance(review, dict) else {},
                "candidate": is_candidate(source_record),
            })

    candidates = []
    for identity in group_order:
        runs = grouped_records[identity]
        candidate_runs = [run for run in runs if run["candidate"]]
        if not candidate_runs:
            continue

        # Prefer a true run when another run is uncertain. The AI run summaries
        # retain the judgments and evidence needed for later review.
        selected_run = next(
            (
                run for run in candidate_runs
                if run["review"].get("obvious_bug_clue") is True
            ),
            candidate_runs[0],
        )
        selected_record = selected_run["record"]
        candidate_record = {
            key: selected_record[key]
            for key in ("id", "instance_id")
            if key in selected_record
        }
        candidate_record["ai_review_runs"] = [
            {"source": run["source"], "review": run["review"]}
            for run in runs
        ]
        candidates.append(candidate_record)
    return candidates


def load_review_data(input_paths, queue_path, output_path):
    if queue_path.exists():
        records = load_json_list(queue_path)
    else:
        records = build_candidate_records(input_paths)
        save_json_atomic(queue_path, records)

    records = copy.deepcopy(records)
    if output_path.exists():
        saved_records = load_json_list(output_path)
        saved_by_identity = {
            record_identity(record): record
            for record in saved_records
            if isinstance(record, dict) and record_identity(record) is not None
        }
        for record in records:
            if not isinstance(record, dict):
                continue
            saved = saved_by_identity.get(record_identity(record))
            if saved and isinstance(saved.get("human_review"), dict):
                record["human_review"] = copy.deepcopy(saved["human_review"])
    return records


def load_label_lookup(path):
    if not path.exists():
        return {}, {}
    records = load_json_list(path)
    by_id = {}
    by_instance_id = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        if record.get("id") is not None:
            by_id[record["id"]] = record
        if record.get("instance_id") is not None:
            by_instance_id[record["instance_id"]] = record
    return by_id, by_instance_id


def is_candidate(record):
    review = record.get("review", {})
    if not isinstance(review, dict):
        return False
    value = review.get("obvious_bug_clue")
    return value is True or value == "uncertain"


def save_json_atomic(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
        ) as file:
            temp_path = Path(file.name)
            json.dump(records, file, ensure_ascii=False, indent=4)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()


def add_line_numbers(code):
    if not code:
        return ""
    return "\n".join(f"{line_number:>4} | {line}" for line_number, line in enumerate(code.splitlines(), 1))


class Step6ReviewApp:
    def __init__(self, root, input_paths, queue_path, output_path, label_data_path, start_index=0):
        self.root = root
        self.input_paths = [Path(path).resolve() for path in input_paths]
        self.queue_path = Path(queue_path).resolve()
        self.output_path = Path(output_path).resolve()
        self.label_data_path = Path(label_data_path).resolve()
        if (
                self.output_path in self.input_paths
                or self.output_path == self.queue_path
                or self.queue_path in self.input_paths
        ):
            raise ValueError("人工复核结果路径不能与 AI 输入或候选队列路径相同")

        self.all_records = load_review_data(
            self.input_paths,
            self.queue_path,
            self.output_path,
        )
        self.records = self.all_records
        if not self.all_records:
            raise ValueError("人工复核队列为空。请检查两份 AI 审核结果是否包含 true 或 uncertain 记录。")
        self.label_by_id, self.label_by_instance_id = load_label_lookup(self.label_data_path)
        self.current_index = min(max(start_index, 0), len(self.records) - 1)
        self.colors = {
            "bg": "#2b2b2b",
            "fg": "#dcdcdc",
            "widget_bg": "#3c3f41",
            "widget_fg": "#dcdcdc",
            "cursor": "#ffffff",
            "highlight_modified": "#6E552D",
            "highlight_added": "#3C633C",
            "highlight_removed": "#7F3333",
            "highlight_deleted": "#7F3333",
        }

        self.root.title("Step6 AI 质量审核结果二次复核")
        self.root.geometry("1700x1000")
        self.apply_dark_theme()
        self.build_widgets()
        self.root.bind("<Up>", self.prev_item)
        self.root.bind("<Down>", self.next_item)
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.load_item(self.current_index)

    def apply_dark_theme(self):
        self.root.configure(bg=self.colors["bg"])
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=self.colors["bg"], foreground=self.colors["fg"])
        style.configure("TFrame", background=self.colors["bg"])
        style.configure("TLabel", background=self.colors["bg"], foreground=self.colors["fg"], font=("Helvetica", 10))
        style.configure("TButton", background=self.colors["widget_bg"], foreground=self.colors["fg"])
        style.configure("TEntry", fieldbackground=self.colors["widget_bg"], foreground=self.colors["widget_fg"])
        style.configure("TCombobox", fieldbackground=self.colors["widget_bg"], foreground=self.colors["widget_fg"])
        style.configure("TPanedWindow", background=self.colors["bg"])

    def build_widgets(self):
        header = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        header.pack(fill=tk.X)
        self.record_var = tk.StringVar()
        self.ai_summary_var = tk.StringVar()
        self.human_summary_var = tk.StringVar()
        ttk.Label(header, textvariable=self.record_var, font=("Helvetica", 12, "bold")).pack(side=tk.LEFT)
        ttk.Label(header, textvariable=self.human_summary_var, font=("Helvetica", 10)).pack(side=tk.RIGHT, padx=(12, 0))
        ttk.Label(header, textvariable=self.ai_summary_var, font=("Helvetica", 11)).pack(side=tk.RIGHT)

        code_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        code_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)
        self.buggy_frame = ttk.Frame(code_pane, padding=4)
        self.correct_frame = ttk.Frame(code_pane, padding=4)
        code_pane.add(self.buggy_frame, weight=1)
        code_pane.add(self.correct_frame, weight=1)
        self.buggy_text, self.buggy_scroll_y, self.buggy_scroll_x = self.make_code_view(
            self.buggy_frame, "Buggy Code"
        )
        self.correct_text, self.correct_scroll_y, self.correct_scroll_x = self.make_code_view(
            self.correct_frame, "Correct Code"
        )
        self.buggy_scroll_y.configure(command=self.sync_vertical_scroll)
        self.correct_scroll_y.configure(command=self.sync_vertical_scroll)
        self.buggy_scroll_x.configure(command=self.sync_horizontal_scroll)
        self.correct_scroll_x.configure(command=self.sync_horizontal_scroll)
        self.buggy_text.bind("<MouseWheel>", self.sync_mousewheel)
        self.correct_text.bind("<MouseWheel>", self.sync_mousewheel)

        evidence_frame = ttk.LabelFrame(self.root, text="AI evidence", padding=8)
        evidence_frame.pack(fill=tk.X, padx=10, pady=(4, 3))
        self.evidence_text = tk.Text(
            evidence_frame,
            height=5,
            wrap=tk.WORD,
            font=("Consolas", 10),
            bg=self.colors["widget_bg"],
            fg=self.colors["widget_fg"],
            insertbackground=self.colors["cursor"],
        )
        evidence_scroll = ttk.Scrollbar(evidence_frame, orient=tk.VERTICAL, command=self.evidence_text.yview)
        self.evidence_text.configure(yscrollcommand=evidence_scroll.set)
        self.evidence_text.pack(side=tk.LEFT, fill=tk.X, expand=True)
        evidence_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        controls = ttk.Frame(self.root, padding=(10, 5, 10, 10))
        controls.pack(fill=tk.X)
        ttk.Button(controls, text="Previous ↑", command=self.prev_item).pack(side=tk.LEFT)
        ttk.Button(controls, text="Next ↓", command=self.next_item).pack(side=tk.LEFT, padx=(5, 12))
        ttk.Label(controls, text="Index (0-based)").pack(side=tk.LEFT, padx=(0, 5))
        self.jump_var = tk.StringVar()
        self.jump_entry = ttk.Entry(controls, textvariable=self.jump_var, width=8)
        self.jump_entry.pack(side=tk.LEFT)
        self.jump_entry.bind("<Return>", self.on_jump_return)
        ttk.Button(controls, text="Jump", command=self.jump_to_item).pack(side=tk.LEFT, padx=5)
        self.progress_var = tk.StringVar()
        ttk.Label(controls, textvariable=self.progress_var).pack(side=tk.LEFT, padx=12)

        decision_frame = ttk.Frame(controls)
        decision_frame.pack(side=tk.RIGHT, padx=(12, 0))
        style = ttk.Style()
        style.configure("Decision.TButton", font=("Helvetica", 12, "bold"), padding=(20, 12))
        ttk.Button(
            decision_frame,
            text="有",
            style="Decision.TButton",
            command=lambda: self.set_human_decision(True),
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(
            decision_frame,
            text="无",
            style="Decision.TButton",
            command=lambda: self.set_human_decision(False),
        ).pack(side=tk.LEFT, padx=4)
        ttk.Button(
            decision_frame,
            text="不确定",
            style="Decision.TButton",
            command=lambda: self.set_human_decision("uncertain"),
        ).pack(side=tk.LEFT, padx=4)

    def make_code_view(self, parent, title):
        ttk.Label(parent, text=title, font=("Helvetica", 12, "bold")).pack(anchor=tk.W, pady=(0, 4))
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True)
        code_font = font.Font(family="Consolas", size=10)
        text_widget = tk.Text(
            frame,
            wrap=tk.NONE,
            font=code_font,
            bg=self.colors["widget_bg"],
            fg=self.colors["widget_fg"],
            insertbackground=self.colors["cursor"],
            selectbackground="#0078d7",
            state=tk.DISABLED,
        )
        text_widget.tag_configure("modified", background=self.colors["highlight_modified"])
        text_widget.tag_configure("added", background=self.colors["highlight_added"])
        text_widget.tag_configure("removed", background=self.colors["highlight_removed"])
        text_widget.tag_configure("deleted_marker", background=self.colors["highlight_deleted"])
        scroll_y = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=text_widget.yview)
        scroll_x = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=text_widget.xview)
        text_widget.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        text_widget.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return text_widget, scroll_y, scroll_x

    def sync_vertical_scroll(self, *args):
        self.buggy_text.yview(*args)
        self.correct_text.yview(*args)

    def sync_horizontal_scroll(self, *args):
        self.buggy_text.xview(*args)
        self.correct_text.xview(*args)

    def sync_mousewheel(self, event):
        scroll_units = int(-1 * (event.delta / 120))
        self.buggy_text.yview_scroll(scroll_units, "units")
        self.correct_text.yview_scroll(scroll_units, "units")
        return "break"

    def write_code(self, widget, code):
        for tag_name in ("modified", "added", "removed", "deleted_marker"):
            widget.tag_remove(tag_name, "1.0", tk.END)
        widget.configure(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert("1.0", add_line_numbers(code))
        widget.configure(state=tk.DISABLED)

    def find_label_record(self, record):
        label_record = self.label_by_id.get(record.get("id"))
        if label_record is None:
            label_record = self.label_by_instance_id.get(record.get("instance_id"))
        return label_record or {}

    def highlight_detailed_lines(self, text_widget, details_dict):
        for tag_name in ("modified", "added", "removed", "deleted_marker"):
            text_widget.tag_remove(tag_name, "1.0", tk.END)
        if not isinstance(details_dict, dict):
            return
        for change_type, lines in details_dict.items():
            if change_type not in text_widget.tag_names() or not isinstance(lines, list):
                continue
            for line_number in lines:
                if isinstance(line_number, int) and line_number > 0:
                    text_widget.tag_add(change_type, f"{line_number}.0", f"{line_number}.end")

    def load_item(self, index):
        if not 0 <= index < len(self.records):
            return
        self.current_index = index
        record = self.records[index]
        payload = extract_payload(record)
        review = record.get("review", {})
        if not isinstance(review, dict):
            review = {}
        ai_value = review.get("obvious_bug_clue", "N/A")
        ai_text = str(ai_value).lower() if isinstance(ai_value, bool) else str(ai_value)
        label_record = self.find_label_record(record)
        if not payload.get("buggy_code") or not payload.get("correct_code"):
            payload = {**label_record, **payload}
        category = label_record.get("category", [])
        subtype = label_record.get("subtype", [])
        if isinstance(category, list):
            category = ", ".join(str(value) for value in category)
        if isinstance(subtype, list):
            subtype = ", ".join(str(value) for value in subtype)
        bug_type = " / ".join(value for value in (str(category).strip(), str(subtype).strip()) if value)
        if not bug_type:
            bug_type = "N/A"
        self.record_var.set(
            f"候选 {index + 1}/{len(self.records)}   "
            f"instance_id={record.get('instance_id', 'N/A')}   language={payload.get('language', 'N/A')}   "
            f"bug type={bug_type}"
        )
        self.ai_summary_var.set(f"AI decision: {ai_text}    confidence: {review.get('confidence', 'N/A')}")
        ai_runs = record.get("ai_review_runs", [])
        if isinstance(ai_runs, list) and ai_runs:
            run_summaries = []
            for run in ai_runs:
                if not isinstance(run, dict):
                    continue
                run_review = run.get("review", {})
                if not isinstance(run_review, dict):
                    continue
                run_value = run_review.get("obvious_bug_clue", "N/A")
                run_text = str(run_value).lower() if isinstance(run_value, bool) else str(run_value)
                run_summaries.append(f"{run.get('source', 'AI')}: {run_text}")
            if run_summaries:
                self.ai_summary_var.set("AI runs: " + "    |    ".join(run_summaries))
        self.jump_var.set(str(index))
        self.write_code(self.buggy_text, payload.get("buggy_code", "[buggy_code 未从对话记录中找到]"))
        self.write_code(self.correct_text, payload.get("correct_code", "[correct_code 未从对话记录中找到]"))
        self.highlight_detailed_lines(self.buggy_text, label_record.get("label_details", {}))
        self.highlight_detailed_lines(self.correct_text, label_record.get("reverse_label_details", {}))

        evidence_sections = []
        if isinstance(ai_runs, list) and ai_runs:
            for run in ai_runs:
                if not isinstance(run, dict):
                    continue
                run_review = run.get("review", {})
                if not isinstance(run_review, dict):
                    continue
                run_value = run_review.get("obvious_bug_clue", "N/A")
                run_text = str(run_value).lower() if isinstance(run_value, bool) else str(run_value)
                confidence = run_review.get("confidence", "N/A")
                evidence = run_review.get("evidence", [])
                evidence_text = (
                    "\n".join(f"  • {line}" for line in evidence)
                    if isinstance(evidence, list) and evidence
                    else "  （无证据文本）"
                )
                evidence_sections.append(
                    f"{run.get('source', 'AI')} — {run_text}, confidence {confidence}\n{evidence_text}"
                )
        if evidence_sections:
            evidence_content = "\n\n".join(evidence_sections)
        else:
            evidence = review.get("evidence", [])
            if isinstance(evidence, list):
                evidence_content = "\n".join(f"• {line}" for line in evidence) or "（AI 未报告明显注入线索）"
            else:
                evidence_content = str(evidence)
        self.evidence_text.configure(state=tk.NORMAL)
        self.evidence_text.delete("1.0", tk.END)
        self.evidence_text.insert("1.0", evidence_content)
        self.evidence_text.configure(state=tk.DISABLED)

        human_review = record.get("human_review", {})
        if not isinstance(human_review, dict):
            human_review = {}
        decision = human_review.get("obvious_bug_clue")
        if decision is True:
            human_text = HUMAN_DECISION_LABELS[True]
        elif decision is False:
            human_text = HUMAN_DECISION_LABELS[False]
        elif decision == "uncertain":
            human_text = HUMAN_DECISION_LABELS["uncertain"]
        else:
            human_text = "未复核"
        self.human_summary_var.set(f"人工结论: {human_text}")
        self.update_progress()

    def set_human_decision(self, decision):
        record = self.records[self.current_index]
        previous_review = record.get("human_review")
        record["human_review"] = {
            "obvious_bug_clue": decision,
            "reviewed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        if not self.write_output():
            if previous_review is None:
                record.pop("human_review", None)
            else:
                record["human_review"] = previous_review
            return
        self.update_progress()
        if self.current_index < len(self.records) - 1:
            self.load_item(self.current_index + 1)
        else:
            self.load_item(self.current_index)
            messagebox.showinfo("候选复核完成", "当前候选队列已全部复核。")

    def write_output(self):
        try:
            save_json_atomic(self.output_path, self.all_records)
            self.root.title(f"Step6 AI 质量审核结果二次复核 — {self.output_path.name}")
            return True
        except OSError as error:
            messagebox.showerror("保存失败", f"无法写入复核结果文件:\n{error}")
            return False

    def update_progress(self):
        reviewed = sum(
            1
            for record in self.records
            if isinstance(record.get("human_review"), dict)
            and record["human_review"].get("obvious_bug_clue") is not None
        )
        self.progress_var.set(f"候选已复核 {reviewed}/{len(self.records)}")

    def next_item(self, event=None):
        if event is not None and isinstance(event.widget, (tk.Entry, tk.Text, ttk.Combobox)):
            return None
        if self.current_index < len(self.records) - 1:
            self.load_item(self.current_index + 1)
        return "break" if event is not None else None

    def prev_item(self, event=None):
        if event is not None and isinstance(event.widget, (tk.Entry, tk.Text, ttk.Combobox)):
            return None
        if self.current_index > 0:
            self.load_item(self.current_index - 1)
        return "break" if event is not None else None

    def jump_to_item(self):
        try:
            target = int(self.jump_var.get())
        except ValueError:
            messagebox.showerror("无效输入", "请输入有效的 0-based 索引。")
            return
        if not 0 <= target < len(self.records):
            messagebox.showerror("无效索引", f"请输入 0 到 {len(self.records) - 1} 之间的索引。")
            self.jump_var.set(str(self.current_index))
            return
        if target != self.current_index:
            self.load_item(target)

    def on_jump_return(self, event):
        self.jump_to_item()
        return "break"

    def on_closing(self):
        if not self.write_output():
            if not messagebox.askyesno("保存失败", "复核结果未能保存。仍要关闭窗口吗？"):
                return
        self.root.destroy()


def main():
    args = parse_args()
    input_paths = [Path(path).resolve() for path in args.input]
    queue_path = Path(args.queue).resolve()
    output_path = Path(args.output).resolve()
    try:
        if not queue_path.exists():
            for input_path in input_paths:
                if not input_path.exists():
                    raise FileNotFoundError(f"找不到 Step6 审核结果文件: {input_path}")
        root = tk.Tk()
        Step6ReviewApp(
            root,
            input_paths,
            queue_path,
            output_path,
            args.label_data,
            start_index=args.start_index,
        )
        root.mainloop()
    except (OSError, ValueError, json.JSONDecodeError) as error:
        messagebox.showerror("启动失败", str(error))


if __name__ == "__main__":
    main()
