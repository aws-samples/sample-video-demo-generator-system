import * as cdk from "aws-cdk-lib";
import * as apigateway from "aws-cdk-lib/aws-apigateway";
import * as apigatewayv2 from "aws-cdk-lib/aws-apigatewayv2";
import * as authorizers from "aws-cdk-lib/aws-apigatewayv2-authorizers";
import * as integrations from "aws-cdk-lib/aws-apigatewayv2-integrations";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as logs from "aws-cdk-lib/aws-logs";
import * as secretsmanager from "aws-cdk-lib/aws-secretsmanager";
import { Construct } from "constructs";
import { PythonLambda } from "../constructs/python-lambda";

interface ApiStackProps extends cdk.StackProps {
  appName: string;
  apiHandler: lambda.Function;
  authHandler: lambda.Function;
  wsConnectHandler: lambda.Function;
  wsDisconnectHandler: lambda.Function;
  wsStatusHandler: lambda.Function;
  /**
   * SHA-256 hash of the API key. The authorizer Lambda fetches this on cold
   * start and caches it briefly so rotation propagates without redeploys.
   */
  apiKeyHashSecret: secretsmanager.ISecret;
  /**
   * Allowed CORS origins. The default is empty (no cross-origin access). After
   * the CDN stack synthesizes, the app deploys the CloudFront URL here so the
   * browser SPA can call the API. Operators can pass extra origins via the
   * ``corsAllowedOrigins`` CDK context value.
   */
  corsAllowedOrigins?: string[];
}

export class ApiStack extends cdk.Stack {
  public readonly restApi: apigateway.RestApi;
  public readonly websocketApi: apigatewayv2.WebSocketApi;
  public readonly authorizerHandler: lambda.Function;

