# Changelog

## [0.2.1](https://github.com/JSisques/homelab/compare/v0.2.0...v0.2.1) (2026-11-30)


### Bug Fixes

* **control:** apply each release with the agent of its own tag ([#136](https://github.com/JSisques/homelab/issues/136)) ([aa9e258](https://github.com/JSisques/homelab/commit/aa9e258117960d98007ef0139b882fd5cb5bc7d0))

## [0.2.0](https://github.com/JSisques/homelab/compare/v0.1.0...v0.2.0) (2026-11-30)


### Features

* **control:** refuse a plan that shrinks the disk of an lxc ([#105](https://github.com/JSisques/homelab/issues/105)) ([a50191c](https://github.com/JSisques/homelab/commit/a50191cf09f08e669fbb09998ac9a62d91760a0f))
* **control:** run platform/services.yaml after the base playbook ([#99](https://github.com/JSisques/homelab/issues/99)) ([315fcc8](https://github.com/JSisques/homelab/commit/315fcc8fef26f28a0d07fc845d5e3c37dfcfa193))
* **monitoring:** add a deploy agent dashboard ([#134](https://github.com/JSisques/homelab/issues/134)) ([8838f02](https://github.com/JSisques/homelab/commit/8838f0263a8cd8010f5b759f9a0c2fc15bf925da))
* **monitoring:** add an availability dashboard ([#135](https://github.com/JSisques/homelab/issues/135)) ([1e428f0](https://github.com/JSisques/homelab/commit/1e428f0cef88a44c36031c1100542c028cd7e72a))
* **monitoring:** add an LXC overview dashboard ([#133](https://github.com/JSisques/homelab/issues/133)) ([911b69c](https://github.com/JSisques/homelab/commit/911b69ca5735288cd35be42c790c8ba703296107))
* **monitoring:** alert on a failed deploy, a stale agent and a held release ([#125](https://github.com/JSisques/homelab/issues/125)) ([62a5cd1](https://github.com/JSisques/homelab/commit/62a5cd12ddeef4b74def5759190d991019957328))
* **monitoring:** alert when a container is down or keeps restarting ([#132](https://github.com/JSisques/homelab/issues/132)) ([acb07c4](https://github.com/JSisques/homelab/commit/acb07c4316c75dacf38603bf05fbef950f1f31be))
* **monitoring:** alert when a filesystem is almost full ([#130](https://github.com/JSisques/homelab/issues/130)) ([b4019c6](https://github.com/JSisques/homelab/commit/b4019c60331e62c9ebaf2f89806fa9384ed77914))
* **monitoring:** alert while the deployed version differs from the latest release ([#128](https://github.com/JSisques/homelab/issues/128)) ([7021c47](https://github.com/JSisques/homelab/commit/7021c4766a859672eabf9085a2ea62b828a2c217))
* **monitoring:** check availability with the blackbox exporter ([#122](https://github.com/JSisques/homelab/issues/122)) ([a896e41](https://github.com/JSisques/homelab/commit/a896e41727c76cd8c7f1eaf561725d7b617fe52d))
* **monitoring:** define the monitoring lxc ([#110](https://github.com/JSisques/homelab/issues/110)) ([3b6b19b](https://github.com/JSisques/homelab/commit/3b6b19b6f0b144cfba1b4e513b8962d575d17fa8))
* **monitoring:** run grafana with its data sources from git ([#120](https://github.com/JSisques/homelab/issues/120)) ([37aa2c9](https://github.com/JSisques/homelab/commit/37aa2c9463f15ea273c6a537d907dad56d34fdb5))
* **monitoring:** run loki with 30 days of retention ([#113](https://github.com/JSisques/homelab/issues/113)) ([c59e678](https://github.com/JSisques/homelab/commit/c59e67894077759e25b8c525fac0b1ba26135708))
* **monitoring:** run prometheus and scrape every alloy endpoint ([#111](https://github.com/JSisques/homelab/issues/111)) ([69f7fe1](https://github.com/JSisques/homelab/commit/69f7fe13b3a43ae2a56a10ee8988bdab358cec4b))
* **monitoring:** send alerts to telegram through alertmanager ([#116](https://github.com/JSisques/homelab/issues/116)) ([07d2f68](https://github.com/JSisques/homelab/commit/07d2f689ba0d0c99ac850d504c09020831108700)), closes [#87](https://github.com/JSisques/homelab/issues/87)
* **monitoring:** send the dead man's switch heartbeat to healthchecks.io ([#129](https://github.com/JSisques/homelab/issues/129)) ([fffe2f4](https://github.com/JSisques/homelab/commit/fffe2f4070684527cabfe881b6d27c337fa01b39))
* **platform:** deliver to each lxc only the secrets it declares ([#108](https://github.com/JSisques/homelab/issues/108)) ([3c54cff](https://github.com/JSisques/homelab/commit/3c54cff4316d2cad9d81c4e05f779c35b82a5748))
* **platform:** deploy the compose project of every lxc ([#100](https://github.com/JSisques/homelab/issues/100)) ([9df1421](https://github.com/JSisques/homelab/commit/9df14216d854cb92e0592c8b8980a6cf42f35113))
* **platform:** install grafana alloy on the proxmox host ([#72](https://github.com/JSisques/homelab/issues/72)) ([44534df](https://github.com/JSisques/homelab/commit/44534dfe986495fd7cade343cfe1531029ec54d3))
* **platform:** make the lxc disk size configurable ([#102](https://github.com/JSisques/homelab/issues/102)) ([50d4d0b](https://github.com/JSisques/homelab/commit/50d4d0bde0a640ddc8d4aa131bf2dcdef5f7bd30))
* **platform:** publish container state as a textfile metric in every lxc ([#131](https://github.com/JSisques/homelab/issues/131)) ([90dfdb6](https://github.com/JSisques/homelab/commit/90dfdb6fd75b77cd341adc9f5d6b140080d58a52))
* **platform:** recreate changed services, retry compose and delete removed files ([#101](https://github.com/JSisques/homelab/issues/101)) ([0d00d3e](https://github.com/JSisques/homelab/commit/0d00d3e5140fc40aff18191ef7138b740eeec5e7))
* **platform:** refuse a compose service that does not restart unless stopped ([#115](https://github.com/JSisques/homelab/issues/115)) ([6aae756](https://github.com/JSisques/homelab/commit/6aae75617fcea36d299dd425cec3ab8de41dc6c7))
* **platform:** send docker container logs to the journal ([#104](https://github.com/JSisques/homelab/issues/104)) ([da255d4](https://github.com/JSisques/homelab/commit/da255d4f9035e1d9c7109f59ba154ec1517884b0))
* **platform:** ship the journal of every lxc and the host to loki ([#119](https://github.com/JSisques/homelab/issues/119)) ([afac650](https://github.com/JSisques/homelab/commit/afac650f91b7f05e90f79c4ddcef53a50c199dea))

## 0.1.0 (2026-11-29)


### Features

* **control:** add the bootstrap script that creates the control LXC and installs the agent ([#66](https://github.com/JSisques/homelab/issues/66)) ([471b69d](https://github.com/JSisques/homelab/commit/471b69d665fbde5c67444cf69091e27188a65a11))
* **control:** apply a release with OpenTofu and Ansible behind the plan guard ([#62](https://github.com/JSisques/homelab/issues/62)) ([a28e868](https://github.com/JSisques/homelab/commit/a28e868ab58bd6a58d76079756adfb4d07bf725f))
* **control:** define the control LXC ([#54](https://github.com/JSisques/homelab/issues/54)) ([dbb0fa2](https://github.com/JSisques/homelab/commit/dbb0fa2021209634ae06776b517bce4f51252eb4))
* **control:** detect new releases against the deployed version ([#58](https://github.com/JSisques/homelab/issues/58)) ([418eae6](https://github.com/JSisques/homelab/commit/418eae68f87643d5113591994421c7192f81878f))
* **control:** health-check the changed containers after a deploy ([#63](https://github.com/JSisques/homelab/issues/63)) ([15ce17e](https://github.com/JSisques/homelab/commit/15ce17e57d665b260ef3fd63cd26cd62cd068e33))
* **control:** hold releases above DEPLOY_MAX_MAJOR ([#60](https://github.com/JSisques/homelab/issues/60)) ([2f901c4](https://github.com/JSisques/homelab/commit/2f901c4033e07a87b7030a53ec071a401aa8e34c))
* **control:** publish deploy metrics through the Alloy textfile directory ([#64](https://github.com/JSisques/homelab/issues/64)) ([dd775a6](https://github.com/JSisques/homelab/commit/dd775a627d83c980ee4ec1a0e2f0ae6fd5edd171))
* **control:** remember failed versions and never retry them ([#61](https://github.com/JSisques/homelab/issues/61)) ([1d03196](https://github.com/JSisques/homelab/commit/1d03196a324a05a34bf8e3e454e7f71808f1f68f))
* **control:** run the deploy agent every 5 minutes with a systemd timer ([#65](https://github.com/JSisques/homelab/issues/65)) ([e5a0d96](https://github.com/JSisques/homelab/commit/e5a0d9634d48352a673419f403da21feff852c1a))
* **control:** scaffold the deploy agent with ruff and pytest in CI ([#55](https://github.com/JSisques/homelab/issues/55)) ([9bcf5a5](https://github.com/JSisques/homelab/commit/9bcf5a502c7f90834df85e32b9bd9be59b803f64))
* **platform:** add the host reboot maintenance window ([#67](https://github.com/JSisques/homelab/issues/67)) ([4734dcf](https://github.com/JSisques/homelab/commit/4734dcf92117125c830f6c9e247f567b3635b655))
* **platform:** add the OpenTofu foundation with an encrypted S3 backend ([#42](https://github.com/JSisques/homelab/issues/42)) ([eeefa40](https://github.com/JSisques/homelab/commit/eeefa40e185fe5d589b6bc9cb96aeef7f6a385c0)), closes [#14](https://github.com/JSisques/homelab/issues/14)
* **platform:** add the platform base role with Docker ([#52](https://github.com/JSisques/homelab/issues/52)) ([b21bc73](https://github.com/JSisques/homelab/commit/b21bc7315aaf06cf1da432916e786a36d0d3a31c))
* **platform:** configure the Proxmox host repositories and updates with Ansible ([#46](https://github.com/JSisques/homelab/issues/46)) ([1d7ccc1](https://github.com/JSisques/homelab/commit/1d7ccc1ccd494e678bd6211398ce7ab0652dc20e)), closes [#16](https://github.com/JSisques/homelab/issues/16)
* **platform:** create the LXC base module ([#50](https://github.com/JSisques/homelab/issues/50)) ([194e8fc](https://github.com/JSisques/homelab/commit/194e8fc86dce394e50a6402b1dd616dace18e536))
* **platform:** generate the Proxmox auto-install ISO from an answer.toml template ([#45](https://github.com/JSisques/homelab/issues/45)) ([aa83d57](https://github.com/JSisques/homelab/commit/aa83d57cd36495385dc21eb08a387153b4209e1c)), closes [#15](https://github.com/JSisques/homelab/issues/15)
* **platform:** install Grafana Alloy in every LXC ([#53](https://github.com/JSisques/homelab/issues/53)) ([dc44840](https://github.com/JSisques/homelab/commit/dc4484072390a7225ff04078bb947e35efcf4c38))
* **platform:** manage the Proxmox host network bridge with Ansible ([#49](https://github.com/JSisques/homelab/issues/49)) ([caee118](https://github.com/JSisques/homelab/commit/caee118c5975e21717843c66d003026e7a781f80))
* **platform:** mount the NAS on the Proxmox host ([#48](https://github.com/JSisques/homelab/issues/48)) ([0457ac9](https://github.com/JSisques/homelab/commit/0457ac96a971fb388e7f04133bd6372e37139a5f))
