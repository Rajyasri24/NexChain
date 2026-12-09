# Acceptance-test CSV templates

These files are intentionally populated with realistic synthetic operational records so the complete workflow can be smoke-tested without external company data. They are **not** the academic ML training dataset.

## Included
- `disruptions_template.csv` — 100 delivery orders
- `materials_template.csv` — 100 materials
- `production_orders_template.csv` — 160 production orders
- `customers_template.csv` — 100 delivery customers/sites with coordinates
- `shipments_template.csv` — 140 shipments (including READY and HOLD states)
- `vehicles_template.csv` — 60 vehicles

## Import order in Operations → Data management
1. Delivery orders (`disruptions`)
2. Materials
3. Production orders
4. Customers
5. Shipments
6. Vehicles

The files are relationally consistent: production orders reference delivery orders/materials, and shipments reference production orders/customers.
