"""MCP server package exposing read-only resources, read tools, and guarded destructive tools.

Planned tools (implemented in M2):
- Resources (GET/read-only): `kb://policies`, `ticket://schema`, `system://health`
- Read tools: `search_kb(query, lang, top_k)`, `get_order(order_id)`
- Destructive tools (`destructiveHint: true` + server-side signed approval token):
  `issue_refund(order_id, amount, approval_token)`,
  `update_account_status(customer_id, status, approval_token)`
"""
