# Evaluation protocol
All thresholds are targets. No performance results have been collected.

## Reproducible pilot
Recruit 10–20 consenting students. Include individual work, forks and team repositories. Ask two reviewers to independently label student-skill pairs, contribution links and levels 0–3. Resolve disagreements before scoring. Split by student with shared repositories kept together. Tune only on development examples. Record rule version, source SHA, job snapshot, student counts and raw denominators.

|Measure|Calculation on held-out data|Target|
|---|---|---|
|Skill precision|correct supported skills / all predicted skills|≥85%|
|Skill recall|correct supported skills / all labelled supported skills|≥75%|
|Rating agreement|exact level matches / reviewed supported pairs, missing prediction counts as disagreement|≥80%|
|Precision at five|mean relevant results in first five divided by five per student|≥80%|
|Unsupported claims|review every exported factual claim against evidence or confirmed personal facts|0|

Have students label blinded job pools before viewing ranks. Evaluate top five where at least five eligible jobs exist, report excluded students and count vacant slots as misses. Report undefined metrics as unavailable. Compare against simple keyword overlap.

## Phase 5 · Day 30 · Database skills

In a single local snapshot of 237 public openings, 24 had a recognized required or preferred skill. Six included a skill assessed on Day 29. Fourteen included one assessed on Day 30. Each opening counts once per comparison. These numbers measure tool coverage only. They cannot establish any student's fit or the precision of the extraction rules.

Parser tests cover ordinary SQL, PostgreSQL clues, multibyte line offsets, invalid input, formatting, replacement edits and ambiguous lines. Synthetic GitHub history checks teammate exclusion, repeated sync, independent review and deletion. A browser check used a simulated employer listing and one DISTINCT ON query. Both skills contributed half a point, giving 50% required coverage across two skills.

## Phase 5 · Day 29 · Python checks

The structural rule selected 22 of 31 top-level synchronous functions across the local analysis, contributions, matching, job_signals, ratings, evidence and route_tests modules. This count describes which functions met the shape rule before checking history. It cannot measure accuracy or student authorship.

Synthetic histories cover a student implementation with a linked assertion, a teammate implementation, a different module with the same function name, exclusion and restoration, and a teammate rewrite. A browser check used a simulated board and GitHub history with real API handlers. Tested Python plus unassessed SQL produced 50% required evidence coverage.

## Phase 5 · Day 28 · Evidence coverage

Only the two skill components below are implemented. Use one entry per canonical slug. A level 1 rating is partial (0.5). Levels 2–3 are covered (1). Missing evidence and unassessed skills contribute zero, with separate labels. An empty group is unavailable. Suppress percentages in the dashboard when every item is unassessed. These calculations have regression tests. Their usefulness for ranking still needs the student pilot.

## Phase 5 · Day 31 · Ranking pilot

The API formula fixture reproduced 96 with synthetic semantic similarity 0.8. The live dashboard omits that component. A simulated SQL project and employer posting produced 35 on both the card and detail screen at widths of 360, 768 and 1440 pixels. Automated checks covered ranking before pagination, zero versus unavailable scores, account isolation, year filters and live profile changes.

A synthetic empty passport against the same 237 distinct public openings produced 14 zero scores, 213 postings without recognized skill priorities and 10 with only unsupported skills. All 237 had unknown graduation eligibility. This checks behavior on the current catalog. It does not measure relevance, job availability or hiring probability.

## Ranking v0
Exclude confirmed eligibility failures. Separate unknowns for review. Required and preferred coverage each average min(level / 2, 1) over listed skills, using zero for absent evidence. Semantic similarity is cosine clipped to [0,1]. Weight required 60%, preferred 25%, semantic 15%. Drop unavailable components, renormalize and round to nearest integer out of 100. Leave unranked if no mapped skills. The API example gives (60 + 12) / 75 = 96%. This is a fit score, never a hiring probability.

## Regression gates
1. A manifest-only Redis import and an untouched fork yield no personal rating. Repeated sync creates no extra evidence.
2. Duplicate postings count once. A closed job disappears. A mismatched graduation year fails before scoring.
3. Simulated Redis changes only the preview. Verify counts by rerunning ranking on a copied profile.
4. Reject an invented performance statistic and a claim whose citation was removed. Confirm exported PDF text matches approved text.
5. Verify login, job discovery, tailoring and manual tracking on mobile and desktop. Test another account cannot fetch a task or PDF. Repeat a status request and verify one event.
6. Record p95 timings against REQUIREMENTS.md and run restore and deletion tests. Investigate failed gates before release.
