# Changelog

## Unreleased

### Experimental tools

- **Fit Proportions** reshapes the custom model to the game model's proportions (or the dump to the custom model) as a **Fit** shape key, either by pairing joints or by fitting onto the other model's surface. **Pair Bones** finds the matching joints by body shape and lets you fix the pairs by hand, and **Apply Fit** makes the result the meshes' own shape before export.
- **Merged Indices** (ZZMI): **Shift Imported Meshes**, **To Merged Indices** and **To Own Indices** move vertex groups between a component's own bone indices and the merged ones.
- **Set Up Exported Mod** (ZZMI) prepares a mod after **Export Mod** with **MergedSkeleton** and **Offset** options, including a manual scale, a scale copied from the active object, and toggles to hide original components.
- The experimental panels now follow their host add-on tabs: they appear and disappear as XXMI Tools, WWMI Tools or EFMI Tools are enabled or disabled.

### Fixes and speedups

- Fitting is faster on heavy meshes, and a model with nothing to fit onto is reported before anything is moved.
- Set Up Exported Mod now handles rigid components, and reads dumps and `hash.json` files more safely, skipping malformed ones instead of failing.
- Set Up Exported Mod falls back to XXMI Tools' default <Character>Mod folder when Output Folder is empty.
- Set Up Exported Mod no longer writes marker comments into the INI and recognises its own lines by content, so re-running it still replaces them. It drops stale `handling = skip` lines on a re-run and puts the `Resource\Character\Of` reference right after `hash` in its section.
- Disabling the add-on no longer fails when its panel timer was never registered.
- ZZZ merged skeleton treats rigid components with a single bone index and no weights (e.g. eyebrows) as full-weight instead of failing with 'no weights to read'.
- ZZZ merged skeleton reserves only the bones a rigid component uses (its highest bone index plus one) instead of 8.
- Set Up Exported Mod no longer turns **MergedSkeleton** on by itself: with the toggle off it warns about components that use merged indices.
- Set Up Exported Mod handles components with two bone influences per vertex (e.g. weapons and accessories) instead of failing on their blend buffer.

## 1.1.3

- Weight limiting follows the blend layout of the dump an object was imported from: 2 or 1 influences for narrower components instead of always 4.

## 1.1.2

- In a Git checkout of the add-on, the Updater no longer offers to install releases or previews, and the update notice is hidden.
- Installing a preview over another preview no longer replaces the saved stable release, so **Switch to Main** still restores it.
- Fixed errors when logging or the updater ran before the add-on preferences were available.
