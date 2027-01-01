# Cloudburst Early Warning System - Frontend

Lead: Jai Pal

Dashboard for live readings, graphs, risk level, sensor health and alerts. Plain HTML, CSS and JavaScript, with Chart.js from a CDN.

## Run

Start the backend on port 8000, then from the repository root:

    python -m http.server 5500 --directory frontend

Open http://localhost:5500. To use another backend, add this to `index.html`:

    <meta name="api-base" content="https://your-host/api/v1">

- The rain panel shows stored hourly totals. Hours without readings are marked as no data. **Download CSV** exports the station's readings.
- The alert log lists finished alerts after the page is opened again.
- Missing values are shown as `--`, and a station without recent data is shown as `NO RECENT DATA`, never as normal.
- The simulation buttons show a clear notice and pause live updates until **Return to live data** is pressed.

## Tests

    node --test frontend/tests/test_dashboard_node.js
    node frontend/tests/test_formatters.js

The same dashboard suite can be run in the browser with **Run Frontend Test Suite**.
