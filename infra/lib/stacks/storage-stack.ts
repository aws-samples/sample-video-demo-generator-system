import * as cdk from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as secretsmanager from "aws-cdk-lib/aws-secretsmanager";
import { Construct } from "constructs";

interface StorageStackProps extends cdk.StackProps {
  appName: string;
}

export interface Tables {
  demoRequests: dynamodb.Table;
  videoMetadata: dynamodb.Table;
  demoScripts: dynamodb.Table;
  userSettings: dynamodb.Table;
  wsConnections: dynamodb.Table;
  analysisCache: dynamodb.Table;
  idempotency: dynamodb.Table;
  metrics: dynamodb.Table;
}

export interface Buckets {
  videos: s3.Bucket;
  narration: s3.Bucket;
  analysisCache: s3.Bucket;
  frontend: s3.Bucket;
}

export interface Secrets {
  /**
   * Holds the SHA-256 hash of the active API key (and historic versions for
   * grace-period rotation). Layout:
   *   { "apiKeyHash": "<sha256-hex>", "previousApiKeyHash": "<optional>" }
   *
   * The seed value is provisioned out-of-band via:
   *   aws secretsmanager put-secret-value --secret-id avdg/api-key-hash --secret-string '{"apiKeyHash": "<hex>"}'
   */
  apiKeyHash: secretsmanager.ISecret;
}

export class StorageStack extends cdk.Stack {
  public readonly tables: Tables;
  public readonly buckets: Buckets;
  public readonly secrets: Secrets;

  constructor(scope: Construct, id: string, props: StorageStackProps) {
    super(scope, id, props);

    const { appName } = props;

    // DynamoDB Tables
    const demoRequests = new dynamodb.Table(this, "DemoRequests", {
      tableName: `${appName}-demo-requests`,
      partitionKey: { name: "requestId", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      pointInTimeRecovery: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });
    demoRequests.addGlobalSecondaryIndex({
      indexName: "status-index",
      partitionKey: { name: "status", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "createdAt", type: dynamodb.AttributeType.STRING },
    });
    demoRequests.addGlobalSecondaryIndex({
      indexName: "userId-createdAt-index",
      partitionKey: { name: "userId", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "createdAt", type: dynamodb.AttributeType.STRING },
    });

    const videoMetadata = new dynamodb.Table(this, "VideoMetadata", {
      tableName: `${appName}-video-metadata`,
      partitionKey: { name: "requestId", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      pointInTimeRecovery: true,
      timeToLiveAttribute: "expiresAt",
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    const demoScripts = new dynamodb.Table(this, "DemoScripts", {
      tableName: `${appName}-demo-scripts`,
      partitionKey: { name: "requestId", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    const userSettings = new dynamodb.Table(this, "UserSettings", {
      tableName: `${appName}-user-settings`,
      partitionKey: { name: "userId", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    const wsConnections = new dynamodb.Table(this, "WsConnections", {
      tableName: `${appName}-ws-connections`,
      partitionKey: { name: "connectionId", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: "ttl",
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    wsConnections.addGlobalSecondaryIndex({
      indexName: "requestId-index",
      partitionKey: { name: "requestId", type: dynamodb.AttributeType.STRING },
    });

    const analysisCache = new dynamodb.Table(this, "AnalysisCache", {
      tableName: `${appName}-analysis-cache`,
      partitionKey: { name: "urlHash", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: "expiresAt",
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const idempotency = new dynamodb.Table(this, "Idempotency", {
      tableName: `${appName}-idempotency`,
      partitionKey: { name: "id", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: "expiration",
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const metrics = new dynamodb.Table(this, "Metrics", {
      tableName: `${appName}-metrics`,
      partitionKey: { name: "metricKey", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "timestamp", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    this.tables = { demoRequests, videoMetadata, demoScripts, userSettings, wsConnections, analysisCache, idempotency, metrics };

    // S3 Buckets
    const videos = new s3.Bucket(this, "VideosBucket", {
      bucketName: `${appName}-videos-${this.account}`,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      versioned: true,
      lifecycleRules: [{ expiration: cdk.Duration.days(365) }],
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    const narration = new s3.Bucket(this, "NarrationBucket", {
      bucketName: `${appName}-narration-${this.account}`,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      lifecycleRules: [{ expiration: cdk.Duration.days(30) }],
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    const analysisCacheBucket = new s3.Bucket(this, "AnalysisCacheBucket", {
      bucketName: `${appName}-analysis-cache-${this.account}`,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      lifecycleRules: [{ expiration: cdk.Duration.days(7) }],
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    const frontend = new s3.Bucket(this, "FrontendBucket", {
      bucketName: `${appName}-frontend-${this.account}`,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    this.buckets = { videos, narration, analysisCache: analysisCacheBucket, frontend };

    // Secrets ─────────────────────────────────────────────────────────────
    // API key hash secret. Holds the SHA-256 of the active API key. Lambdas
    // load this on cold start with a short in-memory cache so rotation
    // propagates within minutes without redeploys.
    //
    // RemovalPolicy.RETAIN protects against accidental deletion that would
    // lock everyone out of the API. Operators rotate by calling:
    //   aws secretsmanager put-secret-value --secret-id <arn> --secret-string '{"apiKeyHash":"<new-hex>"}'
    const apiKeyHashSecret = new secretsmanager.Secret(this, "ApiKeyHashSecret", {
      secretName: `${appName}/api-key-hash`,
      description: "SHA-256 hash of the AVDG API key (for authorizer + WS connect)",
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    this.secrets = { apiKeyHash: apiKeyHashSecret };

    new cdk.CfnOutput(this, "ApiKeyHashSecretArn", {
      value: apiKeyHashSecret.secretArn,
      description: "Provision the seed value via aws secretsmanager put-secret-value",
    });
  }
}
