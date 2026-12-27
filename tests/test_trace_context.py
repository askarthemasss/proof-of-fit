import unittest
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from app.observability import Operation
from app.trace_context import ModelTraceCollector, collect_request_model_traces, observe_local_model_batch, MAX_BATCH_EVENTS

class ModelTraceTests(unittest.TestCase):
    def test_context_isolation_and_measured_counts(self):
        first,second=ModelTraceCollector(),ModelTraceCollector()
        def one(n):
            with observe_local_model_batch(Operation.EMBEDDING_BATCH,"local-model") as measured:
                measured(n)
        with ThreadPoolExecutor(max_workers=2) as pool:
            with collect_request_model_traces(first):
                a=pool.submit(copy_context().run,one,17)
            with collect_request_model_traces(second):
                b=pool.submit(copy_context().run,one,21)
            a.result();b.result()
        for collector,expected in ((first,17),(second,21)):
            record=collector.snapshot()[0]
            self.assertEqual((record.input_tokens,record.output_tokens,record.status),(expected,None,"ok"))
            self.assertEqual(record.cost_usd,0)
            self.assertEqual(record.cost_provenance,"no_provider_charge")
        one(999)
        self.assertEqual(len(first.snapshot()),1)

    def test_failure_and_collection_bound(self):
        collector=ModelTraceCollector()
        with collect_request_model_traces(collector):
            with self.assertRaisesRegex(RuntimeError,"content"):
                with observe_local_model_batch(Operation.RERANK_BATCH,"local-rerank"):
                    raise RuntimeError("customer content")
            with self.assertLogs("app.observability",level="WARNING"):
                for _ in range(MAX_BATCH_EVENTS):
                    with observe_local_model_batch(Operation.EMBEDDING_BATCH,"local-model"):
                        pass
        self.assertEqual(len(collector.snapshot()),MAX_BATCH_EVENTS)
        failed=collector.snapshot()[0]
        self.assertEqual((failed.status,failed.error_code,failed.input_tokens),("error","adapter_error",None))
        self.assertNotIn("customer content",failed.model_dump_json())

if __name__=="__main__":
    unittest.main()
