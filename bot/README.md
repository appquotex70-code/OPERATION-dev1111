# OPERATION Telegram bot: site-code setup

The bot can look up site coordinates/address and the key records associated with
a site code. Site and key data stay in a local SQLite database; the Excel
workbooks are read during import and are not changed.

## Setup

From the repository root:

```bash
cd bot
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `bot/.env` and set `BOT_TOKEN`, `ADMIN_PASSWORD`, `EMPLOYEE_PASSWORD`, and
`MASTER_ADMIN_PASSWORD`. Keep `.env` private and do not commit it. The
`WHATSAPP_GROUP_ID` setting is filled in after the bridge prints your joined
group IDs.

## Windows one-click start

Install Python 3.11+ and Node.js 20+ if they are not already installed, then
double-click `START.bat` in the repository root. On first run it creates
`bot/.env` from the example and opens it in Notepad, installs Python/Node
dependencies, and imports the two root Excel workbooks when both are present.
It then opens the Telegram bot and WhatsApp bridge in separate log windows.
`STOP.bat` stops only those tracked service windows and their child processes.

Daily service logs are written under the ignored root `logs/` directory. Python
and Node dependencies are reinstalled only when their dependency files change.
Excel data is re-imported only if either workbook changes. The expected workbook
names are `ON AIR SITES DETAILS _250630.xlsx` and `.xlsx`.

## Import the supplied workbooks

Run this from the `bot` directory, with both supplied Excel workbooks at the
repository root:

```bash
python -m app.import_excel --sites "../ON AIR SITES DETAILS _250630.xlsx" --keys "../.xlsx"
```

The importer reads the `Sites` tab for 2G/4G site codes, coordinates, generic
site ID, address, and O&M office. It reads the recognized key-list tabs from
the second workbook and indexes entries by site code. Re-running the importer
updates existing site rows and avoids duplicate key rows.

The SQLite file is created at `bot/data/operation.db` by default. Override its
location with `DATABASE_PATH` in `.env`.

## Run and use

```bash
python -m app.main
```

In Telegram, choose **Admin**, enter the configured admin password, then choose
**Normal Admin**. Use **📍 সাইট** or **🗝 চাবি** and enter a site code. Site
lookup returns the available address, coordinates, Google Maps link, and
office; key lookup returns matching key records and their source sheet.

Master Admin can change the three configured passwords, upload a site/key
workbook, add/deactivate employees, and set the office coordinates. The start
screen reads employee/on-duty/task counts from SQLite. Employee Live and work
screens show data stored in SQLite; live GPS/network fields remain unavailable
until the Android app/backend writes employee updates into those records.

Normal Admin also has **📋 TT** and **🧭 Movement**. TT rows can be assigned to
an active employee with an ETA. Movement shows the current stored location,
destination and ETA; employee details include the profile fields and photo
managed by Master Admin. Personal employee details are visible only to Admin
users.

## TT message parser

`app.tt_parser.parse_tt_message` parses the supplied PGR message format without
connecting to WhatsApp. It ignores messages without `PGR` or a `CTG` site code,
creates one `PG Running` record per distinct site code, and carries the sender,
group, message ID, and received timestamp as metadata. `database.ingest_tt_records`
saves the records and deduplicates each site by WhatsApp chat ID, message ID, and
site code. Existing TT rows are preserved by the schema migration.

`app.tt_parser.format_tt_notification` formats newly inserted TT records as an
Admin notification. The listen-only Baileys bridge and Telegram notification
worker are documented in [whatsapp_bridge/README.md](../whatsapp_bridge/README.md).
An Admin who logs in to this bot from a private chat is registered to receive TT
notifications. The start-screen status counters use the latest employee/TT
records in SQLite; Android location reporting needs a reachable backend.

## Backend-dependent alerts

TT notifications work through the WhatsApp bridge. GPS-off and site-arrival
Telegram alerts are not connected yet: the Android app expects `/api/login` and
`/api/location`, but this repository does not include a running FastAPI backend.
The Android API URL is a placeholder until that backend is implemented and
hosted. Do not treat the dashboard problem counter as live until location data
is being received by a backend.

## Deploy the bot and WhatsApp bridge on Render

See the repository's [Render deployment guide](../RENDER.md). The Blueprint
runs both existing services together with persistent SQLite and WhatsApp
session storage. It does not deploy the missing FastAPI backend.
Run its regression tests from the `bot` directory:

```bash
python -m unittest discover -s tests -v
```
