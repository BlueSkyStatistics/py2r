

from ast import parse as ast_parse, Interactive
from rpy2 import robjects
from traceback import format_exc
from io import StringIO
r = robjects.r
from ast import unparse as ast_unparse

# Namespace of the app's Python console. It persists across statements and commands, so
# `x = 2` in one statement is still there for the next one (as in a Python REPL). exec() with
# locals() lost them: since Python 3.13, locals() in a function returns a fresh snapshot.
console_namespace = {"__name__": "__console__", "r": r, "robjects": robjects}

import sys
from contextlib import redirect_stdout, contextmanager


@contextmanager
def capture_displayhook(acc):
    def dh(value):
        acc.append(value)

    old_dh = sys.displayhook
    try:
        sys.displayhook = dh
        yield
    finally:
        sys.displayhook = old_dh

def extract_executable_strings(code_str: str):
    """
    A variant of exec that can run multi line,
    and capture sys_displayhook
    """
    # Running the user's Python is what the console is for: code_str is what they typed in the
    # app's Python console. The HTTP server only accepts requests from the app itself (it rejects
    # anything a browser sends; see console_http.RequestHandler), so web pages can't reach this.
    for each in ast_parse(code_str).body:
        command = ast_unparse(each)
        if 'print(' in command:
            f = StringIO()
            with redirect_stdout(f):
                exec(command, console_namespace)  # nosemgrep: github.security.python-exec-of-input
            yield f.getvalue().strip()
        else:
            acc = []
            with capture_displayhook(acc):
                exec(compile(Interactive([each]), "<pyConsole>", "single"), console_namespace)  # nosemgrep: github.security.python-exec-of-input
            if len(acc) == 1:
                yield acc[0]
            else:
                yield None


def run_py(cmd, updateDataSet=False, datasetName=None,
           parent_id=None, output_id=None, **kwargs):
    try:
        for result in extract_executable_strings(cmd):
            if result:
                yield {
                    "message": str(result),
                    "caption": "",
                    "type": "console",
                    "code": 200,
                    "updateDataSet": updateDataSet,
                    "name": datasetName,
                    "cmd": cmd,
                    "eval": True,
                    "parent_id": parent_id,
                    "output_id": output_id
                }
    except:
        yield {
            "message": format_exc(),
            "caption": "",
            "type": 'console',
            "code": 500,
            "updateDataSet": updateDataSet,
            "name": datasetName,
            "cmd": cmd,
            "eval": True,
            "parent_id": parent_id,
            "output_id": output_id
        }
    finally:
        yield {
            "message": "",
            "caption": "",
            "type": "processing_done",
            "code": 200,
            "updateDataSet": updateDataSet,
            "name": datasetName,
            "cmd": cmd,
            "eval": True,
            "parent_id": parent_id,
            "output_id": output_id
        }