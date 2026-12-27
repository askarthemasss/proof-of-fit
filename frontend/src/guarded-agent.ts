import { Component, input, OnDestroy, OnInit, signal } from '@angular/core';

type Citation = {document_id:string;title:string;source_url:string;source_version:string;document_sha256:string;chunk_sha256:string;ordinal:number;start_offset:number;end_offset:number};
type Trace = {tool:string;attempt:number;outcome:string;latency_ms:number;argument_sha256:string;schema_sha256:string;result_sha256:string|null};
type Run = {id:string;mode:'scripted_mcp_no_model';plan:string[];source_version:string;state:'awaiting_approval'|'no_match'|'failed'|'saved';citations:Citation[];trace:Trace[];effect_sha256:string|null;created_at:string;approval_expires_at:string};
type RunDraft = {run_id:string;query:string;source_version:string};
class AgentApiError extends Error {constructor(readonly status:number) {super('Agent request not confirmed');}}

@Component({
  selector:'guarded-agent',
  standalone:true,
  templateUrl:'./guarded-agent.html'
})
export class GuardedAgent implements OnInit, OnDestroy {
  readonly credential = input.required<string>();
  readonly onExpired = input.required<()=>void>();
  readonly query=signal('');
  readonly version=signal('');
  readonly pendingDraft=signal<RunDraft|null>(null);
  readonly runs=signal<Run[]>([]);
  readonly selected=signal<Run|null>(null);
  readonly busy=signal(false);
  readonly status=signal('');
  private alive=true;
  ngOnInit():void {void this.refresh();}
  ngOnDestroy():void {this.alive=false;this.pendingDraft.set(null);this.selected.set(null);this.runs.set([]);}
  private async request<T>(suffix:string,body?:object):Promise<T>{
    const response=await fetch('/api/workspace/agent-runs'+suffix,{
      cache:'no-store',credentials:'omit',redirect:'error',
      method:body?'POST':'GET',
      headers:{Authorization:'Bearer '+this.credential(),...(body?{'Content-Type':'application/json'}:{})},
      ...(body?{body:JSON.stringify(body)}:{})
    });
    if(!response.ok)throw new AgentApiError(response.status);
    return await response.json() as T;
  }
  private failure(error:unknown,message:string):void {
    if(!this.alive)return;
    if(error instanceof AgentApiError&&error.status===401){this.onExpired()();return;}
    this.status.set(message);
  }
  private retain(run:Run):void {
    this.selected.set(run);
    this.runs.update(rows=>[run,...rows.filter(row=>row.id!==run.id)].slice(0,30));
  }
  async refresh():Promise<void>{
    if(this.busy())return;
    this.busy.set(true);
    try{
      const rows=await this.request<Run[]>('');
      if(!this.alive)return;
      this.runs.set(rows);
      const draft=this.pendingDraft();
      if(draft){
        const found=rows.find(row=>row.id===draft.run_id);
        if(found){this.pendingDraft.set(null);this.selected.set(found);this.status.set('Recovered the prior run from durable storage.');return;}
      }
      const selected=this.selected();
      if(selected)this.selected.set(rows.find(row=>row.id===selected.id)||null);
      this.status.set('Agent runs refreshed.');
    }catch(error){this.failure(error,'Could not confirm run list. Try refreshing.');}
    finally{if(this.alive)this.busy.set(false);}
  }
  async planRun():Promise<void>{
    if(this.busy())return;
    const draft=this.pendingDraft()||{
      run_id:crypto.randomUUID(),query:this.query().trim(),source_version:this.version().trim()
    };
    if(!draft.query||!draft.source_version)return;
    this.pendingDraft.set(draft);
    this.busy.set(true);
    try {
      const run=await this.request<Run>('',draft);
      if(!this.alive)return;
      this.retain(run);
      this.pendingDraft.set(null);
      this.status.set(run.state==='awaiting_approval'?'Citations retrieved. No note saved; explicit approval is required.':
        run.state==='no_match'?'No matching citations. No note proposed.':'Run recorded; inspect its trace.');
    }catch(error){
      if(error instanceof AgentApiError&&[413,415,422,409].includes(error.status)&&this.alive){
        this.pendingDraft.set(null);
        this.failure(error,'Invalid or conflicting request. Review your inputs.');
      } else this.failure(error,'Run response not confirmed. Refresh or retry the same run identifier.');
    }finally{if(this.alive)this.busy.set(false);}
  }
  async approve(run:Run):Promise<void>{
    if(this.busy()||run.state!=='awaiting_approval'||!run.effect_sha256)return;
    this.busy.set(true);
    try{
      const saved=await this.request<Run>('/'+encodeURIComponent(run.id)+'/approve',{effect_sha256:run.effect_sha256});
      if(!this.alive)return;
      this.retain(saved);
      this.status.set('Exact approved local note saved. No external action was performed.');
    }catch(error){this.failure(error,'Save not confirmed or approval expired. Refresh the run before deciding whether to retry.');}
    finally{if(this.alive)this.busy.set(false);}
  }
}
