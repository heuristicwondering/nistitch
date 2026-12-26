'''Load and check the settings.

load(settings) takes a JSON file's path, a dictionary, or nothing. With nothing,
it reads default_config.json, shipped in the package, and logs a warning. It
returns the settings, after checking that:

    - the entries templates, atlases, precedence, reference and description are present;
    - templates holds source_template and target_template, each with the image groups the
      normalization handles (see TEMPLATE_GROUPS), and each group has a resolution. The
      target template's mask may be left out. If given, it has the T1w's resolution and cohort;
    - each atlas has the entries atlas, image and labels;
    - precedence lists every atlas exactly once, and nothing else;
    - reference names one of the atlases, and that atlas has a resolution entry under image;
    - the entries used in file names hold only letters and digits;
    - description fits the description field of an image header.

A failed check is logged as an error and raises ValueError. The settings are
then logged. The notes entry is for readers: it is not required, not checked
and not logged.

check_settings(settings)
    checks and logs settings the same way, from a JSON file's path or a dictionary,
    without running any step. It returns nothing.

combined_atlas_name(settings, template, resolution)
    builds the file name of the combined atlas from the settings. Every script that
    writes or reads the combined atlas gets the name here.

atlas_name_part(settings)
    builds the part of that name that lists the atlases, for other files that are named
    after the combined atlas.

space_name(template)
    writes a template and its cohort as one name, for files that name two templates.
'''
import json
import re
from pathlib import Path

from .packagelog import fail, log

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / 'default_config.json'
TOP_ENTRIES = ['templates', 'atlases', 'precedence', 'reference', 'description']
# The templates, and the image groups of each, that _normalize_atlas.py can handle; an optional group may be left out
TEMPLATE_GROUPS = {'source_template': {'required': ['T1w'], 'optional': []},
                   'target_template': {'required': ['T1w'], 'optional': ['mask']}}
ATLAS_ENTRIES = ['atlas', 'image', 'labels']


def load(settings=None):
    '''Get the settings from a JSON file's path, a dictionary, or the default file; check them, log them, and return them.'''
    log.info('')
    log.info('=== Settings ===')

    if settings is None:
        log.warning(f'No settings given, so the default settings are used: {DEFAULT_CONFIG}. '
                    'To use your own atlases, give a settings file or dictionary.')
        settings = DEFAULT_CONFIG
    if isinstance(settings, (str, Path)):
        with open(settings) as file:
            settings = json.load(file)
    elif not isinstance(settings, dict):
        fail(f'settings must be a JSON file path or a dictionary, not {type(settings).__name__}')

    check_entries(settings, TOP_ENTRIES, 'settings')
    check_templates(settings['templates'])
    for name, entries in settings['atlases'].items():
        check_entries(entries, ATLAS_ENTRIES, f'atlas "{name}"')
    check_precedence(settings['atlases'], settings['precedence'])
    check_reference(settings['atlases'], settings['reference'])
    check_names(settings)
    check_description(settings['description'])

    log.info('')
    log.info('--- Region parameters ---')
    for name, entries in settings['templates'].items():
        listed = ', '.join(f'{key}={value}' for key, value in entries.items())
        log.info(f'{name}: {listed}')
    for name, entries in settings['atlases'].items():
        listed = ', '.join(f'{key}={value}' for key, value in entries.items())
        log.info(f'{name}: {listed}')
    log.info(f'precedence: {", ".join(settings["precedence"])}')
    log.info(f'reference: {settings["reference"]}')
    log.info(f'description: {settings["description"]}')
    return settings


def check_settings(settings):
    '''Check settings (a JSON file's path or a dictionary) and log them, without running any step.'''
    load(settings)


def check_entries(group, expected, where):
    '''Fail if an expected entry is missing from one group of the settings.'''
    missing = [entry for entry in expected if entry not in group]
    if missing:
        fail(f'{where} is missing: {", ".join(missing)}')


