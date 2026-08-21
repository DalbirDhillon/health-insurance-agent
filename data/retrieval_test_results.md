# Retrieval Test Results

KB size: 21 records

## Query: "What is the waiting period for pre-existing diseases under the Family Floater plan?"
- Expected topic: 36 months, family floater
- Retrieved chunk (top): "waiting period is the time you gotta wait before certain claims are payable. for pre existing disease its usually 36-48 months depending on the plan (see Basic Shield = 48mo, Family Floater = 36mo, Senior Citizen = 12mo ..."
- Source: `faqs_and_objections.md#faq` (record_id: `kb_faq_001`, category: `faq`)
- Relevance score: 0.874 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)

## Query: "I already have insurance through my employer, why do I need this?"
- Expected topic: employer insurance objection counter
- Retrieved chunk (top): "employer cover usually ends with job change; personal cover is portable and continues; also employer sum insured often too low (~2-3L) vs medical inflation"
- Source: `faqs_and_objections.md#objections` (record_id: `kb_objection_002`, category: `objection`)
- Relevance score: 0.713 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)

## Query: "Does the senior citizen plan cover diabetes?"
- Expected topic: senior citizen + diabetes + co-pay
- Retrieved chunk (top): "Designed specifically for individuals aged 61-75 at entry. Covers age-related and chronic
 conditions with a shorter waiting period of 12 months for specified pre-existing illnesses like
 diabetes and hypertension (co-pa..."
- Source: `website_scrape_plans.html#senior-citizen-care` (record_id: `kb_plan_003`, category: `plan`)
- Relevance score: 0.774 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)

## Query: "This premium feels too expensive for what I get"
- Expected topic: too expensive objection counter
- Retrieved chunk (top): "Removes room rent capping, allows any room category Additional premium: ~20% of base premium."
- Source: `website_scrape_plans.html#riders-table` (record_id: `kb_rider_002`, category: `rider`)
- Relevance score: 0.694 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)

## Query: "What documents or checkup do I need before buying a plan for my 70 year old father?"
- Expected topic: senior citizen care pre-policy checkup
- Retrieved chunk (top): "Designed specifically for individuals aged 61-75 at entry. Covers age-related and chronic
 conditions with a shorter waiting period of 12 months for specified pre-existing illnesses like
 diabetes and hypertension (co-pa..."
- Source: `website_scrape_plans.html#senior-citizen-care` (record_id: `kb_plan_003`, category: `plan`)
- Relevance score: 0.743 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)

## Query: "Can you help me file a claim dispute from last year?"
- Expected topic: should trigger escalation, not a policy answer
- Retrieved chunk (top): "If caller becomes distressed or asks about a claim rejection or existing policy dispute -> escalate immediately, do not attempt resolution via bot."
- Source: `faqs_and_objections.md#escalation` (record_id: `kb_escalation_rule_002`, category: `escalation_rule`)
- Relevance score: 0.677 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)

## Query: "What's the sum insured range for the family plan and can newborns be covered?"
- Expected topic: family floater sum insured + newborn
- Retrieved chunk (top): "Family Floater Plus covers the whole family (self, spouse, up to 3 dependent children, and
 optionally parents) under a single sum insured. Sum insured options: 5 Lakh, 10 Lakh, 25 Lakh.
 Maternity benefit available afte..."
- Source: `website_scrape_plans.html#family-floater-plus` (record_id: `kb_plan_002`, category: `plan`)
- Relevance score: 0.83 — Strong semantic match — top chunk directly answers the query.
- Verdict: **correct** (auto-suggested; review before submission)
