# Notion MCP Server (AWS Lambda)

Notion API를 MCP(Model Context Protocol) 서버로 제공하는 AWS Lambda 함수입니다.
Amazon Q Business와 연동하여 Notion 워크스페이스의 페이지, 데이터베이스, 블록, 댓글, 사용자를 관리할 수 있습니다.

## 아키텍처

```
Amazon Q Business → Lambda Function URL (MCP Endpoint) → Notion API
```

- **런타임**: Python 3.12
- **프로토콜**: JSON-RPC 2.0 / Streamable HTTP MCP (2025-03-26)
- **인프라**: AWS SAM (CloudFormation)
- **외부 의존성**: 없음 (Python 표준 라이브러리만 사용)

## 프로젝트 구조

```
notion-mcp-lambda/
├── lambda_function/
│   └── index.py              # Lambda 핸들러 및 MCP 서버 구현
├── infra/
│   └── template.yaml         # AWS SAM CloudFormation 템플릿
├── deploy.sh                 # 배포 스크립트
└── README.md
```

## 사전 준비

### 1. Notion Internal Integration 생성

1. [Notion Integrations](https://www.notion.so/my-integrations) 페이지에서 새 통합을 생성합니다.
2. 필요한 권한(Capabilities)을 설정합니다:
   - **Read content** - 페이지/데이터베이스 조회
   - **Update content** - 페이지/블록 수정
   - **Insert content** - 페이지/블록 생성
   - **Read comments** / **Create comments** - 댓글 기능
   - **Read user information** - 사용자 조회
3. `secret_xxx` 형식의 **Internal Integration Token**을 복사합니다.
4. Notion에서 연동할 페이지/데이터베이스에 통합을 **연결(Connect)** 합니다.

### 2. AWS 환경 설정

- [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/install-cliv2.html) 설치 및 자격 증명 구성
- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) 설치

```bash
# AWS CLI 자격 증명 확인
aws sts get-caller-identity
```

## 배포

### 환경 변수

| 변수 | 필수 | 설명 |
|------|------|------|
| `NOTION_API_KEY` | O | Notion Internal Integration Token (`secret_xxx`) |
| `AWS_REGION` | X | AWS 리전 (기본값: `us-east-1`) |
| `SAM_S3_BUCKET` | X | SAM 패키징용 S3 버킷 (미지정 시 자동 생성) |

### 배포 실행

```bash
NOTION_API_KEY=secret_xxx ./deploy.sh
```

배포가 완료되면 아래 정보가 출력됩니다:

- **McpServerEndpoint** - MCP 서버 엔드포인트 URL (Lambda Function URL)
- **FunctionArn** - Lambda 함수 ARN

### 수동 배포

```bash
cd infra

# 빌드
sam build

# 배포
sam deploy \
  --stack-name notion-mcp-server \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --parameter-overrides NotionApiKey=secret_xxx \
  --region us-east-1
```

## Amazon Q Business 연동

1. 위 배포 단계를 완료하여 **McpServerEndpoint** URL을 확보합니다.
2. Amazon Q Business 콘솔에서 애플리케이션을 선택합니다.
3. **Plugins** > **Add plugin** > **Custom plugin**을 선택합니다.
4. 다음과 같이 설정합니다:
   - **Integration Type**: MCP
   - **Endpoint URL**: 배포 시 출력된 McpServerEndpoint URL
5. 필요한 도구를 활성화하고 저장합니다.

## 지원 도구 목록

총 **19개**의 Notion API 도구를 제공합니다.

### 검색

| 도구 | 설명 |
|------|------|
| `notion_search` | 워크스페이스에서 페이지/데이터베이스 검색 |

### 페이지

| 도구 | 설명 |
|------|------|
| `notion_get_page` | 페이지 속성 조회 |
| `notion_create_page` | 새 페이지 생성 (데이터베이스 또는 페이지 하위) |
| `notion_update_page` | 페이지 속성 수정 |
| `notion_get_page_property` | 특정 페이지 속성 조회 (대용량 속성용) |
| `notion_archive_page` | 페이지 보관/복원 |

### 데이터베이스

| 도구 | 설명 |
|------|------|
| `notion_get_database` | 데이터베이스 스키마 조회 |
| `notion_query_database` | 필터/정렬을 사용한 데이터베이스 쿼리 |
| `notion_create_database` | 새 데이터베이스 생성 |
| `notion_update_database` | 데이터베이스 스키마/제목 수정 |

### 블록

| 도구 | 설명 |
|------|------|
| `notion_get_block_children` | 페이지/블록의 하위 콘텐츠 조회 |
| `notion_append_blocks` | 페이지/블록에 콘텐츠 추가 |
| `notion_get_block` | 블록 상세 조회 |
| `notion_update_block` | 블록 수정 (문단, 제목, 할 일, 토글) |
| `notion_delete_block` | 블록 삭제(보관) |

### 사용자

| 도구 | 설명 |
|------|------|
| `notion_list_users` | 워크스페이스 사용자 목록 |
| `notion_get_user` | 사용자 상세 조회 |

### 댓글

| 도구 | 설명 |
|------|------|
| `notion_create_comment` | 페이지에 댓글 생성 |
| `notion_list_comments` | 페이지/블록 댓글 조회 |

## Lambda 사양

| 항목 | 값 |
|------|-----|
| 런타임 | Python 3.12 |
| 메모리 | 256 MB |
| 타임아웃 | 60초 |
| 로그 보존 | 14일 (CloudWatch Logs) |
| 인증 | 없음 (Lambda Function URL) |
| Notion API 버전 | 2022-06-28 |

## 문제 해결

### 배포 실패

```bash
# CloudFormation 스택 이벤트 확인
aws cloudformation describe-stack-events --stack-name notion-mcp-server --region us-east-1
```

### Notion API 오류

CloudWatch Logs에서 Lambda 로그를 확인합니다:

```bash
aws logs tail /aws/lambda/NotionMcpServer --follow --region us-east-1
```

주요 오류 원인:
- **401 Unauthorized** - `NOTION_API_KEY`가 올바르지 않음
- **403 Forbidden** - 해당 페이지/데이터베이스에 통합이 연결되지 않음
- **404 Not Found** - 잘못된 페이지/데이터베이스 ID

### 스택 삭제

```bash
aws cloudformation delete-stack --stack-name notion-mcp-server --region us-east-1
```
