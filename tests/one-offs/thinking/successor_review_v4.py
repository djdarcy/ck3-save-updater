"""The successor review page, v4: one card per 1.20 building family the 1.21 update has no successor for yet, to go
through with djdarcy in a browser.

djdarcy, 2026-11-29 (HOLD): "This feels like a job of mapping between either icons / items of similar values /
similar names and we can go through the html file together if you like. It might be time for an update of that doc (or
a new doc?)". And on the picture-and-key rule: "the icons seem to get reused across a number of buildings so it seems
like it needs to be more sensitively chosen". So each card sets the 1.20 building beside its candidates by all three:
the picture, the effects (the values), and the name, with where each can stand.

The families are the ones the parity check counts as lost for want of a successor (parity_built_improvements.py
--json on v17 against the game's own load of our 0.6.167 output: 28 families, 10,338 buildings), ordered by count. The
candidates and the pick come from the 2026-11-25 proposal (notes/testing/2026-11-25__22-51-12__claude_proposed-
successors-for-the-61-open-building-families.md), its order kept; then every other 1.21 building that reuses the old
picture, or a file of the same name, so a shared picture never decides alone.

Each card: the 1.20 building (icon, its effects at the tier most of v17's stand at, the holdings it stood on, what the
proposal says it did); each candidate (icon, effects at the same tier or its nearest, the districts that host it and
whether they are gated, its own build gate, the district level each tier needs, and why it is a candidate); the
proposal's pick, confidence, and what is lost or gained. djdarcy marks: this one / another (named) / none. Answers
stay in the browser and download as JSON (successor-review-v4-answers.json).

    python -I tests/one-offs/thinking/successor_review_v4.py <parity.json> <out.html> [--game G121] [--old G120]

Reads the two games' building definitions and icons, the parity JSON and the proposal; writes only <out.html>
(self-contained: icons embedded). Default games: the installed 1.21 (discovery) and the kept 1.20.1.2 public files.
"""
from __future__ import annotations

import base64
import html
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import host_rules  # noqa: E402
from ck3_save_migrator.gamediff import entries, tokens  # noqa: E402

PROPOSAL = ROOT / "private/claude/notes/testing/2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-building-families.md"
OLD_GAME = ROOT / "private/data/versions/1.20.1.2_public/game"
ICON_DIR = Path("gfx/interface/icons/building_types")
MAX_EXTRA = 6          # same-picture candidates beyond the proposal's own, per card


def fam(k: str) -> str:
    return re.sub(r"_\d+$", "", k)


def tier(k: str) -> int:
    m = re.search(r"_(\d+)$", k)
    return int(m.group(1)) if m else 0


# ------------------------------------------------------------------------------------------- building definitions
def definitions(game: Path) -> dict[str, dict]:
    """building key -> {icon, effects: [(block, key, value)], needs: [(category, fills)], file}, from common/buildings,
    with each file's @variables resolved."""
    out: dict[str, dict] = {}
    for f in sorted((game / "common" / "buildings").rglob("*.txt")):
        raw = f.read_bytes()
        t = tokens(raw)
        vars_ = {m.group(1): m.group(2) for m in re.finditer(rb"^\s*(@[\w]+)\s*=\s*(-?[\d.]+)", raw, re.M)}
        val = lambda b: vars_.get(b, b).decode("utf-8", "replace")          # noqa: E731
        for key, v, j in entries(t):
            if t[v] != b"{":
                continue
            name = key.decode("utf-8", "replace")
            if name.startswith("@"):
                continue
            rec = {"icon": None, "effects": [], "needs": [], "file": f.relative_to(game).as_posix()}

            def walk(s, e, block):
                for k, vv, jj in entries(t, s, e):
                    kk = k.decode("utf-8", "replace")
                    if kk == "type_icon" and t[vv] != b"{":
                        rec["icon"] = t[vv].decode("utf-8", "replace").strip('"')
                    elif kk == "trade_good_need" and t[vv] == b"{":
                        fl = {k2.decode(): t[v2].decode("utf-8", "replace") for k2, v2, _ in entries(t, vv + 1, jj)
                              if t[v2] != b"{"}
                        rec["needs"].append((fl.get("trade_good_category", fl.get("trade_good", "?")),
                                             fl.get("can_be_filled_multiple_times", "1")))
                    elif t[vv] == b"{":
                        if kk in ("asset", "assets", "flag", "ai_value", "is_enabled", "can_construct",
                                  "can_construct_potential", "can_construct_showing_failures_only", "cost"):
                            continue
                        walk(vv + 1, jj, kk if kk.endswith("modifier") else block)
                    elif block:
                        rec["effects"].append((block, kk, val(t[vv])))
            walk(v + 1, j, "")
            out[name] = rec
    return out