  constructor(scope: Construct, id: string, props: ApiStackProps) {
    super(scope, id, props);

    const { appName, apiHandler, apiKeyHashSecret, wsConnectHandler, wsDisconnectHandler, wsStatusHandler } = props;

    // Resolve allowed CORS origins. Defaults to none (same-origin only) — the
    // CloudFront distribution serves the SPA from the same origin as /api/* so
    // CORS is not strictly required in production. Override via context for
    // local dev or alternate frontends.
    const ctxOrigins = (this.node.tryGetContext("corsAllowedOrigins") as string | string[] | undefined);
    const ctxOriginList = typeof ctxOrigins === "string"
      ? ctxOrigins.split(",").map((s) => s.trim()).filter(Boolean)
      : (ctxOrigins ?? []);
    const corsAllowedOrigins = [...(props.corsAllowedOrigins ?? []), ...ctxOriginList];

    // CORS env vars used by the authorizer Lambda. The API key hash itself
    // lives in Secrets Manager — the Lambda fetches it on cold start.
    const authorizerEnv: Record<string, string> = {
      CORS_ALLOWED_ORIGIN: (this.node.tryGetContext("corsAllowedOrigin") as string) || "",
      API_KEY_HASH_SECRET_ARN: apiKeyHashSecret.secretArn,
    };

    // API Gateway custom authorizer — validates the x-api-key header and
    // populates ``requestContext.authorizer.userId`` for downstream handlers.
    // Defined here in api-stack (not compute-stack) to avoid a cross-stack
    // dependency cycle: the RequestAuthorizer construct creates a
    // Lambda::Permission that references the parent RestApi ARN, which
    // would force compute-stack to import from api-stack while api-stack
    // already imports from compute-stack.
    const authorizerLambda = new PythonLambda(this, "AuthorizerHandler", {
      functionName: `${appName}-authorizer`,
      description: "API Gateway REQUEST authorizer (validates x-api-key)",
      codePath: "../packages/api",
      handler: "src.handlers.authorizer.handler",
      memorySize: 256,
      timeout: cdk.Duration.seconds(5),
      environment: authorizerEnv,
    });
    this.authorizerHandler = authorizerLambda.function;
    apiKeyHashSecret.grantRead(this.authorizerHandler);

    // CloudWatch log groups for API Gateway access logs (cdk-nag APIG1).
    // Both stages stream structured JSON access logs here for retention.
    const restAccessLogGroup = new logs.LogGroup(this, "RestApiAccessLogs", {
      logGroupName: `/aws/apigateway/${appName}-rest-access`,
      retention: logs.RetentionDays.ONE_MONTH,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const wsAccessLogGroup = new logs.LogGroup(this, "WebSocketApiAccessLogs", {
      logGroupName: `/aws/apigateway/${appName}-ws-access`,
      retention: logs.RetentionDays.ONE_MONTH,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // REST API
    this.restApi = new apigateway.RestApi(this, "RestApi", {
      restApiName: `${appName}-api`,
      description: "Autonomous Video Demo Generator REST API",
      deployOptions: {
        stageName: "prod",
        tracingEnabled: true,
        metricsEnabled: true,
        loggingLevel: apigateway.MethodLoggingLevel.INFO,
        throttlingRateLimit: 100,
        throttlingBurstLimit: 200,
        // Stage-level access logging (cdk-nag APIG1).
        accessLogDestination: new apigateway.LogGroupLogDestination(restAccessLogGroup),
        accessLogFormat: apigateway.AccessLogFormat.jsonWithStandardFields({
          caller: true,
          httpMethod: true,
          ip: true,
          protocol: true,
          requestTime: true,
          resourcePath: true,
          responseLength: true,
          status: true,
          user: true,
        }),
      },
      defaultCorsPreflightOptions: {
        // Restrict to known origins. If no origins are configured we allow
        // none — preflight will fail closed rather than emit a wildcard.
        allowOrigins: corsAllowedOrigins.length > 0 ? corsAllowedOrigins : ["https://invalid.example"],
        allowMethods: apigateway.Cors.ALL_METHODS,
        allowHeaders: ["Content-Type", "x-api-key", "Authorization"],
        allowCredentials: true,
      },
    });

    // API Key + Usage Plan (rate limiting per API key, complementary to the
    // request authorizer below).
    const apiKey = this.restApi.addApiKey("ApiKey", {
      apiKeyName: `${appName}-api-key`,
    });

    const usagePlan = this.restApi.addUsagePlan("UsagePlan", {
      name: `${appName}-usage-plan`,
      throttle: { rateLimit: 50, burstLimit: 100 },
      quota: { limit: 10000, period: apigateway.Period.DAY },
    });
    usagePlan.addApiKey(apiKey);
    usagePlan.addApiStage({ stage: this.restApi.deploymentStage });

    // Lambda REQUEST authorizer — validates the x-api-key header and emits a
    // stable userId in the request context. This replaces the previous
    // "anonymous" fallback that caused all callers to share data.
    const authorizer = new apigateway.RequestAuthorizer(this, "ApiKeyAuthorizer", {
      handler: this.authorizerHandler,
      identitySources: [apigateway.IdentitySource.header("x-api-key")],
      // Cache for 5 minutes per (apiKey) — reduces invocation cost while
      // keeping rotation latency reasonable.
      resultsCacheTtl: cdk.Duration.minutes(5),
      authorizerName: `${appName}-api-key-authorizer`,
    });

    // Proxy all /api/* to Lambda, gated by both the Usage Plan API key
    // (throttling) AND the custom authorizer (identity).
    const apiResource = this.restApi.root.addResource("api");
    apiResource.addProxy({
      defaultIntegration: new apigateway.LambdaIntegration(apiHandler),
      anyMethod: true,
      defaultMethodOptions: {
        apiKeyRequired: true,
        authorizationType: apigateway.AuthorizationType.CUSTOM,
        authorizer,
      },
    });

    // WebSocket API. The $connect route uses a WebSocketLambdaAuthorizer
    // bound to the same authorizer Lambda we use for REST: it validates
    // the apiKey query parameter (cdk-nag APIG4). $disconnect and other
    // routes are reachable only from connections that already passed
    // $connect, so they don't need their own authorizer (matches API
    // Gateway WebSocket's standard model).
    const wsAuthorizer = new authorizers.WebSocketLambdaAuthorizer(
      "WsAuthorizer",
      this.authorizerHandler,
      {
        identitySource: ["route.request.querystring.apiKey"],
        authorizerName: `${appName}-ws-api-key-authorizer`,
      },
    );

    this.websocketApi = new apigatewayv2.WebSocketApi(this, "WebSocketApi", {
      apiName: `${appName}-ws-api`,
      connectRouteOptions: {
        integration: new integrations.WebSocketLambdaIntegration("ConnectIntegration", wsConnectHandler),
        authorizer: wsAuthorizer,
      },
      disconnectRouteOptions: {
        integration: new integrations.WebSocketLambdaIntegration("DisconnectIntegration", wsDisconnectHandler),
      },
    });

    this.websocketApi.addRoute("statusUpdate", {
      integration: new integrations.WebSocketLambdaIntegration("StatusIntegration", wsStatusHandler),
    });

    const wsStage = new apigatewayv2.WebSocketStage(this, "WsStage", {
      webSocketApi: this.websocketApi,
      stageName: "prod",
      autoDeploy: true,
    });

    // Stage-level access logging for the WebSocket stage (cdk-nag APIG1).
    // Apigatewayv2's WebSocketStage doesn't expose accessLogSettings via L2
    // props yet; configure via the underlying CfnStage.
    const wsCfnStage = wsStage.node.defaultChild as apigatewayv2.CfnStage;
    wsCfnStage.accessLogSettings = {
      destinationArn: wsAccessLogGroup.logGroupArn,
      format: JSON.stringify({
        requestId: "$context.requestId",
        ip: "$context.identity.sourceIp",
        requestTime: "$context.requestTime",
        eventType: "$context.eventType",
        routeKey: "$context.routeKey",
        status: "$context.status",
        connectionId: "$context.connectionId",
      }),
    };

    // NOTE: WebSocket management permissions are granted in app.ts
    // to avoid cyclic dependency between ApiStack and ComputeStack

    // Outputs
    new cdk.CfnOutput(this, "RestApiUrl", { value: this.restApi.url });
    new cdk.CfnOutput(this, "WebSocketUrl", { value: wsStage.url });
  }
}
