# Lesson 8 · Start here

Open the PDF first. The Quarto source with the same name is for editing. The two snapshots, listening examples, exercises and Python dependencies are included. No repository, account, API key, GPU or model download is required. Use a new folder and a standard Python 3.12 installation with venv and pip.

## Listen first

Play listen/A.mid, B.mid and C.mid with the same MIDI player and sound bank. Sing the phrase on page 1. Make a prediction in worksheet.md before opening listen/edit.json. These files contain note and instrument instructions. Use a MIDI player with an instrument bank if your default player is silent.

## Set up once

Unzip the entire folder before opening a terminal there. On macOS or Linux use the commands below. Use `python3.12` in place of `python3` if necessary.

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index --find-links wheels -r before/requirements.txt
python run_checks.py
~~~

On Windows, PowerShell can use the interpreter directly.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --find-links wheels -r before/requirements.txt
.\.venv\Scripts\python.exe run_checks.py
~~~

For the subsequent page commands on Windows, run `.venv\Scripts\activate.bat` in Command Prompt at the package root or use the full virtual environment interpreter path. Run one snapshot at a time. Avoid running pytest from the root because both snapshots have a package named accomp.

## Work in this order

1. `before` preserves the original Python logic. Run the commands on pages 3–9 there. Six tests are deliberately marked as expected failures. Use `--runxfail` to see the errors. A failed reproduction command is expected here.
2. `after` contains the six repairs and two new teaching modules. Rerun the same tests from that directory. `python -m pytest -q` should report 50 passes. Read `evidence/six_fixes.diff` as a text comparison. There is no need to apply the patch.
3. In `after`, run `python lesson8_plan.py`. Seven training rows illustrate the two targets. Use `python lesson8_edit.py my_take` to export a new S01 comparison. Pick a fresh folder name on each run.
4. At the root, complete `practice.py` and `worksheet.md`. The starter intentionally raises NotImplementedError until you fill in the function. The 50 reference tests do not depend on this assignment. The worked solution is in `answers/practice.py`.
5. Send back your completed practice.py and worksheet.md in a small ZIP. Do not include the virtual environment, private data or personal recordings.

## What the files demonstrate

The short checker launches separate Python processes for each snapshot. It verifies the expected tests, loaded examples, regenerated MIDI and two stored metrics. It never calls the network or reads a test split. A full corpus audit is optional and needs the existing private v1 archive. See evidence/README.md for the source and exact scope.

The workshop deliberately fixes the sample, meter and edit window for the export comparison. A text-to-edit model, a general score editor, an audio transcriber and a full v2 renderer have not been implemented here.
