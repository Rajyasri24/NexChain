# Datasets and application data

The project uses **research datasets** and **client operational data** for different purposes. They should not be mixed conceptually.

## A. Research dataset for model training

### DataCo SMART Supply Chain

Official source: Mendeley Data / Elsevier  
DOI: `10.17632/8gx2fvg2k6.5`  
Record: https://data.mendeley.com/datasets/8gx2fvg2k6/5

Use DataCo to train the delivery-delay duration model. The target is:

```text
delay_days = max(
    Days for shipping (real)
    - Days for shipment (scheduled),
    0
)
```

Do **not** use these columns as model inputs because they reveal the outcome:

- `Days for shipping (real)`
- `Delivery Status`
- `Late_delivery_risk`

Training command:

```bash
cd backend
python scripts/train_delay_model.py --csv data/raw/DataCoSupplyChainDataset.csv --trials 12
```

The resulting model replaces the demo artifact in `backend/model_artifacts/delay_model.txt`. The rest of the backend does not need to be rewritten.

## B. Research datasets for optimization validation

### Production–Inventory Control dataset

Official source: https://data.mendeley.com/datasets/cx555kswk3/2

Use it to validate production/inventory recovery constraints. It is **not** used to train LightGBM.

### Solomon VRPTW benchmark

Official source: https://www.sintef.no/projectweb/top/vrptw/solomon-benchmark/

Use it to validate vehicle routing and time-window optimization. It is **not** used to train LightGBM.

## C. Client operational data used by the app

The running B2B application accepts CSV uploads from **Operations → Data management** for the normal client/user role. Supported datasets are:

1. `disruptions`
2. `materials`
3. `production_orders`
4. `customers`
5. `shipments`
6. `vehicles`

Populated acceptance-test templates are included under `data/templates/` (100 delivery orders, 100 materials, 160 production orders, 100 customers, 140 shipments and 60 vehicles).

Recommended import order:

```text
disruptions
   ↓
materials
   ↓
production_orders
   ↓
customers → shipments → vehicles
```

`production_orders` refers to a disruption using `disruption_order_number`, so disruptions must be imported first. `shipments` refers to a delivery customer using `client_code`; the customer destination and coordinates are then used automatically for routing, so customers must be created/imported before shipments.

## Why there are separate datasets

- **DataCo** proves the predictive ML component.
- **Production–inventory data** proves recovery planning.
- **Solomon** proves route optimization.
- **Client CSV uploads** are what make the application usable with an organization's own day-to-day operational records.

The public research datasets are not claimed to come from the same company.
