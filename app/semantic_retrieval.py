"""Bounded exact vector search, rank fusion and local cross-encoder reranking."""
from math import isfinite, sqrt
from .semantic_models import MODEL_ID, RERANK_ID, ModelUnavailable

from .retrieval import MAX_VERSION_CHUNKS
MAX_CANDIDATES=20
COSINE_FLOOR=0.24 # heuristic, not a calibrated answer probability

class CorpusIncomplete(Exception):
    pass

class CorpusTooLarge(Exception):
    pass


def chunks_for_document(cursor,doc_id):
    cursor.execute("""SELECT ordinal,text FROM proof_fit.source_chunk WHERE document_id=%s ORDER BY ordinal""",(doc_id,))
    return cursor.fetchall()


def index_document(cursor,principal,doc_id,models):
    rows=chunks_for_document(cursor,doc_id)
    if not rows:
        return 0
    cursor.execute("SELECT ordinal FROM proof_fit.source_embedding WHERE document_id=%s AND model_id=%s",(doc_id,MODEL_ID))
    existing={r["ordinal"] for r in cursor.fetchall()}
    missing=[r for r in rows if r["ordinal"] not in existing]
    if missing:
        vectors=models.embed([r["text"] for r in missing])
        if len(vectors)!=len(missing) or any(len(v)!=384 or not all(isfinite(x) for x in v) for v in vectors):
            raise ModelUnavailable("Invalid embedding output")
        cursor.executemany("""INSERT INTO proof_fit.source_embedding(tenant_id,document_id,ordinal,model_id,vector)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        [(principal["tenant_id"],doc_id,row["ordinal"],MODEL_ID,vector) for row,vector in zip(missing,vectors)])
    return len(rows)


def _key(row):
    return row["document_id"],row["ordinal"]


def cosine(a,b):
    if len(a)!=384 or len(b)!=384 or not all(isfinite(x) for x in a+b):
        raise ModelUnavailable("Invalid stored embedding")
    an=sqrt(sum(x*x for x in a));bn=sqrt(sum(x*x for x in b))
    if an<=0 or bn<=0:
        raise ModelUnavailable("Invalid embedding norm")
    return sum(x*y for x,y in zip(a,b))/(an*bn)


def semantic_search(cursor,body,models):
    # Retrieve all scoped chunk embeddings up to the explicit bound, never silently sample.
    cursor.execute("""WITH query AS (SELECT plainto_tsquery('simple',%s) AS q)
      SELECT d.id AS document_id,d.title,d.source_url,d.source_version,d.content_sha256 AS document_sha256,
      c.content_sha256 AS chunk_sha256,c.ordinal,c.start_offset,c.end_offset,c.text,e.vector,
      CASE WHEN c.lexemes @@ query.q THEN ts_rank_cd(c.lexemes,query.q) ELSE NULL END AS lexical_score
      FROM proof_fit.source_chunk c JOIN proof_fit.source_document d ON d.tenant_id=c.tenant_id AND d.id=c.document_id
      LEFT JOIN proof_fit.source_embedding e ON e.tenant_id=c.tenant_id AND e.document_id=c.document_id AND e.ordinal=c.ordinal AND e.model_id=%s CROSS JOIN query
      WHERE d.source_version=%s ORDER BY d.id,c.ordinal LIMIT %s""",(body.query,MODEL_ID,body.source_version,MAX_VERSION_CHUNKS+1))
    rows=cursor.fetchall()
    if len(rows)>MAX_VERSION_CHUNKS:
        raise CorpusTooLarge
    if any(r["vector"] is None for r in rows):
        raise CorpusIncomplete
    if not rows:
        return []
    query=models.embed([body.query])[0]
    for row in rows:
        row["semantic_score"]=cosine(query,row.pop("vector"))
    # Derive both rankings from the same database statement snapshot.
    lexical=sorted((r for r in rows if r["lexical_score"] is not None),key=lambda r:(-r["lexical_score"],_key(r)))[:MAX_CANDIDATES]
    for row in rows:
        del row["lexical_score"]
    ranked=sorted((r for r in rows if r["semantic_score"]>=COSINE_FLOOR),key=lambda r:(-r["semantic_score"],_key(r)))[:MAX_CANDIDATES]
    candidates={_key(r):r for r in ranked}
    if body.mode=="semantic":
        return [{**r,"rank":r["semantic_score"],"retrieval_mode":"semantic","embedding_model":MODEL_ID} for r in ranked[:body.limit]]
    # RRF over lexical and semantic rankings, then rerank only top candidates with actual local cross-encoder.
    full={_key(r):r for r in rows}
    scores={}
    for ranking in (ranked,lexical):
        for i,r in enumerate(ranking,1):
            k=_key(r)
            candidates[k]=full[k]
            scores[k]=scores.get(k,0)+1/(60+i)
    fused=sorted(candidates,key=lambda k:(-scores[k],k))[:MAX_CANDIDATES]
    if not fused:
        return []
    reranks=models.rerank(body.query,[candidates[k]["text"] for k in fused])
    if len(reranks)!=len(fused) or not all(isfinite(x) for x in reranks):
        raise ModelUnavailable("Invalid reranking output")
    hits=[{**candidates[k],"rank":score,"retrieval_mode":"hybrid","embedding_model":MODEL_ID,
           "rerank_model":RERANK_ID,"fusion_score":scores[k]} for k,score in zip(fused,reranks)]
    return sorted(hits,key=lambda r:(-r["rank"],-_sort_fusion(r),_key(r)))[:body.limit]


def _sort_fusion(row):
    return row["fusion_score"]
