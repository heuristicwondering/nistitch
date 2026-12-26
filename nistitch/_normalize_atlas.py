'''Normalize the combined atlas from the source template's space to the target template's space.

normalize_atlas(settings, out_dir) needs two things done first: fetch must have
downloaded the template images, and combine must have saved the combined atlas
in <out_dir>/combined_atlas, with the same settings. normalize does not download.

The two templates are named under "templates" in the settings. If they are the same,
with the same cohort, no normalization is needed, and the combined atlas is the final atlas.

The transform is estimated with ANTs from the source template's T1 (moving)
to the target template's T1 (fixed).

The normalized atlas, the transform and the files for checking it are saved in
<out_dir>/normalized_atlas, with ANTs' own output: antsRegistration.log and
antsRegistration.err.
'''
import os
import shutil
import subprocess
import sys
import textwrap
from importlib.metadata import version
from pathlib import Path

import nibabel as nib
import numpy as np
import pandas as pd

from ._utils import config
from ._utils.colortables import write_lookup_tables
from ._utils.lookup import find_template_image
from ._utils.packagelog import fail, log

# The registration recipe: the defaults of ANTs' antsRegistrationSyN.sh (rigid, affine, SyN)
RIGID = 'Rigid[0.1]'
AFFINE = 'Affine[0.1]'
SYN = 'SyN[0.2,3,0]'
LINEAR_METRIC = 'MI[{fixed},{moving},1,32,Regular,0.25]'
SYN_METRIC = 'CC[{fixed},{moving},1,2]'
LINEAR_CONVERGENCE = '[1000x500x250x100,1e-6,10]'
SYN_CONVERGENCE = '[100x70x50x20,1e-6,10]'
SHRINK_FACTORS = '8x4x2x1'
SMOOTHING_SIGMAS = '3x2x1x0vox'
WINSORIZE = '[0.005,0.995]'
# One thread and a fixed seed, so that a rerun gives the same transform
THREADS = 1
SEED = 1
# A voxel inside the brain mask (or anywhere, if no mask is given) that moves farther than this gives a warning
DISPLACEMENT_LIMIT_MM = 5
# The label table's sidecar, shipped in the package; the same file _combine_atlases.py copies
SIDECAR = Path(__file__).resolve().parent / 'sidecars' / 'combined_atlas_dseg.json'
# The sidecar of the table of region volumes, shipped in the package
VOLUME_TABLE_SIDECAR = Path(__file__).resolve().parent / 'sidecars' / 'normalization_check.json'


def file_paths(settings, out_dir):
    '''Build the path of every file normalize reads or writes, from the settings and the output folder.

    The template images are looked up where TemplateFlow keeps them. target_mask
    is None if the settings give no mask.
    '''
    combined_dir = Path(out_dir) / 'combined_atlas'
    normalized_dir = Path(out_dir) / 'normalized_atlas'
    source = settings['templates']['source_template']
    target = settings['templates']['target_template']
    source_space = config.space_name(source)
    target_space = config.space_name(target)
    # Everything before from- describes the space and grid the file is in. A transform has no grid, so no res-
    transform_name = f'tpl-{target_space}_from-{source_space}_mode-image_xfm'
    inverse_name = f'tpl-{source_space}_from-{target_space}_mode-image_xfm'
    start = f'tpl-{target_space}_res-{target["T1w"]["resolution"]}_from-{source_space}'
    # The combined atlas is named by the source template, the normalized atlas by the target template
    reference_resolution = settings['atlases'][settings['reference']]['image']['resolution']
    combined_name = config.combined_atlas_name(settings, source, reference_resolution)
    normalized_name = config.combined_atlas_name(settings, target, target['T1w']['resolution'])
    # The table of region volumes is named after the two templates and the atlases
    volume_table_name = f'{start}_{config.atlas_name_part(settings)}_desc-combined_normalizationcheck'
    return {
        # The template images, where TemplateFlow keeps them
        'source_t1': find_template_image(source['template'], 'T1w', source['T1w']),
        'target_t1': find_template_image(target['template'], 'T1w', target['T1w']),
        'target_mask': (find_template_image(target['template'], 'mask', target['mask'])
                        if 'mask' in target else None),
        # ANTs' own output, kept with the transform it reports on
        'ants_log': normalized_dir / 'antsRegistration.log',
        'ants_err': normalized_dir / 'antsRegistration.err',
        # The transform and the files for checking it, in the normalized atlas folder
        'transform': normalized_dir / f'{transform_name}.h5',
        'inverse_transform': normalized_dir / f'{inverse_name}.h5',
        'warped_t1': normalized_dir / f'{start}_desc-warped_T1w.nii.gz',
        'displacement_field': normalized_dir / f'{start}_desc-field_displacement.nii.gz',
        'jacobian': normalized_dir / f'{start}_jacobian.nii.gz',
        'displacement': normalized_dir / f'{start}_desc-magnitude_displacement.nii.gz',
        'volume_table': normalized_dir / f'{volume_table_name}.tsv',
        'volume_table_sidecar': normalized_dir / f'{volume_table_name}.json',
        # The combined atlas, in the combined atlas folder
        'combined_atlas': combined_dir / f'{combined_name}.nii.gz',
        'combined_table': combined_dir / f'{combined_name}.tsv',
        # The normalized atlas, in the normalized atlas folder
        'ants_atlas': normalized_dir / 'ants_moved_atlas.nii.gz',
        'normalized_atlas': normalized_dir / f'{normalized_name}.nii.gz',
        'normalized_table': normalized_dir / f'{normalized_name}.tsv',
        'normalized_sidecar': normalized_dir / f'{normalized_name}.json',
        # The originals of the two sidecars, in the package
        'sidecar': SIDECAR,
        'volume_sidecar': VOLUME_TABLE_SIDECAR}

