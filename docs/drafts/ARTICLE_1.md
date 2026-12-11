# Article draft 1 (not published)

Status: **draft, not posted.** Intended place: InterSystems Developer Community. Numbers are those of the contest dataset at its snapshot date 2026-12-11 and are checked by `./run_all.sh`.

---

## Which open orders can we really ship? A Promise Check on Supply Chain Orchestrator

Sam runs the CrunchCo warehouse in the holiday rush. The contest dataset gives Sam 400 open sales orders and 120 inventory lots, and the usual question arrives every morning: which of these orders can go out with what is on the shelves today?

Counting stock per item does not answer it. Three things get in the way:

- **Stock is shared.** Many orders want the same part. If each order is checked on its own against the full stock, every one of them looks fine and together they are not.
- **Orders are for finished products, stock is in parts.** The order line says "holiday gift box", the shelf holds candy canes.
- **Food expires.** A lot that is good today may not be good on the day the order ships.

Holiday Promise Check is a small application on InterSystems Supply Chain Orchestrator (SCO) Community Edition that answers the question with four plain rules.

### The rules

1. Only sales orders with status Open take part.
2. Each order line is exploded one level through the bill of materials, so demand is expressed in parts.
3. A lot counts for an order only if it expires more than 21 days after the order's ship date (the committed ship date, or today if that date has passed).
4. Orders are served in the order of their committed ship date. An order gets stock only if all of its parts can be covered; otherwise it takes nothing and is reported as short. Within a part, the lot that expires first is used first.

Everything is read from the SCO data model (`SC_Data.SalesOrder`, `SalesOrderLine`, `BillOfMaterials`, `ProductInventory`) and served by an IRIS REST API:

```
GET /api/holiday/promise/summary
GET /api/holiday/promise/check?order=<uid>
```

### What it says about the dataset

- 100 of the 400 open orders are covered by today's stock: 9,293.14 USD of order value, against 32,068.74 USD that is short.
- The bottleneck is one part: PART001, 70 on hand against a demand of 537. 218 orders are short because of it.
- The answer for one order shows the parts needed, the lots taken and, for a short part, what is on the way: 2,448 units of PART001 are in transit with arrival dates from 8 to 15 December, and 22 open purchase order lines add 6,150 more. The application shows this as evidence. It does not promise against stock that has not arrived.

### What it is not

It is not the largest number of orders that could ship. Serving the orders that need the least of the bottleneck part first would cover 122 orders instead of 100. We serve by committed date on purpose: the customer who was promised first is served first, and Sam can explain the result to anybody who asks. The check script prints the alternatives so the difference is visible.

### Checking the answer

A number like "100 of 400" is easy to get wrong, so the repository contains an independent reference: a Python script that fetches the raw rows through the SCO Data API, applies the same rules in its own code and compares order by order. It also checks the edges: a ship date in the past, a lot that expires exactly on the limit day, an order that fits exactly, an order that is skipped while a later one is served. 35 comparisons, all of them part of the one command that builds the application.

### What we learned about SCO on the way

- The Data API pages from index 0 and returns at most 1,000 rows per page.
- In ObjectScript, `<` and `>` compare strings as numbers. Date strings need the `]]` operator, or the earliest arrival date comes out wrong.
- SQL `GROUP BY` returns strings in upper case unless the column is wrapped in `%EXACT()`.

The repository, with one script that starts SCO, loads the dataset and runs every check: <https://github.com/yujy9210-oss/holiday-promise-check> *(private until the team publishes it)*.
