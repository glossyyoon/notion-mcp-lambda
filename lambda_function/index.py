"""
Notion MCP Server - AWS Lambda Handler
Amazon Q Business MCP Integration을 위한 Streamable HTTP MCP 서버

이 Lambda 함수는 MCP(Model Context Protocol) 서버로 동작하며,
Amazon Q가 Notion API 도구를 호출할 수 있도록 합니다.
"""

import json
import os
import uuid
import logging
import urllib.request
import urllib.error

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# ─── 환경 변수 ───
NOTION_API_KEY = os.environ.get("NOTION_API_KEY", "")
NOTION_API_VERSION = os.environ.get("NOTION_API_VERSION", "2022-06-28")
NOTION_BASE_URL = "https://api.notion.com/v1"

# ─── MCP 서버 메타데이터 ───
SERVER_INFO = {
    "name": "notion-mcp-server",
    "version": "1.0.0",
}

PROTOCOL_VERSION = "2025-03-26"

# ─── Notion 도구 정의 ───
TOOLS = [
    {
        "name": "notion_search",
        "description": "Notion 워크스페이스에서 페이지와 데이터베이스를 검색합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "검색할 텍스트"
                },
                "filter": {
                    "type": "object",
                    "description": "검색 필터 (예: {\"property\": \"object\", \"value\": \"page\"})",
                    "properties": {
                        "property": {"type": "string"},
                        "value": {"type": "string", "enum": ["page", "database"]}
                    }
                },
                "page_size": {
                    "type": "integer",
                    "description": "반환할 결과 수 (최대 100)",
                    "default": 10
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "notion_get_page",
        "description": "Notion 페이지의 속성 정보를 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_id": {
                    "type": "string",
                    "description": "Notion 페이지 ID"
                }
            },
            "required": ["page_id"]
        }
    },
    {
        "name": "notion_create_page",
        "description": "Notion에 새 페이지를 생성합니다. 데이터베이스 또는 페이지 하위에 생성할 수 있습니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_type": {
                    "type": "string",
                    "enum": ["database_id", "page_id"],
                    "description": "부모 타입 (database_id 또는 page_id)"
                },
                "parent_id": {
                    "type": "string",
                    "description": "부모 데이터베이스 또는 페이지 ID"
                },
                "title": {
                    "type": "string",
                    "description": "페이지 제목"
                },
                "properties": {
                    "type": "object",
                    "description": "페이지 속성 (Notion 속성 형식)"
                }
            },
            "required": ["parent_type", "parent_id", "title"]
        }
    },
    {
        "name": "notion_update_page",
        "description": "기존 Notion 페이지의 속성을 업데이트합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_id": {
                    "type": "string",
                    "description": "업데이트할 페이지 ID"
                },
                "properties": {
                    "type": "object",
                    "description": "업데이트할 속성들 (Notion 속성 형식)"
                }
            },
            "required": ["page_id", "properties"]
        }
    },
    {
        "name": "notion_query_database",
        "description": "Notion 데이터베이스를 쿼리하여 페이지 목록을 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "database_id": {
                    "type": "string",
                    "description": "쿼리할 데이터베이스 ID"
                },
                "filter": {
                    "type": "object",
                    "description": "Notion 필터 객체"
                },
                "sorts": {
                    "type": "array",
                    "description": "정렬 기준 배열",
                    "items": {"type": "object"}
                },
                "page_size": {
                    "type": "integer",
                    "description": "반환할 결과 수 (최대 100)",
                    "default": 10
                }
            },
            "required": ["database_id"]
        }
    },
    {
        "name": "notion_get_database",
        "description": "Notion 데이터베이스의 스키마 정보를 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "database_id": {
                    "type": "string",
                    "description": "데이터베이스 ID"
                }
            },
            "required": ["database_id"]
        }
    },
    {
        "name": "notion_get_block_children",
        "description": "Notion 블록의 하위 블록(콘텐츠)을 가져옵니다. 페이지 본문을 읽을 때 사용합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_id": {
                    "type": "string",
                    "description": "블록(또는 페이지) ID"
                },
                "page_size": {
                    "type": "integer",
                    "description": "반환할 블록 수 (최대 100)",
                    "default": 50
                }
            },
            "required": ["block_id"]
        }
    },
    {
        "name": "notion_append_blocks",
        "description": "Notion 블록(또는 페이지)에 하위 콘텐츠를 추가합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_id": {
                    "type": "string",
                    "description": "콘텐츠를 추가할 블록(또는 페이지) ID"
                },
                "children": {
                    "type": "array",
                    "description": "추가할 블록 배열 (Notion 블록 형식)",
                    "items": {"type": "object"}
                }
            },
            "required": ["block_id", "children"]
        }
    },
    {
        "name": "notion_list_users",
        "description": "Notion 워크스페이스의 사용자 목록을 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_size": {
                    "type": "integer",
                    "description": "반환할 사용자 수 (최대 100)",
                    "default": 50
                }
            }
        }
    },
    {
        "name": "notion_get_user",
        "description": "특정 Notion 사용자의 정보를 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {
                    "type": "string",
                    "description": "사용자 ID"
                }
            },
            "required": ["user_id"]
        }
    },
    {
        "name": "notion_create_database",
        "description": "Notion에 새 데이터베이스를 생성합니다. 부모 페이지 아래에 생성됩니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_page_id": {
                    "type": "string",
                    "description": "부모 페이지 ID"
                },
                "title": {
                    "type": "string",
                    "description": "데이터베이스 제목"
                },
                "properties": {
                    "type": "object",
                    "description": "데이터베이스 속성(스키마) 정의. 최소 하나의 title 타입 속성이 필요합니다."
                }
            },
            "required": ["parent_page_id", "title", "properties"]
        }
    },
    {
        "name": "notion_update_database",
        "description": "기존 Notion 데이터베이스의 제목, 설명, 속성(스키마) 등을 업데이트합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "database_id": {
                    "type": "string",
                    "description": "업데이트할 데이터베이스 ID"
                },
                "title": {
                    "type": "string",
                    "description": "변경할 데이터베이스 제목"
                },
                "description": {
                    "type": "string",
                    "description": "변경할 데이터베이스 설명"
                },
                "properties": {
                    "type": "object",
                    "description": "변경할 속성(스키마) 정의"
                }
            },
            "required": ["database_id"]
        }
    },
    {
        "name": "notion_get_page_property",
        "description": "Notion 페이지의 특정 속성 값을 가져옵니다. relation, rollup 등 대용량 속성 조회에 유용합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_id": {
                    "type": "string",
                    "description": "페이지 ID"
                },
                "property_id": {
                    "type": "string",
                    "description": "속성 ID"
                }
            },
            "required": ["page_id", "property_id"]
        }
    },
    {
        "name": "notion_archive_page",
        "description": "Notion 페이지를 아카이브(삭제)하거나 복원합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "page_id": {
                    "type": "string",
                    "description": "페이지 ID"
                },
                "archived": {
                    "type": "boolean",
                    "description": "true면 아카이브, false면 복원",
                    "default": true
                }
            },
            "required": ["page_id"]
        }
    },
    {
        "name": "notion_get_block",
        "description": "특정 Notion 블록의 정보를 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_id": {
                    "type": "string",
                    "description": "블록 ID"
                }
            },
            "required": ["block_id"]
        }
    },
    {
        "name": "notion_update_block",
        "description": "Notion 블록의 콘텐츠를 업데이트합니다. paragraph, heading, to_do, toggle 등의 블록 타입을 지원합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_id": {
                    "type": "string",
                    "description": "업데이트할 블록 ID"
                },
                "type": {
                    "type": "string",
                    "description": "블록 타입 (예: paragraph, heading_1, to_do, toggle 등)"
                },
                "content": {
                    "type": "object",
                    "description": "블록 타입에 맞는 콘텐츠 객체 (Notion 블록 형식)"
                }
            },
            "required": ["block_id", "type", "content"]
        }
    },
    {
        "name": "notion_delete_block",
        "description": "Notion 블록을 삭제(아카이브)합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_id": {
                    "type": "string",
                    "description": "삭제할 블록 ID"
                }
            },
            "required": ["block_id"]
        }
    },
    {
        "name": "notion_create_comment",
        "description": "Notion 페이지에 댓글을 작성합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_page_id": {
                    "type": "string",
                    "description": "댓글을 작성할 페이지 ID"
                },
                "rich_text": {
                    "type": "array",
                    "description": "댓글 내용 (Notion rich_text 형식)",
                    "items": {"type": "object"}
                },
                "discussion_id": {
                    "type": "string",
                    "description": "기존 토론 스레드에 답글을 달 때 사용하는 discussion ID (선택)"
                }
            },
            "required": ["rich_text"]
        }
    },
    {
        "name": "notion_list_comments",
        "description": "Notion 블록 또는 페이지의 댓글 목록을 가져옵니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "block_id": {
                    "type": "string",
                    "description": "댓글을 조회할 블록 또는 페이지 ID"
                },
                "page_size": {
                    "type": "integer",
                    "description": "반환할 댓글 수 (최대 100)",
                    "default": 50
                }
            },
            "required": ["block_id"]
        }
    }
]


