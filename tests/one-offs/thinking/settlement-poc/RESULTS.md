# Settlement POC: results (2026-11-25 14:02, the lead)

The question: can djdarcy's point-based settlement (vault note `notes/engine/2026-11-25__13-55-43__both_settlement-by-points-who-gets-a-new-title.md`) decide every capital case on record, as a pure function, without the game? Run: `python -I tests/one-offs/thinking/settlement-poc/settle.py`. Real arenas: the route's 31 capital barons the 1.20 step's settling left landless (rebuilt as they stood before it, from the pair's route report and output), and the 1.20 path's 24 counties whose capital someone other than the count holds (from `private/data/b4/kinda/e39_build.ck3`). Synthetic: four degenerate arenas and an order test.

## Arms, predictions written before the run

| arm | prediction | observed | verdict |
|---|---|---|---|
| C1 control: P.4's weights against assumed | the two differ, on the three ties at least | differ on 15 of the route's 31 and 14 of the 1.20 path's 24, the three ties (c_vianden, c_schwerin, c_trapani) among them | the instrument can tell rules apart |
| C2 control: order | a total ranking gives one winner over all 24 orders; a non-transitive comparator does not | one winner; the rock-paper-scissors comparator gives three | the order test can see order dependence |
| A1 assumed, weighted sum (barony 1, context 0.5, above a count 0.5, player 10) | nobody landless; ways 1 to 3 as ruled | **13 landless** (the route's 10 second-way cases; c_corfu, c_lxj_fengzhou, c_venaissin); c_viennois to the baron; the Song four to Jiong | **refuted** |
| A3 fallback: the weighted sum among feasible winners, with three hard rules (his primary; a capital held from above is left; nobody landless) | every ruling reproduced | 0 landless on both paths; route 25 baron counts and 6 swaps; the Song four left; c_viennois kept by Ekkehard with b_vienne left to its baron | survived, but needs three rules beside the points |
| A4 rungs (djdarcy's "resolved points", in the 13:55 exchange): each rung a contest with a discrete result, only a tie passing down. Rung 1 who holds more of the arena's N-1 titles (a player handicap resolves only here); rung 2 who held the old title; rung 3 who ranks above the arena's tier; rung 4 a stable order | ways 1 to 3 with no hard rule | **route: 25 and 6, 0 landless, with no rule at all**; 1.20 path: 0 landless, 17 swaps, c_corfu the second way; still c_viennois to the baron and the Song four to Jiong | **survived for every case decided by "who has more"**; two rulings are not rungs |
| A4p rungs with "his primary" as rung 0 | c_viennois to Ekkehard | Ekkehard wins it, and b_vienne's baron is landless (no swap) | the rung is right; "what the loser keeps" is a later stage |

## What it shows

1. **The weighted sum fails for the reason djdarcy named.** A1 added a duke's context (0.5) and rank (0.5) to a barony count, so a duke with no barony in the county tied the capital's baron and won on rank, leaving him landless with nothing to swap. Ten route cases and three on the 1.20 path. The points from different rungs must not be summed.
2. **Rungs settle every "who has more" case with no hard rule.** On the route's 31, A4 gives exactly the ruled ways (6 swaps, 25 baron counts) and nobody landless; the "nobody landless" constraint A3 needed is not needed once the barony count resolves first.
3. **Two rulings belong to other stages, not to the rungs:**
   - **Who is in the contest:** a capital held from above (the four Song counties, Jiong at h_china) is outside it. As a participant he wins rung 1 on the capital alone; the ruling leaves it.
   - **What the loser keeps:** c_viennois's ruling ("a count's primary is never taken"; with nothing to swap, the capital is left with its baron and named) is about the loser's barony after the contest. The tier pair decides it: under a county the capital cannot coexist with another's county, so without a swap it is left and named (the game then takes it at load, and the repair pass hands it back).
4. **The last rung needs a meaning.** c_lxj_fengzhou on the 1.20 path has four participants: three barons with one barony each (Hidligh on the capital, 114931, 106311) and Yueguang, who held the old county and holds none of its baronies. The three tie at rung 1, none has context or rank, so the stable-order rung decided by id (106311). The read had classed it as the second way (Hidligh count under Yueguang). Proposal for the DWP: "the capital's holder" as the rung after rank, before any arbitrary order. P.4's tie rule becomes that late rung, not the first.

## For the DWP (the director's)

- The settlement as **stages**: who is in the contest (participants; exclusions such as a holder from above); the contest (rungs, each resolving to one result, totals kept per rung for the report); what each loser keeps (the tier pair's coexistence; the swap by the closest match; else left and named).
- **Rung order to rule on:** the arena's title is his primary (rung 0?); who holds more of the arena's N-1 titles (player handicap here); who held the old title; who ranks above; who holds the capital; a stable order.
- The mode continuum sets the rung order and the handicaps per rung (strict might put "what the new game gives" first), not a weight vector.
- Not tested: a player in the real data (none flagged); "closest to what was built" (the POC swaps the winner's first spare barony); kind (b)'s 50 and the 19 (their arenas need the 1.20 input, not built here).

## The two reads after djdarcy's answers (`read_newcomers_and_land.py`, 2026-11-25 20:03)

The rule as settled (the director's addenda C and D): territory by land; the player's side, his character first and then his house; the title above; the capital last. For the capital's baron, the ladder runs: a swap inside the arena; count under a winner who outranks a count; a near swap, never a capital; raised to count under the title above, if he was in the earlier save; else the old count keeps the county.

1. **Newcomers: 1 person, 4 arenas.** Every capital baron among the 55 is in the 1.8.1 original by id, with the same name, living, holding the barony now in question (Vacho held b_gaeta in 1.8.1). The only newcomer is Jiong (106125), on the four Song capitals, which stage one leaves anyway.
2. **By land, each path from its own earlier save, the two paths agree on 50 of 54 arenas.** The 4 that differ are the Song counties: their land had no holder in 1.8.1 (expansion land), while the 1.20 input has holders. That matches the rule that pure expansion land is not settled.
3. **c_gaeta goes to Máel-Dubh on both paths, not Flann.** By land each has one part (b_gaeta from c_capua, b_fondi from c_tivoli), and both are of house 5483. The title above c_gaeta in the 1.21 map is d_capua, under k_sicily, and nobody held d_capua before. The capital's land sat under c_capua. Flann wins only if "the title above" is read as the old title over each participant's own part (d_latium over c_tivoli, his). This reading is to be put to djdarcy.

## The settled ladder order (`round2.py v3`, 2026-11-25 20:07)

The order after djdarcy's 19:58 words (the director, addendum E): (a) a swap inside the county; (b) count under a winner who outranks a count; (c) raised to count under the nearest ruler above who outranks a count, for anyone in the 1.8.1 save; (d) a newcomer, for whom the old count keeps the county and the newcomer takes a barony nearby, else a court.

- **Route: (a) 4, (b) 10, (c) 17, (d) 0. 1.20 path: (a) 16, (b) 3, (c) 1, stage one 4, (d) 0.** The same under both player settings: the house setting's refusals disappear, because Martina, Scolaige and Vacho are raised by (c).
- The director's prediction held: the round-two near swaps become Tressach, Lhamotsün and Hormoz by (b), Drost and Pilve by (c), and (d) is 0.
- **Conflict:** the 1.20 path's single (c) is c_viennois, where raising Máel-Bresail would take Ekkehard's primary. The primary rule has to come before (c).
- **Karacik (54543):** the same titles in all four saves (d_crimea, c_kalos_limen, b_kalos_limen, b_aqmescit), with c_perekop held by Bičkili throughout. 1.21 makes b_aqmescit c_perekop's capital: the campaign's own history, not a loss of ours. Bičkili has no vassal contract and Karacik's liege is 79743, so c_perekop's swap would cross realms. Open: are swaps confined to the winner's realm?

## Still unexplained

- Why the read counted 16 swap shapes and A4 makes 17: the 17th is c_lxj_fengzhou, where the winner by id is a baron who has a spare barony; it disappears if "the capital's holder" is the rung before the stable order.
