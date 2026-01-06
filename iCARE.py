from pathlib import Path
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QTabWidget, QWidget, QVBoxLayout, QLabel, QTabBar  # QPushButton, QHBoxLayout, QDialog
)
from PyQt6.QtGui import QIcon  #QStandardItemModel, QStandardItem, 
import sys, os

# sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from radet_gui_build import RADET_app  
from appointment_gui import appointment_refill_app

def resource_path(relative_path):
    """Get absolute path to resource relative to this script."""
    base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)

class IntegratedApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("iCARE v1.1.0_06_2025")
        self.setWindowIcon(QIcon(resource_path("assets/radet_gui_icon.ico")))        
        self.resize(500, 600)

        # Layout wrapper
        central_widget = QWidget()
        central_layout = QVBoxLayout()
        central_widget.setLayout(central_layout)
        self.setCentralWidget(central_widget)

        # Tabs
        self.tabs = QTabWidget()
        central_layout.addWidget(self.tabs)

        # ---- RADET tab ----
        self.radet_tab = RADET_app()
        self.radet_tab.setStyleSheet("""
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
        self.tabs.addTab(self.radet_tab, "")  # Empty string – we’ll add custom label below

        # ---- Appointment tab ----
        self.appointment_tab = appointment_refill_app()
        self.appointment_tab.setStyleSheet("""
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
        self.tabs.addTab(self.appointment_tab, "")  # Again, set label below

        # ---- Custom Tab Labels ----
        label_radet = QLabel("NMRS RADET Indicators")
        label_radet.setStyleSheet("background-color: #000083;color: #ffffff;border: none;padding: 4px;border-radius: 4px;")
        self.tabs.tabBar().setTabButton(0, QTabBar.ButtonPosition.LeftSide, label_radet)

        label_appointment = QLabel("Appointment Monitoring")
        label_appointment.setStyleSheet("background-color: #00703f;color: #ffffff;border: none;padding: 4px;border-radius: 4px;")
        self.tabs.tabBar().setTabButton(1, QTabBar.ButtonPosition.LeftSide, label_appointment)  

    def apply_stylesheet(self, path):
        if os.path.exists(path):
            with open(path, 'r') as file:
                qss = file.read()
                QApplication.instance().setStyleSheet(qss)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = IntegratedApp()
    window.show()
    sys.exit(app.exec())