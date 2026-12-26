# Decisions: the atlas tool

Decisions that were considered when making this tool. "Not chosen" lists only what was considered and set aside.

## The tool

### TemplateFlow 26 and Python 3.13

- **Decision:** NiStitch requires TemplateFlow 26 or newer, and Python 3.13.
- **Why:** TemplateFlow 26 renamed its files, and the default settings use the new names. It also corrected the names of 36 regions in the default cortical atlas. TemplateFlow 26 needs Python 3.13 or newer, and ANTsPy has no ready-made files for newer versions than 3.13.

### Exact file matches

- **Decision:** The settings must identify exactly one file. A part the file's name does not have can be left out or set to `null`, with the same result.
- **Why:** TemplateFlow reads a missing part as "any", so one request could match several files. `null` lets the settings state that a part is absent, for reproducibility and reporting.
- **Not chosen:**
  - Working out the label table from the image's name.

### Nearest neighbor onto the reference grid

- **Decision:** An atlas that is not on the reference atlas's grid is resampled onto it with nearest neighbor.
- **Why:** It keeps every label whole.
- **Not chosen:**
  - Interpolating each label separately and taking the strongest: set aside after the combined atlas was inspected.

### Region colors

- **Decision:** Colors come from Paul Tol's muted scheme, and regions that touch get different colors.
- **Why:** The scheme is described as color-blind safe and reads on black, gray and white.
- **Not chosen:**
  - One color per region from a hue wheel: with over 200 regions, many colors are too alike.
  - Other published lists: they include grays, need an extra package, or are built around one type of color blindness.

### Where the transform comes from

- **Decision:** The transform between the two templates is estimated with ANTs from TemplateFlow's T1 image of each.
- **Why:** TemplateFlow has no transform to or from `MNI152Lin`.
- **Not chosen:**
  - A transform from a third-party repository: not a central source.

### The registration recipe

- **Decision:** The defaults of ANTs' `antsRegistrationSyN.sh` (rigid, affine, SyN), with no value changed.
- **Why:** Every value was reviewed, and no reason to depart from a default was found.
- **Not chosen:**
  - B-spline SyN: its evidence is from aligning individual brains, and it allows more deformation than labels need.
  - More iterations at the last SyN level: the Jacobian was sound without them.

### One thread and a fixed seed

- **Decision:** The transform is estimated on one thread with a fixed random seed. ANTs runs in its own Python process.
- **Why:** One thread means a rerun gives the same transform. A separate process is needed because ANTs reads the thread setting only once per process. If ANTs had already run in the user's Python session, the request for one thread would be ignored.
- **Not chosen:**
  - ANTs' reproducible mode on several threads: it swaps mutual information for a metric that may align less accurately.

### `GenericLabel` for the labels

- **Decision:** The atlas is moved through the transform with ANTs' `GenericLabel` interpolation.
- **Why:** It is ANTs' interpolation for label images.
- **Not chosen:**
  - `NearestNeighbor`: looks at a single source voxel.
  - `MultiLabel`: marked as deprecated in ANTsPy's documentation.

### The warp checks and their limits

- **Decision:** The script stops if the warp folds inside the target template's brain mask, and warns if a voxel there moves more than 5 mm. Without a mask, both checks cover the whole image and only warn.
- **Why:** A fold is the worst error a warp can have. The 5 mm limit is a working value. Without a mask, the script cannot tell a fold in the brain from one in air, and a problem that is not flagged is easily missed.
- **Not chosen:**
  - The atlas or the head mask as the area checked: the checks would depend on the atlas in use, or stop on a fold in air.
  - ANTs' geometric mode for the Jacobian: it reports a fold as a positive value.

### No mask for the registration

- **Decision:** The transform is estimated without a mask.
- **Why:** Both T1 images have a faint background outside the head, and the overlays showed no effect of it on the result.

## The default settings

### The three source atlases

- **Decision:** Schaefer 2018 for cortex, Harvard-Oxford for subcortex and Buckner 2011 for cerebellum.
- **Why:** Together they cover the whole brain, and TemplateFlow provides all three in one template space.

### Harvard-Oxford labels dropped, brainstem kept

- **Decision:** The white matter, cerebral cortex and lateral ventricle labels are dropped. The brainstem is kept.
- **Why:** The dropped labels are not subcortical gray matter.

### Order of precedence

- **Decision:** A voxel claimed by two atlases goes to the cortical atlas first, then the cerebellar, then the subcortical.
- **Why:** With the brainstem kept, the cerebellar atlas should take any voxel it shares with the brainstem label.
- **Not chosen:**
  - Subcortical before cerebellar: the order before the brainstem was kept.

### The reference grid

- **Decision:** The combined atlas is on the cortical atlas's grid.
- **Why:** The atlas stays independent of any dataset.
- **Not chosen:**
  - The grid of the functional data: the script would have to read data.

### Source atlases at 1 mm

- **Decision:** All three atlases are fetched and combined at 1 mm.
- **Why:** Some cerebellar regions are small, and at 2 mm their labels would be resampled twice.
- **Not chosen:**
  - Combining at 2 mm.

### The target image

- **Decision:** In `default_config.json`, the target is TemplateFlow's plain `MNI152Lin` T1 image.
- **Why:** The unsmoothed `MNI152Lin` template was chosen because it is sharper than the smoothed SPM template so was expected to provide better normalization accuracy.
- **Not chosen:**
  - TemplateFlow's `desc-SPM12` T1 image: smoothed.