def check_templates(templates):
    '''Fail unless templates holds what the normalization can handle, each image group with a resolution.'''
    problems = []
    if sorted(templates) != sorted(TEMPLATE_GROUPS):
        problems.append(f'the group must hold exactly {" and ".join(TEMPLATE_GROUPS)}. '
                        f'It holds: {", ".join(templates)}')
    else:
        for name, groups in TEMPLATE_GROUPS.items():
            required = ['template'] + groups['required']
            optional = groups['optional']

            # The entries of this template must be at least what is required with nothing additional beyond what is
            # listed as required and optional.
            if (not isinstance(templates[name], dict)
                    or not set(required) <= set(templates[name]) <= set(required + optional)):
                also = f'can also hold {", ".join(optional)}, ' if optional else ''
                problems.append(f'{name} must hold {" and ".join(required)}, {also}and nothing else')
                continue # the entries are wrong, so don't check inside them

            # Everything besides the template's name is an image group, and each image group needs a resolution
            for group, entries in templates[name].items():
                if group != 'template' and (not isinstance(entries, dict) or 'resolution' not in entries):
                    problems.append(f'{name}: {group} needs a resolution entry')

    # Compare the T1w and the mask only if the checks above passed, because they make sure both groups are well formed
    if not problems:
        target = templates['target_template']
        for key in ['resolution', 'cohort']:
            if 'mask' in target and target['T1w'].get(key) != target['mask'].get(key):
                problems.append(f'target_template: T1w and mask must have the same {key}, '
                                'because the mask is laid over the T1w image voxel by voxel')

    if problems:
        fail('templates: ' + '; '.join(problems) + '. The normalization currently handles '
                                                   'a T1w image of each template and an optional mask of the target template, and nothing else.')


def check_precedence(atlases, precedence):
    '''Fail unless precedence lists every atlas exactly once and nothing else.'''
    if sorted(precedence) != sorted(atlases):
        fail('precedence must list every atlas exactly once and nothing else. '
             f'Atlases: {list(atlases)}. precedence: {precedence}')


def check_reference(atlases, reference):
    '''Fail unless reference names one of the atlases and that atlas has a resolution.'''
    if reference not in atlases:
        fail(f'reference must name one of the atlases. Atlases: {list(atlases)}. '
             f'reference: {reference}')
    if 'resolution' not in atlases[reference]['image']:
        fail(f'The reference atlas "{reference}" needs a resolution entry under "image". '
             "The combined atlas's file name is built from it.")


def check_names(settings):
    '''Checks that entries which hold pieces used to create output file names
    only contain letters and digits. Fails otherwise.
    '''
    groups = {}
    for name, template in settings['templates'].items():
        groups[name] = {'template': template['template'], **template['T1w']}
    for name, atlas in settings['atlases'].items():
        groups[name] = {'atlas': atlas['atlas'], **atlas['image']}
    problems = [f'{name}: {key} is {value!r}' for name, entries in groups.items()
                for key, value in entries.items()
                if not re.fullmatch('[A-Za-z0-9]+', str(value))]
    if problems:
        fail('These entries are used to create file names and may hold only letters and digits: '
             + '; '.join(problems))


def check_description(description):
    '''Fail if description is too long for the description field of an image header.'''
    length = len(description.encode())
    if length > 80:
        fail(f'description must be 80 characters or fewer. It has {length}: {description}')


def atlas_name_part(settings):
    '''Build the part of a file name that lists the combined atlas's atlases.

    atlas1-<...>_atlas2-<...>
    There is one numbered atlas key per atlas, in the order of precedence. Its
    value is the atlas's "atlas" entry followed by its "image" entries, joined
    with "+": segmentation (written seg), scale, then any others alphabetically.
    Resolution, cohort and null entries are left out.
    '''
    parts = []
    for number, name in enumerate(settings['precedence'], start=1):
        atlas = settings['atlases'][name]
        image = {key: value for key, value in atlas['image'].items()
                 if key not in ('resolution', 'cohort') and value is not None}
        # False sorts before True, so segmentation comes first, then scale, then the rest alphabetically
        order = sorted(image, key=lambda key: (key != 'segmentation', key != 'scale', key))
        values = [atlas['atlas']] + [f'{key.replace("segmentation", "seg")}{image[key]}' for key in order]
        parts.append(f'atlas{number}-{"+".join(values)}')

    return '_'.join(parts)


def combined_atlas_name(settings, template, resolution):
    '''Build the combined atlas's file name, without its ending, in TemplateFlow's style.

    tpl-<template>_cohort-<cohort>_atlas1-<...>_atlas2-<...>_res-<resolution>_desc-combined_dseg
    template is the source_template or target_template group of the settings. The
    cohort is its T1w's, and the cohort part is left out if there is none. The
    atlas keys come from atlas_name_part.
    '''
    cohort = template['T1w'].get('cohort')
    cohort_part = '' if cohort is None else f'_cohort-{cohort}'
    return f'tpl-{template["template"]}{cohort_part}_{atlas_name_part(settings)}_res-{resolution}_desc-combined_dseg'


def space_name(template):
    '''Write a template and its T1w's cohort, if it has one, as one name: <template>+<cohort>.'''
    cohort = template['T1w'].get('cohort')
    return template['template'] if cohort is None else f'{template["template"]}+{cohort}'