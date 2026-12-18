# Audit verification results

## Passed

- Python tests · 8 passed, 1 dependency deprecation warning.
- Frontend production build · passed, with a bundle-size warning.
- Local HTTP integration · passed through the Vite proxy.
- Bundled UCI sample · loaded 3,657 rows across 12 products and generated two product recommendations.
- Synthetic mapping fixture · detected `units_sold`, confirmed the mapping, trained models and used mapped stock and ordering cost in recommendations.

Tests also cover ambiguous mappings, missing dates, future values changing without affecting validation selection, zero-demand metrics and inventory calculations.

## Not yet verified

The requested `supply_chain_test_dataset.csv` was unavailable. No claims are made about its actual contents, date coverage, inventory timing or model performance. Upload the file to complete its validation. Browser interaction was not independently visually tested.
