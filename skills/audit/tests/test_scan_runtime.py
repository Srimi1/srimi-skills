"""Unit tests for Step 4 polling estimation and duplicate v2/v3/v4 version chaos detection."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import scan_runtime


class RuntimeScannerTests(unittest.TestCase):
    def test_detects_polling_and_computes_requests_per_user_per_hour(self):
        with TemporaryDirectory(prefix="audit-poll-") as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()

            # 2000ms setInterval => 1800 req/user/hr without visibility pause
            (src / "feed.ts").write_text(
                "const POLL_MS = 2 * 1000;\n"
                "export function startFeed() {\n"
                "  return setInterval(() => fetch('/api/feed'), POLL_MS);\n"
                "}\n",
                encoding="utf-8",
            )
            # 10000ms refetchInterval => 360 req/user/hr with visibility guard
            (src / "status.tsx").write_text(
                "export function useStatus() {\n"
                "  const visible = document.visibilityState === 'visible';\n"
                "  return useQuery({ queryKey: ['status'], refetchInterval: 10000 });\n"
                "}\n",
                encoding="utf-8",
            )
            # Python while True + sleep(5) => 720 req/user/hr
            (src / "worker.py").write_text(
                "import time\n"
                "while True:\n"
                "    poll_orders()\n"
                "    time.sleep(5)\n",
                encoding="utf-8",
            )

            report = scan_runtime.scan(root)
            by_file = {f["file"]: f for f in report["polling_findings"]}

            self.assertEqual(by_file["src/feed.ts"]["estimated_requests_per_user_per_hour"], 1800.0)
            self.assertFalse(by_file["src/feed.ts"]["has_visibility_pause"])
            self.assertEqual(by_file["src/feed.ts"]["severity"], "high")

            self.assertEqual(by_file["src/status.tsx"]["estimated_requests_per_user_per_hour"], 360.0)
            self.assertTrue(by_file["src/status.tsx"]["has_visibility_pause"])
            self.assertEqual(by_file["src/status.tsx"]["severity"], "low")

            self.assertEqual(by_file["src/worker.py"]["estimated_requests_per_user_per_hour"], 720.0)
            self.assertEqual(report["estimated_total_polling_requests_per_user_per_hour"], 2880.0)

    def test_detects_version_chaos_and_distinguishes_live_vs_dead_candidates(self):
        with TemporaryDirectory(prefix="audit-ver-") as tmp:
            root = Path(tmp)
            pages = root / "src" / "pages"
            pages.mkdir(parents=True)

            (pages / "Checkout.tsx").write_text("export default function Checkout() { return null; }\n", encoding="utf-8")
            (pages / "CheckoutV2.tsx").write_text("export default function CheckoutV2() { return null; }\n", encoding="utf-8")
            (pages / "Checkout_old.tsx").write_text("export default function CheckoutOld() { return null; }\n", encoding="utf-8")
            (root / "src" / "router.tsx").write_text(
                "import CheckoutV2 from './pages/CheckoutV2';\n"
                "export const routes = [{ path: '/checkout', component: CheckoutV2 }];\n",
                encoding="utf-8",
            )

            report = scan_runtime.scan(root)
            self.assertEqual(len(report["version_chaos_groups"]), 1)
            group = report["version_chaos_groups"][0]
            self.assertEqual(group["feature_stem"], "checkout")

            statuses = {item["file"]: item["likely_status"] for item in group["files"]}
            self.assertEqual(statuses["src/pages/CheckoutV2.tsx"], "live_candidate")
            self.assertEqual(statuses["src/pages/Checkout.tsx"], "dead_candidate")
            self.assertEqual(statuses["src/pages/Checkout_old.tsx"], "dead_candidate")


if __name__ == "__main__":
    unittest.main()
