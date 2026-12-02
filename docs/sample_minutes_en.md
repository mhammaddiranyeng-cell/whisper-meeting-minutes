# Weekly Sync En

**Date:** 2026-12-01 · **Duration:** 00:02:46 · **Language:** en · **Engine:** offline

## Summary

- Rana: The YOLOv8n model is at 91 percent mAP on the new river dataset, but plastic bottles under shade are still confused with cans.
- Mhammad: We decided to keep the Raspberry Pi 4 and not move to a Jetson for the pilot, the power budget matters more.
- Mhammad: Let's go with MQTT over the municipality Wi-Fi for telemetry, with a 4G fallback.

**Topics:** pilot, municipality, site, sorting, river, float

## Decisions

- We decided to keep the Raspberry Pi 4 and not move to a Jetson for the pilot, the power budget matters more. — Mhammad `[00:01:31]`
- Let's go with MQTT over the municipality Wi-Fi for telemetry, with a 4G fallback. — Mhammad `[00:02:22]`

## Action items

| # | Owner | Task | Due | Said at |
|---|---|---|---|---|
| 1 | Rana | Collect 300 more shaded images from the river bank | 2026-12-04 (by Friday) | 00:00:44 |
| 2 | Karim | Add a debounce timer to the float switch rung before the site visit | 2026-12-02 (by Wednesday) | 00:01:12 |
| 3 | Mhammad | Send the solar spec and the site checklist | 2026-12-02 (tomorrow) | 00:01:47 |
| 4 | Karim | Update the wiring diagram in the report | 2026-12-10 (10 December) | 00:02:35 |

## Risks & concerns

- The YOLOv8n model is at 91 percent mAP on the new river dataset, but plastic bottles under shade are still confused with cans. — Rana `[00:00:15]`
- That is a risk for the pilot. — Mhammad `[00:00:31]`
- One concern is the float switch on the sump, it chattered twice during the test run. — Karim `[00:00:58]`

## Open questions

- We still don't know who pays for the RS-485 cabling on site, that is an open question. — Karim `[00:02:10]`

## Attendees (talk time)

- Mhammad: 00:01:18 (47%)
- Rana: 00:00:51 (31%)
- Karim: 00:00:37 (22%)
