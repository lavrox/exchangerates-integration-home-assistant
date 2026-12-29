# exchangerates.dev for Home Assistant

Currency exchange rates as Home Assistant sensors, from [exchangerates.dev](https://exchangerates.dev).
Pick a base currency and the currencies you care about (say USD to EUR, GBP and JPY), and each one becomes a
sensor you can show on a dashboard, graph, or use in automations.

It is a custom integration, installed with [HACS](https://hacs.xyz). It needs a free exchangerates.dev API key.

## What you get

- One sensor for each currency you pick. Its value is how much of that currency one unit of the base currency buys,
  and its unit is the currency code (for example `EUR`).
- Each sensor also carries attributes: `base_currency`, `rate_type`, `as_of` (when exchangerates.dev took its snapshot),
  `rate_date` (for a daily rate that comes from an earlier day than the snapshot, the day it really comes from) and, for live
  rates, `freshness` (`current` or `delayed`).
- **Daily rates** for every active currency code, or **live rates**, which are updated every second and run
  5 seconds behind the market. Live rates cover fewer currencies (110+ currency codes); a currency without a live
  rate shows as unavailable.
- History is recorded by Home Assistant itself (the sensors have the `measurement` state class), so you can chart
  a rate over time with the standard history and statistics cards.

Rates are indicative mid-market rates, not quotes for trading or settlement.

## Install

You need Home Assistant 2026.10 or newer.

1. In HACS, open the three-dot menu, choose **Custom repositories**, add
   `https://github.com/lavrox/exchangerates-integration-home-assistant` with the category **Integration**,
   then download **exchangerates.dev**.
2. Restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration**, search for **exchangerates.dev**, and follow the steps.

To install by hand instead, copy the folder `custom_components/exchangerates_dev` into the `custom_components`
folder of your Home Assistant configuration and restart.

## Set up

1. **API key.** Get a free key at [exchangerates.dev](https://exchangerates.dev/signup) (no card needed) and paste it
   in. The key is sent in a request header and stored in Home Assistant's config entry.
2. **Currencies.** Choose the base currency, the currencies to show, the kind of rate (daily or live) and how often
   to refresh.

To change the currencies, the kind of rate or the refresh time later, open the integration and choose
**Configure**. A currency you remove there has its sensor deleted.
You can set up one entry for each base currency.

## How many requests this uses

Every refresh is one request, however many currencies you show. Every successful call counts as one request against
your key's allowance, and errors never count. At the default of one refresh an hour, one entry uses 24 requests a
day. The shortest refresh time is 5 minutes. On top of that, setting up, entering a new key, opening **Configure**
and restarting Home Assistant each make one or two requests. See the [pricing page](https://exchangerates.dev/pricing) for each
plan's daily allowance.

If the key stops working, Home Assistant shows a **Re-authenticate** button on the integration so you can enter a new one.
If exchangerates.dev cannot be reached, the sensors show as unavailable and recover on their own.

## Limits worth knowing

- One request per refresh fetches all rates for the base currency; there is no per-currency polling.
- Daily rates change once a day. Refreshing a daily-rate entry more than a few times a day does not give new numbers.
- Some currency codes are aliases of another currency and carry the same rate.
- Home Assistant's own history shows only what the sensor recorded since you set it up; for older rates, use the
  [exchangerates.dev historical rates](https://exchangerates.dev/docs/currency/historical/).

## Development

```
pip install pytest-homeassistant-custom-component ruff
pip install habluetooth -c "$(python -c 'import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')"
ruff check . && ruff format --check .
pytest -q
```

The tests mock the API, so they make no network calls and need no key. `tests/test_live.py` and
`tools/live_check.py` run the same code against the real API and make a few requests; they run only when the
environment variable `XR_API_KEY` is set. Use `--tb=line` with the live test so that no traceback prints the key.

## Links

- [exchangerates.dev](https://exchangerates.dev)
- [API documentation](https://exchangerates.dev/docs/)
- [Report a problem](https://github.com/lavrox/exchangerates-integration-home-assistant/issues)

MIT licence.
