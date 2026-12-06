# OXYGEN — Sector 01: AWAKENING

## Design intent

Sector 01 is the campaign's opening scene. VANTA, marked as `SUBJECT 001`, wakes alone in a long-abandoned research complex. The sequence establishes the setting with a short, skippable cinematic, then hands control to the player for a quiet walk to the emergency generator.

This remains a normal OXYGEN sector loaded through `Level`, with the existing `Player`, collision, camera, menu, save and sector-completion paths. `AwakeningScene` owns only the sector's cached illustration, presentation timing, localized objective and generator state.

## Sequence and state changes

```mermaid
stateDiagram-v2
    [*] --> Cinematic: new profile
    [*] --> ExploreDark: intro already seen
    Cinematic --> ExploreDark: sequence ends or player skips
    ExploreDark --> Powering: VANTA activates generator nearby
    Powering --> ExplorePowered: lights settle / monitor updates
    ExplorePowered --> SectorComplete: player reaches opened airlock
```

Skipping or finishing the intro writes the additive `awakening_seen` save field. Existing save data remains valid because the field is read with a default. Replaying the sector starts on the lab floor in darkness and keeps the generator objective.

## World layout

| Element | World position | Purpose |
|---|---:|---|
| Capsule | x=500, y=220 | Holds VANTA during the introduction; carries the required subject label |
| Spawn | x=620, floor y=548 | Safe player handoff after the wake-up |
| Generator | x=2680 | Required interaction that restores power |
| Status monitor | x=2492 | Shows `AWAKENING COMPLETE` after power is stable |
| Airlock | x=3492 | Opens after generator activation and uses normal sector progression |

The sector has one continuous floor, no combat groups, pickups, hazards, moving platforms or jumping routes. `walk_only` disables jump abilities here without changing their behavior in other sectors. VANTA is used for this sector even if a different operative is selected for later play; the saved selection itself is not overwritten.

## Rendering and performance

`AwakeningScene` rasterizes static room art once at sector load into a cached world surface. It includes ribbed concrete, broad moss growth, roots, water, broken CRTs, workbenches, spare capsules, cable runs, the generator and the airlock. Dynamic drawing is limited to the player, capsule glass and cracks, glass shards, indicators, dust, monitor status, a full-screen darkness tint and cached radial lights.

The first lighting state uses a deep cool-green tint with a local red emergency light. Generator activation ramps light intensity over 2.7 seconds. Cached radial gradients illuminate ceiling lamps and the generator; one lamp stays dead and another flickers. Contact and cast shadows remain baked into the background, with a small number of light-direction details drawn per frame. The browser build uses fewer dust particles and smaller light textures.

## Controls

- `A / D` or arrows: walk.
- Any key, click, mobile `SKIP` button, or controller action: skip the intro.
- `E` or Enter near the generator: restore power.
- Mobile `USE` button or controller action: activate the generator.
- `ESC`: pause after the intro.

## Build and verification

The native and WebAssembly game entry points keep identical level-one data. Both import the shared `awakening.py` scene module; the web packaging workflow places that module beside `main.py`. The root `index.html` routes the existing mobile action button to `SKIP` or `USE` when Sector 01 needs it.

`tests/test_sector01_map.py` protects the two level definitions, non-combat layout, scene hooks, lighting, localization and mobile action bridge. `tests/smoke_sector01.py` runs the intro, skip, generator, light-up, monitor and airlock flow in both Pygame builds with a temporary save file.
