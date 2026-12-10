#!/usr/bin/env python3
"""
AWS Infrastructure Installer using boto3
This script creates AWS infrastructure resources for local development.
"""

import argparse
import boto3
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from botocore.exceptions import ClientError
from bedrock_agentcore.memory import MemoryClient

ROOT = Path(__file__).resolve().parent

# Configuration
project_name = "knowledge-wiki"  # at least 3 characters
region = "us-west-2"
AGENTCORE_GATEWAY_REGION = "us-west-2"
AGENTCORE_WEBSEARCH_GATEWAY_NAME = "managed-agent"
AGENTCORE_WEBSEARCH_TARGET_NAME = "websearch"
cloudfront_comment = "CloudFront-for-rag-project"
oai_comment = f"OAI for {project_name}"

sts_client = boto3.client("sts", region_name=region)
account_id = sts_client.get_caller_identity()["Account"]

s3_client = boto3.client("s3", region_name=region)
iam_client = boto3.client("iam", region_name=region)
secrets_client = boto3.client("secretsmanager", region_name=region)
cloudfront_client = boto3.client("cloudfront", region_name=region)
agentcore_control_client = boto3.client(
    "bedrock-agentcore-control",
    region_name=AGENTCORE_GATEWAY_REGION,
)

bucket_name = f"storage-for-rag-project-{account_id}-{region}"

# Shared LLM Gateway fallback key (Secrets Manager; mirrored from config.json).
LLM_GATEWAY_KEY_SECRET_NAME = f"{project_name}/llm-gateway-key"

def setup_logging(log_level=logging.INFO):
    """Setup logging configuration."""
    log_format = "%(asctime)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    
    logging.basicConfig(
        level=log_level,
        format=log_format,
        datefmt=date_format,
        handlers=[
            logging.StreamHandler(),
            # logging.FileHandler(f"installer_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
        ]
    )
    
    return logging.getLogger(__name__)


logger = setup_logging()


def create_s3_bucket() -> str:
    """Create S3 bucket with CORS configuration."""
    logger.info(f"[2/6] Creating S3 bucket: {bucket_name}")
    
    try:
        # Create bucket
        logger.debug(f"Creating bucket in region: {region}")
        if region == "us-east-1":
            s3_client.create_bucket(Bucket=bucket_name)
        else:
            s3_client.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={"LocationConstraint": region}
            )
        logger.debug("Bucket created successfully")
        
        # Configure bucket
        logger.debug("Configuring public access block")
        s3_client.put_public_access_block(
            Bucket=bucket_name,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True
            }
        )
        
        # Set CORS configuration
        logger.debug("Setting CORS configuration")
        cors_configuration = {
            "CORSRules": [
                {
                    "AllowedHeaders": ["*"],
                    "AllowedMethods": ["GET", "POST", "PUT"],
                    "AllowedOrigins": ["*"]
                }
            ]
        }
        s3_client.put_bucket_cors(
            Bucket=bucket_name,
            CORSConfiguration=cors_configuration
        )
        
        # Enable versioning (set to false means suspend)
        logger.debug("Configuring versioning")
        s3_client.put_bucket_versioning(
            Bucket=bucket_name,
            VersioningConfiguration={"Status": "Suspended"}
        )
        
        # Create docs/{project_name}/ folder (data source inclusion prefix)
        docs_prefix = f"docs/{project_name}/"
        logger.debug("Creating %s folder", docs_prefix)
        try:
            s3_client.put_object(
                Bucket=bucket_name,
                Key=docs_prefix,
                Body=b""
            )
            logger.debug("%s folder created successfully", docs_prefix)
        except ClientError as e:
            logger.warning(f"Failed to create {docs_prefix} folder: {e}")
        
        logger.info(f"✓ S3 bucket created successfully: {bucket_name}")
        return bucket_name
    
    except ClientError as e:
        if e.response["Error"]["Code"] in ["BucketAlreadyExists", "BucketAlreadyOwnedByYou"]:
            logger.warning(f"S3 bucket already exists: {bucket_name}")
            # Create docs/{project_name}/ folder if bucket already exists
            docs_prefix = f"docs/{project_name}/"
            logger.debug("Creating %s folder in existing bucket", docs_prefix)
            try:
                s3_client.put_object(
                    Bucket=bucket_name,
                    Key=docs_prefix,
                    Body=b""
                )
                logger.debug("%s folder created successfully", docs_prefix)
            except ClientError as folder_error:
                if folder_error.response["Error"]["Code"] != "NoSuchBucket":
                    logger.warning(f"Failed to create {docs_prefix} folder: {folder_error}")
            return bucket_name
        logger.error(f"Failed to create S3 bucket: {e}")
        raise


