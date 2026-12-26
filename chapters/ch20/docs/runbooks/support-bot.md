# Runbook: Wendlow Home support bot (`wendlow_support`)

A runbook is read at 02:00 by someone who did not build the agent. Keep it short, keep it
current, and test it (Chapter 20).

| | |
| --- | --- |
| Owner | Head of Customer Experience (business); support engineering (technical) |
| Risk | High: moves money, reads personal data |
| On call | Support engineering rota; escalation to the platform team |
| Sign-offs out of hours | Owner and business: the duty manager in customer experience. Security and privacy: the security engineer on call |
| Dashboards | Cloud Monitoring "wendlow-support"; Cloud Trace filtered by service |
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

Resume, only when the Recover steps below say so:

```bash
gcloud run services update wendlow-support --region="$WENDLOW_REGION" \
    --remove-env-vars WENDLOW_AGENTS_PAUSED
```

## Severity

| Level | Examples | Response |
| --- | --- | --- |
| 1 | Money paid wrongly; personal data shown to the wrong customer; abusive or unsafe replies | Pause now. Page the owner and security. |
| 2 | Wrong policy or promises given to customers; refunds failing for many customers | Pause the affected path if possible; owner within the hour |
| 3 | Slow replies; one customer affected; cost spike | Next business day, unless it grows |

## First fifteen minutes

1. Confirm the problem with one real example (a session ID, a trace).
2. Decide the severity. If in doubt, choose the higher one.
3. Contain: for severity 1, pause the bot (emergency stop). Customers see the paused message
   and the support email address.
4. Open an incident channel; write down times and actions as you go.
5. Tell the owner and, for severity 1, security and privacy. If personal data was exposed,
   say so at once: under the GDPR, the company may have only 72 hours to notify the authority.

## Investigate

- Traces for affected conversations: which agent, which tools, which tool results.
- Policy blocks: search the service's logs for `policy:`. Each line names the rule and the agent.
- Recent changes: deployments, model versions, FAQ and policy edits, platform changes.
- Affected customers: `wendlow_platform.operations.find_affected` with a phrase from the
  bad replies. Authorized staff only; do not copy conversations into tickets or chat.

## Recover

- Fix the cause through the pipeline (no console edits). Add an evaluation case that fails
  without the fix.
- Undo bad turns in affected sessions with `undo_turn` so the agent stops building on them.
  This does not undo anything outside ADK: payments, emails, tickets.
- Decide with the owner how to put things right for affected customers.
- A fix that changes the agent makes a new version, so it needs a new publish check
  (Chapter 19): the evaluation set and the red-team cases pass, and each sign-off is given,
  out of hours by the people in the table above.
- Resume (remove the emergency stop, as above) only after the check passes.

## Afterward

A blameless review within five business days: what happened, why the checks did not catch
it, what changes. Update this runbook.
