# Data

**Fictional company.** Everything in this folder is invented for demonstration purposes:
*Lindenhain Kaffee GmbH*, its town, products, prices, policies, customers and orders.
Any resemblance to real companies or people is coincidental. Email addresses use the reserved
`example` domains and the postal code `00000` does not exist.

| Path | Content |
|------|---------|
| `docs/` | 14 German company documents (the knowledge base the agent searches) |
| `orders.json` | 20 fake orders with different statuses (the "order database") |

Order prices, totals and shipping costs are checked against the documents by
`tests/test_data_consistency.py`.
