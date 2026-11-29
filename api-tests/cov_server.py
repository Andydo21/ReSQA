"""Run the Django backend under coverage.py so the API suite's code coverage can be measured.

Started by run_api_tests.py --coverage; stops on CTRL_BREAK (Windows) / SIGTERM and saves the data file.
Usage: python cov_server.py <port> <data_file>
"""
import os
import signal
import sys
from pathlib import Path

import coverage

BE = Path(__file__).resolve().parent.parent / "agoda-be"
port, data_file = sys.argv[1], sys.argv[2]
os.chdir(BE)
sys.path.insert(0, str(BE))

cov = coverage.Coverage(data_file=data_file, config_file=str(BE / ".coveragerc"),
                        source=["accounts", "hotels", "rooms", "bookings", "promotions", "reviews"])
cov.start()


def stop(*_):
    cov.stop()
    cov.save()
    os._exit(0)


signal.signal(signal.SIGBREAK if sys.platform == "win32" else signal.SIGTERM, stop)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "agoda_be.settings")
from django.core.management import execute_from_command_line  # noqa: E402

execute_from_command_line(["manage.py", "runserver", port, "--noreload"])