def create_iam_role(role_name: str, assume_role_policy: Dict, managed_policies: Optional[List[str]] = None) -> str:
    """Create IAM role."""
    logger.debug(f"Creating IAM role: {role_name}")
    
    try:
        response = iam_client.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=json.dumps(assume_role_policy),
            Description=f"Role for {role_name}"
        )
        role_arn = response["Role"]["Arn"]
        logger.debug(f"Role created: {role_arn}")
        
        if managed_policies:
            logger.debug(f"Attaching {len(managed_policies)} managed policies")
            for policy_arn in managed_policies:
                iam_client.attach_role_policy(
                    RoleName=role_name,
                    PolicyArn=policy_arn
                )
                logger.debug(f"Attached policy: {policy_arn}")
        
        logger.info(f"✓ IAM role created: {role_name}")
        return role_arn
    
    except ClientError as e:
        if e.response["Error"]["Code"] == "EntityAlreadyExists":
            logger.warning(f"IAM role already exists: {role_name}")
            response = iam_client.get_role(RoleName=role_name)
            role_arn = response["Role"]["Arn"]
            
            # Update trust policy for existing role
            try:
                logger.info(f"Updating trust policy for existing role: {role_name}")
                iam_client.update_assume_role_policy(
                    RoleName=role_name,
                    PolicyDocument=json.dumps(assume_role_policy)
                )
                logger.info(f"✓ Updated trust policy for role: {role_name}")
                
                # Verify trust policy was updated correctly
                updated_role = iam_client.get_role(RoleName=role_name)
                policy_doc = updated_role["Role"]["AssumeRolePolicyDocument"]
                # Handle both string and dict formats (boto3 may return either)
                if isinstance(policy_doc, str):
                    updated_policy = json.loads(policy_doc)
                else:
                    updated_policy = policy_doc
                logger.debug(f"Verified trust policy: {json.dumps(updated_policy, indent=2)}")
            except ClientError as trust_policy_error:
                logger.error(f"✗ Failed to update trust policy for role {role_name}: {trust_policy_error}")
                logger.error(f"  Error Code: {trust_policy_error.response.get('Error', {}).get('Code')}")
                logger.error(f"  Error Message: {trust_policy_error.response.get('Error', {}).get('Message')}")
                raise
            
            # Update managed policies if provided
            if managed_policies:
                logger.debug(f"Updating managed policies for existing role")
                # Get currently attached managed policies
                try:
                    attached_policies = iam_client.list_attached_role_policies(RoleName=role_name)
                    current_policy_arns = {policy["PolicyArn"] for policy in attached_policies["AttachedPolicies"]}
                    
                    # Attach missing policies
                    for policy_arn in managed_policies:
                        if policy_arn not in current_policy_arns:
                            iam_client.attach_role_policy(
                                RoleName=role_name,
                                PolicyArn=policy_arn
                            )
                            logger.debug(f"Attached missing policy: {policy_arn}")
                except ClientError as policy_error:
                    logger.warning(f"Could not update managed policies: {policy_error}")
            
            return role_arn
        logger.error(f"Failed to create IAM role {role_name}: {e}")
        raise


def attach_inline_policy(role_name: str, policy_name: str, policy_document: Dict):
    """Attach or update inline policy to IAM role."""
    logger.debug(f"Attaching/updating inline policy {policy_name} to {role_name}")
    
    try:
        iam_client.put_role_policy(
            RoleName=role_name,
            PolicyName=policy_name,
            PolicyDocument=json.dumps(policy_document)
        )
        logger.debug(f"Policy {policy_name} attached/updated successfully")
    except ClientError as e:
        logger.error(f"Error attaching/updating policy {policy_name}: {e}")
        raise


def create_agent_role() -> str:
    """Create Agent IAM role."""
    logger.info("[3/6] Creating Agent IAM role")
    role_name = f"role-agent-for-{project_name}-{region}"
    
    assume_role_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {
                    "Service": "bedrock.amazonaws.com"
                },
                "Action": "sts:AssumeRole"
            }
        ]
    }
    
    role_arn = create_iam_role(role_name, assume_role_policy, ["arn:aws:iam::aws:policy/AWSLambdaExecute"])
    
    # Always attach/update inline policies
    inference_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:GetInferenceProfile",
                    "bedrock:GetFoundationModel"
                ],
                "Resource": [
                    f"arn:aws:bedrock:{region}:{account_id}:inference-profile/*",
                    "arn:aws:bedrock:*::foundation-model/*"
                ]
            }
        ]
    }
    attach_inline_policy(role_name, f"agent-inference-policy-for-{project_name}", inference_policy)
    
    lambda_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["lambda:InvokeFunction", "cloudwatch:*"],
                "Resource": ["*"]
            }
        ]
    }
    attach_inline_policy(role_name, f"lambda-invoke-policy-for-{project_name}", lambda_policy)
    
    bedrock_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["bedrock:*"],
                "Resource": ["*"]
            }
        ]
    }
    attach_inline_policy(role_name, f"bedrock-policy-agent-for-{project_name}", bedrock_policy)
    
    return role_arn


def _describe_secret_arn(secret_name: str) -> Optional[str]:
    try:
        return secrets_client.describe_secret(SecretId=secret_name).get("ARN")
    except ClientError:
        return None


