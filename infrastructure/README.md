# Infrastructure Directory

Per Phase 1 scope restrictions, containerization (Dockerfiles, Docker Compose) and Kubernetes manifests (Deployments, StatefulSets, Services, Helm charts, Argo CD, Prometheus/Grafana) are **not** included in this phase and will be authored in subsequent learning phases.

## Included Assets

- `postgres/init-databases.sql`: SQL bootstrap script creating the 7 logical PostgreSQL databases (`auth_db`, `product_db`, `order_db`, `inventory_db`, `payment_db`, `notification_db`, `user_db`) on a single PostgreSQL server instance.
