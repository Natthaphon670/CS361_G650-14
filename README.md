# CS361_G650-14
ระบบผลงานและภาระงานอาจารย์ (Faculty Output & Workload Management System)

> **เวอร์ชันปัจจุบัน: V7**

## Project Overview

โครงการ **CS361_G650-14** เป็นระบบสารสนเทศสำหรับรวบรวม นำเสนอ และบริหารจัดการข้อมูลประวัติ ผลงานวิชาการ และภาระงานของอาจารย์ พัฒนาต่อยอดมาจาก **V1 Faculty Profile & Public Output**, **V2 Faculty Workload Repository** และ **V3 Secure Faculty Workspace** จนถึง **V7** ซึ่งเป็นระบบ Serverless บน AWS ที่รองรับการเข้าถึงตามบทบาท (RBAC) ระบบอนุมัติภาระงาน การจัดเก็บหลักฐานแบบ private การกำหนดส่งงาน (Deadline) การบันทึก Audit Log การจำกัดอัตราการเรียกใช้ API (Rate Limiting) การเฝ้าระวังด้วย CloudWatch และ CI/CD อัตโนมัติ

### Project Evolution

- **V1 (Faculty Profile & Public Output):** แสดงประวัติ ผลงานวิชาการ และงานตีพิมพ์ของอาจารย์แบบ Static Web บน Amazon S3 สำหรับผู้ใช้ทั่วไป
- **V2 (Faculty Workload Repository):** เพิ่มคลังข้อมูลภาระงานแยกตามรหัสอาจารย์ ปีการศึกษา และภาคการศึกษา พร้อม Real-time Directory Search
- **V3 (Secure Faculty Workspace):** เพิ่ม Amazon Cognito, Serverless Backend (DynamoDB + API Gateway + Lambda), Private S3 + Pre-signed URLs และ Workflow อนุมัติภาระงาน
- **V4 – V7:** เพิ่มความสามารถด้านความปลอดภัยและการดูแลระบบต่อจาก V3 ได้แก่ Audit Logging, Rate Limiting, การกำหนดส่งงาน (Deadline), Executive Dashboard ที่ Approve/Reject และ Export CSV ได้, การแก้ไขโปรไฟล์ผ่านระบบ, CI/CD ด้วย GitHub Actions + AWS SAM, Monitoring/Alarm และสคริปต์ Teardown/Restore (รายละเอียดในหัวข้อ [Features](#features))

---

## Primary Users & Roles

| บทบาท | สิทธิ์การใช้งาน |
|---|---|
| **Public Users** (ผู้ใช้ทั่วไป / นักศึกษา) | ดูรายชื่อ ประวัติ ความเชี่ยวชาญ และผลงานวิชาการสาธารณะของอาจารย์ ไม่ต้องล็อกอิน |
| **Faculty** (อาจารย์) | ล็อกอินเพื่อจัดการภาระงานของตนเอง แนบหลักฐาน ส่งตรวจสอบ (`Submit`) และแก้ไขโปรไฟล์ตนเอง ทำได้ก่อนกำหนดส่งเท่านั้น |
| **Staff** (เจ้าหน้าที่สาขาวิชา) | ดูภาระงานของทุกคนและทุกสถานะ Approve/Reject ตั้งหรือขยายกำหนดส่ง และ Export CSV |
| **Admin** (ผู้บริหาร) | สิทธิ์เหมือน Staff ในฝั่ง Backend (Lambda ตรวจกลุ่ม `Staff` หรือ `Admin` เท่ากัน) ใช้ดู Executive Dashboard |

---

## Features

### 1. Authentication & Authorization
- **Amazon Cognito User Pool:** OAuth 2.0 / OpenID Connect แบบ Authorization Code Grant + **PKCE (S256)** ผ่าน Hosted UI
- **User Groups (RBAC):** `Faculty`, `Staff`, `Admin`
- **JWT Claims:** ใช้ `cognito:groups` และ `custom:faculty_id` (ถ้าไม่มีจะ fallback เป็น username) ในการตรวจสิทธิ์ที่ Lambda
- **Token ฝั่ง Client:** เก็บ Token และ Auth State ใน `sessionStorage` (`auth.js`) และ `Auth.guard([...])` ป้องกันหน้าที่จำกัดบทบาท

### 2. Database (Amazon DynamoDB)
- **`FacultyWorkloads`:** Partition Key `faculty_id`, Sort Key `term_id` (รูปแบบ `ปีการศึกษา#ภาคเรียน` เช่น `2567#1`) และ GSI `TermStatusIndex` (ค้นตาม `term_id`)
- **`FacultyProfiles`:** ข้อมูลโปรไฟล์อาจารย์ (ย้ายมาจาก `faculties.json` ด้วย `migrate_profiles_to_dynamo.py`)
- **`SystemSettings`:** ค่าตั้งระบบ เช่น กำหนดส่งภาระงาน สร้างโดย SAM stack
- **Workflow Status:** `Draft`, `Pending_Review`, `Approved`, `Rejected`

### 3. Workload Workflow

```
Draft ──ส่งตรวจ──▶ Pending_Review ──Staff/Admin──▶ Approved
  ▲                      │
  └──── Rejected ◀───────┘   (ต้องระบุเหตุผล review_comment)
```

- อาจารย์แก้ไขได้เฉพาะสถานะ `Draft` หรือ `Rejected` และลบได้เฉพาะ `Draft`
- ส่งตรวจได้เฉพาะจาก `Draft` / `Rejected` และ Approve/Reject ได้เฉพาะจาก `Pending_Review` หากผิดลำดับระบบตอบ **HTTP 409**
- Reject ต้องมีเหตุผล ระบบบันทึก `reviewed_by`, `reviewed_at`, `review_comment`
- อาจารย์เห็นภาระงานของตนเองทุกสถานะ ส่วนของผู้อื่นเห็นเฉพาะ `Approved`

หมวดภาระงานแต่ละเทอมมี 4 หมวด: `teaching`, `academic_outputs`, `services_and_admin`, `student_advising`

### 4. Secure Serverless Backend APIs
- **REST API (API Gateway) + Lambda (Python 3.12)** กำหนดทั้งหมดใน `template.yaml` (AWS SAM)
- **Cognito Authorizer** ตรวจ JWT ที่ API Gateway (เฉพาะ `GET /profiles*` และ `GET /settings/deadline` เปิดสาธารณะ)
- **BFLA Protection** (`verify_bfla`): ตรวจกลุ่มผู้ใช้ใน Lambda เช่น การตั้ง Deadline เฉพาะ Staff/Admin
- **BOLA Protection** (`verify_bola`): อาจารย์เข้าถึงได้เฉพาะข้อมูลของตนเอง Staff/Admin ข้ามการตรวจได้

| Lambda | ไฟล์ | Endpoint |
|---|---|---|
| Workloads | `workloads_handler.py` | `GET /workloads`, `GET/PUT/DELETE /workloads/{faculty_id}/{term_id}`, `POST /workloads/{faculty_id}/{term_id}/status` |
| Profiles | `profiles_handler.py` | `GET /profiles`, `GET /profiles/{faculty_id}` (สาธารณะ), `PUT /profiles/{faculty_id}` (เจ้าของหรือ Staff/Admin) |
| Settings | `settings_handler.py` | `GET /settings/deadline` (สาธารณะ), `PUT /settings/deadline` (Staff/Admin) |
| Evidence | `evidence_handler.py` | `POST /evidence/upload-url`, `GET /evidence/download-url` |

### 5. Private Evidence Storage
- **Private S3 Bucket:** บล็อก Public Access 100%, เข้ารหัส SSE (AES256), เปิด Versioning และกำหนด CORS (`infra/evidence-bucket.yaml`)
- **Pre-signed URLs:** Lambda ออก URL ชั่วคราว อัปโหลด (PUT) อายุ 15 นาที / ดาวน์โหลด (GET) อายุ 5 นาที ไฟล์ไม่ผ่าน Lambda
- **ข้อจำกัดไฟล์:** PDF / PNG / JPG ขนาดไม่เกิน 10 MB
- **Key รูปแบบ:** `evidence/<faculty_id>/<term>/<uuid>-<ชื่อไฟล์>.<นามสกุล>` (ตัดอักขระอันตรายและ `../`)
- **สิทธิ์ดาวน์โหลด:** อาจารย์ดูได้เฉพาะไฟล์ใต้ `evidence/<faculty_id ตนเอง>/` ส่วน Staff/Admin ดูได้ทุกไฟล์
- ภาระงานแต่ละรายการเก็บ `evidence_key` และ `evidence_name`

### 6. Deadline Management
- กำหนดส่งเก็บในตาราง `SystemSettings` Staff/Admin ตั้งได้จากหน้า Dashboard โดยไม่ต้อง deploy ใหม่ (ปุ่ม "ขยายเวลาถึงวันศุกร์นี้" หรือกำหนดวันเวลาเอง ล่วงหน้าได้ไม่เกิน 366 วัน)
- หลังเลยกำหนด อาจารย์ส่ง/แก้ไข/ลบภาระงานไม่ได้ (HTTP 403 `DeadlinePassed`) Staff/Admin ได้รับยกเว้น
- ถ้ายังไม่มีค่าในตาราง จะใช้ค่า Environment `SUBMISSION_DEADLINE` (เว้นว่าง = ไม่จำกัดเวลา) เวลาอ้างอิงเขตเวลาไทย (UTC+7)
- หน้า `workload.html` แสดงแถบนับเวลาและล็อกฟอร์มเมื่อหมดเขต

### 7. Dynamic Role-based Frontend
- **AWS Amplify Hosting** (build จาก branch `main`) รองรับ HTTPS สำหรับ Cognito Redirects
- **หน้าเว็บ:** `index.html` (รายชื่อ + ค้นหา), `profile.html` (ประวัติ/ผลงาน/แก้ไขโปรไฟล์), `workload.html` (จัดการภาระงานของอาจารย์), `dashboard.html` (Staff/Admin)
- **Executive Dashboard:** สรุปจำนวนตามสถานะและหมวด, กราฟสัดส่วน, ตัวกรองปี/ภาคเรียน/สถานะ/ชื่อ, ดูรายละเอียดและ Approve/Reject ในหน้าต่าง Modal, **Export CSV**, และตั้งกำหนดส่ง
- **Dynamic UI Controls:** เมนูและปุ่มแสดงตามสิทธิ์ผู้ใช้
- **Mock Mode:** ตั้ง `useMock: true` ใน `config.js` เพื่อรันหน้าเว็บโดยไม่ต่อ AWS

### 8. Logging, Audit Trail & Rate Limiting

**8.1 Audit Logs → Amazon CloudWatch** (`audit_logger.py`)
- เขียน JSON บรรทัดเดียวต่อเหตุการณ์ (`"log_type": "AUDIT"`) เหตุการณ์ที่บันทึก: `WORKLOAD_SUBMITTED`, `WORKLOAD_APPROVED`, `WORKLOAD_REJECTED`, `WORKLOAD_CREATED`, `WORKLOAD_UPDATED`, `WORKLOAD_DELETED`, `PROFILE_UPDATED`, `DEADLINE_UPDATED`
- แต่ละ record มี `timestamp` (UTC), `event_type`, `outcome` (`SUCCESS` / `DENIED` / `CONFLICT` / `LOCKED` / `ERROR`), ผู้กระทำ (`actor`), เป้าหมาย (`target.faculty_id`, `target.term_id`), `status_from` → `status_to`, `source_ip` และ request id
- บันทึกทั้งที่สำเร็จและถูกปฏิเสธ (BOLA/BFLA, ผิดลำดับ, หมดเขต)
- ไม่บันทึก Token, Request body หรือเนื้อหา comment และการเขียน log ไม่ทำให้ request ล้ม
- Error ฝั่ง Server (`"log_type": "ERROR"`) อยู่ใน CloudWatch ส่วน Client เห็นเพียงข้อความทั่วไป

ตัวอย่าง Query ใน CloudWatch Logs Insights:
```
fields timestamp, event_type, outcome, actor.username, target.faculty_id, target.term_id, status_from, status_to
| filter log_type = "AUDIT" and target.faculty_id = "FAC001"
| sort timestamp desc
```

**8.2 Rate Limiting**

| ชั้น | ไฟล์ | การตั้งค่า (default) |
|---|---|---|
| Main API — Stage throttling | `template.yaml` (`MethodSettings`) | 20 rps / burst 40, `POST .../status` 5 rps / burst 10 (มีผลทุกครั้งที่ deploy) |
| Main API — Usage Plan + API key (ทางเลือก) | `infra/apply-rate-limiting.sh` | 10 rps / burst 20 / 10,000 req ต่อวันต่อ API key |
| Evidence API แบบแยก (HTTP API, ทางเลือก) | `infra/evidence-api.yaml` | 20 rps / burst 40, `POST /evidence/upload-url` 5 rps / burst 10 |
| Per-IP (ทางเลือก, มีค่าใช้จ่าย) | `infra/api-waf.yaml` | AWS WAF rate-based rule บล็อก IP ที่เกิน 500 req / 5 นาที |

> Stage throttling เป็น token bucket ที่ทุก client ใช้ร่วมกัน ผู้โจมตีรายเดียวอาจทำให้ผู้ใช้อื่นโดน 429 ไปด้วย หากต้องการจำกัดรายบุคคลจริงให้ deploy `infra/api-waf.yaml`

### 9. Monitoring & Alerts (`infra/api-monitoring.yaml`)
- **Metric Filter 3 ตัว** จาก Audit/Error Log: `AuditDenied`, `WorkflowTransitions`, `LambdaHandledErrors` (namespace `CS361/FacultyWorkspace`)
- **Alarm** เมื่อ DENIED ≥ 10 หรือ API Gateway 4XX (รวม 429) ≥ 200 ภายใน 5 นาที ส่งแจ้งเตือนผ่าน **SNS topic** (ใส่อีเมลผ่านพารามิเตอร์ `AlarmEmail`)
- มี CloudWatch Logs Insights Query สำเร็จรูปสำหรับตรวจสอบ

### 10. CI/CD & Operations
- **GitHub Actions** (`.github/workflows/deploy.yml`)
  - ทุก push/PR: `pytest`, Node test, `cfn-lint template.yaml`, ตรวจ syntax JS
  - push เข้า `main`: `sam build` → `sam deploy` → รอ API Gateway → **Smoke test** (`scripts/smoke-test.sh`) โดย deploy จะทำงานเมื่อตั้ง Variable `DEPLOY_ENABLED=true`
  - Secrets ที่ต้องตั้ง: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` (Learner Lab หมดอายุทุก session)
- **Frontend:** AWS Amplify build จาก branch `main` เอง
- **`scripts/teardown.sh`:** สำรองค่า Deadline แล้วลบ stack (ไม่แตะตาราง Workloads/Profiles, Evidence bucket และ Cognito)
- **`scripts/restore.sh`:** นำค่าที่สำรองไว้กลับเข้า stack ที่สร้างใหม่

---

## Data Structure

### DynamoDB Schema (`FacultyWorkloads`)

```json
{
  "faculty_id": "FAC001",
  "term_id": "2568#1",
  "academic_year": 2568,
  "semester": 1,
  "evaluation_period": "",
  "workflow_status": "Pending_Review",
  "workloads": {
    "teaching": [
      {
        "course": "CS361",
        "hours": 3,
        "evidence_key": "evidence/FAC001/2568-1/<uuid>-cs361.pdf",
        "evidence_name": "cs361.pdf"
      }
    ],
    "academic_outputs": [],
    "services_and_admin": [],
    "student_advising": []
  },
  "reviewed_by": "staff01",
  "reviewed_at": "2026-10-19T10:00:00Z",
  "review_comment": "",
  "created_at": "2026-10-01T09:00:00Z",
  "updated_at": "2026-10-19T10:00:00Z"
}
```

> ฟิลด์ในแต่ละรายการภาระงานขึ้นกับหมวด (เช่น `academic_outputs` มี `title`) ส่วนประวัติการกระทำ (ใคร ทำอะไร เมื่อไร) เก็บเป็น Audit Log ใน CloudWatch ไม่ได้เก็บใน item

---

## Project Structure

```
├── index.html / index.js          # รายชื่ออาจารย์ + ค้นหา
├── profile.html / profile.js      # โปรไฟล์และผลงาน
├── workload.html / workload.js    # ภาระงานของอาจารย์
├── dashboard.html / dashboard.js  # Dashboard Staff/Admin
├── auth.js / api.js / common.js / config.js / style.css
├── workload-repository.js         # Repository ฝั่ง Client (+ test .mjs)
├── template.yaml                  # AWS SAM: API Gateway, Lambda, SystemSettings
├── workloads_handler.py  profiles_handler.py
├── settings_handler.py   evidence_handler.py
├── auth_utils.py  audit_logger.py  deadline_config.py
├── infra/                         # WAF, Monitoring, Rate limiting, Evidence bucket/API, Load test
├── scripts/                       # smoke-test, teardown, restore
├── tests/                         # pytest: audit, deadline, evidence, routing, decode
├── migrate_*_to_dynamo.py  ingest_scholars.py
└── faculties.json / *.schema.json / profile_image/
```

---

## Getting Started

```bash
# ทดสอบ
python -m pytest tests/ -q
npm run test:repository

# ดึง API URL จาก stack ที่ CI/CD deploy (cs361-faculty-workload)
API_URL=$(aws cloudformation describe-stacks --stack-name cs361-faculty-workload \
  --query "Stacks[0].Outputs[?OutputKey=='ApiGatewayInvokeURL'].OutputValue" --output text)

./infra/apply-rate-limiting.sh                        # สร้าง usage plan (ทางเลือก)
REQUIRE_API_KEY=true ./infra/apply-rate-limiting.sh   # บังคับ x-api-key แล้วใส่ใน config.js
API_URL=$API_URL node infra/load-test.mjs             # ทดสอบว่าได้ HTTP 429 เมื่อเกิน limit
```

หลัง deploy ครั้งแรก ให้ตั้ง `api.baseUrl`, `auth.cognitoDomain`, `auth.clientId` ใน `config.js` แล้ว push เพื่อให้ Amplify build หน้าเว็บใหม่

---

## System Architecture

- **AWS Architecture Diagram:** [Click Here](https://drive.google.com/file/d/14H_JWYEHfC-0LmuU8U5sjZdak9ze-6un/view)

สรุป: Browser โหลดเว็บจาก Amplify และล็อกอินผ่าน Cognito → เรียก API Gateway ด้วย JWT (มี Throttling และ WAF ทางเลือก) → Lambda 4 ตัว (workloads, profiles, settings, evidence) → DynamoDB 3 ตาราง และ S3 (หลักฐานแบบ private ผ่าน Pre-signed URL, รูปโปรไฟล์แบบ public read) → Audit Log ไป CloudWatch → Alarm แจ้งเตือนผ่าน SNS ส่วนโค้ดเข้าระบบผ่าน GitHub Actions → CloudFormation (SAM)

---

## Version Comparison

| คุณสมบัติ (Feature) | V1 | V2 | V3 | V7 (Current) |
|---|---|---|---|---|
| **Hosting** | S3 Static | S3 Static | AWS Amplify | **AWS Amplify + CI/CD (GitHub Actions)** |
| **Authentication** | ไม่มี | ไม่มี | Cognito (OAuth 2.0 + PKCE) | **Cognito (OAuth 2.0 + PKCE)** |
| **Authorization** | N/A | N/A | RBAC + BFLA/BOLA | **RBAC + BFLA/BOLA** |
| **Data Storage** | `faculties.json` | Mock JSON | DynamoDB | **DynamoDB (Workloads, Profiles, SystemSettings)** |
| **Backend** | Client-side | Client-side Repository | API Gateway + Lambda | **API Gateway + Lambda ผ่าน AWS SAM** |
| **Evidence Storage** | N/A | N/A | Private S3 + Pre-signed URL | **Private S3 (SSE, Versioning) + Pre-signed URL** |
| **Workflow** | N/A | N/A | Draft → Pending → Approved/Rejected | **เหมือน V3 + ตรวจลำดับสถานะ (409) + Deadline** |
| **Audit Log** | N/A | N/A | N/A | **CloudWatch Audit Log (JSON)** |
| **Rate Limiting** | N/A | N/A | N/A | **Stage throttling, Usage Plan, WAF (ทางเลือก)** |
| **Monitoring** | N/A | N/A | N/A | **Metric Filters + Alarms + SNS** |
| **Dashboard** | N/A | N/A | Executive Dashboard | **Dashboard + Approve/Reject + Export CSV + ตั้ง Deadline** |

---

## Web Application

- **Live Site:** [เปิดหน้าเว็บระบบบน AWS Amplify](https://main.d2eorbfslu1s80.amplifyapp.com/)


---

## Infrastructure & Deployment Automation

### 1. ลิงก์ไฟล์ Configuration, Scripts และ CI/CD Workflow

| หมวดหมู่ | ไฟล์ใน Repository | หน้าที่และการทำงาน |
|---|---|---|
| **Core IaC Template** | [`template.yaml`](template.yaml) | เทมเพลต AWS SAM สร้าง REST API Gateway (`FacultyApi`), Cognito Authorizer, CORS, Stage Throttling, Lambda 4 ฟังก์ชัน (`Workloads`, `Profiles`, `Settings`, `Evidence`) และตาราง `SystemSettings` |
| **CI/CD Workflow** | [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) | GitHub Actions Pipeline รัน Unit Tests (`pytest`, Node test), `cfn-lint`, ตรวจ JS Syntax, `sam build`, `sam deploy` และ `smoke-test.sh` อัตโนมัติ |
| **Operations Scripts** | [`scripts/smoke-test.sh`](scripts/smoke-test.sh) | ทดสอบ API สาธารณะ, CORS Preflight (`OPTIONS`), การปฏิเสธคำขอไม่มี Token (`401`) และการโหลดหน้าเว็บหลัง Deploy |
| | [`scripts/teardown.sh`](scripts/teardown.sh) | สำรองค่า `SubmissionDeadline` ลงโฟลเดอร์ `backup/` แล้วลบ CloudFormation Stack (ไม่กระทบตารางหลัก, S3 และ Cognito) |
| | [`scripts/restore.sh`](scripts/restore.sh) | นำค่า `SubmissionDeadline` ที่สำรองไว้กลับเข้าตาราง `SystemSettings` ของ Stack ที่สร้างใหม่ |
| **Security & Monitoring IaC** | [`infra/evidence-bucket.yaml`](infra/evidence-bucket.yaml) | สร้าง Private S3 Bucket สำหรับเก็บไฟล์หลักฐาน (ปิด Public Access, เข้ารหัส SSE-AES256, Versioning และ CORS) |
| | [`infra/api-monitoring.yaml`](infra/api-monitoring.yaml) | สร้าง CloudWatch Logs Metric Filters, Alarms แจ้งเตือนเมื่อเกิด `DENIED` (403) / `4XX` / `500` ผิดปกติผ่าน SNS และ Saved Queries |
| | [`infra/api-waf.yaml`](infra/api-waf.yaml) | (ทางเลือก) สร้าง AWS WAFv2 WebACL จำกัดอัตราการเรียกใช้ราย IP (500 requests / 5 นาที) |
| **Rate Limiting & Load Test** | [`infra/apply-rate-limiting.sh`](infra/apply-rate-limiting.sh) | ตั้งค่า API Gateway Stage Throttling, Usage Plan โควตารายวัน และ API Key (`x-api-key`) |
| | [`infra/load-test.mjs`](infra/load-test.mjs) | ยิงจำลองโหลดพร้อมกันเพื่อทดสอบการตอบกลับ `HTTP 429 Too Many Requests` |
| **Data Seed & Frontend Config** | [`migrate_profiles_to_dynamo.py`](migrate_profiles_to_dynamo.py) / [`migrate_workloads_to_dynamo.py`](migrate_workloads_to_dynamo.py) | สคริปต์นำข้อมูลโปรไฟล์และภาระงานตั้งต้นเข้าตาราง DynamoDB |
| | [`config.js`](config.js) | ไฟล์กำหนดค่า `api.baseUrl`, `auth.cognitoDomain` และ `auth.clientId` สำหรับฝั่ง Frontend |

---

### 2.ขั้นตอนการสร้างและ Deploy ระบบซ้ำ (Reproducible Deployment Steps)

#### ขั้นตอนที่ 1: เตรียมทรัพยากรตั้งต้นและตั้งค่า GitHub Repository
1. **ทรัพยากรตั้งต้นบน AWS (`us-east-1`):** ตรวจสอบว่ามี IAM Role (`LabRole`), Cognito User Pool (`us-east-1_07XfU83b2`), ตาราง DynamoDB (`FacultyWorkloads` พร้อม GSI `TermStatusIndex` และ `FacultyProfiles`), S3 Bucket (`cstu-workload-evidence-25820166`) และแอป AWS Amplify ที่ผูกกับสาขา `main` เรียบร้อยแล้ว
2. **ตั้งค่า GitHub Secrets (`Settings > Secrets and variables > Actions > Secrets`):**
   - `AWS_ACCESS_KEY_ID`
   - `AWS_SECRET_ACCESS_KEY`
   - `AWS_SESSION_TOKEN` *(ค่าจาก AWS Academy Learner Lab มีอายุประมาณ 4 ชั่วโมง ต้องอัปเดตใหม่ทุกครั้งก่อน Deploy)*
3. **ตั้งค่า GitHub Variables (`Settings > Secrets and variables > Actions > Variables`):**
   - `DEPLOY_ENABLED` = `true` *(จำเป็นสำหรับการเปิด Job `backend`)*
   - `AWS_REGION` = `us-east-1`
   - `STACK_NAME` = `cs361-faculty-workload`
   - `SUBMISSION_DEADLINE` = *(ไม่บังคับ เช่น `2026-11-13T23:59:59+07:00`)*

#### ขั้นตอนที่ 2: ลบ Stack เดิมและสร้าง Infrastructure ใหม่ผ่าน CI/CD
1. **(กรณีทดสอบสร้างซ้ำตั้งแต่ต้น) ลบ Stack เดิมพร้อมสำรองค่าตั้งระบบ:**
   ```bash
   bash scripts/teardown.sh