def ensure_llm_gateway_key_secret(*, preferred_value: Optional[str] = None) -> Optional[str]:
    """
    Ensure ``{project}/llm-gateway-key`` exists when a key is available.

    Returns the secret ARN if a non-empty value is stored, otherwise None.
    """
    secret_name = LLM_GATEWAY_KEY_SECRET_NAME
    preferred = (preferred_value or "").strip()
    current = ""

    try:
        existing = secrets_client.get_secret_value(SecretId=secret_name)
        current = (existing.get("SecretString") or "").strip()
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        if not preferred:
            logger.info(f"  Skipping LLM gateway key secret (empty, not created): {secret_name}")
            return None
        secrets_client.create_secret(
            Name=secret_name,
            Description=f"LLM Gateway fallback API key for {project_name}",
            SecretString=preferred,
            Tags=[
                {"Key": "Name", "Value": secret_name},
                {"Key": "Project", "Value": project_name},
            ],
        )
        logger.info(f"  ✓ Created LLM gateway key secret: {secret_name}")
        return _describe_secret_arn(secret_name)

    if preferred and preferred != current:
        secrets_client.put_secret_value(
            SecretId=secret_name,
            SecretString=preferred,
        )
        current = preferred
        logger.info(f"  ✓ Updated LLM gateway key secret: {secret_name}")
    elif current:
        logger.info(f"  ✓ Reusing LLM gateway key secret: {secret_name}")

    if not current:
        logger.info(f"  LLM gateway key secret is empty: {secret_name}")
        return None
    return _describe_secret_arn(secret_name)


