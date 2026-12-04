"""Parametric fault, used to tune an anomaly detector on faults that are not test scenarios.

AIOPSLAB_DEV_CHAOS holds the target service and either a Chaos Mesh kind with its spec, for example:
{"service": "search", "kind": "StressChaos", "params": {"stressors": {"cpu": {"workers": 2, "load": 80}}}}
or, for a misconfiguration, the patch of a Kubernetes object (strategic merge), with the service whose pods are deleted
afterwards when the change alone does not reach them (they keep their open connections), for example:
{"service": "memcached-reserve", "patch": {"service/memcached-reserve": {"spec": {...}}}, "restart": "reservation"}
"""

import json
import os
import subprocess

from aiopslab.generators.fault.inject_symp import SymptomFaultInjector
from aiopslab.orchestrator.problems.no_op import NoOpDetection

LABEL_KEYS = {"hotel": "io.kompose.service", "social": "service"}


def dev_chaos_manifest(spec: dict, namespace: str, label_key: str) -> dict:
    return {
        "apiVersion": "chaos-mesh.org/v1alpha1",
        "kind": spec["kind"],
        "metadata": {"name": "dev-chaos", "namespace": namespace},
        "spec": {
            **spec["params"],
            "mode": "one",
            "duration": "200s",
            "selector": {
                "namespaces": [namespace],
                "labelSelectors": {label_key: spec["service"]},
            },
        },
    }


def patch_commands(spec: dict, namespace: str, label_key: str) -> list[list[str]]:
    commands = [["kubectl", "patch", name, "-n", namespace, "--type", "strategic", "-p", json.dumps(patch)]
                for name, patch in spec["patch"].items()]
    if spec.get("restart"):
        commands.append(["kubectl", "delete", "pod", "-n", namespace, "-l", f"{label_key}={spec['restart']}", "--wait=false"])
    return commands


# ponytail: eval() stays the noop's (expects "No"); dev runs have no agent, override it if one ever runs here
class DevChaosDetection(NoOpDetection):
    def __init__(self, app_name: str):
        super().__init__(app_name)
        self.spec = json.loads(os.environ["AIOPSLAB_DEV_CHAOS"])
        self.faulty_service = self.spec["service"]
        self.injector = SymptomFaultInjector(namespace=self.namespace)

    def inject_fault(self):
        print("== Fault Injection ==")
        if "patch" in self.spec:
            for command in patch_commands(self.spec, self.namespace, LABEL_KEYS[self.app_name]):
                subprocess.run(command, check=True)  # a patch that fails must fail the setup: no other check sees it
            print(f"Service: {self.faulty_service} | Namespace: {self.namespace}\n")
            return
        manifest = dev_chaos_manifest(self.spec, self.namespace, LABEL_KEYS[self.app_name])
        self.injector.create_chaos_experiment(manifest, "dev-chaos")
        print(f"Service: {self.faulty_service} | Namespace: {self.namespace}\n")

    def recover_fault(self):
        print("== Fault Recovery ==")
        if "patch" in self.spec:
            return  # the collector deletes the cluster; undo the patch here if an agent ever runs on it
        self.injector.delete_chaos_experiment("dev-chaos")
