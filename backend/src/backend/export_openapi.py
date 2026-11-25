"""OpenAPI 스키마를 stdout으로 출력한다. 프론트엔드 타입 생성(`npm run gen:api`)에 쓴다."""

import json

from backend.main import app

if __name__ == "__main__":
    print(json.dumps(app.openapi(), ensure_ascii=False, indent=2))
