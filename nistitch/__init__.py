'''Combine TemplateFlow atlases into one whole-brain atlas and normalize it to another template.

The public functions are listed in __all__. Everything else in the package is internal and may change.
'''
from ._api import combine, fetch, normalize, run
from ._utils.config import check_settings
from ._utils.packagelog import log_to_files, stop_logging

__all__ = ['fetch', 'combine', 'normalize', 'run', 'check_settings', 'log_to_files', 'stop_logging']

