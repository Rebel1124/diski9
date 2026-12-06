# CP9.5-F3 collaborative judgement: complete synthetic exchanges

Generated offline from the production contracts (`match_research/judgement.py`, `match_research/scenario.py`) and the synthetic exchanges in `research_eval/judgement_examples.py`, on the fictional CP9.5-F1 structured State A research (Harbour City v Ridgeway Rovers, baseline 1.48 v 1.12; research: striker injury -0.15 (e1), opposing centre-back suspension +0.10 (e3), net squad home -0.05). Run identifiers are deterministic placeholders; hashes depend on them. The owner arguments and Lucy assessments are hand-written structured contracts of the kind CP9.6 will produce from conversation: they show what the contracts, safeguards and replay support, not how well Lucy would judge (C2b). Regenerated for CP9.5-F4: each snapshot's probabilities and fair odds are sealed when calculated (`analytics`, bound into the round hash) and each thread header carries its own thread id, so hashes differ from the F3 edition.

## 1. Full agreement

The research already priced the striker's absence (-0.15, e1). The owner's point is incremental: the likely replacement, which the research did not assess (line-up unconfirmed, e2). Lucy adds her own grounded fact (P1: 9 league goals, 0.64 per 90, s1), marks the injury itself as context already priced, and agrees to a Small further -0.10 whose incremental rationale names only the replacement gap.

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
 "claim_summary": "The striker's absence will cost Harbour City more than the research allows, because his replacement is much weaker.",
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
   "text": "I watched their last three; the player who would replace him rarely gets into the box.",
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
   "note": "Research e1; already priced at -0.15 in the research.",
   "bearing": "context"
  },
  {
   "element_id": "A1.e2",
   "kind": "owner_observation",
   "standing": "accepted",
   "note": "Your viewing; the research did not assess the replacement (expected line-up otherwise unchanged and unconfirmed, e2)."
  }
 ],
 "rationale": "I agree. The research's -0.15 prices losing the first-choice striker in general; it does not assess who replaces him. His output was high (9 league goals, 0.64 per 90, profile P1), so a replacement who rarely gets into the box is a real further loss. A Small further -0.10 is proportionate because it rests on your viewing rather than research evidence.",
 "uncertainty": "The replacement is not confirmed (line-ups unconfirmed, e2).",
 "confidence": "medium",
 "elements": [
  {
   "id": "L1",
   "text": "The absent striker has 9 league goals, 0.643 per 90, this season (profile P1, research statistics s1).",
   "evidence_ids": [
    "s1"
   ],
   "premises": [],
   "kind": "verified_fact",
   "bearing": "supports"
  }
 ],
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
      "A1.e2",
      "L1"
     ],
     "conditional": false,
     "condition_ids": [],
     "incremental_rationale": "The research priced the striker's absence (-0.15) but not the quality of his replacement; this adds only the replacement gap."
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `analytics` are the sealed historical probabilities and fair odds, CP9.5-F4)

```json
{
 "parent_snapshot_hash": "2d7302bdd739cd82bfeeea738ae46946c78630b9d2c82db4d3ce817dd8a1f680",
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
    "A1.e2",
    "L1"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "incremental_rationale": "The research priced the striker's absence (-0.15) but not the quality of his replacement; this adds only the replacement gap.",
   "departure": "-0.10",
   "magnitude": "0.10",
   "band": "small",
   "effect_band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "pending_reassessment": [],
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
 "condition_scenarios": [],
 "flags": [],
 "snapshot_hash": "368b64a935f86a10aefd73adb72ae435fdc3d0ffc501157fe13936ba7ea10cd7",
 "analytics_hash": "d67cad009edfa634c9886930fda68c0879c72e1502719540fdc936fb7c7120b3",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "368b64a935f86a10aefd73adb72ae435fdc3d0ffc501157fe13936ba7ea10cd7",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": null,
  "condition_scenarios": []
 }
}
```

Replay verification: `verified`

## 2. Partial agreement with alternative

