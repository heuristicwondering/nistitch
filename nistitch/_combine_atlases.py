'''Combine the atlases named in the settings into one whole-brain atlas.

combine_atlases(settings, out_dir) reads each atlas's image and label table
where TemplateFlow keeps them. fetch must have downloaded them; combine does
not download.
Labels listed under "drop" in the settings are removed, and every atlas is
brought onto the grid of the "reference" atlas. A voxel claimed by more than
one atlas goes to the first atlas in the "precedence" list. Each region gets a
color that no region touching it has.

The combined atlas is saved in <out_dir>/combined_atlas as an image (.nii.gz)
and a label table (.tsv) of the same name. config.py builds the name from the
settings. A sidecar (.json) for the label table, which describes its columns,
is copied beside the table.  Lookup tables for FSLeyes and FreeSurfer are
written there too.
'''
import shutil
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd
from nilearn.image import resample_to_img

from ._utils import config
from ._utils.colortables import write_lookup_tables
from ._utils.lookup import find_atlas_files
from ._utils.packagelog import fail, log

# Paul Tol's muted color scheme
COLORS = ['#332288', '#88CCEE', '#44AA99', '#117733', '#999933', '#DDCC77', '#CC6677', '#882255',
          '#AA4499']
# How far a color is mixed toward white or black when none of COLORS is free (0 to 1)
SHIFT = 0.4
# The label table's sidecar, shipped in the package
SIDECAR = Path(__file__).resolve().parent / 'sidecars' / 'combined_atlas_dseg.json'


def load_atlases(source_template, atlases):
    '''Read each atlas's image and label table from TemplateFlow. Fail if an image is not 3D.'''
    images = {}
    tables = {}
    log.info('')
    log.info('--- Atlases ---')
    for name, entries in atlases.items():
        image_file, table_file = find_atlas_files(source_template, entries)
        log.info(f'{name} image: {image_file}')
        log.info(f'{name} labels: {table_file}')
        images[name] = nib.load(image_file)
        tables[name] = pd.read_csv(table_file, sep='\t')
        if len(images[name].shape) != 3:
            fail(f'{name}: the image must be a 3D label map. Its dimensions are '
                 f'{images[name].shape}')
    return images, tables


def drop_labels(images, tables, atlases):
    '''Remove the labels listed under "drop" in the settings from an atlas's image and table.'''
    for name, atlas in atlases.items():
        if 'drop' not in atlas:
            continue
        table = tables[name]

        # Names are compared without spaces at their start or end
        table_names = table['name'].str.strip()
        drop_names = [drop_name.strip() for drop_name in atlas['drop']]
        for drop_name in drop_names:
            if drop_name not in table_names.values:
                log.warning(f'{name}: "{drop_name}" is listed under "drop" in the settings but is '
                            f'not in the label table. Names in the table: {list(table_names)}')

        dropped = table_names.isin(drop_names)
        data = np.asanyarray(images[name].dataobj).copy()
        data[np.isin(data, table.loc[dropped, 'index'])] = 0
        images[name] = nib.Nifti1Image(data, images[name].affine, images[name].header)
        tables[name] = table[~dropped]
    return images, tables


def to_reference_grid(images, reference):
    '''Bring each atlas image that is not on the reference atlas's grid onto it.

    Uses nearest neighbor. Assumed and not checked:
      - All atlases are in the same template space.
      - The reference image's box covers everything wanted from the other
        atlases. Whatever lies outside it is cut off.
      - 0 means no label. Voxels the source image does not cover are set to 0.
    On a coarser grid a label can shrink, break up or vanish. assign_voxels() warns
    only when a label has vanished.
    '''
    target = images[reference]
    for name, image in images.items():
        same_grid = image.shape == target.shape and np.allclose(image.affine, target.affine)
        if not same_grid:
            images[name] = resample_to_img(image, target, interpolation='nearest')
    return images


def assign_voxels(images, tables, settings):
    '''Assign each voxel to one atlas, renumber the labels, and build the combined table.'''
    precedence = settings['precedence']
    source_template = settings['templates']['source_template']['template']
    reference = images[settings['reference']]
    data = {name: np.asanyarray(images[name].dataobj) for name in precedence}

    # 0 means no label, so no table row may use it
    for name in precedence:
        zero_rows = tables[name].loc[tables[name]['index'] == 0, 'name'].tolist()
        if zero_rows:
            fail(f'{name}: the label table has a row with index 0: {zero_rows}. 0 means '
                 'no label. List the row under "drop" in the settings.')

    # Every value in an image must have a row in its table
    for name in precedence:
        values = np.unique(data[name])
        unnamed = values[(values != 0) & ~np.isin(values, tables[name]['index'])]
        if len(unnamed) > 0:
            fail(f'{name}: the image holds values with no row in its label table: '
                 f'{unnamed.tolist()}')

    # A voxel goes to the first atlas in the precedence list that has a label there
    owned = {}
    free = np.ones(reference.shape, dtype=bool)
    for name in precedence:
        owned[name] = free & (data[name] != 0)
        free = free & ~owned[name]

    log.info('')
    log.info('--- Voxels claimed by more than one atlas ---')
    for position, name in enumerate(precedence):
        for earlier in precedence[:position]:
            n_voxels = np.count_nonzero(owned[earlier] & (data[name] != 0))
            log.info(f'{name}: {n_voxels} voxels went to {earlier}')

    # Number the labels from 1, leaving out any label with no voxels left
    combined = np.zeros(reference.shape, dtype=np.int16)
    rows = []
    for name in precedence:
        atlas = settings['atlases'][name]
        source_atlas = '_'.join([f'tpl-{source_template}', f'atlas-{atlas["atlas"]}']
                                + [f'{key}-{value}' for key, value in atlas['image'].items()
                                   if value is not None])

        for source_index, label_name in zip(tables[name]['index'], tables[name]['name']):
            voxels = owned[name] & (data[name] == source_index)
            if not voxels.any():
                log.warning(f'{name}: "{label_name}" has no voxels in the combined atlas '
                            'and is left out.')
                continue
            index = len(rows) + 1
            combined[voxels] = index
            rows.append({'index': index, 'name': label_name, 'atlas': name,
                         'source_atlas': source_atlas, 'source_index': source_index})

    # The header starts from the reference image's, for its units and coordinate system
    combined_image = nib.Nifti1Image(combined, reference.affine, reference.header)
    combined_image.set_data_dtype(np.int16)
    combined_image.header.set_intent('label')
    combined_image.header['descrip'] = settings['description']
    combined_table = pd.DataFrame(rows)
    return combined_image, combined_table


