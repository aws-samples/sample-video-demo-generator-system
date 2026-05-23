import * as cdk from "aws-cdk-lib";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as logs from "aws-cdk-lib/aws-logs";
import { Construct } from "constructs";
import { execSync } from "child_process";
import * as path from "path";
import * as fs from "fs";

export interface PythonLambdaProps {
  functionName: string;
  description: string;
  codePath: string;
  handler: string;
  memorySize?: number;
  timeout?: cdk.Duration;
  environment?: Record<string, string>;
  layers?: lambda.ILayerVersion[];
  reservedConcurrentExecutions?: number;
  /** Override the requirements file name (default: requirements.txt) */
  requirementsFile?: string;
}

/**
 * Reusable Python 3.12 Lambda construct with Powertools, tracing, and structured logging.
 * Uses local bundling (pip install) with Docker as fallback.
 */
export class PythonLambda extends Construct {
  public readonly function: lambda.Function;

  constructor(scope: Construct, id: string, props: PythonLambdaProps) {
    super(scope, id);

    this.function = new lambda.Function(this, "Function", {
      functionName: props.functionName,
      description: props.description,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: props.handler,
      code: lambda.Code.fromAsset(props.codePath, {
        bundling: {
          image: lambda.Runtime.PYTHON_3_12.bundlingImage,
          command: [
            "bash", "-c",
            `pip install -r ${props.requirementsFile ?? "requirements.txt"} -t /asset-output && cp -au . /asset-output`,
          ],
          local: {
            tryBundle(outputDir: string, options: cdk.BundlingOptions): boolean {
              try {
                const absCodePath = path.resolve(props.codePath);
                const reqFileName = props.requirementsFile ?? "requirements.txt";
                const reqFile = path.join(absCodePath, reqFileName);
                if (!fs.existsSync(reqFile)) {
                  console.warn(`No ${reqFileName} found at ${reqFile}, copying source only`);
                  execSync(`cp -r ${absCodePath}/. ${outputDir}/`);
                  return true;
                }
                console.log(`Local bundling: pip install for ${props.functionName}`);
                // Exclude boto3/botocore/s3transfer — already in Lambda runtime (~130MB savings)
                execSync(
                  `python3 -m pip install -r ${reqFileName} -t "${outputDir}" --platform manylinux2014_aarch64 --only-binary=:all: --python-version 3.12 --implementation cp --quiet`,
                  { cwd: absCodePath, stdio: "inherit" },
                );
                // Remove boto3/botocore/s3transfer from output — Lambda runtime provides them
                for (const pkg of ["boto3", "botocore", "s3transfer"]) {
                  execSync(`rm -rf "${outputDir}/${pkg}" "${outputDir}/${pkg}-"*.dist-info`, { stdio: "ignore" });
                }
                // Copy source code on top, excluding tests, caches, and package dirs
                execSync(`rsync -a --exclude='tests' --exclude='__pycache__' --exclude='.pytest_cache' --exclude='package' --exclude='.ruff_cache' "${absCodePath}/" "${outputDir}/"`);
                return true;
              } catch (e) {
                console.warn(`Local bundling failed for ${props.functionName}, falling back to Docker: ${e}`);
                return false;
              }
            },
          },
        },
      }),
      memorySize: props.memorySize ?? 512,
      timeout: props.timeout ?? cdk.Duration.seconds(30),
      tracing: lambda.Tracing.ACTIVE,
      architecture: lambda.Architecture.ARM_64,
      layers: props.layers,
      reservedConcurrentExecutions: props.reservedConcurrentExecutions,
      environment: {
        POWERTOOLS_SERVICE_NAME: props.functionName,
        POWERTOOLS_LOG_LEVEL: "INFO",
        POWERTOOLS_METRICS_NAMESPACE: "AVDG",
        ...props.environment,
      },
      logRetention: logs.RetentionDays.ONE_MONTH,
    });
  }
}