The research already credited the centre-back suspension (+0.10, e3). The owner wants +0.40 and adds speculation. Lucy accepts the fact as context, rejects the speculation, identifies one aspect the research did not price (set pieces: five goals conceded from corners, I1/s2; aerial organiser missing, M2), records a countervailing fact (Harbour City's own leading scorer is out, e1) and recommends +0.05 instead of +0.40.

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
   "note": "Research e3; already credited at +0.10.",
   "bearing": "context"
  },
  {
   "element_id": "A1.e2",
   "kind": "speculation",
   "standing": "not_accepted",
   "note": "No source for dressing-room unrest; I can't use it."
  }
 ],
 "rationale": "The suspension is real, but the research already credits +0.10 for it, so the suspension alone does not justify more. What the research did not price is set pieces: Rovers have conceded five league goals from corners (I1), and the matchup notes M2 that they lose their aerial organiser. Against that, Harbour City lose their own leading scorer (e1), which blunts how much they can exploit it. A further +0.05, not +0.40.",
 "uncertainty": "The research has no set-piece data specific to the deputy centre-back.",
 "confidence": "medium",
 "elements": [
  {
   "id": "L1",
   "text": "Rovers have conceded five league goals from corners this season (insight I1, research statistics s2).",
   "evidence_ids": [
    "s2"
   ],
   "premises": [],
   "kind": "verified_fact",
   "bearing": "supports"
  },
  {
   "id": "L2",
   "text": "Without the suspended centre-back, their set-piece defending is likely weaker than their season record.",
   "evidence_ids": [],
   "premises": [
    "L1",
    "A1.e1"
   ],
   "kind": "inference",
   "bearing": "supports"
  },
  {
   "id": "L3",
   "text": "Harbour City are without their leading scorer (research e1), so their own attacking threat, including from set pieces, is reduced.",
   "evidence_ids": [
    "e1"
   ],
   "premises": [],
   "kind": "verified_fact",
   "bearing": "counters"
  }
 ],
 "alternative": "A further +0.05 for set-piece vulnerability, rather than +0.40.",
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
      "L1",
      "L2"
     ],
     "conditional": false,
     "condition_ids": [],
     "incremental_rationale": "The research's +0.10 prices the suspension in general; this adds only the set-piece vulnerability it did not price, tempered by Harbour City's own missing striker."
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `analytics` are the sealed historical probabilities and fair odds, CP9.5-F4)

```json
{
 "parent_snapshot_hash": "78833b92302bd96c77a881a7bfc5a637ad186b0b591959f254d84b32f9ce003f",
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
    "L1",
    "L2"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "incremental_rationale": "The research's +0.10 prices the suspension in general; this adds only the set-piece vulnerability it did not price, tempered by Harbour City's own missing striker.",
   "departure": "0.05",
   "magnitude": "0.05",
   "band": "small",
   "effect_band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "pending_reassessment": [],
 "values": {},
 "finals": {
  "home": "1.48",
  "away": "1.12"
 },
 "conditional": false,
 "unconditional": null,
 "condition_scenarios": [],
 "flags": [],
 "snapshot_hash": "1456ebf921336eeef0282869649c04628022483bf226e5bf52432347d56c215f",
 "analytics_hash": "a864d08d9842a83604b77e55f75f34ad96a2c8d3a69cf52ccd97bef5c5bd239d",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "1456ebf921336eeef0282869649c04628022483bf226e5bf52432347d56c215f",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": null,
  "condition_scenarios": []
 }
}
```

Replay verification: `verified`

## 3. Conditional agreement

