# CP9.5-F3 collaborative judgement: complete synthetic exchanges

Generated offline from the production contracts (`match_research/judgement.py`, `match_research/scenario.py`) and the synthetic exchanges in `research_eval/judgement_examples.py`, on the fictional CP9.5-F1 structured State A research (Harbour City v Ridgeway Rovers, baseline 1.48 v 1.12; research: striker injury -0.15 (e1), opposing centre-back suspension +0.10 (e3), net squad home -0.05). Run identifiers are deterministic placeholders; hashes depend on them. The owner arguments and Lucy assessments are hand-written structured contracts of the kind CP9.6 will produce from conversation: they show what the contracts, safeguards and replay support, not how well Lucy would judge (C2b).

## 1. Full agreement

The owner adds first-hand viewing to a research fact (striker injury, e1) and suggests a further -0.10. Lucy classifies the fact and the observation, agrees fully, and adds a Small collaborative adjustment on top of the research effect. Complete event total 0.25 (research 0.15 + collaborative 0.10).

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "squad",
  "side": "home",
  "event_key": "home:injury:striker"
 },
 "claim_summary": "The striker's absence costs Harbour City more than the research allows.",
 "elements": [
  {
   "id": "A1.e1",
   "text": "Their first-choice striker is out injured (research e1).",
   "evidence_ids": [
    "e1"
   ],
   "premises": [],
   "suggested_kind": "verified_fact"
  },
  {
   "id": "A1.e2",
   "text": "I watched their last three; the likely replacement rarely gets into the box.",
   "evidence_ids": [],
   "premises": [],
   "suggested_kind": "owner_observation"
  }
 ],
 "suggested_value": "-0.10"
}
```

**Round 2: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S1",
 "argument_id": "A1",
 "outcome": "full_agreement",
 "element_assessments": [
  {
   "element_id": "A1.e1",
   "kind": "verified_fact",
   "standing": "accepted",
   "note": "Matches research e1."
  },
  {
   "element_id": "A1.e2",
   "kind": "owner_observation",
   "standing": "accepted",
   "note": "Consistent with the research profile: the replacement is a squad player with few starts."
  }
 ],
 "rationale": "I agree: on top of the research's -0.15, a further -0.10 reflects the weaker replacement you describe.",
 "uncertainty": "Line-ups are not yet confirmed.",
 "confidence": "medium",
 "proposal": {
  "ops": [
   {
    "op": "add",
    "adj": {
     "id": "J1",
     "category": "squad",
     "side": "home",
     "event_key": "home:injury:striker",
     "mechanism": "availability_quality",
     "value": "-0.10",
     "relation": "adds_to_research",
     "basis": [
      "A1.e1",
      "A1.e2"
     ],
     "conditional": false,
     "condition_ids": []
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `derived` is recomputed, outside the hash)

```json
{
 "parent_snapshot_hash": "9f065000674673ea479ff6a7fe2c4596403373ba32776ecba9f4ac179b2d744c",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000001",
  "record_hash": "7090f88ec11b378ebbbf97d9bb506f6bd3829f9565d0ff449947a3d53cf03847",
  "kind": "original",
  "seq": null,
  "anchor_hash": "7090f88ec11b378ebbbf97d9bb506f6bd3829f9565d0ff449947a3d53cf03847"
 },
 "state": "A",
 "active_layer": [
  {
   "id": "J1",
   "category": "squad",
   "side": "home",
   "event_key": "home:injury:striker",
   "mechanism": "availability_quality",
   "value": "-0.10",
   "relation": "adds_to_research",
   "research_ref": null,
   "basis": [
    "A1.e1",
    "A1.e2"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "values": {
  "squad": {
   "home": "-0.15",
   "away": "0.00"
  }
 },
 "finals": {
  "home": "1.33",
  "away": "1.12"
 },
 "conditional": false,
 "unconditional": null,
 "flags": [],
 "snapshot_hash": "cdf1c88ff42de2845c3d08b7140adbf7279161c3c2d68882a80c519250f52a29",
 "derived": {
  "probabilities": {
   "away": "0.3139",
   "btts_no": "0.5045",
   "btts_yes": "0.4955",
   "draw": "0.2714",
   "home": "0.4147",
   "over": "0.4433",
   "under": "0.5567"
  },
  "fair_odds": {
   "away": "3.19",
   "btts_no": "1.98",
   "btts_yes": "2.02",
   "draw": "3.68",
   "home": "2.41",
   "over": "2.26",
   "under": "1.80"
  },
  "source": "goal_model.markets"
 }
}
```

Replay verification: `verified`

## 2. Partial agreement with alternative

The owner overstates the centre-back suspension (suggests +0.40) and adds speculation. Lucy accepts the fact, rejects the speculation, contributes her own research fact about the experienced deputy and recommends +0.05 instead: partial agreement with an alternative recommendation.

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "squad",
  "side": "home",
  "event_key": "away:suspension:cb"
 },
 "claim_summary": "Rovers' back line falls apart without their centre-back.",
 "elements": [
  {
   "id": "A1.e1",
   "text": "Their first-choice centre-back is suspended (research e3).",
   "evidence_ids": [
    "e3"
   ],
   "premises": []
  },
  {
   "id": "A1.e2",
   "text": "I think there's trouble in the dressing room after the red card.",
   "evidence_ids": [],
   "premises": [],
   "suggested_kind": "credible_observation"
  }
 ],
 "suggested_value": "0.40"
}
```

**Round 2: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S1",
 "argument_id": "A1",
 "outcome": "partial_agreement",
 "element_assessments": [
  {
   "element_id": "A1.e1",
   "kind": "verified_fact",
   "standing": "accepted",
   "note": "Matches research e3."
  },
  {
   "element_id": "A1.e2",
   "kind": "speculation",
   "standing": "not_accepted",
   "note": "No source for dressing-room unrest; I can't use it."
  }
 ],
 "rationale": "The suspension is real and the research already credits +0.10. I'd go a little further, but not to +0.40: their replacement has started regularly.",
 "uncertainty": "Line-ups are not yet confirmed.",
 "confidence": "medium",
 "elements": [
  {
   "id": "L1",
   "text": "The deputy centre-back started 11 league games last season (research statistics s2).",
   "evidence_ids": [
    "s2"
   ],
   "premises": [],
   "kind": "verified_fact"
  }
 ],
 "alternative": "A further +0.05 rather than +0.40: the deputy is experienced.",
 "proposal": {
  "ops": [
   {
    "op": "add",
    "adj": {
     "id": "J1",
     "category": "squad",
     "side": "home",
     "event_key": "away:suspension:cb",
     "mechanism": "availability_quality",
     "value": "0.05",
     "relation": "adds_to_research",
     "basis": [
      "A1.e1"
     ],
     "conditional": false,
     "condition_ids": []
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `derived` is recomputed, outside the hash)

```json
{
 "parent_snapshot_hash": "1602c194b4f16d239f3dd2a8bb185178f07a95d7149a00145acf0945094a040e",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000002",
  "record_hash": "287603a7750902e0368f847aae0573111acf1bf64631e72f13af090f053ce6ff",
  "kind": "original",
  "seq": null,
  "anchor_hash": "287603a7750902e0368f847aae0573111acf1bf64631e72f13af090f053ce6ff"
 },
 "state": "A",
 "active_layer": [
  {
   "id": "J1",
   "category": "squad",
   "side": "home",
   "event_key": "away:suspension:cb",
   "mechanism": "availability_quality",
   "value": "0.05",
   "relation": "adds_to_research",
   "research_ref": null,
   "basis": [
    "A1.e1"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "values": {},
 "finals": {
  "home": "1.48",
  "away": "1.12"
 },
 "conditional": false,
 "unconditional": null,
 "flags": [],
 "snapshot_hash": "71e51111ff3d38a8a6d2af9e9ccb35956a8283988abedeea0673c0157b35e8d5",
 "derived": {
  "probabilities": {
   "away": "0.2867",
   "btts_no": "0.4796",
   "btts_yes": "0.5204",
   "draw": "0.2588",
   "home": "0.4545",
   "over": "0.4816",
   "under": "0.5184"
  },
  "fair_odds": {
   "away": "3.49",
   "btts_no": "2.08",
   "btts_yes": "1.92",
   "draw": "3.86",
   "home": "2.20",
   "over": "2.08",
   "under": "1.93"
  },
  "source": "goal_model.markets"
 }
}
```

Replay verification: `verified`

## 3. Conditional agreement

An unconfirmed absence. Lucy accepts the beat report with reservations and the assumption as the scenario's condition, and proposes a conditional -0.10 for Rovers. The snapshot keeps both views (with and without the condition). The owner's agreement can only be conditional.

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "squad",
  "side": "away",
  "event_key": "away:doubt:captain"
 },
 "claim_summary": "If Rovers' captain misses out, their attack loses its main creator.",
 "elements": [
  {
   "id": "A1.e1",
   "text": "A beat reporter says the captain trained alone on Thursday.",
   "evidence_ids": [],
   "premises": [],
   "external_reference": "Rovers beat reporter (local paper), Thursday",
   "suggested_kind": "credible_observation"
  },
  {
   "id": "A1.e2",
   "text": "Assuming he does not start.",
   "evidence_ids": [],
   "premises": [],
   "suggested_kind": "assumption"
  }
 ],
 "suggested_value": "-0.15"
}
```

**Round 2: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S1",
 "argument_id": "A1",
 "outcome": "conditional_agreement",
 "element_assessments": [
  {
   "element_id": "A1.e1",
   "kind": "credible_observation",
   "standing": "accepted_with_reservations",
   "note": "One local report; not confirmed by the club."
  },
  {
   "element_id": "A1.e2",
   "kind": "assumption",
   "standing": "accepted",
   "note": "Taken as the condition of this scenario."
  }
 ],
 "rationale": "If he does not start, -0.10 for Rovers is reasonable; until it is confirmed this stays a conditional scenario.",
 "uncertainty": "Line-ups are not yet confirmed.",
 "confidence": "medium",
 "conditions": [
  {
   "id": "C1",
   "text": "Rovers' captain does not start.",
   "kind": "factual_resolvable"
  }
 ],
 "proposal": {
  "ops": [
   {
    "op": "add",
    "adj": {
     "id": "J1",
     "category": "squad",
     "side": "away",
     "event_key": "away:doubt:captain",
     "mechanism": "availability_quality",
     "value": "-0.10",
     "relation": "adds_to_research",
     "basis": [
      "A1.e1",
      "A1.e2"
     ],
     "conditional": true,
     "condition_ids": [
      "C1"
     ]
    }
   }
  ]
 }
}
```

**Round 3: agreement (owner)**

```json
{
 "kind": "agreement",
 "snapshot_hash": "7329af0e1d2bff474591728b836a946c62bce1843f99759ef4f82b1f0fb71130",
 "conditional": true,
 "condition_ids": [
  "C1"
 ]
}
```

**Resulting snapshot** (unchanged values omitted; `derived` is recomputed, outside the hash)

```json
{
 "parent_snapshot_hash": "10c85c06ffda2bdd6bcaa9487bc6c89604d868480b606646ca9dc0bf596ab35e",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000003",
  "record_hash": "cbb65cd5d166c6e6cc4a93e4c90eed9e053c9ddefd1c66bde29a7228adb40fc8",
  "kind": "original",
  "seq": null,
  "anchor_hash": "cbb65cd5d166c6e6cc4a93e4c90eed9e053c9ddefd1c66bde29a7228adb40fc8"
 },
 "state": "A",
 "active_layer": [
  {
   "id": "J1",
   "category": "squad",
   "side": "away",
   "event_key": "away:doubt:captain",
   "mechanism": "availability_quality",
   "value": "-0.10",
   "relation": "adds_to_research",
   "research_ref": null,
   "basis": [
    "A1.e1",
    "A1.e2"
   ],
   "conditional": true,
   "condition_ids": [
    "C1"
   ],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "values": {
  "squad": {
   "home": "-0.05",
   "away": "-0.10"
  }
 },
 "finals": {
  "home": "1.43",
  "away": "1.02"
 },
 "conditional": true,
 "unconditional": {
  "values": {
   "context": {
    "home": "0.00",
    "away": "0.00"
   },
   "squad": {
    "home": "-0.05",
    "away": "0.00"
   },
   "fitness": {
    "home": "0.00",
    "away": "0.00"
   },
   "tactics": {
    "home": "0.00",
    "away": "0.00"
   },
   "conditions": {
    "home": "0.00",
    "away": "0.00"
   }
  },
  "finals": {
   "home": "1.43",
   "away": "1.12"
  }
 },
 "flags": [],
 "snapshot_hash": "7329af0e1d2bff474591728b836a946c62bce1843f99759ef4f82b1f0fb71130",
 "derived": {
  "probabilities": {
   "away": "0.2691",
   "btts_no": "0.5136",
   "btts_yes": "0.4864",
   "draw": "0.2662",
   "home": "0.4647",
   "over": "0.4433",
   "under": "0.5567"
  },
  "fair_odds": {
   "away": "3.72",
   "btts_no": "1.95",
   "btts_yes": "2.06",
   "draw": "3.76",
   "home": "2.15",
   "over": "2.26",
   "under": "1.80"
  },
  "source": "goal_model.markets"
 }
}
```

Replay verification: `verified`

## 4. Respectful disagreement

A subjective view about a new coach. Lucy engages with it, explains why the evidence so far does not support a change, and proposes no numbers. The scenario is unchanged.

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "tactics",
  "side": "away",
  "event_key": "away:coach"
 },
 "claim_summary": "Rovers' new coach sets up far more attacking; they'll score more.",
 "elements": [
  {
   "id": "A1.e1",
   "text": "I rate the new coach as much more attacking.",
   "evidence_ids": [],
   "premises": [],
   "suggested_kind": "subjective_judgement"
  }
 ],
 "suggested_value": "0.30"
}
```

**Round 2: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S1",
 "argument_id": "A1",
 "outcome": "constructive_disagreement",
 "element_assessments": [
  {
   "element_id": "A1.e1",
   "kind": "subjective_judgement",
   "standing": "unresolved",
   "note": "A legitimate view, but in his two matches Rovers' shot volume has not changed; I'd want to see more before moving the numbers."
  }
 ],
 "rationale": "I respect the read, but the evidence so far doesn't show a change in attacking output, so I'd leave Rovers' estimate as it is for now.",
 "uncertainty": "Only two matches under the new coach.",
 "confidence": "medium"
}
```

**Resulting snapshot** (unchanged values omitted; `derived` is recomputed, outside the hash)

```json
{
 "parent_snapshot_hash": null,
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000004",
  "record_hash": "c75ba1be55d471ffe54dd2e067a29a31eba736624e76ee0fa760cdc50c03e194",
  "kind": "original",
  "seq": null,
  "anchor_hash": "c75ba1be55d471ffe54dd2e067a29a31eba736624e76ee0fa760cdc50c03e194"
 },
 "state": "A",
 "active_layer": [],
 "values": {
  "squad": {
   "home": "-0.05",
   "away": "0.00"
  }
 },
 "finals": {
  "home": "1.43",
  "away": "1.12"
 },
 "conditional": false,
 "unconditional": null,
 "flags": [],
 "snapshot_hash": "d1f1e4baebd669ff14c06ba3ae3e2d0e1d30973b568d7930697e8e59e919574e",
 "derived": {
  "probabilities": {
   "away": "0.2955",
   "btts_no": "0.4875",
   "btts_yes": "0.5125",
   "draw": "0.2631",
   "home": "0.4414",
   "over": "0.4689",
   "under": "0.5311"
  },
  "fair_odds": {
   "away": "3.38",
   "btts_no": "2.05",
   "btts_yes": "1.95",
   "draw": "3.80",
   "home": "2.27",
   "over": "2.13",
   "under": "1.88"
  },
  "source": "goal_model.markets"
 }
}
```

Replay verification: `verified`

## 5. Reconsideration

Lucy first declines an uncorroborated owner observation. The owner returns with a credible season split and an inference. Lucy reconsiders (reconsiders S1), accepts the pattern and proposes +0.10 rather than the suggested +0.15. All earlier rounds remain in the thread.

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "tactics",
  "side": "away",
  "event_key": "home:press:late"
 },
 "claim_summary": "Harbour City's press fades late; Rovers will score late.",
 "elements": [
  {
   "id": "A1.e1",
   "text": "Their press collapses after 60 minutes.",
   "evidence_ids": [],
   "premises": [],
   "suggested_kind": "owner_observation"
  }
 ],
 "suggested_value": "0.15"
}
```

**Round 2: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S1",
 "argument_id": "A1",
 "outcome": "constructive_disagreement",
 "element_assessments": [
  {
   "element_id": "A1.e1",
   "kind": "owner_observation",
   "standing": "unresolved",
   "note": "Plausible, but I have nothing to corroborate it yet."
  }
 ],
 "rationale": "I'm not yet convinced the fade is consistent enough to price.",
 "uncertainty": "No corroborating data on late-game pressing.",
 "confidence": "medium"
}
```

