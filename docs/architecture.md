# Architecture

This document explains how ProofDesk is structured and why. It follows the C4 model: a
system context diagram and a container diagram, then the main document flow, the document
lifecycle and the deployment view. Diagrams are Mermaid, so they are reviewed and versioned
with the code.

**Status as of 2026-12-07:** the Python domain core and the XML parser
(`services/proofdesk`) and the CDK project (`infra`) exist. No application resource is
deployed yet. Everything else on this page is the design for later milestones, and each
section says which milestone builds it. The page is updated in the same pull request that
changes the design.

## Three principles

1. **The browser has one application server.** Every action goes through the TanStack Start
   server (the backend for frontend, BFF). Files move to and from S3 through presigned URLs.
2. **The BFF calls Python with an IAM-authorised Lambda invoke, not a public API**
   ([ADR-0001](decisions/0001-bff-invokes-python-lambda.md)). This removes a second public
   endpoint and its cost.
3. **Slow work is asynchronous.** Uploads go straight to S3, and processing runs from an SQS
   queue, so no user request waits on document parsing or on the model.

## System context

```mermaid
flowchart LR
    reviewer["Reviewer<br/>(accountant or sole trader)"]
    chief["Chief accountant<br/>(reads history, exports)"]
    admin["Tenant admin<br/>(invites users)"]
    proofdesk["ProofDesk<br/>reads invoices, validates them,<br/>records the human decision"]
    bedrock["Amazon Bedrock<br/>Claude Haiku 5.5, au. profile"]
    cognito["Amazon Cognito<br/>sign-in, MFA"]
    software["Accounting software<br/>(imports the CSV, outside the system)"]

    reviewer -- "uploads, reviews, approves" --> proofdesk
    chief -- "audits and exports" --> proofdesk
    admin -- "manages users" --> proofdesk
    proofdesk -- "PDF and images only" --> bedrock
    proofdesk -- "OIDC with PKCE" --> cognito
    proofdesk -- "CSV file" --> software
```

E-invoice XML never reaches the model. It is read by deterministic code, which is exact,
free, and keeps the data inside the account
([ADR-0003](decisions/0003-parse-xml-with-defusedxml.md)).

## Containers

```mermaid
flowchart TB
    browser["Browser"]
    cf["CloudFront<br/>security headers, static assets"]
    assets[("assets<br/>S3, static files")]
    web["web<br/>TanStack Start on Lambda (Node.js 24)<br/>BFF: session, CSRF, server functions"]
    api["api<br/>Python 3.14 Lambda<br/>actions, authorisation, presigned URLs"]
    uploads[("uploads<br/>S3: tenant/ 7 days, exports/ 1 day")]
    ingest["ingest<br/>SQS, DLQ after 3 receives"]
    processor["processor<br/>Python 3.14 Lambda<br/>sniff, parse or extract, validate"]
    table[("proofdesk<br/>DynamoDB single table, PITR")]
    audit[("audit<br/>DynamoDB, PutItem only, PITR")]
    idem[("idempotency<br/>DynamoDB, TTL")]
    bedrock["Amazon Bedrock<br/>au.anthropic.claude-haiku-5-5"]
    cognito["Cognito user pool"]
    ssm["SSM Parameter Store<br/>SecureString"]
    alarms["CloudWatch alarms<br/>SNS email"]

    browser -- "HTTPS" --> cf
    cf -- "HTTPS" --> assets
    cf -- "HTTPS, secret origin header" --> web
    web -- "HTTPS, OIDC code flow with PKCE" --> cognito
    web -- "AWS API, lambda:InvokeFunction" --> api
    web -- "AWS API, own parameters" --> ssm
    browser -- "HTTPS, presigned POST (max 10 MB) and GET" --> uploads
    uploads -- "tenant/ only: object created, lifecycle expired" --> ingest
    ingest -- "event source mapping" --> processor
    processor -- "AWS API, read originals" --> uploads
    processor -- "AWS API" --> idem
    processor -- "AWS API" --> table
    processor -- "PutItem only" --> audit
    processor -- "AWS API, PDF and images" --> bedrock
    api -- "AWS API" --> table
    api -- "PutItem only" --> audit
    api -- "AWS API, write exports, delete originals" --> uploads
    ingest -. "DLQ depth" .-> alarms
```

Each container may do only what this table says. "(Task 2.2)" marks an ADR that is not
written yet.

