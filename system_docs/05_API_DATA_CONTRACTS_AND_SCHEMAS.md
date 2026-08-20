# OpenAPI v3.1 Specification: Data Contracts & Payload Schemas

## 1. OpenAPI v3.1 Rest API Specification

```yaml
openapi: 3.1.0
info:
  title: SmartClass EAP Biometric API
  description: Enterprise REST API for biometric batch enrollment, edge bundle compilation, session refreshes, and DPDP compliance.
  version: 2.4.0
servers:
  - url: https://api.smartclass.ai/api/v2
    description: Production EAP Gateway Cluster

paths:
  /enroll/batch:
    post:
      summary: Submit Manifest & Photo Archive Batch Ingestion
      operationId: submitBatchEnrollment
      requestBody:
        required: true
        content:
          multipart/form-data:
            schema:
              type: object
              required:
                - manifest
                - photo_archive
              properties:
                manifest:
                  type: string
                  format: binary
                  description: CSV file containing student metadata and section assignments.
                photo_archive:
                  type: string
                  format: binary
                  description: Zip archive containing raw onboarding JPEG/PNG face photos.
      responses:
        '202':
          description: Batch Ingestion Accepted and Queued
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/BatchIngestResponse'
        '400':
          $ref: '#/components/responses/400BadRequest'
        '422':
          $ref: '#/components/responses/422ValidationError'

  /edge/bundle/{target_cohort}:
    get:
      summary: Download Encrypted Edge FAISS Search Bundle
      operationId: downloadEdgeBundle
      parameters:
        - name: target_cohort
          in: path
          required: true
          schema:
            type: string
          example: "2026_CSE_A"
      responses:
        '200':
          description: Binary ZIP Bundle Containing faiss_index.bin and student_map.json
          content:
            application/zip:
              schema:
                type: string
                format: binary
        '404':
          $ref: '#/components/responses/404NotFound'

  /students/{id}/sessions/refresh:
    post:
      summary: Incremental Biometric Photo Refresh Endpoint
      operationId: refreshStudentSession
      parameters:
        - name: id
          in: path
          required: true
          schema:
            type: string
            format: uuid
      requestBody:
        required: true
        content:
          multipart/form-data:
            schema:
              type: object
              required:
                - photos
              properties:
                photos:
                  type: array
                  items:
                    type: string
                    format: binary
      responses:
        '200':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/SessionRefreshResponse'

  /students/{id}/deactivate:
    post:
      summary: Soft-Delete Student (Exclude from Edge Bundles)
      operationId: deactivateStudent
      parameters:
        - name: id
          in: path
          required: true
          schema:
            type: string
            format: uuid
      responses:
        '200':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ActionSuccessResponse'

  /students/{id}/purge:
    delete:
      summary: DPDP Act Permanent Biometric Cascade Purge
      operationId: purgeStudentBiometrics
      parameters:
        - name: id
          in: path
          required: true
          schema:
            type: string
            format: uuid
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - compliance_reason
                - operator_id
              properties:
                compliance_reason:
                  type: string
                  example: "DPDP_ACT_2023_RIGHT_TO_BE_FORGOTTEN"
                operator_id:
                  type: string
                  example: "DPO_OFFICER_9046"
      responses:
        '200':
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/PurgeAuditResponse'

components:
  schemas:
    BatchIngestResponse:
      type: object
      required:
        - batch_id
        - status
        - total_records
        - estimated_completion_seconds
      properties:
        batch_id:
          type: string
          example: "bch_9046_2026_cse_a"
        status:
          type: string
          example: "QUEUED"
        total_records:
          type: integer
          example: 360
        estimated_completion_seconds:
          type: integer
          example: 85

    SessionRefreshResponse:
      type: object
      required:
        - student_id
        - new_session_version
        - generated_subcenters
      properties:
        student_id:
          type: string
          format: uuid
          example: "c4b9e280-9046-4b2a-8f12-32a104bc9012"
        new_session_version:
          type: integer
          example: 2
        generated_subcenters:
          type: integer
          example: 4

    ActionSuccessResponse:
      type: object
      required:
        - success
        - message
      properties:
        success:
          type: boolean
          example: true
        message:
          type: string
          example: "Student successfully deactivated."

    PurgeAuditResponse:
      type: object
      required:
        - success
        - purged_student_id
        - audit_record_hash
      properties:
        success:
          type: boolean
          example: true
        purged_student_id:
          type: string
          format: uuid
          example: "c4b9e280-9046-4b2a-8f12-32a104bc9012"
        audit_record_hash:
          type: string
          example: "4f8a9b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b2c3d4e5f6a7b8c9d0e1f2a"

    ProblemDetails:
      type: object
      required:
        - type
        - title
        - status
        - detail
        - instance
        - error_code
      properties:
        type:
          type: string
          example: "https://api.smartclass.ai/errors/BIOMETRIC_QUALITY_TOO_LOW"
        title:
          type: string
          example: "Biometric Quality Verification Failed"
        status:
          type: integer
          example: 422
        detail:
          type: string
          example: "Submitted photo array failed similarity thresholding (Cosine Sim < 0.48)."
        instance:
          type: string
          example: "/api/v2/students/c4b9e280-9046-4b2a-8f12-32a104bc9012/sessions/refresh"
        error_code:
          type: string
          example: "ERR_EAP_COSINE_GATE_REJECT"

  responses:
    400BadRequest:
      description: Invalid Payload Format
      content:
        application/problem+json:
          schema:
            $ref: '#/components/schemas/ProblemDetails'
    404NotFound:
      description: Target Resource Not Found
      content:
        application/problem+json:
          schema:
            $ref: '#/components/schemas/ProblemDetails'
    422ValidationError:
      description: Biometric Validation Failure
      content:
        application/problem+json:
          schema:
            $ref: '#/components/schemas/ProblemDetails'
```

---

## 2. Complete RFC 7807 Error Response Examples

### 2.1 Biometric Quality Rejection (HTTP 422)
```json
{
  "type": "https://api.smartclass.ai/errors/BIOMETRIC_QUALITY_TOO_LOW",
  "title": "Biometric Quality Verification Failed",
  "status": 422,
  "detail": "Submitted photo array failed similarity thresholding (Cosine Sim = 0.39 < 0.48 threshold).",
  "instance": "/api/v2/students/c4b9e280-9046-4b2a-8f12-32a104bc9012/sessions/refresh",
  "error_code": "ERR_EAP_COSINE_GATE_REJECT",
  "timestamp": "2026-08-20T19:48:12Z"
}
```

### 2.2 Anti-Spoofing Failure Rejection (HTTP 422)
```json
{
  "type": "https://api.smartclass.ai/errors/SPOOF_ATTACK_DETECTED",
  "title": "Liveness Verification Rejected",
  "status": 422,
  "detail": "MiniFASNet classifier identified 2D paper print artifact (Liveness score = 0.12 < 0.85).",
  "instance": "/api/v2/enroll/batch",
  "error_code": "ERR_EAP_SPOOF_CLASSIFIED",
  "timestamp": "2026-08-20T19:48:15Z"
}
```
