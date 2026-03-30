#!/bin/bash
set -euo pipefail

# ─── 설정 ───
STACK_NAME="notion-mcp-server"
REGION="${AWS_REGION:-us-east-1}"
S3_BUCKET="${SAM_S3_BUCKET:-}"  # SAM 배포용 S3 버킷

echo "============================================"
echo "  Notion MCP Server 배포"
echo "============================================"

# Notion API Key 확인
if [ -z "${NOTION_API_KEY:-}" ]; then
    echo ""
    echo "NOTION_API_KEY 환경변수가 설정되지 않았습니다."
    echo "사용법: NOTION_API_KEY=secret_xxx ./deploy.sh"
    echo ""
    exit 1
fi

# SAM CLI 확인
if ! command -v sam &> /dev/null; then
    echo "AWS SAM CLI가 필요합니다. 설치: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html"
    exit 1
fi

cd "$(dirname "$0")/infra"

echo ""
echo "1. SAM 빌드 중..."
sam build

echo ""
echo "2. 배포 중 (리전: ${REGION})..."

DEPLOY_ARGS=(
    --stack-name "${STACK_NAME}"
    --region "${REGION}"
    --capabilities CAPABILITY_IAM
    --parameter-overrides "NotionApiKey=${NOTION_API_KEY}"
    --resolve-s3
    --no-confirm-changeset
    --no-fail-on-empty-changeset
)

sam deploy "${DEPLOY_ARGS[@]}"

echo ""
echo "3. 배포 완료! 엔드포인트 정보:"
echo ""
aws cloudformation describe-stacks \
    --stack-name "${STACK_NAME}" \
    --region "${REGION}" \
    --query "Stacks[0].Outputs" \
    --output table

MCP_URL=$(aws cloudformation describe-stacks \
    --stack-name "${STACK_NAME}" \
    --region "${REGION}" \
    --query "Stacks[0].Outputs[?OutputKey=='McpServerEndpoint'].OutputValue" \
    --output text)

echo ""
echo "============================================"
echo "  Amazon Q 통합 설정 안내"
echo "============================================"
echo ""
echo "MCP Server Endpoint: ${MCP_URL}"
echo ""
echo "Amazon Q 콘솔에서 다음 단계를 진행하세요:"
echo "  1. Amazon Q 콘솔 → Integrations → Add"
echo "  2. Name: Notion MCP"
echo "  3. MCP server endpoint: ${MCP_URL}"
echo "  4. Authentication: No authentication (Lambda URL에서 처리)"
echo "  5. Create and continue → 도구 목록 확인 → 활성화"
echo ""
