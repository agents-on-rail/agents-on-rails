# Deploying the support bot to Cloud Run (Chapter 17)

These steps take you from a fresh Ubuntu window to Wendlow Home's support bot answering on
Cloud Run, and back to nothing left running. Do them in order. Every step says where you
are, what to type, and what you should see. Allow about an hour, most of it waiting.

**It costs money.** The bot calls Gemini on Agent Platform, and the database bills every
hour it exists, even when nobody uses it. Do all the steps, including **step 14 (clean up)**,
on the same day. Before you start, you need:

- **A Google Cloud project with billing**, and nothing else in it. Make one as in
  Appendix B, Section B.5, or with step 3 below.
- **A budget with alerts** on its billing account (Appendix B, Section B.7). Alerts don't stop
  spending, so clean up anyway.
- **The companion code**, set up as in Chapter 2, in `~/agents-on-rails`.

Your Gemini API key isn't used here. The deployed bot calls Gemini through Agent Platform,
with its own identity, so your key stays in `~/agents-on-rails/.env` on your computer.

To develop on your laptop without a key, use a separate `wendlow-dev` service account, as in
Appendix B, Section B.6. Don't develop as `wendlow-support`, the account step 6 creates:
production's identity should be used only by production.

## 1. Install the gcloud CLI (once per computer)

*Where:* Ubuntu window, any folder. First check whether it's already there:

```bash
gcloud --version
```

If it prints `Google Cloud SDK` and a version number, go to step 2. If it says
`gcloud: command not found`, install it from Google's package repository [1]:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates gnupg curl
curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | sudo gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg
echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" | sudo tee /etc/apt/sources.list.d/google-cloud-sdk.list
sudo apt-get update && sudo apt-get install -y google-cloud-cli
```

`sudo` asks for your Ubuntu password. *You should see* `gcloud --version` print a version
now.

## 2. Open the chapter folder and set the variables

*Where:* Ubuntu window. Every command from here on runs in this folder, in this window:

```bash
cd ~/agents-on-rails/chapters/ch17
source ~/agents-on-rails/.venv/bin/activate
```

Your prompt now starts with `(.venv)`. Set the names used by every later step. Replace
`your-project-id` with your project's ID (not its name: the ID is lowercase, with hyphens,
and the console shows it under the name):

```bash
export PROJECT_ID=your-project-id
export WENDLOW_REGION=europe-west2
export GOOGLE_CLOUD_PROJECT="$PROJECT_ID"
export GOOGLE_CLOUD_LOCATION=eu
export SA_EMAIL="wendlow-support@${PROJECT_ID}.iam.gserviceaccount.com"
export SQL_INSTANCE=wendlow-sessions
export BUCKET="${PROJECT_ID}-wendlow-artifacts"
```

Two locations, on purpose:

- **`WENDLOW_REGION`** is where the bot, its database and its bucket live: London.
- **`GOOGLE_CLOUD_LOCATION`** is where the bot calls Gemini: `eu`, Agent Platform's EU
  multi-region. Neither of the bot's models, Gemini 3.8 Flash and Gemini 3.5 Flash-Lite, is
  offered in `europe-west2` itself, only in `global`, `us` and `eu` [2][3]. With `eu`, every
  model call is still processed in the EU.

These variables last only as long as this window. If you close it, see
[Coming back in a new window](#coming-back-in-a-new-window).

## 3. Sign in, and choose the project

*Where:* the same window and folder. **If you've never used gcloud on this computer**, run:

```bash
gcloud init --no-launch-browser
```

It asks a few questions. Answer them like this:

1. **Sign in?** Type `Y`. It prints a long link. Copy it into your browser on Windows, sign
   in with the Google account that owns the project, and click **Allow**. The page shows a
   code. Copy it, paste it into the Ubuntu window, and press Enter.
2. **Pick cloud project to use.** Type the number next to your project ID, and press Enter.
3. **Default Compute Region and Zone?** If it asks, type `n`. Nothing here needs one.

**If you've used gcloud before**, check which account is signed in:

```bash
gcloud auth list
```

The active account has a `*` next to it. If it isn't the one that owns the project, run
`gcloud auth login --no-launch-browser`, and sign in as in question 1 above. Then, either way,
make sure gcloud uses your project:

```bash
gcloud config set project "$PROJECT_ID"
```

*You should see* `Updated property [core/project].`

**If you haven't made a project yet**, make one now, then run the `gcloud config set project`
command above. The ID must be 6 to 30 characters, lowercase letters, digits and hyphens,
start with a letter, and be unused by anyone else in the world:

```bash
gcloud projects create "$PROJECT_ID" --name="Agents on Rails"
gcloud billing accounts list
gcloud billing projects link "$PROJECT_ID" --billing-account=BILLING_ACCOUNT_ID
```

Put the `ACCOUNT_ID` that `gcloud billing accounts list` prints in place of
`BILLING_ACCOUNT_ID`. Then set the budget (Appendix B, Section B.7) before you go on.

## 4. Check the project, the account and billing

*Where:* the same window and folder. Three checks, each with the answer you should see:

```bash
gcloud config get-value project
```

prints your project ID.

```bash
gcloud auth list --filter=status:ACTIVE --format="value(account)"
```

prints your Google account.

```bash
gcloud billing projects describe "$PROJECT_ID" --format="value(billingEnabled)"
```

prints `True`. If it asks to enable `cloudbilling.googleapis.com`, type `y`. If it prints
`False`, the project has no billing account: link one (step 3), because the next step fails
without it.

## 5. Enable the APIs

*Where:* the same window and folder. One command enables everything the deployment uses:

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  compute.googleapis.com \
  iam.googleapis.com \
  aiplatform.googleapis.com \
  sqladmin.googleapis.com \
  sql-component.googleapis.com \
  secretmanager.googleapis.com \
  storage.googleapis.com \
  telemetry.googleapis.com \
  cloudtrace.googleapis.com \
  logging.googleapis.com \
  monitoring.googleapis.com \
  cloudresourcemanager.googleapis.com
```

