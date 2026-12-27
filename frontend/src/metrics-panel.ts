import { Component, input, output } from '@angular/core';

export type OperationMetric = {
  operation:string; events:number; failed:number; rejected:number;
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
  operationName(name:string):string {
    const names:Record<string,string>={corpus_ingest:'Corpus ingestion',corpus_search:'Corpus search',
      agent_run:'Agent run',agent_approve:'Agent approval',agent_execute:'Agent execution',structured_attempt:'Structured model attempt'};
    return names[name]??'Other operation';
  }
}
