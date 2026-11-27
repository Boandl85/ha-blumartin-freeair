# bluMartin freeAir for Home Assistant

Home Assistant integration for **bluMartin freeAir 100** decentralised ventilation units —
via the freeair-connect.de cloud **or fully local**, without the cloud.

> Based on [mampfes/ha_freeair_connect](https://github.com/mampfes/ha_freeair_connect)
> by Steffen Zimmermann (MIT). All the hard work of decoding the freeAir protocol is his.
> This fork modernises the integration and focuses on local operation.
> *Deutsche Kurzanleitung weiter unten.*

## What's different from `freeair_connect`

- **Unavailable instead of stale:** if the cloud or the unit stops answering, the entities
  become *unavailable* instead of silently showing old values.
- **Local mode that notices outages:** in local mode the unit pushes its data to Home
  Assistant; if nothing arrives for 15 minutes the unit is marked unavailable.
- **Checks your credentials** when you add a unit, and asks again if the cloud rejects
  the password later.
- **Readable entity names** in English and German, enum sensors for operation mode and
  automatic control, a *Refresh now* button, diagnostics download.
- **Ready for Home Assistant 2026.12+** (string `hw_version`, new ppm unit).
- Coordinator-based, tested (`pytest`), validated with hassfest.

It uses its own domain (`blumartin_freeair`), so it can run side by side with
`freeair_connect` while you switch over.

## Installation

1. In Home Assistant open **Settings → Marketplace**, menu **⋮ → Custom repositories**,
   add `https://github.com/Boandl85/ha-blumartin-freeair` as *Integration*.
2. Install **bluMartin freeAir** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → bluMartin freeAir**, enter serial
   number and password of the unit. Add each unit separately.

## Cloud or local

**Cloud (default):** Home Assistant polls freeair-connect.de every 5 minutes. Works out of
the box.

**Local:** the unit sends its data directly to Home Assistant.

1. Enable *Local mode* when adding the unit, or later via **Configure**.
2. With the **FreeAir USB app**, set the unit's server address to the IP address of your
   Home Assistant.

Notes:
- Home Assistant then listens on **port 80**, which must be free on the host. Only change
  the port when a reverse proxy forwards port 80 to it — the unit always sends to port 80.
- Comfort level and operation mode set in Home Assistant are handed to the unit when it
  next asks for them (shown as *assumed* until then).
- Error texts are still looked up at freeair-connect.de when the unit reports an error.

## Entities

| Entity | Notes |
|---|---|
| Temperatures | outdoor, supply, extract, exhaust, calculated supply exit |
| Humidity | outdoor, extract |
| CO2, air pressure | |
| Air flow, fan stage | fan speeds (rpm) as diagnostics |
| Heat recovery, energy savings | calculated like the freeAir web frontend |
| Operation mode / automatic control | enum sensors |
| Comfort level (1–5), operation mode | can be changed |
| Filter full (supply / extract), error, defrosting, summer cooling, … | binary sensors |
| Filter wear 0–4, filter / operating hours, Wi-Fi signal, last update, error code | diagnostics |

## Switching over from `freeair_connect`

1. Install this integration and add your units (cloud mode is fine).
2. Check the new entities, then point dashboards and automations at them
   (or remove the old integration and rename the new entity IDs to the old ones).
3. Remove *FreeAir Connect*.

## Deutsch – Kurzfassung

Integration für **bluMartin freeAir 100** – über die Cloud oder **komplett lokal**.

- **Installation:** Marketplace → ⋮ → *Benutzerdefinierte Repositories* →
  `https://github.com/Boandl85/ha-blumartin-freeair` (Integration), installieren,
  neu starten, dann *bluMartin freeAir* hinzufügen (Seriennummer + Passwort, pro Gerät).
- **Lokal:** *Lokaler Modus* einschalten und mit der **FreeAir-USB-App** die
  Server-Adresse des Geräts auf die IP von Home Assistant stellen. Port 80 muss frei sein.
- Fällt Cloud oder Gerät aus, werden die Entitäten *nicht verfügbar* statt alte Werte
  anzuzeigen.

## Credits & license

MIT. Protocol decoding by [mampfes](https://github.com/mampfes/ha_freeair_connect),
originally derived from the freeair-connect.de frontend and the FHEM module
`60_freeairconnect.pm`. RSSI fix for local payloads after an idea from the upstream
pull request #30.