def call_ants(command, stdout=subprocess.PIPE, err_file=None, threads=None):
    '''Run one ANTs program through ANTsPy, in its own Python process.

    command is the program's name and its arguments, as on ANTs' command line.
    ANTs' normal output goes to nistitch's log, or to stdout if an open file is
    given. Its error stream goes to nistitch's log as a warning, or as an error
    if the program failed, and also to err_file if a path is given. threads
    limits the number of threads ANTs uses.

    The process is separate for two reasons: ANTs reads the limit on threads
    only once in a process, and a crash inside ANTs would end nistitch too.
    '''
    # What the separate process runs. An error raised by ANTsPy is cut down to its message, without a traceback
    code = '''
            import sys
            import ants
            program, *arguments = sys.argv[1:]
            try:
                status = getattr(ants.lib, program)(arguments)
            except RuntimeError as error:
                sys.exit(str(error))
            sys.exit(status)
            '''

    environment = dict(os.environ)

    if threads is not None:
        environment['ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS'] = str(threads) # This is needed for reproducibility.

    # -P keeps Python from importing files in the current folder by accident; -c runs the code above
    result = subprocess.run([sys.executable, '-P', '-c', textwrap.dedent(code), *command], env=environment,
                            stdout=stdout, stderr=subprocess.PIPE, text=True)

    # result.stdout is None if the normal output went to a file
    if result.stdout:
        log.info(result.stdout.strip())

    message = result.stderr.strip()
    if err_file is not None:
        err_file.write_text(result.stderr)
        message += f'\nAlso in {err_file}'

    if result.returncode != 0:
        fail(f'{command[0]} failed (status {result.returncode}). Its message:\n{message}')

    if result.stderr:
        log.warning(f'{command[0]} finished, but wrote to its error stream. Check its output files. '
                    f'Its message:\n{message}')