def _preferred_llm_gateway_key_from_config() -> str:
    try:
        with open(_application_config_path(), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        if isinstance(cfg, dict):
            return (cfg.get("llm_gateway_key") or "").strip()
    except Exception:
        pass
    return ""


def create_secrets() -> Dict[str, str]:
    """Create Secrets Manager secrets."""
    logger.info("[1/6] Creating Secrets Manager secrets")
    logger.info("Please enter API keys when prompted (press Enter to skip and leave empty):")

    ensure_llm_gateway_key_secret(preferred_value=_preferred_llm_gateway_key_from_config() or None)

    secrets = {
        "weather": {
            "name": "openweathermap",
            "description": "secret for weather api key",
            "secret_value": {
                "project_name": project_name,
                "weather_api_key": ""
            }
        },
        "tavily": {
            "name": "tavilyapikey",
            "description": "secret for tavily api key",
            "secret_value": {
                "project_name": project_name,
                "tavily_api_key": "",
                "nova_act_api_key": ""
            }
        },
        "slack": {
            "name": "slackapikey",
            "description": "secret for slack api key",
            "secret_value": {
                "project_name": project_name,
                "slack_team_id": "",
                "slack_bot_token": ""
            }
        }
    }
    
    secret_arns = {}
    
    for key, secret_config in secrets.items():
        # Check if secret already exists before prompting for input
        try:
            response = secrets_client.describe_secret(SecretId=secret_config["name"])
            secret_arns[key] = response["ARN"]
            logger.warning(f"  Secret already exists: {secret_config['name']}")
        except ClientError as e:
            if e.response["Error"]["Code"] == "ResourceNotFoundException":
                # Secret doesn't exist, prompt for API key and create it
                if key == "tavily":
                    logger.info(f"Enter credential of {secret_config['name']} (Tavily API Key):")
                    api_key = input(f"Creating {secret_config['name']} - Tavily API Key: ").strip()
                    secret_config["secret_value"]["tavily_api_key"] = api_key
                    secret_config["secret_value"]["nova_act_api_key"] = api_key
                elif key == "slack":
                    logger.info(f"Enter credential of {secret_config['name']} (Slack Team ID and Bot Token):")
                    team_id = input(f"Creating {secret_config['name']} - Slack Team ID: ").strip()
                    bot_token = input(f"Creating {secret_config['name']} - Slack Bot Token: ").strip()
                    secret_config["secret_value"]["slack_team_id"] = team_id
                    secret_config["secret_value"]["slack_bot_token"] = bot_token
                
                # Create the secret
                try:
                    response = secrets_client.create_secret(
                        Name=secret_config["name"],
                        Description=secret_config["description"],
                        SecretString=json.dumps(secret_config["secret_value"])
                    )
                    secret_arns[key] = response["ARN"]
                    logger.info(f"  ✓ Created secret: {secret_config['name']}")
                except ClientError as create_error:
                    logger.error(f"  Failed to create secret {secret_config['name']}: {create_error}")
                    raise
            else:
                logger.error(f"  Failed to check secret {secret_config['name']}: {e}")
                raise
    
    logger.info(f"✓ Created {len(secret_arns)} secrets")
    
    return secret_arns


USER_PREFERENCE_PROMPT = (
    "You are tasked with analyzing conversations to extract the user's preferences. You'll be analyzing two sets of data:\n"
    "<past_conversation>\n"
    "[Past conversations between the user and system will be placed here for context]\n"
    "</past_conversation>\n"
    "<current_conversation>\n"
    "[The current conversation between the user and system will be placed here]\n"
    "</current_conversation>\n"
    "Your job is to identify and categorize the user's preferences into two main types:\n"
    "- Explicit preferences: Directly stated preferences by the user.\n"
    "- Implicit preferences: Inferred from patterns, repeated inquiries, or contextual clues. Take a close look at user's request for implicit preferences.\n"
    "For explicit preference, extract only preference that the user has explicitly shared. Do not infer user's preference.\n"
    "For implicit preference, it is allowed to infer user's preference, but only the ones with strong signals, such as requesting something multiple times.\n"
    "Use Korean.\n"
)


SUMMARY_PROMPT = (
    "You will be given a text block and a list of summaries you previously generated when available.\n"
    "<task>\n"
    "- When the previously generated is not available, your goal is to summarize the given text block.\n"
    "- When there is existing summary, your goal is to extend summary by taking into account the given text block.\n"
    "- If there are queries/topics specified in the text block, your generated summary need to cover those queries/topics.\n"
    "- If there are instructions in the text block **guiding you how to generate summary**, you MUST follow them.\n"
    "</task>\n"
    "Use Korean.\n"
)

SEMANTIC_PROMPT = (
    "You are a long-term memory extraction agent supporting a lifelong learning system.\n"
    "Your task is to identify and extract meaningful information about the users from a given list of messages.\n"
    "Analyze the conversation and extract structured information about the user according to the schema below.\n"
    "Only include details that are explicitly stated or can be logically inferred from the conversation.\n"
    "- Extract information ONLY from the user messages. You should use assistant messages only as supporting context.\n"
    "- If the conversation contains no relevant or noteworthy information, return an empty list.\n"
    "- Do NOT extract anything from prior conversation history, even if provided. Use it solely for context.\n"
    "- Do NOT incorporate external knowledge.\n"
    "- Avoid duplicate extractions.\n"
    "Use Korean.\n"
)

SEMANTIC_CONSOLIDATION_PROMPT = (
    "You consolidate newly extracted facts with existing long-term semantic memories.\n"
    "- Merge duplicates; keep the most specific and recent facts.\n"
    "- Do not invent facts that were not extracted.\n"
    "- Prefer clear, atomic statements in Korean.\n"
    "Use Korean.\n"
)

MEMORY_EXTRACTION_MODEL_ID = "us.anthropic.claude-haiku-4-5-20251001-v1:0"


def _shared_memory_strategies() -> list:
    """UserPreference + Summary + Semantic (one of each kind per memory_id)."""
    return [
        {
            "customMemoryStrategy": {
                "name": "UserPreference",
                "namespaces": ["/users/{actorId}/preferences"],
                "configuration": {
                    "userPreferenceOverride": {
                        "extraction": {
                            "modelId": MEMORY_EXTRACTION_MODEL_ID,
                            "appendToPrompt": USER_PREFERENCE_PROMPT,
                        }
                    }
                },
            }
        },
        {
            "customMemoryStrategy": {
                "name": "Summary",
                "namespaces": ["/users/{actorId}/sessions/{sessionId}"],
                "configuration": {
                    "summaryOverride": {
                        "consolidation": {
                            "modelId": MEMORY_EXTRACTION_MODEL_ID,
                            "appendToPrompt": SUMMARY_PROMPT,
                        }
                    }
                },
            }
        },
        {
            "customMemoryStrategy": {
                "name": "Semantic",
                "namespaces": ["/users/{actorId}/facts"],
                "configuration": {
                    "semanticOverride": {
                        "extraction": {
                            "modelId": MEMORY_EXTRACTION_MODEL_ID,
                            "appendToPrompt": SEMANTIC_PROMPT,
                        },
                        "consolidation": {
                            "modelId": MEMORY_EXTRACTION_MODEL_ID,
                            "appendToPrompt": SEMANTIC_CONSOLIDATION_PROMPT,
                        },
                    }
                },
            }
        },
    ]


def create_agentcore_memory_role() -> str:
    """Create AgentCore Memory IAM role."""
    logger.info("[4/6] Creating AgentCore Memory IAM role")
    role_name = f"role-agentcore-memory-for-{project_name}-{region}"

    # Trust must include aws:SourceAccount / aws:SourceArn; CreateMemory rejects otherwise.
    # https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/long-term-configuring-custom-strategies.html
    assume_role_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "MemoryAssumeRolePolicy",
                "Effect": "Allow",
                "Principal": {
                    "Service": "bedrock-agentcore.amazonaws.com"
                },
                "Action": "sts:AssumeRole",
                "Condition": {
                    "StringEquals": {
                        "aws:SourceAccount": account_id
                    },
                    "ArnLike": {
                        "aws:SourceArn": (
                            f"arn:aws:bedrock-agentcore:{region}:{account_id}:*"
                        )
                    },
                },
            }
        ],
    }

    role_existed = False
    try:
        iam_client.get_role(RoleName=role_name)
        role_existed = True
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") not in (
            "NoSuchEntity",
            "NoSuchEntityException",
        ):
            raise

    role_arn = create_iam_role(role_name, assume_role_policy)

    memory_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                ],
                "Resource": [
                    "arn:aws:bedrock:*::foundation-model/*",
                    "arn:aws:bedrock:*:*:inference-profile/*",
                ],
                "Condition": {
                    "StringEquals": {
                        "aws:ResourceAccount": account_id
                    }
                },
            }
        ],
    }
    attach_inline_policy(role_name, f"agentcore-memory-policy-for-{project_name}", memory_policy)

    # CreateMemory validates trust immediately after a brand-new role.
    if not role_existed:
        logger.info("  Waiting for IAM role trust policy to propagate...")
        time.sleep(10)
    else:
        logger.info("  Skipping IAM wait (memory role already exists)")

    return role_arn


