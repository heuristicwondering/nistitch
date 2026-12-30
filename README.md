![NiStitch](images/nistitch-logo.png)

# NiStitch

A Python module and command line tool to allow you to combine multiple atlases from TemplateFlow into a single atlas and normalize it to the template space of your data.

![Atlases 1 to 3 in the source template space are combined and normalized to the target template space](images/overview.jpg)

## Why NiStitch?

Most brain atlases live in one or two standard template spaces, but your data might not. Maybe you want cortex from one atlas, subcortex from another and cerebellum from a third, all lined up with your data's template. NiStitch stitches them into one atlas and moves it into your space, allowing you to localize to your heart's content.

It offers both a Python import and command line interface to work the way you work.

For example, to move the default atlases into a template for ages 10 to 14, copy the default [settings file](#the-settings-file) and change its `target_template`:
```json
"target_template": {"template": "MNIPediatricAsym",
  "T1w":  {"resolution": 1, "cohort": 5},
  "mask": {"resolution": 1, "cohort": 5, "desc": "brain"}}
```
Then run it:
```bash
nistitch --config my_settings.json
```
The source atlases were made from adults. NiStitch moves them into the pediatric template. To choose your own source atlases, create your own [settings file](#the-settings-file).

- NiStitch is organized into three steps that can be called independently:
    - `fetch`: download the atlases and template images, unless TemplateFlow already has them. Returns the paths of each atlas's image and label table, by atlas name.
    - `combine`: combine the atlases into one atlas. Returns the paths of the combined atlas's image and label table.
    - `normalize`: normalize the combined atlas to the target template. Returns the paths of the normalized atlas's image and label table, or the combined atlas's if both templates and their cohorts are the same.
- And includes a call that executes each of these steps in order:
  - `run`: calls `fetch`, `combine`, and `normalize`. Returns what `normalize` returns.
- On the command line, the same paths are printed.
- Why the tool is built this way: [DECISIONS.md](DECISIONS.md).

## Install

Uses nibabel, nilearn, TemplateFlow and ANTsPy.

1. **Create and activate an environment with Python 3.13**, then install the package:
   ```bash
   conda create --name <env> python=3.13
   conda activate <env>
   git clone https://github.com/heuristicwondering/nistitch.git
   pip install ./nistitch
   ```
   To use an environment you already have instead, activate it and run the last two lines.
   - Use Python 3.13. TemplateFlow 26 needs 3.13 or newer, and ANTsPy has no ready-made files for newer versions.
   - NiStitch is tested only with the versions in `environment.yml`. Other versions of TemplateFlow can give different atlases from the same settings.
   - **If you used TemplateFlow before version 26**, your download folder keeps its old file names and label tables, so regions can get outdated names or `combine` can stop. Run `templateflow update --migrate`, or set `TEMPLATEFLOW_HOME` to a new folder. Older versions of TemplateFlow may not work with a migrated folder.

2. **Check the Python packages:**
   ```bash
   python -c "import ants, nibabel, nilearn, templateflow; print('ok')"
   ```
   
3. **Optional: move TemplateFlow's downloads.** They go into your home folder unless you set another folder before running `fetch`.
   ```bash
   export TEMPLATEFLOW_HOME=/path/to/a/folder
   ```
   `nistitch.log` reports the folder in use.

4. Make sure you have internet access for the first execution. Later executions work offline once the files are downloaded.

## The settings file

NiStitch reads what to make from a settings file, written in JSON. The diagram shows how the file is organized, filled in with the default settings. A box inside another box is an entry nested under it.

![Diagram of the settings file: templates, atlases, precedence, reference and description, with the entries nested under each](images/how_settings_are_organized.png)

All atlases must be in the source template's space, but they do not need the same resolution as each other or as the T1w images.

Under each image, list the parts of its TemplateFlow file name, such as `resolution`, `cohort` or `desc`. If the name does not have a part, you can leave it out, or set it to `null` to put that on record.

## Make an atlas

1. **Open** `nistitch/default_config.json` and read its `notes` group. It explains every entry, what a `resolution` is, and which atlases can be combined.

2. **Copy** `default_config.json` to a file of your own and edit `templates`, `atlases`, `precedence`, `reference` and `description`. To check settings without running anything:
   ```python
   import nistitch
   nistitch.check_settings('my_settings.json')
   ```

3. **Execute** the pipeline. Estimating the transform takes about 1 hour for 1 mm template images on the computer this was developed on. Set expectations on what to do with your time accordingly.
   ```bash
   nistitch                              # all three steps, default settings
   nistitch --config my_settings.json    # all three steps, your settings
   ```
   ```python
   import nistitch
   nistitch.run('my_settings.json')
   ```
   - To run one step: `nistitch fetch`, `nistitch combine` or `nistitch normalize`. Running in that order is what `nistitch.run()` does.
   - In Python, you can also load the settings file as a dictionary, change entries, and pass the dictionary instead of the file. It has the same structure as the file:
      ```python
      import json
      with open('my_settings.json') as file:
          settings = json.load(file)
      settings['reference'] = 'subcortical'
      nistitch.run(settings)
      ```
   - While NiStitch is working (which can take some time), the screen shows only warnings and errors. Follow it with `tail -f nistitch_output/logs/nistitch.log`.
   - `nistitch` on the command line and `nistitch.run()` write log files by default. Single steps in Python do not (see step 4 below). To turn logging off:
      - Command line: `--no-logs`. The whole log is shown on screen instead.
      - Python: `nistitch.run('my_settings.json', write_logs=False)`. Nothing is shown. Errors still stop the run, but you will not see any warnings.
   

4. **Read** the logs. Look for `WARNING` lines. Not all of them are bad, some of them are just a heads-up.
   - This is the most important part. It can tell you if there are problems with your atlas. Please don't skip this part.
   - `nistitch.log` and `nistitch.err`, in `nistitch_output/logs/`. In Python, single steps do not write them unless you turn logging on first. Without it, you will not see any warnings:
     ```python
     nistitch.log_to_files('nistitch_output/logs')    # turn logging on
     nistitch.combine('my_settings.json')
     nistitch.stop_logging()                          # turn it off
     ```
   - `antsRegistration.log` and `antsRegistration.err` from ANTs, in `nistitch_output/normalized_atlas/`.

5. **Review** the normalization: See "[Review a normalization](#review-a-normalization)" below.
    - This is also the most important part. It can tell you if there are problems with your atlas. Please don't skip this part.

6. **Take the atlas** from `nistitch_output/normalized_atlas/`, or from `nistitch_output/combined_atlas/`. The one in `combined_atlas/` will be the joined atlases in their original template space. The one in `normalized_atlas/` is the atlas in the new template space. Normalization is skipped if both templates and their cohorts are the same.

## How atlases are combined

The atlases are overlaid in the source template's space, voxel by voxel.

1. Labels listed under an atlas's `drop` are removed. Their voxels are free for the other atlases.
2. An atlas not on the `reference` atlas's grid is resampled onto it, by nearest neighbor. Anything outside the reference image's box is cut off.
   + To clarify, atlases must still be in the same template space, they just are allowed to cover different views of that space.
3. A voxel labeled by more than one atlas goes to the atlas listed first in `precedence`.
4. Regions are numbered from 1, in order of precedence. A region left with no voxels is left out, with a `WARNING`. `nistitch.log` lists how many voxels each atlas lost to each earlier one.

![Diagram of how order of precedence and reference images work to determine regions and shape of the combined atlas](images/how_atlases_are_combined.png)

## Settings in the code

The registration recipe and the region colors are fixed in the code, not in the settings. Changing one means editing the package's source. See [DECISIONS.md](DECISIONS.md) for justifications on values currently set. "Things to try" under [Review a normalization](#review-a-normalization) refers to them by these names.

| Constants | Note |
|---|---|
| `COLORS`, `SHIFT` | Colors created for atlas visualization. Choosing another list can cost color-blind readability |
| `RIGID`, `AFFINE`, `SYN`, the two metrics, the two convergence settings, `SHRINK_FACTORS`, `SMOOTHING_SIGMAS`, `WINSORIZE` | The registration (a.k.a. normalization) "recipe" |
| `THREADS`, `SEED` | One thread and a fixed seed used to ensure reproducibility |
| `DISPLACEMENT_LIMIT_MM` | Used to flag voxels that moved very far during normalization |

## Outputs

Everything is written to the output folder, `nistitch_output/` in the current folder unless another is given. It holds `combined_atlas/`, `normalized_atlas/` and `logs/`.

`<source>` and `<target>` are the two template names in the settings that determine the space the atlas starts in and space the atlas will be warped to. `<atlases>` contains the parts of the atlas name needed to grab the right files from TemplateFlow (e.g., atlas name, etc.). These are also used in naming output files:

In `combined_atlas/`:

| File                                                                       | Use                                                                                                                      |
|----------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------|
| `tpl-<source>_<atlases>_res-<label>_desc-combined_dseg.nii.gz`             | The combined atlas in the source template's space. Always written.                                                       |
| `.tsv` of the same name                                                    | Label table                                                                                                              |
| `.json` of the same name                                                   | Describes the label table's columns                                                                                      |
| `tpl-<source>_<atlases>_res-<label>_lut-fsleyes_desc-combined_dseg.lut`    | Lookup table with the region names and colors, for FSLeyes                                                               |
| `tpl-<source>_<atlases>_res-<label>_lut-freesurfer_desc-combined_dseg.txt` | Lookup table for FreeSurfer's Freeview. Spaces in region names become hyphens, because the format does not allow spaces. |

![The combined atlas made with the default settings, in MNI152Lin](images/tpl-MNI152Lin_atlas1-Schaefer2018+seg7n+scale200_atlas2-Buckner2011+seg7n_atlas3-HOSPA+segth25_res-1_desc-combined_3Ddisplay.png)

In `normalized_atlas/`:

| File                                                                                    | Use                                                                                                 |
|-----------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------|
| `tpl-<target>_<atlases>_res-<label>_desc-combined_dseg.nii.gz`                          | The normalized atlas. Written only when the templates or their cohorts differ.                      |
| `.tsv` and `.json` of the normalized atlas's name                                       | Its label table and the table's column descriptions                                                 |
| The same name with `lut-fsleyes` (`.lut`) and `lut-freesurfer` (`.txt`)                 | Its lookup tables, as in `combined_atlas/`                                                          |
| `tpl-<target>_from-<source>_mode-image_xfm.h5`                                          | Warp an image from the source space to the target space                                             |
| `tpl-<source>_from-<target>_mode-image_xfm.h5`                                          | Warp an image the other way                                                                         |
| `tpl-<target>_res-<label>_from-<source>_desc-warped_T1w.nii.gz`                         | Source template warped into the target template space. Used to judge the alignment                  |
| `..._jacobian.nii.gz`                                                                   | Find where the warp stretches or squeezes                                                           |
| `..._desc-magnitude_displacement.nii.gz`                                                | Find where the warp moves tissue farthest by Euclidean distance                                     |
| `..._desc-field_displacement.nii.gz`                                                    | See the x,y,z direction of movement. Used to assess if one direction or another dominates movement. |
| `tpl-<target>_res-<label>_from-<source>_<atlases>_desc-combined_normalizationcheck.tsv` | Compare each region's volume before and after. Used to assess unrealistic changes in volume.        |
| `.json` of the same name                                                                | Describes that table's columns                                                                      |
| `antsRegistration.log`, `antsRegistration.err`                                          | ANTs' own output from estimating the transform                                                      |

In `logs/`, unless logging is off or you chose another folder:

| File                           | Use            |
|--------------------------------|----------------|
| `nistitch.log`, `nistitch.err` | NiStitch's log |

- The Jacobian image and the two displacement images are in the target space, on the target T1's grid, and cover the whole volume.
- In the Jacobian image, a value above 1 means the source tissue at that voxel is larger than the target voxel, so it was squeezed. Below 1, it was stretched.
- Additional diagnostic information is provided in the log files.

### How to read a file name

Names are made of parts joined by `_`. Read them left to right:

| Part                           | Meaning                                                                                                                              |
|--------------------------------|--------------------------------------------------------------------------------------------------------------------------------------|
| `tpl-<template>`               | The template space the file is in. For a transform, the space it moves images to                                                     |
| `cohort-<label>` or `+<label>` | The template's cohort, if it has one. Written `+<label>` in files that name two templates                                            |
| `from-<template>`              | The template the file was warped from                                                                                                |
| `atlas1-<...>_atlas2-<...>`    | The atlases, in order of precedence, such as `Schaefer2018+seg7n+scale200`. Resolution and cohort are left out                       |
| `res-<label>`                  | TemplateFlow's label for the grid of the `tpl-` template. Not a size in mm. In files that name two templates, it comes before `from` |
| `lut-<viewer>`                 | The viewer a lookup table is for                                                                                                     |
| `desc-<label>`                 | Which version of the file it is                                                                                                      |
| The last part                  | The kind of file: `dseg` is an atlas, `xfm` a transform                                                                              |

- BIDS in style, not to the letter. `atlas1`, `atlas2` and so on, and `lut`, are not BIDS keys; `from` and `mode` are TemplateFlow's.
- `jacobian`, `displacement`, `normalizationcheck`, `desc-field` and `desc-magnitude` are this tool's own. Neither BIDS nor TemplateFlow has a standard for them.
- Reproducibility: To fetch a source atlas again, see the `source_atlas` column of the label table. It has all the information needed to identify which atlas a region came from. The regions, however, may not be exactly the same because of how NiStitch handles overlapping voxels across atlases.

## Expected behavior that can look like a failure

| What you see                                                                                     | Why                                                                                                                                                                    |
|--------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| A region is missing from a label table, or `index` skips a number                                | The region has no voxels left: another atlas took them by precedence, or none were left after normalization. A `WARNING` line in `nistitch.log` names it.              |
| A ratio of 0 in the table of region volumes                                                      | The region has no voxels left after normalization. See the table's `.json`.                                                                                            |
| A Jacobian of exactly 0, never a negative value                                                  | ANTs writes every value below 0 as 0, so a fold shows as 0.                                                                                                            |
| A warning that voxels move more than the limit, on a transform that looks sound                  | The displacement covers the whole transform (rigid, affine and SyN together), not the SyN part alone. The limit is `DISPLACEMENT_LIMIT_MM`.                            |
| Warp checks that are silent about voxels outside the brain                                       | When a brain mask is given, the checks cover only the voxels inside it. The first line under `--- Warp checks ---` in `nistitch.log` names the mask.                   |
| A warning about a fold or a large displacement, with no brain mask given                         | The checks cover the whole image, and NiStitch cannot tell brain from background. It may be harmless. Find the voxels in the Jacobian or displacement image and judge. |
| Some colors of the atlas (as defined in the atlases `.tsv` file) lighter or darker than the rest | Every color of the scheme was held by a region touching them. A `WARNING` line in `nistitch.log` lists them.                                                           |

## Review a normalization

Do this after every change of template, resolution or recipe. Constants named in the last column are listed under [Settings in the code](#settings-in-the-code). Note that these problems did not come up during development of this script. Thus, suggestions are not guaranteed to fix the issue, but are offered as a place to start the troubleshooting process. Use your own judgment, and if you have suggestions for improvements, please submit a pull request!

![Axial flyby of the warp field from MNI152NLin6Asym to MNI152Lin](images/tpl-MNI152Lin_res-2_from-MNI152NLin6Asym_orient-axial_desc-warpfield_flyby.gif)
*Warp field from MNI152NLin6Asym to MNI152Lin, produced by NiStitch and displayed using [3D Slicer](https://www.slicer.org).*

| Look at                                                            | How to look                                                                                     | What looks good                                                                                                                              | Signs of problems                                                                                                                                         | Things to try                                                                                                                                                                                                        |
|--------------------------------------------------------------------|-------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Warped T1 overlaid on the target T1, and overlaid on the source T1 | Flip between them, on slices across the brain in all three planes                               | The outline of the head and the edges of clear structures (ventricles, cerebellum, brainstem) coincide on the target T1; no gross distortion | (1) The warped head is shifted, tilted or scaled throughout. (2) An edge sits visibly and consistently off                                                | (1) A registration mask, then `WINSORIZE`. (2) The second value of `SYN`, then `SYN_CONVERGENCE`                                                                                                                     |
| Rigid and affine stages in `antsRegistration.log`                  | Iterations and metric at each level                                                             | Every level ends before its limit; level 1 improves or stays steady                                                                          | (1) A level uses exactly its limit. (2) Level 1 jumps up and down throughout, or ends worse than it started                                               | (1) The step in `RIGID` and `AFFINE`, then `LINEAR_CONVERGENCE`. (2) `SMOOTHING_SIGMAS` in mm, the sampling in `LINEAR_METRIC`, or drop the level                                                                    |
| SyN stage in `antsRegistration.log`                                | Metric at the first and last level                                                              | The first level improves, or later levels recover; the last level stops before its limit or changes little by the end                        | (1) The first level ends worse than it started and later levels do not recover. (2) The last level is still changing as fast as at its start              | (1) Drop the coarsest level for SyN. (2) `SYN_CONVERGENCE`                                                                                                                                                           |
| Warp check lines in `nistitch.log`                                 | Read the Jacobian's range, the largest displacement and any warning                             | No fold                                                                                                                                      | (1) The script stops on a fold inside the brain mask, or warns about a fold if there is no mask. (2) A warning for displacement                           | (1) The third value of `SYN` (total field regularization). (2) Find the voxels in the displacement image and inspect the T1s there                                                                                   |
| Jacobian image                                                     | By eye, view every slice in all three planes                                                    | No focal anomalies; the patterns follow gyral, sulcal and subcortical anatomy                                                                | Sharp local spikes, speckling, or extreme bright or dark pockets unrelated to anatomy                                                                     | Increase the third value of `SYN` (total field regularization), and inspect both T1 images at that place                                                                                                             |
| Displacement magnitude image                                       | By eye, overlaid on the warped T1, view every slice in all three planes                         | No gross focal deformation inside the brain                                                                                                  | Bright spots inside the brain that do not follow anatomy. A smooth increase toward the edges is expected, because the rigid and affine parts are included | (1) Inspect the same place in the source and target T1 for a difference between the templates (where the image is cut off, blur, the background outside the head). (2) Adjust `WINSORIZE` or use a registration mask |
| Displacement field                                                 | By eye, every slice in all three volumes                                                        | No gross focal deformation inside the brain; no large shift in one direction                                                                 | Abrupt directional jumps or discontinuities. A uniform shift along one axis is a reason to check the T1 overlay, not a problem by itself                  | (1) If the overlay is shifted too, check the rigid and affine stages in `antsRegistration.log`. (2) Increase the second or third value of `SYN` (for abrupt local jumps)                                             |
| Table of region volumes                                            | Read the ratios                                                                                 | No region lost, no extreme shifts in volume                                                                                                  | A region drops to zero voxels, or a region's volume ratio changes beyond what is anatomically plausible                                                   | (1) Check whether the region sits at the edge of the target T1's box. (2) Increase the third value of `SYN` to constrain volume change                                                                               |
| Normalized atlas                                                   | Over the combined atlas, over the warped T1, over the target T1, and over a volume of your data | Borders follow the structures of the warped T1, target T1, and your data; little erosion at the edges                                        | Significant erosion or distortion of region boundaries                                                                                                    | Use a finer resolution of atlas, then downsample to desired resolution                                                                                                                                               |

- In `antsRegistration.log`, each block of `DIAGNOSTIC` lines is one level. For this recipe's two metrics, a more negative value is a better match. Compare values within a level only.
- No numeric limits are set for these items. They are judgments.

## Use of AI
NiStitch was developed with Claude (Anthropic, Opus 5.6 and Fable 5.2), which helped write code and documentation. Megan Finnegan conceived the tool, researched and made all design decisions, wrote and edited code and documentation, reviewed and tested all code by hand, and validated the default atlas.
