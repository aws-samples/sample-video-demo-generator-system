import * as cdk from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as secretsmanager from "aws-cdk-lib/aws-secretsmanager";
import * as sns from "aws-cdk-lib/aws-sns";
import { ComputeStack } from "../../lib/stacks/compute-stack";

describe("ComputeStack", () => {
  let synthTemplate: Record<string, unknown>;

  beforeAll(() => {
    const app = new cdk.App();

    const deps = new cdk.Stack(app, "Deps");

    const makeTable = (id: string) =>
      new dynamodb.Table(deps, id, {
        partitionKey: { name: "pk", type: dynamodb.AttributeType.STRING },
        billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
        removalPolicy: cdk.RemovalPolicy.DESTROY,
      });

    const makeBucket = (id: string) =>
      new s3.Bucket(deps, id, { removalPolicy: cdk.RemovalPolicy.DESTROY });

    const tables = {
      demoRequests: makeTable("DemoReq"),
      videoMetadata: makeTable("VideoMeta"),
      demoScripts: makeTable("Scripts"),
      userSettings: makeTable("Settings"),
      wsConnections: makeTable("WsConn"),
      analysisCache: makeTable("Cache"),
      idempotency: makeTable("Idempotency"),
      metrics: makeTable("Metrics"),
    };

    const buckets = {
      videos: makeBucket("Videos"),
      narration: makeBucket("Narration"),
      analysisCache: makeBucket("CacheBucket"),
      frontend: makeBucket("Frontend"),
    };

    const statusTopic = new sns.Topic(deps, "StatusTopic");

    const apiKeyHashSecret = new secretsmanager.Secret(deps, "ApiKeyHashSecret");

    const compute = new ComputeStack(app, "TestCompute", {
      appName: "test-app",
      tables,
      buckets,
      secrets: { apiKeyHash: apiKeyHashSecret },
      statusTopic,
    });

    compute.addDependency(deps);

    // Use toJSON to bypass CDK's cyclic dependency checker in assertions
    // The actual deployment handles cross-stack refs via CloudFormation exports
    const assembly = app.synth();
    const stackArtifact = assembly.getStackByName("TestCompute");
    synthTemplate = stackArtifact.template;
  });

  test("creates Lambda functions", () => {
    const resources = synthTemplate.Resources as Record<string, { Type: string }>;
    const lambdas = Object.values(resources).filter(r => r.Type === "AWS::Lambda::Function");
    expect(lambdas.length).toBeGreaterThanOrEqual(5);
  });

  test("Lambda functions use Python 3.12 runtime", () => {
    const resources = synthTemplate.Resources as Record<string, { Type: string; Properties?: { Runtime?: string } }>;
    const pythonLambdas = Object.values(resources).filter(
      r => r.Type === "AWS::Lambda::Function" && r.Properties?.Runtime === "python3.12"
    );
    expect(pythonLambdas.length).toBeGreaterThanOrEqual(1);
  });

  test("creates Step Functions state machine", () => {
    const resources = synthTemplate.Resources as Record<string, { Type: string }>;
    const sfnMachines = Object.values(resources).filter(r => r.Type === "AWS::StepFunctions::StateMachine");
    expect(sfnMachines.length).toBe(1);
  });
});
