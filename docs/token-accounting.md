# Token Accounting and Cache Analysis

Date checked: 25 Dec 2026. Provider fields and prices change. Recheck
official provider documentation before billing decisions. RebillGraph does
not ship a provider pricing database.

## Three different numbers

1. Estimated segment tokens: ceil(chars / 4) per paragraph segment. Useful
   for repeat evidence. Not a provider tokenizer and not a bill.
2. Reported usage: counters returned by a provider or recorded by a
   harness. These are the only transcript fields that can support billing
   bucket analysis, and only with the right provider semantics.
3. User supplied counts: provider dashboard totals, a token counting API
   result, or a trusted local tokenizer command. Kept separate from
   estimates.

OpenAI help material checked on 25 Dec 2026 states that one token is
approximately four characters in English, that plain text counting can miss
message structure, tools, schemas, images and files, and that input, cached
input, output and reasoning tokens can have different prices. Reasoning
tokens count toward output usage for OpenAI style reporting.
Source: https://help.openai.com/en/articles/4936856-understanding-and-counting-tokens

## Provider semantics that must not be merged blindly

### Anthropic style split fields

Usage can report input_tokens beside cache_creation_input_tokens and
cache_read_input_tokens. In that shape, input_tokens is the uncached part
after the last cache breakpoint, so total input is uncached input plus
cache creation plus cache read. Treating input_tokens as total input
understates input. Adding cache fields to a total that already includes
them overstates input. RebillGraph detects the split field names and
normalises per event.

### OpenAI style subset fields

Chat Completions reports prompt_tokens with cached_tokens inside
prompt_tokens_details. Responses reports input_tokens with cached_tokens
inside input_tokens_details. Cached tokens are a subset of input, not an
addition. Newer cache write counters, where reported, are also handled as
part of input for bucket separation. OpenAI prompt caching material checked
on 25 Dec 2026 describes exact prefix matching, a 1024 token threshold for
the models covered by that guide, and cached_tokens in usage details.
Source: https://developers.openai.com/cookbook/examples/prompt_caching_201

### Gemini style metadata

Gemini usage metadata can report promptTokenCount beside
cachedContentTokenCount, candidatesTokenCount and thoughtsTokenCount.
Cached content is treated as a subset of prompt tokens. Thoughts are
reported beside candidate output, so billed output visibility needs
candidates plus thoughts where both are present. Field availability varies
by API and model, so missing fields stay null.

## Billing buckets in profile JSON

The billing object reports:

* uncached_input_tokens
* cache_read_tokens
* cache_write_tokens
* total_input_tokens
* output_tokens
* reasoning_tokens
* total_tokens_reported
* cache read, cache write and uncached shares of input
* input semantics detected per event
* warnings for partial coverage, missing cache counters and reasoning
  visibility

Null means not reported, not zero. A transcript with no cache counters
cannot support a cache savings claim.

## Pricing rules

A price config must include price_per_million_tokens, currency, source and
date. Optional tier rates are cache_read_price_per_million_tokens,
cache_write_price_per_million_tokens and output_price_per_million_tokens.
Reported usage cost is calculated only when every non zero bucket has a
rate. If a rate is missing, status is incomplete and no total is invented.
Estimated cost from segment estimates is labelled separately and is not a
bill.

## Dated pricing packs

A pricing pack is a JSON file the user names, holding one rate set per
model. It is inspectable plain text, never a hidden database, and rates
are never fetched live. Shape:

    {
      "name": "my-pack",
      "schema_version": 1,
      "description": "Rates I checked for my own use.",
      "rates": [
        {
          "model": "model-id-from-your-provider",
          "price_per_million_tokens": 0,
          "cache_read_price_per_million_tokens": 0,
          "output_price_per_million_tokens": 0,
          "currency": "USD",
          "source": "Provider price page or invoice reference",
          "date": "2026-12-25"
        }
      ]
    }

Every rate must carry its own price, currency, source and ISO date. A
pack rate with no source or no date is rejected, as are duplicate model
names and unknown fields, so a misspelled field cannot drop provenance
silently. The zero rates above are placeholders, not a price claim. The
shipped example is examples/pricing-pack.example.json, also zero
placeholder rates for synthetic models. Print the pack schema with
rebill schema pricing-pack and inspect a pack before use with
rebill pricing-pack pack.json.

Use a pack in a profile with pricing-pack and pricing-model options:

    rebill profile transcript.jsonl json pricing-pack=pack.json pricing-model=model-id

A pack with one rate needs no model option. A pack with several rates
requires one, so the wrong model rate is never applied by default.

Rates older than 90 days carry a stale warning in JSON and human output,
with the rate date, age and as of date shown. A stale rate is still
applied, because the user named the pack, but it is never presented as a
current price. Change the check with pricing-as-of=YYYY-MM-DD and
pricing-stale-after-days=N. A pack or override date after the as of date
is rejected as a likely typo.

To override a pack rate without editing the pack, pass a price override
file with price-override. An override must change at least one rate and
must carry its own source and date. Rates the override does not touch
keep the pack source and date in the rate_provenance output, so an old
tier rate is never relabelled with a newer override date, and it still
carries its own stale warning. Changing currency in an override requires
overriding every tier rate as well, so currencies are never mixed inside
one cost total. Editing the pack file itself is the other override path:
it is plain JSON the user owns.

Pricing output records origin (user_config, pricing_pack or
pricing_pack_with_override), pack name, model, as of date, age of the
oldest rate, stale flag, warnings, overridden fields and the source and
date of every rate. Estimated cost and reported usage cost stay separate,
neither is a bill, and estimated rebilled cost is not a savings claim:
repeated context may be intentional. Pricing applies to a single
transcript profile. Multi session mode refuses pricing options rather
than spreading one rate across sessions.

## Cache analysis guidance

* Stable prefix first, volatile content last, because cache matching is
  prefix based.
* Compaction and mid history edits can break prefix reuse. Compare cache
  read share before and after a harness change, not only rebilled share.
* A high rebilled share with a high cache read share may cost less than the
  token count suggests. A high rebilled share with no cache counters is
  unknown cost, not proven waste.
* Run rebill doctor before acting. It warns when usage coverage is partial
  or cache counters are absent.

## Known accounting limits

* Cumulative usage snapshots can double count if a harness records totals
  repeatedly without a stream identifier. Codex style token_count records
  prefer last_token_usage over total_token_usage, and identical usage for
  the same stream identifier is deduped.
* Segment estimates cannot allocate reported usage across categories
  exactly. Category shares remain estimate based.
* Images, audio, files, tool schemas and message framing can add provider
  tokens that transcript text does not show.
* Subscription quota is not API billing. A list price estimate does not
  prove plan cost.
