import * as cdk from "aws-cdk-lib";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as iam from "aws-cdk-lib/aws-iam";
import * as logs from "aws-cdk-lib/aws-logs";
import * as sns from "aws-cdk-lib/aws-sns";
import * as sns_subs from "aws-cdk-lib/aws-sns-subscriptions";
import * as sfn from "aws-cdk-lib/aws-stepfunctions";
import * as tasks from "aws-cdk-lib/aws-stepfunctions-tasks";
import * as events from "aws-cdk-lib/aws-events";
import * as targets from "aws-cdk-lib/aws-events-targets";
import { Construct } from "constructs";
import { PythonLambda } from "../constructs/python-lambda";
import type { Tables, Buckets, Secrets } from "./storage-stack";

interface ComputeStackProps extends cdk.StackProps {
  appName: string;
  tables: Tables;
  buckets: Buckets;
  secrets: Secrets;
  statusTopic: sns.ITopic;
}

export class ComputeStack extends cdk.Stack {
  public readonly apiHandler: lambda.Function;
  public readonly authHandler: lambda.Function;
  public readonly wsConnectHandler: lambda.Function;
  public readonly wsDisconnectHandler: lambda.Function;
  public readonly wsStatusHandler: lambda.Function;
  public readonly allFunctions: lambda.Function[];
  public readonly stateMachine: sfn.StateMachine;