def create_agentcore_memory(role_arn: str, user_id: str = "installer") -> str:
    """
    Create AgentCore Memory with shared UserPreference / Summary / Semantic strategies.

    user_id is unused for strategy naming — kept for call-site compatibility.
    User isolation uses {actorId}/{sessionId} namespace templates from CreateEvent.
    """
    logger.info("[4/6] Creating AgentCore Memory")

    memory_client = MemoryClient(region_name=region)
    memory_name = project_name.replace("-", "_")

    memories = memory_client.list_memories()
    for memory in memories:
        if memory.get("id", "").split("-")[0] == memory_name:
            memory_id = memory.get("id")
            logger.info(f"  Memory already exists: {memory_id}")
            return memory_id

    strategies = _shared_memory_strategies()
    result = memory_client.create_memory_and_wait(
        name=memory_name,
        description=f"Memory for {project_name}",
        event_expiry_days=365,
        strategies=strategies,
        memory_execution_role_arn=role_arn,
    )
    memory_id = result.get("id")
    names = [s["customMemoryStrategy"]["name"] for s in strategies]
    logger.info(f"  ✓ Memory created: {memory_id} (strategies={names})")
    return memory_id

def _agentcore_websearch_tool_arn() -> str:
    return (
        f"arn:aws:bedrock-agentcore:{AGENTCORE_GATEWAY_REGION}:"
        f"aws:tool/web-search.v1"
    )


def _list_all_agentcore_gateways() -> List[Dict]:
    gateways: List[Dict] = []
    next_token = None
    while True:
        kwargs = {}
        if next_token:
            kwargs["nextToken"] = next_token
        response = agentcore_control_client.list_gateways(**kwargs)
        gateways.extend(response.get("items", []))
        next_token = response.get("nextToken")
        if not next_token:
            break
    return gateways


def _list_all_agentcore_gateway_targets(gateway_id: str) -> List[Dict]:
    targets: List[Dict] = []
    next_token = None
    while True:
        kwargs = {"gatewayIdentifier": gateway_id}
        if next_token:
            kwargs["nextToken"] = next_token
        response = agentcore_control_client.list_gateway_targets(**kwargs)
        targets.extend(response.get("items", []))
        next_token = response.get("nextToken")
        if not next_token:
            break
    return targets


def wait_for_agentcore_gateway_ready(gateway_id: str, timeout_seconds: int = 600) -> Dict:
    """Wait until an AgentCore gateway reaches READY status."""
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        gateway = agentcore_control_client.get_gateway(gatewayIdentifier=gateway_id)
        status = gateway.get("status", "")
        if status == "READY":
            logger.info(f"  AgentCore gateway is ready: {gateway_id}")
            return gateway
        if status in ("FAILED", "DELETING", "DELETE_UNSUCCESSFUL", "UPDATE_UNSUCCESSFUL"):
            raise RuntimeError(
                f"AgentCore gateway {gateway_id} entered terminal status: {status}"
            )
        logger.info(f"  Waiting for AgentCore gateway ({gateway_id}) status: {status}")
        time.sleep(10)
    raise TimeoutError(f"Timed out waiting for AgentCore gateway {gateway_id} to become READY")


def create_agentcore_websearch_gateway_role() -> str:
    """Create IAM service role for the AgentCore Web Search gateway."""
    logger.info("[5/6] Creating AgentCore Web Search gateway IAM role")
    role_name = f"role-agentcore-gateway-websearch-for-{project_name}"

    assume_role_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "GatewayAssumeRolePolicy",
                "Effect": "Allow",
                "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
                "Action": "sts:AssumeRole",
                "Condition": {
                    "StringEquals": {"aws:SourceAccount": account_id},
                    "ArnLike": {
                        "aws:SourceArn": (
                            f"arn:aws:bedrock-agentcore:{AGENTCORE_GATEWAY_REGION}:"
                            f"{account_id}:gateway/{AGENTCORE_WEBSEARCH_GATEWAY_NAME}-*"
                        )
                    },
                },
            }
        ],
    }
    role_arn = create_iam_role(role_name, assume_role_policy)

    gateway_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "InvokeGateway",
                "Effect": "Allow",
                "Action": ["bedrock-agentcore:InvokeGateway"],
                "Resource": [
                    (
                        f"arn:aws:bedrock-agentcore:{AGENTCORE_GATEWAY_REGION}:"
                        f"{account_id}:gateway/*"
                    )
                ],
            },
            {
                "Sid": "InvokeWebSearchTool",
                "Effect": "Allow",
                "Action": ["bedrock-agentcore:InvokeWebSearch"],
                "Resource": [_agentcore_websearch_tool_arn()],
            },
        ],
    }
    attach_inline_policy(
        role_name,
        f"agentcore-gateway-websearch-policy-for-{project_name}",
        gateway_policy,
    )
    return role_arn


