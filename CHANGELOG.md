# Changelog

## [0.6.0](https://github.com/JSisques/homelab/compare/v0.5.0...v0.6.0) (2026-12-22)


### Features

* **ai:** give Hermes its memory with Hindsight in local mode ([#319](https://github.com/JSisques/homelab/issues/319)) ([3f171c1](https://github.com/JSisques/homelab/commit/3f171c1f4091a6f34fb23ea0008d92b124694d2a))
* **ai:** keep every hermes-gateway plan summary within a budget so the approval line is never cut ([#328](https://github.com/JSisques/homelab/issues/328)) ([#333](https://github.com/JSisques/homelab/issues/333)) ([4281923](https://github.com/JSisques/homelab/commit/4281923496ef9c58f536fbaf34bc9bc86364323c))
* **ai:** run Hermes in LXC 212 over Telegram ([#318](https://github.com/JSisques/homelab/issues/318)) ([dc1283f](https://github.com/JSisques/homelab/commit/dc1283fdc7325eade0e4bc46778d42e31080cb3f))
* **ai:** run hermes-gateway in LXC 213 with its approval bot and action log ([#322](https://github.com/JSisques/homelab/issues/322)) ([b0e95de](https://github.com/JSisques/homelab/commit/b0e95de9a0150e610ba03ee7a80fbc018560b761))
* **ai:** run Hermes's code without network and browse through the allowlist ([#321](https://github.com/JSisques/homelab/issues/321)) ([be1be90](https://github.com/JSisques/homelab/commit/be1be908e691bc809b8dc86ef4bda2475447205e))
* **ai:** sort Gmail through hermes-gateway, which cannot send ([#325](https://github.com/JSisques/homelab/issues/325)) ([3cc3ac8](https://github.com/JSisques/homelab/commit/3cc3ac82de351ca132d0f495d61481e30d42606e))
* **platform:** define VMs in OpenTofu from storage/vm.yaml ([#315](https://github.com/JSisques/homelab/issues/315)) ([a869fc5](https://github.com/JSisques/homelab/commit/a869fc5fb1a3065c7394f84255e3f86ce1eff338))
* **storage:** back up service data daily to Proxmox Backup Server and S3 ([#317](https://github.com/JSisques/homelab/issues/317)) ([87f4cd3](https://github.com/JSisques/homelab/commit/87f4cd3cc9a79c919f130c82056009ddd2b4ae58))
* **storage:** install Proxmox Backup Server in VM 211 with its datastore on the NAS ([#316](https://github.com/JSisques/homelab/issues/316)) ([50d2e7c](https://github.com/JSisques/homelab/commit/50d2e7ccb89d5e9e6ac3593d9e92f056db51f813))


### Bug Fixes

* **ai:** refuse a plan at the caps before its summary reads Gmail ([#326](https://github.com/JSisques/homelab/issues/326)) ([#331](https://github.com/JSisques/homelab/issues/331)) ([f6e0827](https://github.com/JSisques/homelab/commit/f6e082773ea8881e03ddc2138a2be8e41e7d579e))
* **ai:** validate the arguments of the hermes-gateway Gmail tools before calling Gmail ([#327](https://github.com/JSisques/homelab/issues/327)) ([#332](https://github.com/JSisques/homelab/issues/332)) ([50c8399](https://github.com/JSisques/homelab/commit/50c83998eb221100d4e559d5b8d8330311a8e3b1))
* **ci:** wait for Proxmox Backup Server to be ready in the Service backup check ([#323](https://github.com/JSisques/homelab/issues/323)) ([#329](https://github.com/JSisques/homelab/issues/329)) ([569a379](https://github.com/JSisques/homelab/commit/569a379e2e706aaee3a88a7d977508c9ffc6534c))

## [0.5.0](https://github.com/JSisques/homelab/compare/v0.4.1...v0.5.0) (2026-12-20)


### Features

* **ai:** let the owner's Engram token reach every project ([#310](https://github.com/JSisques/homelab/issues/310)) ([2a1a4b9](https://github.com/JSisques/homelab/commit/2a1a4b9d612dd70f26d435e49843ef67f92d46e6))
* **network:** add the owner's phone as a WireGuard peer ([#309](https://github.com/JSisques/homelab/issues/309)) ([9042a52](https://github.com/JSisques/homelab/commit/9042a52074a3627841743e4b7b49941fd7569599))
* **network:** make the homepage a start page with categories and widgets ([#312](https://github.com/JSisques/homelab/issues/312)) ([6daeec3](https://github.com/JSisques/homelab/commit/6daeec36174e8cbdaf68dc930bfadcb01d71dc8f))


### Bug Fixes

* **monitoring:** readable Check history with only current checks ([#314](https://github.com/JSisques/homelab/issues/314)) ([aa7097e](https://github.com/JSisques/homelab/commit/aa7097ef791bf702bc04fcec3fa45f36bad5b011))

## [0.4.1](https://github.com/JSisques/homelab/compare/v0.4.0...v0.4.1) (2026-12-15)


### Bug Fixes

* **monitoring:** readable availability dashboard with the route probes ([#304](https://github.com/JSisques/homelab/issues/304)) ([039cd0e](https://github.com/JSisques/homelab/commit/039cd0e000df78132b511efc64c7d005d6146ded))
* **network:** advertise 192.168.0.0/23 so home devices reach the LAN directly ([#303](https://github.com/JSisques/homelab/issues/303)) ([f2c5f76](https://github.com/JSisques/homelab/commit/f2c5f76d8a2c6d2524c0a8353822d5e3322aac15))
* **network:** ship the proxmox.yaml homepage needs to stay up ([#302](https://github.com/JSisques/homelab/issues/302)) ([ed8c1cb](https://github.com/JSisques/homelab/commit/ed8c1cbd39e4f5c2d46796948fb54f480e884075))
* **platform:** run the parsed read-only tasks in check mode ([#297](https://github.com/JSisques/homelab/issues/297)) ([846cfc4](https://github.com/JSisques/homelab/commit/846cfc4ab08f34f8bb4d1d8f7d37a94473bc91a6))

## [0.4.0](https://github.com/JSisques/homelab/compare/v0.3.3...v0.4.0) (2026-12-13)


### Features

* **ai:** give smith a Playwright MCP server confined to the container's own servers ([#275](https://github.com/JSisques/homelab/issues/275)) ([08ce2ae](https://github.com/JSisques/homelab/commit/08ce2ae28270f474282d60ac5da893d3a3f6999d))
* **ai:** let the owner merge pilot pull requests and alert on other merges ([#280](https://github.com/JSisques/homelab/issues/280)) ([10c7ea9](https://github.com/JSisques/homelab/commit/10c7ea9a202ba5a6d19a6e741018bdbd2c119b5b))
* **ai:** redo a smith issue whose pull request the owner closed ([#282](https://github.com/JSisques/homelab/issues/282)) ([2317f50](https://github.com/JSisques/homelab/commit/2317f50726a9de48e1c0572c6cf47f68e7843765))
* **ai:** remove old smith work container images after every run ([#260](https://github.com/JSisques/homelab/issues/260)) ([1e10b7d](https://github.com/JSisques/homelab/commit/1e10b7da9ebf355ed4821728892a622931b72c02))
* **control:** publish the deploy agent's progress while a release is applied ([#240](https://github.com/JSisques/homelab/issues/240)) ([3dfa086](https://github.com/JSisques/homelab/commit/3dfa08658f9d8a3f790d6f72c470ca1be604a81f))
* **control:** publish which LXC each playbook of a deploy has finished ([#243](https://github.com/JSisques/homelab/issues/243)) ([366b6ea](https://github.com/JSisques/homelab/commit/366b6ead4575686c0121aa5aaff63bff4e0a481b))
* **monitoring:** alert when a deploy runs longer than 50 minutes ([#246](https://github.com/JSisques/homelab/issues/246)) ([23695df](https://github.com/JSisques/homelab/commit/23695df67c809b0a1e3dabdbb7cd6cad8a211b11))
* **monitoring:** alert when Tailscale is not connected ([#259](https://github.com/JSisques/homelab/issues/259)) ([2a123e4](https://github.com/JSisques/homelab/commit/2a123e48878e9b571c728ddeecb739c462f9cbc5))
* **monitoring:** alert when the dynamic DNS updater keeps failing ([#263](https://github.com/JSisques/homelab/issues/263)) ([981fa75](https://github.com/JSisques/homelab/commit/981fa7512b89cb3bf12a7274c33a726879792220))
* **monitoring:** give each service its own color and a log scale in the Response time panel ([#239](https://github.com/JSisques/homelab/issues/239)) ([7e93fa6](https://github.com/JSisques/homelab/commit/7e93fa657d4b49710809355ec42f17d6c4f95e14))
* **monitoring:** name the availability checks after their services ([#233](https://github.com/JSisques/homelab/issues/233)) ([7d9107b](https://github.com/JSisques/homelab/commit/7d9107b71b6044a1d28d9e2f706a04f79c66c0d9))
* **monitoring:** show availability and downtime per service in a table ([#238](https://github.com/JSisques/homelab/issues/238)) ([67f5b19](https://github.com/JSisques/homelab/commit/67f5b191d0075f14415b43b69c65d67136f42434))
* **monitoring:** show only the service name in the Checks panel ([#236](https://github.com/JSisques/homelab/issues/236)) ([dc1fa18](https://github.com/JSisques/homelab/commit/dc1fa18ad9dab7d5cea8f07a7277fc4112f56727))
* **monitoring:** show the deploy agent's log and errors live in the Deploy agent dashboard ([#245](https://github.com/JSisques/homelab/issues/245)) ([b4af81d](https://github.com/JSisques/homelab/commit/b4af81da03da57dba1c56b79b6b2442f4b2eacce))
* **monitoring:** show the deploy in progress, its steps and its estimated end in the Deploy agent dashboard ([#241](https://github.com/JSisques/homelab/issues/241)) ([74d3952](https://github.com/JSisques/homelab/commit/74d3952f9f278775870c05e7a86a406492923d3c))
* **network:** check every auto-approved route and exit node in the tailnet policy ([#267](https://github.com/JSisques/homelab/issues/267)) ([1a54543](https://github.com/JSisques/homelab/commit/1a545436938e4e597e963d8fe60b632795a7025a))
* **network:** fail the tailnet policy check on duplicated JSON keys ([#273](https://github.com/JSisques/homelab/issues/273)) ([fe26478](https://github.com/JSisques/homelab/commit/fe26478f56aa9900d1ca2c1e531c35fb211da4f2))
* **network:** keep vpn.jsisques.net at the home's public IP ([#262](https://github.com/JSisques/homelab/issues/262)) ([d2b0eaa](https://github.com/JSisques/homelab/commit/d2b0eaabaaea98a6d243058e6e4e94605745d210))
* **network:** manage the tailnet policy and split DNS with OpenTofu ([#253](https://github.com/JSisques/homelab/issues/253)) ([fd4bd1e](https://github.com/JSisques/homelab/commit/fd4bd1e06fbc43852fceee5f0fb05a82cb79cd30))
* **network:** probe the shared Traefik's routes and scrape its metrics ([#277](https://github.com/JSisques/homelab/issues/277)) ([b7eca88](https://github.com/JSisques/homelab/commit/b7eca88a2f32371e5e82e18fac71934b0fffe804))
* **network:** render Traefik routes and AdGuard rewrites from one list ([#266](https://github.com/JSisques/homelab/issues/266)) ([2c873f7](https://github.com/JSisques/homelab/commit/2c873f7b8c26ceea07398897fa8c0d5b291acd1d))
* **network:** run Tailscale as a subnet router in its own LXC ([#258](https://github.com/JSisques/homelab/issues/258)) ([2175e08](https://github.com/JSisques/homelab/commit/2175e0818191639452cb4153cd0a6419709e2b9f))
* **network:** run the admin WireGuard VPN in its own LXC ([#261](https://github.com/JSisques/homelab/issues/261)) ([33d4441](https://github.com/JSisques/homelab/commit/33d4441a7a145a5226c1f58d3483d81aa5048f39))
* **network:** run the shared Traefik with a wildcard certificate ([#264](https://github.com/JSisques/homelab/issues/264)) ([d5be180](https://github.com/JSisques/homelab/commit/d5be1806a59ba8e9cebffdda8db4bf18c51024d6))
* **network:** serve homepage with every service and its status ([#276](https://github.com/JSisques/homelab/issues/276)) ([276b737](https://github.com/JSisques/homelab/commit/276b7377e43922ae66b33ed142890274e06b1263))
* **network:** treat IPv6 auto-approved routes that map to the LAN in the tailnet policy check ([#272](https://github.com/JSisques/homelab/issues/272)) ([1a93b5c](https://github.com/JSisques/homelab/commit/1a93b5cd6f2aa48f7c96b969642736c2565255c3))
* **network:** treat IPv6 destinations that map to the LAN in the tailnet policy check ([#270](https://github.com/JSisques/homelab/issues/270)) ([bc9f86d](https://github.com/JSisques/homelab/commit/bc9f86d1b989afd117e655920c04160f053653b5))


### Performance Improvements

* **ai:** build the smith work container's tools in parallel stages ([#252](https://github.com/JSisques/homelab/issues/252)) ([d2208b6](https://github.com/JSisques/homelab/commit/d2208b6266791fb1f8b419d9811372ea3e66394e))
* **ai:** install only the Linux x64 glibc build of OpenCode in the smith work container ([#248](https://github.com/JSisques/homelab/issues/248)) ([764db70](https://github.com/JSisques/homelab/commit/764db70610f9201fd8946873eb302afe47dead31))
* **ai:** keep only the grammars CodeGraph loads in the smith work container ([#250](https://github.com/JSisques/homelab/issues/250)) ([4c74f79](https://github.com/JSisques/homelab/commit/4c74f794deb4912c5f354d3cfe1a6d3ecc9c11a3))
* **ai:** provide pnpm through corepack in the smith work container ([#251](https://github.com/JSisques/homelab/issues/251)) ([b25f59a](https://github.com/JSisques/homelab/commit/b25f59ab72e067bef28f2df3e7e8a51d9258c999))
* **ci:** skip the slow checks a pull request does not need, and speed up smith's ([#247](https://github.com/JSisques/homelab/issues/247)) ([8f0dfeb](https://github.com/JSisques/homelab/commit/8f0dfeb06a68cf3e130a049cc540b88e80f6ce25))

## [0.3.3](https://github.com/JSisques/homelab/compare/v0.3.2...v0.3.3) (2026-12-03)


### Bug Fixes

* **ai:** commit smith's work as the owner on branches named after its first commit ([#196](https://github.com/JSisques/homelab/issues/196)) ([f420feb](https://github.com/JSisques/homelab/commit/f420feba152c2254b04108bed48b7b84bcdbffa3))

## [0.3.2](https://github.com/JSisques/homelab/compare/v0.3.1...v0.3.2) (2026-12-03)


### Bug Fixes

* **platform:** skip an LXC folder without a Compose project ([#192](https://github.com/JSisques/homelab/issues/192)) ([57ffe7a](https://github.com/JSisques/homelab/commit/57ffe7a46e9c8add33ac32033ce01e637a9bb852))

## [0.3.1](https://github.com/JSisques/homelab/compare/v0.3.0...v0.3.1) (2026-12-03)


### Bug Fixes

* **ai:** get Engram's certificate behind the LAN's DNS interception ([#190](https://github.com/JSisques/homelab/issues/190)) ([e0b2c42](https://github.com/JSisques/homelab/commit/e0b2c42cd891666b3f14cf3789875275b8e6f039))

## [0.3.0](https://github.com/JSisques/homelab/compare/v0.2.1...v0.3.0) (2026-12-03)


### Features

* **ai:** add the engram LXC with Engram Cloud, Postgres and its own TLS ([#173](https://github.com/JSisques/homelab/issues/173)) ([8fc2d72](https://github.com/JSisques/homelab/commit/8fc2d72167d39d3d7cbd6870af3486cef5bc5e23))
* **ai:** add the smith daemon with its polling and deterministic filters ([#182](https://github.com/JSisques/homelab/issues/182)) ([3c56c00](https://github.com/JSisques/homelab/commit/3c56c008d0cafc33ddf66bb44ae5088aac052040))
* **ai:** add the smith LXC with its Proxmox firewall ([#176](https://github.com/JSisques/homelab/issues/176)) ([0adfdb6](https://github.com/JSisques/homelab/commit/0adfdb6b3f30bfa6fe40f71164eb8e213abc9384))
* **ai:** back up the Engram database daily, encrypted, to S3 ([#175](https://github.com/JSisques/homelab/issues/175)) ([ddc465d](https://github.com/JSisques/homelab/commit/ddc465d8b0f6dd640e1596533faec3f07248f19a))
* **ai:** build the smith work container image and publish it to GHCR ([#180](https://github.com/JSisques/homelab/issues/180)) ([5f3f1ae](https://github.com/JSisques/homelab/commit/5f3f1ae1e5345947dbb80afbddc851c67616e6dd))
* **ai:** declare smith's credentials and its pilot ruleset ([#178](https://github.com/JSisques/homelab/issues/178)) ([bec6978](https://github.com/JSisques/homelab/commit/bec697887cb9f269bedda708e3e9854bb66f084e))
* **ai:** notify the owner on Telegram and log smith's actions and tokens by issue ([#186](https://github.com/JSisques/homelab/issues/186)) ([5a81a38](https://github.com/JSisques/homelab/commit/5a81a3834f3d6f7d76b0b093c3e36cdb88d54026))
* **ai:** run gentle-ai on OpenCode 2 in the smith work container ([#184](https://github.com/JSisques/homelab/issues/184)) ([2a9efb1](https://github.com/JSisques/homelab/commit/2a9efb16a7c5765091bba584ac88951c95ac5ca3))
* **ai:** run the smith work container and work its pull requests ([#185](https://github.com/JSisques/homelab/issues/185)) ([f4f286d](https://github.com/JSisques/homelab/commit/f4f286d6c3f8b8124619c523646ae90aa26a03ac))
* **monitoring:** probe release 3 services and smith's heartbeat ([#187](https://github.com/JSisques/homelab/issues/187)) ([ed41608](https://github.com/JSisques/homelab/commit/ed4160809f62ed3700f2a411ebdb3ab9c083ddf5))
* **network:** add the AdGuard Home LXCs with the homelab.jsisques.net records ([#167](https://github.com/JSisques/homelab/issues/167)) ([db32d99](https://github.com/JSisques/homelab/commit/db32d990386ab5c3ad76ccdfe5ca6eabf3743680))
* **network:** add the approval bot for temporary egress domains ([#172](https://github.com/JSisques/homelab/issues/172)) ([9132e54](https://github.com/JSisques/homelab/commit/9132e545b075951bde609a7b460b2373056e3f1e))
* **network:** add the egress proxy LXC with Squid and the base allowlist ([#170](https://github.com/JSisques/homelab/issues/170)) ([cf69765](https://github.com/JSisques/homelab/commit/cf69765d2c25a7b7eec069724ca395c08ae6df0d))
* **network:** limit smith's GHCR egress to its Docker daemon ([#189](https://github.com/JSisques/homelab/issues/189)) ([312d93a](https://github.com/JSisques/homelab/commit/312d93a217e2516b0c181964f107dfd06657a3b6))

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
