import * as cdk from "aws-cdk-lib";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as secretsmanager from "aws-cdk-lib/aws-secretsmanager";
import { ApiStack } from "../../lib/stacks/api-stack";

describe("ApiStack", () => {
  let synthTemplate: Record<string, unknown>;

  beforeAll(() => {
    const app = new cdk.App();

    // Create a single stack that contains both the Lambda functions AND the ApiStack resources.
    // We can't use ApiStack directly because it extends cdk.Stack and expects Function props.
    // Instead, create functions in a nested construct within the same stack scope.
    //
    // The trick: create a plain cdk.Stack, put functions in it, then instantiate ApiStack
    // as a SEPARATE stack but with functions created inside ApiStack's own scope.
    //
    // Actually the simplest fix: create functions inside ApiStack's scope using Aspects or
    // by creating a wrapper. But the cleanest: just create one stack for everything.

    // Create a single stack and put functions + API in it
    const stack = new cdk.Stack(app, "AllInOne");

    const makeFn = (id: string) =>
      new lambda.Function(stack, id, {
        runtime: lambda.Runtime.PYTHON_3_12,
        handler: "index.handler",
        code: lambda.Code.fromInline("def handler(e,c): pass"),
      });

    const apiHandler = makeFn("Api");
    const authHandler = makeFn("Auth");
    const wsConnectHandler = makeFn("WsConnect");
    const wsDisconnectHandler = makeFn("WsDisconnect");
    const wsStatusHandler = makeFn("WsStatus");

    // Instantiate ApiStack with functions in the same app — but we need them in the SAME stack.
    // ApiStack extends cdk.Stack, so it IS its own stack. We need to pass functions that live
    // in the same stack. The only way: create functions inside ApiStack after construction.
    //
    // Better approach: just test with a single stack that replicates ApiStack's logic.
    // OR: Use lambda.Function.fromFunctionAttributes to create imported references
    // that don't create cross-stack dependencies.

    const apiStack = new ApiStack(app, "TestApi", {
      appName: "test-app",
      apiHandler: lambda.Function.fromFunctionAttributes(stack, "ImportedApi", {
        functionArn: `arn:aws:lambda:us-east-1:123456789012:function:api`,
        sameEnvironment: false,
      }) as unknown as lambda.Function,
      authHandler: lambda.Function.fromFunctionAttributes(stack, "ImportedAuth", {
        functionArn: `arn:aws:lambda:us-east-1:123456789012:function:auth`,
        sameEnvironment: false,
      }) as unknown as lambda.Function,
      apiKeyHashSecret: secretsmanager.Secret.fromSecretCompleteArn(
        stack,
        "ImportedSecret",
        `arn:aws:secretsmanager:us-east-1:123456789012:secret:test-app/api-key-hash-AbCdEf`,
      ),
      wsConnectHandler: lambda.Function.fromFunctionAttributes(stack, "ImportedWsConnect", {
        functionArn: `arn:aws:lambda:us-east-1:123456789012:function:ws-connect`,
        sameEnvironment: false,
      }) as unknown as lambda.Function,
      wsDisconnectHandler: lambda.Function.fromFunctionAttributes(stack, "ImportedWsDisconnect", {
        functionArn: `arn:aws:lambda:us-east-1:123456789012:function:ws-disconnect`,
        sameEnvironment: false,
      }) as unknown as lambda.Function,
      wsStatusHandler: lambda.Function.fromFunctionAttributes(stack, "ImportedWsStatus", {
        functionArn: `arn:aws:lambda:us-east-1:123456789012:function:ws-status`,
        sameEnvironment: false,
      }) as unknown as lambda.Function,
    });

    const assembly = app.synth();
    const stackArtifact = assembly.getStackByName("TestApi");
    synthTemplate = stackArtifact.template;
  });

  test("creates REST API Gateway", () => {
    const resources = synthTemplate.Resources as Record<string, { Type: string }>;
    const restApis = Object.values(resources).filter(
      (r) => r.Type === "AWS::ApiGateway::RestApi"
    );
    expect(restApis.length).toBe(1);
  });

  test("creates WebSocket API Gateway", () => {
    const resources = synthTemplate.Resources as Record<string, { Type: string }>;
    const wsApis = Object.values(resources).filter(
      (r) => r.Type === "AWS::ApiGatewayV2::Api"
    );
    expect(wsApis.length).toBe(1);
  });

  test("creates API key and usage plan", () => {
    const resources = synthTemplate.Resources as Record<string, { Type: string }>;
    const apiKeys = Object.values(resources).filter(
      (r) => r.Type === "AWS::ApiGateway::ApiKey"
    );
    const usagePlans = Object.values(resources).filter(
      (r) => r.Type === "AWS::ApiGateway::UsagePlan"
    );
    expect(apiKeys.length).toBe(1);
    expect(usagePlans.length).toBe(1);
  });
});