What each one is for:

| API | Why the deployment needs it |
| --- | --- |
| `run`, `cloudbuild`, `artifactregistry` | Cloud Run, and building and storing the bot's container image [4] |
| `compute`, `iam` | The account Cloud Build builds with (step 7), and the bot's own account (step 6) |
| `aiplatform` | Gemini on Agent Platform |
| `sqladmin`, `sql-component`, `storage` | The session database, connecting Cloud Run to it, and the artifacts bucket (steps 8 and 9) [5] |
| `secretmanager` | Holding the database password (step 8) [9] |
| `telemetry`, `cloudtrace`, `logging`, `monitoring` | Traces, metrics and logs from `--otel_to_cloud` [6] |
| `cloudresourcemanager` | Looking up the project's number, so the bot's traces and logs are linked. Without it, each start logs `403 Cloud Resource Manager API has not been used` |

It takes a minute or two. *You should see* `Operation "operations/..." finished successfully.`
To list what's enabled:

```bash
gcloud services list --enabled --format="value(config.name)"
```

## 6. Create the bot's service account

*Where:* the same window and folder. The bot runs as `wendlow-support`, an account with only
the roles it needs, not the project's default account:

```bash
gcloud iam service-accounts create wendlow-support --display-name="Wendlow support bot"
```

*You should see* `Created service account [wendlow-support].` Then give it its three
project roles:

```bash
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$SA_EMAIL" --role=roles/aiplatform.user --condition=None --format=none
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$SA_EMAIL" --role=roles/cloudsql.client --condition=None --format=none
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$SA_EMAIL" --role=roles/telemetry.writer --condition=None --format=none
```

They let it call Gemini, connect to Cloud SQL [5], and write traces, metrics and logs [6].
Each one prints `Updated IAM policy for project [...]`. If one says the service account
doesn't exist, wait a minute, because a new account takes a moment to appear everywhere,
and run that line again. Its other two roles, on one secret and one bucket only,
come in steps 8 and 9.

## 7. Let Cloud Build build the image

*Where:* the same window and folder. `adk deploy cloud_run` builds the container with Cloud
Build, which builds as the project's Compute Engine default service account. That account
needs the Cloud Run Builder role [4]:

```bash
export PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format="value(projectNumber)")
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" --role=roles/run.builder --condition=None --format=none
```

*You should see* `Updated IAM policy for project [...]`. If it says the account doesn't exist,
wait a minute, because enabling `compute.googleapis.com` in step 5 creates it, and run the
second line again. ADK's own guide names an older role, `roles/cloudbuild.builds.builder`
[7]; Cloud Run's documentation now asks for `roles/run.builder` [4].

## 8. Create the session database

*Where:* the same window and folder. Sessions live in PostgreSQL on Cloud SQL, on its
smallest machine. `--edition=enterprise` matters: without it, PostgreSQL 16 defaults to the
Enterprise Plus edition, which has no small machines and costs far more [8].