# ─── Notion API 호출 헬퍼 ───

def notion_request(method, path, body=None):
    """Notion API에 HTTP 요청을 보냅니다."""
    url = f"{NOTION_BASE_URL}{path}"
    headers = {
        "Authorization": f"Bearer {NOTION_API_KEY}",
        "Notion-Version": NOTION_API_VERSION,
        "Content-Type": "application/json",
    }

    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8") if e.fp else ""
        logger.error(f"Notion API error: {e.code} {error_body}")
        raise RuntimeError(f"Notion API error ({e.code}): {error_body}")


# ─── 도구 실행 핸들러 ───

def execute_tool(name, arguments):
    """MCP 도구를 실행하고 결과를 반환합니다."""
    args = arguments or {}

    if name == "notion_search":
        body = {"query": args["query"]}
        if "filter" in args:
            body["filter"] = args["filter"]
        if "page_size" in args:
            body["page_size"] = args["page_size"]
        result = notion_request("POST", "/search", body)

    elif name == "notion_get_page":
        result = notion_request("GET", f"/pages/{args['page_id']}")

    elif name == "notion_create_page":
        parent = {args["parent_type"]: args["parent_id"]}
        body = {"parent": parent}
        if args.get("properties"):
            body["properties"] = args["properties"]
        else:
            # 기본 제목 속성 설정
            if args["parent_type"] == "database_id":
                body["properties"] = {
                    "Name": {"title": [{"text": {"content": args["title"]}}]}
                }
            else:
                body["properties"] = {
                    "title": {"title": [{"text": {"content": args["title"]}}]}
                }
        result = notion_request("POST", "/pages", body)

    elif name == "notion_update_page":
        body = {"properties": args["properties"]}
        result = notion_request("PATCH", f"/pages/{args['page_id']}", body)

    elif name == "notion_query_database":
        body = {}
        if "filter" in args:
            body["filter"] = args["filter"]
        if "sorts" in args:
            body["sorts"] = args["sorts"]
        if "page_size" in args:
            body["page_size"] = args["page_size"]
        result = notion_request("POST", f"/databases/{args['database_id']}/query", body)

    elif name == "notion_get_database":
        result = notion_request("GET", f"/databases/{args['database_id']}")

    elif name == "notion_get_block_children":
        params = f"?page_size={args.get('page_size', 50)}"
        result = notion_request("GET", f"/blocks/{args['block_id']}/children{params}")

    elif name == "notion_append_blocks":
        body = {"children": args["children"]}
        result = notion_request("PATCH", f"/blocks/{args['block_id']}/children", body)

    elif name == "notion_list_users":
        params = f"?page_size={args.get('page_size', 50)}"
        result = notion_request("GET", f"/users{params}")

    elif name == "notion_get_user":
        result = notion_request("GET", f"/users/{args['user_id']}")

    elif name == "notion_create_database":
        body = {
            "parent": {"page_id": args["parent_page_id"]},
            "title": [{"text": {"content": args["title"]}}],
            "properties": args["properties"],
        }
        result = notion_request("POST", "/databases", body)

    elif name == "notion_update_database":
        body = {}
        if "title" in args:
            body["title"] = [{"text": {"content": args["title"]}}]
        if "description" in args:
            body["description"] = [{"text": {"content": args["description"]}}]
        if "properties" in args:
            body["properties"] = args["properties"]
        result = notion_request("PATCH", f"/databases/{args['database_id']}", body)

    elif name == "notion_get_page_property":
        result = notion_request("GET", f"/pages/{args['page_id']}/properties/{args['property_id']}")

    elif name == "notion_archive_page":
        archived = args.get("archived", True)
        body = {"archived": archived}
        result = notion_request("PATCH", f"/pages/{args['page_id']}", body)

    elif name == "notion_get_block":
        result = notion_request("GET", f"/blocks/{args['block_id']}")

    elif name == "notion_update_block":
        body = {args["type"]: args["content"]}
        result = notion_request("PATCH", f"/blocks/{args['block_id']}", body)

    elif name == "notion_delete_block":
        result = notion_request("DELETE", f"/blocks/{args['block_id']}")

    elif name == "notion_create_comment":
        body = {"rich_text": args["rich_text"]}
        if "parent_page_id" in args:
            body["parent"] = {"page_id": args["parent_page_id"]}
        if "discussion_id" in args:
            body["discussion_id"] = args["discussion_id"]
        result = notion_request("POST", "/comments", body)

    elif name == "notion_list_comments":
        params = f"?block_id={args['block_id']}&page_size={args.get('page_size', 50)}"
        result = notion_request("GET", f"/comments{params}")

    else:
        raise ValueError(f"Unknown tool: {name}")

    return result


