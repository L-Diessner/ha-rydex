# Rydex for Home Assistant

A Home Assistant custom integration for Rydex, a self-hosted vehicle logbook. It exposes your Rydex vehicles in Home Assistant, one device per vehicle, with its odometer, costs, reminders and photo.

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
- Each device has these entities:
  - **Odometer reading** in km
  - **Running cost this year**, **Cost per km this year**, **Fuel consumption** and **Total cost of ownership**; unknown where Rydex has no figure
  - **Overdue reminders** and **Reminders due soon** (counts), and **Next reminder** with its due date, odometer and what is left as attributes
  - the vehicle's **photo** as an image entity; unavailable without a photo
- One more device per connected Rydex user has the **Due list** sensor: the number of open reminders across all vehicles. Snoozed reminders are not counted.

The data is refreshed every 15 minutes.
