import { Component, input, output } from '@angular/core';

export type OperationMetric = {
  operation:string; model_version:string|null; prompt_version:string|null; events:number; failed:number; rejected:number;
  p95_latency_ms:number;
  input_tokens:number|null; output_tokens:number|null;
  input_tokens_measured:number; output_tokens_measured:number;
  known_cost_usd:string|null; cost_measured:number;
};
export type WorkspaceMetrics = {
  window_hours:number; max_events:number; truncated:boolean; event_count:number;
  newest_at:string|null; oldest_at:string|null; operations:OperationMetric[];
};

@Component({
  selector:'proof-metrics-panel',
  standalone:true,
  templateUrl:'./metrics-panel.html'
})
export class MetricsPanel {
  readonly metrics=input<WorkspaceMetrics|null>(null);
  readonly busy=input(false);
  readonly refresh=output<void>();
  exportMetrics():void {
    const data=this.metrics();
    if (!data || this.busy()) return;
    // Export only the already-displayed aggregate, not credentials, raw traces or text.
    // Explicit keys keep the file stable even if the API adds fields in future.
    const report={schema_version:1,scope:'member',kind:'workspace_activity_snapshot',
      exported_at:new Date().toISOString(),metrics:{
        window_hours:data.window_hours,max_events:data.max_events,truncated:data.truncated,
        event_count:data.event_count,newest_at:data.newest_at,oldest_at:data.oldest_at,
        operations:data.operations.map(o=>({operation:o.operation,model_version:o.model_version,
          prompt_version:o.prompt_version,events:o.events,failed:o.failed,rejected:o.rejected,
          p95_latency_ms:o.p95_latency_ms,input_tokens:o.input_tokens,output_tokens:o.output_tokens,
          input_tokens_measured:o.input_tokens_measured,output_tokens_measured:o.output_tokens_measured,
          known_cost_usd:o.known_cost_usd,cost_measured:o.cost_measured}))
      }};
    const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'}));
    const link=document.createElement('a');
    link.href=url;link.download='proof-of-fit-workspace-metrics.json';
    document.body.appendChild(link);
    try{link.click();}finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  }
  operationName(name:string):string {
    const names:Record<string,string>={corpus_ingest:'Corpus ingestion',corpus_search:'Corpus search',
      assessment_create:'Assessment snapshot creation',assessment_feedback:'Assessment usefulness feedback',document_embed:'Document embedding',embedding_batch:'Local embedding model batch',rerank_batch:'Local cross-encoder batch',agent_run:'Agent run',agent_approve:'Agent approval and effect',structured_attempt:'Structured model attempt',memory_save:'Consented memory save',memory_search:'Private memory vector search',embedding_enqueue:'Queue enqueue',embedding_cancel:'Queue cancel',embedding_worker:'Embedding worker'};
    return names[name]??'Other operation';
  }
}
