# CAN.2 captured Bank of Canada exchange-rate evidence

Captured 2026-12-06 22:19 UTC by `scripts/can_fx_capture.py`.
Source: Bank of Canada Valet, `https://www.bankofcanada.ca/valet`, series `FXUSDCAD`, no key, no personal contact sent.

## 1. Series description

What the series is, its unit and its frequency.

Asked: `/series/FXUSDCAD/json`

Response headers (those that could say when a rate was published):

```json
{
  "Date": "Sun, 06 Dec 2026 22:19:23 GMT",
  "Cache-Control": "max-age=30",
  "Expires": "Sun, 06 Dec 2026 22:19:53 GMT"
}
```

```json
{
  "terms": {
    "url": "https://www.bankofcanada.ca/terms/"
  },
  "seriesDetails": {
    "name": "FXUSDCAD",
    "label": "USD/CAD",
    "description": "Daily average exchange rate of the US dollar in Canadian dollars.",
    "dateFormat": "daily",
    "metadata": {
      "frequency": "Business daily",
      "unit": "Canadian dollars per US dollar"
    }
  }
}
```

## 2. Newest observations

Which days have a rate, to see weekends and the newest date against the capture time.

Asked: `/observations/FXUSDCAD/json?recent=15`

Response headers (those that could say when a rate was published):

```json
{
  "Date": "Sun, 06 Dec 2026 22:19:25 GMT",
  "Cache-Control": "max-age=30",
  "Expires": "Sun, 06 Dec 2026 22:19:55 GMT"
}
```

Observations returned: 15

| Date | Rate (CAD per USD) |
| :--- | :--- |
| 2026-12-04 | 1.4213 |
| 2026-12-03 | 1.4266 |
| 2026-12-02 | 1.4235 |
| 2026-12-01 | 1.4265 |
| 2026-11-30 | 1.4275 |
| 2026-11-27 | 1.4247 |
| 2026-11-26 | 1.4243 |
| 2026-11-25 | 1.4219 |
| 2026-11-24 | 1.4296 |
| 2026-11-23 | 1.4369 |
| 2026-11-20 | 1.4325 |
| 2026-11-19 | 1.4317 |
| 2026-11-18 | 1.4326 |
| 2026-11-17 | 1.4291 |
| 2026-11-16 | 1.4298 |

Terms the service gives:

```json
{
  "url": "https://www.bankofcanada.ca/terms/"
}
```

## 3. A range across the year-end holidays

Which days are missing around Christmas and New Year, which sets the longest normal gap.

Asked: `/observations/FXUSDCAD/json?start_date=2025-12-19&end_date=2026-01-06`

Response headers (those that could say when a rate was published):

```json
{
  "Date": "Sun, 06 Dec 2026 22:19:28 GMT",
  "Cache-Control": "max-age=30",
  "Expires": "Sun, 06 Dec 2026 22:19:58 GMT"
}
```

Observations returned: 10

| Date | Rate (CAD per USD) |
| :--- | :--- |
| 2025-12-19 | 1.3781 |
| 2025-12-22 | 1.3748 |
| 2025-12-23 | 1.3705 |
| 2025-12-24 | 1.3674 |
| 2025-12-29 | 1.3686 |
| 2025-12-30 | 1.3693 |
| 2025-12-31 | 1.3706 |
| 2026-01-02 | 1.3737 |
| 2026-01-05 | 1.3768 |
| 2026-01-06 | 1.3789 |

Terms the service gives:

```json
{
  "url": "https://www.bankofcanada.ca/terms/"
}
```

## 4. A range across a weekend

A plain weekend, and the answer for the day after the newest rate.

Asked: `/observations/FXUSDCAD/json?start_date=2026-11-27&end_date=2026-12-07`

Response headers (those that could say when a rate was published):

```json
{
  "Date": "Sun, 06 Dec 2026 22:19:30 GMT",
  "Cache-Control": "max-age=30",
  "Expires": "Sun, 06 Dec 2026 22:20:00 GMT"
}
```

Observations returned: 6

| Date | Rate (CAD per USD) |
| :--- | :--- |
| 2026-11-27 | 1.4247 |
| 2026-11-30 | 1.4275 |
| 2026-12-01 | 1.4265 |
| 2026-12-02 | 1.4235 |
| 2026-12-03 | 1.4266 |
| 2026-12-04 | 1.4213 |

Terms the service gives:

```json
{
  "url": "https://www.bankofcanada.ca/terms/"
}
```

## 5. A day with no observation

What the service answers for a Saturday: an empty list, or an error.

Asked: `/observations/FXUSDCAD/json?start_date=2026-12-05&end_date=2026-12-05`

Response headers (those that could say when a rate was published):

```json
{
  "Date": "Sun, 06 Dec 2026 22:19:32 GMT",
  "Cache-Control": "max-age=30",
  "Expires": "Sun, 06 Dec 2026 22:20:02 GMT"
}
```

Observations returned: 0

| Date | Rate (CAD per USD) |
| :--- | :--- |

Terms the service gives:

```json
{
  "url": "https://www.bankofcanada.ca/terms/"
}
```

## 6. The reciprocal series, if one exists

Whether the Bank publishes the reverse direction as a series of its own.

Asked: `/series/FXCADUSD/json`

Response headers (those that could say when a rate was published):

```json
{
  "Date": "Sun, 06 Dec 2026 22:19:34 GMT",
  "Cache-Control": "max-age=30",
  "Expires": "Sun, 06 Dec 2026 22:20:04 GMT"
}
```

```json
{
  "terms": {
    "url": "https://www.bankofcanada.ca/terms/"
  },
  "seriesDetails": {
    "name": "FXCADUSD",
    "label": "CAD/USD",
    "description": "Daily average reciprocal exchange rate of the Canadian dollar in US dollars.",
    "dateFormat": "daily",
    "metadata": {
      "frequency": "Business daily",
      "unit": "US dollars per Canadian dollar"
    }
  }
}
```

