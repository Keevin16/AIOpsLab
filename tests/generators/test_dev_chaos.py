import json
import unittest
from unittest.mock import patch

# aiopslab.observer loads the kube config at import time
with patch("kubernetes.config.kube_config.load_kube_config"):
    from aiopslab.orchestrator.problems.dev_chaos import dev_chaos_manifest
    from aiopslab.orchestrator.problems.dev_chaos.dev_chaos import LABEL_KEYS, patch_commands


class DevChaosManifestTest(unittest.TestCase):

    def test_stress_chaos_on_hotel(self):
        spec = {"service": "search", "kind": "StressChaos",
                "params": {"stressors": {"cpu": {"workers": 2, "load": 80}}}}
        manifest = dev_chaos_manifest(spec, "test-hotel-reservation", LABEL_KEYS["hotel"])
        self.assertEqual(manifest["kind"], "StressChaos")
        self.assertEqual(manifest["metadata"]["namespace"], "test-hotel-reservation")
        self.assertEqual(manifest["spec"]["stressors"], spec["params"]["stressors"])
        self.assertEqual(manifest["spec"]["selector"], {
            "namespaces": ["test-hotel-reservation"],
            "labelSelectors": {"io.kompose.service": "search"},
        })

    def test_network_chaos_on_social_uses_its_label(self):
        spec = {"service": "user-timeline-mongodb", "kind": "NetworkChaos",
                "params": {"action": "corrupt", "corrupt": {"corrupt": "40", "correlation": "25"}}}
        manifest = dev_chaos_manifest(spec, "test-social-network", LABEL_KEYS["social"])
        self.assertEqual(manifest["spec"]["action"], "corrupt")
        self.assertEqual(manifest["spec"]["selector"]["labelSelectors"], {"service": "user-timeline-mongodb"})

    def test_patch_then_restart_of_the_pods_that_use_it(self):
        patch_ = {"spec": {"ports": [{"port": 11211, "targetPort": 11999}]}}
        spec = {"service": "memcached-reserve", "patch": {"service/memcached-reserve": patch_}, "restart": "reservation"}
        first, second = patch_commands(spec, "ns", LABEL_KEYS["hotel"])
        self.assertEqual(first[:5], ["kubectl", "patch", "service/memcached-reserve", "-n", "ns"])
        self.assertEqual(json.loads(first[-1]), patch_)
        self.assertIn("io.kompose.service=reservation", second)
        self.assertEqual(len(patch_commands({"patch": {"deployment/x": {}}}, "ns", "service")), 1)  # no restart asked


if __name__ == "__main__":
    unittest.main()
