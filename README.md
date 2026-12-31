# BC Cloud V25: automatic bank software updates

One app on every BC/CSC agent PC. You upload a new version once, and every PC shows
**Update available**. The agent clicks **Update now**. BC Cloud then downloads the file,
checks its SHA-256, silently removes the old version, silently installs the new one
and checks that Windows now reports the new version.

## Files

| File | What it is |
|---|---|
| `bc_cloud.py` | The app window: bank filter (SBI, BOB, BOI, PNB, IDBI), software list, Update now, kiosk links |
| `updater.py` | The update engine: manifest, version check, download, uninstall, install, self-update |
| `config/manifest-v2.json` | **The only file you change to push updates.** Lives at `config/manifest-v2.json` in the GitHub repo (new name, so old V24.1 PCs are not affected) |
| `tools/publish.py` | Adds a new version to the manifest and fills in the SHA-256 for you |
| `BC_Cloud.spec`, `build.bat` | Build `dist\BC Cloud.exe` on Windows |
| `.github/workflows/build.yml` | Builds the exe on GitHub (Actions tab, then "Run workflow") |
| `tests/` | `python -m unittest discover -s tests` |

## First-time setup (once)

1. Copy everything into the `BC-Cloud` GitHub repo and push. `config/manifest-v2.json` must be
   on the `main` branch; the old app looked for it there and it was missing.
2. Build the exe: double-click `build.bat` on a Windows PC, or run the GitHub workflow.
3. Give the new `BC Cloud.exe` to the 500 agents **one last time**. After this, BC Cloud updates itself.

## Publishing a new version (every time)

Example: SBI sends a new MorphoAgent.

1. GitHub repo → **Releases** → **Draft a new release** → tag `morphoagent-1.11.24.100` →
   attach `MorphoAgentSetup.exe` → Publish. Right-click the file → copy the link.
2. On your PC, in the repo folder:
   ```
   python tools/publish.py morphoagent 1.11.24.100 MorphoAgentSetup.exe --url <copied link>
   git add config/manifest-v2.json
   git commit -m "MorphoAgent 1.11.24.100"
   git push
   ```
3. Done. Each PC checks when BC Cloud opens, every 6 hours, and when "Check again" is clicked.

New bank software (adds a new row only for that bank):
```
python tools/publish.py pnb-kiosk 3.2.0 PnbKioskSetup.msi --url <link> --name "PNB Kiosk Client" --bank pnb
```
Add `--mandatory` to install it automatically without the agent clicking anything.

New BC Cloud version: write what changed on top of `config/versions.json` (English and Telugu; only the Admin page shows it,
CSPs do not see it), change `APP_VERSION` in `updater.py`, build, upload the exe to a release, then
`python tools/publish.py app 25.0.1 "dist\BC Cloud.exe" --url <link>`. Agents see an orange
"Update BC Cloud" bar.

### The 3 rules that stop most problems

1. **`version` = exactly what Windows "Apps & features" shows** after installing (for example
   `5.0.0.10`, not `1.0.2`). If they differ, BC Cloud reports it once instead of reinstalling forever.
2. **The EXE needs silent arguments**, or the agent sees the setup wizard.
   Inno Setup: `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`, NSIS: `/S`, MSI: handled automatically.
3. **Never replace a file in an old release.** Make a new release, so the SHA-256 matches.

## What was wrong in the old BC Cloud V24.1

- `config/manifest.json` did not exist in the repo, so the online check always failed and
  every PC used the list built into the exe. New versions you uploaded never reached anyone.
- Online check read only the `packages` list, so MorphoAgent, L1 RD and PeriServices disappeared.
- Version check compared text (`"1.1.82.0" != "1.1.82"`, `"V1.0.3" != "1.0.3"`, and the `v` remover
  regex was broken), so PCs showed "Update available" forever. Also older vs newer was not checked.
- Manifest versions did not match the installers (L1 RD file is 5.0.0.10, manifest said 1.0.2;
  MorphoAgent file is 1.11.23.616, manifest said 1.0.3), so updates looped.
- Uninstall ran the raw `UninstallString`. For MSI software that is `MsiExec /I{...}`, which opens the
  repair screen instead of uninstalling. EXE uninstallers opened their wizard and waited.
- Uninstall ran on the window thread, so the app froze ("Not responding") during updates.
- L1 RD and MorphoAgent had no silent arguments, so their wizards appeared.
- No SHA-256 for any file, so a broken or swapped download would still be installed.
- PeriServices download link returns 404. GPS Service pointed to the CH341 driver file.
- If a program was detected without a version, it was treated as up to date and never updated.
- `detect_single_package` was written twice; the first copy was never used.

## Before rolling out to all 500

Test on 2 or 3 PCs first. Check in "Apps & features" that the names match the `match`
patterns in the manifest and the versions match `version`. Logs: `C:\ProgramData\BC Cloud\logs\`.
