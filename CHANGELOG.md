# Changelog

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
