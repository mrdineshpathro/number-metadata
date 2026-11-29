<p align="center">
  <img src="assets/phone-metadata.svg" alt="phone-metadata logo" width="160" height="160">
</p>

# phone-metadata

Offline phone-number **numbering-plan metadata** checker for Kali Linux and any
Python 3 environment.

`phone-metadata` reads the local [`phonenumbers`](https://pypi.org/project/phonenumbers/)
dataset that is installed with the package. It reports formats, numbering-plan
region, number type, time zones, and (when the local dataset includes it) a
carrier label.

It does **not** identify the person using a number. It does not look up owners,
addresses, accounts, precise location, or live location. A value that matches
the numbering plan is not proof that the number is assigned, reachable, or in
use.

Use it only for numbers you own or are authorized to check.

## Attribution

Plain-text URLs (this tool never opens or contacts them):

- GitHub: https://github.com/mrdineshpathro
- Instagram: https://www.instagram.com/mr_dineshpatro
- Buy me a coffee: https://buymeacoffee.com/mrdineshpatro

On a normal CLI run the same links are printed as a banner on **stderr**.
Pass `--no-banner` to suppress it. In `--json` mode the banner still goes to
stderr so **stdout stays valid JSON**.

## Privacy and limits

- Runtime is offline: no API calls, HTTP requests, website lookups, scraping,
  DNS queries, telemetry, or other network connections.
- The program does not use `curl`, a browser, or any external command to look
  up a number.
- Submitted numbers are not persisted, cached, logged, or written to temporary
  files. Printing the requested result in the terminal is allowed.
- Results are labelled as numbering-plan metadata from local data, not a live
  lookup.
- A valid-format number may be unassigned, disconnected, or spoofed.
- Carrier labels may be missing or outdated, especially after number porting.
- A numbering region or time zone does **not** show a person's current location.

## Requirements

- Python 3.9 or newer (Kali: `python3`)
- The `phonenumbers` package (declared in `requirements.txt`)

Do not install into Kali's system Python. Use a virtual environment.
Normal use does **not** require root or `sudo`. (Installing `python3` /
`python3-venv` with apt is a one-time system step; the application itself
runs inside `.venv` as an unprivileged user.)

## Install (Kali, with network)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip

git clone https://github.com/mrdineshpathro/number-metadata.git
cd number-metadata

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

Confirm:

```bash
phone-metadata --help
python -m phone_metadata --help
```

## Offline install from a local wheelhouse

Prepare the wheelhouse on a machine that **can** reach PyPI. Copy the project
directory and the `wheelhouse/` folder to the offline Kali system. On the
offline machine, pip must **not** fall back to the network: always pass
`--no-index` and `--find-links`.

### 1. Build the wheelhouse (online machine)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
mkdir -p wheelhouse
python -m pip download --dest wheelhouse -r requirements.txt
python -m pip download --dest wheelhouse pip setuptools wheel
# optional, for running tests offline:
python -m pip download --dest wheelhouse pytest
```

Copy `wheelhouse/` together with this repository to the offline host.

### 2. Install on Kali with no network fallback

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index --find-links=./wheelhouse pip setuptools wheel
python -m pip install --no-index --find-links=./wheelhouse -r requirements.txt
python -m pip install --no-index --find-links=./wheelhouse -e .
```

`--no-index` disables PyPI. `--find-links=./wheelhouse` is the only package
source. If a wheel is missing, pip will fail instead of downloading it.
Do **not** omit `--no-index`; there is no network fallback in this procedure.

Record SHA-256 hashes of the wheels on a trusted machine:

```bash
bash scripts/hash-wheelhouse.sh > wheelhouse/SHA256SUMS
```

On the offline host, compare with `sha256sum -c wheelhouse/SHA256SUMS` (or
`shasum -a 256 -c`). A matching hash only confirms the file is unchanged from
**your** recorded list. It does **not** prove authenticity unless those
expected hashes came from a trusted source.

Optional pin of the tested phonenumbers version:

```bash
python -m pip install --no-index --find-links=./wheelhouse -r requirements.txt -c constraints.txt
```

## India (`IN` / `+91`)

India is a first-class numbering-plan region when the installed
`phonenumbers` dataset includes `IN` (calling code `+91`). Confirm with:

```bash
phone-metadata --doctor
phone-metadata --region-info IN
phone-metadata --calling-code-info 91
```

`--doctor` reports whether local metadata lists `IN` and `91`. This project
does **not** claim every Indian number type is supported unless that dataset
and `--region-info IN` show it.

```bash
phone-metadata --region IN --interactive
phone-metadata --region IN --stdin
phone-metadata --language hi --region IN --stdin
```

Use international input starting with `+91`, or national format **only** with
`--region IN`. The region is never guessed. Examples in tests use
libphonenumber *example* numbers from the installed metadata, not real
subscribers.

**Limits (India):** results are numbering-plan metadata, not assignment or
reachability. Mobile number portability means a prefix does **not** identify
the current carrier, telecom circle, state, city, or a person’s location.
This tool does not infer those from an Indian prefix. Carrier labels, when
present, are static local metadata and may be missing or outdated.

Devanagari and other Unicode decimal digits are accepted as input and
normalized for parsing; E.164 and JSON stay ASCII. `--display-digits native`
only changes human text display of national/international forms.

Indian short-code notes (for example emergency categories) come only from
the bundled `phonenumbers` / libphonenumber short-number metadata (Apache-2.0,
revision = the installed package version). Availability still depends on
network and location; a match is not proof a code is reachable.

## Usage

International numbers must begin with `+`. National-format numbers require
`--region`. The tool does **not** guess a region.

```bash
phone-metadata "+1 202 555 0123"
phone-metadata "020 7946 0018" --region GB
phone-metadata "+1 202 555 0123" --format json
phone-metadata --interactive
phone-metadata --batch-stdin --format jsonl
phone-metadata "+1 202 555 0123" --no-banner
```

Examples above use fictional drama numbers (North American `555` and UK `7946`
ranges). They demonstrate formatting only.

### Flags

| Flag | Meaning |
| --- | --- |
| `--region ISO` | Numbering-plan region for national-format or short-code input (for example `GB`). |
| `--short` | Analyze the input as a short code (requires `--region`). Plan-based only; never a reason to call. |
| `--list-regions` | List ISO regions and calling codes from local metadata. |
| `--calling-code-info CODE` | Show regions that use a calling code. Shared codes are flagged. |
| `--region-info REGION` | Region profile: support, calling codes, recognized number-type categories. No ranges or subscriber numbers. |
| `--json` | Write a JSON object to stdout (same as `--format json`). Banner still goes to stderr. |
| `--format text\|json\|jsonl\|csv\|markdown` | Output format. CSV is written only to stdout; no result files are created. |
| `--fields LIST` | Include only named fields, for example `--fields type,region,valid`. |
| `--redact` | Mask subscriber digits in text, JSON, and CSV. |
| `--lang CODE`, `--language CODE` | Bundled interface language for text (`en`, `es`, `hi`). JSON keys stay English. |
| `--display-digits ascii\|native` | Display-only digits in text (`native` = Devanagari). E.164/JSON stay ASCII. |
| `--color auto\|always\|never` | ANSI color. Also respects `NO_COLOR`. |
| `--no-banner` | Do not print the attribution banner. |
| `--strict-e164` | Require `+` and digits only (no spaces or punctuation). Syntax is not assignment. |
| `--check` | Exit 0 only when the number matches numbering-plan validity rules; exit 1 otherwise. |
| `--compare A B` | Whether two inputs normalize to the same E.164 value. Neither number is saved. |
| `--batch` | Read stdin (one number per line). In memory only; no temp files. |
| `--find-duplicates` | With `--batch`, report line numbers of duplicate normalized values. Honors `--redact`. |
| `--max-line-length N` | Batch max line length (default 256). Over-length lines are skipped; processing **continues**. |
| `--max-batch-entries N` | Batch max entries (default 10000). When exceeded, processing **stops**. |
| `--doctor` | Local Python/package/metadata diagnostics. No number, no network, no sensitive paths. |
| `--plain` | Screen-reader-friendly text: no color, decorative symbols, or terminal controls. |
| `--web-links` | Print Google/Bing/DuckDuckGo search URLs locally. Does not contact any site. |
| `--open-web-search` | Open one confirmed search in the default browser. Not offline. |
| `--web-provider` | `google`, `bing`, or `duckduckgo`. |
| `--web-category` | `government` or `spam`. |
| `--query-format` | `entered`, `international`, or `e164` (choose one; variants are not auto-submitted). |
| `--web-site DOMAIN` | Add a `site:DOMAIN` search-link template. Not crawled; result pages not opened. |
| `--confirm-web-search` | Required confirmation that you will share the query with the provider. |
| `--no-config` | Ignore the optional config file. |
| `--help` | Show help, including the attribution links in the epilog. |
| `--version` | Print the package version. |

ANSI color is used only when the stream is a terminal, `TERM` is not `dumb`,
`NO_COLOR` is unset, and `--color` is not `never`.

```bash
phone-metadata --list-regions
phone-metadata --calling-code-info 1
phone-metadata --region-info GB
phone-metadata 911 --region US --short
phone-metadata "+44 20 7946 0018" --fields type,region,valid
phone-metadata "+1 202 555 0123" --format csv --redact
phone-metadata "+1 202 555 0123" --web-links --query-format e164 --web-category spam
phone-metadata "+1 202 555 0123" --open-web-search --web-provider duckduckgo \
  --web-category government --query-format e164 --confirm-web-search
```

A calling code (including shared codes such as `+1`) does **not** identify one
country or the caller's location. Short-code results are numbering-plan
metadata only: not proof that a code is active, reachable, or supported by a
carrier. This tool never suggests calling a short code.

### Selectable fields

`--fields` accepts a comma-separated list. Unknown names are rejected.

| Field | Meaning |
| --- | --- |
| `e164` | E.164 format |
| `international` | International format |
| `national` | National format |
| `country_code` | Country calling code |
| `region` | Numbering-plan region |
| `possible` | Possible under the plan |
| `valid` | Matches known plan rules (not assignment) |
| `type` | Number-type category (`fixed_line`, `mobile`, `toll_free`, `premium_rate`, `shared_cost`, `voip`, `pager`, `personal_number`, …) |
| `time_zones` | Plan time zones |
| `description` | Broad geographic description |
| `carrier` | Carrier label when local metadata has one |
| `provided_as` | `international` or `national` |

Aliases: `number_type` → `type`, `calling_code` → `country_code`.

CSV headers use these English names. `--redact` applies to `e164`,
`international`, and `national` in every format.

### Optional public search links (not a search API)

Default analysis stays **offline**. `--web-links` only formats ordinary public
search URLs (Google, Bing, DuckDuckGo). It does not contact any host, scrape
pages, or use undocumented endpoints.

`--open-web-search` is **not offline**. After a query preview you must confirm
(`--confirm-web-search` or type `YES`). The default browser then sends that
one query to the provider, which may log the number, your IP address, and
browser data. This program does not fetch, parse, summarize, or store results.
Browser history or provider records may still retain the query.

`--redact` can hide digits in this tool's output, but it **cannot** hide a
number from a search provider if that number is in the query. Attribution
URLs are never added to queries. Crowdsourced spam hits are unverified user
claims, not proof of fraud or identity. Findings you read in a browser are
external and unverified: they do not confirm owner, assignment, reachability,
carrier, or location.

This tool does not offer reverse-person lookup, owner identification, home
addresses, social-account discovery, leaked-data searches, or location
tracking. Web search is disabled for `--batch`. You choose a single
`--query-format`; variants are not submitted together.

Automatic collection of search results would require a search API or page
scraping, which this project does not use.

### Optional config and environment

The tool never creates a config file and never stores phone numbers. Allowed
keys: `region`, `format`, `color`, `banner`, `lang`, `redact`.

Default path: `~/.config/phone-metadata/config.toml`
(`$XDG_CONFIG_HOME/phone-metadata/config.toml` when `XDG_CONFIG_HOME` is set).

```toml
# Never put phone numbers in this file.
region = "GB"
format = "text"
color = "auto"
banner = true
lang = "en"
redact = false
```

Disable with `--no-config` or `PHONE_METADATA_NO_CONFIG=1`. Custom path:
`PHONE_METADATA_CONFIG=/path/to/config.toml`.

Environment: `PHONE_METADATA_REGION`, `PHONE_METADATA_FORMAT`,
`PHONE_METADATA_COLOR`, `PHONE_METADATA_BANNER`, `PHONE_METADATA_LANG`,
`PHONE_METADATA_REDACT`.

A configured default region is an explicit preference, not a guessed region.

### Translations

Human-readable text can use bundled files in `src/phone_metadata/locale/`
(`en`, `es`, `hi`). Pass `--lang hi`, `--language hi`, or
`PHONE_METADATA_LANG=hi`. Translations are never downloaded. JSON field names
and machine-readable values stay in English.

### Man page and Debian package

```bash
# Read from the source tree
man ./man/phone-metadata.1

# Install the man page (optional)
sudo make man-install PREFIX=/usr/local

# Build a .deb from local project files (requires dpkg-deb; no network)
# Run with the project venv available so phonenumbers can be bundled from it.
make deb
sudo dpkg -i dist/phone-metadata_1.2.0_all.deb
```

The `.deb` install path uses `/usr/lib/phone-metadata` and a wrapper in
`/usr/bin/phone-metadata`. The Python application still has no runtime network
code. Offline Python install remains:

```bash
python -m pip install --no-index --find-links=./wheelhouse -r requirements.txt
python -m pip install --no-index --find-links=./wheelhouse -e .
```

## What is reported

Only fields available in local metadata are shown:

- Normalized E.164, international, and national formats
- Country calling code and numbering-plan region
- Whether the number is possible, and whether it matches known numbering-plan
  validity rules
- Number type (for example `mobile` or `fixed line`)
- Time zones and a broad geographic description from local metadata
- A carrier label **only when** the local package metadata provides one

`possible` and `valid` describe the numbering plan, not assignment or reachability.

## Python API

```python
from phone_metadata import analyze_number, compare_numbers

data = analyze_number("+1 202 555 0123")
# dict with schema_version, formats, numbering_plan, ...
same = compare_numbers("+1 202 555 0123", "+12025550123")
# same.same_normalized -> True
```

`analyze_number` performs no network I/O and does not write numbers to disk.

JSON results include `schema_version` (currently `4`). Field names and types
are stable within that version. New keys may be added; renamed keys require a
new schema version. `possible` vs `valid` are explained in `possible_note` and
`valid_note`. `provenance` records the installed `phonenumbers` version.
Extensions are in `extension`, not in E.164.

`--format jsonl` writes one compact JSON object per line (batch: one object per
input line; per-line `ok: false` for errors). Exit `0` after reporting all
lines unless `--check` (then `1` if any line is not plan-valid) or a batch
limit (`4`). `--format markdown` writes a simple table. Completions:
`completions/phone-metadata.bash` and `completions/phone-metadata.zsh`.

`--check` exit codes: `0` valid for the numbering plan (not assignment);
`1` invalid numbering-plan input or unparsable number; `2` missing region;
`3` unsupported region/calling code; `4` usage, batch-limit, or unexpected
errors. In `--batch --check` mode every line is reported; the process exit
status is `1` if any line is not plan-valid, or `4` if a batch entry limit
stopped processing.

Unicode decimal digits (category Nd) are converted to ASCII 0–9 and flagged
as `unicode_digits_normalized`. Invisible/bidi/control characters are
**rejected** (the value is not silently rewritten).

## JSON output

Stdout is a single JSON object. The attribution banner is never mixed into
stdout.

Successful object (fields):

| Field | Meaning |
| --- | --- |
| `schema_version` | Integer JSON schema (currently `3`) |
| `ok` | `true` when the number was parsed |
| `source` | Always `local-numbering-plan-metadata` |
| `live_lookup` | Always `false` |
| `identifies_person` | Always `false` |
| `intended_use` | Authorization reminder |
| `input.provided_as` | `international` or `national` |
| `input.region_option` | Normalized `--region`, or `null` |
| `formats.e164` | E.164 |
| `formats.international` | International formatting |
| `formats.national` | National formatting |
| `numbering_plan.country_code` | Calling code as an integer |
| `numbering_plan.region` | ISO region from the numbering plan, or `null` |
| `numbering_plan.possible` | `is_possible_number` |
| `numbering_plan.valid` | `is_valid_number` (plan rules, not assignment) |
| `numbering_plan.number_type` | Snake-case type name |
| `geography.description` | Broad description, or `null` |
| `geography.time_zones` | List of tz names from local metadata |
| `carrier.label` | Carrier string, or `null` if the dataset has none |
| `carrier.available` | `true` only when a label is present |
| `caveats` | List of limitation strings |

Error object (`ok` is `false`; process exit status is nonzero):

```json
{
  "ok": false,
  "source": "local-numbering-plan-metadata",
  "live_lookup": false,
  "identifies_person": false,
  "error": {
    "code": "missing_region",
    "message": "National-format numbers require --region (for example, --region GB). Regions are not guessed."
  }
}
```

Error codes: `invalid_number`, `missing_region`, `unsupported_region`, `usage`,
`unexpected`.

In `--json` mode, errors are written as JSON on stdout (still without the
banner). In text mode, errors go to stderr.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Number parsed. `possible` / `valid` are result fields, not the exit status. |
| `1` | Input could not be parsed as a phone number. |
| `2` | National-format input without `--region`. |
| `3` | Unsupported or ambiguous `--region` (for example `UK` instead of `GB`). |
| `4` | Usage error or unexpected failure. |

## Tests

```bash
source .venv/bin/activate
python -m pip install pytest
python -m pytest
```

Offline:

```bash
python -m pip install --no-index --find-links=./wheelhouse pytest
python -m pytest
```

Coverage includes international input, invalid input, national input with and
without `--region`, JSON shape, banner isolation from JSON stdout, region
catalog, calling-code info, short codes, CSV, `--fields`, `--redact`, config,
and bundled translations.

## License

MIT. See [LICENSE](LICENSE).
