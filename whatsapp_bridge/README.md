# OPERATION WhatsApp listen-only bridge

The bridge uses Baileys to listen to one configured WhatsApp group and passes
new text messages to the existing Python TT parser and SQLite database. It
never sends messages to WhatsApp. It only creates Telegram notifications for
new, non-duplicate TT records.

## Requirements

- Node.js 20 or newer
- The Telegram bot's Python environment and `bot/.env` configured as described
  in [the bot setup](../bot/README.md)
- A separate WhatsApp number whose owner can scan the QR code

## Install and find the group ID

1. Start the Telegram bot from the repository root in one terminal:

   ```bash
   cd bot
   source .venv/bin/activate
   python -m app.main
   ```

2. Log in to the Telegram bot as Admin from a **private chat** at least once.
   That chat is saved as an authorized TT notification recipient.
3. In a second terminal, install and start the bridge:

   ```bash
   cd whatsapp_bridge
   npm install
   npm start
   ```

4. On the first run, scan the terminal QR using the separate phone:
   **WhatsApp → Linked devices → Link a device**. The session is stored locally
   in `whatsapp_bridge/.session/`; do not share or commit that folder.
5. After login, the terminal prints joined group names and IDs. Find
   `GPI-BL Ops CHATTOGRAM` and copy its ID, which ends in `@g.us`.
6. Stop the bridge with `Ctrl+C`. In `bot/.env`, set:

   ```dotenv
   WHATSAPP_GROUP_ID=the-copied-group-id@g.us
   ```

7. Start `npm start` again. The bridge should confirm the selected group. It
   filters incoming WhatsApp messages by exact group ID; direct chats and all
   other groups are ignored. If the ID is blank, it only prints the group list
   and processes no messages.

## What happens to a matching message

The bridge passes the message text, WhatsApp message/group/sender IDs, display
name, group name, and received timestamp to `python -m app.tt_worker`. The
Python worker invokes `app.tt_parser`, inserts one `PG Running` TT per distinct
CTG site code, and uses the existing `(chat ID, message ID, site code)`
deduplication key. New records trigger a Telegram notification to private-chat
Admins who have logged in. Non-PGR messages, messages without site codes, and
duplicate records do not trigger notifications.

The listener is receive-only: it does not call any WhatsApp send API. A closed
connection is retried with a delay that grows to 30 seconds. A logged-out
session stops instead of retrying endlessly; inspect the terminal and scan a
new QR only if WhatsApp requires relinking.
