import unittest
from cloudflare.usage_guard import operation_totals, storage_peak, severity

class TestUsageGuard(unittest.TestCase):
    def test_inclusive_thresholds(self):
        for limit in (10_000_000_000, 1_000_000, 10_000_000, 100_000):
            self.assertEqual(severity(limit*.8-1,limit),"ok")
            self.assertEqual(severity(limit*.8,limit),"warning")
            self.assertEqual(severity(limit*.95,limit),"critical")
    def test_operation_classes_and_unknown(self):
        rows=[{"dimensions":{"actionType":k},"sum":{"requests":n}} for k,n in [
            ("PutObject",10),("GetObject",20),("DeleteObject",99),("UnexpectedAction",2)]]
        self.assertEqual(operation_totals(rows),(12,22))
    def test_storage_conservative_peak_and_missing(self):
        self.assertEqual(storage_peak([{"max":{"payloadSize":100,"metadataSize":10}},{"max":{"payloadSize":200,"metadataSize":20}}]),330)
        with self.assertRaises(ValueError): storage_peak([])
    def test_invalid_counts(self):
        with self.assertRaises(ValueError): operation_totals([{"dimensions":{"actionType":"PutObject"},"sum":{"requests":-1}}])