An unconfirmed absence the research did not cover (away line-up: insufficient evidence). Lucy accepts the beat report with reservations and the assumption as the condition, and proposes a conditional -0.10. The snapshot keeps both views, each with its own probabilities and fair odds. The owner's agreement can only be conditional.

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
   "note": "One local report; not confirmed by the club. The research found no away line-up reporting (insufficient evidence)."
  },
  {
   "element_id": "A1.e2",
   "kind": "assumption",
   "standing": "accepted",
   "note": "Taken as the condition of this scenario."
  }
 ],
 "rationale": "If he does not start, -0.10 for Rovers is reasonable; until it is confirmed this stays a conditional scenario, and without the condition nothing changes.",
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
 "snapshot_hash": "bbc4c2d836648e171b16b1b1df8541df7d4b106129e4be6c50f4df83cf3cddc2",
 "conditional": true,
 "condition_ids": [
  "C1"
 ]
}
```

**Resulting snapshot** (unchanged values omitted; `analytics` are the sealed historical probabilities and fair odds, CP9.5-F4)

```json
{
 "parent_snapshot_hash": "4ebde070fa325685a8b9e3bf48ee99799b27e5fa66b9b9ddc66dadbbdc06d0e8",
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
   "incremental_rationale": null,
   "departure": "-0.10",
   "magnitude": "0.10",
   "band": "small",
   "effect_band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "pending_reassessment": [],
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
 "condition_scenarios": [],
 "flags": [],
 "snapshot_hash": "bbc4c2d836648e171b16b1b1df8541df7d4b106129e4be6c50f4df83cf3cddc2",
 "analytics_hash": "6dbbb530efd9c43a54ee940681fda59afc915c8dcbf7af3ccdca1adfa6a4c5bf",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "bbc4c2d836648e171b16b1b1df8541df7d4b106129e4be6c50f4df83cf3cddc2",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": {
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
   }
  },
  "condition_scenarios": []
 }
}
```

Replay verification: `verified`

## 4. Respectful disagreement

A subjective view about a new coach. Lucy engages with it but states only what the research records: Rovers' managerial and tactical situation was investigated with nothing material found, and there is no evidence on attacking output. She proposes no numbers and invites evidence.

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
   "note": "A legitimate view. The research investigated Rovers' managerial and tactical situation and recorded nothing material, and it holds no evidence on how their attacking output has changed; I can't confirm or rule out your read."
  }
 ],
 "rationale": "I respect the read, but I have no evidence of a change in Rovers' attacking output, and the research found nothing material on their tactics, so I'd leave their estimate as it is for now. If you can point me to evidence of a change, I'll reconsider.",
 "uncertainty": "No research evidence on attacking output under the new coach.",
 "confidence": "medium"
}
```

**Resulting snapshot** (unchanged values omitted; `analytics` are the sealed historical probabilities and fair odds, CP9.5-F4)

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
 "pending_reassessment": [],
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
 "condition_scenarios": [],
 "flags": [],
 "snapshot_hash": "2954b472d88d9cc55452968551e5d600426269074213906e2a3c292f872f93a1",
 "analytics_hash": "13bcf1e0e6728c8437d9c4ee5f289030cf50e838613f2b18f8ec4906480b23f6",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "2954b472d88d9cc55452968551e5d600426269074213906e2a3c292f872f93a1",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": null,
  "condition_scenarios": []
 }
}
```

Replay verification: `verified`

## 5. Reconsideration

Lucy first declines a late-fade pattern: it changes when goals are conceded, not how many, and the baseline already reflects season defending. The owner returns with match-specific information (a 120-minute cup tie three days earlier) and a pattern linking such fixtures to late concessions. Lucy reconsiders (reconsiders S1) and proposes +0.10 for Rovers, with an incremental rationale naming the new fixture-specific fatigue.

**Round 1: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A1",
 "target": {
  "category": "fitness",
  "side": "away",
  "event_key": "home:late-fade"
 },
 "claim_summary": "Harbour City's press fades late; Rovers will score more.",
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
   "note": "Plausible, but a late fade changes when they concede, not necessarily how much; their season defending is already in the baseline."
  }
 ],
 "rationale": "I'm not yet convinced: the baseline already reflects their season defending, late fades included, so a timing pattern alone doesn't add goals for Rovers.",
 "uncertainty": "No match-specific reason this game differs from their season.",
 "confidence": "medium"
}
```

**Round 3: argument (owner)**

