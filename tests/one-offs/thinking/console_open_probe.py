"""Does game_ui.console_state tell an open debug console from a closed one on real shots? (E57, unit 4's fix.)

Known answers, by eye (2026-11-29): the 1.20 proof run of 2026-11-28 (`private/data/runs/2026-11-28__20-27-01__
proof-120-0.6.167`) has the console open in shots 003-010; the route proof run (`...20-20-51__proof-route-0.6.167`)
has it closed in 003-010; shots 001-002 of both are loading screens (closed).
PREDICTION (written before the first run): open 8 of 8 in the 1.20 run's 003-010, closed in every other shot.
CONTROL: the loading screens and the route's in-game shots must all read closed; one "open" among them and the test
mistakes something flat for the console.

Read-only. Usage: python -I tests/one-offs/thinking/console_open_probe.py RUN_SHOTS_FOLDER [...]
"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import game_ui as G  # noqa: E402

for d in sys.argv[1:]:
    states = []
    for p in sorted(Path(d).glob("*.webp")):
        states.append(f"{p.name[:3]} {G.console_state(Image.open(p))}")
    print(f"{Path(d).parent.name}:\n    " + "\n    ".join(states))
