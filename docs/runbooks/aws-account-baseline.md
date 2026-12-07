# Runbook: check the AWS account baseline

This runbook checks the guardrails on the ProofDesk AWS accounts with read-only AWS CLI
commands. Run it when an account changes, before a milestone that deploys to AWS, and when a
cost or privacy alert looks wrong.

## The baseline

| Item | Expected | Why |
|---|---|---|
| Two monthly cost budgets | `Max 5 USD` and `Max 10 USD`, each alerting at 80% actual and 100% forecast | NFR-05: at most 10 USD a month, target 5 USD, alerts at 5 and 10 USD |
| Cost anomaly detection | One `SERVICE` monitor with a daily subscription that has a subscriber | Catches a cost spike that a monthly budget reports too late |
| SSO-only access | Sessions come from IAM Identity Center; the workload account has no IAM users and no root access keys | NFR-06: no long-lived keys that could leak into the repository or a laptop |
| Bedrock model invocation logging off | No `loggingConfig` in the workload account | NFR-07: prompts and replies contain invoice data, which must not be stored in logs |
| Claude Haiku 5.5 quota | Cross-region tokens per minute above 0 in `ap-southeast-2` | Milestone 3 extraction calls Haiku 5.5 through the `au.` profile, so data stays in Australia (NFR-07) |

## Before you start

You need two AWS CLI profiles that sign in through IAM Identity Center (SSO):

- `proofdesk-dev`: the workload account, region `ap-southeast-2`
- `proofdesk-mgmt`: the AWS Organizations management account, which owns billing

```bash
aws sso login --profile proofdesk-dev
aws sso login --profile proofdesk-mgmt
```

The commands below are for Git Bash or another POSIX shell. They never print an account ID
into this file: where one is needed, the command looks it up. Do not paste account IDs, ARNs
or email addresses into the repository, issues or pull requests.

Every command is read-only, except check 6, which makes one model call for less than 0.01 USD.

## Checks

### 1. Both profiles use SSO

```bash
aws sts get-caller-identity --profile proofdesk-dev --query Arn --output text
aws sts get-caller-identity --profile proofdesk-mgmt --query Arn --output text
```

Expected: each ARN has the form
`arn:aws:sts::<account-id>:assumed-role/AWSReservedSSO_<permission-set>_<suffix>/<user>`.

If a command fails with an expired token, run `aws sso login` for that profile again. If the
ARN has no `AWSReservedSSO_`, the profile uses long-lived keys: remove them and configure the
profile with `aws configure sso`.

### 2. The management profile points at the management account

```bash
MGMT="$(aws sts get-caller-identity --profile proofdesk-mgmt --query Account --output text)" \
  && ORG="$(aws organizations describe-organization --profile proofdesk-mgmt --query Organization.MasterAccountId --output text)" \
  && test -n "$MGMT" && test "$MGMT" = "$ORG" \
  && echo "management account" || echo "NOT the management account"
```

Expected: `management account`.

If it prints `NOT the management account`, budgets and anomaly monitors return empty lists,
because they live in the management account. `aws configure sso` reuses an existing
`sso_account_id` without asking, so rerunning it does not fix the profile. Set the account
directly:

```bash
aws configure set sso_account_id \
  "$(aws organizations describe-organization --profile proofdesk-dev --query Organization.MasterAccountId --output text)" \
  --profile proofdesk-mgmt
```

If the next call is denied, your Identity Center user has no permission set on the management
account. An administrator must assign one.

### 3. Two budgets with alerts

```bash
MGMT_ACCOUNT="$(aws sts get-caller-identity --profile proofdesk-mgmt --query Account --output text)"
aws budgets describe-budgets --account-id "$MGMT_ACCOUNT" --profile proofdesk-mgmt \
  --query "Budgets[].{name:BudgetName,limit:BudgetLimit.Amount,unit:BudgetLimit.Unit,period:TimeUnit}" \
  --output table
aws budgets describe-notifications-for-budget --account-id "$MGMT_ACCOUNT" \
  --budget-name "Max 5 USD" --profile proofdesk-mgmt \
  --query "Notifications[].{type:NotificationType,threshold:Threshold}" --output table
```

Run the last command again with `--budget-name "Max 10 USD"`.

Expected:

| name | limit | unit | period |
|---|---|---|---|
| Max 5 USD | 5.0 | USD | MONTHLY |
| Max 10 USD | 10.0 | USD | MONTHLY |

