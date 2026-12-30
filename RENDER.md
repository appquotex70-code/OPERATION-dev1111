# Deploy OPERATION on Render

The Render Blueprint runs the Telegram bot and the listen-only WhatsApp bridge
inside one background worker. They share a persistent disk for the SQLite
database and WhatsApp login session. The persistent disk requires a paid Render
worker; the Blueprint uses the `starter` plan and a 1 GB disk.

## Deploy

1. Commit and push this repository to GitHub. Keep `bot/.env`, Excel files,
   WhatsApp session files, and database files out of Git.
2. In Render, choose **New → Blueprint**, connect this GitHub repository, and
   select the branch containing `render.yaml`.
3. Enter `BOT_TOKEN`, `ADMIN_PASSWORD`, `EMPLOYEE_PASSWORD`, and
   `MASTER_ADMIN_PASSWORD` when prompted. Use strong, unique passwords.
4. Review the paid worker and persistent disk in the Blueprint summary, then
   choose **Apply**.
5. Open the worker's logs. When WhatsApp asks for a QR scan, link the dedicated
   WhatsApp number from **Linked devices** on that phone. The session is stored
   under `/var/data/whatsapp-session` and survives restarts and deploys.
6. The bridge prints the joined group names and IDs in its logs. Copy the ID
   for `GPI-BL Ops CHATTOGRAM`, open the worker's **Environment** settings, set
   `WHATSAPP_GROUP_ID`, and save to redeploy. Until then, the listener only
   lists groups and does not ingest their messages.
7. Open a private chat with the Telegram bot and sign in as Admin once. This
   registers that chat as the recipient for new-TT notifications. Use the bot's
   Master Admin menu to upload the site/key workbooks; the workbooks themselves
   are deliberately excluded from the Docker image and Git.

The Docker build does not require the workbooks. To enable automatic site and
key imports and TT Tracker downloads on Render, securely place the original
workbooks on the persistent disk at `/var/data/ON AIR SITES DETAILS _250630.xlsx`,
`/var/data/.xlsx`, and `/var/data/TT Traker .xlsx`. The Blueprint configures
`SITE_WORKBOOK_PATH`, `KEY_WORKBOOK_PATH`, and `TT_TRACKER_TEMPLATE_PATH` to
those paths. Do not commit the workbooks; the tracker download needs the
original template to preserve its format.

The worker receives code updates from the connected branch. Render's logs
collect the bot and bridge output; restart or reconnect events can be checked
there. The bridge remains receive-only and does not send WhatsApp messages.

## Important scope

This Blueprint deploys the existing Telegram bot and WhatsApp listener. The
Android app is built separately by the GitHub Actions workflow at
`.github/workflows/android.yml`; Render does not host an APK.

The repository does not currently contain the FastAPI backend required by the
Android app's `/api/login` and `/api/location` calls. Therefore employee login,
location uploads, and backend-driven GPS/site-arrival alerts will not work by
deploying this Blueprint alone. A real HTTPS API backend must be implemented
and deployed before configuring `OPERATION_API_BASE_URL` for the APK.

## Password changes

Render injects secrets as environment variables. For durable password changes,
update the corresponding secret in the Render worker's **Environment** settings
and redeploy. Password changes made through the bot's local `.env` editor are
not a substitute for updating Render's managed environment variables.