| Container | Technology | Responsibility, and the only things it may do | ADR | Milestone |
| --- | --- | --- | --- | --- |
| `CloudFront` | Amazon CloudFront | Public entry to the web app: security headers, static assets, the secret origin header to `web` | ADR-0005 (Task 2.2) | 5 |
| `assets` | S3 | Static files of the web app, read through CloudFront | ADR-0005 (Task 2.2) | 5 |
| `web` | TanStack Start on Lambda, Node.js 24 | BFF: session, CSRF, server functions. Invokes `api` and reads its own SSM parameters. No S3, DynamoDB or Bedrock access | [ADR-0001](decisions/0001-bff-invokes-python-lambda.md), ADR-0016 and ADR-0020 (Task 2.2) | 5, 6 |
| `api` | Python 3.14 Lambda | Actions and authorisation. Reads and writes `proofdesk`; `PutItem` with `attribute_not_exists` on `audit`; presigns under `tenant/{tenantId}/` and `exports/{tenantId}/`; writes the CSV under `exports/{tenantId}/`; deletes originals under `tenant/{tenantId}/` on export and on "Delete now" | [ADR-0001](decisions/0001-bff-invokes-python-lambda.md), [ADR-0017](decisions/0017-python-314-for-business-logic.md) | 2, 5, 6 |
| `processor` | Python 3.14 Lambda | Reads `tenant/*`; writes `proofdesk` and `idempotency`; `PutItem` with `attribute_not_exists` on `audit` to record an expiry; invokes one inference profile and its foundation models | [ADR-0003](decisions/0003-parse-xml-with-defusedxml.md), [ADR-0017](decisions/0017-python-314-for-business-logic.md), ADR-0021 (Task 2.2) | 2, 3 |
| `uploads` | S3 | Block Public Access, TLS only, SSE-S3, lifecycle 7 days on `tenant/` and 1 day on `exports/`, no versioning | ADR-0019 (Task 2.2) | 2 |
| `ingest`, `ingest-dlq` | SQS | Server-side encryption, `maxReceiveCount` 3, visibility timeout at least 6 times the function timeout | ADR-0019 (Task 2.2) | 2 |
| `proofdesk` | DynamoDB, on-demand | Documents and duplicate keys in a single table, point-in-time recovery | ADR-0018 (Task 2.2) | 2 |
| `audit` | DynamoDB, on-demand | History, point-in-time recovery. IAM allows no `UpdateItem` or `DeleteItem`, but `PutItem` replaces an item with the same key: writers must send `attribute_not_exists`, and IAM cannot force it | ADR-0018 (Task 2.2) | 2, 6 |
| `idempotency` | DynamoDB, on-demand | One result per document when SQS redelivers; items expire by TTL | ADR-0018 (Task 2.2) | 2 |
| `SSM Parameter Store` | SecureString parameters | The secret origin header and the settings of `web` | ADR-0005 (Task 2.2) | 5 |

## Main flow: an XML invoice from upload to export

```mermaid
sequenceDiagram
    actor R as Reviewer (browser)
    participant W as web (BFF)
    participant A as api
    participant S as S3 uploads
    participant Q as SQS ingest
    participant P as processor
    participant I as idempotency
    participant D as proofdesk table
    participant H as audit table

    R->>W: choose an XML file (HTTPS through CloudFront)
    W->>A: createUpload (actor from the session)
    A->>D: document UPLOADING
    A-->>W: presigned POST (size, type, tenant prefix)
    W-->>R: presigned POST
    R->>S: upload the file
    S->>Q: object created
    Q->>P: message
    P->>I: claim the message
    P->>D: PROCESSING
    P->>S: read the original
    P->>P: magic bytes, defusedxml, validate_invoice
    P->>D: duplicate key (conditional), NEEDS_REVIEW
    loop every 3 s while processing
        R->>W: get status
        W->>A: read the document
        A->>D: read
    end
    R->>W: approve with corrections
    W->>A: saveReview
    A->>A: validate again
    A->>D: APPROVED if the status is still NEEDS_REVIEW
    A->>H: audit event, in the same transaction
    R->>W: export
    W->>A: export approved documents
    A->>S: write the CSV under exports/{tenantId}/
    A->>D: EXPORTED
    A->>S: delete the originals, only after the CSV is written
    A->>H: deletion recorded without content
    A-->>W: presigned GET, valid 5 minutes
    W-->>R: presigned GET
    R->>S: download the CSV
```

The `actor` (tenant, user, role) is always filled in by the BFF from the verified session,
never from data the browser sends.

### Image and PDF flow

1. `api` writes `UPLOADING` and returns a presigned POST, as for XML.
2. S3 sends the event to `ingest`, and `processor` claims it in `idempotency`.
3. `processor` checks the magic bytes and the size and pixel limits.
4. It calls Bedrock Converse through `au.anthropic.claude-haiku-5-5` with forced tool use.
   The output must match the schema, and the model has no tool with side effects.
5. Each field gets a confidence from 0 to 1. A field that is not visible stays empty.
6. `processor` runs `validate_invoice`, writes the duplicate key with a condition, and stores
   `NEEDS_REVIEW`, or `DUPLICATE` when the key already exists.
7. Review and export work as for XML.

### Failure

1. A corrupt file becomes `FAILED` at once.
2. Any other error returns the message to `ingest` for another attempt.
3. When the third attempt also fails (`ApproximateReceiveCount` is 3), `processor` writes `FAILED`
   and still raises, so the message moves to `ingest-dlq` and the alarm fires.

Two gaps are open until Milestone 2: a timeout or a crash on the third attempt leaves the
document in `PROCESSING`, and an `UPLOADING` document whose file never arrives gets no event.

