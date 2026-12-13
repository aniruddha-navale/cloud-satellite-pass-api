# Satellite Pass API

[![CI](https://github.com/aniruddha-navale/satellite-pass-api/actions/workflows/ci.yml/badge.svg)](https://github.com/aniruddha-navale/satellite-pass-api/actions/workflows/ci.yml)

A containerised REST API that predicts when a satellite is visible from a ground station, with everything needed to run it on Kubernetes in Azure: a hardened Docker image, a Helm chart with autoscaling, Terraform for AKS and a container registry, and a CI pipeline that tests, scans and validates every layer.

The orbital mechanics come from my [orbit-pass-predictor](https://github.com/aniruddha-navale/orbit-pass-predictor) package (SGP4 with CelesTrak data, validated against Vallado test cases and Skyfield); this repository is about serving it reliably.

## API

| Endpoint | Description |
| --- | --- |
| `GET /health` | Liveness and readiness check |
| `GET /satellites?group=stations` | Satellites in a CelesTrak group |
| `GET /passes?name=ISS (ZARYA)&lat=49.61&lon=6.13&hours=24&min_el=10` | Passes over a station |
| `GET /docs` | Interactive OpenAPI documentation |

Example response (shortened):

```json
{
  "satellite": "ISS (ZARYA)",
  "norad_id": 25544,
  "station": {"name": "station", "lat": 49.6116, "lon": 6.1319, "alt_km": 0.3},
  "passes": [
    {"rise": "2026-12-14T07:14:29Z", "set": "2026-12-14T07:21:12Z",
     "max_elevation_deg": 83.5, "rise_azimuth_deg": 255.0, "set_azimuth_deg": 73.0}
  ]
}
```

TLEs are downloaded from CelesTrak and cached in memory for an hour (`TLE_CACHE_SECONDS`). Input is validated (latitude, longitude, window length, elevation mask), unknown satellites return 404 and CelesTrak outages return 502.

## Run locally

```bash
pip install -r requirements-dev.txt
python -m pytest
uvicorn app.main:app --reload            # http://localhost:8000/docs

docker build -t satellite-pass-api .
docker run -p 8000:8000 satellite-pass-api
```

## Deploy to Azure Kubernetes Service

```bash
# 1. Infrastructure: resource group, container registry, AKS cluster, AcrPull role for the cluster
cd terraform
terraform init
terraform apply -var subscription_id=<your-subscription-id>

# 2. Cluster credentials
$(terraform output -raw get_credentials_command)

# 3. Application
helm upgrade --install satpass ../helm/satellite-pass-api \
  --set image.repository=ghcr.io/aniruddha-navale/satellite-pass-api --set image.tag=0.1.0
kubectl port-forward svc/satpass 8080:80
```

To use the private registry created by Terraform instead, push the image to `$(terraform output -raw acr_login_server)` and set `image.repository` accordingly; the cluster can already pull from it through its managed identity.

## Security and reliability choices

| Layer | Choice |
| --- | --- |
| Image | Multi-stage build, slim base, no build tools at runtime, runs as UID 10001, Docker health check |
| Kubernetes | Non-root, read-only root filesystem, all capabilities dropped, seccomp RuntimeDefault, no privilege escalation |
| Availability | Readiness and liveness probes on `/health`, 2 to 5 replicas with CPU-based autoscaling, resource requests and limits |
| Azure | Cluster pulls from ACR through its managed identity (AcrPull role), registry admin user disabled, no stored credentials |

## CI pipeline

Every push runs four jobs:

| Job | Checks |
| --- | --- |
| `test` | Ruff lint and pytest (API contract, validation, error codes, pass results against a reference case) |
| `container` | Docker build, smoke test of the running container, Trivy scan failing on fixable critical CVEs, publish to GitHub Container Registry |
| `helm` | `helm lint` and Kubernetes schema validation of the rendered manifests with kubeconform |
| `terraform` | `terraform fmt -check`, `init` and `validate` |

The Terraform is validated in CI but not applied, because applying it creates billable Azure resources.

## Project layout

```
app/main.py                       FastAPI application
tests/                            API tests with an offline TLE fixture
Dockerfile                        multi-stage, non-root image
helm/satellite-pass-api/          Deployment, Service, HorizontalPodAutoscaler
terraform/                        Azure resource group, ACR, AKS, role assignment
.github/workflows/ci.yml          test, container, helm and terraform jobs
```

## Author

Aniruddha Navale, MSc Space Technologies and Business, University of Luxembourg. AWS DevOps Engineer Professional and Azure DevOps Engineer Expert certified. Built in December 2026.

## License

MIT, see [LICENSE](LICENSE).
