# Pilot inspection evidence

The API and dashboard require audit version 2. Deploy the API with pilot_criteria.py before using the dashboard. A video passes only when every applicable row passes. A green video excludes 13 and 15. An upsell excludes 14. Unknown or conflicting classification blocks approval.

The server needs FFmpeg, the media analyzer and Bedrock Nova Pro access for automated checks. Speech results use transcript excerpts. Visual results use up to six sampled frames. These checks can miss events between samples or misinterpret evidence. Review the original recording for critical decisions.

## Capture records

Set PILOT_LATEST_VERSION to the approved provider release string and PILOT_CAPTURE_REGISTRY to an absolute path to a server-managed JSON file. Each key is the lowercase SHA-256 digest of the exact uploaded video. Each value contains software_version (string) and camera_mp (number).

Populate records only from independently verified capture logs and device specifications. Restrict writes to the trusted ingestion process. Browser labels, filename and encoded video dimensions cannot establish these facts. The dashboard does not generate capture records. Missing proof blocks approval.

Run python -m unittest test_pilot_criteria from the backend directory.
