'''Look up where TemplateFlow keeps the files named in the settings.

Nothing here downloads. _fetch_atlases.py downloads the files; the functions
here only report where a downloaded file is, and fail if it has not been
downloaded.

TemplateFlow's ls returns a list of the paths that match a request. A file
TemplateFlow knows of but has not downloaded is listed as an empty file.

An entry left out of the settings means that part is not in the file's name.
exact_request makes TemplateFlow read it that way.
'''
import templateflow.api

from .packagelog import fail


def exact_request(what, template, suffix, extension, **entries):
    '''Return a TemplateFlow request that matches only the file with exactly these entries in its name.

    Every key that entries leaves out is set to None, because TemplateFlow would
    otherwise accept any value for it. Fail unless exactly one file matches.
    '''
    keys = templateflow.api.TF_LAYOUT.get_entities(metadata=False)
    request = {key: None for key in keys if key != 'template'}
    request.update(suffix=suffix, extension=extension, **entries)
    found = templateflow.api.ls(template, **request)
    if len(found) == 1:
        return request
    if len(found) > 1:
        fail(f'Expected exactly one {what}; TemplateFlow found {len(found)}: {found}')

    # Nothing matches. List the files that have these entries and others too, if there are any
    listed = ', '.join(f'{key}={"null" if value is None else value}' for key, value in entries.items())
    similar = templateflow.api.ls(template, suffix=suffix, extension=extension, **entries)
    if not similar:
        fail(f'TemplateFlow has no {what} that matches these entries: {listed}')
    names = ', '.join(file.name for file in similar[:10])
    if len(similar) > 10:
        names += f', and {len(similar) - 10} more'
    fail(f'These entries are not enough to identify the {what}: {listed}. Add the entries that are missing.\n'
         f'Files they could mean: {names}')


def downloaded_file(path):
    '''Return path. Fail if TemplateFlow has not downloaded the file.'''
    if not path.exists() or path.stat().st_size == 0:
        fail(f'{path} has not been downloaded. Run fetch first.')
    return path


def find_atlas_files(template, entries):
    '''Return the paths of one atlas's image and label table.'''
    atlas = entries['atlas']
    image = templateflow.api.ls(template, **exact_request(
        f'image for {atlas}', template, suffix='dseg', extension='.nii.gz', atlas=atlas, **entries['image']))
    table = templateflow.api.ls(template, **exact_request(
        f'label table for {atlas}', template, suffix='dseg', extension='.tsv', atlas=atlas, **entries['labels']))
    return downloaded_file(image[0]), downloaded_file(table[0])


def find_template_image(template, suffix, entries):
    '''Return the path of one template image.'''
    image = templateflow.api.ls(template, **exact_request(
        f'{suffix} image for {template}', template, suffix=suffix, extension='.nii.gz', **entries))
    return downloaded_file(image[0])
