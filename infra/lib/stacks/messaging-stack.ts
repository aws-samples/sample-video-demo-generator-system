import * as cdk from "aws-cdk-lib";
import * as sns from "aws-cdk-lib/aws-sns";
import * as sqs from "aws-cdk-lib/aws-sqs";
import * as subscriptions from "aws-cdk-lib/aws-sns-subscriptions";
import { Construct } from "constructs";

interface MessagingStackProps extends cdk.StackProps {
  appName: string;
}

export class MessagingStack extends cdk.Stack {
  public readonly statusTopic: sns.Topic;
  public readonly completionTopic: sns.Topic;
  public readonly errorTopic: sns.Topic;

  constructor(scope: Construct, id: string, props: MessagingStackProps) {
    super(scope, id, props);

    const { appName } = props;

    // DLQs
    const statusDlq = new sqs.Queue(this, "StatusDLQ", {
      queueName: `${appName}-status-dlq`,
      retentionPeriod: cdk.Duration.days(14),
    });

    const completionDlq = new sqs.Queue(this, "CompletionDLQ", {
      queueName: `${appName}-completion-dlq`,
      retentionPeriod: cdk.Duration.days(14),
    });

    const errorDlq = new sqs.Queue(this, "ErrorDLQ", {
      queueName: `${appName}-error-dlq`,
      retentionPeriod: cdk.Duration.days(14),
    });

    // Topics
    this.statusTopic = new sns.Topic(this, "StatusTopic", {
      topicName: `${appName}-status-updates`,
      displayName: "Demo Status Updates",
    });

    this.completionTopic = new sns.Topic(this, "CompletionTopic", {
      topicName: `${appName}-completion`,
      displayName: "Demo Completion Notifications",
    });

    this.errorTopic = new sns.Topic(this, "ErrorTopic", {
      topicName: `${appName}-errors`,
      displayName: "Demo Error Notifications",
    });

    // Wire DLQs (for future SQS subscribers)
    void statusDlq;
    void completionDlq;
    void errorDlq;
  }
}
