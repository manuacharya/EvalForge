# Evaluation methodology

## Import contract

Import a UTF-8 JSON array of objects or a CSV with a header. Use unique IDs and distinct inputs after case folding and whitespace normalization. Files and expanded datasets are limited to 1 MB and 200 cases. Specify optional lists and schemas as JSON in CSV cells. Empty optional CSV cells use defaults.

```csv
id,category,input,expected,method,tolerance
M01,Arithmetic,Divide 10 by 3 to two decimals,3.33,numeric,0.005
```

```json
[
  {"id":"S01","category":"Inventory","input":"Return JSON with count for four boxes.","expected":"{\"count\":4}","method":"json","expected_schema":{"type":"object","properties":{"count":{"type":"integer"}},"required":["count"],"additionalProperties":false}},
  {"id":"C01","category":"Clarification","input":"Ask for my preferred date.","expected":"What date?","method":"content","required":["date","?"],"prohibited":["booked"],"difficulty":"easy","tags":["booking"]}
]
```

## Scoring

Every applicable deterministic check must pass. Expected values are strings. Exact checks compare characters. Normalized and classification checks collapse spaces and case-fold. Numeric checks use absolute tolerance. Content checks require all specified substrings. Any method may include case-insensitive required and prohibited phrases. Substring checks can miss paraphrases and can match out of context.

Token F1 uses word counts with repeated tokens, twice the shared count divided by the sum of both lengths. The default threshold is 0.70. This measures lexical overlap only. JSON checks require parsing, required-field coverage, schema compliance and reference equality. The supported schema subset is a flat object with required keys and string, integer, number or boolean properties. External references are excluded.

The optional Gemini judge receives the input, reference and generated response as untrusted JSON plus a separate system rubric. Each of correctness, relevance, completeness, clarity and adherence needs at least 4 of 5. Invalid verdicts are errors. A judge can misread evidence or be influenced by hostile instructions. Review individual explanations before acting.

## Interpreting comparisons

Pass rates use all scheduled cases, including errors and pending items. Compliance counts schema-valid outputs over scheduled JSON cases. The error rate counts execution errors over all scheduled cases. Times cover generation through scoring and optional judging. P95 uses nearest rank. Token totals require complete usage. Cost needs explicit USD input and output rates per million tokens and reconciled token counts. Thinking tokens use the output rate. Pricing discounts and caching can affect invoices.

Default gates require at least 85% passing, no more than 5 percentage points of decline, at least 90% schema compliance and zero execution errors. Set compliance to zero for datasets without JSON. Add category floors and an optional P95 ceiling as needed. Missing required metrics, incompatible fingerprints, differing coverage or judge settings, and incomplete runs yield insufficient evidence. Otherwise any violated threshold fails the assessment. Assessments are advisory.

Transitions from pass to a non-pass are regressions. A newly passing case is an improvement. Identical statuses are unchanged even if the text differs. Missing results are shown separately. Check model, prompt and provider snapshots for confounding differences.

## Simulator

The baseline injects an incorrect response every seventh case. Improved uses every 37th. Regressed uses every fourth plus malformed JSON and omitted policy terms. Other profiles isolate individual fault types. Correct uses the reference itself. Profiles control the output independently of the prompt. These fixtures demonstrate scoring and regression detection and provide no estimate of model quality.
