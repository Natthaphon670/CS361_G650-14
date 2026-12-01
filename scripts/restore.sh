#!/usr/bin/env bash
# =============================================================================
# #76 นำค่า deadline ที่ teardown.sh สำรองไว้กลับเข้า stack ที่สร้างใหม่
#   ./scripts/restore.sh backup/20261109-210000
# =============================================================================
set -euo pipefail

DIR="${1:?ระบุโฟลเดอร์ backup เช่น backup/20261109-210000}"
STACK_NAME="${STACK_NAME:-cs361-faculty-workload}"
REGION="${AWS_REGION:-us-east-1}"
FILE="$DIR/SystemSettingsTable.json"
[[ -f "$FILE" ]] || { echo "ไม่พบ $FILE"; exit 1; }

table=$(aws cloudformation describe-stack-resource --region "$REGION" --stack-name "$STACK_NAME" \
  --logical-resource-id SystemSettingsTable --query StackResourceDetail.PhysicalResourceId --output text)
echo "==> $FILE -> $table"

# batch-write-item รับได้ครั้งละ 25 รายการ
python3 - "$FILE" "$table" "$REGION" <<'PY'
import json, subprocess, sys
path, table, region = sys.argv[1:]
items = json.load(open(path, encoding="utf-8"))["Items"]
for i in range(0, len(items), 25):
    req = {table: [{"PutRequest": {"Item": it}} for it in items[i:i + 25]]}
    subprocess.run(["aws", "dynamodb", "batch-write-item", "--region", region,
                    "--request-items", json.dumps(req)], check=True, stdout=subprocess.DEVNULL)
print(f"    restored {len(items)} items")
PY
echo "เสร็จสิ้น"