def script_values(game: Path) -> dict[str, str]:
    """name -> its number, for the named values buildings use, from common/script_values. A value is a number, an
    @variable, or @[arithmetic over @variables] (poor_building_tax_tier_2 = @[poor_tax_tier_2]; @poor_tax_tier_2 =
    @[poor_tax_tier_1 + poor_tax_scale_addition_per_tier]): names are substituted recursively, and the arithmetic is
    evaluated only once the text holds nothing but digits, operators and brackets. Anything else stays unresolved."""
    raw: dict[str, str] = {}
    for f in sorted((game / "common" / "script_values").glob("*.txt")):
        text = f.read_text(encoding="utf-8-sig", errors="replace")
        for m in re.finditer(r"^(@?[A-Za-z_]\w*)\s*=\s*(-?\d+(?:\.\d+)?|@\w+|@\[[^\]\n]*\])\s*(?:#.*)?$", text, re.M):
            raw[m.group(1)] = m.group(2)
    memo: dict[str, float | None] = {}

    def value(name: str, depth: int = 0) -> float | None:
        """``name`` is an exact key: "@x" is the variable, "x" the named value (the two often share a name:
        normal_maa_damage_tier_2 = @normal_maa_damage_tier_2)."""
        if name in memo:
            return memo[name]
        if depth > 30 or name not in raw:
            return None
        v = raw[name]
        expr = v[2:-1] if v.startswith("@[") else v
        out = []
        for tok in re.findall(r"@?[A-Za-z_]\w*|-?\d+(?:\.\d+)?|[-+*/()]|\S", expr):
            if re.fullmatch(r"@?[A-Za-z_]\w*", tok):
                # @x is the variable; a bare name inside @[...] is the variable when one exists
                key = tok if tok.startswith("@") else ("@" + tok if "@" + tok in raw else tok)
                sub = value(key, depth + 1) if key != name else None
                if sub is None:
                    memo[name] = None
                    return None
                out.append(f"({sub!r})")
            else:
                out.append(tok)
        text = "".join(out)
        if not re.fullmatch(r"[\d.()+\-*/ e]*", text):
            memo[name] = None
            return None
        try:
            memo[name] = float(eval(text, {"__builtins__": {}}, {}))     # digits and operators only, checked above
        except (SyntaxError, ZeroDivisionError, TypeError):
            memo[name] = None
        return memo[name]

    out = {}
    for k in raw:
        if not k.startswith("@"):
            v = value(k)
            if v is not None:
                out[k] = f"{v:g}"
    return out


CONDITIONS = {"parameter", "not_parameter", "trade_good", "terrain", "is_coastal", "is_riverside", "has_trait",
              "government_has_flag", "culture", "faith", "always"}


def b64(png_bytes: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode()


def icon_png(path: Path | None, size: int = 64) -> str:
    """A DDS silhouette flattened onto white (as icon_clip_1_21.py does), as an embedded PNG; "" when missing."""
    if not path or not path.is_file():
        return ""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    buf = io.BytesIO()
    bg.convert("RGB").resize((size, size)).save(buf, format="PNG")
    return b64(buf.getvalue())


# --------------------------------------------------------------------------------------------------- the proposal
def proposal_rows() -> dict[str, dict]:
    """family -> the proposal table's cells (seen, did, icon evidence, successors, confidence, lost/gained, needs)."""
    rows = {}
    for line in PROPOSAL.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or line.startswith("| family") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) < 9 or not re.fullmatch(r"[a-z_]+", cells[0]):
            continue
        succ = re.findall(r'building = "(\w+)"(?:, district = "(\w+)")?', cells[4])
        rows[cells[0]] = {"seen": cells[1], "did": cells[2], "icons": cells[3], "successors_text": cells[4],
                          "successors": succ, "confidence": cells[5], "lost": cells[6], "needs": cells[7]}
    return rows


