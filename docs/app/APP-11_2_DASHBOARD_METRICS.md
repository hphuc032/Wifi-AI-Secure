# APP-11.2 · Overview metrics

Persisted Overview uses GET /dashboard/event-summary for the four KPI
cards and the Plotly label, source and daily UTC charts. The recent-events
table continues to use GET /events independently. It is never used to
calculate a total.

Both requests use WIFI_AI_API_BASE_URL and the existing five-second timeout.
The summary client validates the response with EventSummary. An empty
summary shows zero counts and an undefined alert rate, without charts.
Errors are shown without response bodies or a mock fallback. The source
selector still allows explicit MOCK / DEMO mode, which does not call the
persisted APIs.

Charts use the supplied categories, counts and UTC dates. Missing days
are not filled. Source categories are displayed as stored, including
synthetic_mock; a source name is not proof of inference mode or provenance.
The figures represent persisted events, not confirmed real-world attacks.