# ─── JSON-RPC 메시지 처리 ───

def handle_jsonrpc(message):
    """JSON-RPC 메시지를 처리하고 응답을 반환합니다."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params", {})

    # Initialize 요청
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": False}
                },
                "serverInfo": SERVER_INFO,
            }
        }

    # Initialized 알림 (응답 불필요)
    if method == "notifications/initialized":
        return None

    # 도구 목록 조회
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "tools": TOOLS
            }
        }

    # 도구 실행
    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments", {})

        try:
            result = execute_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, ensure_ascii=False, indent=2)
                        }
                    ]
                }
            }
        except Exception as e:
            logger.error(f"Tool execution error: {e}")
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": f"Error: {str(e)}"
                        }
                    ],
                    "isError": True
                }
            }

    # Ping
    if method == "ping":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {}
        }

    # 알 수 없는 메서드
    if msg_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {
                "code": -32601,
                "message": f"Method not found: {method}"
            }
        }

    return None


# ─── Lambda 핸들러 ───

def handler(event, context):
    """
    AWS Lambda 핸들러 - Lambda Function URL을 통해 호출됩니다.
    Streamable HTTP MCP 전송 프로토콜을 구현합니다.
    """
    logger.info(f"Received event: {json.dumps(event, default=str)[:500]}")

    http_method = event.get("requestContext", {}).get("http", {}).get("method", "")
    headers = event.get("headers", {})

    # CORS 및 OPTIONS 처리
    response_headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version",
        "Access-Control-Expose-Headers": "Mcp-Session-Id",
    }

    if http_method == "OPTIONS":
        return {
            "statusCode": 204,
            "headers": response_headers,
            "body": ""
        }

    # GET 요청 - SSE 스트림 (Amazon Q에서는 사용하지 않을 수 있음)
    if http_method == "GET":
        return {
            "statusCode": 405,
            "headers": {**response_headers, "Content-Type": "application/json"},
            "body": json.dumps({"error": "GET SSE stream not supported in Lambda"})
        }

    # DELETE 요청 - 세션 종료
    if http_method == "DELETE":
        return {
            "statusCode": 200,
            "headers": response_headers,
            "body": ""
        }

    # POST 요청 - JSON-RPC 메시지 처리
    if http_method == "POST":
        try:
            body = event.get("body", "")
            if event.get("isBase64Encoded"):
                import base64
                body = base64.b64decode(body).decode("utf-8")

            message = json.loads(body)
            logger.info(f"JSON-RPC method: {message.get('method')}")

            response = handle_jsonrpc(message)

            # 알림이나 응답은 202 반환
            if response is None:
                return {
                    "statusCode": 202,
                    "headers": response_headers,
                    "body": ""
                }

            # Initialize 응답에 세션 ID 포함
            if message.get("method") == "initialize":
                session_id = str(uuid.uuid4())
                response_headers["Mcp-Session-Id"] = session_id

            return {
                "statusCode": 200,
                "headers": {
                    **response_headers,
                    "Content-Type": "application/json",
                },
                "body": json.dumps(response, ensure_ascii=False)
            }

        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}")
            return {
                "statusCode": 400,
                "headers": {**response_headers, "Content-Type": "application/json"},
                "body": json.dumps({
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"}
                })
            }
        except Exception as e:
            logger.error(f"Internal error: {e}")
            return {
                "statusCode": 500,
                "headers": {**response_headers, "Content-Type": "application/json"},
                "body": json.dumps({
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32603, "message": f"Internal error: {str(e)}"}
                })
            }

    return {
        "statusCode": 405,
        "headers": response_headers,
        "body": json.dumps({"error": f"Method {http_method} not allowed"})
    }
