#!/usr/bin/env node
import "source-map-support/register";
import * as cdk from "aws-cdk-lib";
import { Aspects } from "aws-cdk-lib";
import { AwsSolutionsChecks, NagSuppressions } from "cdk-nag";
import { StorageStack } from "../lib/stacks/storage-stack";
import { SecurityStack } from "../lib/stacks/security-stack";
import { ComputeStack } from "../lib/stacks/compute-stack";
import { ApiStack } from "../lib/stacks/api-stack";
import { CdnStack } from "../lib/stacks/cdn-stack";
import { MessagingStack } from "../lib/stacks/messaging-stack";
import { MonitoringStack } from "../lib/stacks/monitoring-stack";
import { FrontendStack } from "../lib/stacks/frontend-stack";

const app = new cdk.App();

const env = {
  account: app.node.tryGetContext("accountId") || process.env.CDK_DEFAULT_ACCOUNT,
  region: app.node.tryGetContext("region") || "us-east-1",
};

const appName = app.node.tryGetContext("appName") || "avdg";

// Stack deployment order respects dependencies
const storage = new StorageStack(app, `${appName}-storage`, { env, appName });
const security = new SecurityStack(app, `${appName}-security`, { env, appName });
const messaging = new MessagingStack(app, `${appName}-messaging`, { env, appName });

const compute = new ComputeStack(app, `${appName}-compute`, {
  env,
  appName,
  tables: storage.tables,
  buckets: storage.buckets,
  secrets: storage.secrets,
  statusTopic: messaging.statusTopic,
});

const apiStack = new ApiStack(app, `${appName}-api`, {
  env,
  appName,
  apiHandler: compute.apiHandler,
  authHandler: compute.authHandler,
  apiKeyHashSecret: storage.secrets.apiKeyHash,
  wsConnectHandler: compute.wsConnectHandler,
  wsDisconnectHandler: compute.wsDisconnectHandler,
  wsStatusHandler: compute.wsStatusHandler,
});

const cdn = new CdnStack(app, `${appName}-cdn`, {
  env,
  appName,
  restApi: apiStack.restApi,
  frontendBucketArn: storage.buckets.frontend.bucketArn,
  frontendBucketName: storage.buckets.frontend.bucketName,
  videoBucketArn: storage.buckets.videos.bucketArn,
  videoBucketName: storage.buckets.videos.bucketName,
  // Associate the CLOUDFRONT-scoped WAF Web ACL with the app distribution.
  // The rate-limit rule blocks; the managed rule groups run in Count mode
  // (see security-stack.ts) so this cannot break legitimate API traffic.
  webAclArn: security.webAcl.attrArn,
});

const frontend = new FrontendStack(app, `${appName}-frontend`, {
  env,
  appName,
  frontendBucket: storage.buckets.frontend,
  distribution: cdn.appDistribution,
});

new MonitoringStack(app, `${appName}-monitoring`, {
  env,
  appName,
  lambdaFunctions: compute.allFunctions,
  restApi: apiStack.restApi,
  tables: storage.tables,
});

// cdk-nag scan — enable with `NAG_SCAN=1`. The aspect surfaces findings
// during synth; the suppressions below document each finding the
// engineering team has reviewed and accepted.
if (process.env.NAG_SCAN === "1") {
  Aspects.of(app).add(new AwsSolutionsChecks({ verbose: true }));
}

