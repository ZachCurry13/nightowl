# Themes

One file per theme, named `<theme>.css`. Pick one with the `NIGHTOWL_THEME` setting (default `night`).
A theme only defines the names below; pages never use raw colors or font names. To make a new theme,
copy `night.css`, change the values, and keep every name.

`day.css` is a light theme. On the Live page, More, then Theme, lets everyone choose Night, Day, or follow the phone's light or dark setting (saved on that device, or with the sign-in).

`redlight.css` is a second theme the page switches to in bedside mode (dim red on black, easy on the eyes in a dark room). It is not chosen with `NIGHTOWL_THEME`. `amberlight.css`, `greenlight.css` and `bluelight.css` are the same dim look in other colors, picked with the bedside screen's Color setting. In all four, `--warning` stays a bright red-orange so an alert stands out.

| Name | What it colors |
|---|---|
| `--page` | Page background |
| `--card` | Tiles, cards, and the selected tab; see-through under the numbers and buttons of the full-screen camera |
| `--card-raised` | Cards that should stand out from other cards: the main heart-rate card, menus, dialogs |
| `--tonal-button` | Background of quieter buttons (Copy, Revoke), small chips, the selected page in the bottom bar, and the "Updated" pill |
| `--tonal-button-text` | Text and icons on `--tonal-button` |
| `--card-edge` | Borders and chart grid lines |
| `--text` | Main text; also tints the camera picture on the bedside screen |
| `--text-muted` | Labels, units, axis text, small notes |
| `--main-button` | Background of the main (filled) button; your notes in the night chart |
| `--main-button-text` | Text on the main button |
| `--good` | Healthy status: "Updated", no alerts, "In use", the dot next to "Live", and the bar of a position code that is ready to use |
| `--warning` | Problems: no recent data, login rejected, active alerts; "tummy" in the body position strip, crying in the night chart |
| `--meter-low` | Sound meter on the camera: the first two lights (quiet) |
| `--meter-mid` | Sound meter: the middle two lights, and the crying face; sounds in the night chart, so it must not look like `--warning` |
| `--meter-high` | Sound meter: the last light (loud) |
| `--line-heart` | Heart rate numbers, line and bars |
| `--line-oxygen` | Oxygen numbers and line; movement seen by the camera in the night chart |
| `--sleep-awake` | Awake band in the night chart, and "off" or "unsure" in the body position strip |
| `--sleep-light` | Light sleep band, time-asleep bars, and "back" in the body position strip |
| `--sleep-deep` | Deep sleep band, and "side" or "left side" in the body position strip |
| `--state-deep` | Bedside screen: sleep level text while in deep sleep (dimmest) |
| `--state-light` | Bedside screen: sleep level text while in light sleep |
| `--state-awake` | Bedside screen: sleep level text while awake (brightest) |
| `--baseline-band` | Shaded "usual range" behind the heart-rate line |
| `--line-skin` | Skin temperature line, and "right side" in the body position strip |
| `--movement` | Movement bars |
| `--font-body` | Text font |
| `--font-numbers` | Large numbers font |