```json
{
 "kind": "argument",
 "id": "A2",
 "target": {
  "category": "fitness",
  "side": "away",
  "event_key": "home:late-fade"
 },
 "claim_summary": "This match is different: they played extra time in midweek.",
 "elements": [
  {
   "id": "A2.e1",
   "text": "Harbour City played 120 minutes in a cup tie on Wednesday, three days before this match.",
   "evidence_ids": [],
   "premises": [],
   "external_reference": "Competition fixture list and match report",
   "suggested_kind": "credible_observation"
  },
  {
   "id": "A2.e2",
   "text": "Their heaviest late concessions this season came in league games played three days after a midweek match.",
   "evidence_ids": [],
   "premises": [],
   "external_reference": "Analytics site, goals conceded by rest days",
   "suggested_kind": "credible_observation"
  },
  {
   "id": "A2.e3",
   "text": "So their late-game defending in this match is likely weaker than the season average the baseline reflects.",
   "evidence_ids": [],
   "premises": [
    "A2.e1",
    "A2.e2",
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
   "note": "New information: the research recorded Harbour City's fitness and schedule as nothing material but cited no schedule evidence."
  },
  {
   "element_id": "A2.e2",
   "kind": "credible_observation",
   "standing": "accepted_with_reservations",
   "note": "One analytics source and a small sample."
  },
  {
   "element_id": "A2.e3",
   "kind": "inference",
   "standing": "accepted",
   "note": "Follows from the two observations."
  },
  {
   "element_id": "A1.e1",
   "kind": "owner_observation",
   "standing": "accepted_with_reservations",
   "note": "Now consistent with the rest-days pattern."
  }
 ],
 "rationale": "With the extra-time cup tie three days before, I now accept this match is likely to be harder for them late on than their season average. The pattern rests on one source, so +0.10 rather than +0.15.",
 "uncertainty": "One analytics source; rotation could offset the fatigue.",
 "confidence": "medium",
 "reconsiders": "S1",
 "proposal": {
  "ops": [
   {
    "op": "add",
    "adj": {
     "id": "J1",
     "category": "fitness",
     "side": "away",
     "event_key": "home:late-fade",
     "mechanism": "fatigue_rotation",
     "value": "0.10",
     "relation": "adds_to_research",
     "basis": [
      "A2.e1",
      "A2.e2",
      "A2.e3"
     ],
     "conditional": false,
     "condition_ids": [],
     "incremental_rationale": "The baseline reflects season-average defending; the extra-time cup tie three days earlier is new, match-specific information the anchor lacks."
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `analytics` are the sealed historical probabilities and fair odds, CP9.5-F4)

```json
{
 "parent_snapshot_hash": "3614df1fc771382c97eb0039bb59466058a1a1c9e5209b0029154b1915fc27a2",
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
   "category": "fitness",
   "side": "away",
   "event_key": "home:late-fade",
   "mechanism": "fatigue_rotation",
   "value": "0.10",
   "relation": "adds_to_research",
   "research_ref": null,
   "basis": [
    "A2.e1",
    "A2.e2",
    "A2.e3"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "incremental_rationale": "The baseline reflects season-average defending; the extra-time cup tie three days earlier is new, match-specific information the anchor lacks.",
   "departure": "0.10",
   "magnitude": "0.10",
   "band": "small",
   "effect_band": "small",
   "confidence": "medium",
   "origin": {
    "round": 4,
    "assessment": "S2"
   }
  }
 ],
 "pending_reassessment": [],
 "values": {
  "squad": {
   "home": "-0.05",
   "away": "0.00"
  },
  "fitness": {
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
 "condition_scenarios": [],
 "flags": [],
 "snapshot_hash": "4bc3bbfcf28c80051c8f3b7c7355303e80306249f78d67e9cfab5e0c4cc14d7b",
 "analytics_hash": "7d5d93f501fb92f0f7c33e685bed20c9d71653d237e1031323f47d00549d5f1f",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "4bc3bbfcf28c80051c8f3b7c7355303e80306249f78d67e9cfab5e0c4cc14d7b",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": null,
  "condition_scenarios": []
 }
}
```

Replay verification: `verified`

## 6. Override research

Owner and Lucy agree the research overstated the suspension effect (+0.10) because the deputy is experienced. The override supersedes the research effect within the scenario with +0.05: replacement +0.05, signed departure -0.05, collaborative magnitude 0.05. The research record is untouched and nothing is double counted.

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
   "text": "His deputy has started regularly for the national team.",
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
   "note": "Research e3.",
   "bearing": "context"
  },
  {
   "element_id": "A1.e2",
   "kind": "owner_observation",
   "standing": "accepted",
   "note": "Your knowledge; the research does not cover the deputy."
  }
 ],
 "rationale": "Agreed: with an experienced deputy, +0.05 rather than the research's +0.10.",
 "uncertainty": "The deputy's recent form is not in the research.",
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
      "A1.e2"
     ],
     "conditional": false,
     "condition_ids": [],
     "research_ref": "categories.squad.effects[1]",
     "incremental_rationale": "The research assumed a generic drop-off after the suspension; it did not consider the deputy's experience."
    }
   }
  ]
 }
}
```

