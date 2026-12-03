# Quick update: the new, simpler demo page (Windows)

1. Download the new `campus-astar.zip` into Downloads.
2. Open PowerShell and paste blocks 1 to 4 below (they back up `C:\campus-astar`, then copy the new code over it without deleting anything).
3. Rebuild the University of Windsor demo:

```powershell
cd C:\campus-astar
python -m pip install -r requirements.txt   # now includes scikit-learn, which the Windsor map needs
python main.py demo --place "University of Windsor, Windsor, Ontario, Canada"
start demo\campus_demo.html
```

4. In the browser press **F11** for full screen before presenting. The controls are on the left, so nothing gets cut off;
   the technical part (A*, nodes expanded, batch tests) is under **How it works** at the top right.

If the old page still shows, press Ctrl+F5 to reload.

---

# Updating C:\campus-astar without deleting anything (Windows PowerShell)

These commands take the newest `campus-astar*.zip` in your Downloads folder (so `campus-astar (3).zip` is fine),
unzip it to a temporary folder, and copy it over `C:\campus-astar`.

- New files are added and changed files are overwritten. **Nothing in C:\campus-astar is deleted.**
- Your own outputs are left alone: `results\`, `demo\`, `field_check.csv`, `field_check.png` and `elevation_cache.json`
  are skipped, so your University of Windsor results and walked times survive. Re-run the commands afterwards to refresh them.
- Step 1 makes a dated backup first, so you can always go back.

Open PowerShell and paste one block at a time:

```powershell
# 1) Back up the current folder (optional but recommended)
Copy-Item "C:\campus-astar" "C:\campus-astar-backup-$(Get-Date -Format yyyyMMdd-HHmm)" -Recurse

# 2) Find the newest campus-astar zip in Downloads (works with names like "campus-astar (3).zip")
$zip = Get-ChildItem "$env:USERPROFILE\Downloads\campus-astar*.zip" |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
"Using $($zip.FullName)"

# 3) Unzip into a temporary folder (only this temp folder is cleared)
$tmp = Join-Path $env:TEMP "campus-astar-update"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive -Path $zip.FullName -DestinationPath $tmp -Force
$src = Join-Path $tmp "campus-astar"

# 4) Copy over C:\campus-astar: adds and overwrites, never deletes; keeps your results and field data
robocopy $src "C:\campus-astar" /E /XD results demo __pycache__ /XF field_check.csv field_check.png elevation_cache.json /NFL /NDL /NP
"Robocopy exit code $LASTEXITCODE (0-7 = OK, 8+ = something failed)"
```

`robocopy` ships with Windows. Without `/MIR` or `/PURGE` it never removes files from the destination.

## Then check and refresh

```powershell
cd C:\campus-astar
python -m pip install -r requirements.txt
python -m pytest -q tests

$place = "University of Windsor, Windsor, Ontario, Canada"
python main.py demo     --place $place
python main.py research --place $place
python main.py batch    --place $place --trips 300 --combos all
```

If you also want the sample-campus results and demo from the zip (for comparison), copy those folders under a different
name so nothing of yours is replaced:

```powershell
robocopy "$src\results" "C:\campus-astar\results_sample" /E /NFL /NDL /NP
robocopy "$src\demo"    "C:\campus-astar\demo_sample"    /E /NFL /NDL /NP
```