```bash
gcloud sql instances create "$SQL_INSTANCE" --database-version=POSTGRES_16 --edition=enterprise --tier=db-f1-micro --region="$WENDLOW_REGION"
```

This takes 5 to 10 minutes. *You should see* a table ending with your instance's name and
`RUNNABLE`. From now on, the database costs money every hour, until step 14. Then create the
database, a password, and the user the bot signs in as:

```bash
gcloud sql databases create wendlow --instance="$SQL_INSTANCE"
test -f ~/.wendlow-db-password || (umask 077; openssl rand -hex 16 > ~/.wendlow-db-password)
gcloud sql users create wendlow --instance="$SQL_INSTANCE" --password="$(cat ~/.wendlow-db-password)"
export WENDLOW_SQL_CONNECTION=$(gcloud sql instances describe "$SQL_INSTANCE" --format="value(connectionName)")
echo "$WENDLOW_SQL_CONNECTION"
```

The password is random, and kept in `~/.wendlow-db-password`, readable only by you. It's
never typed on screen or stored in the repository. The last line prints the instance's
**connection name**, `your-project-id:europe-west2:wendlow-sessions`, which Cloud Run uses to
reach the database [5].

Now put the password in Secret Manager, and let the bot's account read that one secret [9]:

```bash
tr -d '\n' < ~/.wendlow-db-password | gcloud secrets create wendlow-db-password --data-file=- --replication-policy=user-managed --locations="$WENDLOW_REGION"
gcloud secrets add-iam-policy-binding wendlow-db-password --member="serviceAccount:$SA_EMAIL" --role=roles/secretmanager.secretAccessor --format=none
```

*You should see* `Created version [1] of the secret [wendlow-db-password].` and then
`Updated IAM policy for secret [wendlow-db-password].`

## 9. Create the artifacts bucket

*Where:* the same window and folder. Uploaded photos and tickets live in a Cloud Storage
bucket, in the same region, closed to the public, with the bot's account allowed to read and
write its objects and nothing more:

```bash
gcloud storage buckets create "gs://$BUCKET" --location="$WENDLOW_REGION" --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$SA_EMAIL" --role=roles/storage.objectUser --format=none
```

*You should see* `Creating gs://...` and then `Updated IAM policy for bucket [...]`. If the
bucket name is taken, change `BUCKET` in step 2 and run both lines again.

## 10. Set the two service addresses

*Where:* the same window and folder. The script passes these to `adk deploy`:

```bash
export WENDLOW_SESSION_URI="postgresql+asyncpg://wendlow@/wendlow?host=/cloudsql/$WENDLOW_SQL_CONNECTION"
export WENDLOW_ARTIFACT_URI="gs://$BUCKET"
```

- **`postgresql+asyncpg://`**, not `postgresql://`. ADK's session store is asynchronous, and
  `+asyncpg` names the asynchronous driver that `wendlow_support/requirements.txt` installs.
  A plain `postgresql://` address names a synchronous driver, and the bot stops with
  `Database related module not found`.
- **`@/wendlow?host=/cloudsql/...`** means database `wendlow`, reached through the Unix socket
  that Cloud Run opens for the instance [5].

There's no password in the address, on purpose. `adk deploy` writes the address into the
container image, where anyone who can read the image could read it. Instead, the script gives
the service the secret from step 8 as `PGPASSWORD`, the variable the database driver looks in
when an address has no password. Cloud Run fetches it when the service starts [9]. The script
stops if it finds a password in the address. At work, IAM database authentication goes one
step further, with no password at all.

**Memory is optional.** Without a third address, the deployed bot keeps its long-term memory
(Chapter 8) in the container, and loses it whenever Cloud Run starts a new one. To keep it, set
`WENDLOW_MEMORY_URI` to a Memory Bank address before you deploy:
`agentengine://projects/PROJECT/locations/LOCATION/reasoningEngines/ID`. Creating the Memory
Bank isn't covered here, and it's billed separately.

## 11. Deploy

*Where:* the same window, in `~/agents-on-rails/chapters/ch17`, with `(.venv)` at the start
of the prompt. The script stops with a message naming any variable that's missing:

```bash
sh deploy/cloud_run.sh
```

It copies the bot and the `services` and `wendlow_platform` packages, builds the image with Cloud Build, and starts
it on Cloud Run. This takes 5 to 10 minutes. If gcloud asks to create an Artifact Registry
repository named `cloud-run-source-deploy`, type `Y`: that's where the image is stored [4]. If
it asks to enable an API, such as `sql-component.googleapis.com`, type `y`, and it carries on.
*You should see* it finish with a line like:

```
Service URL: https://wendlow-support-...europe-west2.run.app
```

## 12. Talk to the deployed bot

*Where:* the same window and folder. The service only accepts callers with permission, so
every request carries an identity token from your own sign-in [7]. First, ask which apps it
serves:

```bash
export SERVICE_URL=$(gcloud run services describe wendlow-support --region="$WENDLOW_REGION" --format="value(status.url)")
curl -H "Authorization: Bearer $(gcloud auth print-identity-token)" "$SERVICE_URL/list-apps"; echo
```

*You should see* `["wendlow_support"]`. If you open the service's address in your browser
instead, you get **Error: Forbidden**. That's the permission check working: a browser sends
no identity token, so the service turns it away, as it would turn away anyone on the
internet.

`list-apps` proves the service is up, but not yet that it can reach its database and Gemini,
so send it a message as Olivia, about her cracked blender jug. The first line creates a
session in Cloud SQL, and the second sends the message:

```bash
SESSION_ID=$(curl -s -X POST -H "Authorization: Bearer $(gcloud auth print-identity-token)" -H "Content-Type: application/json" -d '{}' "$SERVICE_URL/apps/wendlow_support/users/olivia/sessions" | python3 -c "import json, sys; print(json.load(sys.stdin)['id'])")
curl -s -X POST -H "Authorization: Bearer $(gcloud auth print-identity-token)" -H "Content-Type: application/json" -d "{\"appName\": \"wendlow_support\", \"userId\": \"olivia\", \"sessionId\": \"$SESSION_ID\", \"newMessage\": {\"role\": \"user\", \"parts\": [{\"text\": \"My Harlow blender from order WH-10417 arrived with a cracked jug.\"}]}}" "$SERVICE_URL/run" | python3 -c "import json, sys; print([p['text'] for e in json.load(sys.stdin) for p in (e.get('content') or {}).get('parts', []) if p.get('text') and not p.get('thought')][-1])"
```

*You should see* the bot ask Olivia for a photo of the cracked jug, because the refund agent
looked up her order and needs evidence before it refunds anything (Chapter 9). The service
returns every event of the turn: the classifier's label, tool calls, approvals, the model's
thoughts and the reply. The `python3` part prints only the last reply, the way `client.py`
filters them (Chapter 13).

A general question goes to a different specialist. "Where is my order WH-10417?" goes to the
general agent, which has no order tools, so it offers to pass Olivia to the support team.
That's the bot's design, not a fault.

## 12a. See what the bot did

*Where:* your browser, signed in to the Google Cloud console with your project selected. The
bot sends traces, metrics and logs to Google Cloud (`--otel_to_cloud`, Chapter 17, Section
17.4). They take a minute or two to arrive after a message.

- **Traces.** Open **Trace explorer**
  (`https://console.cloud.google.com/traces/explorer`). Each message is one trace. Click
  the latest one: its spans are `invoke_workflow`, then `invoke_agent` for the classifier and
  the refund agent, `generate_content` for each model call, and `execute_tool` for
  `lookup_order`, with how long each took. Customers' words aren't in them, because the
  script sets `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`.
- **Metrics.** Open **Metrics explorer**
  (`https://console.cloud.google.com/monitoring/metrics-explorer`), click **Select a
  metric**, and type `gen_ai.invoke_agent`. Choose `gen_ai.invoke_agent.tool_calls`, for
  example, to see how many tool calls each agent makes. The names start with
  `prometheus.googleapis.com/`, because Google Cloud stores OpenTelemetry metrics in that
  format.
- **Logs.** Open **Logs explorer** (`https://console.cloud.google.com/logs/query`), and run
  the query `resource.type="cloud_run_revision" resource.labels.service_name="wendlow-support"`.
  Or read the latest lines in the Ubuntu window, as in step 13.

## 13. If something goes wrong

*Where:* the same window and folder. Read the service's most recent log lines:

```bash
gcloud run services logs read wendlow-support --region="$WENDLOW_REGION" --limit=50
```