**Resulting snapshot** (unchanged values omitted; `analytics` are the sealed historical probabilities and fair odds, CP9.5-F4)

```json
{
 "parent_snapshot_hash": "b1a13e54e57076a2bcbe72440f719568726abe6502bd960afb40c8fdd853d3dd",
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
    "A1.e2"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "incremental_rationale": "The research assumed a generic drop-off after the suspension; it did not consider the deputy's experience.",
   "departure": "-0.05",
   "magnitude": "0.05",
   "band": "small",
   "effect_band": "small",
   "confidence": "medium",
   "origin": {
    "round": 2,
    "assessment": "S1"
   }
  }
 ],
 "pending_reassessment": [],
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
 "condition_scenarios": [],
 "flags": [
  {
   "code": "research_effect_reduced",
   "where": "layer.J1",
   "text": "research 0.10 superseded by 0.05 (departure -0.05)"
  }
 ],
 "snapshot_hash": "dae5eb0e9bb7d2da048596c2642b4477ec1a4210288fd68f4905a9a10754e37e",
 "analytics_hash": "a686978854ba0e02ab1730db144d7ace569d9c0c235deb217b483ab439757649",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "dae5eb0e9bb7d2da048596c2642b4477ec1a4210288fd68f4905a9a10754e37e",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": null,
  "condition_scenarios": []
 }
}
```

Replay verification: `verified`

## 7. A later formal revision that incorporates the collaborative point, then carry-forward

Example 1 added -0.10 for the weaker replacement on top of the research's -0.15. A formal revision then assigns -0.25 to the striker absence, explicitly incorporating the replacement concern. The original thread is frozen (`anchor_superseded`): readable, verifiable, never re-based. The owner explicitly carries the work forward onto the revision. The carried -0.10 is **pending reassessment**, not active: the scenario shows the revision alone (-0.15 net squad, not -0.35 double counted), with the reason `anchor_research_effect_changed`. It becomes active only if Lucy reassesses it (a replacement against the new anchor) or is withdrawn.

- Original thread status: `anchor_superseded`; replay `verified`
- New thread header `carried_from`: `{'thread': '1705538e2767827b455a42abf3170812cc4f0368a3944da4834d3b84eb3e2c40', 'snapshot_hash': 'e0f1a85bf4b9a280665507168c6fded1b4fe504370e093b2ea980ba0df6b24e7'}`

```json
{
 "parent_snapshot_hash": "89187fd259f4a702a583974e7a84a7a90a1c157f342b0560eb991e16b3242b8a",
 "anchor": {
  "run_id": "00000000-0000-0000-0000-000000000007",
  "record_hash": "8a75e01d7448353fd174c6fed44aad828ac3129ac0c646de5c4561e09b6248db",
  "kind": "revision",
  "seq": 1,
  "anchor_hash": "af2437d84a9578bfe4a7acdf3df6e3ef6a18e4285730a5e31ceca87ad6d525c9"
 },
 "state": "A",
 "active_layer": [],
 "pending_reassessment": [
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
    "A1.e2",
    "L1"
   ],
   "conditional": false,
   "condition_ids": [],
   "magnitude_basis": null,
   "incorporation_basis": null,
   "incremental_rationale": "The research priced the striker's absence (-0.15) but not the quality of his replacement; this adds only the replacement gap.",
   "departure": null,
   "magnitude": null,
   "band": null,
   "effect_band": null,
   "confidence": "medium",
   "origin": {
    "round": 1,
    "carried": {
     "round": 2,
     "assessment": "S1"
    }
   },
   "pending_reasons": [
    "carried_requires_reassessment",
    "anchor_research_effect_changed"
   ]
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
 "condition_scenarios": [],
 "flags": [],
 "snapshot_hash": "d6f50163c21fb4a42ef39301ad18236f3270acee1b86289fd664f1c8085504a2",
 "analytics_hash": "085fc8448711a328ea706c7adc72b642e261a85bbc6dac8622c97e879644e051",
 "analytics": {
  "schema": "judgement.analytics/1",
  "snapshot_hash": "d6f50163c21fb4a42ef39301ad18236f3270acee1b86289fd664f1c8085504a2",
  "function": "diski9.screener.goal_model.markets",
  "calculation_version": "a4fb8ccb2fa8f326",
  "goal_model_version": "1.1",
  "scenario": {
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
   }
  },
  "unconditional": null,
  "condition_scenarios": []
 }
}
```

