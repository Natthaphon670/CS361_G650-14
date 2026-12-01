#!/usr/bin/env bash
# =============================================================================
# #76 Teardown — ลบ stack ที่ CI/CD สร้าง (Lambda, API Gateway, ตาราง SystemSettings)
# เพื่อพิสูจน์ว่า push เข้า main / Run workflow แล้วสร้างระบบกลับมาได้เองทั้งหมด
#
#   ./scripts/teardown.sh             # สำรองค่า deadline + ลบ stack (ต้องพิมพ์ชื่อ stack ยืนยัน)
#   DRY_RUN=true ./scripts/teardown.sh
#
# ไม่แตะตาราง FacultyWorkloads / FacultyProfiles, bucket หลักฐาน และ Cognito ของทีม
# เพราะไม่ได้อยู่ใน stack (template.yaml อ้างถึงด้วยชื่อเท่านั้น) ข้อมูลอาจารย์จึงไม่หาย
# =============================================================================
set -euo pipefail

STACK_NAME="${STACK_NAME:-cs361-faculty-workload}"
REGION="${AWS_REGION:-us-east-1}"
DRY_RUN="${DRY_RUN:-false}"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="${BACKUP_DIR:-backup/$STAMP}"

run() { if [[ "$DRY_RUN" == "true" ]]; then echo "[dry-run] $*"; else "$@"; fi; }
resource() {
  aws cloudformation describe-stack-resource --region "$REGION" --stack-name "$STACK_NAME" \
    --logical-resource-id "$1" --query StackResourceDetail.PhysicalResourceId --output text 2>/dev/null || true
}

if ! aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK_NAME" >/dev/null 2>&1; then
  echo "ไม่พบ stack $STACK_NAME ใน $REGION (อาจถูกลบไปแล้ว)"; exit 0
fi

if [[ "$DRY_RUN" != "true" ]]; then
  read -r -p "พิมพ์ชื่อ stack '$STACK_NAME' เพื่อยืนยันการลบ: " answer
  [[ "$answer" == "$STACK_NAME" ]] || { echo "ยกเลิก"; exit 1; }
fi

table="$(resource SystemSettingsTable)"
if [[ -n "$table" && "$table" != "None" ]]; then
  mkdir -p "$BACKUP_DIR"
  echo "==> สำรองตาราง $table -> $BACKUP_DIR/SystemSettingsTable.json"
  run sh -c "aws dynamodb scan --region '$REGION' --table-name '$table' --output json > '$BACKUP_DIR/SystemSettingsTable.json'"
fi

echo "==> ลบ stack $STACK_NAME"
run aws cloudformation delete-stack --region "$REGION" --stack-name "$STACK_NAME"
run aws cloudformation wait stack-delete-complete --region "$REGION" --stack-name "$STACK_NAME"
echo "เสร็จสิ้น — สร้างกลับได้ที่ GitHub > Actions > CI/CD > Run workflow"
[[ -d "$BACKUP_DIR" ]] && echo "ค่า deadline เดิมอยู่ที่ $BACKUP_DIR (นำกลับด้วย ./scripts/restore.sh $BACKUP_DIR)"
exit 0