def estimate_transform(paths):
    '''Estimate the transform from the source T1 (moving) to the target T1 (fixed) with antsRegistration.

    Reads source_t1 and target_t1 from paths. Saves transform (rigid, affine
    and SyN in one file), inverse_transform, and warped_t1, the source T1
    warped onto the target T1's grid.

    ANTs' progress output goes to ants_log. Its error stream goes to ants_err
    and to nistitch's log.
    '''
    # Only ANTsPy's version is logged, because it brings its own copy of ANTs, which makes the transform
    log.info(f'ANTsPy version: {version("antspyx")}')
    log.info(f'ANTs log files: {paths["ants_log"]} and .err')
    log.info('')
    log.info('The estimation may take several minutes to an hour on one thread (one thread is used for reproducibility).')
    log.info('\tProgress is written to the ANTs log.')

    # ANTs names the transform files itself, from this start
    ants_start = paths['transform'].parent / 'ants_'
    linear_metric = LINEAR_METRIC.format(fixed=paths['target_t1'], moving=paths['source_t1'])
    syn_metric = SYN_METRIC.format(fixed=paths['target_t1'], moving=paths['source_t1'])
    command = ['antsRegistration', '--dimensionality', '3', '--float', '0', '--verbose', '1',
               '--random-seed', str(SEED),
               '--output', f'[{ants_start},{paths["warped_t1"]}]',
               '--write-composite-transform', '1',
               '--collapse-output-transforms', '1',
               '--interpolation', 'Linear',
               '--use-histogram-matching', '0',
               '--winsorize-image-intensities', WINSORIZE,
               '--initial-moving-transform', f'[{paths["target_t1"]},{paths["source_t1"]},1]',
               '--transform', RIGID, '--metric', linear_metric,
               '--convergence', LINEAR_CONVERGENCE,
               '--shrink-factors', SHRINK_FACTORS, '--smoothing-sigmas', SMOOTHING_SIGMAS,
               '--transform', AFFINE, '--metric', linear_metric,
               '--convergence', LINEAR_CONVERGENCE,
               '--shrink-factors', SHRINK_FACTORS, '--smoothing-sigmas', SMOOTHING_SIGMAS,
               '--transform', SYN, '--metric', syn_metric,
               '--convergence', SYN_CONVERGENCE,
               '--shrink-factors', SHRINK_FACTORS, '--smoothing-sigmas', SMOOTHING_SIGMAS]

    with open(paths['ants_log'], 'w') as log_file:
        # One thread is needed for reproducibility
        call_ants(command, stdout=log_file, err_file=paths['ants_err'], threads=THREADS)

    Path(f'{ants_start}Composite.h5').replace(paths['transform'])
    Path(f'{ants_start}InverseComposite.h5').replace(paths['inverse_transform'])
    log.info(f'Transform: {paths["transform"]}')
    log.info(f'Inverse transform: {paths["inverse_transform"]}')
    log.info(f'Warped source T1: {paths["warped_t1"]}')


def check_warp(paths):
    '''Write the Jacobian and displacement images and check the warp inside the brain mask.

    Reads transform, target_t1 and target_mask from paths. The whole transform
    (rigid, affine and SyN together) is written as displacement_field, one
    field on the target T1's grid. jacobian holds its determinant at each
    voxel, and displacement the distance each voxel moves, in mm.

    Fails if the warp folds inside the mask, and warns if a voxel
    there moves farther than DISPLACEMENT_LIMIT_MM. If target_mask is None, both
    checks cover the whole image and only warn, because a voxel they find may
    be outside the brain.
    '''
    # These two ANTs programs print nothing worth keeping
    call_ants(['antsApplyTransforms', '--dimensionality', '3',
               '--reference-image', str(paths['target_t1']),
               '--transform', str(paths['transform']),
               '--output', f'DisplacementField[{paths["displacement_field"]}]'])
    log.info(f'Displacement field: {paths["displacement_field"]}')

    call_ants(['CreateJacobianDeterminantImage', '3',
               str(paths['displacement_field']), str(paths['jacobian'])])
    log.info(f'Jacobian image: {paths["jacobian"]}')

    # The field holds three values per voxel (x, y, z, in mm); the distance moved is the Euclidean distance
    field = nib.load(paths['displacement_field'])
    distance = np.linalg.norm(np.squeeze(np.asanyarray(field.dataobj)), axis=-1)
    nib.save(nib.Nifti1Image(distance.astype(np.float32), field.affine), paths['displacement'])
    log.info(f'Displacement image: {paths["displacement"]}')

    if paths['target_mask'] is None:
        in_mask = np.ones(distance.shape, dtype=bool)    # no mask: every voxel is checked
        area = 'in the whole image'
    else:
        in_mask = np.asanyarray(nib.load(paths['target_mask']).dataobj) > 0
        area = 'inside the brain mask'

    # ANTs writes every determinant below 0 as 0, so a fold shows as 0
    jacobian = np.asanyarray(nib.load(paths['jacobian']).dataobj)
    log.info(f'Jacobian determinant {area}: smallest {jacobian[in_mask].min():.3f}, '
             f'largest {jacobian[in_mask].max():.3f}')
    folded = np.count_nonzero(jacobian[in_mask] <= 0)
    if folded > 0 and paths['target_mask'] is None:
        log.warning(f'The warp folds at {folded} voxels (the Jacobian determinant is 0). This may be fine: '
                    'no brain mask was given, so nistitch cannot tell whether these voxels are inside the brain, '
                    'where a fold is a problem, or outside it, where it is harmless. '
                    f'Overlay {paths["jacobian"]} on the target T1, find the voxels with value 0, '
                    'and judge for yourself.')
    elif folded > 0:
        fail(f'The warp folds inside the brain mask: the Jacobian determinant is 0 at {folded} voxels. '
             'A 0 means the tissue at that voxel shrank to no volume or was turned inside out. '
             f'See {paths["jacobian"]}')

    distance_in_mask = np.where(in_mask, distance, 0)
    largest = np.unravel_index(distance_in_mask.argmax(), distance.shape)
    x, y, z = nib.affines.apply_affine(field.affine, largest)
    largest_text = (f'{distance[largest]:.1f} mm, at x {x:g}, y {y:g}, z {z:g} '
                    '(mm, in the target space)')
    log.info(f'Largest displacement {area}: {largest_text}')
    over_limit = np.count_nonzero(distance_in_mask > DISPLACEMENT_LIMIT_MM)
    if over_limit > 0 and paths['target_mask'] is None:
        log.warning(f'{over_limit} voxels move more than {DISPLACEMENT_LIMIT_MM} mm. '
                    f'The largest is {largest_text}. This may be fine: '
                    'no brain mask was given, so nistitch cannot tell whether these voxels are inside the brain. '
                    'Movement often grows toward the edges of the image. '
                    f'Overlay {paths["displacement"]} on the target T1, find these voxels, '
                    'and judge for yourself.')
    elif over_limit > 0:
        log.warning(f'{over_limit} voxels inside the brain mask move more than {DISPLACEMENT_LIMIT_MM} mm. '
                    f'The largest is {largest_text}. See {paths["displacement"]}')