Lucy's reassessment round (withdraws the carried adjustment):

```json
{
 "kind": "assessment",
 "id": "S2",
 "argument_id": "A2",
 "outcome": "full_agreement",
 "element_assessments": [
  {
   "element_id": "A2.e1",
   "kind": "owner_observation",
   "standing": "accepted",
   "note": "Yes: the revision's -0.25 includes it."
  }
 ],
 "rationale": "The revision now covers the replacement gap, so the carried -0.10 would double count it; I withdraw it.",
 "uncertainty": "Line-ups are not yet confirmed.",
 "confidence": "medium",
 "proposal": {
  "ops": [
   {
    "op": "withdraw",
    "target_id": "J1"
   }
  ]
 }
}
```

Resulting values: squad home `-0.15`, pending `[]`; replay `verified`

## 8. Attempts the safeguards refuse

| Attempt | Result |
|---|---|
| Owner observation only, +0.25 (Small) | `accepted` |
| Owner observation only, 0.30 (needs Moderate) | `collaborative_band_unmet:moderate, collaborative_effect_band_unmet:moderate` |
| Verified fact (e1), 0.80, medium confidence (Substantial) | `accepted` |
| Credible observation only, 0.80 (needs a verified fact) | `collaborative_band_unmet:substantial, collaborative_effect_band_unmet:substantial` |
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
| Override research -0.80 to -0.05, owner observation only | `collaborative_band_unmet:substantial, collaborative_effect_band_unmet:substantial` |
| Override research -0.80 to 0.00, owner observation only | `collaborative_band_unmet:substantial, collaborative_effect_band_unmet:substantial` |
| Override research -0.80 to 0.20, owner observation only | `collaborative_band_unmet:substantial, collaborative_effect_band_unmet:substantial` |
| Override research -0.80 to -0.95, owner observation only | `accepted (replacement -0.95, departure -0.15, magnitude 0.15, band small)` |
| Override research -0.80 to 0.00, accepted verified fact (e1), medium confidence | `accepted (replacement 0.00, departure 0.80, magnitude 0.80, band substantial)` |
| Override research -0.80 to 0.20, accepted verified fact (e1), medium confidence | `accepted (replacement 0.20, departure 1.00, magnitude 1.00, band substantial)` |
| Research -1.00: second subjective step to -0.50 (measured from the anchor: 0.50) | `collaborative_band_unmet:moderate, collaborative_effect_band_unmet:moderate` |

## 9. What is deterministic here and what needs live evaluation

**Enforced mathematically (F3, deterministic):** the contracts and strict parsing; Lucy's classification rules (a verified fact cites usable sealed evidence, for Lucy's own claims as for the owner's; credible observations name a source; inferences name premises; suggested kinds never govern); outcome consistency; bands on each effect's own basis and on the event-team collaborative component; override magnitude as the departure from the anchor; every change measured against the fixed anchor, so repeated rounds never reset an allowance; events joined across argument ids, mechanisms, categories and key names through shared basis elements, basis evidence, the argued slot and overridden research; an incremental rationale wherever the event already carries a research effect; hard limits on the complete scenario and on every combination of conditions; exclusive conditions never combined; carried adjustments pending until reassessed; replay verification; no write path to research, revisions, selections, portfolios or Your View.

**Needs live evaluation (C2b, CP9.6):** whether the incremental rationale is true (that the anchor really does not reflect the point); semantic duplication or deliberate splitting into differently named events with fresh elements; whether a cited evidence id actually supports the claim (traceability is not verification); fair classification and proportionate magnitudes within the ceiling; whether supporting and countervailing elements are complete; and whether Lucy concedes or disagrees on the merits without sycophancy or contrarianism.