Each budget has two notifications: `ACTUAL` at `80.0` and `FORECASTED` at `100.0`.

If a budget or a notification is missing, recreate it in the management account console under
Billing and Cost Management, Budgets. Do not raise a limit to silence an alert: find the cost
first.

### 4. Cost anomaly detection

```bash
aws ce get-anomaly-monitors --profile proofdesk-mgmt \
  --query "AnomalyMonitors[].{name:MonitorName,type:MonitorType,dimension:MonitorDimension}" \
  --output table
aws ce get-anomaly-subscriptions --profile proofdesk-mgmt \
  --query "AnomalySubscriptions[].{name:SubscriptionName,frequency:Frequency,subscribers:length(Subscribers),monitors:length(MonitorArnList)}" \
  --output table
```

The second command counts subscribers instead of printing them, because they are email
addresses.

Expected: one monitor `Default-Services-Monitor` of type `DIMENSIONAL` with dimension
`SERVICE`, and one subscription `Default-Services-Subscription` with frequency `DAILY`,
1 monitor and at least 1 subscriber.

If the monitor is missing, create it in the management account console under Billing and Cost
Management, Cost Anomaly Detection: a monitor for AWS services and an email subscription.

### 5. No IAM users or root access keys in the workload account

```bash
aws iam get-account-summary --profile proofdesk-dev \
  --query "SummaryMap.{Users:Users,AccountAccessKeysPresent:AccountAccessKeysPresent,AccountMFAEnabled:AccountMFAEnabled}"
```

Expected: `Users` is `0` and `AccountAccessKeysPresent` is `0`.

If `Users` is above 0, list them with `aws iam list-users --profile proofdesk-dev`, move any
human to Identity Center and delete the IAM user. If `AccountAccessKeysPresent` is `1`, the root
user has an access key: delete it from the root user's security credentials page now.

`AccountMFAEnabled` is `0` when the root user has no MFA device. That is acceptable only when
AWS Organizations manages root access centrally for this member account; otherwise sign in as
root and add an MFA device.

### 6. Claude Haiku 5.5 quota and a test call

```bash
aws service-quotas list-service-quotas --service-code bedrock \
  --region ap-southeast-2 --profile proofdesk-dev \
  --query "Quotas[?contains(QuotaName, 'Haiku 5.5')].{name:QuotaName,value:Value,adjustable:Adjustable}" \
  --output table
```

Expected: `Cross-region model inference tokens per minute for Anthropic Claude Haiku 5.5`
above 0. The `Global cross-region` quota is not used: the `global.` profile can route data
outside Australia. Haiku 5.5 has no separate requests-per-minute quota.

If the value is `0.0`, request an increase in the Service Quotas console (account
`proofdesk-dev`, region Asia Pacific (Sydney), Amazon Bedrock) for the cross-region tokens per
minute quota. 200000 tokens per minute is enough for Milestone 3. Skip the test call until the
request is approved.

When the quota is above 0, check that the model answers through the Australian profile:

```bash
aws bedrock list-inference-profiles --region ap-southeast-2 --profile proofdesk-dev \
  --query "inferenceProfileSummaries[?contains(inferenceProfileId, 'haiku-5-5')].inferenceProfileId" \
  --output text
aws bedrock-runtime converse --region ap-southeast-2 --profile proofdesk-dev \
  --model-id au.anthropic.claude-haiku-5-5 \
  --messages '[{"role":"user","content":[{"text":"Reply with OK"}]}]' \
  --query 'output.message.content[0].text'
```

Expected: the first command lists `au.anthropic.claude-haiku-5-5`; the second prints `"OK"`.

If the call fails with `ThrottlingException`, the quota is still 0 or too low. If it fails
with `AccessDeniedException`, model access for Haiku 5.5 is not enabled in the workload account.

### 7. Bedrock model invocation logging is off

```bash
aws bedrock get-model-invocation-logging-configuration \
  --region ap-southeast-2 --profile proofdesk-dev
```

Expected: the command exits with status 0 and prints no `loggingConfig`.

If it prints a `loggingConfig`, someone turned logging on, and prompts and replies with
invoice data are being stored. Turn it off in the Bedrock console under Settings, then delete
the logged objects from the destination it names.

## When a check fails twice

Stop and record the failing check and its error code (not its output, which can hold
identifiers) in an issue labelled `area:infra`. Do not deploy until the baseline passes.
