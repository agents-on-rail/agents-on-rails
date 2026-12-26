#!/bin/sh
# Chapter 17: deploy Wendlow Home's support bot to Cloud Run with the ADK command line.
#
# Run it after the one-time setup in deploy/README.md, which creates
# everything named below and sets these six variables. WENDLOW_MEMORY_URI is optional (step 10).
set -eu
cd "$(dirname "$0")/.."  # the chapter's folder, wherever you start it from

: "${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT (deploy/README.md, step 2)}"
: "${GOOGLE_CLOUD_LOCATION:?set GOOGLE_CLOUD_LOCATION to eu, where the bot calls Gemini (step 2)}"
: "${WENDLOW_REGION:?set WENDLOW_REGION, for example europe-west2, where the bot runs (step 2)}"
: "${WENDLOW_SQL_CONNECTION:?set WENDLOW_SQL_CONNECTION, the Cloud SQL connection name (step 8)}"
: "${WENDLOW_SESSION_URI:?set WENDLOW_SESSION_URI, postgresql+asyncpg://... (step 10)}"
: "${WENDLOW_ARTIFACT_URI:?set WENDLOW_ARTIFACT_URI, gs://... (step 10)}"

# Chapter 18: the platform decides where customers' data may be, not whoever deploys.
case "$WENDLOW_REGION/$GOOGLE_CLOUD_LOCATION" in
  europe-west2/eu | europe-west1/eu) ;;
  *) echo "the platform approves only europe-west2 or europe-west1, with Gemini in eu" >&2; exit 1 ;;
esac

# The session address ends up in the container image, so the password must not be in it.
case "$WENDLOW_SESSION_URI" in
  *://*:*@* | *password=* | *%3[Aa]*@*)
    echo "take the password out of WENDLOW_SESSION_URI (step 10)" >&2; exit 1 ;;
  postgresql+asyncpg://*) ;;
  *) echo "WENDLOW_SESSION_URI must start with postgresql+asyncpg:// (step 10)" >&2; exit 1 ;;
esac

# adk deploy copies the bot's whole folder into the image, a .env file and its key included.
for file in wendlow_support/.env*; do
  if [ -e "$file" ]; then
    echo "move $file out of wendlow_support: it would go into the image" >&2; exit 1
  fi
done

# [start:deploy]
account="wendlow-support@${GOOGLE_CLOUD_PROJECT}.iam.gserviceaccount.com"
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
  --env OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT \
  --env ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false \
  --env OTEL_TRACES_SAMPLER=always_on \
  wendlow_support \
  -- --no-allow-unauthenticated \
     --service-account="$account" \
     --add-cloudsql-instances="$WENDLOW_SQL_CONNECTION" \
     --update-secrets=PGPASSWORD=wendlow-db-password:1 \
     --min-instances=0 --max-instances=3
# [end:deploy]
