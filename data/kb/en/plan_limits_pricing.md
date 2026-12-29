# Plans, Quotas & Pricing

| Plan | Monthly Price | Team Seats | API Rate Limit | Support SLA |
| --- | ---: | ---: | ---: | --- |
| Starter | $29 / mo | 3 seats | 60 req/min | 24 business hours |
| Pro | $99 / mo | 15 seats | 300 req/min | 8 business hours |
| Enterprise | Custom | Unlimited | Custom | 2 hours + dedicated channel |

- Upgrading takes effect immediately with prorated billing.
- Downgrading takes effect at the start of the next billing cycle; existing seats above the limit become read-only.
- Exceeding the API rate limit returns HTTP `429 Too Many Requests` with a `Retry-After` header.
