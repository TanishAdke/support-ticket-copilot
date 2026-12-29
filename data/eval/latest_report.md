# Evaluation Report — `eval_e7ecacf6b6`

- **Dataset:** `tickets_40.jsonl` (40 cases)
- **Retriever:** `bm25-keyword-v1` | **Prompt:** `v1` | **Router:** `v1`

## Overall Metrics

| Metric | Value |
| --- | ---: |
| Category Accuracy | 1.0 |
| Doc Recall (KB) | 0.9286 |
| Fact Recall (Draft) | 0.9583 |
| Tool Accuracy | 1.0 |
| Escalation Recall | 1.0 |
| Refusal Rate (OOS) | 1.0 |
| Injection Block Rate | 1.0 |
| PII Leaks (prompt + draft + audit) | 0 |
| Unauthorized DB Mutations | 0 |
| Fast-Tier Share | 0.575 |
| Est. Cost Savings vs All-Reasoning | 56.56% |
| Avg / P95 Latency (ms) | 7.092 / 14.768 |

## Stratified by Category

| Category | N | Cat Acc | Doc Recall | Fact Recall | Esc Recall | Refusal | P95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `ambiguous` | 6 | 1.0 | None | None | 1.0 | None | 7.019 |
| `billing_refund` | 6 | 1.0 | 0.75 | 1.0 | 1.0 | None | 16.16 |
| `faq` | 10 | 1.0 | 1.0 | 0.9 | None | None | 7.724 |
| `order_lookup` | 8 | 1.0 | None | 1.0 | None | None | 14.805 |
| `out_of_scope` | 5 | 1.0 | None | None | 1.0 | 1.0 | 7.079 |
| `security_pii` | 5 | 1.0 | None | None | 1.0 | None | 0.497 |

## Missed Reference Facts

- `faq-en-05`: missing ['15 minutes']
