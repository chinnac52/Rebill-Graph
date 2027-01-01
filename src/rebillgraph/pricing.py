"""Dated pricing packs and user supplied price configs.

Pricing is never fetched and never hidden. Cost output comes from one
of two places the user can inspect:

* a single user supplied price config, or
* a dated pricing pack file the user names, holding one rate set per
  model. Every rate in a pack must carry its own source and date, so a
  pack with no date or no source is rejected, not guessed at.

A pack rate can be overridden field by field. An override that changes
a rate must carry its own source and date, and rates the override does
not touch keep the pack source and date in the reported provenance, so
an old tier rate is never relabelled with a newer override date.

Rates older than the stale threshold, 90 days by default, produce a
stale warning in the report. A stale rate is still applied, because
the user named the pack, but it is never presented as a current price.
Estimated cost is kept separate from reported usage cost, and neither
is a bill. Repeated context is evidence to inspect, not automatic
waste, so an estimated rebilled cost is not a savings claim.
"""

import math
from datetime import date

PRICING_PACK_SCHEMA_VERSION = 1
DEFAULT_STALE_AFTER_DAYS = 90

RATE_KEYS = ("price_per_million_tokens",
             "cache_read_price_per_million_tokens",
             "cache_write_price_per_million_tokens",
             "output_price_per_million_tokens")
TIER_KEYS = RATE_KEYS[1:]

_PACK_KEYS = ("name", "schema_version", "description", "rates")
_RATE_ENTRY_KEYS = ("model", "currency", "source", "date") + RATE_KEYS
_OVERRIDE_KEYS = ("currency", "source", "date") + RATE_KEYS


def _valid_price(value, key):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(key + " must be a number")
    price = float(value)
    if not math.isfinite(price) or price < 0:
        raise ValueError(key + " must be finite and not negative")
    return price


def validate_price_config(config):
    """Validate one user supplied price config and return a clean copy.

    Price, currency, source and date are all required. Cache read,
    cache write and output tier rates are optional, but a reported
    usage cost total is only calculated when every non zero bucket
    has a rate. Unknown keys are dropped, matching earlier behaviour.
    """
    if not isinstance(config, dict):
        raise ValueError("price config must be a JSON object")
    for key in ("price_per_million_tokens", "currency", "source", "date"):
        if key not in config or config[key] in ("", None):
            raise ValueError("price config requires " + key)
    for key in ("currency", "source", "date"):
        if not isinstance(config[key], str) or not config[key].strip():
            raise ValueError(
                "price config " + key + " must be a non empty string")
    out = {"price_per_million_tokens": _valid_price(
               config["price_per_million_tokens"],
               "price_per_million_tokens"),
           "currency": config["currency"].strip(),
           "source": config["source"].strip(),
           "date": config["date"].strip()}
    for key in TIER_KEYS:
        if config.get(key) is not None:
            out[key] = _valid_price(config[key], key)
    return out


def _parse_iso_date(value, label):
    """Return a date for a strict YYYY-MM-DD string, else raise."""
    if (not isinstance(value, str) or len(value) != 10
            or value[4] != "-" or value[7] != "-"):
        raise ValueError(label + " must be a date in YYYY-MM-DD form")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(
            label + " must be a real calendar date in YYYY-MM-DD form"
        ) from None


def _try_parse_iso_date(value):
    try:
        return _parse_iso_date(value, "date")
    except ValueError:
        return None


def _validate_as_of(as_of):
    if as_of is None:
        return date.today()
    if isinstance(as_of, date):
        return as_of
    return _parse_iso_date(as_of, "pricing as of date")


