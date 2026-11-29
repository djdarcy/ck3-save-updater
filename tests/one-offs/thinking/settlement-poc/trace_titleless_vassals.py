"""E56, a trace: where do the carried vassal contracts whose vassal holds no title come from? Runs an update
in-process with holdings_plan wrapped; after its first call, walks every vassal contract the transplant carries and
classifies its vassal by his REFERENCE domain:

- joined: every title he holds is joined to the campaign's (the campaign's holder keeps it) -- E56's hypothesis 1
- not carried: some title is neither joined nor carried (it is not in the output)
- carried, held: at least one title is carried, and kept for him (not given to another by a plan)
- carried, given away: carried titles, all given to another by settle_plan / holdings_plan
- no domain: he held nothing in the reference either
- the vassal is joined: the vassal is a campaign character (his domain in the output is the campaign's)

    python -I tests/one-offs/thinking/settlement-poc/trace_titleless_vassals.py route|v17 <scratch_dir>

Writes the update's output only under <scratch_dir>; reads the arm's input and the 1.21 reference.
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ck3_save_migrator import transplant as TR          # noqa: E402
from ck3_save_migrator import cli                        # noqa: E402

INPUTS = {
    "route": ROOT / "private/data/originals/save games/Arch-Abbot_Beidh_of_Omni_Church_Council_987_10_27_husband_died.ck3",
    "v17": Path.home() / "Documents/Paradox Interactive/Crusader Kings III/save games/MIGRATE_TEST__v17.ck3",
}
REFERENCE = ROOT / "private/data/originals/reference-1.21/ref_1_21_987_10_27.ck3"

_orig = TR.Transplant.holdings_plan
_done: set = set()


def traced(self):
    out = _orig(self)
    if id(self) in _done:
        return out
    _done.add(id(self))
    tmap, cm = self.tr.spaces["title"], self.tr.spaces["character"]
    keys = self.title_keys()
    given = set(out["titles"]) | set(self.settle_plan())      # ref titles a plan gives to someone
    kinds, ex = Counter(), defaultdict(list)
    ents = self.entries(TR.CARRIED["vassal_contract"])
    for i in sorted(self.carry["vassal_contract"]):
        b = self.ref[ents[i].start:ents[i].end]
        v = re.search(rb"\n\t+vassal=(\d+)", b)
        lg = re.search(rb"\n\t+liege=(\d+)", b)
        if not v:
            continue
        vid = int(v.group(1))
        if vid in cm.join:
            kind = "the vassal is joined"
        else:
            ch = self.character(vid)
            m = re.search(rb"\n\t\tdomain=\{([^}]*)\}", self.ref[ch[1].start:ch[1].end]) if ch else None
            dom = [int(t) for t in (m.group(1).split() if m else [])]
            carried = [t for t in dom if t in self.carry["title"]]
            if not dom:
                kind = "no domain"
            elif all(t in tmap.join for t in dom):
                kind = "joined"
            elif carried and any(t not in given for t in carried):
                continue                                   # he holds a carried title in the output: not E56
            elif carried:
                kind = "carried, given away"
            else:
                kind = "not carried"
            if len(ex[kind]) < 5:
                ex[kind].append((i, vid, int(lg.group(1)) if lg else None, [keys.get(t, t) for t in dom][:4]))
        kinds[kind] += 1
    print(f"TRACE carried contracts {len(self.carry['vassal_contract'])}; titleless vassals by kind: {dict(kinds)}",
          flush=True)
    for k, rows in ex.items():
        print(f"TRACE   {k}: {rows}", flush=True)
    return out


TR.Transplant.holdings_plan = traced

if __name__ == "__main__":
    arm, out_dir = sys.argv[1], Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    sys.exit(cli.main(["update", str(INPUTS[arm]), "--reference", str(REFERENCE), "--custom-faith-as", "faith",
                       "--auto", "all", "--force", "-o", str(out_dir / f"trace_{arm}.ck3")]))