| What you see | What to do |
| --- | --- |
| `set WENDLOW_...` when you run the script | That variable isn't set in this window. Run its step again, or see [Coming back in a new window](#coming-back-in-a-new-window). |
| `PERMISSION_DENIED` while building | Cloud Build's account lacks its role. Run step 7 again, wait two minutes, and deploy again. |
| `403` or `401` from `curl` | The token is missing or expired. Run the `curl` command again; it fetches a new token each time. |
| `Database related module not found` or `No module named 'sqlalchemy'` in the logs | Check that `echo "$WENDLOW_SESSION_URI"` starts with `postgresql+asyncpg://` (step 10), and that `wendlow_support/requirements.txt` exists. Then deploy again. |
| `connection refused` or `No such file or directory` near `/cloudsql/` | The service isn't connected to the instance. Check `echo "$WENDLOW_SQL_CONNECTION"` prints the connection name (step 8), and deploy again. |
| `password authentication failed` in the logs | The secret and the database user have different passwords. Run `gcloud sql users set-password wendlow --instance="$SQL_INSTANCE" --password="$(cat ~/.wendlow-db-password)"`, and deploy again. |
| `Permission denied on secret` when deploying | The bot's account can't read the password. Run the second command under "Secret Manager" in step 8, wait a minute, and deploy again. |
| `404` and `models/gemini-...` in the logs | Gemini isn't offered where the bot calls it. Check `GOOGLE_CLOUD_LOCATION` is `eu` (step 2), and deploy again. |

## 14. Clean up

*Where:* the same window and folder. **The quickest complete clean-up** is deleting the whole
project, which stops billing for everything in it:

```bash
gcloud projects delete "$PROJECT_ID"
```

Type `Y` when asked. **To keep the project**, delete what these steps created instead, the
database first, because it costs the most while idle:

```bash
gcloud sql instances delete "$SQL_INSTANCE" --quiet
gcloud run services delete wendlow-support --region="$WENDLOW_REGION" --quiet
gcloud storage rm --recursive "gs://$BUCKET"
gcloud storage rm --recursive "gs://${PROJECT_ID}_cloudbuild"
gcloud artifacts repositories delete cloud-run-source-deploy --location="$WENDLOW_REGION" --quiet
gcloud secrets delete wendlow-db-password --quiet
gcloud iam service-accounts delete "$SA_EMAIL" --quiet
rm -f ~/.wendlow-db-password
```

The `_cloudbuild` bucket holds the source that Cloud Build uploaded. If a line says something
isn't found, it was never created, so move on. Check the billing report a day later to confirm
that costs have stopped (Appendix B, Section B.8).

## Coming back in a new window

Variables don't survive closing the Ubuntu window. Nothing in the cloud is lost. In a new
window, run step 2, then these lines, which only read what already exists:

```bash
export PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format="value(projectNumber)")
export WENDLOW_SQL_CONNECTION=$(gcloud sql instances describe "$SQL_INSTANCE" --format="value(connectionName)")
export WENDLOW_SESSION_URI="postgresql+asyncpg://wendlow@/wendlow?host=/cloudsql/$WENDLOW_SQL_CONNECTION"
export WENDLOW_ARTIFACT_URI="gs://$BUCKET"
export SERVICE_URL=$(gcloud run services describe wendlow-support --region="$WENDLOW_REGION" --format="value(status.url)" 2>/dev/null)
```

## References

[1] Google Cloud, "Install the gcloud CLI". https://docs.cloud.google.com/sdk/docs/install-sdk (accessed 17 December 2026)

[2] Google Cloud, "Gemini 3.5 Flash-Lite". https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-5-flash-lite (accessed 24 December 2026)

[3] Google Cloud, "Gemini 3.8 Flash". https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-8-flash (accessed 24 December 2026)

[4] Google Cloud, "Deploy services from source code". https://docs.cloud.google.com/run/docs/deploying-source-code (accessed 17 December 2026)

[5] Google Cloud, "Connect from Cloud Run" (Cloud SQL for PostgreSQL). https://docs.cloud.google.com/sql/docs/postgres/connect-run (accessed 17 December 2026)

[6] Google Cloud, "Telemetry API roles and permissions". https://docs.cloud.google.com/iam/docs/roles-permissions/telemetry (accessed 17 December 2026)

[7] ADK, "Deploy to Cloud Run". https://adk.dev/deploy/cloud-run/ (accessed 17 December 2026)

[8] Google Cloud, "Create instances" (Cloud SQL for PostgreSQL). https://docs.cloud.google.com/sql/docs/postgres/create-instance (accessed 17 December 2026)

[9] Google Cloud, "Configure secrets for services" (Cloud Run). https://docs.cloud.google.com/run/docs/configuring/services/secrets (accessed 25 December 2026)