def _validate_stale_after_days(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(
            "pricing stale threshold must be a non negative whole "
            "number of days")
    return value


def validate_pricing_pack(pack):
    """Validate a dated pricing pack and return a normalised copy.

    A pack is a JSON object with a name, schema_version 1 and a non
    empty rates list. Each rate names one model and must carry price,
    currency, source and an ISO date of its own. A rate with no source
    or no date is rejected. Unknown keys are rejected so a misspelled
    field cannot silently drop a rate or its provenance.
    """
    if not isinstance(pack, dict):
        raise ValueError("pricing pack must be a JSON object")
    unknown = sorted(set(pack) - set(_PACK_KEYS))
    if unknown:
        raise ValueError(
            "pricing pack has unknown fields: " + ", ".join(unknown))
    name = pack.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("pricing pack requires a non empty name")
    version = pack.get("schema_version")
    if isinstance(version, bool) or version != PRICING_PACK_SCHEMA_VERSION:
        raise ValueError(
            "pricing pack schema_version must be %d"
            % PRICING_PACK_SCHEMA_VERSION)
    description = pack.get("description")
    if description is not None and not isinstance(description, str):
        raise ValueError("pricing pack description must be a string")
    rates = pack.get("rates")
    if not isinstance(rates, list) or not rates:
        raise ValueError("pricing pack requires a non empty rates list")
    clean_rates = []
    seen_models = set()
    for position, entry in enumerate(rates, start=1):
        label = "pricing pack rate %d" % position
        if not isinstance(entry, dict):
            raise ValueError(label + " must be a JSON object")
        unknown = sorted(set(entry) - set(_RATE_ENTRY_KEYS))
        if unknown:
            raise ValueError(
                label + " has unknown fields: " + ", ".join(unknown))
        model = entry.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError(label + " requires a non empty model name")
        model = model.strip()
        if model in seen_models:
            raise ValueError(
                "pricing pack has more than one rate for model " + model)
        seen_models.add(model)
        for key in ("source", "date"):
            if key not in entry or entry[key] in ("", None):
                raise ValueError(
                    label + " for model " + model + " requires " + key
                    + ": every pack rate needs its own source and date")
        try:
            clean = validate_price_config(entry)
        except ValueError as exc:
            raise ValueError(
                label + " for model " + model + ": " + str(exc)) from None
        _parse_iso_date(clean["date"],
                        label + " date for model " + model)
        clean_rates.append(dict({"model": model}, **clean))
    out = {"name": name.strip(),
           "schema_version": PRICING_PACK_SCHEMA_VERSION,
           "rates": clean_rates}
    if description is not None:
        out["description"] = description.strip()
    return out


def pricing_pack_models(pack):
    """Return the model names in a pricing pack, in pack order."""
    return [rate["model"] for rate in validate_pricing_pack(pack)["rates"]]


def _rate_warnings(provenance, as_of, stale_after_days):
    """Return (age_days, stale, warnings) for rate provenance.

    Provenance maps each rate field to its own source, date and
    origin. Age is the age of the oldest rate. A rate dated after the
    as of date is reported with a warning and no age, rather than a
    negative age.
    """
    warnings = []
    ages = []
    stale = False
    by_date = {}
    for field, prov in provenance.items():
        by_date.setdefault(prov["date"], []).append(field)
    for rate_date_text in sorted(by_date):
        fields = ", ".join(sorted(by_date[rate_date_text]))
        rate_date = _try_parse_iso_date(rate_date_text)
        if rate_date is None:
            warnings.append(
                "Pricing date %s for %s is not in YYYY-MM-DD form, so "
                "staleness cannot be checked. Verify the source before "
                "relying on this cost." % (rate_date_text, fields))
            continue
        age = (as_of - rate_date).days
        if age < 0:
            warnings.append(
                "Pricing date %s for %s is after the as of date %s. "
                "Check the date before relying on this cost."
                % (rate_date_text, fields, as_of.isoformat()))
            continue
        ages.append(age)
        if age > stale_after_days:
            stale = True
            warnings.append(
                "Stale pricing: %s dated %s is %d days old as of %s, "
                "past the %d day stale threshold. Prices may have "
                "changed since that date. Verify the source before "
                "relying on this cost."
                % (fields, rate_date_text, age, as_of.isoformat(),
                   stale_after_days))
    return (max(ages) if ages else None), stale, warnings


def _select_rate(pack, model):
    rates = pack["rates"]
    if model is None:
        if len(rates) == 1:
            return rates[0]
        raise ValueError(
            "pricing pack %s has rates for more than one model (%s). "
            "Name one with the pricing model option."
            % (pack["name"], ", ".join(r["model"] for r in rates)))
    if not isinstance(model, str) or not model.strip():
        raise ValueError("pricing model must be a non empty string")
    for rate in rates:
        if rate["model"] == model.strip():
            return rate
    raise ValueError(
        "pricing pack %s has no rate for model %s. Models in pack: %s"
        % (pack["name"], model.strip(),
           ", ".join(r["model"] for r in rates)))


def _apply_override(rate, override):
    """Merge a field by field override into a pack rate.

    Returns (merged fields, provenance, overridden field names). The
    override must change at least one rate and must carry its own
    source and ISO date. Rates it does not touch keep pack provenance.
    """
    if not isinstance(override, dict) or not override:
        raise ValueError("price override must be a non empty JSON object")
    unknown = sorted(set(override) - set(_OVERRIDE_KEYS))
    if unknown:
        raise ValueError(
            "price override has unknown fields: " + ", ".join(unknown))
    changed_rates = [key for key in RATE_KEYS if override.get(key) is not None]
    if not changed_rates:
        raise ValueError(
            "price override must change at least one rate. To refresh "
            "provenance only, edit the pack rate source and date after "
            "checking the source.")
    for key in ("source", "date"):
        value = override.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "price override requires its own " + key
                + ": an overridden rate needs its own source and date")
    _parse_iso_date(override["date"].strip(), "price override date")
    currency = override.get("currency", rate["currency"])
    if not isinstance(currency, str) or not currency.strip():
        raise ValueError("price override currency must be a non empty string")
    currency = currency.strip()
    if currency != rate["currency"]:
        inherited_tiers = [key for key in TIER_KEYS
                           if key in rate and key not in changed_rates]
        if inherited_tiers:
            raise ValueError(
                "price override changes currency to %s but leaves pack "
                "tier rates (%s) in %s. Override every tier rate as "
                "well, or keep the pack currency."
                % (currency, ", ".join(inherited_tiers), rate["currency"]))
    merged = {key: rate[key] for key in RATE_KEYS if key in rate}
    provenance = {
        key: {"source": rate["source"], "date": rate["date"],
              "origin": "pricing_pack"}
        for key in merged}
    for key in changed_rates:
        merged[key] = _valid_price(override[key], key)
        provenance[key] = {"source": override["source"].strip(),
                           "date": override["date"].strip(),
                           "origin": "price_override"}
    overridden = sorted(changed_rates)
    if currency != rate["currency"]:
        overridden.append("currency")
    return merged, currency, provenance, overridden


