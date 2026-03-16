from pathlib import Path
import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from PIL import Image, ImageTk

from desktop_ui_support import (
    BASE_DIR,
    BATCH_OUTPUT_DIR,
    DEFAULT_IMAGE_PATH,
    OUTPUT_PATH,
    build_batch_insights_text,
    build_recent_history_entry,
    build_recent_history_preview,
    build_summary_from_parsed_data,
    derive_filter_options,
    filter_ingredient_metadata,
    format_recent_history_label,
    get_batch_output_path,
    list_supported_images,
    load_recent_history,
    run_parser_for_image,
    save_recent_history,
)


class LabelReaderUI:

    def __init__(self, root):
        self.root = root
        self.root.title("DIY Product Ingredients Reader")
        self.root.geometry("900x700")

        self.selected_image = tk.StringVar(value=str(DEFAULT_IMAGE_PATH))
        self.status_text = tk.StringVar(value="Ready. Choose an image or use the sample label.")
        self.json_path_text = tk.StringVar(value="JSON output: not generated yet")
        self.category_filter_var = tk.StringVar(value="All Categories")
        self.risk_filter_var = tk.StringVar(value="All Risk Flags")
        self.ingredient_detail_var = tk.StringVar(value="Select ingredient")
        self.preview_photo = None
        self.current_output_path = None
        self.current_parsed_data = None
        self.current_summary_text = ""
        self.recent_history = []
        self.current_batch_results = []
        self.section_widgets = {}

        self.build_layout()
        self.load_recent_history()
        self.update_recent_history_list()
        self.clear_structured_sections()
        self.load_preview(self.selected_image.get(), show_error=False)

    def build_layout(self):
        frame = tk.Frame(self.root, padx=12, pady=12)
        frame.pack(fill="both", expand=True)

        title = tk.Label(
            frame,
            text="DIY Product Ingredients Reader",
            font=("Segoe UI", 14, "bold")
        )
        title.pack(anchor="w")

        path_frame = tk.Frame(frame)
        path_frame.pack(fill="x", pady=(12, 8))

        path_label = tk.Label(path_frame, text="Selected image:")
        path_label.pack(anchor="w")

        entry_row = tk.Frame(path_frame)
        entry_row.pack(fill="x")

        path_entry = tk.Entry(
            entry_row,
            textvariable=self.selected_image
        )
        path_entry.pack(fill="x", side="left", expand=True, padx=(0, 8))

        browse_button = tk.Button(
            entry_row,
            text="Choose Image",
            command=self.choose_image
        )
        browse_button.pack(side="right")

        button_frame = tk.Frame(frame)
        button_frame.pack(fill="x", pady=(0, 8))

        run_button = tk.Button(
            button_frame,
            text="Run Parser",
            command=self.run_parser
        )
        run_button.pack(side="left")

        batch_files_button = tk.Button(
            button_frame,
            text="Choose Multiple Images",
            command=self.choose_multiple_images
        )
        batch_files_button.pack(side="left", padx=(8, 0))

        batch_folder_button = tk.Button(
            button_frame,
            text="Choose Folder",
            command=self.choose_folder
        )
        batch_folder_button.pack(side="left", padx=(8, 0))

        clear_button = tk.Button(
            button_frame,
            text="Clear",
            command=self.clear_output
        )
        clear_button.pack(side="left", padx=(8, 0))

        self.copy_button = tk.Button(
            button_frame,
            text="Copy Results",
            command=self.copy_results,
            state="disabled"
        )
        self.copy_button.pack(side="left", padx=(8, 0))

        self.open_json_button = tk.Button(
            button_frame,
            text="Open JSON",
            command=self.open_json,
            state="disabled"
        )
        self.open_json_button.pack(side="left", padx=(8, 0))

        self.save_summary_button = tk.Button(
            button_frame,
            text="Save Summary As...",
            command=self.save_summary_as,
            state="disabled"
        )
        self.save_summary_button.pack(side="left", padx=(8, 0))

        self.save_json_button = tk.Button(
            button_frame,
            text="Save JSON As...",
            command=self.save_json_as,
            state="disabled"
        )
        self.save_json_button.pack(side="left", padx=(8, 0))

        history_frame = tk.LabelFrame(frame, text="Recent Scan History", padx=8, pady=6)
        history_frame.pack(fill="x", pady=(0, 8))

        history_controls = tk.Frame(history_frame)
        history_controls.pack(fill="x")

        self.history_listbox = tk.Listbox(history_controls, height=4, exportselection=False)
        self.history_listbox.pack(side="left", fill="x", expand=True)

        history_buttons = tk.Frame(history_controls)
        history_buttons.pack(side="left", padx=(8, 0))

        load_recent_button = tk.Button(
            history_buttons,
            text="Load Selected Recent",
            command=self.load_selected_recent
        )
        load_recent_button.pack(fill="x")

        preview_recent_button = tk.Button(
            history_buttons,
            text="Preview Recent",
            command=self.preview_selected_recent
        )
        preview_recent_button.pack(fill="x", pady=(6, 0))

        filter_frame = tk.LabelFrame(frame, text="Display Filters", padx=8, pady=6)
        filter_frame.pack(fill="x", pady=(0, 8))

        tk.Label(filter_frame, text="Category:").pack(side="left")
        self.category_filter_menu = ttk.Combobox(
            filter_frame,
            textvariable=self.category_filter_var,
            state="readonly",
            width=22,
            values=["All Categories"]
        )
        self.category_filter_menu.pack(side="left", padx=(4, 8))
        self.category_filter_menu.bind("<<ComboboxSelected>>", lambda _event: self.apply_filters())

        tk.Label(filter_frame, text="Risk Flag:").pack(side="left")
        self.risk_filter_menu = ttk.Combobox(
            filter_frame,
            textvariable=self.risk_filter_var,
            state="readonly",
            width=22,
            values=["All Risk Flags"]
        )
        self.risk_filter_menu.pack(side="left", padx=(4, 8))
        self.risk_filter_menu.bind("<<ComboboxSelected>>", lambda _event: self.apply_filters())

        clear_filters_button = tk.Button(
            filter_frame,
            text="Clear Filters",
            command=self.clear_filters
        )
        clear_filters_button.pack(side="left")

        ingredient_tool_frame = tk.LabelFrame(frame, text="Ingredient Detail", padx=8, pady=6)
        ingredient_tool_frame.pack(fill="x", pady=(0, 8))

        self.ingredient_detail_menu = ttk.Combobox(
            ingredient_tool_frame,
            textvariable=self.ingredient_detail_var,
            state="readonly",
            width=40,
            values=["Select ingredient"]
        )
        self.ingredient_detail_menu.pack(side="left", padx=(0, 8))

        view_ingredient_button = tk.Button(
            ingredient_tool_frame,
            text="View Ingredient",
            command=self.show_selected_ingredient_details
        )
        view_ingredient_button.pack(side="left")

        status_label = tk.Label(
            frame,
            textvariable=self.status_text,
            anchor="w",
            justify="left",
            fg="navy"
        )
        status_label.pack(fill="x", pady=(0, 8))

        json_label = tk.Label(
            frame,
            textvariable=self.json_path_text,
            anchor="w",
            justify="left"
        )
        json_label.pack(fill="x", pady=(0, 8))

        preview_label = tk.Label(frame, text="Image preview:")
        preview_label.pack(anchor="w")

        self.preview_panel = tk.Label(
            frame,
            text="No image preview available.",
            anchor="center",
            justify="center",
            relief="sunken",
            bg="#f4f4f4",
            width=60,
            height=16
        )
        self.preview_panel.pack(fill="x", pady=(0, 8))

        self.output_text = scrolledtext.ScrolledText(
            frame,
            wrap="word",
            font=("Consolas", 10)
        )
        self.output_text.pack(fill="both", expand=True)

        sections_frame = tk.Frame(frame)
        sections_frame.pack(fill="both", expand=True, pady=(8, 0))

        self.add_section(sections_frame, "Ingredients", "ingredients")
        self.add_section(sections_frame, "Ingredient Details", "ingredient_details")
        self.add_section(sections_frame, "Nutrition", "nutrition")
        self.add_section(sections_frame, "Risk Summary", "risk_summary")
        self.add_section(sections_frame, "DIY Suggestion", "diy_suggestion")
        self.add_section(sections_frame, "Parser Warnings", "parser_warnings")
        self.add_section(sections_frame, "Batch Summary", "batch_summary")
        self.add_section(sections_frame, "Batch Insights", "batch_insights")

    def choose_image(self):
        file_path = filedialog.askopenfilename(
            title="Select label image",
            initialdir=str(BASE_DIR),
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("All files", "*.*")
            ]
        )

        if file_path:
            self.selected_image.set(file_path)
            if self.load_preview(file_path):
                self.status_text.set("Image selected. Ready to parse.")
                self.json_path_text.set("JSON output: will be saved to output/parsed_label.json")

    def choose_multiple_images(self):
        file_paths = filedialog.askopenfilenames(
            title="Select label images",
            initialdir=str(BASE_DIR),
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("All files", "*.*")
            ]
        )

        if file_paths:
            self.run_batch_processing([Path(path) for path in file_paths])

    def choose_folder(self):
        folder_path = filedialog.askdirectory(
            title="Select folder containing label images",
            initialdir=str(BASE_DIR)
        )

        if not folder_path:
            return

        image_paths = list_supported_images(folder_path)

        if not image_paths:
            messagebox.showerror("No images found", "No supported image files were found in that folder.")
            self.status_text.set("Error: selected folder had no supported images.")
            return

        self.run_batch_processing(image_paths)

    def run_parser(self):
        image_path = self.selected_image.get().strip()

        if not image_path:
            messagebox.showerror("Missing image", "Choose an image file first.")
            self.status_text.set("Error: no image selected.")
            return

        try:
            summary_text, parsed_data, output_path = self.process_single_image(
                image_path,
                OUTPUT_PATH
            )
        except Exception as exc:
            self.handle_parse_error(exc)
            return

        self.display_parsed_result(
            summary_text,
            parsed_data,
            output_path,
            Path(image_path),
            add_to_history=True
        )
        self.set_section_text("batch_summary", "No batch results yet.")
        self.status_text.set("Success: parsing complete.")

    def clear_output(self):
        self.selected_image.set("")
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert(tk.END, "Choose an image file, then click Run Parser.\n")
        self.status_text.set("Cleared. Choose an image to run the parser.")
        self.json_path_text.set("JSON output: not generated yet")
        self.current_output_path = None
        self.current_parsed_data = None
        self.current_summary_text = ""
        self.current_batch_results = []
        self.copy_button.configure(state="disabled")
        self.open_json_button.configure(state="disabled")
        self.save_summary_button.configure(state="disabled")
        self.save_json_button.configure(state="disabled")
        self.clear_preview()
        self.clear_structured_sections()
        self.ingredient_detail_menu["values"] = ["Select ingredient"]
        self.ingredient_detail_var.set("Select ingredient")
        self.clear_filters()

    def copy_results(self):
        summary_text = self.output_text.get("1.0", tk.END).strip()

        if not summary_text or summary_text == "Choose an image file, then click Run Parser.":
            self.status_text.set("Error: no results available to copy.")
            return

        self.root.clipboard_clear()
        self.root.clipboard_append(summary_text)
        self.root.update()
        self.status_text.set("Success: results copied to clipboard.")

    def open_json(self):
        if not self.current_output_path or not self.current_output_path.exists():
            messagebox.showerror("JSON not found", "No JSON result is available to open yet.")
            self.status_text.set("Error: JSON file not available.")
            self.open_json_button.configure(state="disabled")
            return

        os.startfile(self.current_output_path)
        self.status_text.set(f"Opened JSON: {self.current_output_path}")

    def save_summary_as(self):
        summary_text = self.output_text.get("1.0", tk.END).strip()

        if not summary_text or summary_text == "Choose an image file, then click Run Parser.":
            messagebox.showerror("No results", "No parsed summary is available to save yet.")
            self.status_text.set("Error: no summary available to save.")
            self.save_summary_button.configure(state="disabled")
            return

        file_path = filedialog.asksaveasfilename(
            title="Save summary as",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )

        if not file_path:
            return

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(summary_text)

        self.status_text.set(f"Summary saved to {file_path}")

    def save_json_as(self):
        if not self.current_parsed_data:
            messagebox.showerror("No results", "No structured parser output is available to save yet.")
            self.status_text.set("Error: no JSON data available to save.")
            self.save_json_button.configure(state="disabled")
            return

        file_path = filedialog.asksaveasfilename(
            title="Save JSON as",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )

        if not file_path:
            return

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(self.current_parsed_data, f, indent=2)

        self.status_text.set(f"JSON saved to {file_path}")

    def load_preview(self, image_path, show_error=True):
        image_path = Path(image_path)

        if not image_path.exists():
            self.clear_preview()
            if show_error:
                messagebox.showerror("Preview error", f"Image file not found: {image_path}")
                self.status_text.set("Error: selected image was not found.")
            return False

        try:
            with Image.open(image_path) as img:
                preview_image = img.copy()
        except Exception as exc:
            self.clear_preview()
            if show_error:
                messagebox.showerror("Preview error", f"Could not open image: {exc}")
                self.status_text.set("Error: could not load image preview.")
            return False

        preview_image.thumbnail((700, 260))
        self.preview_photo = ImageTk.PhotoImage(preview_image)
        self.preview_panel.configure(
            image=self.preview_photo,
            text=""
        )
        return True

    def clear_preview(self):
        self.preview_photo = None
        self.preview_panel.configure(
            image="",
            text="No image preview available."
        )

    def process_single_image(self, image_path, output_path):
        return run_parser_for_image(image_path, output_path=output_path)

    def handle_parse_error(self, exc):
        messagebox.showerror("Parser error", str(exc))
        self.status_text.set("Error: parsing failed.")
        self.json_path_text.set("JSON output: not generated")
        self.current_output_path = None
        self.current_parsed_data = None
        self.current_summary_text = ""
        self.copy_button.configure(state="disabled")
        self.open_json_button.configure(state="disabled")
        self.save_summary_button.configure(state="disabled")
        self.save_json_button.configure(state="disabled")

    def display_parsed_result(self, summary_text, parsed_data, output_path, image_path, add_to_history):
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert(tk.END, summary_text)
        self.current_summary_text = summary_text
        self.current_parsed_data = parsed_data
        self.current_output_path = Path(output_path)
        self.selected_image.set(str(image_path))
        self.json_path_text.set(f"JSON output: {output_path}")
        self.copy_button.configure(state="normal")
        self.open_json_button.configure(state="normal")
        self.save_summary_button.configure(state="normal")
        self.save_json_button.configure(state="normal")
        self.load_preview(image_path, show_error=False)
        self.refresh_filter_options(parsed_data)
        self.refresh_ingredient_detail_options(parsed_data)
        self.update_structured_sections(parsed_data)

        if add_to_history:
            self.add_recent_history_entry(image_path, output_path, parsed_data)

    def run_batch_processing(self, image_paths):
        BATCH_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        batch_lines = []
        last_success = None
        success_count = 0
        failure_count = 0
        batch_results = []

        for image_path in image_paths:
            output_path = get_batch_output_path(image_path)

            try:
                summary_text, parsed_data, saved_output_path = self.process_single_image(
                    image_path,
                    output_path
                )
            except Exception as exc:
                failure_count += 1
                batch_lines.append(f"{image_path.name}: FAILED ({exc})")
                batch_results.append({
                    "image_path": str(image_path),
                    "success": False,
                    "error": str(exc)
                })
                continue

            success_count += 1
            last_success = (summary_text, parsed_data, saved_output_path, image_path)
            self.add_recent_history_entry(image_path, saved_output_path, parsed_data)
            batch_results.append({
                "image_path": str(image_path),
                "success": True,
                "parsed_data": parsed_data,
                "output_path": str(saved_output_path)
            })
            batch_lines.append(
                f"{image_path.name}: OK | ingredients={len(parsed_data.get('detected_ingredients', []))} "
                f"| warnings={len(parsed_data.get('parser_warnings', []))}"
            )

        batch_summary_text = (
            f"Processed {len(image_paths)} file(s): "
            f"{success_count} succeeded, {failure_count} failed.\n\n"
            + "\n".join(batch_lines)
        )
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert(tk.END, batch_summary_text)
        self.current_summary_text = batch_summary_text
        self.set_section_text("batch_summary", batch_summary_text)
        self.current_batch_results = batch_results
        self.set_section_text("batch_insights", build_batch_insights_text(batch_results))

        if last_success:
            summary_text, parsed_data, saved_output_path, image_path = last_success
            self.current_parsed_data = parsed_data
            self.current_output_path = Path(saved_output_path)
            self.selected_image.set(str(image_path))
            self.json_path_text.set(f"Last batch JSON output: {saved_output_path}")
            self.copy_button.configure(state="normal")
            self.open_json_button.configure(state="normal")
            self.save_summary_button.configure(state="normal")
            self.save_json_button.configure(state="normal")
            self.load_preview(image_path, show_error=False)
            self.refresh_filter_options(parsed_data)
            self.update_structured_sections(parsed_data)
            self.status_text.set(
                f"Batch complete. {success_count} succeeded, {failure_count} failed."
            )
        else:
            self.current_parsed_data = None
            self.current_output_path = None
            self.copy_button.configure(state="normal")
            self.open_json_button.configure(state="disabled")
            self.save_summary_button.configure(state="normal")
            self.save_json_button.configure(state="disabled")
            self.status_text.set("Batch complete, but no files parsed successfully.")
            self.json_path_text.set("JSON output: no successful batch output")

    def load_recent_history(self):
        self.recent_history = load_recent_history()

    def save_recent_history(self):
        save_recent_history(self.recent_history)

    def add_recent_history_entry(self, image_path, output_path, parsed_data):
        entry = build_recent_history_entry(image_path, output_path, parsed_data)

        self.recent_history = [
            item for item in self.recent_history
            if item.get("image_path") != entry["image_path"]
        ]
        self.recent_history.insert(0, entry)
        self.recent_history = self.recent_history[:10]
        self.save_recent_history()
        self.update_recent_history_list()

    def update_recent_history_list(self):
        self.history_listbox.delete(0, tk.END)

        for entry in self.recent_history:
            self.history_listbox.insert(tk.END, format_recent_history_label(entry))

    def preview_selected_recent(self):
        selection = self.history_listbox.curselection()

        if not selection:
            self.status_text.set("Error: no recent scan selected.")
            return

        entry = self.recent_history[selection[0]]
        image_path = Path(entry.get("image_path", ""))
        json_path = Path(entry.get("json_path", ""))

        preview_text = build_recent_history_preview(entry)
        preview_text += "\n\n"
        preview_text += f"Image exists: {'yes' if image_path.exists() else 'no'}\n"
        preview_text += f"JSON exists: {'yes' if json_path.exists() else 'no'}"

        self.show_popup_window("Recent Scan Preview", preview_text)

    def load_selected_recent(self):
        selection = self.history_listbox.curselection()

        if not selection:
            self.status_text.set("Error: no recent scan selected.")
            return

        entry = self.recent_history[selection[0]]
        image_path = Path(entry.get("image_path", ""))
        json_path = Path(entry.get("json_path", ""))

        if json_path.exists():
            with json_path.open("r", encoding="utf-8") as f:
                parsed_data = json.load(f)
            summary_text = build_summary_from_parsed_data(parsed_data, json_path)
            self.display_parsed_result(
                summary_text,
                parsed_data,
                json_path,
                image_path,
                add_to_history=False
            )
            self.status_text.set("Loaded recent scan from saved JSON.")
            return

        if image_path.exists():
            try:
                summary_text, parsed_data, output_path = self.process_single_image(
                    image_path,
                    OUTPUT_PATH
                )
            except Exception as exc:
                self.handle_parse_error(exc)
                return

            self.display_parsed_result(
                summary_text,
                parsed_data,
                output_path,
                image_path,
                add_to_history=True
            )
            self.status_text.set("Reloaded recent scan by re-running the parser.")
            return

        messagebox.showerror(
            "Recent scan unavailable",
            "The saved JSON and original image for this recent scan are both missing."
        )
        self.status_text.set("Error: selected recent scan files are missing.")

    def add_section(self, parent, title, key):
        section_frame = tk.LabelFrame(parent, text=title, padx=8, pady=6)
        section_frame.pack(fill="x", pady=(0, 8))

        text_widget = tk.Text(
            section_frame,
            height=4,
            wrap="word",
            font=("Segoe UI", 9)
        )
        text_widget.pack(fill="x")
        text_widget.configure(state="disabled")

        self.section_widgets[key] = text_widget

    def show_popup_window(self, title, body_text):
        popup = tk.Toplevel(self.root)
        popup.title(title)
        popup.geometry("520x360")

        text_widget = scrolledtext.ScrolledText(
            popup,
            wrap="word",
            font=("Segoe UI", 9)
        )
        text_widget.pack(fill="both", expand=True, padx=10, pady=10)
        text_widget.insert(tk.END, body_text)
        text_widget.configure(state="disabled")

    def refresh_ingredient_detail_options(self, parsed_data):
        ingredients = parsed_data.get("detected_ingredients", [])
        values = ["Select ingredient"] + ingredients
        self.ingredient_detail_menu["values"] = values
        self.ingredient_detail_var.set("Select ingredient")

    def get_current_ingredient_record(self, ingredient_name):
        if not self.current_parsed_data:
            return None

        metadata_by_name = {
            item["ingredient"]: item
            for item in self.current_parsed_data.get("ingredient_metadata", [])
        }
        confidence_by_name = {
            item["ingredient"]: item
            for item in self.current_parsed_data.get("ingredient_confidence", [])
        }

        return {
            "ingredient": ingredient_name,
            "metadata": metadata_by_name.get(ingredient_name, {}),
            "confidence": confidence_by_name.get(ingredient_name, {})
        }

    def show_selected_ingredient_details(self):
        ingredient_name = self.ingredient_detail_var.get()

        if not self.current_parsed_data or ingredient_name == "Select ingredient":
            self.status_text.set("Error: no ingredient selected for detail view.")
            return

        ingredient_record = self.get_current_ingredient_record(ingredient_name)
        metadata = ingredient_record.get("metadata", {}) if ingredient_record else {}
        confidence = ingredient_record.get("confidence", {}) if ingredient_record else {}

        lines = [
            f"Ingredient: {ingredient_name}",
            f"Confidence: {confidence.get('confidence', 'unknown')}",
            f"Score: {confidence.get('score', 'n/a')}",
            f"Category: {metadata.get('category', 'n/a')}",
            f"Explanation: {metadata.get('explanation', 'No metadata available.')}",
            f"Risk Flags: {', '.join(metadata.get('risk_flags', [])) or 'none'}"
        ]

        self.show_popup_window(
            f"Ingredient Detail - {ingredient_name}",
            "\n".join(lines)
        )

    def set_section_text(self, key, text):
        widget = self.section_widgets[key]
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, text)
        widget.configure(state="disabled")

    def clear_structured_sections(self):
        empty_sections = {
            "ingredients": "No ingredients detected.",
            "ingredient_details": "No ingredient details available.",
            "nutrition": "No nutrition data found.",
            "risk_summary": "No ingredient risks detected.",
            "diy_suggestion": "No DIY suggestion available.",
            "parser_warnings": "No parser warnings.",
            "batch_summary": "No batch results yet.",
            "batch_insights": "No batch insights yet."
        }

        for key, text in empty_sections.items():
            self.set_section_text(key, text)

    def clear_filters(self):
        self.category_filter_var.set("All Categories")
        self.risk_filter_var.set("All Risk Flags")
        if self.current_parsed_data:
            self.update_structured_sections(self.current_parsed_data)

    def refresh_filter_options(self, parsed_data):
        categories, risk_flags = derive_filter_options(parsed_data)

        category_values = ["All Categories"] + categories
        risk_values = ["All Risk Flags"] + risk_flags

        self.category_filter_menu["values"] = category_values
        self.risk_filter_menu["values"] = risk_values

        if self.category_filter_var.get() not in category_values:
            self.category_filter_var.set("All Categories")
        if self.risk_filter_var.get() not in risk_values:
            self.risk_filter_var.set("All Risk Flags")

    def get_filtered_ingredient_metadata(self, parsed_data):
        return filter_ingredient_metadata(
            parsed_data,
            self.category_filter_var.get(),
            self.risk_filter_var.get()
        )

    def apply_filters(self):
        if self.current_parsed_data:
            self.update_structured_sections(self.current_parsed_data)

    def update_structured_sections(self, parsed_data):
        filters_active = (
            self.category_filter_var.get() != "All Categories"
            or self.risk_filter_var.get() != "All Risk Flags"
        )
        ingredient_metadata = self.get_filtered_ingredient_metadata(parsed_data)
        if filters_active:
            ingredients = [item["ingredient"] for item in ingredient_metadata]
        else:
            ingredients = parsed_data.get("detected_ingredients", [])
        nutrition = parsed_data.get("extracted_nutrition", {})
        if filters_active:
            risk_summary = {}
            for item in ingredient_metadata:
                for risk_flag in item.get("risk_flags", []):
                    risk_summary.setdefault(risk_flag, [])
                    if item["ingredient"] not in risk_summary[risk_flag]:
                        risk_summary[risk_flag].append(item["ingredient"])
        else:
            risk_summary = parsed_data.get("risk_summary", {})
        diy_suggestion = parsed_data.get("diy_suggestion", {})
        parser_warnings = parsed_data.get("parser_warnings", [])

        ingredients_text = "\n".join(f"- {ingredient}" for ingredient in ingredients)
        self.set_section_text(
            "ingredients",
            ingredients_text or "No ingredients detected."
        )

        if ingredient_metadata:
            detail_lines = []
            for item in ingredient_metadata:
                detail_lines.append(f"{item['ingredient']}:")
                detail_lines.append(f"  category: {item.get('category') or 'n/a'}")
                detail_lines.append(f"  explanation: {item.get('explanation') or 'n/a'}")
                flags = item.get("risk_flags") or []
                detail_lines.append(f"  risk flags: {', '.join(flags) if flags else 'none'}")
            ingredient_details_text = "\n".join(detail_lines)
        else:
            ingredient_details_text = "No ingredient details available."
        self.set_section_text("ingredient_details", ingredient_details_text)

        nutrition_text = "\n".join(f"- {key}: {value}" for key, value in nutrition.items())
        self.set_section_text(
            "nutrition",
            nutrition_text or "No nutrition data found."
        )

        risk_text = "\n".join(
            f"- {risk}: {', '.join(items)}"
            for risk, items in risk_summary.items()
        )
        self.set_section_text(
            "risk_summary",
            risk_text or "No ingredient risks detected."
        )

        if diy_suggestion:
            diy_lines = [
                f"likely product type: {diy_suggestion.get('likely_product_type', 'unknown')}"
            ]
            roles = diy_suggestion.get("likely_component_roles", {})
            if roles:
                diy_lines.append("likely component roles:")
                for role, items in roles.items():
                    diy_lines.append(f"- {role}: {', '.join(items)}")
            else:
                diy_lines.append("likely component roles: none inferred")

            notes = diy_suggestion.get("diy_notes", [])
            if notes:
                diy_lines.append("diy notes:")
                for note in notes:
                    diy_lines.append(f"- {note}")
            diy_text = "\n".join(diy_lines)
        else:
            diy_text = "No DIY suggestion available."
        self.set_section_text("diy_suggestion", diy_text)

        warnings_text = "\n".join(f"- {warning}" for warning in parser_warnings)
        self.set_section_text(
            "parser_warnings",
            warnings_text or "No parser warnings."
        )


def main():
    root = tk.Tk()
    app = LabelReaderUI(root)
    app.output_text.insert(
        tk.END,
        "Choose an image file, then click Run Parser.\n"
    )
    root.mainloop()


if __name__ == "__main__":
    main()
