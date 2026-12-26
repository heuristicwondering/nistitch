'''Logging for nistitch.

nistitch logs to the logger "nistitch". It has only a NullHandler, so nothing
is written anywhere until logging is turned on.

log_to_files(folder) turns it on. It makes the folder if needed, then opens
<folder>/nistitch.log and <folder>/nistitch.err, replacing any left by an
earlier run:

    log.info(...)      the .log file
    log.warning(...)   both files, prefixed 'WARNING: '
    log.error(...)     both files, prefixed 'ERROR: '

Calling it again closes the earlier pair and opens a new one. Each line is
written to disk as it is logged. A relative folder is taken from the
current working directory.

log_to_screen(everything) prints the log on screen (stderr): every line, or
only warnings and errors. The nistitch command uses it; stop_logging leaves it
in place.

fail(message) logs an error and raises it as ValueError. Every error nistitch
detects itself goes through it.
'''
import logging
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

log = logging.getLogger('nistitch')
log.addHandler(logging.NullHandler())

# The file handlers opened by log_to_files, so that a later call can close them
file_handlers = []


class LevelPrefix(logging.Formatter):
    '''Put the level name in front of warnings and errors; leave other lines plain.'''

    def format(self, record):
        text = super().format(record)
        return f'{record.levelname}: {text}' if record.levelno >= logging.WARNING else text


def log_to_files(folder):
    '''Write nistitch's log to nistitch.log and nistitch.err in folder, making the folder if needed.

    A relative folder is taken from the current working directory.
    '''
    folder = Path(folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    stop_logging()

    log_file = logging.FileHandler(folder / 'nistitch.log', mode='w')
    err_file = logging.FileHandler(folder / 'nistitch.err', mode='w')
    err_file.setLevel(logging.WARNING)

    log.setLevel(logging.INFO)
    for handler in [log_file, err_file]:
        handler.setFormatter(LevelPrefix())
        log.addHandler(handler)
        file_handlers.append(handler)
    log.info(f'NiStitch {version("nistitch")} log, started {datetime.now():%Y-%m-%d %H:%M:%S}')
    log.info(f'Log folder: {folder}')


def log_to_screen(everything):
    '''Print nistitch's log on screen (stderr): everything, or only warnings and errors.'''
    screen = logging.StreamHandler()
    screen.setFormatter(LevelPrefix())
    screen.setLevel(logging.INFO if everything else logging.WARNING)
    log.addHandler(screen)
    log.setLevel(logging.INFO)


def stop_logging():
    '''Close the files opened by log_to_files, if any, and reset the logger's level.'''
    for handler in file_handlers:
        log.removeHandler(handler)
        handler.close()
    file_handlers.clear()
    log.setLevel(logging.NOTSET)


def fail(message):
    '''Log an error and raise it.'''
    log.error(message)
    raise ValueError(message)