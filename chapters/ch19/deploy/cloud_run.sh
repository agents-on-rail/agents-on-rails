#!/bin/sh
# Chapter 17: deploy Wendlow Home's support bot to Cloud Run with the ADK command line.
#
# Before running: a Google Cloud project with billing and a budget (Appendix B), the
# gcloud CLI signed in, and the resources named below created. See deploy/README.md.
set -eu

: "${GOOGLE_CLOUD_PROJECT:?set GOOGLE_CLOUD_PROJECT}"
: "${GOOGLE_CLOUD_LOCATION:?set GOOGLE_CLOUD_LOCATION, for example europe-west2}"
: "${WENDLOW_SESSION_URI:?set WENDLOW_SESSION_URI, for example postgresql://... (Cloud SQL)}"
: "${WENDLOW_ARTIFACT_URI:?set WENDLOW_ARTIFACT_URI, for example gs://your-bucket}"

# [start:deploy]
adk deploy cloud_run \
  --project="$GOOGLE_CLOUD_PROJECT" \
  --region="$GOOGLE_CLOUD_LOCATION" \
  --service_name=wendlow-support \
  --app_name=wendlow_support \
  --extra_packages=services \
  --session_service_uri="$WENDLOW_SESSION_URI" \
  --artifact_service_uri="$WENDLOW_ARTIFACT_URI" \
  --otel_to_cloud \
  --env GOOGLE_GENAI_USE_ENTERPRISE=True \
  --env GOOGLE_CLOUD_PROJECT="$GOOGLE_CLOUD_PROJECT" \
  --env GOOGLE_CLOUD_LOCATION="$GOOGLE_CLOUD_LOCATION" \
  --env ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false \
  wendlow_support \
  -- --no-allow-unauthenticated \
     --service-account="wendlow-support@${GOOGLE_CLOUD_PROJECT}.iam.gserviceaccount.com" \
     --min-instances=0 --max-instances=3
# [end:deploy]
