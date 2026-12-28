# Runbook: Wendlow Home support bot (`wendlow_support`)

A runbook is read at 2 a.m. by someone who did not build the agent. Keep it short, keep it
current, and test it (Chapter 20).

| | |
| --- | --- |
| Owner | Head of Customer Experience (business); support engineering (technical) |
| Risk | High: moves money, reads personal data |
| On call | Platform team rotation; escalation to support engineering, for the agents and their rules |
| Sign-offs out of hours | Owner and business: the duty manager in customer experience. Security and privacy: the security engineer on call. Write their names and numbers here: [name, number] |
| Dashboards | Cloud Monitoring "wendlow-support" (to build: the book doesn't create it); Cloud Trace filtered by service |
| Emergency stop | Set `WENDLOW_AGENTS_PAUSED=1` on the Cloud Run service (new revision, about a minute). Commands below. |

## Emergency stop

Run these in an Ubuntu window signed in to gcloud with the project selected, with
`WENDLOW_REGION` set as in `deploy/README.md`, step 2. Each one creates a new revision of
the service, which takes about a minute.

Pause every agent:

```bash
gcloud run services update wendlow-support --region="$WENDLOW_REGION" \
    --update-env-vars WENDLOW_AGENTS_PAUSED=1
```

Use `--update-env-vars`, never `--set-env-vars`: `--set-env-vars` replaces all the service's
settings, including the ones that send its Gemini calls through Agent Platform.

Check that it worked: send one test message (`deploy/README.md`, step 12). The reply should
be the paused message, and the trace should show no model or tool calls. The pause applies to
new messages. A run that had already started can still finish, and can still pay a refund.

If the bot still answers normally, somebody may have sent the traffic back to an older version
(`deploy/README.md`, step 12b). Then the new, paused revision gets no messages. Send the
traffic to it, and test again:

```bash
gcloud run services update-traffic wendlow-support --region="$WENDLOW_REGION" --to-latest
```

That also undoes the return to the older version, so check which version is live before you
resume.

Resume, only when the Recover steps below say so:

```bash
gcloud run services update wendlow-support --region="$WENDLOW_REGION" \
    --remove-env-vars WENDLOW_AGENTS_PAUSED
```

## Severity

| Level | Examples | Response |
| --- | --- | --- |
| 1 | Money paid wrongly; personal data shown to the wrong customer; abusive or unsafe replies | Pause now. Wake the owner, security and support engineering. |
| 2 | Wrong policy or promises given to customers; refunds failing for many customers | Pause the affected path if possible; owner within the hour |
| 3 | Slow replies; one customer affected; cost spike | Next business day, unless it grows |

## First fifteen minutes

1. Confirm the problem with one real example (a session ID, a trace).
2. Decide the level. If in doubt, choose the higher one.
3. Contain: for level 1, pause the bot (emergency stop). Customers see the paused message
   and the support email address. If the bot repeated something wrong from another system,
   such as a help page, ask that system's owner to correct it now: the pause doesn't.
4. Open an incident channel; write down times and actions as you go. Write session IDs in the
   record, never customers' words. Record the pause in the register too (Chapter 19).
5. Tell the owner and, for level 1, security and privacy. If personal data was exposed, say
   so at once: under the GDPR, the company has 72 hours from when it becomes aware of a breach
   to notify the authority, unless the breach is unlikely to put anyone at risk. Privacy decides.

## Investigate

- Traces for affected conversations: which agents and which tools ran. They don't hold tool
  results or replies: the session does.
- Policy blocks: search the service's logs for `policy:`. Each line names the rule and the agent.
- Refunds: search the logs for `refund:`. There's one line for each refund paid, and one for
  each that was stopped for a supervisor.
- Recent changes: deployments, model versions, FAQ and policy edits, platform changes.
- Affected customers: `deploy/affected.py`, below. Authorized staff only; do not copy
  conversations into tickets or chat.

### Find the affected conversations

The script searches every customer's replies since a time you give. It changes nothing unless
you add `--undo`. *Where:* an Ubuntu window in the chapter's folder, with the virtual
environment active and the variables from `deploy/README.md` set (*Coming back in a new
window*). Install the database driver once, and open a private connection to the database with
Google's [Cloud SQL Auth Proxy](https://docs.cloud.google.com/sql/docs/postgres/sql-proxy).
Leave the proxy running:

```bash
pip install -r wendlow_support/requirements.txt
cloud-sql-proxy --port 5433 "$WENDLOW_SQL_CONNECTION"
```

The proxy signs in with your Application Default Credentials. If it says that it can't find
them, run `gcloud auth application-default login` once.

In a second window, in the same folder and with the same variables, point the script at the
proxy and search:

```bash
export WENDLOW_SESSION_URI="postgresql+asyncpg://wendlow@127.0.0.1:5433/wendlow"
export PGPASSWORD="$(cat ~/.wendlow-db-password)"
python -m deploy.affected "60.{0,3}day" --since "2026-12-27 01:40"
```

It prints each session's ID and a few words around the match. The time is your computer's.
Search again for other ways the bot may have put it, such as `sixty` or `two months`, and look
at the sessions whose traces show the tool that returned the wrong text. **Read each match
before you undo anything:** "not 60 days" matches too. Save the list of session IDs in the
record first, because undone replies aren't found again.

This was tested on a local database, and not through the proxy on Cloud SQL. Try it on a quiet
day, before you need it.

## Recover

- Fix the cause through the pipeline (no console edits). Add an evaluation case that fails
  without the fix.
- Undo bad turns while the bot is paused, so the agent stops building on them. Name the sessions
  you've read:

  ```bash
  python -m deploy.affected "60.{0,3}day" --since "2026-12-27 01:40" --undo SESSION_ID SESSION_ID
  ```

  Each session goes back to before the first match, so later turns go too. This does not undo
  anything outside ADK: payments, emails, tickets.
- The script skips a session with a refund that's waiting for a supervisor, because undoing it
  would withdraw the request. The pause blocks the supervisor's answer too: they see the paused
  message, nothing is paid, and the request keeps waiting. So after you resume, ask the
  supervisor to settle it at once, and then undo that session.
- Memory (Chapter 8) keeps the bad reply too. The script files each undone conversation again
  without it. If `WENDLOW_MEMORY_URI` points to Memory Bank, search it for the wrong fact as well,
  and delete what you find. This wasn't tested with Memory Bank.
- Decide with the owner, and with legal advice if a promise was made, how to put things right for
  affected customers. The bot refuses refunds after the return window, so the support team makes
  the ones the owner agrees to.
- A fix that changes the agent makes a new version, so it needs a new publish check
  (Chapter 19): the evaluation set and the red-team cases pass, and each sign-off is given,
  out of hours by the people in the table above.
- Resume (remove the emergency stop, as above) only after the check passes and the new version
  is deployed. Then set the register to live.

## Afterward

A blameless review within five business days: what happened, why the checks did not catch
it, what changes. Update this runbook.
