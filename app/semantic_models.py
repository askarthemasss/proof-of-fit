"""Explicitly configured local CPU inference; never downloads models at runtime."""
from pathlib import Path
from threading import Lock
import hashlib
import json
from .observability import Operation
from .trace_context import observe_local_model_batch

MODEL_ID = "minilm-l6-v2-1110a243-quant-avx2"
RERANK_ID = "ms-marco-minilm-l6-v2-233902d-quant-avx2"
MODEL_MANIFEST = Path(__file__).parent.parent / "fixtures" / "semantic-models.json"

class ModelUnavailable(Exception):
    pass

class LocalModels:
    def __init__(self, root: Path):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np=np
        self._lock=Lock()
        manifest=json.loads(MODEL_MANIFEST.read_text())
        self.sessions={}
        for name in ("embed","rerank"):
            spec=manifest[name]
            for filename,sha in spec["files"].items():
                path=root/name/filename
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream,"sha256").hexdigest()!=sha:
                        raise ModelUnavailable("Local model checksum mismatch")
            tok=Tokenizer.from_file(str(root/name/"tokenizer.json"))
            tok.enable_truncation(max_length=256 if name=="embed" else 512)
            tok.enable_padding()
            options=ort.SessionOptions()
            options.intra_op_num_threads=1
            options.inter_op_num_threads=1
            session=ort.InferenceSession(str(root/name/"model_quint8_avx2.onnx"), sess_options=options,providers=["CPUExecutionProvider"])
            self.sessions[name]=(tok,session)

    def _run(self,name,inputs):
        np=self.np
        operation=Operation.EMBEDDING_BATCH if name=="embed" else Operation.RERANK_BATCH
        model_version=MODEL_ID if name=="embed" else RERANK_ID
        with observe_local_model_batch(operation,model_version) as measured_tokens:
            with self._lock:
                tok,session=self.sessions[name]
                encoded=tok.encode_batch(inputs)
                ids=np.asarray([e.ids for e in encoded],dtype=np.int64)
                mask=np.asarray([e.attention_mask for e in encoded],dtype=np.int64)
                measured_tokens(int(mask.sum()))
                types=np.asarray([e.type_ids for e in encoded],dtype=np.int64)
                supplied={"input_ids":ids,"attention_mask":mask,"token_type_ids":types}
                try:
                    result=session.run(None,{x.name:supplied[x.name] for x in session.get_inputs()})[0]
                except Exception:
                    # Do not propagate runtime errors containing local source/model details.
                    raise ModelUnavailable("Local model execution failed") from None
        return result,mask

    def embed(self,texts):
        np=self.np
        result=[]
        for start in range(0,len(texts),8):
            values,mask=self._run("embed",texts[start:start+8])
            pooled=(values*mask[:,:,None]).sum(axis=1)/mask.sum(axis=1)[:,None]
            norm=np.linalg.norm(pooled,axis=1,keepdims=True)
            if pooled.shape[1]!=384 or not np.isfinite(pooled).all() or (norm<=0).any():
                raise ModelUnavailable("Invalid embedding output")
            result.extend((pooled/norm).astype(np.float32).tolist())
        return result

    def rerank(self,query,texts):
        np=self.np
        result=[]
        for start in range(0,len(texts),8):
            values,_=self._run("rerank",[(query,t) for t in texts[start:start+8]])
            flat=values.reshape(-1)
            if len(flat)!=len(texts[start:start+8]) or not np.isfinite(flat).all():
                raise ModelUnavailable("Invalid reranking output")
            result.extend(float(x) for x in flat)
        return result
