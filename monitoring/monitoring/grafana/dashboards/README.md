# Grafana dashboards

Every `*.json` file in this folder is a dashboard, loaded into the `Homelab` folder of Grafana by [`provisioning/dashboards/dashboards.yaml`](../provisioning/dashboards/dashboards.yaml). See [Grafana](../../../../docs/operations/observability.md#grafana).

The homepage links to each one in its Dashboards group, by its `title` at `/d/<uid>`, with the first sentence of its `description` ([#305](https://github.com/JSisques/homelab/issues/305)): a dashboard added here appears there with the next deploy. See [Homepage](../../../../docs/operations/network.md#homepage).
