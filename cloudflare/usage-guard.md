# Cloudflare free-tier usage monitor

Read-only, account-wide early warning. It does not collect sports data, publish R2
objects, or modify retention. The native $1 billing notification is independent.

## Activate

1. Create a Cloudflare API token scoped to the intended account with Account
   Analytics Read only. Do not reuse the R2 writer credential.
2. In GitHub repository Settings > Secrets and variables > Actions, add
   `CF_ANALYTICS_TOKEN` and `CF_ACCOUNT_ID` as secrets. Never paste the token
   into a commit or issue.
3. Enable Actions email notifications (failed workflows) on the scheduling
   GitHub user's notifications settings. This is a user preference, and may
   also affect other workflows. Confirm the email destination.
4. Set the repository Actions variable `CF_USAGE_MONITOR_ENABLED` to `true`.
5. Manually run Cloudflare usage protection and verify success and email
   delivery (an authorized test failure can verify the route).

The workflow is scheduled daily at 09:00 Europe/Dublin and fails at >=80%
(warning), >=95% (critical), or when analytics cannot be verified. No raw
account metrics or secrets are printed. Alerts can recur on successive days.

Operation counts cover the last 31 days as a conservative monthly proxy.
Storage is the sum of each bucket's recent peak payload and metadata size;
this is a capacity early warning, not exact GB-month billing. Worker counts
check the current and previous UTC calendar day. Analytics may be delayed
or sampled; daily checks can miss a fast spike. This is not a hard usage cap.