def _ensure_websearch_gateway_target(gateway_id: str) -> str:
    """Create the managed web-search connector target if it does not exist."""
    for target in _list_all_agentcore_gateway_targets(gateway_id):
        if target.get("name") == AGENTCORE_WEBSEARCH_TARGET_NAME:
            target_id = target["targetId"]
            logger.warning(
                f"  AgentCore websearch target already exists: {target_id}"
            )
            return target_id

    logger.info("  Creating AgentCore websearch gateway target")
    response = agentcore_control_client.create_gateway_target(
        gatewayIdentifier=gateway_id,
        name=AGENTCORE_WEBSEARCH_TARGET_NAME,
        description=f"Managed Web Search connector for {project_name}",
        targetConfiguration={
            "mcp": {
                "connector": {
                    "source": {
                        "connectorId": "web-search",
                    },
                    "configurations": [
                        {
                            "name": "WebSearch",
                            "parameterValues": {},
                        }
                    ],
                }
            }
        },
        credentialProviderConfigurations=[
            {"credentialProviderType": "GATEWAY_IAM_ROLE"}
        ],
    )
    target_id = response["targetId"]
    logger.info(f"  ✓ AgentCore websearch target created: {target_id}")

    try:
        agentcore_control_client.synchronize_gateway_targets(
            gatewayIdentifier=gateway_id,
            targetIdList=[target_id],
        )
    except ClientError as e:
        logger.warning(f"  Could not synchronize gateway target immediately: {e}")

    return target_id


def get_or_create_agentcore_websearch_gateway(gateway_service_role_arn: str) -> Dict[str, str]:
    """Create managed-agent gateway with the managed web-search connector in us-west-2."""
    logger.info("[5/6] Creating AgentCore Web Search gateway")

    gateway_id = None
    for gateway in _list_all_agentcore_gateways():
        if gateway.get("name") == AGENTCORE_WEBSEARCH_GATEWAY_NAME:
            gateway_id = gateway["gatewayId"]
            logger.warning(
                f"  AgentCore gateway already exists: "
                f"{AGENTCORE_WEBSEARCH_GATEWAY_NAME} ({gateway_id})"
            )
            break

    if not gateway_id:
        response = agentcore_control_client.create_gateway(
            name=AGENTCORE_WEBSEARCH_GATEWAY_NAME,
            description=f"AgentCore Web Search gateway for {project_name}",
            roleArn=gateway_service_role_arn,
            protocolType="MCP",
            authorizerType="AWS_IAM",
            tags={"project": project_name},
        )
        gateway_id = response["gatewayId"]
        logger.info(f"  ✓ AgentCore gateway created: {gateway_id}")
        wait_for_agentcore_gateway_ready(gateway_id)

    gateway = wait_for_agentcore_gateway_ready(gateway_id)
    target_id = _ensure_websearch_gateway_target(gateway_id)
    gateway_url = gateway.get("gatewayUrl", "").rstrip("/")

    return {
        "gateway_id": gateway_id,
        "gateway_name": AGENTCORE_WEBSEARCH_GATEWAY_NAME,
        "gateway_region": AGENTCORE_GATEWAY_REGION,
        "gateway_url": gateway_url,
        "gateway_arn": gateway.get("gatewayArn", ""),
        "gateway_service_role_arn": gateway_service_role_arn,
        "target_id": target_id,
    }


def _apply_websearch_gateway_config(
    env: Dict[str, str],
    agentcore_websearch_gateway_info: Optional[Dict[str, str]] = None,
) -> None:
    """Add AgentCore websearch gateway settings to an environment/config dict."""
    if not agentcore_websearch_gateway_info:
        return
    env["agentcore_websearch_gateway_name"] = agentcore_websearch_gateway_info.get(
        "gateway_name", AGENTCORE_WEBSEARCH_GATEWAY_NAME
    )
    env["agentcore_websearch_gateway_region"] = agentcore_websearch_gateway_info.get(
        "gateway_region", AGENTCORE_GATEWAY_REGION
    )
    env["agentcore_websearch_gateway_id"] = agentcore_websearch_gateway_info.get(
        "gateway_id", ""
    )
    env["agentcore_websearch_gateway_url"] = agentcore_websearch_gateway_info.get(
        "gateway_url", ""
    )
    env["agentcore_websearch_gateway_role"] = agentcore_websearch_gateway_info.get(
        "gateway_service_role_arn", ""
    )


