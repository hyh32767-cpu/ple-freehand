Completed the coordinated IFC4 model and deterministic generator.

**Deliverables**
- [solution.py](output/solution.py) — self-contained Python generator
- [model.ifc](output/model.ifc) — coordinated IFC4 model
- [reconciliation.json](output/reconciliation.json) — drawing reconciliation, clearances and routing diagnostics

### Verification results

| Check | Result |
|---|---:|
| IFC4 validation with EXPRESS rules | Passed |
| Hard clashes detected | 0 |
| Cabinets | 94 |
| CRAHs served | 16/16 |
| Sprinkler heads | 104 |
| Minimum row coverage | 84.3% |
| Maximum busway support spacing | 1,376 mm |
| Total service centreline length | 150.61 m |
| Generator runtime | Approximately 6 seconds |

The busway runs overhead between sprinkler lines. The telecom tray and insulated chilled-water network occupy separate under-floor tiers. All three networks are connected to their service entries.

Two independent builds produced byte-identical IFC and JSON files.

**Qualification:** The supplied brief references an exact IFC typing and property-set table without including it. I used IFC4-native element classes and documented `Pset_DCM_*` properties. The model passed local schema and geometric checks, but compatibility with the undisclosed grading contract remains unverified.