### Expiry

1. The S3 lifecycle rule deletes an original under `tenant/` after 7 days.
2. S3 sends the lifecycle expiration event to `ingest`.
3. `processor` moves a `NEEDS_REVIEW` or `FAILED` document to `EXPIRED`, with a condition on
   the current status, and removes its extracted data and duplicate key.
4. It records the deletion in `audit` without content.

## Document lifecycle

```mermaid
stateDiagram-v2
    [*] --> UPLOADING
    UPLOADING --> PROCESSING: processor receives the message
    PROCESSING --> NEEDS_REVIEW: extraction done, even with validation issues
    PROCESSING --> DUPLICATE: duplicate key already exists
    PROCESSING --> FAILED: third attempt fails or file corrupt
    NEEDS_REVIEW --> APPROVED: reviewer approves and server validation passes
    NEEDS_REVIEW --> REJECTED: reviewer rejects with a reason
    APPROVED --> EXPORTED: included in a CSV export
    NEEDS_REVIEW --> EXPIRED: source file deleted after 7 days
    FAILED --> EXPIRED: source file deleted after 7 days
```

Every transition is a DynamoDB write with a `ConditionExpression` on the current status. If
two reviewers approve the same document, the second one receives a conflict instead of
overwriting the first decision.

## Deployment

One workload account in `ap-southeast-2` holds two CDK stages, `dev` and `prod`. Today only
the CDK bootstrap and `ProofdeskGithubOidcStack` are deployed. The deploy workflows and the
application resources arrive from Milestone 2, and CloudFront with `web` in Milestone 5.

```mermaid
flowchart TB
    browser["Browser"]
    gha["GitHub Actions"]

    subgraph account["One workload account"]
        oidc["ProofdeskGithubOidcStack<br/>one deploy role per stage"]
        subgraph dev["dev stage: ap-southeast-2, CloudFront is global"]
            cfdev["CloudFront"]
            webdev["web<br/>Lambda function URL"]
            restdev["api, processor, queues, tables, buckets"]
        end
        subgraph prod["prod stage: ap-southeast-2, CloudFront is global"]
            cfprod["CloudFront"]
            webprod["web<br/>Lambda function URL"]
            restprod["api, processor, queues, tables, buckets"]
        end
        bedrock["Bedrock au. inference profile<br/>Sydney or Melbourne"]
    end

    gha -- "HTTPS, OIDC token" --> oidc
    oidc -- "deploy on merge to main" --> dev
    oidc -- "deploy a release tag after approval" --> prod
    browser -- "HTTPS" --> cfdev
    browser -- "HTTPS" --> cfprod
    cfdev -- "HTTPS, secret origin header" --> webdev
    cfprod -- "HTTPS, secret origin header" --> webprod
    webdev -- "AWS API" --> restdev
    webprod -- "AWS API" --> restprod
    restdev -- "AWS API" --> bedrock
    restprod -- "AWS API" --> bedrock
```

- `dev` deploys on every merge to `main`. `prod` deploys from a release tag through the
  `prod` GitHub environment, which needs a reviewer
  ([ADR-0023](decisions/0023-github-actions-with-oidc.md)).
- The infrastructure is AWS CDK in Python
  ([ADR-0008](decisions/0008-aws-cdk-in-python.md)). Deploy workflows name their stacks and
  never deploy `ProofdeskGithubOidcStack`.
- The function URL of `web` is public, so `web` accepts only requests that carry the secret
  origin header. CloudFront adds the header, SSM Parameter Store holds its value, and the
  value is rotated (ADR-0005, Task 2.2).
- Model calls use the `au.` inference profile, so inference stays in Australia.

## Code structure

The Python package is organised by business capability
([ADR-0024](decisions/0024-capability-folders-and-the-dependency-rule.md)):

```text
proofdesk/
  invoices/        the invoice model, money and validation rules
  extraction/      reading a document into an invoice
    adapters/      code that depends on a third-party library
```

Domain code does not import cloud SDKs, Powertools or `defusedxml`; only adapters do.
Adapters depend on the domain, never the other way round.

## What exists today

| Part | Location | Status |
| --- | --- | --- |
| Money as exact `Decimal` | `services/proofdesk/src/proofdesk/invoices/money.py` | Implemented |
| Invoice contract, tax ID checks, totals, duplicate key | `services/proofdesk/src/proofdesk/invoices/` | Implemented |
| XML parser | `services/proofdesk/src/proofdesk/extraction/adapters/` | Implemented |
| CDK project, default tags and cdk-nag; the foundation stack is still empty | `infra/` | Implemented |
| GitHub OIDC deploy roles | `infra/proofdesk_infra/github_oidc.py` | Deployed |
| `api`, `processor`, storage and queues | `services/proofdesk`, `infra/` | Milestone 2 |
| Web app | `apps/web/` | Milestone 5 |

Related documents: [requirements](requirements.md), [threat model](threat-model.md) and
[decisions](decisions/).
