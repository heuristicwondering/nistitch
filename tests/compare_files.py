'''Compare a file from a nistitch run with a verified file, value for value.

    python tests/compare_files.py <new file> <verified file>

NIfTI images (.nii, .nii.gz): every header field, the affine, the shape, the
data type and every voxel. Tables (.tsv): the columns, the row count and every
value, as text. Sidecars (.json): the contents, key order ignored. Any other
file: byte for byte.

Each difference found is printed. The last line is IDENTICAL or DIFFERENT.
Nothing is written.
'''
import filecmp
import json
import sys

import nibabel as nib
import numpy as np
import pandas as pd


def same(new_value, verified_value):
    '''Return whether two header values are equal, counting NaN as equal to NaN.'''
    try:
        return np.array_equal(new_value, verified_value, equal_nan=True)
    except TypeError:  # text fields cannot hold NaN
        return np.array_equal(new_value, verified_value)


def compare_images(new_file, verified_file):
    '''Return the differences between two NIfTI images.'''
    new, verified = nib.load(new_file), nib.load(verified_file)
    differences = []

    for field in new.header.keys():
        new_value, verified_value = new.header[field], verified.header[field]
        if not same(new_value, verified_value):
            differences.append(f'header {field}: {new_value} vs {verified_value}')

    if not np.array_equal(new.affine, verified.affine):
        largest = np.abs(new.affine - verified.affine).max()
        differences.append(f'affine differs, largest difference {largest}')

    if new.shape != verified.shape:
        differences.append(f'shape: {new.shape} vs {verified.shape}')
        return differences

    new_data, verified_data = np.asanyarray(new.dataobj), np.asanyarray(verified.dataobj)
    if new_data.dtype != verified_data.dtype:
        differences.append(f'data type: {new_data.dtype} vs {verified_data.dtype}')

    differ = new_data != verified_data
    if differ.any():
        differences.append(f'{differ.sum()} voxels differ. '
                           f'Labels there in the new file: {np.unique(new_data[differ]).tolist()}; '
                           f'in the verified file: {np.unique(verified_data[differ]).tolist()}')
    return differences


def compare_tables(new_file, verified_file):
    '''Return the differences between two tab-separated tables, comparing values as text.'''
    new = pd.read_csv(new_file, sep='\t', dtype=str, keep_default_na=False)
    verified = pd.read_csv(verified_file, sep='\t', dtype=str, keep_default_na=False)

    if list(new.columns) != list(verified.columns):
        return [f'columns: {list(new.columns)} vs {list(verified.columns)}']
    if len(new) != len(verified):
        return [f'row count: {len(new)} vs {len(verified)}']

    differ = (new != verified).any(axis=1)
    differences = [f'row {row}: {new.loc[row].tolist()} vs {verified.loc[row].tolist()}'
                   for row in new.index[differ][:10]]

    if differ.sum() > 10:
        differences.append(f'... {differ.sum()} rows differ in all')

    return differences


def compare_sidecars(new_file, verified_file):
    '''Return the difference between two JSON files, if any, ignoring key order.'''
    with open(new_file) as new, open(verified_file) as verified:
        return [] if json.load(new) == json.load(verified) else ['contents differ']


def compare_bytes(new_file, verified_file):
    '''Return the difference between two files, if any, byte for byte.'''
    return [] if filecmp.cmp(new_file, verified_file, shallow=False) else ['bytes differ']


def main():
    '''Compare the two files named on the command line and print the result.'''
    new_file, verified_file = sys.argv[1], sys.argv[2]
    if new_file.endswith(('.nii', '.nii.gz')):
        differences = compare_images(new_file, verified_file)
    elif new_file.endswith('.tsv'):
        differences = compare_tables(new_file, verified_file)
    elif new_file.endswith('.json'):
        differences = compare_sidecars(new_file, verified_file)
    else:
        differences = compare_bytes(new_file, verified_file)
    for difference in differences:
        print(difference)
    print('DIFFERENT' if differences else 'IDENTICAL')


if __name__ == '__main__':
    main()
