"""The toolbox: small read-only tools that answer one question about saves, each a module with ``main(argv)``.

They are the shapes the project's one-off scripts kept re-writing (the survey of 2026-11-24: 13 shapes in 355
scripts), built once on the package's own readers. Each runs standing alone, ``python -m
ck3_save_migrator.toolbox.<name> ...``, takes its saves as ``label=path`` (``saves.py``), parses its arguments with
argparse, and writes nothing unless given a path to write to.

    record    one record's fields across saves, the differing fields marked
    holders   who holds what across saves: by person, by title, the largest holders, who changed rank
    census    which characters a reference save's history gives an id that a campaign save lacks
    relations every relation a save holds, compared before and after: kept, changed or gone
    databases how many entries each database holds in each save, and which fields its entries carry
    arenas    where an update's output disagrees with the settlement rule, county by county, by the rule's step
    logs      what the game's logs say, folded into families, compared between runs, or read as a listing
    probe     a copy of a save with one province changed for a game probe (districts, a size, met needs); --read
"""
