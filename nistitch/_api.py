'''The public functions that take settings.

Each loads and checks the settings (a JSON file's path, a dictionary, or nothing
for the default settings), then calls the step's work function with the checked
settings. run loads them once for all three steps. A relative out_dir is taken
from the current working directory.
'''
from pathlib import Path

from ._combine_atlases import combine_atlases
from ._fetch_atlases import fetch_atlases
from ._normalize_atlas import normalize_atlas
from ._utils import config
from ._utils.packagelog import file_handlers, log, log_to_files, stop_logging


def output_folder(out_dir):
    '''Return out_dir as a full path, and log it.'''
    out_dir = Path(out_dir).resolve()
    log.info(f'Output folder: {out_dir}')
    return out_dir


def fetch(settings=None):
    '''Download the atlases and template images named in the settings,
    unless TemplateFlow already has them.

    Returns {atlas name: {'image': path, 'table': path}}.
    '''
    return fetch_atlases(config.load(settings))


def combine(settings=None, out_dir='nistitch_output'):
    '''Combine the atlases named in the settings and save the
    combined atlas in <out_dir>/combined_atlas.

    Returns the paths of the image and label table.
    '''
    settings = config.load(settings)
    return combine_atlases(settings, output_folder(out_dir))


def normalize(settings=None, out_dir='nistitch_output'):
    '''Normalize the combined atlas in <out_dir>/combined_atlas to the target template.

    Returns the paths of the image and label table: the combined atlas's if the
    two templates are the same, with the same cohort (if applicable).
    '''
    settings = config.load(settings)
    return normalize_atlas(settings, output_folder(out_dir))


def run(settings=None, out_dir='nistitch_output', write_logs=True):
    '''Fetch, combine and normalize, with the settings loaded once.
    Returns what normalize returns.

    With write_logs, the log is written to <out_dir>/logs/nistitch.log and
    nistitch.err while run works, and the files are closed when it ends, also
    when it fails. If log_to_files has already opened log files, run writes to
    those instead, and leaves them open.
    '''
    opens_logs = write_logs and not file_handlers    # leave log files alone if they are already open
    if opens_logs:
        log_to_files(Path(out_dir) / 'logs')
    try:
        settings = config.load(settings)
        out_dir = output_folder(out_dir)
        fetch_atlases(settings)
        combine_atlases(settings, out_dir)
        return normalize_atlas(settings, out_dir)
    finally:
        if opens_logs:
            stop_logging()
