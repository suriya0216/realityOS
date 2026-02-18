param(
    [int]$BackendPort = 8200,
    [string]$AdminPassword = "realityos-admin"
)

$ErrorActionPreference = "Stop"

Write-Host "==> Verifying production posture via Python HTTP client"
$script = @'
import sys
import requests

backend_port = int(sys.argv[1])
admin_password = sys.argv[2]
base = f"http://localhost:{backend_port}"

health = requests.get(f"{base}/health", timeout=25)
health.raise_for_status()
health_payload = health.json()
print(f"health.mode={health_payload.get('mode')}")
print(f"health.security_posture={health_payload.get('security_posture')}")

login = requests.post(
    f"{base}/api/v1/admin/login",
    json={"password": admin_password},
    timeout=40,
)
login.raise_for_status()
token = login.json().get("access_token")
if not token:
    raise RuntimeError("Missing access token from login response")

inspection = requests.get(
    f"{base}/api/v1/admin/security/inspection",
    headers={"Authorization": f"Bearer {token}"},
    timeout=40,
)
inspection.raise_for_status()
inspection_payload = inspection.json()

print(f"inspection.overall_status={inspection_payload.get('overall_status')}")
print(f"inspection.perception_mode={inspection_payload.get('perception_mode')}")
print(f"inspection.database_backend={inspection_payload.get('database_backend')}")
print(f"inspection.rate_limit_backend={inspection_payload.get('rate_limit_backend')}")
print(f"inspection.token_blocklist_backend={inspection_payload.get('token_blocklist_backend')}")

failed = [check["code"] for check in inspection_payload.get("checks", []) if check.get("status") == "fail"]
if failed:
    raise RuntimeError("Failing checks: " + ", ".join(failed))

if inspection_payload.get("overall_status") != "pass":
    print("result=warning (no fails, but overall is not pass)")
    sys.exit(0)

print("result=pass")
'@

$script | python - $BackendPort $AdminPassword
if ($LASTEXITCODE -ne 0) {
    throw "Production posture verification failed"
}