# ------------------------------------------------------------------------------------------------------- the page
def esc(s) -> str:
    return html.escape(str(s))


def effects_html(rec: dict | None, limit: int = 14, sv: dict | None = None) -> str:
    if not rec:
        return "<span class=dim>(no definition found)</span>"
    sv = sv or {}
    eff = rec["effects"]

    def line(b, k, v):
        where = f" <span class=dim>{esc(b.replace('_modifier', ''))}</span>"
        if k in CONDITIONS:
            return f"<span class=dim>if {esc(k)} {esc(v)}</span>"
        num = sv.get(v)
        return f"{esc(k)} = <b>{esc(num if num is not None else v)}</b>" + (
            f" <span class=dim>({esc(v)})</span>" if num is not None else "") + where
    lines = [line(b, k, v) for b, k, v in eff[:limit]]
    if len(eff) > limit:
        lines.append(f"<span class=dim>... and {len(eff) - limit} more</span>")
    if rec["needs"]:
        lines.append("<span class=dim>needs: " + esc(", ".join(f"{c} (x{n})" for c, n in rec["needs"])) + "</span>")
    return "<br>".join(lines) or "<span class=dim>(no modifiers)</span>"


def main(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("parity")
    ap.add_argument("out")
    ap.add_argument("--game")
    ap.add_argument("--old", default=str(OLD_GAME))
    a = ap.parse_args(argv)
    if a.game:
        game = Path(a.game)
    else:
        from ck3_save_migrator.toolbox.arenas import game_dir
        game = Path(game_dir(None))
    old = Path(a.old)

    parity = json.loads(Path(a.parity).read_text(encoding="utf-8"))
    lost = [r for r in parity["rows"] if r["verdict"] == "lost (no successor)"]
    count = Counter(fam(r["building"]) for r in lost)
    tiers = defaultdict(Counter)
    on = defaultdict(Counter)
    for r in lost:
        tiers[fam(r["building"])][tier(r["building"])] += 1
        on[fam(r["building"])][r["holding"]] += 1

    prop = proposal_rows()
    new_defs, old_defs = definitions(game), definitions(old)
    sv_new, sv_old = script_values(game), script_values(old)      # each game's own numbers
    rules = host_rules.load(game)
    new_by_fam = defaultdict(list)
    for k in new_defs:
        new_by_fam[fam(k)].append(k)
    old_by_fam = defaultdict(list)
    for k in old_defs:
        old_by_fam[fam(k)].append(k)
    icons_root = game / ICON_DIR
    by_name = {}
    for p in icons_root.rglob("*.dds"):
        by_name.setdefault(p.stem, []).append(p)

    def icon_file(ic: str | None, old_side: bool) -> Path | None:
        if not ic:
            return None
        stem = Path(ic).stem
        if old_side:
            # 1.20 names its pictures icon_building_<x>.dds / icon_structure_<x>.dds; 1.21 keeps them as
            # old_buildings/<x>.dds (icon_building_warcamps -> old_buildings/warcamps)
            stem = re.sub(r"^icon_(?:building|structure)_", "", stem)
            p = icons_root / "old_buildings" / (stem + ".dds")
            return p if p.is_file() else None
        p = icons_root / ic
        if p.suffix == ".dds" and p.is_file():
            return p
        cands = [q for q in by_name.get(stem, []) if q.parent.name != "old_buildings"]
        return cands[0] if cands else None

    # which 1.21 families draw which picture (by file, and by name)
    users_name = defaultdict(set)
    for k, rec in new_defs.items():
        p = icon_file(rec["icon"], False)
        if p:
            users_name[p.stem].add(fam(k))

    def fam_icon(defs: dict, by_fam: dict, f: str) -> str | None:
        """A family's picture: its lowest tier that declares one (later tiers inherit it and declare none)."""
        for k in sorted(by_fam.get(f, []), key=tier):
            if defs[k]["icon"]:
                return defs[k]["icon"]
        return None

    def rep(keys: list[str], want: int) -> str | None:
        """The tier ``want`` of a family, else the nearest below, else its lowest."""
        ks = sorted(keys, key=tier)
        below = [k for k in ks if tier(k) <= want]
        return (below[-1] if below else ks[0]) if ks else None

    def hosts(f: str) -> list[tuple[str, bool, str]]:
        return sorted((d, x.gated, x.kind) for d, x in rules.districts.items() if any(fam(b) == f for b in x.buildings))

    cards = []
    for f, n in count.most_common():
        p = prop.get(f, {})
        main_tier = tiers[f].most_common(1)[0][0]
        okey = rep(old_by_fam.get(f, []), main_tier)
        orec = old_defs.get(okey)
        oicon_path = icon_file(fam_icon(old_defs, old_by_fam, f) or f, True) or icon_file(f, True)
        cands: list[dict] = []
        seen = set()
        for b, d in p.get("successors", []):
            cf = fam(b)
            if cf not in seen:
                seen.add(cf)
                cands.append({"family": cf, "why": "the proposal" + (f" (in {d})" if d else ""), "from": "proposal"})
        # the proposal's prose: a question ("question: storehouses"), a district as the successor ("the military
        # district's own picture; pb_military"), a resource group ("forestry_district through R46")
        # the table syntax's own keys are left out: `district = "villages_district"` names where a successor stands,
        # not another successor
        prose = re.sub(r'\b(?:building|district)\s*=\s*"\w+"', " ", p.get("successors_text", ""))
        for word in re.findall(r"[a-z][a-z_]+[a-z]", prose):
            if word in new_by_fam and word not in seen and word != f:
                seen.add(word)
                cands.append({"family": word, "why": "named in the proposal's text", "from": "proposal"})
            elif word in rules.districts and rules.districts[word].primary:
                pf = fam(rules.districts[word].primary)
                if pf not in seen and pf in new_by_fam:
                    seen.add(pf)
                    cands.append({"family": pf, "why": f"the {word} itself, by its primary building (named in the "
                                                       "proposal's text)", "from": "proposal"})
        # the same picture: by file (the old picture itself is under old_buildings/, so by the file's name too)
        stem = oicon_path.stem if oicon_path else f
        extra = sorted(users_name.get(stem, set()) - seen - {f})
        main_holding = on[f].most_common(1)[0][0] if on[f] else ""
        main_districts = rules.holdings.get(main_holding, (set(), ""))[0]
        extra.sort(key=lambda g: (not any(d in main_districts for d, _, _ in hosts(g)), g))
        for g in extra[:MAX_EXTRA]:
            seen.add(g)
            cands.append({"family": g, "why": f"draws a picture named {stem}", "from": "picture"})
        if f in new_by_fam and f not in seen:
            cands.insert(0, {"family": f, "why": "the same key exists in 1.21", "from": "key"})
        for c in cands:
            ck = rep(new_by_fam.get(c["family"], []), main_tier)
            rec = new_defs.get(ck)
            c["key"] = ck
            c["rec"] = rec
            c["eff"] = effects_html(rec, sv=sv_new)
            c["icon"] = icon_png(icon_file(fam_icon(new_defs, new_by_fam, c["family"]), False))
            c["hosts"] = hosts(c["family"])
            c["on_main"] = any(d in main_districts for d, _, _ in c["hosts"])
            keys = sorted(new_by_fam.get(c["family"], []), key=tier)
            c["levels"] = [rules.level_req.get(k, 1) for k in keys]
            c["gate"] = rules.b_potential.get(ck or "", "")
        cards.append({"family": f, "n": n, "tiers": dict(sorted(tiers[f].items())), "on": dict(on[f].most_common()),
                      "okey": okey, "oeff": effects_html(orec, sv=sv_old), "main_tier": main_tier,
                      "oicon": icon_png(oicon_path), "p": p, "cands": cands,
                      "pick": fam(p["successors"][0][0]) if p.get("successors") else None})
    Path(a.out).write_text(render(cards), encoding="utf-8")
    print(f"wrote {a.out}: {len(cards)} cards, {sum(c['n'] for c in cards):,} buildings; "
          f"{sum(1 for c in cards if c['pick'])} with a proposal pick")
    return 0


def render(cards: list[dict]) -> str:
    out = []
    for i, c in enumerate(cards):
        p = c["p"]
        hold = ", ".join(f"{h.replace('_holding', '')} {n:,}" for h, n in c["on"].items())
        tiers = ", ".join(f"t{t}: {n:,}" for t, n in c["tiers"].items())
        opts = []
        for j, x in enumerate(c["cands"]):
            pick = x["family"] == c["pick"]
            hosts = "; ".join(f"{d.replace('_district', '')}" + (" (gated)" if g else "") + (f" [{k}]" if k != "regular" else "")
                              for d, g, k in x["hosts"][:5]) or "<b>no district hosts it</b>"
            gate = (f"<br><span class=dim>its own build gate: {esc(x['gate'][:220])}"
                    f"{'...' if len(x['gate']) > 220 else ''}</span>") if x["gate"] else ""
            lv = " / ".join(str(v) for v in x["levels"]) or "-"
            opts.append(f"""<label class="opt{' pick' if pick else ''}"><input type=radio name="c{i}" value="{esc(x['family'])}">
<img src="{x['icon']}" alt=""><div class=cand><b>{esc(x['family'])}</b>{' &larr; the proposal&#39;s pick' if pick else ''}
<span class=dim>({esc(x['why'])}{'; hosted on ' + esc(next(iter(c['on']), '')) .replace('_holding', '') if x['on_main'] else ''})</span>
<div class=cols><div class=eff><span class=dim>{esc(x['key'] or '')}</span><br>{x['eff']}</div>
<div class=where>districts: {hosts}<br>district level per tier: {esc(lv)}{gate}</div></div></div></label>""")
        out.append(f"""<div class=card data-key="{esc(c['family'])}" id="{esc(c['family'])}">
<div class=head><img src="{c['oicon']}" alt=""><div><h3>{i + 1}. {esc(c['family'])} <span class=n>{c['n']:,} in v17</span></h3>
<span class=dim>tiers {esc(tiers)} &middot; on {esc(hold)}</span><br>
<b>1.20 {esc(c['okey'] or '')}</b> <span class=dim>(tier {c['main_tier']}, where most of v17's stand; each
candidate below at the same tier or its nearest)</span><div class=eff>{c['oeff']}</div>
<div class=prop>what it did (the proposal): {esc(p.get('did', '-'))}<br>
pictures: {esc(p.get('icons', '-'))}<br>
proposal: <b>{esc(c['pick'] or 'no pick')}</b> &middot; confidence <b>{esc(p.get('confidence', '-'))}</b><br>
lost or gained: {esc(p.get('lost', '-'))}</div></div></div>
{''.join(opts)}
<label class=opt><input type=radio name="c{i}" value="__another"><div class=cand><b>another</b>: <input class=other placeholder="the 1.21 building (key)"></div></label>
<label class=opt><input type=radio name="c{i}" value="__none"><div class=cand><b>none</b> (no successor: refund it, once refunds exist; named in the report)</div></label>
<input class=note placeholder="note (optional)"></div>""")
    toc = " &middot; ".join(f'<a href="#{esc(c["family"])}">{esc(c["family"])}</a> {c["n"]:,}' for c in cards)
    key = "successor-review-v4-2026-11-29"
    return f"""<!DOCTYPE html><html><head><meta charset=utf-8><title>Successor review v4: 1.20 buildings with no 1.21 successor yet</title>
<style>
body{{font:14px system-ui,sans-serif;max-width:1150px;margin:20px auto;background:#f4f4f4;color:#222}}
.card{{background:#fff;border-radius:8px;padding:12px 14px;margin:14px 0;box-shadow:0 1px 3px #0002}}
h3{{margin:0 0 4px}} .n{{font-weight:normal;color:#666;font-size:13px}}
img{{width:64px;height:64px;border:1px solid #ddd;flex:none}} .head{{display:flex;gap:14px;align-items:flex-start}}
.dim{{color:#888;font-size:12px}} .eff{{font-size:12px;margin:4px 0}} .prop{{font-size:12px;background:#f7f7fa;padding:6px;border-radius:4px;margin-top:6px}}
.opt{{display:flex;gap:10px;align-items:flex-start;padding:8px;margin:8px 0;border:1px solid #eee;border-radius:6px;cursor:pointer}}
.opt.pick{{border-color:#4a8;background:#f3fbf6}} .cand{{flex:1}} .cols{{display:flex;gap:18px}} .cols>div{{flex:1}}
.where{{font-size:12px;color:#444}} .done{{outline:2px solid #4a8}} .note{{width:70%;margin-top:6px}} .other{{width:260px}}
#bar{{position:sticky;top:0;background:#222;color:#fff;padding:8px 12px;border-radius:6px;z-index:9}} #bar button{{margin-left:8px}}
.toc{{font-size:12px;line-height:1.8}}
</style></head><body>
<div id=bar><span id=count></span><button onclick="copyOut()">Copy answers</button><button onclick="dl()">Download answers</button></div>
<h1>Successor review v4: what each 1.20 building becomes in 1.21</h1>
<p>One card for each 1.20 building family the update has no 1.21 successor for yet: {len(cards)} families,
{sum(c['n'] for c in cards):,} buildings in your 1.20 campaign (v17), the largest first. Each card shows the old building's
picture and effects beside each candidate's: the picture, the values, and the name side by side, since a picture is
reused across many buildings. The first candidates are the 2026-11-25 proposal's, in its order (its pick is green);
then other 1.21 buildings that draw a picture of the same name. Under each candidate: the districts that can host it
(gated means the district has its own build condition), the district level each of its tiers needs, and its own build
gate. Named values are shown as their number, each from its own game (the name in grey). <b>1.21 rescaled them</b>:
a tier-2 poor tax is 0.4 in 1.20 and 0.2 in 1.21, a tier-2 men-at-arms damage 0.2 and 0.1, so compare a 1.20 number
with the 1.21 numbers around it, not by size alone. Mark one candidate, <b>another</b> (type its key), or <b>none</b>.
Answers are kept in this browser;
<b>Download answers</b> saves them as a file.</p>
<div class=toc>{toc}</div>
{''.join(out)}
<script>
const K='{key}';
const st=JSON.parse(localStorage.getItem(K)||'{{}}');
const cards=[...document.querySelectorAll('.card')];
function save(){{const o={{}};cards.forEach(c=>{{const r=c.querySelector('input[type=radio]:checked');const n=c.querySelector('.note').value;
const other=c.querySelector('.other').value;
if(r||n)o[c.dataset.key]={{answer:r?(r.value==='__another'?('another: '+other):r.value==='__none'?'none':r.value):null,note:n||undefined}};
c.classList.toggle('done',!!r)}});localStorage.setItem(K,JSON.stringify(o));
document.getElementById('count').textContent=Object.values(o).filter(x=>x.answer).length+' of '+cards.length+' answered';return o}}
cards.forEach(c=>{{const v=st[c.dataset.key];if(v){{if(v.answer){{let a=v.answer,val=a;
if(a.startsWith('another: ')){{val='__another';c.querySelector('.other').value=a.slice(9)}}else if(a==='none')val='__none';
const r=[...c.querySelectorAll('input[type=radio]')].find(x=>x.value===val);if(r)r.checked=true}}
if(v.note)c.querySelector('.note').value=v.note}}
c.addEventListener('change',save);c.querySelectorAll('input:not([type=radio])').forEach(x=>x.addEventListener('input',save))}});
save();
function out(){{return JSON.stringify({{page:K,answers:save()}},null,1)}}
function copyOut(){{navigator.clipboard.writeText(out())}}
function dl(){{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out()],{{type:'application/json'}}));a.download='successor-review-v4-answers.json';a.click()}}
</script></body></html>"""


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
