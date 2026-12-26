'''Fetch the atlases and the template images named in the settings.

fetch_atlases(settings) refreshes TemplateFlow's list of available files. Then,
for each atlas in the settings, TemplateFlow downloads the label image and the
label table if it does not already have them, and likewise for each template
image. Nothing is copied: the files stay where TemplateFlow keeps them, and
combine and normalize look them up there (_utils/lookup.py).

In the settings each atlas has two groups of entries, because TemplateFlow
names a label table differently from its image: "image" picks out the image
and "labels" picks out the label table.

The template images are the ones _normalize_atlas.py uses. In the settings each
template under "templates" has one group per image, named by the image's ending
in TemplateFlow ("T1w", "mask"), with the entries that pick the image out. The
target template's mask may be left out, and then none is fetched.
'''
import templateflow
import templateflow.api

from ._utils.lookup import exact_request
from ._utils.packagelog import log


def fetch_atlas_files(template, entries):
    '''Ask TemplateFlow for one atlas; return the paths of its image and its label table.

    TemplateFlow downloads a file it does not already have.
    '''
    atlas = entries['atlas']
    image = templateflow.api.get(template, **exact_request(
        f'image for {atlas}', template, suffix='dseg', extension='.nii.gz', atlas=atlas, **entries['image']))
    table = templateflow.api.get(template, **exact_request(
        f'label table for {atlas}', template, suffix='dseg', extension='.tsv', atlas=atlas, **entries['labels']))
    return image, table


def fetch_template_image(template, suffix, entries):
    '''Ask TemplateFlow for one template image; return its path.'''
    image = templateflow.api.get(template, **exact_request(
        f'{suffix} image for {template}', template, suffix=suffix, extension='.nii.gz', **entries))
    return image


def fetch_atlases(settings):
    '''Download the atlases and template images named in the settings, unless TemplateFlow already has them.

    The settings must already be checked: nistitch.fetch checks them, and
    nistitch.check_settings checks settings of your own.

    Returns {atlas name: {'image': path, 'table': path}}.
    '''
    log.info('')
    log.info('=== fetch ===')
    source_template = settings['templates']['source_template']['template']

    log.info('')
    log.info('--- TemplateFlow ---')
    templateflow.update(silent=True)    # refresh the list of available files
    log.info(f'Version: {templateflow.__version__}')
    log.info(f'Downloads are kept in: {templateflow.conf.TF_HOME}')

    log.info('')
    log.info('--- Atlases ---')
    fetched = {}
    for name, entries in settings['atlases'].items():
        image, table = fetch_atlas_files(source_template, entries)
        log.info(f'{name} image: {image}')
        log.info(f'{name} labels: {table}')
        fetched[name] = {'image': image, 'table': table}

    log.info('')
    log.info('--- Templates ---')
    # Fetch every image listed under each template: everything besides the template's name is an image
    for name, template in settings['templates'].items():
        for suffix, entries in template.items():
            if suffix != 'template':
                # Downloads the image, unless TemplateFlow already has it
                image = fetch_template_image(template['template'], suffix, entries)
                log.info(f'{name} {suffix}: {image}')

    return fetched