# Build Sapiens v3

The build starts from the v2.1 OTF masters and SVG specimen in [sources/v2.1](sources/v2.1). The masters carry the original Caveman attribution to Mew Too and Cannot Into Space Fonts in their font metadata. [OFL.txt](OFL.txt) contains the full license and the Caveman reserved font name.

Use Python 3.13 with the pinned FontTools version. From the checkout root, run these commands in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python scripts/build.py
```

The script rebuilds both OTFs and the SVG from the committed inputs. It checks the glyph mappings, outline edits, weight pairing, Croatian coverage, and `ss01` before comparing the output bytes with the approved files in [fonts](fonts). It then writes `build/Sapiens-Font.zip` with both OTFs, the SVG, and `OFL.txt`.

For GitHub releases, keep the asset name **Sapiens-Font.zip** so the download link in the README continues to work.