def transform_atlas(paths, description):
    '''Apply the transform to the combined atlas, which puts it on the target T1's grid.

    Reads combined_atlas, combined_table, transform, target_t1 and sidecar from
    paths. Saves the normalized atlas as an image (normalized_atlas), a label
    table (normalized_table) and the table's sidecar (normalized_sidecar), and
    writes the table's lookup tables for FSLeyes and FreeSurfer beside it. A
    region with no voxels left gets no row in the table; the other regions
    keep their numbers.
    '''
    log.info(f'Source atlas: {paths["combined_atlas"]}')
    combined_zooms = nib.load(paths['combined_atlas']).header.get_zooms()[:3]
    log.info(f'\tVoxel size of source atlas: {" x ".join(f"{size:g}" for size in combined_zooms)} mm')

    # GenericLabel is ANTs' interpolation for label images: each voxel gets the label that is most common around the matching point in the source atlas
    call_ants(['antsApplyTransforms', '--dimensionality', '3', '--input', str(paths['combined_atlas']),
               '--reference-image', str(paths['target_t1']), '--transform', str(paths['transform']),
               '--interpolation', 'GenericLabel', '--output', str(paths['ants_atlas'])])

    # ANTs writes decimal numbers; the atlas is saved as whole numbers, with the header of the target T1
    data = np.rint(np.asanyarray(nib.load(paths['ants_atlas']).dataobj)).astype(np.int16)
    target_t1 = nib.load(paths['target_t1'])
    header = target_t1.header.copy()
    header.set_data_dtype(np.int16)
    header.set_intent('label')
    header['descrip'] = description
    nib.save(nib.Nifti1Image(data, target_t1.affine, header), paths['normalized_atlas'])
    paths['ants_atlas'].unlink()
    log.info(f'Normalized atlas: {paths["normalized_atlas"]}')
    normalized_zooms = nib.load(paths['normalized_atlas']).header.get_zooms()[:3]
    log.info(f'\tVoxel size of the (target) normalized atlas: {" x ".join(f"{size:g}" for size in normalized_zooms)} mm')

    # The table lists only the regions that have voxels in the normalized atlas
    table = pd.read_csv(paths['combined_table'], sep='\t')
    lost = ~table['index'].isin(np.unique(data))
    for region in table[lost].itertuples():
        log.warning(f'\tRegion {region.index} ({region.name}) has no voxels left after normalization '
                    'and is left out of the label table.')
    table[~lost].to_csv(paths['normalized_table'], sep='\t', index=False)
    log.info(f'\tLabel table: {paths["normalized_table"]}')

    shutil.copyfile(paths['sidecar'], paths['normalized_sidecar'])
    log.info(f'\tLabel table sidecar: {paths["normalized_sidecar"]}')
    write_lookup_tables(paths['normalized_table'])


