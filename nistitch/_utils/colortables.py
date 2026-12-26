'''Write the combined atlas's lookup tables for FSLeyes and FreeSurfer (Freeview).

A lookup table lists each region's value in the atlas image, its name and its
color, in the layout a viewer reads.
'''
import pandas as pd

from .packagelog import log


def write_lookup_tables(table_file):
    '''Write an FSLeyes and a FreeSurfer lookup table beside a label table (.tsv).

    table_file is a Path. Its table has the columns index, name and color (hex).
    The lookup tables take its name, with the key lut-fsleyes or lut-freesurfer
    added before desc.
    '''
    table = pd.read_csv(table_file, sep='\t')
    fsleyes_lines = []
    freesurfer_lines = ['#No. Label Name: R G B A']
    for index, name, color in zip(table['index'], table['name'], table['color']):
        red, green, blue = [int(color[start:start + 2], 16) for start in (1, 3, 5)]
        # FSLeyes: colors from 0 to 1
        fsleyes_lines.append(f'{index} {red / 255:.5f} {green / 255:.5f} {blue / 255:.5f} {name}')
        # FreeSurfer: no spaces in names, colors from 0 to 255, and a last value of 0 for opaque
        freesurfer_lines.append(f'{index} {"-".join(name.split())} {red} {green} {blue} 0')

    fsleyes_name = table_file.name.replace('_desc-', '_lut-fsleyes_desc-')
    freesurfer_name = table_file.name.replace('_desc-', '_lut-freesurfer_desc-')
    fsleyes_file = table_file.with_name(fsleyes_name).with_suffix('.lut')
    freesurfer_file = table_file.with_name(freesurfer_name).with_suffix('.txt')
    fsleyes_file.write_text('\n'.join(fsleyes_lines) + '\n')
    freesurfer_file.write_text('\n'.join(freesurfer_lines) + '\n')
    log.info(f'FSLeyes lookup table: {fsleyes_file}')
    log.info(f'FreeSurfer lookup table: {freesurfer_file}')