NagSuppressions.addResourceSuppressionsByPath(
  cdn,
  `/${appName}-cdn/AppDistribution/Resource`,
  [
    {
      id: "AwsSolutions-CFR4",
      reason:
        "minimumProtocolVersion=TLS_V1_2_2021 is set in source (see cdn-stack.ts), but cdk-nag flags any distribution that uses the default *.cloudfront.net viewer certificate. Adding a custom domain + ACM certificate is a deployment-time concern — viewers can override after first deploy.",
    },
    {
      id: "AwsSolutions-CFR1",
      reason: "Geo restrictions are a deployment-time business choice; not appropriate to enforce in a sample.",
    },
    {
      id: "AwsSolutions-CFR2",
      reason: `WAFv2 Web ACL (${appName}-security WebACL) is associated with this distribution via webAclId in cdn-stack.ts. cdk-nag may not resolve the cross-stack ARN token during synth.`,
    },
  ],
);
NagSuppressions.addResourceSuppressionsByPath(
  cdn,
  `/${appName}-cdn/VideoDistribution/Resource`,
  [
    {
      id: "AwsSolutions-CFR4",
      reason:
        "minimumProtocolVersion=TLS_V1_2_2021 is set in source; flag is on the default *.cloudfront.net viewer cert (see AppDistribution suppression).",
    },
    {
      id: "AwsSolutions-CFR1",
      reason: "Geo restrictions are a deployment-time business choice.",
    },
    {
      id: "AwsSolutions-CFR2",
      reason: "WAF is intentionally not associated with the video distribution: video objects can exceed the managed rule body-inspection limits, and this distribution serves only OAC-gated, signed-URL video reads. The app distribution (which fronts /api/* and the SPA) carries the Web ACL. Revisit if the video path gains mutating endpoints.",
    },
  ],
);
NagSuppressions.addResourceSuppressionsByPath(
  cdn,
  `/${appName}-cdn/CloudFrontAccessLogs/Resource`,
  [
    {
      id: "AwsSolutions-S1",
      reason: "Server access logging on the access-log bucket itself would create a recursion. The bucket is encrypted, blocks public access, and enforces SSL.",
    },
  ],
);
NagSuppressions.addResourceSuppressionsByPath(
  apiStack,
  `/${appName}-api/WebSocketApi/$disconnect-Route/Resource`,
  [
    {
      id: "AwsSolutions-APIG4",
      reason:
        "The $disconnect route is only reachable from connections that already passed the authorizer on $connect. Adding a separate authorizer is redundant per API Gateway WebSocket's standard model.",
    },
  ],
);
NagSuppressions.addResourceSuppressionsByPath(
  apiStack,
  `/${appName}-api/WebSocketApi/statusUpdate-Route/Resource`,
  [
    {
      id: "AwsSolutions-APIG4",
      reason:
        "Custom WebSocket routes (statusUpdate) are reachable only from authenticated connections established via $connect. Adding a separate authorizer is redundant.",
    },
  ],
);
NagSuppressions.addResourceSuppressionsByPath(
  apiStack,
  `/${appName}-api/RestApi/Resource`,
  [
    {
      id: "AwsSolutions-APIG2",
      reason: "Request validation is performed in handlers via Pydantic models (see CreateDemoRequest, LoginRequest, etc.). API Gateway-level validation would duplicate the schema definitions.",
    },
    {
      id: "AwsSolutions-APIG3",
      reason: `WAFv2 is attached to the CloudFront distribution that fronts this REST API (see ${appName}-security WebACL); requests reach API Gateway only through CloudFront.`,
    },
  ],
);
NagSuppressions.addResourceSuppressionsByPath(
  apiStack,
  `/${appName}-api/RestApi/Default/api/{proxy+}/ANY/Resource`,
  [
    {
      id: "AwsSolutions-COG4",
      reason: `Authentication uses a custom Lambda authorizer (${appName}-authorizer) instead of Cognito user pools.`,
    },
  ],
);

NagSuppressions.addResourceSuppressionsByPath(
  apiStack,
  `/${appName}-api/RestApi/DeploymentStage.prod/Resource`,
  [
    {
      id: "AwsSolutions-APIG3",
      reason: "WAFv2 is attached to the CloudFront distribution that fronts this REST API stage; requests reach API Gateway only through CloudFront.",
    },
  ],
);

// -----------------------------------------------------------------------------
// Stack-level suppressions for findings the engineering team has reviewed and
// accepted as appropriate for a public sample. Each block documents the
// rationale so future maintainers can see why the finding was waived.
// -----------------------------------------------------------------------------

// Storage stack — buckets, tables, and the API key secret.
NagSuppressions.addStackSuppressions(storage, [
  {
    id: "AwsSolutions-S1",
    reason:
      "Server access logging adds operational complexity (a second log bucket, lifecycle policies, retention controls) that is out of scope for a sample. CloudTrail data events provide an equivalent audit trail for adopters who need it; documented in SECURITY-NOTES.md.",
  },
  {
    id: "AwsSolutions-DDB3",
    reason:
      "DynamoDB Point-in-Time Recovery is not enabled on the transient/cache tables (DemoScripts, UserSettings, WsConnections, AnalysisCache, Idempotency, Metrics). Adopters who run this in production should enable PITR via cdk.json context — documented in SECURITY-NOTES.md.",
  },
  {
    id: "AwsSolutions-SMG4",
    reason:
      "Automatic rotation on the API-key-hash secret is not configured. The hash is generated once at bootstrap and the underlying key can be rotated by re-running scripts/bootstrap.sh; rotation is an operational concern outside the scope of a sample.",
  },
]);

