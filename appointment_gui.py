import sys
from pathlib import Path
import time
import pandas as pd
from datetime import datetime
from PyQt6.QtWidgets import ( 
    QApplication, QWidget, QVBoxLayout, QPushButton, QFileDialog, QComboBox, QMessageBox, 
    QHBoxLayout, QLabel, QDateEdit, QCheckBox, QProgressBar, QTextEdit) 
from PyQt6.QtCore import QDate   

from task_handler_mixin import TaskHandlerMixin
from helper import clean_dataframe
from analyse_arv_refill_appointment import  run_analysis_worker 

class appointment_refill_app(QWidget, TaskHandlerMixin):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('CIHP ARV Refill Analysis Tool v1.0.0_06-2025')
        self.resize(400, 550)
        # Layouts
        main_layout = QVBoxLayout()
        file_layout = QHBoxLayout()
        config_layout = QHBoxLayout()
        run_clear_memory_buttons_layout = QHBoxLayout()
        # Add description
        self.required_label = QLabel(
                "NB:\n"
                "Both Eligibility and Current Quarter Excel line lists must have columns:\n"
                "'IP', 'State', 'FacilityName', 'DATIMCode', 'Pepid_datim', 'CurrentAge',\n"
                "'LastPickupDate', 'NextAppmt', & 'CurrentARTStatus_28Days'"
            )

        # ARV file picker  
        self.arv_eligible_button = QPushButton("Import ARV Eligible Refills Line list")
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setVisible(False)
        # Connect the valueChanged signal to update the color
        self.progress_bar.valueChanged.connect(self.update_progress_color)  
        # Log output
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        # Line List file picker
        self.cur_list_button = QPushButton("Import Current Quarter Line List")

        button_row = QHBoxLayout()
        button_row.addWidget(self.arv_eligible_button)  
        button_row.addWidget(self.cur_list_button)
                
        file_layout.addLayout(button_row)

        # Date picker
        self.date_label = QLabel("Select Report Timeline:")
        self.date_picker = QDateEdit()
        self.date_picker.setCalendarPopup(True)
        self.date_picker.setDate(QDate.currentDate())
        # Quarter dropdown
        self.qtr_label = QLabel("Select Quarter:")
        self.qtr_combo = QComboBox()
        self.qtr_combo.addItems(["1", "2", "3", "4"])
        # Year dropdown
        self.year_label = QLabel("Select FY:")
        self.year_combo = QComboBox()
        self.year_combo.addItems([str(y) for y in range(2000, 2101)])
        self.year_combo.setCurrentText(str(datetime.now().year))

        config_layout.addWidget(self.date_label)
        config_layout.addWidget(self.date_picker)
        config_layout.addWidget(self.qtr_label)
        config_layout.addWidget(self.qtr_combo)
        config_layout.addWidget(self.year_label)
        config_layout.addWidget(self.year_combo)

        # Run and Clear memory buttons
        self.run_button = QPushButton("Analyse and Export Data") 
        self.clear_memory_button = QPushButton("Clear data from memory")  
        # self.clear_memory_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)  # Makes button size fit text
        self.clear_memory_button.clicked.connect(self.ask_clear_memory)         

        button_row2 = QHBoxLayout()
        button_row2.addWidget(self.run_button)  
        button_row2.addWidget(self.clear_memory_button)                
        run_clear_memory_buttons_layout.addLayout(button_row2)
        
        # Export Options
        self.factype_export_label = QLabel("Select Export Chart Grouping (Facility Type = CSCC/GP if blank returns 'All' population type)")

        # Create checkboxes
        self.factype_checkbox = QCheckBox("Facility Type")
        self.state_checkbox = QCheckBox("State")
        self.surge_command_checkbox = QCheckBox("SurgeCommand")
        self.lga_checkbox = QCheckBox("LGA")
        self.facility_checkbox = QCheckBox("Facility (per State)")

        # List of all checkboxes for easy reference
        self.grouping_checkboxes = [
            self.factype_checkbox,
            self.state_checkbox,
            self.surge_command_checkbox,
            self.lga_checkbox,
            self.facility_checkbox
        ]

        # Connect state change logic
        for cb in self.grouping_checkboxes:
            cb.stateChanged.connect(self.on_grouping_checkbox_changed)

        # Layout: 2 checkboxes per row
        check_layout = QVBoxLayout()
        row1 = QHBoxLayout()
        row1.addWidget(self.factype_checkbox)
        row1.addWidget(self.state_checkbox)
        row2 = QHBoxLayout()
        row2.addWidget(self.surge_command_checkbox)
        row2.addWidget(self.lga_checkbox)
        row3 = QHBoxLayout()
        row3.addWidget(self.facility_checkbox)
        check_layout.addLayout(row1)
        check_layout.addLayout(row2)
        check_layout.addLayout(row3)

        # Assemble main layout 
        main_layout.addWidget(self.required_label)
        main_layout.addLayout(file_layout)       
        main_layout.addWidget(self.progress_bar)
        main_layout.addLayout(config_layout)
        # main_layout.addWidget(self.clear_memory_button)
        main_layout.addWidget(self.factype_export_label)
        main_layout.addLayout(check_layout)      
        main_layout.addLayout(run_clear_memory_buttons_layout)
        main_layout.addWidget(QLabel("Log Output:"))
        main_layout.addWidget(self.log_output)
        self.setLayout(main_layout)

        self.arv_eligible_button.clicked.connect(
            lambda: self.start_import(
                self.import_arv_eligible_list,
                "Select ARV Eligible Line List")
        )
        self.cur_list_button.clicked.connect(
            lambda: self.start_import(
                self.import_current_list,
                "Select Current Excel Line List")
        )

        self.run_button.clicked.connect(self.run_analysis)

        # Internal data
        self.eligible_file = pd.DataFrame()
        self.current_file = pd.DataFrame()
        self.df = pd.DataFrame()
        self.export_file = pd.DataFrame()
        self.base_export_dir = ""
        self.date_parse_errors = set()
        self.export_run = False  # Track if export was executed

    def on_grouping_checkbox_changed(self, state):
            sender = self.sender()
            if state:  # A checkbox was checked
                for cb in self.grouping_checkboxes:
                    if cb != sender:
                        cb.blockSignals(True)
                        cb.setChecked(False)
                        cb.blockSignals(False)
                        
    def update_progress_color(self, value):
            if value < 50:
                chunk_color = "red"
            elif value < 90:
                chunk_color = "orange"
            else:
                chunk_color = "#0077D7"   #"green"

            self.progress_bar.setStyleSheet(f"""
                QProgressBar {{
                    border: 1px solid lightgray;
                    border-radius: 5px;
                    text-align: right;
                    background-color: #f0f0f0;
                }}
                QProgressBar::chunk {{
                    background-color: {chunk_color};
                    width: 20px;
                }}
            """)

    def log(self, message):
        self.log_output.append(message)
    
    def start_import(self, import_function, dialog_title):
        # Prevent running multiple tasks at once
        if getattr(self, "_is_busy", False):
            QMessageBox.warning(self, "Import in Progress",
                "An import is already running. Please wait...")
            return

        # Select file (dialog title depends on which button was clicked!)
        file_path, _ = QFileDialog.getOpenFileName(
            self, dialog_title, "", "Excel Files (*.xlsx *.xls)")
        if not file_path:
            return

        # Confirmation
        reply = QMessageBox.question(
            self,
            "Confirm Import",
            f"You selected:\n\n{file_path}\n\nDo you want to import this file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )
        if reply != QMessageBox.StandardButton.Yes:
            self.log("❌ Import cancelled by user.")
            return

        # Progress UI
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        self._start_time = time.time()

        # Execute the correct import function
        self.run_with_wait_message("import", import_function, file_path)
 
    def import_arv_eligible_list(self, file_path, *, thread=None):
        for i in range(20, 90, 10):
            time.sleep(0.05)
            thread.progress.emit(i)
        try:
            start_time = time.time()
            # Load and clean
            self.eligible_file = pd.read_excel(file_path, na_values=[r'\\N'])
            thread.progress.emit(90)

            self.eligible_file = clean_dataframe(self.eligible_file)
            # Done
            thread.progress.emit(100)
            elapsed = (time.time() - start_time)

        except Exception as e:
            self.log(f"Import error: {str(e)}")
            QMessageBox.critical(self, "Import Error", str(e))

        finally:
            self.progress_bar.setVisible(False)

            self.imported_path = file_path
        return {"file_path": file_path, "elapsed_minutes": elapsed}
  
    def import_current_list(self, file_path, *, thread=None):
        for i in range(20, 90, 10):
            time.sleep(0.05)
            thread.progress.emit(i)
        try:
            start_time = time.time()
            # Load clean
            self.current_file = pd.read_excel(file_path, na_values=[r'\\N'])
            thread.progress.emit(90)

            self.current_file = clean_dataframe(self.current_file)
            # Save export folder
            self.base_export_dir = Path(file_path).parent / "Appointment Cascade Exports"
            # Done
            thread.progress.emit(100)
            elapsed = (time.time() - start_time) / 60

        except Exception as e:
            self.log(f"Import error: {str(e)}")
            QMessageBox.critical(self, "Import Error", str(e))

        finally:
            self.progress_bar.setVisible(False)

            self.imported_path = file_path
        return {"file_path": file_path, "elapsed_minutes": elapsed}    
    
    def determine_quarter_window(self, date):
        month = date.month
        if 10 <= month <= 12:
            return "Q1", (datetime(date.year, 10, 1), datetime(date.year, 12, 31))
        elif 1 <= month <= 3:
            return "Q2", (datetime(date.year, 1, 1), datetime(date.year, 3, 31))
        elif 4 <= month <= 6:
            return "Q3", (datetime(date.year, 4, 1), datetime(date.year, 6, 30))
        else:
            return "Q4", (datetime(date.year, 7, 1), datetime(date.year, 9, 30))
        
    def run_analysis(self):
        # Prevent running multiple tasks at once
        if getattr(self, "_is_busy", False):
            QMessageBox.warning(self, "Data Processing in Progress", "Please wait...")
            return
        
        if self.eligible_file.empty or self.current_file.empty:
            QMessageBox.warning(self, "Missing Files", "Please Import Both ARV Eligibility and Current Line Lists.")
            return
        try:
            report_date = self.date_picker.date().toPyDate()
            year = int(self.year_combo.currentText())
            qtr_selected = self.qtr_combo.currentText()

            qtr_map = {
                "1": (year - 1, 10, 1, year - 1, 12, 31),
                "2": (year, 1, 1, year, 3, 31),
                "3": (year, 4, 1, year, 6, 30),
                "4": (year, 7, 1, year, 9, 30),
            }

            start_y, start_m, start_d, end_y, end_m, end_d = qtr_map[qtr_selected]
            qtr_start = datetime(start_y, start_m, start_d).date()
            qtr_end = datetime(end_y, end_m, end_d).date()
            # Ensure report_date is within selected quarter range
            if not (qtr_start <= report_date <= qtr_end):
                QMessageBox.critical(
                    self,
                    "Invalid Report Date",
                    f"The selected report date does not fall within the selected quarter.\n\n"
                    f"Selected Quarter: {qtr_selected} {year}\n"
                    f"Period: {qtr_start.strftime('%Y-%m-%d')} to {qtr_end.strftime('%Y-%m-%d')}\n"
                    f"Selected Report Date: {report_date.strftime('%Y-%m-%d')}"
                )
                return

            export_groupings = []
            if self.state_checkbox.isChecked(): export_groupings.append("State")
            if self.surge_command_checkbox.isChecked(): export_groupings.append("SurgeCommand")
            if self.lga_checkbox.isChecked(): export_groupings.append("LGA")
            if self.facility_checkbox.isChecked(): export_groupings.append("FacilityName")
            if self.factype_checkbox.isChecked(): export_groupings.append("FacType")
            if not export_groupings:
                export_groupings.append("IP")
                QMessageBox.warning(self, "Warning", "No grouping selected. Defaulting to 'IP'.")

            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("Confirm Processing Details")
            msg.setText("Data Analysis Parameters")
            msg.setInformativeText(
                f"Current Report Date: {str(report_date)}\n"
                f"Quarter: {qtr_selected}\n"
                f"Quarter Start Date: {qtr_start.strftime('%Y-%m-%d')}\n"
                f"Quarter End Date: {qtr_end.strftime('%Y-%m-%d')}\n"
            )
            msg.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
            response = msg.exec()
            if response != QMessageBox.StandardButton.Ok:
                    self.log("Data Processing Cancelled.")
                    return    

            formatted_date = report_date.strftime("%#d %b %Y")

            # Progress UI
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(10)
            QApplication.processEvents()
            self._start_time = time.time()

            self.run_with_wait_message("ARV refill analysis", run_analysis_worker, self.eligible_file, self.current_file, pd.DataFrame(),
                            qtr_end, export_groupings, self.base_export_dir, formatted_date=formatted_date
            ) 
            
        except Exception as e:
            self.log(f"Error starting analysis: {e}")
            QMessageBox.critical(self, "Processing Error", str(e))          


    def ask_clear_memory(self):
        if not self.export_run:
            QMessageBox.information(
                self,
                "No Exports Yet",
                "You must complete exports before clearing data from memory."
            )
            return

        reply = QMessageBox.question(
            self,
            "Confirm Data Deletion",
            "Clear all data from memory after exports?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            attrs = ['df', 'eligible_file', 'current_file', 'export_file', 'merged_refills_list']
            for attr in attrs:
                if hasattr(self, attr):
                    setattr(self, attr, pd.DataFrame())
            self.export_run = False  # Reset the flag after clearing
            self.log("🧹 Cleared all data from memory.")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet("""
        QLabel, QTextEdit, QMessageBox {
            background-color: #1e1e1e;
            color: #ffffff;
            selection-background-color: #0078d7;
            padding: 4px;
            border-radius: 4px;
            border: none;
         }
        QPushButton {
            background-color: #00703f;
            color: #ffffff;
            font-weight: bold;
            border: none;
            padding: 4px;
            border-radius: 4px;
        }
    """)
    
    window = appointment_refill_app()
    window.show()
    sys.exit(app.exec())