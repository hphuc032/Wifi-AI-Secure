# APP-11.1 · Persisted dashboard views

Overview (Tổng quan), AI Detection and Attack History default to persisted
events, fetched using the same FastAPI event client as Detection History.
Those three pages offer an explicit MOCK / DEMO source option. The choice
is retained in the Streamlit session when visiting other pages. Detection
History and Alert Management always read persisted events. Model Evaluation
continues to wait for the AI evaluation report.

Overview shows up to ten recent events. AI Detection, Attack History and
Detection History reuse the server-side exact label/alert filters and
offset pagination. Alert Management remains read-only with its alert filter.
Loading, empty and failed requests have distinct presentation. A failed
persisted request does not switch to demo data.

Persisted rows display UTC timestamps, model identity, confidence and
the alert flag. Experimental rows display finite anomaly scores and the
two configured severities from the existing event details, alongside
confidence. The mode markers reflect declarations stored in the event
and do not attest to origin. Missing or invalid values are left blank.
The table does not mutate events. The existing event detail view remains
available for inspection of the stored payload.

No database-wide totals or trends are computed from the recent page.
Global aggregation and additional filters would require a reviewed
read API. Official inference and production deployment verification
remain outside this change.
