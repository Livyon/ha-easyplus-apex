# Easyplus Apex (Unofficial) for Home Assistant

![Banner](https://capsule-render.vercel.app/api?type=waving&color=00a1f1&height=200&section=header&text=Easyplus%20Apex&fontSize=70&animation=fadeIn&fontAlignY=35&desc=Unofficial%20Integration%20by%20Core%20Automations&descAlignY=55&descAlign=50)

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge&logo=home-assistant)](https://github.com/hacs/integration)
[![version](https://img.shields.io/badge/version-0.3.0-blue.svg?style=for-the-badge&logo=github)](https://github.com/Livyon/ha-easyplus-apex)
[![maintainer](https://img.shields.io/badge/maintainer-Core%20Automations-green.svg?style=for-the-badge)](https://coreautomations.be)

**Modernize your Easyplus Apex System.** This robust, local-push integration bridges the gap between existing Apex installations and the modern smart home world of Home Assistant.

Developed by **Core Automations**, designed for stability and ease of use.


**Latest Update (December 2026) - v0.3.0 is Live!**

> * **Auto-Reconnect & Diagnostics:** Automatic exponential-backoff reconnect when the TCP connection drops, live `available` state tracking, plus diagnostic **Connection** (`binary_sensor`) and **Sync states** (`button`) entities.
> * **Reconfigure Flow:** Update the controller IP address, port, or password directly from the Home Assistant UI without removing devices or breaking automations.
> * **Cover Persistence & Protection:** Restores cover `current_position` accurately across Home Assistant restarts and enforces a safe stop-pause before reversing direction during position moves.
> * **Dimmer Transitions:** Supports Home Assistant `transition` values mapped directly to Easyplus hardware `SetDimmer` slope.
> * **Safer XML Import:** Validates XML upfront in the UI, fixes Strict Mode when a category is empty, and preserves calibrated covers and manual/wizard shutters on re-import.
>
> *Make sure to hit **Update information** in HACS to grab the latest version!*



## Features

| Feature | Description |
| :--- | :--- |
| **Smart XML Import** | **New!** Import your `config.xml` file. The system automatically creates entities with the **correct names**, maps **shutters**, and strictly separates **lights vs. switches**. |
| **Zero Junk** | When using XML Import, unused relays ("Re +4", "relay 85") are automatically filtered out. Keep your Home Assistant clean. |
| **Auto-Discovery** | Don't have the XML file? No problem. Use the Auto-Discovery mode to find devices as you use them. |
| **Easy Management** | Built-in tools to **Edit Covers** (invert direction/change duration) or run the **Discovery Wizard** without touching code. |
| **Instant Updates** | Uses a local TCP push connection. When you press a button, Home Assistant updates instantly (0ms delay). |
| **Auto-Reconnect & Diagnostics** | Automatically recovers from network interruptions with `GetData` resync and exposes live controller connectivity and manual sync entities. |
| **Hardware Transitions** | Dimmer entities support Home Assistant `transition` times via the controller's native hardware slope. |
| **Zero-Loss Reconfigure** | Update host, port, or password in-place without losing existing entities, history, or automations. |

##  Pushbuttons (event entities)

Every pushbutton / digital input (`>DigitalIn n,ON|OFF`) becomes an **event entity** (named `Apex Input <n>`, e.g. `event.easyplus_apex_input_69`; device class *button*).
Inputs are created the first time they are pressed (they are usually not part of the XML export; `<digin>` names are used when present) and are restored from the entity registry after a restart.

| Event type | When |
| :--- | :--- |
| `press` | Button pressed |
| `release` | Button released |
| `short_press` | Released within 0.8 s |
| `long_press` | Held for 0.8 s (fires while still held) |

Example automation:

```yaml
triggers:
  - trigger: state
    entity_id: event.easyplus_apex_input_69
    attribute: event_type
    to: short_press
```

A generic `easyplus_apex_input` event (`{"input": 69, "state": "on"}`) is also fired on the event bus for every input, handy for catch-all automations or finding out which input a button is.

## Installation

### Option 1: HACS (Recommended)
The easiest way to install and keep updated.

1.  Open **HACS** in Home Assistant.
2.  Go to **Integrations** > Top right menu > **Custom repositories**.
3.  Add this URL: `https://github.com/Livyon/ha-easyplus-apex`
4.  Category: **Integration**.
5.  Click **Download**.
6.  **Restart** Home Assistant.

### Option 2: Manual
1.  Download the `easyplus_apex` folder from this repository.
2.  Copy it to your `custom_components` folder in Home Assistant.
3.  Restart Home Assistant.

---

## Configuration

This integration supports two configuration methods:

1.  **XML Import (Recommended):** Export your config from the Apex software, paste it into Home Assistant, and you are done. All names and types are set automatically.
2.  **Manual / Auto-Discovery:** Detects devices as you use them. Useful if you do not have access to the original configuration file.

**[Read the Full User Manual (MANUAL.md)](MANUAL.md)** for detailed steps on exporting XML and configuring shutters.

---

## Disclaimer & Credits

**Unofficial Integration**
This project is an open-source initiative developed by **Core Automations**. It is not officially affiliated with, maintained, or endorsed by *Apex Systems International* or *Easyplus*.

The names "Easyplus" and "Apex Systems" are trademarks of their respective owners and are used in this project solely for identification and compatibility purposes.

**License**
MIT License.