def write_volume_table(paths):
    '''Write the table of region volumes before and after normalization.

    Reads combined_atlas, normalized_atlas, combined_table and volume_sidecar
    from paths. Saves volume_table, with one row per region of the combined
    atlas, and the table's sidecar (volume_table_sidecar). A region with no
    voxels left after normalization has a volume of 0 and a ratio of 0.
    '''
    table = pd.read_csv(paths['combined_table'], sep='\t')[['index', 'name', 'atlas']]
    combined = nib.load(paths['combined_atlas'])
    normalized = nib.load(paths['normalized_atlas'])

    # np.bincount counts how many voxels hold each value; a region's index picks out its own count
    values = table['index'].max() + 1
    combined_voxels = np.bincount(np.asanyarray(combined.dataobj).ravel(), minlength=values)
    normalized_voxels = np.bincount(np.asanyarray(normalized.dataobj).ravel(), minlength=values)

    # A volume is the number of voxels times the volume of one voxel, read from the image's header
    table['source_mm3'] = combined_voxels[table['index']] * float(np.prod(combined.header.get_zooms()[:3]))
    table['normalized_mm3'] = normalized_voxels[table['index']] * float(np.prod(normalized.header.get_zooms()[:3]))
    table['ratio'] = (table['normalized_mm3'] / table['source_mm3']).round(3)
    table.to_csv(paths['volume_table'], sep='\t', index=False)
    log.info(f'Region volume table: {paths["volume_table"]}')

    shutil.copyfile(paths['volume_sidecar'], paths['volume_table_sidecar'])
    log.info(f'\tRegion volume table sidecar: {paths["volume_table_sidecar"]}')


def normalize_atlas(settings, out_dir):
    '''Normalize the combined atlas in <out_dir>/combined_atlas to the target template.

    The settings must already be checked: nistitch.normalize checks them,
    nistitch.check_settings checks settings of your own.

    Returns the paths of the image and label table: the combined atlas's if the
    two templates are the same, with the same cohort (if applicable).
    '''
    out_dir = Path(out_dir).resolve()
    log.info('')
    log.info('=== normalize ===')

    source = settings['templates']['source_template']
    source_space = config.space_name(source)
    target_space = config.space_name(settings['templates']['target_template'])

    # Not from file_paths, which fails if the template images are not downloaded
    reference_resolution = settings['atlases'][settings['reference']]['image']['resolution']
    combined_name = config.combined_atlas_name(settings, source, reference_resolution)
    combined_atlas = out_dir / 'combined_atlas' / f'{combined_name}.nii.gz'
    combined_table = out_dir / 'combined_atlas' / f'{combined_name}.tsv'
    for needed in [combined_atlas, combined_table]:
        if not needed.exists():
            fail(f'{needed} was not found. Run combine first, with the same settings and output folder.')

    # With one template for the atlases and the data there is nothing to normalize
    if source_space == target_space:
        log.info('')
        log.info(f'The source and target templates are both {source_space}. '
                 f'No normalization is needed. The final atlas is the combined atlas: {combined_atlas}')
        return combined_atlas, combined_table

    paths = file_paths(settings, out_dir)
    log.info('')
    log.info('--- Templates ---')
    log.info(f'source_template T1w: {paths["source_t1"]}')
    log.info(f'target_template T1w: {paths["target_t1"]}')
    log.info(f'target_template mask: {paths["target_mask"] or "none given"}')

    paths['transform'].parent.mkdir(parents=True, exist_ok=True)

    log.info('')
    log.info('--- Transform ---')
    log.info(f'Estimating the transform from {source_space} to {target_space}')
    estimate_transform(paths)

    log.info('')
    log.info('--- Warp checks ---')
    if paths['target_mask'] is None:
        log.info('No brain mask was given, so these checks cover the whole image, including voxels outside the brain.')
    else:
        log.info(f'These checks cover only the voxels inside the brain mask: {paths["target_mask"]}')
    check_warp(paths)

    log.info('')
    log.info('--- Normalized atlas ---')
    transform_atlas(paths, settings['description'])

    log.info('')
    log.info('--- Region volumes before and after normalization ---')
    write_volume_table(paths)

    return paths['normalized_atlas'], paths['normalized_table']