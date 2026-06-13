import * as cdk from "aws-cdk-lib";
import * as cloudwatch from "aws-cdk-lib/aws-cloudwatch";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as apigateway from "aws-cdk-lib/aws-apigateway";
import { Construct } from "constructs";
import type { Tables } from "./storage-stack";

interface MonitoringStackProps extends cdk.StackProps {
  appName: string;
  lambdaFunctions: lambda.Function[];
  restApi: apigateway.RestApi;
  tables: Tables;
}

export class MonitoringStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: MonitoringStackProps) {
    super(scope, id, props);

    const { appName, lambdaFunctions, restApi } = props;

    // Lambda error alarms
    lambdaFunctions.forEach((fn, idx) => {
      new cloudwatch.Alarm(this, `LambdaErrors${idx}`, {
        alarmName: cdk.Fn.join("-", [fn.functionName, "errors"]),
        metric: fn.metricErrors({ period: cdk.Duration.minutes(5) }),
        threshold: 5,
        evaluationPeriods: 2,
        treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
      });
    });

    // API Gateway 5xx alarm
    new cloudwatch.Alarm(this, "Api5xxAlarm", {
      alarmName: `${appName}-api-5xx`,
      metric: restApi.metricServerError({ period: cdk.Duration.minutes(5) }),
      threshold: 10,
      evaluationPeriods: 2,
    });

    // API Gateway latency alarm
    new cloudwatch.Alarm(this, "ApiLatencyAlarm", {
      alarmName: `${appName}-api-latency`,
      metric: restApi.metricLatency({
        period: cdk.Duration.minutes(5),
        statistic: "p99",
      }),
      threshold: 5000,
      evaluationPeriods: 3,
    });

    // Dashboard
    const dashboard = new cloudwatch.Dashboard(this, "Dashboard", {
      dashboardName: `${appName}-overview`,
    });

    dashboard.addWidgets(
      new cloudwatch.GraphWidget({
        title: "API Requests",
        left: [restApi.metricCount({ period: cdk.Duration.minutes(1) })],
        right: [restApi.metricServerError({ period: cdk.Duration.minutes(1) })],
        width: 12,
      }),
      new cloudwatch.GraphWidget({
        title: "API Latency",
        left: [
          restApi.metricLatency({ period: cdk.Duration.minutes(1), statistic: "p50" }),
          restApi.metricLatency({ period: cdk.Duration.minutes(1), statistic: "p99" }),
        ],
        width: 12,
      }),
    );

    // Lambda metrics widgets
    const lambdaWidgets = lambdaFunctions.slice(0, 6).map(
      (fn, idx) =>
        new cloudwatch.GraphWidget({
          title: `Lambda-${idx}`,
          left: [fn.metricInvocations({ period: cdk.Duration.minutes(5) })],
          right: [fn.metricErrors({ period: cdk.Duration.minutes(5) })],
          width: 8,
        }),
    );
    dashboard.addWidgets(...lambdaWidgets);
  }
}
