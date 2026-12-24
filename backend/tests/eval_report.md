# CineScope AI evaluation report

- Run: 2026-12-18 12:20
- Model: google_genai / gemini-3.5-flash-lite
- **Pass rate: 15/15 = 100%** (target 80%: met)
- Total time: 7.9 min

## By category

| Category | Passed | Total | Rate |
|---|---|---|---|
| sql | 6 | 6 | 100% |
| research | 3 | 3 | 100% |
| combined | 6 | 6 | 100% |

## Questions

| Result | Id | Agents that ran | Agents OK | Missing facts | Steps | Time |
|---|---|---|---|---|---|---|
| ✅ | sql_film_count | sql_agent | yes | - | 2 | 21s |
| ✅ | sql_store_revenue | sql_agent | yes | - | 2 | 16s |
| ✅ | sql_top_categories | sql_agent, analyst | yes | - | 3 | 27s |
| ✅ | sql_most_rented_film | sql_agent | yes | - | 2 | 51s |
| ✅ | sql_customer_countries | sql_agent | yes | - | 2 | 19s |
| ✅ | sql_top_customer | sql_agent | yes | - | 2 | 27s |
| ✅ | research_streaming_trends | research_agent | yes | - | 2 | 22s |
| ✅ | research_physical_media | research_agent | yes | - | 2 | 44s |
| ✅ | research_subscription_prices | research_agent | yes | - | 2 | 17s |
| ✅ | combined_categories_trending | sql_agent, research_agent | yes | - | 3 | 41s |
| ✅ | combined_top_actor | sql_agent, research_agent | yes | - | 3 | 29s |
| ✅ | combined_rental_price | sql_agent, research_agent, analyst | yes | - | 4 | 42s |
| ✅ | combined_store_market | sql_agent, research_agent, analyst | yes | - | 4 | 51s |
| ✅ | combined_countries_streaming | sql_agent, research_agent | yes | - | 3 | 51s |
| ✅ | combined_most_rented_genre | sql_agent, research_agent | yes | - | 3 | 18s |
