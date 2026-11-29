# Purchasing terminology

| Term | Meaning |
| --- | --- |
| Procurement | Obtaining materials or services from suppliers |
| Purchase requisition | Internal request to buy something |
| Purchase order (PO) | Formal order sent to a supplier |
| PO item / case | One line of an order, followed as a process instance |
| Supplier / vendor | Company supplying the goods or services |
| Goods receipt (GR) | Company record acknowledging receipt of goods |
| Invoice receipt (IR) | Company record of the supplier's bill |
| Three-way matching | Comparing the PO, goods receipt and invoice |
| Two-way matching | Comparing the PO and invoice under the applicable rules |
| Consignment | Goods held under an arrangement with a different consumption/settlement flow |
| ERP | Business system recording orders, receipts and accounting events |
| Event log | Table of case IDs, activities and timestamps |
| Trace | The ordered events for one item |
| Variant | An activity sequence shared by one or more items |
| Directly-follows edge | Two activities recorded consecutively in a case |
| Rework proxy | Explicit activity selected as evidence of corrective handling |
| Prefix | Event history available at a particular prediction moment |
| Regression | Predicting a numeric value, here remaining days |
| MAE | Average absolute prediction error, measured here in days |
| Leakage | Using information unavailable at the prediction moment |
| Grafana | Software for querying and displaying operational metrics |

## Example

A factory orders 100 bearings. The supplier sends them to the factory warehouse. The warehouse records goods receipt; accounts payable records the supplier invoice. A price mismatch might need correction before settlement. The materials travel from supplier to factory; money moves from buyer to supplier. This project follows recorded business events. Vehicle location tracking would require a separate transport data source.

If an order starts on day 0, its invoice is recorded on day 5, and its first clearance is on day 14, the remaining-time training target at invoice receipt is 9 days. The model receives only information known by day 5.
