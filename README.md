# Rydex for Home Assistant

A Home Assistant custom integration for [Rydex](https://github.com/L-Diessner/ha-rydex). It exposes your Rydex vehicles in Home Assistant, one device per vehicle, with an odometer reading sensor.

## Installation

1. In HACS, open the menu and choose **Custom repositories**.
2. Add `https://github.com/L-Diessner/ha-rydex` with category **Integration**.
3. Search for **Rydex** in HACS and install it.
4. Restart Home Assistant.

## Setup

1. Go to **Settings > Devices & services > Add integration** and search for **Rydex**.
2. Enter the URL of your Rydex server.
3. Enter a personal API token. Create one in Rydex under **API tokens**.

If the token is revoked later, Home Assistant asks you to re-authenticate the integration with a new token.

## Entities

- Each Rydex vehicle becomes a device named after the vehicle.
- Each device has an **Odometer reading** sensor in km.

The data is refreshed every 15 minutes.
