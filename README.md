# Steronix for Home Assistant

Open the gates of a Steronix gate controller from Home Assistant and see
its inputs live. The integration talks to the Steronix cloud with an
integration token, made in the Steronix portal for one device.

## What you get

One Home Assistant device per Steronix device, with:

- **a button per relay** the token may open. It is named like the relay in
  the portal, or "Relay 1" / "Relay 2" when the relay has no name there. It
  is unavailable while the device is offline.
- **Connectivity**: whether the device is online.
- **In 1** and **In 2**: the inputs as gate sensors (open / closed). They
  are named like the inputs in the portal, or "In 1" / "In 2" when an input
  has no name there. They appear once the device has reported them.

A name you give an entity in Home Assistant is kept. An entity you did not
rename follows later name changes in the portal.

Changes arrive live: Home Assistant keeps a request open and the server
answers as soon as something changes, so an input change shows in about a
second. If that fails, the integration polls every 10 seconds (5–60 s in the
options) and tries live updates again.

Each press is recorded in the location's log in the portal as
`HA: <your Home Assistant login>`, under the token's name. A press from an
automation shows as `HA: automation`.

## Install

From the Marketplace built into Home Assistant 2026.11 and newer:

[![Open in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gate-control-dev&repository=ha&category=integration)

1. Open **Settings → Marketplace**, search for **Steronix** and open it (or
   use the button above).
2. Press **Install**, then restart Home Assistant.

There is no need to add this repository by its GitHub link.

Home Assistant 2026.10: install it the same way from
[HACS](https://hacs.xyz), where Steronix is in the default list.

By hand: copy `custom_components/steronix` into the `custom_components`
folder of your Home Assistant configuration and restart.

Home Assistant 2026.10 or newer.

## Set up

1. In the Steronix portal, open **Controls → Integrations → Create token**.
   Pick the device and its relays, name the token (for example "HA home")
   and choose an expiry. Copy the token: it is shown once.
2. In Home Assistant, open **Settings → Devices & services → Add
   integration → Steronix** and paste the token.

   [![Add the Steronix integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=steronix)

One token is for one device. For a second device, create a second token and
add the integration again. The same device cannot be added twice.

## Options

**Settings → Devices & services → Steronix → Configure**:

| Option | Default | What it does |
|---|---|---|
| Relay N: gate type | Swing gate | The button's icon: swing gate, sliding gate or barrier |
| In N: gate type | Swing gate | The sensor's open and closed icons |
| In N: a closed contact means | Gate closed | Turn it to "Gate open" if your sensor closes when the gate opens |
| Polling interval when live updates fail | 10 s | 5 to 60 seconds |

The device reports an input as active when its contact is closed.

## When something goes wrong

| Message | Meaning |
|---|---|
| The device is offline | Nothing was sent; the device is not connected to the cloud |
| The device refused | The relay's schedule or manual lock in the portal holds it |
| The device did not answer in time | The open was sent; whether the gate opened is unknown. Look before pressing again |
| Too many opens | One open per relay every 2 s and 60 opens an hour per token |
| The token no longer works | It expired or was revoked, or the device changed owner. Home Assistant asks for a new token; create one for the same device in the portal |

The integration never repeats an open on its own.

## Remove

**Settings → Devices & services → Steronix → ⋮ → Delete**. Then revoke the
token in the portal, **Controls → Integrations → Revoke**, so it can no longer
be used.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The integration uses [python-steronix](https://github.com/gate-control-dev/python-steronix),
the client of the Steronix integrations API.

## Licence

Apache-2.0
