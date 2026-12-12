# Techem Energy Monitor for Home Assistant

A Home Assistant integration for monitoring heat and water consumption measured by Techem.

This integration provides access to your Techem consumption data, with updates approximately every hour (depending on Techem meter reporting).

<img width="1912" height="1207" alt="image" src="https://github.com/user-attachments/assets/01dc4e7a-66ff-4312-b51b-66d7f6f1d6b2" />


## Features

- ✅ **Easy Setup**: Sign in through the Home Assistant UI. Your home is found automatically, no YAML or browser developer tools required
- ✅ **Every Meter Type**: Sensors for each consumption type your home has, such as heat cost allocators, heat energy and water
- ✅ **Rooms and Meters**: Consumption per room and per meter, and indoor temperature and humidity where the meters measure them
- ✅ **Energy Dashboard**: Daily history imported as statistics, back to the first day Techem has data for
- ✅ **Multi-Country**: Supports Denmark (.dk) and Norway (.no)
- ✅ **Automatic Updates**: Data refreshes every hour
- ✅ **Comparison Data**: Consumption compared to previous periods, last year and the property average, as calculated by Techem

## Sensors

For each consumption type your home has (shown here for heat cost allocators, named **Heat**), the integration creates:

### Totals
- **Heat this year**: Consumption from January 1 to yesterday
- **Heat last 7 days**: Consumption in the last 7 complete days
- **Heat daily average last 7 days**: Average consumption per day
- **Heat last 30 days**: Consumption in the last 30 complete days

### Comparisons (%)
- **Heat compared to last year**: This year vs. the same period last year
- **Heat compared to previous 7 days**
- **Heat last 30 days compared to previous period**, **to last year** and **to property average**

### Rooms and Meters
Each room is its own device, holding the room's sensor and the sensors of its meters, so you can assign it to a Home Assistant area. New room devices are placed in the area named like their Techem room, which is created if it doesn't exist.

Rooms and meters that Techem starts reporting are added on the next hourly update. When a room is gone, its device can be deleted from its device page, and devices left without sensors are removed when Home Assistant starts.

- **_Room_ Heat last 30 days**: One sensor per room
- **_Room_ Heat meter _number_ last 30 days**: One sensor per meter in the room
- **_Room_ Temperature yesterday** and **_Room_ Humidity yesterday**: The room's average indoor temperature and relative humidity yesterday, for rooms whose meters measure them

Values use the unit Techem reports. Heat cost allocators report units (`enh`), not kWh. Comparisons show `unknown` when Techem has no data for the comparison period.

## Energy Dashboard and History

Techem reports each day's readings a day later. Besides the sensors, the integration imports every complete day as a long-term statistic named **Techem _quantity_**, such as **Techem Heat**, with the consumption placed on the day it happened. On first setup it fills in the history back to the first day Techem has data for, and after that it adds new days as they arrive.

- **Energy dashboard**: for heat energy (kWh), water and gas, pick the **Techem** statistic under **Settings → Dashboards → Energy**. The year-to-date sensors can be picked as well, but they record consumption a day late.
- **Heat cost allocators**: their units (`enh`) can't be used in the Energy dashboard. Show the **Techem Heat** statistic in a **Statistics graph** card with a daily period instead.

The import needs the recorder, which is on by default.

## Installation

### HACS (Recommended)

1. Open **HACS** in Home Assistant
2. Go to **Integrations**
3. Click the **⋮** menu (three dots) and select **Custom repositories**
4. Add this repository:
   - **Repository**: `https://github.com/aleksanderbl29/ha-techem`
   - **Category**: Integration
5. Click **Download**
6. **Restart Home Assistant**
7. Go to **Settings → Devices & Services**
8. Click **+ Add Integration**
9. Search for "**Techem**"
10. Enter your credentials (see Configuration below)

### Manual Installation

1. Download `techem.zip` from the [latest release](https://github.com/aleksanderbl29/ha-techem/releases/latest)
2. Unzip it into `config/custom_components/techem/`
3. Restart Home Assistant
4. Go to **Settings → Devices & Services**
5. Click **+ Add Integration**
6. Search for "**Techem**"

## Configuration

When adding the integration, you'll need:

### 1. Country
Select your country:
- **Denmark** (uses techemadmin.dk)
- **Norway** (uses techemadmin.no)

### 2. Email and Password
The email and password you use for the Techem resident app or [app.techem.dk](https://app.techem.dk/).

### 3. Remember password
On by default. Home Assistant then stores your password and can sign in again by itself if its session ends.

Turn it off to store only a session token. The token is renewed every hour, but if Techem ends the session (for example when Home Assistant has been offline for 30 days), Home Assistant asks you to sign in again.

If your account has access to several homes, you're asked to choose one. Add the integration again to monitor another home.

### Upgrading from 1.x
Techem replaced the API that version 1.x used, so 1.x no longer receives data. Version 2.0 migrates your existing setup automatically: it signs in with your stored credentials, finds your home and keeps your existing heat sensors and their history. The object ID is no longer needed. If your account has several homes, Home Assistant asks you to sign in again and choose one.

## Usage Examples

### Simple Dashboard Card

```yaml
type: entities
title: Techem Heat
entities:
  - entity: sensor.techem_heat_this_year
  - entity: sensor.techem_heat_compared_to_last_year
  - entity: sensor.techem_heat_daily_average_last_7_days
```

### History Graph

```yaml
type: history-graph
title: Heat Usage
entities:
  - entity: sensor.techem_heat_last_7_days
  - entity: sensor.techem_heat_last_30_days
hours_to_show: 168
```

### Automation Example

```yaml
automation:
  - alias: "High Heat Usage Alert"
    trigger:
      - platform: numeric_state
        entity_id: sensor.techem_heat_daily_average_last_7_days
        above: 50
    action:
      - service: notify.mobile_app
        data:
          message: "Heat usage is high: {{ states('sensor.techem_heat_daily_average_last_7_days') }} units/day"
```

## Troubleshooting

### "Invalid email or password" Error
- Double-check your email and password
- Verify you can log in at [app.techem.dk](https://app.techem.dk/)
- Make sure you selected the correct country

### Sensors Show "Unknown"
- Comparisons are unknown when Techem has no data for the comparison period, for example last year in a new home
- Manually update: **Settings → Devices & Services → Techem → ⋮ → Reload**
- Check Home Assistant logs for errors

### Asked to Sign In Again
Techem ended the session. Enter your password to continue. Turn on **Remember password** to let Home Assistant sign in by itself next time.

### Enable Debug Logging

Add this to your `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.techem: debug
```

Then restart Home Assistant and check the logs.

## Development

Run the tests with:

```sh
pip install -r requirements_test.txt
pytest
```

With Nix, `nix develop` (or `direnv allow`, which loads the flake through
`.envrc`) opens a shell with Python 3.14 and uv. Inside it:

```sh
uv venv && uv pip install -r requirements_test.txt
uv run pytest
```

## Credits

Original Python script by [@andreas-bertelsen](https://github.com/andreas-bertelsen/ha-techem)

Converted to HACS integration with UI configuration by [@simon-bd](https://github.com/simon-bd)

## License

This project is provided as-is without any warranty. Use at your own risk.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Support

If you find this integration helpful, consider:
- ⭐ Starring this repository
- 🐛 Reporting issues
- 💡 Suggesting new features

---
 
**Note**: This is an unofficial integration and is not affiliated with or endorsed by Techem.