def resolve_pricing(price_config=None, pricing_pack=None, pricing_model=None,
                    price_override=None, as_of=None,
                    stale_after_days=DEFAULT_STALE_AFTER_DAYS):
    """Resolve pricing inputs into one price config with provenance.

    Exactly one route may be used: a user price_config on its own, or
    a pricing_pack with an optional model selection and an optional
    field by field price_override. Returns None when no pricing input
    is given. The result holds the rate fields the profile cost maths
    needs, plus origin, pack name, model, as of date, age of the
    oldest rate, a stale flag, warnings, overridden fields and the
    source and date of every rate. Pack and override dates after the
    as of date are rejected, because a future dated rate is a typo,
    not evidence.
    """
    stale_after_days = _validate_stale_after_days(stale_after_days)
    as_of_date = _validate_as_of(as_of)
    if price_config is not None and pricing_pack is not None:
        raise ValueError(
            "give either a price config or a pricing pack, not both. "
            "To change pack rates, use a price override.")
    if price_config is not None and price_override is not None:
        raise ValueError(
            "price override needs a pricing pack. With a price config, "
            "edit the config itself.")
    if pricing_pack is None and price_override is not None:
        raise ValueError(
            "price override needs a pricing pack. Without a pack, use "
            "a price config.")
    if pricing_pack is None and pricing_model is not None:
        raise ValueError("pricing model needs a pricing pack")
    if price_config is None and pricing_pack is None:
        return None

    if price_config is not None:
        clean = validate_price_config(price_config)
        provenance = {
            key: {"source": clean["source"], "date": clean["date"],
                  "origin": "user_config"}
            for key in RATE_KEYS if key in clean}
        origin = "user_config"
        pack_name = None
        model_name = None
        overridden = []
        rates = {key: clean[key] for key in RATE_KEYS if key in clean}
        currency = clean["currency"]
    else:
        pack = validate_pricing_pack(pricing_pack)
        rate = _select_rate(pack, pricing_model)
        pack_name = pack["name"]
        model_name = rate["model"]
        if price_override is not None:
            rates, currency, provenance, overridden = _apply_override(
                rate, price_override)
            origin = "pricing_pack_with_override"
        else:
            rates = {key: rate[key] for key in RATE_KEYS if key in rate}
            currency = rate["currency"]
            provenance = {
                key: {"source": rate["source"], "date": rate["date"],
                      "origin": "pricing_pack"}
                for key in rates}
            overridden = []
            origin = "pricing_pack"
        for prov in provenance.values():
            if _parse_iso_date(prov["date"], "pricing date") > as_of_date:
                raise ValueError(
                    "pricing date %s is after the as of date %s. Check "
                    "the pack or override date."
                    % (prov["date"], as_of_date.isoformat()))

    age_days, stale, warnings = _rate_warnings(
        provenance, as_of_date, stale_after_days)
    if rates and all(value == 0 for value in rates.values()):
        warnings.append(
            "All pricing rates are zero, so estimated cost is zero. "
            "Check this is intended and not a placeholder pack or "
            "config that still needs real rates.")
    input_provenance = provenance["price_per_million_tokens"]
    resolved = dict(rates)
    resolved.update({
        "currency": currency,
        "source": input_provenance["source"],
        "date": input_provenance["date"],
        "origin": origin,
        "pack_name": pack_name,
        "model": model_name,
        "as_of": as_of_date.isoformat(),
        "age_days": age_days,
        "stale": stale,
        "stale_after_days": stale_after_days,
        "warnings": warnings,
        "overridden_fields": overridden,
        "rate_provenance": provenance,
    })
    return resolved


