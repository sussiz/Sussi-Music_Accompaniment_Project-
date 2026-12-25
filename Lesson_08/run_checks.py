"""Offline smoke check. Run from the unzipped root after installing the supplied wheels."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def run(folder, args, message):
    result = subprocess.run([sys.executable, "-B", *args], cwd=ROOT / folder,
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode or message not in result.stdout:
        raise SystemExit(result.stdout + "\nExpected " + message)
    print(folder, message)


if __name__ == "__main__":
    tests = ["-m", "pytest", "-p", "no:cacheprovider", "-q"]
    run("before", tests, "28 passed, 6 xfailed")
    run("after", tests, "50 passed")
    run("after", ["lesson8_plan.py"], "bridge score IDs 2")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "take"
        run("after", ["lesson8_edit.py", str(out)], "PASS 5/5")
        for name in ("A.mid", "B.mid", "C.mid"):
            if (ROOT / "listen" / name).read_bytes() != (out / name).read_bytes():
                raise SystemExit("Unexpected export " + name)
    print("A, B and C match the supplied MIDI files.")
    audit = json.loads((ROOT / "evidence" / "audit.json").read_bytes())["pdsa_root"]
    for key in ("triad_per_bar", "learned_sequence"):
        record = audit["metrics"][key]
        c = record["changes"]
        accuracy = round(100*record["correct_ticks"]/audit["validation_ticks"], 2)
        f1 = round(200*c["tp"]/(c["predicted"]+c["reference"]), 2)
        if (accuracy, f1) != (record["tick_pct"], record["boundary_f1_pct"]):
            raise SystemExit("Inconsistent stored counts")
        print(f"{key} root {accuracy:.2f}% and change F1 {f1:.2f}%")
    print("Ready for Lesson 8. The student exercise is checked separately.")