**Round 3: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A2",
 "target": {
  "category": "tactics",
  "side": "away",
  "event_key": "home:press:late"
 },
 "claim_summary": "The late fade is documented.",
 "elements": [
  {
   "id": "A2.e1",
   "text": "An analytics site shows they concede 60% of goals after the 60th minute this season.",
   "evidence_ids": [],
   "premises": [],
   "external_reference": "Analytics site season splits",
   "suggested_kind": "credible_observation"
  },
  {
   "id": "A2.e2",
   "text": "So late goals against them are more likely.",
   "evidence_ids": [],
   "premises": [
    "A2.e1",
    "A1.e1"
   ],
   "suggested_kind": "inference"
  }
 ],
 "suggested_value": "0.15"
}
```

**Round 4: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S2",
 "argument_id": "A2",
 "outcome": "partial_agreement",
 "element_assessments": [
  {
   "element_id": "A2.e1",
   "kind": "credible_observation",
   "standing": "accepted",
   "note": "A credible split, one source."
  },
  {
   "element_id": "A2.e2",
   "kind": "inference",
   "standing": "accepted",
   "note": "Follows from the split."
  },
  {
   "element_id": "A1.e1",
   "kind": "owner_observation",
   "standing": "accepted_with_reservations",
   "note": "Now consistent with the split."
  }
 ],
 "rationale": "With the season split I now accept the pattern, though +0.15 is more than I'd use; +0.10 reflects it.",
 "uncertainty": "One analytics source; small samples late in matches.",
 "confidence": "medium",
 "reconsiders": "S1",
 "proposal": {
  "ops": [
   {
    "op": "add",
    "adj": {
     "id": "J1",
     "category": "tactics",
     "side": "away",
     "event_key": "home:press:late",
     "mechanism": "tactical_setup",
     "value": "0.10",
     "relation": "adds_to_research",
     "basis": [
      "A2.e1",
      "A2.e2",
      "A1.e1"
     ],
     "conditional": false,
     "condition_ids": []
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `derived` is recomputed, outside the hash)

```json
{
 "parent_snapshot_hash": "ae812a24a901c1208a7587a95f9c243ac9d374827ba09f40e323a0573e6dd265",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000005",
  "record_hash": "4acd734e0260af1381f2db197ee74e56a975192172b2fc84432baaf0525288d9",
  "kind": "original",
  "seq": null,
  "anchor_hash": "4acd734e0260af1381f2db197ee74e56a975192172b2fc84432baaf0525288d9"
 },
 "state": "A",
 "active_layer": [
  {
   "id": "J1",
   "category": "tactics",
   "side": "away",
   "event_key": "home:press:late",
   "mechanism": "tactical_setup",
   "value": "0.10",
   "relation": "adds_to_research",
   "research_ref": null,
   "basis": [
    "A2.e1",
    "A2.e2",
    "A1.e1"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "band": "small",
   "confidence": "medium",
   "origin": {
    "round": 4,
    "assessment": "S2"
   }
  }
 ],
 "values": {
  "squad": {
   "home": "-0.05",
   "away": "0.00"
  },
  "tactics": {
   "home": "0.00",
   "away": "0.10"
  }
 },
 "finals": {
  "home": "1.43",
  "away": "1.22"
 },
 "conditional": false,
 "unconditional": null,
 "flags": [],
 "snapshot_hash": "4e555891b90fddaa4e9395505fcdc1a6f9cf7b2f18cd3e1009d45976e59e0018",
 "derived": {
  "probabilities": {
   "away": "0.3216",
   "btts_no": "0.4639",
   "btts_yes": "0.5361",
   "draw": "0.2593",
   "home": "0.4190",
   "over": "0.4940",
   "under": "0.5060"
  },
  "fair_odds": {
   "away": "3.11",
   "btts_no": "2.16",
   "btts_yes": "1.87",
   "draw": "3.86",
   "home": "2.39",
   "over": "2.02",
   "under": "1.98"
  },
  "source": "goal_model.markets"
 }
}
```

Replay verification: `verified`

## 6. Override research

Owner and Lucy agree the research overstated the suspension effect (+0.10). An override supersedes that research effect within the scenario with +0.05; the research record itself is untouched, nothing is double counted, and the reduction is flagged for review.

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "squad",
  "side": "home",
  "event_key": "away:suspension:cb"
 },
 "claim_summary": "The centre-back suspension matters less than the research says.",
 "elements": [
  {
   "id": "A1.e1",
   "text": "Their first-choice centre-back is suspended (research e3).",
   "evidence_ids": [
    "e3"
   ],
   "premises": []
  },
  {
   "id": "A1.e2",
   "text": "His deputy is an experienced international.",
   "evidence_ids": [],
   "premises": [],
   "suggested_kind": "owner_observation"
  }
 ],
 "suggested_value": "0.05"
}
```

