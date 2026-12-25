#!/bin/sh
# Chapter 17: deploy Wendlow Home's support bot to Cloud Run with the ADK command line.
#
# Run it from chapters/ch17 after the one-time setup in deploy/README.md, which creates
# everything named below and sets these six variables. WENDLOW_MEMORY_URI is optional (step 10).
set -eu

: "${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT (deploy/README.md, step 2)}"
: "${GOOGLE_CLOUD_LOCATION:?set GOOGLE_CLOUD_LOCATION to eu, where the bot calls Gemini (step 2)}"
: "${WENDLOW_REGION:?set WENDLOW_REGION, for example europe-west2, where the bot runs (step 2)}"
: "${WENDLOW_SQL_CONNECTION:?set WENDLOW_SQL_CONNECTION, the Cloud SQL connection name (step 8)}"
: "${WENDLOW_SESSION_URI:?set WENDLOW_SESSION_URI, postgresql+asyncpg://... (step 10)}"
: "${WENDLOW_ARTIFACT_URI:?set WENDLOW_ARTIFACT_URI, gs://... (step 10)}"

# The session address ends up in the container image, so the password must not be in it.
case "$WENDLOW_SESSION_URI" in
  *://*:*@*) echo "take the password out of WENDLOW_SESSION_URI (step 10)" >&2; exit 1 ;;
esac

# [start:deploy]
adk deploy cloud_run \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$WENDLOW_REGION" \
  --service_name=wendlow-support \
  --app_name=wendlow_support \
  --extra_packages=services \
  --extra_packages=wendlow_platform \
  --session_service_uri="$WENDLOW_SESSION_URI" \
  --artifact_service_uri="$WENDLOW_ARTIFACT_URI" \
  ${WENDLOW_MEMORY_URI:+--memory_service_uri="$WENDLOW_MEMORY_URI"} \
  --otel_to_cloud \
  --env GOOGLE_GENAI_USE_ENTERPRISE=True \
  --env GOOGLE_CLOUD_PROJECT="$GOOGLE_CLOUD_PROJECT" \
  --env GOOGLE_CLOUD_LOCATION="$GOOGLE_CLOUD_LOCATION" \
  --env ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false \
  wendlow_support \
  -- --no-allow-unauthenticated \
     --service-account="wendlow-support@${GOOGLE_CLOUD_PROJECT}.iam.gserviceaccount.com" \
     --add-cloudsql-instances="$WENDLOW_SQL_CONNECTION" \
     --update-secrets=PGPASSWORD=wendlow-db-password:latest \
     --min-instances=0 --max-instances=3
# [end:deploy]