  constructor(scope: Construct, id: string, props: ComputeStackProps) {
    super(scope, id, props);

    const { appName, tables, buckets, secrets, statusTopic } = props;
    const pkgBase = "../packages";

    // Context-driven configuration — viewers override via cdk.json or
    // `cdk deploy --context KEY=VALUE`. All defaults are safe-empty: the
    // stack synthesizes and deploys, but specific features may degrade
    // until the corresponding context value is provided.
    const ctxVideoDomain = (this.node.tryGetContext("videoDistributionDomain") as string) || "";
    const ctxAgentBrowserId = (this.node.tryGetContext("agentCoreBrowserId") as string) || "";
    const ctxAgentRuntimeArn = (this.node.tryGetContext("agentCoreRuntimeArn") as string) || "";

    const commonEnv: Record<string, string> = {
      DEMO_REQUESTS_TABLE: tables.demoRequests.tableName,
      VIDEO_METADATA_TABLE: tables.videoMetadata.tableName,
      DEMO_SCRIPTS_TABLE: tables.demoScripts.tableName,
      USER_SETTINGS_TABLE: tables.userSettings.tableName,
      WS_CONNECTIONS_TABLE: tables.wsConnections.tableName,
      ANALYSIS_CACHE_TABLE: tables.analysisCache.tableName,
      IDEMPOTENCY_TABLE: tables.idempotency.tableName,
      VIDEOS_BUCKET: buckets.videos.bucketName,
      NARRATION_BUCKET: buckets.narration.bucketName,
      ANALYSIS_CACHE_BUCKET: buckets.analysisCache.bucketName,
      STATUS_TOPIC_ARN: statusTopic.topicArn,
      // VIDEO_DISTRIBUTION_DOMAIN — CloudFront domain for video delivery.
      // Set to the CDN stack's VideoDistributionUrl after first deploy
      // (without the https:// prefix). When empty, list_demos and get_demo
      // return videoUrl as a presigned S3 URL instead of CDN.
      VIDEO_DISTRIBUTION_DOMAIN: ctxVideoDomain,
      // CORS_ALLOWED_ORIGIN — single origin echoed back in API responses.
      // Read from CDK context (``corsAllowedOrigin``); operators set this to
      // the CloudFront app distribution URL after first deploy. Leaving it
      // unset disables cross-origin responses (safe default for same-origin).
      CORS_ALLOWED_ORIGIN: (this.node.tryGetContext("corsAllowedOrigin") as string) || "",
      // SSRF_ALLOWED_HOSTS — comma-separated allowlist for target_url hosts
      // that would otherwise resolve to private/metadata addresses. Empty by
      // default so the validator denies all such hosts.
      SSRF_ALLOWED_HOSTS: (this.node.tryGetContext("ssrfAllowedHosts") as string) || "",
      // API_KEY_HASH_SECRET_ARN — pointer to the SecretsManager secret that
      // holds the SHA-256 of the active API key. Auth-related Lambdas (api
      // handler, auth login, ws connect) load it on cold start. The
      // authorizer Lambda lives in api-stack and gets this env var there.
      API_KEY_HASH_SECRET_ARN: secrets.apiKeyHash.secretArn,
    };

    // API Handler
    const api = new PythonLambda(this, "ApiHandler", {
      functionName: `${appName}-api-handler`,
      description: "REST API handler for all /api/* routes",
      codePath: `${pkgBase}/api`,
      handler: "src.handlers.router.handler",
      memorySize: 512,
      timeout: cdk.Duration.seconds(30),
      environment: commonEnv,
    });
    this.apiHandler = api.function;

    // Auth Handler
    const auth = new PythonLambda(this, "AuthHandler", {
      functionName: `${appName}-auth-handler`,
      description: "Authentication handler",
      codePath: `${pkgBase}/api`,
      handler: "src.handlers.auth_login.handler",
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: commonEnv,
    });
    this.authHandler = auth.function;

    // WebSocket Handlers
    const wsConnect = new PythonLambda(this, "WsConnect", {
      functionName: `${appName}-ws-connect`,
      description: "WebSocket $connect handler",
      codePath: `${pkgBase}/api`,
      handler: "src.handlers.ws_connect.handler",
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: commonEnv,
    });
    this.wsConnectHandler = wsConnect.function;

    const wsDisconnect = new PythonLambda(this, "WsDisconnect", {
      functionName: `${appName}-ws-disconnect`,
      description: "WebSocket $disconnect handler",
      codePath: `${pkgBase}/api`,
      handler: "src.handlers.ws_disconnect.handler",
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: commonEnv,
    });
    this.wsDisconnectHandler = wsDisconnect.function;

    const wsStatus = new PythonLambda(this, "WsStatus", {
      functionName: `${appName}-ws-status`,
      description: "WebSocket statusUpdate handler",
      codePath: `${pkgBase}/api`,
      handler: "src.handlers.ws_status.handler",
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: commonEnv,
    });
    this.wsStatusHandler = wsStatus.function;

    // WS Notifier (SNS → push to WebSocket clients)
    const wsNotifier = new PythonLambda(this, "WsNotifier", {
      functionName: `${appName}-ws-notifier`,
      description: "Push status updates to WebSocket clients",
      codePath: `${pkgBase}/api`,
      handler: "src.handlers.ws_notifier.handler",
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: commonEnv,
    });
    statusTopic.addSubscription(new sns_subs.LambdaSubscription(wsNotifier.function));

    // Website Analyzer
    const analyzer = new PythonLambda(this, "Analyzer", {
      functionName: `${appName}-website-analyzer`,
      description: "Website analysis and feasibility scoring",
      codePath: `${pkgBase}/analyzer`,
      handler: "src.handler.handler",
      memorySize: 1024,
      timeout: cdk.Duration.seconds(90),
      environment: {
        ...commonEnv,
        AGENTCORE_BROWSER_ID: ctxAgentBrowserId,
      },
    });

    // Script Generator
    const scriptGen = new PythonLambda(this, "ScriptGenerator", {
      functionName: `${appName}-script-generator`,
      description: "AI-powered demo script generation",
      codePath: `${pkgBase}/script_generator`,
      handler: "src.handler.handler",
      memorySize: 1024,
      timeout: cdk.Duration.seconds(60),
      environment: commonEnv,
    });

    // Optional FFmpeg Lambda layer for narration audio muxing.
    //
    // The narration Lambda doesn't require a layer: it ships the
    // ``imageio-ffmpeg`` Python package (declared in
    // ``packages/narration/requirements.txt``), which bundles a static
    // ffmpeg binary that the runtime resolves via
    // ``imageio_ffmpeg.get_ffmpeg_exe()``. ``packages/narration/src/post_processor.py``
    // probes ``/opt/bin/ffmpeg`` first, then falls back to the bundled
    // binary, then to PyAV — so it works out of the box.
    //
    // If you already operate an internally-vended ffmpeg layer in your
    // account (e.g. one published from a Brazil-managed package per
    // policy 5.2.2.1), pass its ARN via CDK context to attach it:
    //
    //   cdk deploy ... -c ffmpegLayerArn=arn:aws:lambda:REGION:ACCT:layer:NAME:VER
    //
    // No layer-creation script is shipped here intentionally — pulling
    // ffmpeg directly from a third-party URL is not allowed under
    // Amazon's third-party-dependency policy.
    const ffmpegLayerArn = this.node.tryGetContext("ffmpegLayerArn") as string | undefined;
    const ffmpegLayers: lambda.ILayerVersion[] = [];
    if (ffmpegLayerArn) {
      ffmpegLayers.push(
        lambda.LayerVersion.fromLayerVersionArn(this, "FfmpegLayer", ffmpegLayerArn),
      );
    }

    // Narration Generator
    const narration = new PythonLambda(this, "NarrationGenerator", {
      functionName: `${appName}-narration-generator`,
      description: "Narration audio generation via Polly + video muxing",
      codePath: `${pkgBase}/narration`,
      handler: "src.handler.handler",
      memorySize: 2048,
      timeout: cdk.Duration.minutes(5),
      environment: commonEnv,
      layers: ffmpegLayers.length > 0 ? ffmpegLayers : undefined,
    });

    // --- AgentCore Infrastructure ---
    // IAM execution role for AgentCore Browser (trusted by bedrock-agentcore service)
    const agentCoreBrowserRole = new iam.Role(this, "AgentCoreBrowserRole", {
      roleName: `${appName}-agentcore-browser-role`,
      assumedBy: new iam.ServicePrincipal("bedrock-agentcore.amazonaws.com", {
        conditions: {
          StringEquals: { "aws:SourceAccount": this.account },
          ArnLike: { "aws:SourceArn": `arn:aws:bedrock-agentcore:${this.region}:${this.account}:*` },
        },
      }),
    });
    // Grant the AgentCore role permissions to write recordings to S3 and log to CloudWatch
    agentCoreBrowserRole.addToPolicy(new iam.PolicyStatement({
      actions: [
        "s3:PutObject", "s3:GetObject", "s3:ListBucket",
        "s3:ListMultipartUploadParts", "s3:AbortMultipartUpload",
      ],
      resources: [buckets.videos.bucketArn, `${buckets.videos.bucketArn}/*`],
    }));
    // CloudWatch Logs requires "*" in resource because log groups for new
    // sessions are created on demand by the AgentCore service.
    agentCoreBrowserRole.addToPolicy(new iam.PolicyStatement({
      actions: ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"],
      resources: [
        `arn:aws:logs:${this.region}:${this.account}:log-group:/aws/bedrock-agentcore/*`,
        `arn:aws:logs:${this.region}:${this.account}:log-group:/aws/bedrock-agentcore/*:*`,
      ],
    }));

    // Browser Automation Runtime Invoker — thin Lambda that calls AgentCore Runtime agent
    // The actual browser automation runs on AgentCore Runtime (ECS Fargate) with no timeout limits.
    // AgentCore Browser is created separately via CLI (scripts/setup-agentcore.sh).
    const browserInvoker = new PythonLambda(this, "BrowserAutomation", {
      functionName: `${appName}-browser-automation`,
      description: "Invokes AgentCore Runtime browser agent (thin shim)",
      codePath: `${pkgBase}/browser_automation`,
      handler: "src.runtime_invoker.handler",
      requirementsFile: "requirements-lambda.txt",
      memorySize: 4096,
      timeout: cdk.Duration.minutes(15),
      environment: {
        ...commonEnv,
        AGENTCORE_AGENT_NAME: `${appName}_browser_agent`,
        // AGENTCORE_BROWSER_ID and AGENTCORE_RUNTIME_ARN come from CDK
        // context. Run scripts/setup-agentcore.sh first to create the
        // browser + runtime; the script prints values to set in cdk.json
        // (or pass via --context on cdk deploy). When unset the Lambda
        // falls back to ListAgentRuntimes by name.
        AGENTCORE_BROWSER_ID: ctxAgentBrowserId,
        AGENTCORE_RUNTIME_ARN: ctxAgentRuntimeArn,
      },
    });

    // Grant the invoker Lambda permissions to call AgentCore Runtime.
    // Resource ARN is scoped to runtimes within this account/region — broader
    // than ideal because runtime IDs are not known at synth time, but
    // significantly tighter than the previous "*".
    browserInvoker.function.addToRolePolicy(new iam.PolicyStatement({
      actions: [
        "bedrock-agentcore:InvokeAgentRuntime",
        "bedrock-agentcore:InvokeAgent",
        "bedrock-agentcore:GetAgentRuntime",
        "bedrock-agentcore:ListAgentRuntimes",
      ],
      resources: [
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:runtime/*`,
      ],
    }));

    // -------------------------------------------------------------------------
    // AgentCore Runtime pre-warmer.
    //
    // The AgentCore Runtime data plane enforces a hard 30 s container init
    // ceiling on InvokeAgentRuntime. Our agent ships heavy deps (Playwright,
    // PyAV, ffmpeg helpers) that consistently overshoot that budget on cold
    // starts, producing RuntimeClientError on the first user invocation
    // after the container falls cold. To shield user demos from this cold
    // start, we run a tiny EventBridge-scheduled Lambda that pings the
    // runtime with a {"warmup": true} payload. The agent's `invoke`
    // entrypoint short-circuits warmup payloads before importing executor,
    // so the call returns in <1 s and keeps the container hot.
    // -------------------------------------------------------------------------
    const prewarmer = new PythonLambda(this, "AgentRuntimePrewarmer", {
      functionName: `${appName}-runtime-prewarmer`,
      description: "Periodically pings AgentCore Runtime to keep the container warm",
      codePath: `${pkgBase}/browser_automation`,
      handler: "src.prewarmer_handler.handler",
      requirementsFile: "requirements-lambda.txt",
      memorySize: 256,
      timeout: cdk.Duration.seconds(90),
      environment: {
        AGENTCORE_RUNTIME_ARN: ctxAgentRuntimeArn,
        POWERTOOLS_SERVICE_NAME: `${appName}-runtime-prewarmer`,
        POWERTOOLS_LOG_LEVEL: "INFO",
        POWERTOOLS_METRICS_NAMESPACE: "AVDG",
      },
    });

    prewarmer.function.addToRolePolicy(new iam.PolicyStatement({
      actions: ["bedrock-agentcore:InvokeAgentRuntime"],
      resources: [
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:runtime/*`,
      ],
    }));

    // Fire every 8 minutes. AgentCore container idle eviction is observed
    // empirically in the 15-30 minute range; pinging at half that interval
    // gives us comfortable margin without burning meaningful invocation
    // cost (~5,400 free-tier-eligible invocations/month).
    new events.Rule(this, "AgentRuntimePrewarmSchedule", {
      ruleName: `${appName}-runtime-prewarm`,
      description: "Keep AgentCore Runtime hot — fires every 8 minutes",
      schedule: events.Schedule.rate(cdk.Duration.minutes(8)),
      targets: [new targets.LambdaFunction(prewarmer.function)],
    });

    // Grant analyzer Lambda permissions to use AgentCore Browser for DOM rendering.
    // Sessions are dynamic — scoped to browser resources in this account/region.
    analyzer.function.addToRolePolicy(new iam.PolicyStatement({
      actions: [
        "bedrock-agentcore:CreateBrowserSession",
        "bedrock-agentcore:GetBrowserSession",
        "bedrock-agentcore:DeleteBrowserSession",
        "bedrock-agentcore:ListBrowserSessions",
      ],
      resources: [
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:browser/*`,
        `arn:aws:bedrock-agentcore:${this.region}:${this.account}:browser-session/*`,
      ],
    }));

    // Grant permissions
    const allTables = Object.values(tables);
    const allBuckets = Object.values(buckets);
    const allLambdas = [
      api.function, auth.function,
      wsConnect.function, wsDisconnect.function,
      wsStatus.function, wsNotifier.function, analyzer.function, scriptGen.function,
      narration.function, browserInvoker.function,
    ];

    for (const fn of allLambdas) {
      for (const table of allTables) table.grantReadWriteData(fn);
      for (const bucket of allBuckets) bucket.grantReadWrite(fn);
      statusTopic.grantPublish(fn);
    }

    // Grant read access to the API key hash secret only to Lambdas that
    // need to validate API keys. Other Lambdas have no business reading it.
    for (const fn of [api.function, auth.function, wsConnect.function]) {
      secrets.apiKeyHash.grantRead(fn);
    }

    // Bedrock access for script generator. Resource ARNs are scoped to
    // foundation-model and inference-profile.  Cross-region inference
    // profiles (used by Claude models) dispatch the underlying InvokeModel
    // call to any region in the geo cluster (US: us-east-1, us-east-2,
    // us-west-2), so foundation-model/* must allow all regions even though
    // the inference-profile itself is in this region only.
    scriptGen.function.addToRolePolicy(new iam.PolicyStatement({
      actions: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream", "bedrock:Converse", "bedrock:ConverseStream"],
      resources: [
        `arn:aws:bedrock:*::foundation-model/*`,
        `arn:aws:bedrock:${this.region}:${this.account}:inference-profile/*`,
      ],
    }));

    // Allow API handler to invoke script generator (for regenerate endpoint)
    api.function.addToRolePolicy(new iam.PolicyStatement({
      actions: ["lambda:InvokeFunction"],
      resources: [scriptGen.function.functionArn],
    }));

    // Polly does not support resource-level permissions for SynthesizeSpeech
    // (the action requires "*"). This is a documented service limitation;
    // see https://docs.aws.amazon.com/polly/latest/dg/security_iam_service-with-iam.html
    narration.function.addToRolePolicy(new iam.PolicyStatement({
      actions: ["polly:SynthesizeSpeech"],
      resources: ["*"],
    }));

    // WebSocket management permissions for WS handlers and notifier.
    // Scope to the WebSocket API stage in this region/account; the API ID is
    // not yet known here so we wildcard within those bounds.
    const wsPolicy = new iam.PolicyStatement({
      actions: ["execute-api:ManageConnections"],
      resources: [
        `arn:aws:execute-api:${this.region}:${this.account}:*/*/POST/@connections/*`,
        `arn:aws:execute-api:${this.region}:${this.account}:*/*/GET/@connections/*`,
        `arn:aws:execute-api:${this.region}:${this.account}:*/*/DELETE/@connections/*`,
      ],
    });
    for (const fn of [wsConnect.function, wsDisconnect.function, wsStatus.function, wsNotifier.function]) {
      fn.addToRolePolicy(wsPolicy);
    }

    // Step Functions State Machine
    const updateStatus = (status: string) =>
      new tasks.DynamoUpdateItem(this, `UpdateStatus-${status}`, {
        table: tables.demoRequests,
        key: {
          requestId: tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$.requestId")),
        },
        updateExpression: "SET #s = :status, #u = :updatedAt",
        expressionAttributeNames: {
          "#s": "status",
          "#u": "updatedAt",
        },
        expressionAttributeValues: {
          ":status": tasks.DynamoAttributeValue.fromString(status),
          ":updatedAt": tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$$.State.EnteredTime")),
        },
        resultPath: sfn.JsonPath.DISCARD,
      });

    const analyzeStep = new tasks.LambdaInvoke(this, "AnalyzeWebsite", {
      lambdaFunction: analyzer.function,
      resultPath: "$.analysisResult",
      payloadResponseOnly: true,
    });

    const generateScriptStep = new tasks.LambdaInvoke(this, "GenerateScript", {
      lambdaFunction: scriptGen.function,
      resultPath: "$.scriptResult",
      payloadResponseOnly: true,
    });

    const waitForConfirmation = new sfn.CustomState(this, "WaitForScriptConfirmation", {
      stateJson: {
        Type: "Task",
        Resource: "arn:aws:states:::lambda:invoke.waitForTaskToken",
        Parameters: {
          FunctionName: api.function.functionArn,
          Payload: {
            "requestId.$": "$.requestId",
            "taskToken.$": "$$.Task.Token",
            "action": "storeTaskToken",
          },
        },
        TimeoutSeconds: 86400,
        ResultPath: "$.confirmation",
        Catch: [{
          ErrorEquals: ["States.ALL"],
          ResultPath: "$.error",
          Next: "HandleError",
        }],
      },
    });

    // ExecuteBrowser now invokes the thin shim Lambda which calls AgentCore Runtime
    // No automatic retries — a retry would spawn a duplicate AgentCore browser session.
    const executeBrowser = new tasks.LambdaInvoke(this, "ExecuteBrowser", {
      lambdaFunction: browserInvoker.function,
      resultPath: "$.browserResult",
      payloadResponseOnly: true,
      retryOnServiceExceptions: false,
    });

    const generateNarration = new tasks.LambdaInvoke(this, "GenerateNarration", {
      lambdaFunction: narration.function,
      resultPath: "$.narrationResult",
      payloadResponseOnly: true,
    });

    const successState = new sfn.Succeed(this, "DemoCompleted");

    const handleError = new tasks.DynamoUpdateItem(this, "HandleError", {
      table: tables.demoRequests,
      key: {
        requestId: tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$.requestId")),
      },
      updateExpression: "SET #s = :status, #u = :updatedAt, #e = :errorDetails",
      expressionAttributeNames: {
        "#s": "status",
        "#u": "updatedAt",
        "#e": "errorDetails",
      },
      expressionAttributeValues: {
        ":status": tasks.DynamoAttributeValue.fromString("FAILED"),
        ":updatedAt": tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$$.State.EnteredTime")),
        ":errorDetails": tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$.error.Cause")),
      },
      resultPath: sfn.JsonPath.DISCARD,
    });
    const failState = new sfn.Fail(this, "DemoFailed", { cause: "Demo generation failed" });
    handleError.next(failState);

    const definition = updateStatus("ANALYZING")
      .next(analyzeStep.addCatch(handleError, { resultPath: "$.error" }))
      .next(updateStatus("GENERATING_SCRIPT"))
      .next(generateScriptStep.addCatch(handleError, { resultPath: "$.error" }))
      .next(updateStatus("AWAITING_CONFIRMATION"))
      .next(waitForConfirmation)
      .next(updateStatus("EXECUTING"))
      .next(executeBrowser.addCatch(handleError, { resultPath: "$.error" }))
      .next(updateStatus("GENERATING_NARRATION"))
      .next(generateNarration.addCatch(handleError, { resultPath: "$.error" }))
      .next(
        // COMPLETED step writes videoId so the frontend can derive the video URL.
        // Convention: videos/{requestId}.mp4 — no JSONPath dependency on browserResult.
        new tasks.DynamoUpdateItem(this, "UpdateStatus-COMPLETED", {
          table: tables.demoRequests,
          key: {
            requestId: tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$.requestId")),
          },
          updateExpression: "SET #s = :status, #u = :updatedAt, #v = :videoId, #c = :completedAt",
          expressionAttributeNames: {
            "#s": "status",
            "#u": "updatedAt",
            "#v": "videoId",
            "#c": "completedAt",
          },
          expressionAttributeValues: {
            ":status": tasks.DynamoAttributeValue.fromString("COMPLETED"),
            ":updatedAt": tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$$.State.EnteredTime")),
            ":videoId": tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$.requestId")),
            ":completedAt": tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt("$$.State.EnteredTime")),
          },
          resultPath: sfn.JsonPath.DISCARD,
        }).addCatch(handleError, { resultPath: "$.error" }),
      )
      .next(successState);

    this.stateMachine = new sfn.StateMachine(this, "DemoWorkflow", {
      stateMachineName: `${appName}-demo-workflow`,
      definitionBody: sfn.DefinitionBody.fromChainable(definition),
      timeout: cdk.Duration.hours(2),
      tracingEnabled: true,
      // CloudWatch Logs for the state machine (cdk-nag SF1). Logs all
      // execution events at the ERROR level to keep volume manageable
      // while still surfacing failures.
      logs: {
        destination: new logs.LogGroup(this, "DemoWorkflowLogs", {
          logGroupName: `/aws/vendedlogs/states/${appName}-demo-workflow`,
          retention: logs.RetentionDays.ONE_MONTH,
          removalPolicy: cdk.RemovalPolicy.DESTROY,
        }),
        // ALL captures every state transition. Storage is small for this
        // workflow (one execution per demo, dozens of state transitions
        // each) and the data is invaluable for debugging stuck demos.
        level: sfn.LogLevel.ALL,
        includeExecutionData: false,
      },
    });

    // Grant Step Functions role permission to invoke the API Lambda
    // (needed for the waitForTaskToken CustomState which doesn't auto-grant)
    api.function.grantInvoke(this.stateMachine);

    // Grant Step Functions permission to invoke Lambdas
    api.function.addToRolePolicy(new iam.PolicyStatement({
      actions: ["states:StartExecution"],
      resources: [`arn:aws:states:${this.region}:${this.account}:stateMachine:${appName}-demo-workflow`],
    }));
    api.function.addToRolePolicy(new iam.PolicyStatement({
      actions: ["states:SendTaskSuccess", "states:SendTaskFailure"],
      resources: [
        `arn:aws:states:${this.region}:${this.account}:stateMachine:${appName}-demo-workflow`,
      ],
    }));
    api.function.addEnvironment("STATE_MACHINE_ARN",
      `arn:aws:states:${this.region}:${this.account}:stateMachine:${appName}-demo-workflow`
    );

    this.allFunctions = allLambdas;
  }
}
