# Deploying the support bot (Chapter 17)

`cloud_run.sh` deploys the bot to Cloud Run with `adk deploy cloud_run`. It is a starting
point for your own project, not a production pipeline: Chapter 17 explains each choice.

## One-time setup (in your own Google Cloud project)

1. Billing enabled and a **budget with alerts** set (Appendix B).
2. APIs enabled: Cloud Run, Cloud Build, Artifact Registry, Agent Platform (Vertex AI),
   Cloud SQL Admin (for PostgreSQL sessions), Cloud Storage, Cloud Trace, Cloud Logging.
3. A service account `wendlow-support@PROJECT.iam.gserviceaccount.com` that the bot runs
   as, with only the roles it needs: Agent Platform user (to call Gemini), Cloud SQL client,
   Storage object user on the artifacts bucket, Cloud Trace agent, Logs writer.
4. A PostgreSQL database (Cloud SQL) for sessions, and a Cloud Storage bucket for artifacts.
5. Cloud Build's service account needs `roles/cloudbuild.builds.builder`, as ADK's
   documentation describes.

For development on your laptop, use the same pattern with no key: a separate
`wendlow-dev` service account with the Agent Platform user role, the Service Account
Token Creator role for you on that account, and
`gcloud auth application-default login --impersonate-service-account=...`
(the book's Appendix B, section B.6). Do not develop as `wendlow-support` itself:
production's identity should be used only by production.

## Deploy

```bash
export GOOGLE_CLOUD_PROJECT=your-project GOOGLE_CLOUD_LOCATION=europe-west2
export WENDLOW_SESSION_URI=postgresql://...   # never commit this
export WENDLOW_ARTIFACT_URI=gs://your-bucket
sh deploy/cloud_run.sh
```

The service requires authentication. Call it with an identity token:

```bash
curl -H "Authorization: Bearer $(gcloud auth print-identity-token)" "$SERVICE_URL/list-apps"
```

## Clean up

`gcloud run services delete wendlow-support --region "$GOOGLE_CLOUD_LOCATION"`, then the
database, bucket and service account (Appendix B).
