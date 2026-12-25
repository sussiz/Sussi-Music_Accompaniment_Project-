# What you can reproduce

The seven rows in after/examples are byte-for-byte copies from the project’s v1 training split. The six chord windows were selected to show specific failures and successes. The piano example is from Mendelssohn’s Morgenlied, OpenScore 6989204. Do not add these copies to training or extrapolate from the class packet. The filenames preserve the original row IDs.

## Sources

- David Berger and Chuck Israels, [The Public Domain Song Anthology](https://doi.org/10.18130/V3/C4RD06), University of Virginia Dataverse, version 1.1. [Publisher’s information](https://aperio.press/news/2020-03-17-public-domain-song-anthology/). CC0 1.0.
- [OpenScore Lieder](https://fourscoreandmore.org/openscore/) and its contributors, snapshot 38c5db510224d9facdc4b08d741fc788cfb58ea8. The selected digital score carries the project’s CC0 notice. [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
- Lesson 7 S01 is the supplied four-bar teaching example. A and B are reproduced from the supplied rule and override. C shortens the original held piano events. These MIDI files contain no recorded performances.
- The original Python implementation is in before. six_fixes.diff records the change to the three source files and the review tests. The two Lesson 8 modules and their tests are additions.
- Wheel files are unmodified Python packages with their license information inside each distribution. Use them in a separate classroom virtual environment.

## Optional full checks

audit.json is the archived aggregate report from the parallel project study. The result was independently reproduced for this lesson. audit.py is the original calculation. The small packet does not contain the full corpus. The checks below require a separate authorized copy of Melody_Accompaniment_v1.zip with SHA-256
`7bdd453c3d9f07feadd1acadd1716017fa03070c3f92079bcabfef0f23a9f45e`.

From the packet root, replace the quoted path with your own authorized archive location.

```bash
python after/lesson8_plan.py "/path/to/Melody_Accompaniment_v1.zip"
python evidence/audit.py "/path/to/Melody_Accompaniment_v1.zip" > my_audit.json
python -c "import json; assert json.load(open('my_audit.json')) == json.load(open('evidence/audit.json'))"
```

The first command reads only both training splits. It evaluates timing and shape, with a narrow v1 compatibility check. It neither renders the corpus nor assigns new training labels. The second reads OpenScore train plus PDSA train and validation. It fits small frequency tables in memory. The validation comparison is exploratory. No held-out test examples are used. The lab score checks use time overlap and exact root change cells. They do not assess audible quality.