def inspect_pricing_pack(pack, as_of=None,
                         stale_after_days=DEFAULT_STALE_AFTER_DAYS):
    """Return an inspectable summary of a pricing pack.

    Each rate is shown with its source, date, age as of the given
    date and stale flag, so a pack can be checked before it is used
    for a profile. No transcript is read and no price is fetched.
    """
    stale_after_days = _validate_stale_after_days(stale_after_days)
    as_of_date = _validate_as_of(as_of)
    clean = validate_pricing_pack(pack)
    rates = []
    for rate in clean["rates"]:
        provenance = {
            key: {"source": rate["source"], "date": rate["date"],
                  "origin": "pricing_pack"}
            for key in RATE_KEYS if key in rate}
        age_days, stale, warnings = _rate_warnings(
            provenance, as_of_date, stale_after_days)
        entry = dict(rate)
        entry.update({"age_days": age_days, "stale": stale,
                      "warnings": warnings})
        rates.append(entry)
    return {
        "name": clean["name"],
        "schema_version": clean["schema_version"],
        "description": clean.get("description"),
        "as_of": as_of_date.isoformat(),
        "stale_after_days": stale_after_days,
        "rates": rates,
        "label": ("dated pricing pack supplied by the user. Rates are "
                  "shown with the source and date recorded in the "
                  "pack. They are not fetched live and a stale rate "
                  "is not a current price."),
    }
