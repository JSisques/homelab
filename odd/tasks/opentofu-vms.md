# OpenTofu VMs (issue #284)

Objective: OpenTofu creates VMs from `<domain>/vm.yaml`, starting with `pbs` (ADR-0092). Branch `feat/opentofu-vms`. Delivery: `ask-on-risk`. Runners: `tofu test -test-directory=platform/lxc/tests` (OpenTofu 1.13.10), `pytest` in `control/agent`.

## Specs

- S1: "A new file `storage/vm.yaml` read by OpenTofu, with the VM `pbs`: VMID `211`, `192.168.0.211`, 2 cores, 4 GiB without ballooning, a 32 GB system disk on `local-lvm`". Acceptance: "`tofu plan` with `storage/vm.yaml` plans the VM `pbs` with the size above".
- S2: "The checks of `lxc.yaml`, across both files: unique names, addresses and VMIDs, and the VMID equal to the last octet of the address". Acceptance: "The `OpenTofu` CI check fails when a VM and an LXC share a name, an address or a VMID, or a VMID is not the last octet".
- S3: "The plan guard keeps refusing a disk shrink, for VMs too ([ADR-0051])". Acceptance: "A smaller disk for the VM is refused by the plan guard".
- S4: "`docs/domains/platform.md` documents VMs next to LXC containers".
- S5: "The decisions are recorded in ADR-0092: do not write a new ADR; update it only if the implementation changes a decision".
- Assumption: the VM is created empty; installing Proxmox Backup Server in it, its ISO and Ansible are issue #285.

## Tasks

- T1 (S2) inline: `platform/lxc-inventory` reads `*/vm.yaml`, outputs `vms`, and runs the name, address, VMID, block and octet checks over both files; fixtures and runs in `inventory.tftest.hcl`. Status: done. RED: `vm_and_lxc_share_a_name` failed before the checks read `vm.yaml`; GREEN: 37 passed.
- T2 (S1, S4, S5) inline: `platform/vm` module, `vm.tf`, `storage/vm.yaml`, `vm.tftest.hcl`, `platform.md` and the role privileges a VM needs. Status: done. RED: `run "vm"` Module not installed; GREEN: 38 passed.
- T1, T2 commit: a9af4ee.
- T3 (S3) inline: `shrunk_disks` checks VMs, disk by disk; tests in `test_deploy.py`; `control.md`. Status: done. RED: `test_plan_that_shrinks_a_vm_disk_is_not_applied` and `test_vm_disks_are_compared_by_interface` failed; GREEN: 256 passed, 7 skipped (python:3.13 container), ruff clean. Commit: 4631230.
- Verifier probes: commit e2181cb (41 tofu tests, 261 pytest passed).

## Log

- L1 (2026-12-16, user): "Tenemos que hacer esta issue en un worktree propio https://github.com/JSisques/homelab/issues/284"
- L2: worktree `homelab-worktrees/opentofu-vms` from `origin/main` at aa7097e. Routes are all inline: no writer trigger (one behavior per task, under 400 lines). Risk: item 2 (the plan guard, and the Proxmox role privileges) and item 5 (CI reads the new checks).
- L3 (evidence): each VM fixture, planned from a scratch root module, fails with its own message (name, address, VMID, octet, block, incomplete, disk). The mocked root plan (`tofu test -verbose`) creates `module.vm["pbs"]` with vm_id 211, cores 2, dedicated 4096, floating 0, scsi0 32 GB on local-lvm. bpg 0.124.0 adds no CD-ROM by default (`cdrom.enabled` false) but sends acpi, tablet and scsihw, which need `VM.Config.HWType`: added to the role in `platform.md`, with `pveum role modify ... -append 1` for the existing role. No real `tofu plan` against Proxmox was run: no credentials here. ADR-0092 unchanged: no decision changed.
- L4 (evidence): the independent verifier found S1, S2, S3 and S5 met and S4 met except one unconfirmed claim: that bpg needs VM.Config.HWType, which only a real apply can show. No blockers. Native review (risk, reliability), consent granted, approved and acknowledged, lineage review-44042a1e2773103c. Non-blocking follow-ups: the guard does not refuse a VM disk removed in place; the duplicate address and VMID fixtures also break the octet rule, and expect_failures does not tell which check fired; no CI test asserts module.vm in the root plan. Not done: a real tofu plan and apply against Proxmox, and pveum role modify on the host.
- L5 (2026-12-16, user): "Hazlo tu con las credenciales del .env y ademas Haz esto" — the role step, the fixtures that also break the octet rule with an unspecific expect_failures, no CI test of module.vm["pbs"] in the root plan, and the platform.md claim about a name repeated in one file.
- L6 (evidence): HomelabOpenTofu got VM.Config.HWType through the Proxmox API as root@pam (PUT /access/roles, HTTP 200; privileges read before and after). The inventory module outputs problems, and each negative VM run asserts the exact list of its check; the root test asserts module.vm["pbs"].planned. RED: both runs failed before the outputs; GREEN: 41 passed. Mutation: the address check limited to LXC fails vm_and_lxc_share_an_address and two_vms_share_an_address. platform.md: a name repeated in one file is not refused.