// Messaging stack — internal-only DLQs and SNS topics.
NagSuppressions.addStackSuppressions(messaging, [
  {
    id: "AwsSolutions-SQS3",
    reason:
      "StatusDLQ, CompletionDLQ, and ErrorDLQ are themselves dead-letter queues for the primary topics; they do not need a further DLQ.",
  },
  {
    id: "AwsSolutions-SQS4",
    reason:
      "The DLQs are accessed only by SNS subscriptions and the operator (via console). They do not have a public-facing path that requires SSL-only enforcement at the queue level; encryption-in-transit is enforced by the IAM principals that read from them.",
  },
  {
    id: "AwsSolutions-SNS3",
    reason:
      "StatusTopic, CompletionTopic, and ErrorTopic are internal-only and consumed exclusively by Lambda subscriptions. There is no externally addressable subscription endpoint that would require SSL-only enforcement at the topic level.",
  },
]);

// Compute stack — Lambdas, helper roles, Step Functions.
NagSuppressions.addStackSuppressions(compute, [
  {
    id: "AwsSolutions-L1",
    reason:
      "Project Lambdas use Python 3.12, which is the latest supported runtime for our use case. cdk-nag flags any non-most-recent runtime; we explicitly pinned to 3.12 to align with the AWS SDK + Lambda Powertools versions we test against.",
  },
  {
    id: "AwsSolutions-IAM4",
    reason:
      "AWSLambdaBasicExecutionRole and equivalent service-managed policies are attached by CDK's PythonFunction / log-retention helper; replacing them with custom inline policies would duplicate the AWS-maintained policy without functional benefit.",
  },
  {
    id: "AwsSolutions-IAM5",
    reason:
      "Wildcard permissions in this stack fall into two categories: (1) CDK framework helpers (LogRetention*, Custom::*, OverflowPolicy*) that we do not author; and (2) intentional broad scopes for cross-resource patterns where the wildcard is bounded to a specific service action set (e.g. logs:*, xray:Put*, bedrock:InvokeModel on foundation-model/*). See SECURITY-NOTES.md for the per-role analysis.",
  },
]);

// API stack — REST + WebSocket API Gateway, authorizer Lambda.
NagSuppressions.addStackSuppressions(apiStack, [
  {
    id: "AwsSolutions-L1",
    reason:
      "AuthorizerHandler uses Python 3.12 (latest stable runtime aligned with Lambda Powertools). LogRetention helper is CDK-managed.",
  },
  {
    id: "AwsSolutions-IAM4",
    reason:
      "API Gateway CloudWatchRole and the LogRetention helper rely on AWS-managed policies (AmazonAPIGatewayPushToCloudWatchLogs, AWSLambdaBasicExecutionRole). These are CDK-injected and replacing them adds no security benefit.",
  },
  {
    id: "AwsSolutions-IAM5",
    reason:
      "AuthorizerHandler's default policy contains the standard Lambda execution wildcards (logs:*, xray:Put*); LogRetention helper wildcards are CDK framework internals.",
  },
]);

// Frontend stack — CDK BucketDeployment custom resource.
NagSuppressions.addStackSuppressions(frontend, [
  {
    id: "AwsSolutions-L1",
    reason: "Custom::CDKBucketDeployment is a CDK-managed custom resource; runtime is controlled by aws-cdk-lib.",
  },
  {
    id: "AwsSolutions-IAM4",
    reason: "AWSLambdaBasicExecutionRole on the BucketDeployment helper is CDK-managed.",
  },
  {
    id: "AwsSolutions-IAM5",
    reason: "BucketDeployment helper requires s3:* on the destination bucket and ARNs of the staging asset bucket; wildcards are scoped to those bucket ARNs by CDK.",
  },
]);

app.synth();