def create_cloudfront_distribution(s3_bucket_name: str) -> Dict[str, str]:
    """Create CloudFront distribution with S3 origin (shared RAG project)."""
    logger.info("[6/6] Creating CloudFront distribution")

    try:
        distributions = cloudfront_client.list_distributions()
        for dist in distributions.get("DistributionList", {}).get("Items", []):
            if cloudfront_comment in dist.get("Comment", ""):
                if dist.get("Enabled", False):
                    logger.warning(f"CloudFront distribution already exists: {dist['DomainName']}")
                    return {"id": dist["Id"], "domain": dist["DomainName"]}
                logger.warning(f"CloudFront distribution exists but is disabled: {dist['DomainName']}")
                dist_config_response = cloudfront_client.get_distribution_config(Id=dist["Id"])
                dist_config = dist_config_response["DistributionConfig"]
                dist_config["Enabled"] = True
                cloudfront_client.update_distribution(
                    Id=dist["Id"],
                    DistributionConfig=dist_config,
                    IfMatch=dist_config_response["ETag"],
                )
                return {"id": dist["Id"], "domain": dist["DomainName"]}
    except Exception as e:
        logger.debug(f"Error checking existing CloudFront distributions: {e}")

    oai_id = None
    try:
        oai_list = cloudfront_client.list_cloud_front_origin_access_identities()
        for oai in oai_list.get("CloudFrontOriginAccessIdentityList", {}).get("Items", []):
            if oai_comment in oai.get("Comment", ""):
                oai_id = oai["Id"]
                logger.info(f"  Using existing Origin Access Identity: {oai_id}")
                break
        if not oai_id:
            oai_response = cloudfront_client.create_cloud_front_origin_access_identity(
                CloudFrontOriginAccessIdentityConfig={
                    "CallerReference": f"{project_name}-s3-oai-{int(time.time())}",
                    "Comment": oai_comment,
                }
            )
            oai_id = oai_response["CloudFrontOriginAccessIdentity"]["Id"]
            logger.info(f"  Created Origin Access Identity: {oai_id}")
    except ClientError as e:
        logger.error(f"Failed to handle Origin Access Identity: {e}")
        raise

    bucket_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "AllowCloudFrontAccess",
                "Effect": "Allow",
                "Principal": {
                    "AWS": f"arn:aws:iam::cloudfront:user/CloudFront Origin Access Identity {oai_id}"
                },
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{s3_bucket_name}/*",
            }
        ],
    }
    try:
        time.sleep(10)
        s3_client.put_bucket_policy(Bucket=s3_bucket_name, Policy=json.dumps(bucket_policy))
        logger.info("  Updated S3 bucket policy for CloudFront access")
    except ClientError as e:
        logger.error(f"Failed to update S3 bucket policy: {e}")
        raise

    origin_id = f"s3-{project_name}"
    distribution_config = {
        "CallerReference": f"{project_name}-{int(time.time())}",
        "Comment": cloudfront_comment,
        "DefaultRootObject": "index.html",
        "DefaultCacheBehavior": {
            "TargetOriginId": origin_id,
            "ViewerProtocolPolicy": "redirect-to-https",
            "AllowedMethods": {
                "Quantity": 2,
                "Items": ["GET", "HEAD"],
                "CachedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]},
            },
            "CachePolicyId": "658327ea-f89d-4fab-a63d-7e88639e58f6",
            "Compress": True,
        },
        "Origins": {
            "Quantity": 1,
            "Items": [
                {
                    "Id": origin_id,
                    "DomainName": f"{s3_bucket_name}.s3.{region}.amazonaws.com",
                    "S3OriginConfig": {
                        "OriginAccessIdentity": f"origin-access-identity/cloudfront/{oai_id}"
                    },
                }
            ],
        },
        "Enabled": True,
        "PriceClass": "PriceClass_200",
    }

    response = cloudfront_client.create_distribution(DistributionConfig=distribution_config)
    distribution_id = response["Distribution"]["Id"]
    distribution_domain = response["Distribution"]["DomainName"]
    logger.info(f"CloudFront distribution created: {distribution_domain}")
    logger.info(f"  S3 origin: {s3_bucket_name}")
    return {"id": distribution_id, "domain": distribution_domain}


def build_app_environment(
    s3_bucket_name: str,
    cloudfront_domain: str,
    agentcore_memory_role_arn: str = "",
    memory_id: str = "",
    agentcore_websearch_gateway_info: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    env = {
        "projectName": project_name,
        "accountId": account_id,
        "region": region,
        "s3_bucket": s3_bucket_name,
        "s3_arn": f"arn:aws:s3:::{s3_bucket_name}",
        "sharing_url": f"https://{cloudfront_domain}",
    }
    if agentcore_memory_role_arn:
        env["agentcore_memory_role"] = agentcore_memory_role_arn
    if memory_id:
        env["memory_id"] = memory_id
    _apply_websearch_gateway_config(env, agentcore_websearch_gateway_info)
    return env


def _application_config_path() -> str:
    project_root = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(project_root, "application", "config.json")


def write_application_config(config_data: Dict, *, merge_existing: bool = True) -> bool:
    config_path = _application_config_path()
    existing = {}
    if merge_existing:
        try:
            with open(config_path, "r") as f:
                existing = json.load(f)
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.warning(f"Could not read existing {config_path}: {e}")
    existing.update(config_data)
    try:
        os.makedirs(os.path.dirname(config_path), exist_ok=True)
        with open(config_path, "w") as f:
            json.dump(existing, f, indent=2)
        return True
    except Exception as e:
        logger.warning(f"Could not write {config_path}: {e}")
        return False


def build_config_from_deployment_state(
    agentcore_memory_role_arn: Optional[str] = None,
    memory_id: Optional[str] = None,
    agentcore_websearch_gateway_info: Optional[Dict[str, str]] = None,
    s3_bucket_name: Optional[str] = None,
    cloudfront_info: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    config_data: Dict[str, str] = {
        "projectName": project_name,
        "accountId": account_id,
        "region": region,
    }
    if s3_bucket_name:
        config_data["s3_bucket"] = s3_bucket_name
        config_data["s3_arn"] = f"arn:aws:s3:::{s3_bucket_name}"
    if cloudfront_info:
        config_data["sharing_url"] = f"https://{cloudfront_info.get('domain', '')}"
    if agentcore_memory_role_arn:
        config_data["agentcore_memory_role"] = agentcore_memory_role_arn
    if memory_id:
        config_data["memory_id"] = memory_id
    _apply_websearch_gateway_config(config_data, agentcore_websearch_gateway_info)
    return config_data


def deploy_use_knowledge_wiki_mcp() -> int:
    """Deploy / update use-knowledge-wiki MCP via ``MCP/use-knowledge-wiki/installer.py``."""
    installer = ROOT / "MCP" / "use-knowledge-wiki" / "installer.py"
    logger.info(
        "[use-knowledge-wiki] Deploy MCP AgentCore Runtime (%s)", installer
    )
    if not installer.is_file():
        logger.error("Missing %s", installer)
        return 1
    result = subprocess.run(
        [sys.executable, str(installer)],
        cwd=str(installer.parent),
        check=False,
    )
    return int(result.returncode)


def main(argv: Optional[list] = None):
    parser = argparse.ArgumentParser(
        description=(
            "Deploy knowledge-wiki AWS infra and/or use-knowledge-wiki "
            "MCP AgentCore Runtime"
        )
    )
    parser.add_argument(
        "--use-knowledge-wiki-only",
        action="store_true",
        help="Deploy only the use-knowledge-wiki MCP runtime "
        "(MCP/use-knowledge-wiki/installer.py).",
    )
    parser.add_argument(
        "--skip-use-knowledge-wiki",
        action="store_true",
        help="Skip use-knowledge-wiki MCP deploy after infra (default: skip; "
        "MCP is opt-in via --use-knowledge-wiki-only or a follow-up run).",
    )
    args = parser.parse_args(argv)
    if args.use_knowledge_wiki_only:
        raise SystemExit(deploy_use_knowledge_wiki_mcp())

    logger.info("=" * 60)
    logger.info("Starting AWS Infrastructure Deployment")
    logger.info("=" * 60)
    logger.info(f"Project: {project_name}")
    logger.info(f"Region: {region}")
    logger.info(f"Account ID: {account_id}")
    logger.info(f"Bucket Name: {bucket_name}")
    logger.info("=" * 60)

    start_time = time.time()
    s3_bucket_name = None
    agentcore_memory_role_arn = None
    memory_id = None
    agentcore_websearch_gateway_info = None
    cloudfront_info = None
    app_environment = None
    deployment_success = False

    try:
        create_secrets()
        s3_bucket_name = create_s3_bucket()
        create_agent_role()
        agentcore_memory_role_arn = create_agentcore_memory_role()
        memory_id = create_agentcore_memory(agentcore_memory_role_arn)
        agentcore_websearch_gateway_role_arn = create_agentcore_websearch_gateway_role()
        agentcore_websearch_gateway_info = get_or_create_agentcore_websearch_gateway(
            agentcore_websearch_gateway_role_arn
        )
        cloudfront_info = create_cloudfront_distribution(s3_bucket_name)
        app_environment = build_app_environment(
            s3_bucket_name,
            cloudfront_info["domain"],
            agentcore_memory_role_arn,
            memory_id,
            agentcore_websearch_gateway_info,
        )
        deployment_success = True

        elapsed_time = time.time() - start_time
        logger.info("")
        logger.info("=" * 60)
        logger.info("Infrastructure Deployment Completed Successfully!")
        logger.info("=" * 60)
        logger.info(f"  S3 Bucket: {s3_bucket_name}")
        logger.info(f"  CloudFront Domain: https://{cloudfront_info['domain']}")
        logger.info(f"  AgentCore Memory Role: {agentcore_memory_role_arn}")
        logger.info(f"  Memory ID: {memory_id}")
        logger.info(f"Total deployment time: {elapsed_time / 60:.2f} minutes")
        logger.info("Run locally: ./run_local.sh  (or uvicorn application.server:app --port 8501)")
        logger.info("=" * 60)
    except Exception as e:
        elapsed_time = time.time() - start_time
        logger.error(f"Deployment Failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise
    finally:
        if app_environment is not None:
            config_data = app_environment
        else:
            config_data = build_config_from_deployment_state(
                agentcore_memory_role_arn=agentcore_memory_role_arn,
                memory_id=memory_id,
                agentcore_websearch_gateway_info=agentcore_websearch_gateway_info,
                s3_bucket_name=s3_bucket_name,
                cloudfront_info=cloudfront_info,
            )
        if write_application_config(config_data):
            if deployment_success:
                logger.info(f"Updated {_application_config_path()}")
            else:
                logger.info(f"Saved partial deployment info to {_application_config_path()}")


if __name__ == "__main__":
    main(sys.argv[1:])
