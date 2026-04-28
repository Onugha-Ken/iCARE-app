import os, sys
import subprocess
from pathlib import Path
import time
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from math import ceil
import string
from collections import Counter
import traceback
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QFileDialog, QComboBox, QTableView, QMessageBox, 
    QHBoxLayout, QLabel, QSpinBox, QDateEdit, QCheckBox, QProgressBar, QTextEdit
)
from PyQt6.QtGui import QStandardItemModel, QStandardItem, QIcon
from PyQt6.QtCore import Qt, QDate, QTimer

from functools import partial

from threading import Thread

from thread_runner import ThreadRunner

from task_handler_mixin import TaskHandlerMixin
from helper import clean_dataframe
from analyse_radet_data import process_data_task

def resource_path(relative_path):
    """Get absolute path to resource (compatible with PyInstaller)"""
    base_path = getattr(sys, '_MEIPASS', os.path.abspath("."))
    
    # If logo not found in 'assets/', try '_internal/assets/'
    full_path = os.path.join(base_path, relative_path)
    if not os.path.exists(full_path) and relative_path.startswith("assets/"):
        alt_path = os.path.join(base_path, "_internal", relative_path)
        if os.path.exists(alt_path):
            return alt_path
    return full_path

class RADET_app(QWidget, TaskHandlerMixin):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon(resource_path("assets/radet_gui_icon.ico")))
        # self.setWindowIcon(QIcon("assets/radet_gui_icon.ico"))  
        # self.setWindowTitle('CIHP NMRS Indicator Processor v1.0.0_05-2025')
        self.resize(500, 600)

        self.layout = QVBoxLayout()
        self.setLayout(self.layout)

        # UI Elements 
        self.import_button = QPushButton('Import Appended CIHP NMRS Excel Line list')
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setVisible(False)

        # Log output
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)

        # Previous Quarter and Year
        self.prev_quarter_combo = QComboBox()
        self.prev_quarter_combo.addItems(['Select Previous Quarter', 'Q1', 'Q2', 'Q3', 'Q4'])
        self.prev_year_spin = QSpinBox()
        self.prev_year_spin.setRange(2000, 2100)
        self.prev_year_spin.setValue(datetime.now().year)

        # Current Date Picker
        self.curr_date_picker = QDateEdit()
        self.curr_date_picker.setDate(QDate.currentDate())
        self.curr_date_picker.setCalendarPopup(True)

        # Export Checkbox
        self.tx_new_checkbox = QCheckBox("TX_NEW Line list")
        self.tx_new_checkbox.setChecked(False)

        self.iit_checkbox = QCheckBox("IIT Line list")
        self.iit_checkbox.setChecked(False)

        self.rtt_checkbox = QCheckBox("TX_RTT Line list")
        self.rtt_checkbox.setChecked(False)        

        self.vl_awaiting_checkbox = QCheckBox("VL Awaiting Result LL")
        self.vl_awaiting_checkbox.setChecked(False)

        self.vl_not_bled_checkbox = QCheckBox("VL Eligible Not Bled LL")
        self.vl_not_bled_checkbox.setChecked(False)

        self.pbfw_checkbox = QCheckBox("PBFW Line list")
        self.pbfw_checkbox.setChecked(False)   

        self.state_sum_checkbox = QCheckBox("State Summary")
        self.state_sum_checkbox.setChecked(False)

        self.ip_sum_checkbox = QCheckBox("IP Summary")
        self.ip_sum_checkbox.setChecked(False)

        self.ip_age_sum_checkbox = QCheckBox("IP Age Band Summary")
        self.ip_age_sum_checkbox.setChecked(False)

        self.state_age_sum_checkbox = QCheckBox("State Age Band Summary")
        self.state_age_sum_checkbox.setChecked(False)

        self.vlc_fac_checkbox = QCheckBox("Facility VL Cascade")
        self.vlc_fac_checkbox.setChecked(False)

        self.vlc_state_checkbox = QCheckBox("State VL Cascade")
        self.vlc_state_checkbox.setChecked(False)

        # Clear Memory After Export
        self.clear_memory_button = QPushButton("Clear data from memory")  
        self.process_button = QPushButton('Process and Export Data') 
        self.table_view = QTableView()

        # Layouts
        self.layout.addWidget(self.import_button)
        self.layout.addWidget(self.progress_bar)

        prev_layout = QHBoxLayout()
        prev_layout.addWidget(QLabel('Previous Quarter:'))
        prev_layout.addWidget(self.prev_quarter_combo)
        prev_layout.addWidget(QLabel('Previous Quarter FY:'))
        prev_layout.addWidget(self.prev_year_spin)
        self.layout.addLayout(prev_layout)

        curr_layout = QHBoxLayout()
        curr_layout.addWidget(QLabel('Current Line List Date:'))
        curr_layout.addWidget(self.curr_date_picker)
        self.layout.addLayout(curr_layout)        
        # self.layout.addWidget(self.clear_memory_checkbox)
       
        # Layout: 2 checkboxes per row
        check_layout = QVBoxLayout()
        row1 = QHBoxLayout()
        row1.addWidget(self.vlc_fac_checkbox)
        row1.addWidget(self.vlc_state_checkbox)  
        row1.addWidget(self.state_sum_checkbox)      
        row2 = QHBoxLayout()        
        row2.addWidget(self.ip_age_sum_checkbox)
        row2.addWidget(self.state_age_sum_checkbox)
        row2.addWidget(self.ip_sum_checkbox)
        row3 = QHBoxLayout()
        row3.addWidget(self.vl_awaiting_checkbox)
        row3.addWidget(self.vl_not_bled_checkbox)
        row3.addWidget(self.rtt_checkbox)
        row4 = QHBoxLayout()
        row4.addWidget(self.iit_checkbox)
        row4.addWidget(self.tx_new_checkbox)
        row4.addWidget(self.pbfw_checkbox)               
                
        check_layout.addLayout(row1)
        check_layout.addLayout(row2)
        check_layout.addLayout(row3)
        check_layout.addLayout(row4)

        self.layout.addLayout(check_layout)

        run_clear_memory_buttons_layout = QHBoxLayout()
        button_row = QHBoxLayout()
        button_row.addWidget(self.process_button)  
        button_row.addWidget(self.clear_memory_button)                
        run_clear_memory_buttons_layout.addLayout(button_row)
        self.layout.addLayout(run_clear_memory_buttons_layout)
        self.layout.addWidget(self.table_view)
        self.layout.addWidget(QLabel("Log Output:"))
        self.layout.addWidget(self.log_output) 

        # Connect signals to slots
        self.import_button.clicked.connect(self.start_import)      
        self.process_button.clicked.connect(self.start_data_processing)
        self.clear_memory_button.clicked.connect(self.ask_clear_memory)

        # Internal data (Initialize with None or empty DataFrame)
        self.df = pd.DataFrame()
        self.curr_fy_df = pd.DataFrame()    
        self.vl_awaiting_result_df = pd.DataFrame()
        self.vl_eligible_not_bled_df = pd.DataFrame()
        self.ml_iit_df = pd.DataFrame()
        self.curr_fac_summary_df = pd.DataFrame() 
        self.vlc_fac_summary_df = pd.DataFrame()
        self.tx_new_df = pd.DataFrame()
        self.pbfw_df = pd.DataFrame()     
        self.tx_rtt_df = pd.DataFrame()
        self.state_summary_df = pd.DataFrame()
        self.vlc_state_summary_df = pd.DataFrame()
        self.ip_summary_df = pd.DataFrame()
        self.ip_age_sum_df = pd.DataFrame()
        self.state_age_sum_df = pd.DataFrame()
        # For Error Log
        self.investigate_iit_df = pd.DataFrame()
        self.false_tx_ml_outcome_df = pd.DataFrame()
        self.art_start_pickup_df = pd.DataFrame()
        self.vl_result_no_art_start_df = pd.DataFrame()
        self.investigate_refill_df = pd.DataFrame()      

        # self.date_parse_errors = set()
        self.export_run = False  # Track if export was executed
        
    def log(self, message):
        self.log_output.append(message)
  
    def start_import(self):
    # Check if task is already running
        if getattr(self, "_is_busy", False):
            QMessageBox.warning(self, "Import in Progress",
                "An import is already running. Please wait...")
            return

        file_path, _ = QFileDialog.getOpenFileName(
            self, 'Select Appended NMRS Excel File', '', 'Excel Files (*.xlsx)')
        if not file_path:
            return

        reply = QMessageBox.question(
            self,
            "Confirm Import",
            f"You selected:\n\n{file_path}\n\nDo you want to import this file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes
        )
        if reply != QMessageBox.StandardButton.Yes:
            self.log("❌ Data import cancelled by user.")
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        QApplication.processEvents()
        self._start_time = time.time()
        # Run task
        self.run_with_wait_message("import", self._import_excel_task, file_path)

    def _import_excel_task(self, file_path, *, thread=None): # thread,
        for i in range(20, 90, 10):
            time.sleep(0.05)
            thread.progress.emit(i)

        self.df = pd.read_excel(file_path, na_values=[r'\\N'])
        thread.progress.emit(95)

        # self.df = self.clean_dataframe(self.df)
        self.df = clean_dataframe(self.df)
        elapsed_minutes = (time.time() - self._start_time) / 60

        thread.progress.emit(100)
        self.imported_path = file_path
        return {"file_path": file_path, "elapsed_minutes": elapsed_minutes}
    
    def prepare_processing_params(self):
        prev_quarter_idx = self.prev_quarter_combo.currentIndex()
        prev_quarter = prev_quarter_idx
        prev_year = self.prev_year_spin.value()

        NMRS = self.df.copy()

        # Date conversions
        rtt_qtr_start = pd.to_datetime(self.get_quarter_start_date(prev_quarter, prev_year))
        RTT_ReportDate = pd.to_datetime(self.get_quarter_end_date(prev_quarter, prev_year))

        curr_date = self.curr_date_picker.date().toPyDate()
        Visit_ART = pd.to_datetime(curr_date)

        curr_quarter, curr_year = self.get_quarter_from_date(curr_date)
        current_qtr_start = pd.to_datetime(self.get_quarter_start_date(curr_quarter, curr_year))
        current_qtr_end = pd.to_datetime(self.get_quarter_end_date(curr_quarter, curr_year))

        vl_coverage_start = self.get_vl_coverage_start_date(curr_quarter, curr_year)

        # Add to NMRS
        NMRS['rtt_qtr_start'] = rtt_qtr_start
        NMRS['RTT_ReportDate'] = RTT_ReportDate
        NMRS['Visit_ART'] = Visit_ART
        NMRS['current_qtr_start'] = current_qtr_start
        NMRS['current_qtr_end'] = current_qtr_end
        NMRS['vl_coverage_start'] = vl_coverage_start

        return {
            "prev_quarter": prev_quarter,
            "prev_year": prev_year,
            "curr_quarter": curr_quarter,
            "curr_year": curr_year,
            "curr_date": curr_date,
            "vl_coverage_start": vl_coverage_start,
            "NMRS": NMRS,
            "rtt_qtr_start": rtt_qtr_start,
            "RTT_ReportDate": RTT_ReportDate,
            "Visit_ART": Visit_ART,
            "current_qtr_start": current_qtr_start,
            "current_qtr_end": current_qtr_end,

            "vlc_fac_checkbox": self.vlc_fac_checkbox.isChecked(),
            "state_sum_checkbox": self.state_sum_checkbox.isChecked(),
            "vlc_state_checkbox": self.vlc_state_checkbox.isChecked(),
            "ip_sum_checkbox": self.ip_sum_checkbox.isChecked(),
            "ip_age_sum_checkbox": self.ip_age_sum_checkbox.isChecked(),
            "state_age_sum_checkbox": self.state_age_sum_checkbox.isChecked(),
            "tx_new_checkbox": self.tx_new_checkbox.isChecked(),
            "rtt_checkbox": self.rtt_checkbox.isChecked(),
            "iit_checkbox": self.iit_checkbox.isChecked(),
            "vl_not_bled_checkbox": self.vl_not_bled_checkbox.isChecked(),
            "vl_awaiting_checkbox": self.vl_awaiting_checkbox.isChecked(),
            "pbfw_checkbox": self.pbfw_checkbox.isChecked()
        }

    def start_data_processing(self):
        if getattr(self, "_is_busy", False):
            QMessageBox.warning(self, "Data Processing in Progress", "Please wait for the current process to finish.")
            return

        if self.df.empty:
            QMessageBox.warning(self, 'Warning', 'Please import an Excel file first.')
            return          

        params = self.prepare_processing_params()

        # Validate quarter sequence
        expected_curr_quarter = params["prev_quarter"] + 1 if params["prev_quarter"] < 4 else 1
        expected_curr_year = params["prev_year"] if params["prev_quarter"] < 4 else params["prev_year"] + 1

        if not (params["curr_quarter"] == expected_curr_quarter and params["curr_year"] == expected_curr_year):
            QMessageBox.critical(
                self,
                "Invalid Quarter Sequence",
                f"The current quarter must immediately follow the previous quarter.\n\n"
                f"You selected:\n"
                f"Previous Quarter: Q{params['prev_quarter']} {params['prev_year']}\n"
                f"Current Quarter: Q{params['curr_quarter']} {params['curr_year']}\n\n"
                f"Expected: Q{expected_curr_quarter} {expected_curr_year}"
            )
            return
        # Confirmation message
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setWindowTitle("Confirm Processing Details")
        msg.setText("Parameters for data processing:")
        msg.setInformativeText(                
            f"Current Report Date: {params['curr_date']}\n"
            f"VL Coverage Start Date: {params['vl_coverage_start']}\n"
            f"Previous Quarter: Q{params['prev_quarter']} FY {params['prev_year']}\n"
        )
        msg.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        if msg.exec() != QMessageBox.StandardButton.Ok:
            self.log("Data Processing Cancelled.")
            return

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        QApplication.processEvents()
        # Use helper. Pass params to process_data
        self.run_with_wait_message("analysis", process_data_task, params)        
 
    def get_quarter_from_date(self, date_obj):
        month = date_obj.month
        year = date_obj.year
        if month in [10, 11, 12]:
            quarter = 1
            year += 1
        elif month in [1, 2, 3]:
            quarter = 2
        elif month in [4, 5, 6]:
            quarter = 3
        elif month in [7, 8, 9]:
            quarter = 4
        else:
            quarter = None
        return quarter, year

    def get_vl_coverage_start_date(self, quarter, year):
        """
        Returns the start date of the VL coverage period for a given fiscal quarter and year.
        Fiscal Year runs from October (Q1) to September (Q4).
        
        Example:
            Q1 FY2026 → 01 Jan 2025
            Q2 FY2026 → 01 Apr 2025
            Q3 FY2025 → 01 Jul 2024
            Q4 FY2025 → 01 Oct 2024
        """
        if quarter == 1:
            start_month = 1
            start_year = year - 1
        elif quarter == 2:
            start_month = 4
            start_year = year - 1
        elif quarter == 3:
            start_month = 7
            start_year = year - 1
        elif quarter == 4:
            start_month = 10
            start_year = year - 1
        else:
            raise ValueError("Quarter must be between 1 and 4.")
        
        vl_coverage_start_date = datetime(start_year, start_month, 1)
        return vl_coverage_start_date

    def get_quarter_start_date(self, quarter, year):
        if quarter == 1:
            return f"1 October {year - 1}"
        elif quarter == 2:
            return f"1 January {year}"
        elif quarter == 3:
            return f"1 April {year}"
        elif quarter == 4:
            return f"1 July {year}"

    def get_quarter_end_date(self, quarter, year):
        if quarter == 1:
            return f"31 December {year - 1}"
        elif quarter == 2:
            return f"31 March {year}"
        elif quarter == 3:
            return f"30 June {year}"
        elif quarter == 4:
            return f"30 September {year}"

    def show_dataframe(self, df):
        model = QStandardItemModel()
        model.setHorizontalHeaderLabels(df.columns.tolist())

        # Only take the first 5 rows
        for row in df.head(5).itertuples(index=False):
            items = [QStandardItem(str(field)) for field in row]
            model.appendRow(items)

        self.table_view.setModel(model)   

    def save_result(self):
        # Success Message
        if self.curr_fy_df.empty:
            QMessageBox.warning(self, 'Warning', 'No processed data to save.')
            return
        self._start_progress()
        # Run file dialog in main thread
        formatted_date = self.curr_date_picker.date().toPyDate().strftime("%#d %B %Y")
        base_filename = f"NMRS Line List & Summary {formatted_date}.xlsx"
        selected_path_str, _ = QFileDialog.getSaveFileName(
            self, 'Select Folder To Save Workbooks', base_filename, 'Excel Files (*.xlsx)'
        )
        if not selected_path_str:
            QMessageBox.information(self, 'Cancelled', 'Export Cancelled')
            self.log(f"❌ Data export cancelled by user.")
            return
        # Normalize path
        selected_path = Path(selected_path_str).with_suffix('.xlsx')
        export_dir = selected_path.parent

        # Run heavy writing in background
        self.run_with_wait_message("export", self._export_main_workbook_threadsafe,
                                selected_path, formatted_date)
        
    
    def _export_main_workbook_threadsafe(self, selected_path: Path, formatted_date: str):
        """This runs inside the worker thread – NO Qt calls here."""
        export_dir = selected_path.parent
        path1 = selected_path
        path2 = export_dir / f"NMRS Error Flags {formatted_date}.xlsx"
        path3 = export_dir / f"NMRS VL Cascade {formatted_date}.xlsx"

        exported_paths = []

        # Workbook 1: Line List & Summary
        with pd.ExcelWriter(path1, engine='xlsxwriter',
                            engine_kwargs={'options': {'nan_inf_to_errors': True}}) as writer:
            self.curr_fy_df.to_excel(writer, sheet_name="Qtrly line list", index=False)
            self.curr_fac_summary_df.to_excel(writer, sheet_name="Facility Summary", index=False)
            sheets = [
                (self.vl_eligible_not_bled_df, self.vl_not_bled_checkbox, "VL Eligible Not Bled"),
                (self.vl_awaiting_result_df, self.vl_awaiting_checkbox, "VL Awaiting Result"),
                (self.ml_iit_df, self.iit_checkbox, "Qtrly IIT"),
                (self.tx_new_df, self.tx_new_checkbox, "Qtrly TX_NEW"),
                (self.pbfw_df, self.pbfw_checkbox, "Pregnant & Breastfeeding Women"),
                (self.tx_rtt_df, self.rtt_checkbox, "Qtrly TX_RTT"),
                (self.state_summary_df, self.state_sum_checkbox, "State Summary"),
                (self.ip_summary_df, self.ip_sum_checkbox, "IP Summary"),
                (self.ip_age_sum_df, self.ip_age_sum_checkbox, "IP Age Band Summary"),
                (self.state_age_sum_df, self.state_age_sum_checkbox, "State Age Band Summary"),
            ]
            for df, chk, name in sheets:
                if not df.empty and chk.isChecked():
                    df.to_excel(writer, sheet_name=name, index=False)
        exported_paths.append(path1)

        # Workbook 2: Error Flags
        with pd.ExcelWriter(path2, engine='xlsxwriter',
                            engine_kwargs={'options': {'nan_inf_to_errors': True}}) as writer:
            if not self.false_tx_ml_outcome_df.empty:
                self.false_tx_ml_outcome_df.to_excel(writer, sheet_name="False TX_ML Outcome", index=False)
            if not self.investigate_iit_df.empty:
                self.investigate_iit_df.to_excel(writer, sheet_name="False IIT Clients", index=False)
            if not self.art_start_pickup_df.empty:
                self.art_start_pickup_df.to_excel(writer, sheet_name="ARTStartDate > PickupDate", index=False)
            if not self.vl_result_no_art_start_df.empty:
                self.vl_result_no_art_start_df.to_excel(writer, sheet_name="Valid VL Result No Start Date", index=False)
            if not self.investigate_refill_df.empty:
                self.investigate_refill_df.to_excel(writer, sheet_name="Empty DaysOfARVRefill", index=False)
        exported_paths.append(path2)

        # Workbook 3: VL Cascade
        if (self.vlc_fac_checkbox.isChecked() and not self.vlc_fac_summary_df.empty) or \
        (self.vlc_state_checkbox.isChecked() and not self.vlc_state_summary_df.empty):
            state_df = self.vlc_state_summary_df if self.vlc_state_checkbox.isChecked() else pd.DataFrame()
            fac_df = self.vlc_fac_summary_df if self.vlc_fac_checkbox.isChecked() else pd.DataFrame()
            self._export_vl_cascade_workbook(path3, state_df, fac_df)
            exported_paths.append(path3)
  
        return [str(p) for p in exported_paths]  # pass back to main thread
  
    def _start_progress(self):
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(10)
        QApplication.processEvents()
        for i in range(20, 90, 10):
            time.sleep(0.05)
            self.progress_bar.setValue(i)
            QApplication.processEvents()
        self._export_start_time = time.time()

    def _end_progress(self):
        self.progress_bar.setVisible(False)
        elapsed = (time.time() - self._export_start_time) / 60
        self.log(f"Data export completed in {elapsed:.2f} minutes")

    def _export_vl_cascade_workbook(self, path, state_df, fac_df):
        from xlsxwriter.utility import xl_rowcol_to_cell

        def get_week_in_quarter(report_date, start_date):
            days_passed = (report_date - start_date.date()).days
            return ceil(days_passed / 7)
        
        report_date = self.curr_date_picker.date().toPyDate()
        formatted_report_date = report_date.strftime("%#d %B %Y")

        qtr, year = self.get_quarter_from_date(report_date)
        start = self.get_quarter_start_date(qtr, year)
        end = self.get_quarter_end_date(qtr, year)

        start_dt = datetime.strptime(start, "%d %B %Y")
        end_dt = datetime.strptime(end, "%d %B %Y")

        week_in_qtr = get_week_in_quarter(report_date, start_dt)
        timeline = f"{report_date.strftime('%B')} week {week_in_qtr}"   
                
        with pd.ExcelWriter(path, engine='xlsxwriter',
                    engine_kwargs={'options': {'nan_inf_to_errors': True}}) as writer:
            workbook = writer.book

            # Define formats
            bold = workbook.add_format({'bold': True})
            comma_fmt = workbook.add_format({'num_format': '#,##0', 'border': 1})
            percent_fmt = workbook.add_format({'num_format': '0%', 'bg_color': '#C6EFCE', 'border': 1})
            border = workbook.add_format({'border': 1})
            header_fmt = workbook.add_format({'bold': True, 'border': 1, 'text_wrap': True, 'valign': 'top'})
            bold_percent_fmt = workbook.add_format({'num_format': '0%', 'bg_color': '#C6EFCE','bold': True, 'border': 2})
            bold_comma_fmt = workbook.add_format({'bold': True, 'border': 2,'num_format': '#,##0'})
            bold_row_fmt = workbook.add_format({'bold': True, 'border': 2})  

            def write_sheet(df, sheet_name, freeze=True):
                df = df.replace([np.inf, -np.inf], np.nan)

                ws = writer.book.add_worksheet(sheet_name)
                writer.sheets[sheet_name] = ws

                # Custom header rows
                ws.write("A1", f"CURRENT WEEK: {timeline}", bold)
                ws.write("A2", f"REPORTING PERIOD: {start_dt.strftime('%#d %B, %Y')} to {end_dt.strftime('%#d %B, %Y')}", bold)
                ws.write("A3", f"REPORTING TIMELINE: {formatted_report_date}", bold)

                # Freeze panes at D5
                if freeze:
                    ws.freeze_panes(4, 3)

                # Write header row at row 4 (index 3)
                for col_num, col_name in enumerate(df.columns):
                    ws.write(3, col_num, col_name, header_fmt)
                

                for row_idx, row in enumerate(df.itertuples(index=False), start=4):
                    is_cihp_row = str(getattr(row, 'State', '')).strip().upper() == 'CIHP'

                    for col_num, value in enumerate(row):
                        col_name = df.columns[col_num]
                        
                        if isinstance(value, (int, float)) and (
                            '%' in col_name or 'Coverage' in col_name or 'Suppression' in col_name
                        ):
                            # Apply percent format with or without bold
                            fmt = bold_percent_fmt if is_cihp_row else percent_fmt
                        elif isinstance(value, (int, float)):
                            # Apply comma format with or without bold
                            fmt = bold_comma_fmt if is_cihp_row else comma_fmt
                        else:
                            fmt = bold_row_fmt if is_cihp_row else border

                        ws.write(row_idx, col_num, value, fmt)

                # Set column widths only (no formatting here)
                for col_num, col_name in enumerate(df.columns):
                    col_width = max(18, len(str(col_name)) + 2)
                    ws.set_column(col_num, col_num, col_width)

            # Apply formatting for each sheet
            if not state_df.empty:
                write_sheet(state_df, "State VL Cascade", freeze=False)

            if not fac_df.empty:
                write_sheet(fac_df, "Facility VL Cascade", freeze=True)

            if not fac_df.empty:
                for state in fac_df['State'].dropna().unique():
                    df_state = fac_df[fac_df['State'] == state]
                    safe_name = str(state).strip().replace('/', '-').replace('\\', '-')
                    sheet_name = f"{safe_name} VL Cascade"[:31]
                    write_sheet(df_state, sheet_name, freeze=True)

    def ask_clear_memory(self):
        if not self.export_run:
            QMessageBox.information(self,"No Exports Yet",
                "You must complete exports before clearing data from memory.")
            return

        reply = QMessageBox.question(self, "Confirm Data Deletion",
            "Clear all data from memory after exports?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            attrs = [
                    'df', 'curr_fy_df', 'vl_awaiting_result_df', 'vl_eligible_not_bled_df', 'ml_iit_df', 'false_tx_ml_outcome_df',
                    'curr_fac_summary_df', 'vlc_fac_summary_df', 'investigate_iit_df', 'art_start_pickup_df', 'investigate_refill_df',
                    'tx_new_df', 'pbfw_df', 'tx_rtt_df', 'state_summary_df', 'vlc_state_summary_df', 'ip_summary_df',
                    'ip_age_sum_df', 'state_age_sum_df','vl_result_no_art_start_df' 
                ]
            for attr in attrs:
                if hasattr(self, attr):
                    setattr(self, attr, pd.DataFrame())
            self.export_run = False  # Reset the flag after clearing
            self.log("🧹 Cleared all data from memory.")     

if __name__ == '__main__':
    app = QApplication(sys.argv)
    # Set dark theme (black background, white text) 
    # QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDateEdit,  QCheckBox 
    app.setStyleSheet("""
        QLabel, QTextEdit, QMessageBox, QTableView {
            background-color: #1e1e1e;
            color: #ffffff;
            selection-background-color: #0078d7;
         }
        QPushButton {
            background-color: #000083;
            color: #ffffff;
            font-weight: bold;
            border: none;
            padding: 4px;
            border-radius: 4px;
        }
    """)

    window = RADET_app()  
    window.show()
    sys.exit(app.exec())
    

    