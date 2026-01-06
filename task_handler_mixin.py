import os
import sys
import subprocess
from pathlib import Path
from PyQt6.QtWidgets import QMessageBox

from functools import partial
from thread_runner import ThreadRunner

class TaskHandlerMixin:
    def log(self, message):
        """Override in GUI class to update log_output"""
        raise NotImplementedError("Subclass must implement log()")    
    def run_with_wait_message(self, task_type, task_fn, *args, on_error=None, **kwargs): 
        if getattr(self, "_is_busy", False):
            QMessageBox.warning(self, "Task in Progress...", "Please wait for the current task to finish.")
            return
        self._is_busy = True       

        msg = QMessageBox(self)
        msg.setWindowTitle("Data currently processing")
        msg.setText("Please wait...")
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.setModal(True)
        # msg.show()

        self.runner = ThreadRunner(task_fn, *args, **kwargs)
        self.runner.progress.connect(self.progress_bar.setValue)
        self.runner.log.connect(self.log)

        def handle_error(err_msg):
            self._is_busy = False
            msg.close()
            self.progress_bar.setValue(0)
            if on_error:
                on_error(err_msg)
                self.log(f"Threading error: {err_msg}")
            else:
                QMessageBox.critical(self, "Error", err_msg)

        self.runner.error.connect(handle_error)         
        self.runner.finished.connect(partial(self.task_finished, mode=task_type)) 
        
        self.runner.start()
        self._is_busy = True
        self.log(f"{task_type} in progress...")

    
    """Mixin to handle common post-task UI updates after threaded operations."""
    def task_finished(self, result, mode="import"): 
        self._is_busy = False
        self.progress_bar.setVisible(False)

        if result is None:
            error_msg = "Worker returned no result (likely crashed)."
            self.log(f"❌ {error_msg}")
            QMessageBox.critical(self, "Unexpected Error", error_msg)
            return

        if isinstance(result, dict) and "error" in result:
            self.log(f"Processing failed: {result['error']}")
            QMessageBox.critical(self, "Error", result["error"])
            return

        # Handle errors BEFORE accessing result keys
        if "error" in result:
            self.log(f"Processing failed: {result['error']}")
            QMessageBox.critical(self, "Error", result["error"])
            return

        if mode == "import":
            self.log(f"Imported file: {result['file_path']}")
            self.log(f"Data import and date formatting took: {result['elapsed_minutes']:.2f} minutes")
            QMessageBox.information(self, 'Success',
                f'File imported successfully!\n'
                f'Data import and date formatting took: {result["elapsed_minutes"]:.2f} minutes')
        elif mode == "analysis":
            # assign results back to self
            for key, value in result.items():
                setattr(self, key, value)
            self.show_dataframe(self.curr_fac_summary_df)
            self.progress_bar.setValue(100)
            self.log(f"Analyzed Q{result['quarter']} FY {result['year']} data "
                    f"| Line list has {len(self.curr_fy_df)} rows")
            self.log(f"Data processing completed in {result['elapsed']:.2f} seconds")
    
            QMessageBox.information(
                self,'Data Processed Successfully',
                f"Processing completed in {result['elapsed']:.2f} seconds\n\n"
                f"Click OK to save outputs.")
            # Auto-trigger export dialog
            self.save_result()

        elif mode == "export":
            files_list = "\n".join(f"• {Path(p).name}" for p in result)
            export_dir = str(Path(result[0]).parent)
            self.progress_bar.setValue(100)    
            self._end_progress() 
            QMessageBox.information(
                self, 'Workbooks saved successfully',
                f'Files exported:\n\n{files_list}\n\nClick OK to open the folder.'
            )
            self.export_run = True

            # Open folder (main thread safe)
            try:
                if os.name == 'nt':
                    os.startfile(export_dir)
                elif os.name == 'posix':
                    subprocess.Popen(['xdg-open', export_dir])
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', export_dir])
            except Exception as e:
                self.log(f"⚠️ Failed to open folder: {e}")


        elif mode == "ARV refill analysis":
            if isinstance(result, dict):
                export_dir = result.get("export_dir")
                if not export_dir or not Path(export_dir).is_dir():
                    QMessageBox.warning(self, "Warning", "Export directory not available.")
                    return
                # Optional: build files_list from disk
                base_files = [f"• {p.name}" for p in Path(export_dir).iterdir() if p.is_file()]
                line_list_dir = Path(export_dir) / "line_list_and_raw_aggregates"
                line_list_files = []
                if line_list_dir.exists():
                    line_list_files = [f"  └─ {p.name}" for p in line_list_dir.iterdir() if p.is_file()]
                files_list = "\n".join(base_files + line_list_files)
            else:
                # Fallback if old-style list is returned
                files_list = "\n".join(f"• {Path(p).name}" for p in result)
                export_dir = str(Path(result[0]).parent)

            self.progress_bar.setValue(100)
            self.log(f"Data export completed in {result['elapsed']:.2f} seconds")
            QMessageBox.information(
                self, 'Workbooks saved successfully',
                f"Data export completed in {result['elapsed']:.2f} seconds\n\n"
                f'Files exported:\n\n{files_list}\n\nClick OK to open the folder.'
            )
            self.export_run = True

            # Open folder
            try:
                if os.name == 'nt':
                    os.startfile(export_dir)
                elif os.name == 'posix':
                    subprocess.Popen(['xdg-open', export_dir])
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', export_dir])
            except Exception as e:
                self.log(f"⚠️ Failed to open folder: {e}")    