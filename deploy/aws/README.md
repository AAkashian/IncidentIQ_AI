# AWS demo deployment

This path prepares one EC2 host for the Compose stack. It uses the Compose PostgreSQL container as self-hosted PostgreSQL, with named persistent volumes for database, incident, Qdrant, Redis, Prometheus, and Caddy state. Use a managed RDS instance for a longer-lived production system.

## 1. Create the host

The Terraform files create an Ubuntu 24.04 EC2 host, encrypted gp3 root volume, an instance profile for Systems Manager, and a security group that exposes ports 80 and 443 only. There is no SSH ingress. Select an existing VPC and public subnet with an internet gateway route.

```powershell
Set-Location deploy/aws/terraform
Copy-Item terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your VPC, subnet, and public repository URL.
terraform init
terraform plan
```

Review the plan and expected AWS charges. Only then apply it from an AWS-configured terminal. The user data installs Docker Engine and Compose, then clones the repository to `/opt/incidentiq`. This repository does not apply Terraform or create AWS resources automatically.

## 2. Configure the DNS name and secrets

Create a DNS A record for the Terraform `public_dns` output. Connect to the host with AWS Systems Manager Session Manager. Copy `.env.example` to `/opt/incidentiq/.env`, set its permissions to `600`, and configure values before starting Compose:

- `CADDY_DOMAIN` must match the public DNS record.
- Set `INCIDENTIQ_AUTH_ENABLED=1` and `INCIDENTIQ_JWT_SECRET` to a random value of at least 32 characters.
- Generate an Argon2 password hash on a trusted workstation with `python security.py`, then place the username, hash, and role in `INCIDENTIQ_USERS_JSON`.
- Replace `DB_PASSWORD` and `GRAFANA_ADMIN_PASSWORD`. A random hexadecimal `DB_PASSWORD` is URL-safe.
- Set `INCIDENTIQ_CHECKPOINT_BACKEND=postgres` and `INCIDENTIQ_CHECKPOINT_DB_URL=postgresql://incidentiq_app:<same-db-password>@postgres:5432/incidentiq_dev` to keep LangGraph checkpoints in PostgreSQL.
- Set `INCIDENTIQ_IMAGE=ghcr.io/<owner>/<repository>:main`. The CI workflow publishes this image after successful pushes to `main` or `master`; make the GHCR package public for unauthenticated pulls, or configure a protected registry credential on the host.
- Add model provider keys only if you want LLM planning or assistant calls. Rule-based planning and deterministic RCA work without an API key.

Do not place credentials in `terraform.tfvars`, cloud-init/user data, GitHub source files, or the Git repository. Keep `.env` only on the host with owner-only permissions.

## 3. Start HTTPS services

```bash
cd /opt/incidentiq
docker compose pull api
docker compose --profile edge up -d --no-build --pull always
docker compose ps
```

Caddy requests and renews a certificate after DNS points to the instance and ports 80/443 are reachable. The API, PostgreSQL, Redis, Qdrant, Prometheus, and Grafana host ports bind to loopback; Caddy is the public entry point. Grafana's password is not the app's JWT login.

## 4. Manual GitHub Actions deployment

The repository's **Deploy IncidentIQ to EC2** workflow is manually dispatched. Configure GitHub OIDC for an AWS role and add repository secrets `AWS_ROLE_ARN` and `AWS_INSTANCE_ID`; set the `AWS_REGION` repository variable. Scope the role to `ssm:SendCommand` and `ssm:GetCommandInvocation` for the demo instance and `AWS-RunShellScript`. The workflow asks Systems Manager to pull the published GHCR image and recreate the Compose API/Caddy stack.

## Data and cost boundary

This is a single-host portfolio deployment, not a multi-AZ service. The Compose database and named volumes are on the EC2 root disk; enable backups before using valuable data. Terraform requests a `t3.large` by default because API, PostgreSQL, Qdrant, Redis, and monitoring share one host. Check regional pricing and adjust the size before applying. For a managed database, migrate the Compose `DB_HOST`/port configuration to RDS and keep the database in private subnets; the repo template intentionally defaults to the simpler self-hosted demo.
