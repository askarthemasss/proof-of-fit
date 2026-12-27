import { Component, input, OnDestroy, OnInit, signal } from '@angular/core';
type DocumentRef = {id:string;title:string;source_version:string};
type Job = {id:string;document_id:string;state:'queued'|'running'|'succeeded'|'failed'|'cancelled';attempts:number;embedded_chunks:number|null;error_code:string|null;updated_at:string};
type Draft = {job_id:string;document_id:string};
type Attempt = {attempt:number;state:string;error_code:string|null};
type Detail = Job & {history:Attempt[]};
class JobError extends Error { constructor(readonly status:number){super('Job request not confirmed');} }

@Component({selector:'embedding-jobs',standalone:true,templateUrl:'./embedding-jobs.html'})
export class EmbeddingJobs implements OnInit,OnDestroy {
  readonly credential=input.required<string>();
  readonly onExpired=input.required<()=>void>();
  readonly documents=input.required<DocumentRef[]>();
  readonly jobs=signal<Job[]>([]);
  readonly selected=signal<Detail|null>(null);
  readonly document=signal('');
  readonly draft=signal<Draft|null>(null);
  readonly busy=signal(false);
  readonly message=signal('');
  private alive=true;
  ngOnInit(){void this.refresh();}
  ngOnDestroy(){this.alive=false;this.jobs.set([]);this.selected.set(null);this.draft.set(null);}
  private async request<T>(suffix:string,body?:object):Promise<T>{
    const response=await fetch('/api/workspace/embedding-jobs'+suffix,{
      cache:'no-store',credentials:'omit',redirect:'error',method:body?'POST':'GET',
      headers:{Authorization:'Bearer '+this.credential(),...(body?{'Content-Type':'application/json'}:{})},
      ...(body?{body:JSON.stringify(body)}:{})
    });
    if(!response.ok)throw new JobError(response.status);
    return await response.json() as T;
  }
  private error(error:unknown,message:string){
    if(!this.alive)return;
    if(error instanceof JobError&&error.status===401){this.onExpired()();return;}
    this.message.set(message);
  }
  private retain(job:Detail){
    this.selected.set(job);
    this.jobs.update(rows=>[job,...rows.filter(row=>row.id!==job.id)].slice(0,100));
  }
  async refresh(){
    if(this.busy())return;
    this.busy.set(true);
    try{
      const rows=await this.request<Job[]>('');
      if(!this.alive)return;
      this.jobs.set(rows);
      const id=this.draft()?.job_id||this.selected()?.id;
      if(id){
        try{
          const detail=await this.request<Detail>('/'+encodeURIComponent(id));
          if(!this.alive)return;
          this.retain(detail);
          if(this.draft()?.job_id===id)this.draft.set(null);
        }catch(error){if(!(error instanceof JobError&&error.status===404))throw error;}
      }
      if(this.alive)this.message.set('Queue status refreshed; execution requires an explicit local worker.');
    }catch(error){this.error(error,'Queue refresh not confirmed.');}
    finally{if(this.alive)this.busy.set(false);}
  }
  async enqueue(){
    if(this.busy())return;
    const draft=this.draft()||{job_id:crypto.randomUUID(),document_id:this.document()};
    if(!draft.document_id)return;
    this.draft.set(draft);this.busy.set(true);
    try{
      const row=await this.request<Detail>('',draft);
      if(!this.alive)return;
      this.retain(row);this.draft.set(null);
      this.message.set('Job recorded. A local worker must be run to process it.');
    }catch(error){
      if(this.alive&&error instanceof JobError&&[404,409,413,415,422].includes(error.status)){
        this.draft.set(null);this.error(error,'Queue request rejected. Check document or pending capacity.');
      }else this.error(error,'Enqueue not confirmed. Refresh or retry the same job identifier.');
    }finally{if(this.alive)this.busy.set(false);}
  }
  async inspect(id:string){
    if(this.busy())return;
    this.busy.set(true);
    try{
      const detail=await this.request<Detail>('/'+encodeURIComponent(id));
      if(this.alive)this.retain(detail);
    }catch(error){this.error(error,'Job status unavailable.');}
    finally{if(this.alive)this.busy.set(false);}
  }
  async cancel(job:Job){
    if(this.busy()||job.state!=='queued')return;
    this.busy.set(true);
    try{
      const detail=await this.request<Detail>('/'+encodeURIComponent(job.id)+'/cancel',{});
      if(!this.alive)return;
      this.retain(detail);this.message.set('Queued job cancelled.');
    }catch(error){this.error(error,'Cancellation not confirmed. Refresh the job; running jobs cannot be cancelled.');}
    finally{if(this.alive)this.busy.set(false);}
  }
}