**Round 2: assessment (assistant)**

```json
{
 "kind": "assessment",
 "id": "S1",
 "argument_id": "A1",
 "outcome": "full_agreement",
 "element_assessments": [
  {
   "element_id": "A1.e1",
   "kind": "verified_fact",
   "standing": "accepted",
   "note": "Research e3."
  },
  {
   "element_id": "A1.e2",
   "kind": "owner_observation",
   "standing": "accepted",
   "note": "Consistent with research s2."
  }
 ],
 "rationale": "Agreed: +0.05 rather than the research's +0.10 for the suspension.",
 "uncertainty": "Line-ups are not yet confirmed.",
 "confidence": "medium",
 "proposal": {
  "ops": [
   {
    "op": "override",
    "adj": {
     "id": "J1",
     "category": "squad",
     "side": "home",
     "event_key": "away:suspension:cb",
     "mechanism": "availability_quality",
     "value": "0.05",
     "relation": "overrides_research_effect",
     "basis": [
      "A1.e1",
      "A1.e2"
     ],
     "conditional": false,
     "condition_ids": [],
     "research_ref": "categories.squad.effects[1]"
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `derived` is recomputed, outside the hash)

```json
{
 "parent_snapshot_hash": "6556d9175ee83b55b00a6023d6994a03bedf38498463b6b0fcc37e221ceb08de",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000006",
  "record_hash": "0bfdb637067bb18dc7c05f01daf442d063104baadc0977a0b7255bc6d6cfe0bf",
  "kind": "original",
  "seq": null,
  "anchor_hash": "0bfdb637067bb18dc7c05f01daf442d063104baadc0977a0b7255bc6d6cfe0bf"
 },
 "state": "A",
 "active_layer": [
  {
   "id": "J1",
   "category": "squad",
   "side": "home",
   "event_key": "away:suspension:cb",
   "mechanism": "availability_quality",
   "value": "0.05",
   "relation": "overrides_research_effect",
   "research_ref": "categories.squad.effects[1]",
   "basis": [
    "A1.e1",
    "A1.e2"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "values": {
  "squad": {
   "home": "-0.10",
   "away": "0.00"
  }
 },
 "finals": {
  "home": "1.38",
  "away": "1.12"
 },
 "conditional": false,
 "unconditional": null,
 "flags": [
  {
   "code": "research_effect_reduced",
   "where": "layer.J1",
   "text": "research 0.10 superseded by 0.05"
  }
 ],
 "snapshot_hash": "ca731710513b83f95752d356f8fd24d41894e2d5179ce004ff65bf382184b6c2",
 "derived": {
  "probabilities": {
   "away": "0.3046",
   "btts_no": "0.4958",
   "btts_yes": "0.5042",
   "draw": "0.2673",
   "home": "0.4281",
   "over": "0.4562",
   "under": "0.5438"
  },
  "fair_odds": {
   "away": "3.28",
   "btts_no": "2.02",
   "btts_yes": "1.98",
   "draw": "3.74",
   "home": "2.34",
   "over": "2.19",
   "under": "1.84"
  },
  "source": "goal_model.markets"
 }
}
```

Replay verification: `verified`

## 7. A later formal revision, then explicit carry-forward

The thread in example 1 was anchored to the original research. A formal revision (home squad -0.10) is then approved. The original thread is frozen as `anchor_superseded`: still readable and verifiable, with no new rounds, and its values are not rebased. The owner explicitly carries the collaborative layer forward onto the revision; it is fully revalidated, and the new thread records its source thread and snapshot.

- Original thread status: `anchor_superseded`; replay `verified`
- New thread header `carried_from`: `{'thread': 'b6ec30dd518a53898fa8c05abbc588ccfcfac6173cca8fb305eb152007b3d2e7', 'snapshot_hash': '60a1754d8672b01def8b05a676ff5f60dc6bd6faff941bbe0d9982cd3366f2dd'}`

```json
{
 "parent_snapshot_hash": "877f5ba2b0c6e5a222ea00a939d028af8dae069405e536ff5f922470fb1eb041",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000007",
  "record_hash": "8a75e01d7448353fd174c6fed44aad828ac3129ac0c646de5c4561e09b6248db",
  "kind": "revision",
  "seq": 1,
  "anchor_hash": "18b4af4ab8ace94ad91548cf31538003d36c2d5f99e4a322b076156d6b0826d3"
 },
 "state": "A",
 "active_layer": [
  {
   "id": "J1",
   "category": "squad",
   "side": "home",
   "event_key": "home:injury:striker",
   "mechanism": "availability_quality",
   "value": "-0.10",
   "relation": "adds_to_research",
   "research_ref": null,
   "basis": [
    "A1.e1",
    "A1.e2"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "band": "small",
   "confidence": "medium",
   "origin": {
    "round": 1,
    "carried": {
     "round": 2,
     "assessment": "S1"
    }
   }
  }
 ],
 "values": {
  "squad": {
   "home": "-0.20",
   "away": "0.00"
  }
 },
 "finals": {
  "home": "1.28",
  "away": "1.12"
 },
 "conditional": false,
 "unconditional": null,
 "flags": [],
 "snapshot_hash": "42dc5675a974d42793215d8e150a71e6736ca36fa2a05ab7eeb42cf57b004d1e",
 "derived": {
  "probabilities": {
   "away": "0.3235",
   "btts_no": "0.5136",
   "btts_yes": "0.4864",
   "draw": "0.2755",
   "home": "0.4010",
   "over": "0.4303",
   "under": "0.5697"
  },
  "fair_odds": {
   "away": "3.09",
   "btts_no": "1.95",
   "btts_yes": "2.06",
   "draw": "3.63",
   "home": "2.49",
   "over": "2.32",
   "under": "1.76"
  },
  "source": "goal_model.markets"
 }
}
```

## 8. Attempts the safeguards refuse

| Attempt | Result |
|---|---|
| Owner observation only, +0.25 (Small) | `accepted` |
| Owner observation only, 0.30 (needs Moderate) | `collaborative_band_unmet:moderate` |
| Verified fact (e1), 0.80, medium confidence (Substantial) | `accepted` |
| Credible observation only, 0.80 (needs a verified fact) | `collaborative_band_unmet:substantial` |
| Verified fact without research evidence | `verified_fact_without_evidence` |
| Speculation as the only basis | `no_allowance_basis` |
| Basis only market-derived (make the home win +EV) | `market_circular_basis` |
| 0.12 (off the 0.05 step) | `off_step` |
| Research -0.15 plus collaborative -1.90 on one event (beyond 2.00) | `event_total_beyond_limits, final_outside_0_10` |
| State B adjustment without a market-incorporation view | `incorporation_basis_required` |
| State B with the incorporation view | `accepted` |
| State C numerical proposal | `state_c_no_numbers` |
| Unconditional agreement with a conditional scenario | `unconditional_agreement_with_open_conditions` |
| Lucy recording agreement on the owner's behalf | `actor_not_permitted` |
| Adding the same change again (instead of replace) | `implicit_accumulation` |

## 9. What is deterministic here and what needs live evaluation

Implemented and tested deterministically in F3: the contracts and strict parsing; Lucy's element classification rules (verified facts need usable sealed evidence; credible observations name a source; inferences name premises; owner-suggested kinds never govern); outcome consistency (full, partial, conditional, disagreement, reconsideration); collaborative bands on the collaborative component; hard limits on the complete scenario; operations (add, replace, withdraw, override) without accumulation or double counting; conditional scenarios and agreement; actor rules; anchors, freezing on a later revision, explicit carry-forward; replay verification; no write path to research, revisions, selections, portfolios or Your View.

Requires live conversational evaluation (C2b, CP9.6): whether Lucy decomposes real arguments into sensible elements, classifies them fairly, agrees, concedes or disagrees on the merits, chooses proportionate magnitudes within the ceiling (the basis is a ceiling, not an entitlement), writes clear rationales, and avoids both sycophancy and contrarianism.
