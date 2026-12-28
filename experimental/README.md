# Experimental

The Experimental build bundles tools under development. Enable **Experimental Tools** in the
add-on preferences to show their panels.

## ZZMI Libraries

In the XXMI Tools tab, set the game to Zenless Zone Zero. Use **Dev** for MergedSkeleton or **Delayed** for
Offset with optional MergedSkeleton. Load the chosen library bundle in ZZMI.

- **Merged Indices** lists each component's merged bone range, read from XXMI Tools' Dump Folder the same way the
  libraries number them. **Shift Imported Meshes** shifts every mesh in the scene named after a component (no
  selection needed) into that component's range, then fills gaps and sorts: XXMI Tools exports a group's position in
  the list as its blend index, so renaming alone isn't enough. Meshes already shifted are skipped, as are meshes
  weighted past their component's bone count. **To Merged** does the same for the selected meshes with the component
  picked beside it, for meshes not named after one. **To Own** shifts the selected meshes back, as long as they
  aren't weighted to another component's bones. Typical use: Shift Imported Meshes, then Model Swap a coat onto the
  Body from the Body and Shirt pieces.
- **Set Up Exported Mod** runs after **Export Mod** and uses the XXMI Tools Dump and Output folders.
  **MergedSkeleton** gathers the original palettes of other components and skins shifted meshes against the
  merged palette. It moves borrowing vertices to the front and updates their vertex buffers, index buffers and
  shape key delta indices together. With **MergedSkeleton** off, setup adds none of its lines and warns about
  components that use merged indices, found by indices outside the component's original range or by the shift
  tools' tags: enable **MergedSkeleton**, or use **To Own** and export again. The eye toggles hide original
  components while keeping their bones available.
- **Offset** scales the character after skinning. With **Manual Scale** off, setup uses the custom
  model's fitted scale when available and otherwise lets Delayed fit at runtime. Turn on **Manual Scale** to
  enter a value, or use the eyedropper to copy a positive, uniform scale from the active Blender object.
- Setup keeps the original INI as `<ini>.offset-backup`. Export a fresh mod to upgrade an INI with older
  library hooks. Both toggles start off.

### XXMI Tools integration

Call `zzmi.generator.setup_export(ini_path, dump_path, ...)` after the ZZZ exporter writes its INI and buffers.
The package uses Python and NumPy and can be imported without Blender or the Toolbox. Pass the exported
component names with merged indices as `merged_components`, particularly when the used indices also fit the
component's local palette. The call accepts `merged`, `offset`, `hide`, and optional Offset values `scale`,
`vertical_offset`, and `hips`. It returns report lines, with a `WARNING` line when components use merged
indices without `merged`, and raises `SetupError` for unsupported exports.
`zzmi/mod_setup.py` adapts the existing Toolbox scene and export settings to this call.

## Layout

| Path             | Contents                                                                                                         |
|------------------|------------------------------------------------------------------------------------------------------------------|
| `__init__.py`    | Registers everything below after the rest of the toolbox, and the ZZMI Libraries panel                           |
| `zzmi/`          | ZZMI Offset and MergedSkeleton tools; `generator/setup.py` contains the post-export entry point |

## Tests

`blender -b --factory-startup --python tests/tests.py -- extension|legacy|legacy-guard`, from the add-on folder.
