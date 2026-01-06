from PyQt6.QtCore import QThread, pyqtSignal
import inspect

class ThreadRunner(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    log = pyqtSignal(str)

    def __init__(self, task_fn, *args, **kwargs):
        super().__init__()
        self.task_fn = task_fn
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            sig = inspect.signature(self.task_fn)
            params = sig.parameters

            call_args = list(self.args)
            call_kwargs = dict(self.kwargs)

            # Ensure 'thread' is not already in kwargs before injecting
            if 'thread' in params:
                # Remove any existing 'thread' from kwargs to avoid conflict
                if 'thread' in call_kwargs:
                    del call_kwargs['thread']
                call_kwargs['thread'] = self
            # print("DEBUG: Final call_args =", call_args)
            # print("DEBUG: Final call_kwargs =", call_kwargs)

            result = self.task_fn(*call_args, **call_kwargs)
            self.finished.emit(result)

        except Exception as e:
            self.error.emit(str(e))