def find_touching(data):
    '''List, for each region, the regions it shares a voxel face with.'''
    touching = {int(index): set() for index in np.unique(data) if index != 0}
    for axis in range(3):
        # Each voxel beside the next voxel along this axis
        first = np.moveaxis(data, axis, 0)[:-1]
        second = np.moveaxis(data, axis, 0)[1:]
        border = (first != 0) & (second != 0) & (first != second)
        pairs = np.unique(np.column_stack([first[border], second[border]]), axis=0)
        for one, other in pairs.tolist():
            touching[one].add(other)
            touching[other].add(one)
    return touching


def mix(color, toward, amount):
    '''Mix a hex color part of the way toward white (toward=255) or black (toward=0).'''
    channels = [int(color[start:start + 2], 16) for start in (1, 3, 5)]
    mixed = [round(channel + (toward - channel) * amount) for channel in channels]
    return '#{:02X}{:02X}{:02X}'.format(*mixed)


def add_colors(image, table):
    '''Give each region a color that no region touching it has, in a "color" column.'''
    touching = find_touching(np.asanyarray(image.dataobj))

    # The colors as published, then lighter versions, then darker versions
    tiers = [COLORS,
             [mix(color, 255, SHIFT) for color in COLORS],
             [mix(color, 0, SHIFT) for color in COLORS]]
    all_colors = tiers[0] + tiers[1] + tiers[2]
    n_regions = dict.fromkeys(all_colors, 0)

    colors = {}
    shifted = []
    none_free = []
    for index, name in zip(table['index'], table['name']):
        held = [colors[other] for other in touching[index] if other in colors]

        # The free color given to the fewest regions so far, from the first tier that has one
        color = None
        for tier in tiers:
            free = [candidate for candidate in tier if candidate not in held]
            if free:
                color = min(free, key=n_regions.get)
                break
        if color is None:
            color = min(all_colors, key=held.count)
            none_free.append(name)
        if color not in COLORS:
            shifted.append(name)
        colors[index] = color
        n_regions[color] += 1

    if shifted:
        log.warning(f'{len(shifted)} regions have a lighter or darker version of a color, '
                    'because every color of the scheme was held by a region touching them. '
                    f'The colors are not guaranteed to be color-blind safe for: {shifted}')
    if none_free:
        log.warning(f'{len(none_free)} regions share a color with a region touching them, '
                    f'because no color was free: {none_free}')

    table['color'] = [colors[index] for index in table['index']]
    return table


def write_combined(image, table, combined_dir, file_name):
    '''Save the combined atlas, its label table, sidecar and lookup tables in the combined atlas folder.
    
    Returns the paths of the image and label table.
    '''
    image_file = combined_dir / f'{file_name}.nii.gz'
    table_file = combined_dir / f'{file_name}.tsv'
    sidecar_file = combined_dir / f'{file_name}.json'
    nib.save(image, image_file)
    table.to_csv(table_file, sep='\t', index=False)
    shutil.copyfile(SIDECAR, sidecar_file)

    log.info('')
    log.info('--- Combined atlas ---')
    log.info(f'Image: {image_file}')
    log.info(f'Label table: {table_file}')
    log.info(f'Label table sidecar: {sidecar_file}')
    write_lookup_tables(table_file)
    log.info(f'Regions: {len(table)}')
    for name, n_regions in table['atlas'].value_counts(sort=False).items():
        log.info(f'  {name}: {n_regions}')

    return image_file, table_file


def combine_atlases(settings, out_dir):
    '''Combine the atlases named in the settings and save the combined atlas in <out_dir>/combined_atlas.

    The settings must already be checked: nistitch.combine checks them, and
    nistitch.check_settings checks settings of your own.

    out_dir is made if it is missing. Returns the paths of the
    image and label table.
    '''
    out_dir = Path(out_dir).resolve()
    log.info('')
    log.info('=== combine ===')
    source = settings['templates']['source_template']
    combined_dir = Path(out_dir) / 'combined_atlas'
    combined_dir.mkdir(parents=True, exist_ok=True)

    images, tables = load_atlases(source['template'], settings['atlases'])
    images, tables = drop_labels(images, tables, settings['atlases'])
    images = to_reference_grid(images, settings['reference'])
    combined_image, combined_table = assign_voxels(images, tables, settings)
    combined_table = add_colors(combined_image, combined_table)
    # The combined atlas is in the source template's space, at the reference atlas's resolution
    reference = settings['atlases'][settings['reference']]
    file_name = config.combined_atlas_name(settings, source, reference['image']['resolution'])
    return write_combined(combined_image, combined_table, combined_dir, file_name)
